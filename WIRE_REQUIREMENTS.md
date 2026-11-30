# EcoStep — Wire & Hardware Requirements Log

> **Trigger Phrase:** When the user says **"Read the wire requirements"**, read this file in full before modifying hardware wiring notes or `esp32_micropython/main.py`.
>
> **Status:** Hardware verification paused pending hardware specialist classmate / team leader. Do **not** touch physical tile wiring or flash V2 pin changes until confirmed.

---

## Quick Plain-English Cheat Sheet (Read This First!)

If you don't speak electronics/engineering, here is your entire hardware setup in 4 sentences:
1. **Your tile has two separate jobs under the same wooden top:**
   - **Job 1 — Making & Storing Power (`Power Piezos` $\rightarrow$ `4 Black Diodes` $\rightarrow$ `Blue Supercap` $\rightarrow$ `D34`):** Pressing the tile pushes electricity through 4 one-way gates (`1N5399`) into the blue `KAMCAP` storage tank, and two `100 kΩ` resistors cut the voltage in half so the ESP32 can read it safely.
   - **Job 2 — Counting Steps (`1 Center Trigger Piezo` $\rightarrow$ `3 Safety Parts` $\rightarrow$ `D32` or `ADS1115 A1`):** Because the big blue tank smooths out footsteps, **1 separate piezo** sits in the middle of the tile acting like a **doorbell button** that yells *"Someone stepped!"* to your app.
2. **There is NO Li-ion battery in this build** — the blue `KAMCAP` supercapacitor is the only real storage, so the laptop app calculates real stored energy (`½CV²`) from it.
3. **Rule #1 (Never Break This):** Never wire a piezo straight to the ESP32 or `ADS1115` with zero resistors—a hard stomp spikes **`20V–30V`** and fries the chip. Always keep the **`10 kΩ + 1 MΩ + 3.3V Zener`** safety parts in between.
4. **Why we got a new `ADS1115` chip:** The ESP32's built-in reader is like a blurry cheap bathroom scale (stuck around `~35 mJ`), while the `ADS1115` is a **`50×` sharper digital scale** that plugs into the empty top holes (`3V3`, `GND`, `D21`, `D22`) without touching the hot glue underneath.

---

## 1. Current Physical Prototype Inventory (Observed from Photos & User Report)

> **Plain English:** What's physically inside your tile and plastic box right now—which wires are already hooked up vs. which ones are still dangling waiting for your hardware classmate.

- **Microcontroller:** 30-pin ESP32-WROOM-32 DevKit (`ESP32-D0WD-V3`, USB-C, hot-glued inside clear `"1/4W 1% Resistor Kit"` organizer box on top of tile).
  - Top-side header holes (`3V3`, `GND`, `D15`, `D2`, `D4`, `D16`, `D17`, `D5`, `D18`, `D19`, `D21`, `RX0`, `TX0`, `D22`, `D23`) are currently **open/bare** (easy spot to plug the new `ADS1115`!).
  - Yellow wires are soldered to the **underside** pads inside hot glue:
    1. **Yellow wire #1 (`D32`)** — currently **unconnected / open** at the free end.
    2. **Yellow wire #2 (`GND`)** — currently **unconnected / open** at the free end.
    3. **Yellow wire #3 (`D34`)** — connected into the resistor divider cluster + supercapacitor node.
    4. **Yellow wire #4 (`GND`)** — connected to the resistor divider cluster + one side of the supercapacitor.
- **Energy Storage Capacitor Installed (Sole Physical Storage):** `KAMCAP 5.5V 1.0F` supercapacitor (glued in upper box compartment).
  - **No Li-ion / External Battery:** Team confirmed there is **no separate Li-ion battery** in the prototype—only the `KAMCAP 5.5V 1.0F` supercapacitor. Desktop app (`ecostep_app`) Card #3 was updated to **`SUPERCAP ENERGY (½CV²)`** driven directly from `D34` (`1.0 F` × $0.5 V_{\text{cap}}^2$).
