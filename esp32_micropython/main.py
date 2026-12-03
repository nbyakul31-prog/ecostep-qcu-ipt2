"""
EcoStep QCU: MicroPython CSV Telemetry Node (ESP32-D0WD-V3 + ADS1115 + D13 Button)
Matches current classmate hardware wiring (2026-12-01):
  - ADS1115 (16-bit I2C ADC, auto-scan 0x48-0x4B):
      * VDD -> ESP32 3V3 | GND -> ESP32 GND & Cap (-)
      * SCL -> ESP32 D15 (GPIO 15)
      * SDA -> ESP32 D2  (GPIO 2)  <-- Built-in Blue D2 LED disabled to avoid I2C conflict
      * A0  -> Supercapacitor (+) via resistor network
  - Step Counting Push Button ("Botton for counting"):
      * D13 (GPIO 13, internal PULL_UP) -> Button -> GND
  - GPIO 0  (BOOT): Built-in test button (always active for bench testing)
  - GPIO 19 (D19):  Sign PWM output (100% burst on step -> 20% dim standby)

Streams at 115,200 baud (8-N-1):
  DATA,<step_number>,<adc_raw_10bit>,<v_cap_volts>
  CAP,<adc_raw_10bit>,<v_cap_volts>
"""

import os
import select
import struct
import sys
import time
from machine import ADC, I2C, PWM, Pin

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------
HARDWARE_SENSORS = True   # True: reads ADS1115 A0 & D13 button | False: Bench Sim
DEBOUNCE_MS = 250
PRESS_CONFIRM_TICKS = 7    # ~35 ms solid LOW (filters >2 full 60Hz EMI/static cycles)
RELEASE_CONFIRM_TICKS = 10 # ~50 ms solid HIGH before re-arming

STEP_BUTTON_PIN = 13      # D13 (GPIO 13) -> Button -> GND
I2C_SCL_PIN = 15          # D15 (GPIO 15) -> ADS1115 SCL
I2C_SDA_PIN = 2           # D2  (GPIO 2)  -> ADS1115 SDA (do NOT drive D2 as LED!)
I2C_FREQ = 100000

# Set 2.00 if white tape on A0 has a 100k/100k divider to GND; 1.00 if series/direct
DIVIDER_CAP_RATIO = 1.00
CAP_MAX_SCALE_V = 6.60    # Maps 0..6.60V -> 0..1023 for PostgreSQL schema check
ADC_VREF = 3.30
ADC_10BIT_MAX = 1023.0

# ADS1115 Single-Shot AIN0 Config: OS=1, MUX=100(AIN0), PGA=001(+-4.096V), MODE=1, DR=860SPS, COMP=off
_ADS_REG_CONV = 0x00
_ADS_REG_CFG = 0x01
_ADS_CFG_AIN0_4V = 0xC3E3
_ADS_LSB_V = 4.096 / 32768.0  # 0.000125 V per bit (0.125 mV)

PWM_FREQ = 5000
PWM_DUTY_DIM = 13107   # ~20% Dim Mode
PWM_DUTY_FULL = 65535  # 100% Full Mode

# ---------------------------------------------------------------------------
# PIN & I2C SETUP (30-pin ESP32-WROOM-32 DevKit)
# ---------------------------------------------------------------------------
btn_boot = Pin(0, Pin.IN, Pin.PULL_UP)  # Built-in BOOT button (active LOW)

if STEP_BUTTON_PIN in (34, 35, 36, 39):
    adc_step = ADC(Pin(STEP_BUTTON_PIN))
else:
    adc_step = ADC(Pin(STEP_BUTTON_PIN))
adc_step.atten(ADC.ATTN_11DB)

# Outputs steady 3.3V on D12 so bridging D12 <-> D13 with a 10k resistor pulls idle D13 above ~350 ADC
pullup_src_d12 = Pin(12, Pin.OUT, value=1)

step_press_thr = 185
step_release_thr = 285
last_step_adc = 0

pwm_sign = PWM(Pin(19), freq=PWM_FREQ, duty_u16=PWM_DUTY_DIM)

# Fallback ADC in case ADS1115 isn't seated/detected during bench checks
adc_fallback = ADC(Pin(34))
adc_fallback.atten(ADC.ATTN_11DB)

i2c = I2C(0, scl=Pin(I2C_SCL_PIN), sda=Pin(I2C_SDA_PIN), freq=I2C_FREQ)
ads_addr = None

# ---------------------------------------------------------------------------
# RUNTIME STATE
# ---------------------------------------------------------------------------
step_number = 0
last_adc_raw = 0
last_cap_volts = 0.0
last_pin_mv = 0.0
sim_cap_volts = 0.0
last_step_ms = 0
last_cap_ms = 0
sign_burst_until = 0
sign_force_full = False
pending_step = False
pending_sim = False


def _rand_unit():
    return int.from_bytes(os.urandom(2), "big") / 65536.0


def scan_ads1115():
    """Auto-detects ADS1115 address (0x48-0x4B) when ADDR pin is left unconnected."""
    global ads_addr
    try:
        found = i2c.scan()
    except OSError:
        found = []
    for candidate in (0x48, 0x49, 0x4A, 0x4B):
        if candidate in found:
            ads_addr = candidate
            return ads_addr
    ads_addr = None
    return None


def _read_ads1115_pin_volts():
    """Reads single-ended ADS1115 AIN0 (A0) in Volts at +-4.096V PGA (0.125 mV/bit)."""
    global ads_addr
    if ads_addr is None:
        scan_ads1115()
    if ads_addr is None:
        return None

    try:
        cfg_bytes = struct.pack(">H", _ADS_CFG_AIN0_4V)
        i2c.writeto_mem(ads_addr, _ADS_REG_CFG, cfg_bytes)

        # Wait for conversion complete (bit 15 == 1), max ~15 ms
        t0 = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), t0) < 15:
            status = struct.unpack(">H", i2c.readfrom_mem(ads_addr, _ADS_REG_CFG, 2))[0]
            if status & 0x8000:
                break
            time.sleep_ms(1)

        raw_signed = struct.unpack(">h", i2c.readfrom_mem(ads_addr, _ADS_REG_CONV, 2))[0]
        if raw_signed < 0:
            raw_signed = 0
        return raw_signed * _ADS_LSB_V
    except OSError:
        ads_addr = None
        return None


def _read_fallback_adc10(samples=8):
    total = 0
    for _ in range(samples):
        total += adc_fallback.read() >> 2
        time.sleep_us(50)
    return int(total / samples)


def read_supercap():
    """Returns (adc_raw_0_to_1023, v_cap_volts) via ADS1115 A0 or fallback D34."""
    global last_pin_mv

    v_pin = _read_ads1115_pin_volts()
    if v_pin is not None:
        last_pin_mv = round(v_pin * 1000.0, 2)
        v_cap = round(v_pin * DIVIDER_CAP_RATIO, 4)
        raw10 = int(min(1023, max(0, (v_cap / CAP_MAX_SCALE_V) * ADC_10BIT_MAX)))
        return raw10, v_cap

    # Fallback if ADS1115 is unreachable
    raw10 = _read_fallback_adc10(8)
    v_pin_fb = (raw10 / ADC_10BIT_MAX) * ADC_VREF
    last_pin_mv = round(v_pin_fb * 1000.0, 2)
    v_cap = round(v_pin_fb * 2.0, 4)
    return raw10, v_cap


def trigger_step(simulated=False):
    global step_number, last_adc_raw, last_cap_volts, sim_cap_volts, last_step_ms, sign_burst_until

    now = time.ticks_ms()
    if time.ticks_diff(now, last_step_ms) < DEBOUNCE_MS:
        return
    last_step_ms = now

    pwm_sign.duty_u16(PWM_DUTY_FULL)
    sign_burst_until = time.ticks_add(now, 220)

    if HARDWARE_SENSORS and not simulated:
        raw10, v_cap = read_supercap()
    else:
        sim_cap_volts = min(5.20, sim_cap_volts + 0.08 + (_rand_unit() * 0.07))
        v_cap = round(sim_cap_volts, 2)
        raw10 = int(min(1023, (v_cap / CAP_MAX_SCALE_V) * ADC_10BIT_MAX))

    step_number += 1
    last_adc_raw = raw10
    last_cap_volts = v_cap

    print("DATA,{},{},{:.4f}".format(step_number, last_adc_raw, last_cap_volts))


def handle_command(cmd):
    global step_number, last_adc_raw, last_cap_volts, sim_cap_volts
    global HARDWARE_SENSORS, sign_force_full, pending_step, pending_sim

    cmd = cmd.strip().upper()
    if not cmd:
        return
    if cmd == "S":
        pending_step = True
        pending_sim = True
    elif cmd == "R":
        step_number = 0
        last_adc_raw = 0
        last_cap_volts = 0.0
        sim_cap_volts = 0.0
        print("RESET,0,0,0.00")
    elif cmd == "M1":
        HARDWARE_SENSORS = True
        print("MODE,TILE")
    elif cmd == "M0":
        HARDWARE_SENSORS = False
        print("MODE,BENCH")
    elif cmd == "L1":
        sign_force_full = True
        pwm_sign.duty_u16(PWM_DUTY_FULL)
        print("SIGN,FULL")
    elif cmd == "L0":
        sign_force_full = False
        pwm_sign.duty_u16(PWM_DUTY_DIM)
        print("SIGN,DIM")
    elif cmd == "?":
        mode_str = "TILE" if HARDWARE_SENSORS else "BENCH"
        print("READY,{},{},{},{:.4f}".format(mode_str, step_number, last_adc_raw, last_cap_volts))
        addr_lbl = hex(ads_addr) if ads_addr is not None else "NONE"
        print("INFO,ADS1115,{},A0={}mV,D13_ADC={},THR={}/{}".format(
            addr_lbl, last_pin_mv, last_step_adc, step_press_thr, step_release_thr
        ))


def _read_step_adc(samples=4):
    total = 0
    for _ in range(samples):
        total += adc_step.read()
    return total // samples