- **Spare Capacitor On Hand (Not Installed):** `470 µF 50V` electrolytic capacitor. *(If swapped in later, also update `SUPERCAP_CAPACITANCE_F = 0.00047` in `ecostep_app/analytics.py` AND add a `5.1V` Zener clamp across the cap.)*
- **Step-Detector Trigger Piezo Update (`2026-11-30`):** One piezo on the tile cracked/destroyed and consumed one spare, leaving **only 1 extra piezo** for the step detector (still completely viable since 1 disc outputs `3V–15V+`, easily crossing `STEP_ADC_THRESHOLD = 140` / `~0.45V`).
  - **Mechanical placement rule:** Mount that single trigger piezo **dead-center** under a center block so steps near any edge flex it, and add a **rim spacer or foam cushion** (`~0.5–1 mm` flex gap) so a heavy stomp doesn't crush ceramic-on-wood.
- **Bridge Rectifier Installed (on white foam):** 4 black diodes labeled **`1N5399 MIC`** (`1.5A / 1000V` standard silicon rectifier diodes, `~1.4V` total drop across two conducting diodes in bridge).
- **Resistors Visible in Glue Cluster (`D34` Divider):** Two blue `1/4W 1%` 5-band metal-film resistors appearing to be `Brown–Black–Black–Orange–Brown` (`100 kΩ` each, forming the `2.0x` voltage divider to `D34` / `GND`). *(Verify exact value on kit strip / multimeter.)*
- **Tile-to-Box Cable (Black outer jacket):** Carries **4 inner wires (`red`, `white`, `green`, `blue`)** exiting from under the wooden tile:
  - `red` and `white` currently enter the glue/bridge/resistor cluster (user notes the piezo wires are not yet fully linked to the supercapacitor).
  - `green` and `blue` are currently **loose/unconnected**, sticking up above the ESP32.
- **Tile Mechanical Construction:** Plywood top and bottom boards; solid square wooden vertical posts hot-glued directly onto the centers of brass/ceramic piezo discs resting flat on the bottom board; `red`/`black` and `white` piezo wires twisted/taped under the tile.

---

## 2. Engineering Audit Findings (`Piezoelectric_Tile_Engineering_Design_Review.pdf`, REV 2.0)

> **Plain English:** What your groupmate's 4-page engineering audit found wrong with the original setup:
> - **Swimming Pool Problem (`A1`):** The blue `1.0F` cap is huge compared to piezo pulses (`470 µF` is like a small cup that fills visibly fast).
> - **Stiff Wood Blocks & Shared Wires (`A3`):** Gluing blocks flat onto discs stops them from bending (`bending = electricity`), and lumping all discs on one pair weakens the spike.
> - **1-Way Valve Loss (`1N5399`):** Standard black diodes eat `~1.4V` of pressure before charging starts (Schottky diodes `1N5819` only eat `~0.6V`).
> - **Missing Safety Parts (`C`):** `D32` has zero resistors/Zener right now—must add them before connecting the step piezo!