def _step_adc_state(adc_val):
    if adc_val <= step_press_thr:
        return 0
    if adc_val >= step_release_thr:
        return 1
    return None


def _poll_oneshot_button(pin_val, armed, low_s, high_s):
    """Edge-triggered one-shot filter rejecting EMI spikes and release chatter."""
    fired = False
    if armed:
        if pin_val == 0:
            low_s += 1
            if low_s >= PRESS_CONFIRM_TICKS:
                fired = True
                armed = False
                low_s = 0
                high_s = 0
        else:
            low_s = 0
    else:
        if pin_val == 1:
            high_s += 1
            if high_s >= RELEASE_CONFIRM_TICKS:
                armed = True
                high_s = 0
        else:
            high_s = 0
    return fired, armed, low_s, high_s


def main():
    global pending_step, pending_sim, last_cap_ms
    global step_press_thr, step_release_thr, last_step_adc

    poll = select.poll()
    poll.register(sys.stdin, select.POLLIN)
    cmd_buf = ""

    detected = scan_ads1115()
    if detected is not None:
        print("INFO,ADS1115_FOUND,{},SCL=D{},SDA=D{},BTN=D{}_ADC".format(hex(detected), I2C_SCL_PIN, I2C_SDA_PIN, STEP_BUTTON_PIN))
    else:
        print("WARN,ADS1115_NOT_FOUND,SCL=D{},SDA=D{},FALLBACK=D34".format(I2C_SCL_PIN, I2C_SDA_PIN))

    # Wait briefly so USB-UART DTR/RTS reset bounce settles & auto-calibrate D13 idle ADC baseline
    time.sleep_ms(150)
    cal_sum = 0
    for _ in range(16):
        cal_sum += _read_step_adc(2)
        time.sleep_ms(4)
    idle_avg = cal_sum // 16
    last_step_adc = idle_avg
    if idle_avg >= 260:
        step_press_thr = min(400, max(120, int(idle_avg * 0.48)))
        step_release_thr = max(270, int(idle_avg * 0.72))
    else:
        step_press_thr = 185
        step_release_thr = 285

    boot_armed = btn_boot.value() == 1
    boot_low_s = 0
    boot_high_s = 0
    btn_armed = _step_adc_state(idle_avg) == 1
    btn_low_s = 0
    btn_high_s = 0

    mode_str = "TILE" if HARDWARE_SENSORS else "BENCH"
    print("READY,{},0,0,0.0000".format(mode_str))
    print("INFO,D13_ADC_INIT,{},THR={}/{},ARMED={}".format(idle_avg, step_press_thr, step_release_thr, int(btn_armed)))
    last_cap_ms = time.ticks_ms()

    while True:
        now = time.ticks_ms()

        while poll.poll(0):
            ch = sys.stdin.read(1)
            if not ch:
                break
            if ch in ("\n", "\r"):
                if cmd_buf:
                    handle_command(cmd_buf)
                    cmd_buf = ""
            else:
                cmd_buf += ch
                if cmd_buf.upper() in ("S", "R", "?"):
                    handle_command(cmd_buf)
                    cmd_buf = ""
                elif len(cmd_buf) >= 2 and cmd_buf[0].upper() in ("M", "L"):
                    handle_command(cmd_buf)
                    cmd_buf = ""
                elif len(cmd_buf) > 16:
                    cmd_buf = ""

        # Built-in BOOT button (filtered against USB-UART transient ghosts)
        fired_boot, boot_armed, boot_low_s, boot_high_s = _poll_oneshot_button(
            btn_boot.value(), boot_armed, boot_low_s, boot_high_s
        )
        if fired_boot:
            pending_step = True
            pending_sim = not HARDWARE_SENSORS

        # One-Shot Mechanical Switch on D13 -> GND via calibrated ADC threshold (with D12=3.3V + 10k)
        if HARDWARE_SENSORS and not pending_step:
            last_step_adc = _read_step_adc(4)
            fired_btn, btn_armed, btn_low_s, btn_high_s = _poll_oneshot_button(
                _step_adc_state(last_step_adc), btn_armed, btn_low_s, btn_high_s
            )
            if fired_btn:
                pending_step = True
                pending_sim = False
        else:
            btn_low_s = 0

        if pending_step:
            is_sim = pending_sim
            pending_step = False
            pending_sim = False
            trigger_step(simulated=is_sim)
            last_cap_ms = time.ticks_ms()

        if not sign_force_full and time.ticks_diff(now, sign_burst_until) >= 0:
            pwm_sign.duty_u16(PWM_DUTY_DIM)

        # Periodic 2s Supercapacitor readout in Tile Mode (without incrementing step)
        if HARDWARE_SENSORS and time.ticks_diff(now, last_cap_ms) >= 2000:
            raw10, v_cap = read_supercap()
            print("CAP,{},{:.4f}".format(raw10, v_cap))
            last_cap_ms = now

        time.sleep_ms(5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pwm_sign.duty_u16(PWM_DUTY_DIM)
        print("STOPPED")