| Area | Current Build Status | REV 2.0 Audit Issue | Recommended Fix (If/When Reworking) |
| :--- | :--- | :--- | :--- |
| **Main Capacitor (A1)** | `KAMCAP 5.5V 1.0F` installed | `0.47F–1.5F` is ~10,000x too large (`+25 µV/step`, ~40,000 steps per `1.0V`, loses to `5–20 µA` self-discharge leakage). | Swap to `100–220 µF` low-ESR (or available **`470 µF 50V`** ~2,127x faster than `1.0F`) **only if paired with a `5.1V` Zener clamp / LED load** so `D34` never sees `> 3.3V` (`Cap > 6.6V`). |
| **Bridge Diodes (A3/A4)** | 1x bridge of `1N5399 MIC` silicon diodes | Silicon drops `~1.4V` (`~2.1V` if a 5th blocking diode is present). | Use Schottky bridge (`1N5819` or `BAT46`, `~0.3V` per diode) and remove any 5th blocking diode. |
| **Tile Array & Flexing (A3 / Sec 7.1)** | Shared splice + solid wood blocks glued flat onto disc centers | All 18 discs in 1 parallel bus dilutes voltage (`20V -> 4.44V`, `78%` loss) & phase-cancels; flat glue pinning reduces `0.5–1.5 mm` flex. | Split into `3 zones x 6 discs` -> `3 Schottky bridges`; support outer brass rim on compliant foam/springs with center striker. |
| **Subsystem B (`GPIO 34`)** | `100 kΩ / 100 kΩ` divider (no visible `100 nF` filter cap) | Works ~90%; missing `C_filt` leaves ADC noise; raw ADC lacks eFuse mV calibration. | Add `100 nF` ceramic cap from `GPIO 34` to `GND`; calibrate via `adc.read_uv()` or `ADS1115`. |
| **Subsystem C (`GPIO 32`)** | Loose `D32` & `GND` yellow wires (no resistor/Zener yet) | **CRITICAL:** Bare piezo spikes (`+15V..+30V` / `-5V+`) will damage `GPIO 32`; `1N4728A` (1W Zener) leaks `100 µA @ 1.0V`; foot-lift gives `-0.7V` swing (`ESP32` limit `-0.3V`). | **Must add protection before connecting piezos:** `10 kΩ` series resistor (`R4`) to `GPIO 32` + `1 MΩ` bleed (`R3`) + `3.3V` Zener (`BZX55C3V3` 0.5W, stripe toward `D32` side) or `BAT54S` clamp. |
| **Output Load (A2 / GPIO 25)** | No LED fairy lights / MOSFET / boost visible yet | Boost converter brownouts at `~0.8V` (`5–30 mA` startup vs `~0.03 mA` piezo avg). | Drop boost; drive `3V LED Fairy Lights + 47–100 Ω` resistor directly in bursts via `2N7000` MOSFET on `GPIO 25` (`+100 kΩ` pull-down to `GND`). |

---

## 3. Target Wiring Diagrams (For Hardware Specialist Review)

### A. Supercapacitor Voltage Sense (`GPIO 34 / D34` or `ADS1115 A0`)
> **Plain English:** Two equal `100 kΩ` resistors act as a **50% voltage splitter**—cutting the blue supercap's `0–5.5V` down to `0–2.75V` so the ESP32/`ADS1115` (`3.3V` max!) doesn't burn out. Our Python app multiplies it back by `2` automatically.

```text
Supercap (+) ──[ 100 kΩ ]──┬──┬──▶ ESP32 D34 (or ADS1115 A0)
                           │  │
                      [ 100 kΩ ] [ 100 nF ] (Optional noise filter)
                           │  │
Supercap (-) ──────────────┴──┴──▶ ESP32 GND
```
- **Note:** Divider ratio = `2.0x`. Keep supercap voltage `<= 6.6V` (`D34 <= 3.3V`)—especially critical if swapping `KAMCAP 1.0F` to `470 µF 50V`! Add a `5.1V` Zener across the cap if switching to `470 µF`.

### B. Step Counter — 1 Remaining Trigger Piezo (`GPIO 32 / D32` or `ADS1115 A1`)
> **Plain English:** Think of these 3 parts as your chip's **bodyguards** so a hard stomp (`20V+`) doesn't fry it:
> - **`10 kΩ` resistor:** Speed bump that slows down the voltage slam.
> - **`1 MΩ` resistor:** Tiny drain hole so the signal resets back to `0` after each step.
> - **`3.3V` Zener diode:** Overflow valve that caps anything above `3.3V` before it touches the pin.
>
> **Why both `D32` and `GND` connect:** One piezo has 2 wires—the `(+)` wire sends the step signal through the safety parts, and the `(-)` wire returns to `GND` (not shorted directly together). Also, pressing 1 isolated power piezo won't count; pressing the whole wooden top board flexes this center trigger piezo and counts `+1` step!

```text
1 Trigger Piezo (+) Red   ──[ 10 kΩ ]──┬──┬──▶ ESP32 D32 (or ADS1115 A1)
                                       │  │
                                  [ 1 MΩ ] [ 3.3V Zener ] (Stripe on top / pin side)
                                       │  │
1 Trigger Piezo (-) Black ─────────────┴──┴──▶ ESP32 GND
```
- **WARNING:** Never connect the piezo wires directly to the bare `D32` / `GND` yellow wires (or `ADS1115 A1`) without the `10 kΩ` series + `1 MΩ` bleed (+ `3.3V` Zener).

### C. Bridge Rectifier Polarity Reminder (`1N5399 MIC` Bridge)
> **Plain English:** Piezos shake electricity back-and-forth (AC). Those 4 black diodes act like **4 one-way doors** so electricity only flows **into** the blue supercap (`+` and `-`) and can't leak backward.

- **AC (`~`) corners (2 opposite corners where 1 silver band meets 1 plain black end):** Power piezo array pair.
- **DC (`+`) corner (both silver cathode bands meet):** Capacitor `+` and top of `D34`/`A0` `100 kΩ` divider.
- **DC (`-`) corner (both plain black ends meet):** Capacitor `-`, bottom of divider, and ESP32 `GND`.

---

## 4. Questions / Confirmations Needed From Hardware Specialist & Leader

> **Plain English:** Show these 5 quick questions to your hardware guy / leader before anyone solders or updates code:

1. **Color Pair Mapping in Black 4-Wire Cable (`red, white, green, blue`):**
   - Which pair is the **main power-generating piezo array**?
   - Which pair is connected to the **1 remaining step-detector trigger piezo** (mounted dead-center)?
2. **Divider & Zener Parts Inside Glue Cluster:**
   - Confirm exact values of the two blue resistors (`100 kΩ`?) and whether a `3.3V` / `5.1V` Zener is available for `D32`/`A1` and cap protection.
3. **Capacitor Decision:**
   - Stay on `KAMCAP 5.5V 1.0F` (safe, slow climb—better now if `ADS1115` reads it!) OR swap to `470 µF 50V` + `5.1V` Zener clamp?
4. **LED / Sign Load:**
   - Will there be an LED load connected (`GPIO 19` PWM or `GPIO 25` `2N7000` burst MOSFET), or is the live demo focusing on `ecostep_app` telemetry?
5. **`ADS1115` Module Assignment (New Hardware):**
   - Are we wiring **Setup A** (Supercap `A0` + Step Piezo `A1` both on `ADS1115`) OR **Setup B** (Supercap `A0` on `ADS1115` + keep Step Piezo on ESP32 `D32`)?

---

## 5. Firmware Alignment Notes (`esp32_micropython/main.py`)

> **Plain English:** Don't overwrite the ESP32 with Arduino C++ code from the PDF—keep it in MicroPython so your Python desktop app (`ecostep_app`) understands it. Once wiring is confirmed, we'll make the ESP32 scan way faster (`1000×/sec`) and read the new `ADS1115`.

- **Do NOT flash raw Arduino C++ (`Serial.printf`) from the PDF** if continuing to use `ecostep_app`, because `ecostep_app` expects MicroPython CSV lines (`DATA,<step>,<adc_raw>,<v_cap>` and `CAP,<adc_raw>,<v_cap>` at `115200` baud).
- Once hardware wiring is confirmed, update `esp32_micropython/main.py` (while keeping the CSV protocol intact):
  - Replace blocking `time.sleep_ms(20)` / `time.sleep_ms(120)` with a non-blocking `~1 ms` (`1000 Hz`) `time.ticks_ms()` loop.
  - Read `ADS1115` over I2C (`D21`/`D22`) and/or calibrated `adc.read_uv()` with `STEP_TRIG_MV = 300` / `STEP_RESET_MV = 120` hysteresis.
  - Add optional `GPIO 25` MOSFET burst control (`BURST_ON_V = 4.20`, `BURST_OFF_V = 2.40`) if a `2N7000` + LED load is added.

---

## 6. Live Hardware Bench Test Log (`2026-11-30`)

> **Plain English:** What happened when we plugged the ESP32 into the laptop before the `ADS1115` arrived—proving the laptop $\leftrightarrow$ ESP32 link works, and why `35 mJ` didn't move.

- Connected ESP32 to laptop with updated `SUPERCAP ENERGY (½CV²)` app (`D32` trigger piezo still unconnected, step counter `0`).
- **Observed reading:** `SUPERCAP ENERGY` stayed steady around **`~35 mJ`** ($\approx 0.26\text{–}0.27\text{ V}$ on `D34`, `raw ~40–42 / 1023`) while stepping.
- **Root causes:**
  1. Confirm whether the power-array piezos are actually landed through the `1N5399` bridge into the `KAMCAP 1.0F` yet (if unlinked, zero charge enters the cap; `~0.26 V` is residual charge and/or raw uncalibrated `adc.read()` low-end offset).
  2. Even when connected, at `0.265 V` on a `1.0 F` cap it takes `~1.7 mJ` just to move `D34` by **1 single 10-bit ADC count (`0.00645 V`)**, so a `1.0 F` cap + `1N5399` (`~1.4V` drop) + flat glued wood blocks barely moves in 10–30 stomps compared to `470 µF 50V`.

---

## 7. New `ADS1115` 16-Bit I2C ADC Module (`2026-11-30`)

> **Plain English (What the `ADS1115` actually is & why it helps):**
> - Think of the ESP32's built-in voltage reader like a **cheap bathroom scale** (blurry near `0` around `~35 mJ`, only moves in big chunks).
> - The **`ADS1115`** is a **mini ultra-accurate digital scale (`50×` sharper!)** with **4 measuring plugs (`A0, A1, A2, A3`)**:
>   1. **Footsteps (`A1`):** Yes, your leader is right—`A1` can detect footsteps by watching the step piezo spike *(still needs the `10 kΩ + 1 MΩ + 3.3V Zener` bodyguards first!)*.
>   2. **Fixes stuck `~35 mJ` (`A0`):** Plugging `A0` into your blue `KAMCAP` supercap lets the app see tiny millivolt/millijoule climbs per stomp instead of staying stuck at `~35 mJ`.
> - **Zero un-gluing needed:** It hooks onto the **4 empty holes on the TOP row of your ESP32** (`3V3`, `GND`, `D21`, `D22`)—no need to touch the hot glue underneath!

- **Role & Capabilities:** High-precision **16-bit I2C ADC** (`0.125 mV/bit` at `±4.096V` gain, up to `860 SPS`) with 4 channels (`A0–A3`). Eliminates the ESP32's coarse `~6.45 mV` quantization and uncalibrated `~0.26 V` zero-offset floor so tiny `mV`/`mJ` rises on the `KAMCAP 1.0F` supercapacitor become visible.
- **Physical ESP32 ↔ `ADS1115` Wiring (Uses OPEN Top Header Row):**
  ```text
  ESP32 3V3 ──▶ ADS1115 VDD         (Keep at 3.3V, NOT VIN/5V, so I2C stays safe!)
  ESP32 GND ──▶ ADS1115 GND + ADDR  (Tie ADDR to GND for I2C address 0x48)
  ESP32 D21 ──▶ ADS1115 SDA
  ESP32 D22 ──▶ ADS1115 SCL
  ```
- **Channel Options (Confirm Setup A vs Setup B with Leader/Hardware Specialist):**
  - **Setup A (Both on `ADS1115`):**
    - `ADS1115 A0` $\leftarrow$ Supercapacitor `100k/100k` divider midpoint (`V_cap` readout).
    - `ADS1115 A1` $\leftarrow$ 1 Trigger Piezo **through `10 kΩ` series + `1 MΩ` bleed + `3.3V` Zener clamp** (still required! Raw piezo spikes exceed `3.6V` max input and will fry the `ADS1115`).
  - **Setup B (Hybrid — Fastest Step Polling):**
    - `ADS1115 A0` $\leftarrow$ Supercapacitor `100k/100k` divider midpoint (16-bit precision for `½CV²`).
    - `ESP32 D32` $\leftarrow$ Keeps 1 Trigger Piezo (via `10 kΩ + 1 MΩ + 3.3V Zener`) so step polling avoids I2C mux switching delay.
- **Firmware Action Pending Confirmation:** Once team picks **Setup A** or **Setup B**, add a MicroPython `ADS1115` driver (`machine.I2C(0, scl=Pin(22), sda=Pin(21))`) into `esp32_micropython/main.py` while keeping `DATA,<step>,<adc_raw>,<v_cap>` / `CAP,<adc_raw>,<v_cap>` compatible with `ecostep_app`.
