"""Neon-glass EcoStep QCU visual gauges, Pillow KPI cards, zebra-striped tables, and CRUD tab views."""

import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from PIL import Image, ImageDraw, ImageFilter, ImageTk

from . import analytics
from .theme import (
    PALETTE,
    apply_matplotlib_theme,
    hex_to_rgb,
    lerp_rgb,
    make_icon,
    pick,
    render_horizon_card,
    render_neon_card,
    render_supersampled_arc_gauge,
)


class NeonKpiCard(tk.Canvas):
    """Pillow-rendered frosted-glass KPI card with neon rim glow & vector watermark."""

    def __init__(self, master, title, tag, val, sub, accent_hex, icon_kind="foot", mode="Dark", height=112, **kwargs):
        super().__init__(
            master,
            height=height,
            highlightthickness=0,
            bd=0,
            bg=pick(PALETTE["bg"], mode),
            **kwargs,
        )
        self.title_txt = title
        self.tag_txt = tag
        self.val_txt = val
        self.sub_txt = sub
        self.accent_hex = accent_hex
        self.icon_kind = icon_kind
        self.mode = mode
        self._bg_photo = None
        self._icon_photo = None
        self._last_size = (0, 0, None)
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        if event.width > 40 and event.height > 40:
            if (event.width, event.height, self.mode) != self._last_size:
                self._redraw(event.width, event.height)

    def set_mode(self, mode):
        self.mode = mode
        self.configure(bg=pick(PALETTE["bg"], mode))
        w = self.winfo_width() or 240
        h = self.winfo_height() or 112
        self._redraw(w, h)

    def set_values(self, val_text=None, sub_text=None):
        if val_text is not None:
            self.val_txt = val_text
        if sub_text is not None:
            self.sub_txt = sub_text
        if self.find_withtag("val_lbl"):
            self.itemconfigure("val_lbl", text=self.val_txt)
        if self.find_withtag("sub_lbl"):
            self.itemconfigure("sub_lbl", text=self.sub_txt)

    def _redraw(self, w, h):
        self._last_size = (w, h, self.mode)
        self.delete("all")

        img = render_neon_card(w, h, self.accent_hex, self.mode, icon_kind=self.icon_kind, radius=14)
        self._bg_photo = ImageTk.PhotoImage(img)
        self.create_image(0, 0, anchor="nw", image=self._bg_photo)

        # Small top-left icon glyph
        icon_map = {"foot": "live", "cap": "bolt", "battery": "runs", "ledger": "db"}
        ic_img = make_icon(icon_map.get(self.icon_kind, "live"), size=14, color=self.accent_hex)
        self._icon_photo = ImageTk.PhotoImage(ic_img)
        self.create_image(15, 19, anchor="w", image=self._icon_photo)

        title_col = "#CBE7D2" if self.mode == "Dark" else pick(PALETTE["muted"], self.mode)
        sub_col = "#8BB297" if self.mode == "Dark" else pick(PALETTE["muted"], self.mode)
        val_col = "#FFFFFF" if self.mode == "Dark" else self.accent_hex
        if self.icon_kind == "cap" and self.mode == "Dark":
            val_col = "#FBBF24"
        elif self.icon_kind == "battery" and self.mode == "Dark":
            val_col = "#E0F2FE"
        elif self.tag_txt == "SIM" and self.mode == "Dark":
            val_col = self.accent_hex

        self.create_text(35, 19, anchor="w", text=self.title_txt, font=("Segoe UI", 9, "bold"), fill=title_col)

        # Top-right tag pill
        pill_w = max(36, len(self.tag_txt) * 7 + 16)
        px0, py0, px1, py1 = w - pill_w - 13, 10, w - 13, 28
        pill_bg = "#13291E" if self.mode == "Dark" else pick(PALETTE["card_soft"], self.mode)
        self.create_rectangle(px0, py0, px1, py1, fill=pill_bg, outline=self.accent_hex, width=1)
        self.create_text((px0 + px1) // 2, (py0 + py1) // 2, text=self.tag_txt, font=("Consolas", 8, "bold"), fill=self.accent_hex)

        # Main metric value
        self.create_text(
            16, int(h * 0.50), anchor="w", text=self.val_txt,
            font=("Consolas", 21, "bold"), fill=val_col, tags="val_lbl"
        )

        # Subtle divider & footer sublabel
        div_col = "#1D3B2A" if self.mode == "Dark" else pick(PALETTE["border"], self.mode)
        self.create_line(16, h - 29, w - 16, h - 29, fill=div_col, width=1)
        self.create_text(
            16, h - 15, anchor="w", text=self.sub_txt,
            font=("Segoe UI", 9), fill=sub_col, tags="sub_lbl"
        )


class VoltageMeterCanvas(tk.Canvas):
    """Dual-instrument 0-6V Pillow anti-aliased gauge + interactive 18-disc PZT Recycled Eco-Mat ripple pad."""

    def __init__(self, master, mode="Dark", on_tile_click=None, **kwargs):
        super().__init__(
            master,
            width=308,
            height=248,
            highlightthickness=0,
            cursor="hand2" if on_tile_click else "",
            bg=pick(PALETTE["card"], mode),
            **kwargs,
        )
        self.mode = mode
        self.volts = 0.0
        self.adc_raw = 0
        self.pulse_alpha = 0
        self.on_tile_click = on_tile_click
        self._arc_photo = None
        self._arc_cache_key = None
        if on_tile_click:
            self.bind("<Button-1>", self._handle_click)
        self.redraw()

    def _handle_click(self, event):
        if event.y >= 132 and self.on_tile_click:
            self.on_tile_click()

    def set_mode(self, mode):
        self.mode = mode
        self.configure(bg=pick(PALETTE["card"], mode))
        self.redraw()

    def update_reading(self, volts, adc_raw=0, pulse=False):
        new_volts = max(0.0, min(6.0, float(volts)))
        new_raw = max(0, min(1023, int(adc_raw)))
        if not pulse and abs(new_volts - self.volts) < 0.0001 and new_raw == self.adc_raw:
            return
        self.volts = new_volts
        self.adc_raw = new_raw
        if pulse:
            self.pulse_alpha = 5
        self.redraw()

    def tick_pulse(self):
        if self.pulse_alpha > 0:
            self.pulse_alpha -= 1
            self.redraw()

    def redraw(self):
        self.delete("all")
        bg_track = "#D5E4CC" if self.mode == "Light" else "#1D3627"
        txt_col = pick(PALETTE["text"], self.mode)
        mut_col = pick(PALETTE["muted"], self.mode)
        pad_bg = "#E8F2E4" if self.mode == "Light" else "#0A1B12"
        pad_border = "#C2D8B8" if self.mode == "Light" else "#214A32"

        cx, cy, r = 154, 113, 90
        frac = min(1.0, self.volts / 6.0)
        arc_col = PALETTE["amber"] if self.volts >= 4.2 else PALETTE["green_bright"]
        cache_key = (round(self.volts, 2), arc_col, self.mode)
        if cache_key != self._arc_cache_key or self._arc_photo is None:
            arc_img = render_supersampled_arc_gauge(308, 130, cx, cy, r, frac, arc_col, bg_track, self.mode)
            self._arc_photo = ImageTk.PhotoImage(arc_img)
            self._arc_cache_key = cache_key
        self.create_image(0, 0, anchor="nw", image=self._arc_photo)

        # Tick marks (0..6 V)
        for v_mark in (0, 1, 2, 3, 4, 5, 6):
            ang = math.radians(180 - (v_mark / 6.0) * 180)
            x1 = cx + (r - 12) * math.cos(ang)
            y1 = cy - (r - 12) * math.sin(ang)
            x2 = cx + (r + 3) * math.cos(ang)
            y2 = cy - (r + 3) * math.sin(ang)
            self.create_line(x1, y1, x2, y2, fill=mut_col, width=1.4)
            lx = cx + (r - 22) * math.cos(ang)
            ly = cy - (r - 22) * math.sin(ang) - (6 if v_mark in (0, 6) else 0)
            self.create_text(lx, ly, text=str(v_mark), font=("Consolas", 8, "bold"), fill=mut_col)

        # Needle + hub
        n_ang = math.radians(180 - frac * 180)
        nx = cx + (r - 16) * math.cos(n_ang)
        ny = cy - (r - 16) * math.sin(n_ang)
        needle_col = PALETTE["amber"] if self.pulse_alpha > 0 else PALETTE["emerald_glow"]
        self.create_line(cx, cy + 4, nx, ny, fill=needle_col, width=3)
        self.create_oval(cx - 5, cy - 1, cx + 5, cy + 9, fill=needle_col, outline=txt_col, width=1.5)

        self.create_text(cx, cy - 33, text=f"{self.volts:.3f} V", font=("Consolas", 18, "bold"), fill=txt_col)
        self.create_text(cx, cy - 13, text=f"Raw ADC: {self.adc_raw}/1023", font=("Consolas", 8), fill=mut_col)

        # Interactive 18-Disc (6x3) PZT Recycled Eco-Mat Tile Pad
        is_hit = self.pulse_alpha > 0
        box_outline = PALETTE["amber"] if is_hit else pad_border
        self.create_rectangle(14, 134, 294, 238, fill=pad_bg, outline=box_outline, width=2 if is_hit else 1.2)

        # 18-Disc (6x3) PZT Glowing Disc Matrix
        ring_col = PALETTE["gold"] if is_hit else ("#84A98E" if self.mode == "Dark" else "#B89B5E")
        core_col = "#FFFBEB" if is_hit else PALETTE["green_bright"]
        for r_i in range(3):
            for c_i in range(6):
                dx = 22 + c_i * 19
                dy = 152 + r_i * 23
                self.create_oval(dx, dy, dx + 13, dy + 13, fill="", outline=ring_col, width=1.5)
                self.create_oval(dx + 3, dy + 3, dx + 10, dy + 10, fill=core_col, outline="")

        if is_hit:
            spread = (6 - self.pulse_alpha) * 7
            self.create_oval(
                76 - spread, 184 - spread, 76 + spread, 184 + spread,
                outline=PALETTE["amber"], width=2
            )

        status_txt = "PULSE CAPTURED!" if is_hit else "18-DISC ECO-MAT"
        status_col = PALETTE["amber"] if is_hit else PALETTE["emerald_glow"]
        self.create_text(216, 166, text=status_txt, font=("Segoe UI", 10, "bold"), fill=status_col)
        self.create_text(216, 186, text="18x PZT Piezo Matrix", font=("Segoe UI", 9), fill=mut_col)
        self.create_text(216, 206, text="[Click mat to test step]", font=("Segoe UI", 8, "italic"), fill=mut_col)


class BatteryRingCanvas(tk.Canvas):
    """2x supersampled radial SoC % ring gauge for the Time & Equivalences view."""

    def __init__(self, master, mode="Dark", **kwargs):
        super().__init__(
            master,
            width=128,
            height=128,
            highlightthickness=0,
            bg=pick(PALETTE["card"], mode),
            **kwargs,
        )
        self.mode = mode
        self.soc = 0.0
        self.wh = 0.0
        self._ring_photo = None
        self.redraw()

    def set_mode(self, mode):
        self.mode = mode
        self.configure(bg=pick(PALETTE["card"], mode))
        self.redraw()

    def update_soc(self, soc_pct, wh_stored):
        self.soc = max(0.0, min(100.0, float(soc_pct)))
        self.wh = float(wh_stored)
        self.redraw()

    def redraw(self):
        self.delete("all")
        track_hex = "#D5E4CC" if self.mode == "Light" else "#1B3526"
        txt = pick(PALETTE["text"], self.mode)
        mut = pick(PALETTE["muted"], self.mode)

        scale = 2
        S = 128 * scale
        pad = 14 * scale
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((pad, pad, S - pad, S - pad), outline=hex_to_rgb(track_hex) + (255,), width=11 * scale)

        if self.soc > 0.1:
            col_hex = PALETTE["amber"] if self.soc < 20 else PALETTE["green_bright"]
            col_rgb = hex_to_rgb(col_hex)
            end_deg = int(round(-90 + 360 * (self.soc / 100.0)))
            glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            ImageDraw.Draw(glow).arc((pad, pad, S - pad, S - pad), start=-90, end=end_deg, fill=col_rgb + (130,), width=15 * scale)
            glow = glow.filter(ImageFilter.GaussianBlur(radius=5))
            img = Image.alpha_composite(img, glow)
            ImageDraw.Draw(img).arc(
                (pad, pad, S - pad, S - pad), start=-90, end=end_deg,
                fill=lerp_rgb(col_rgb, (255, 255, 255), 0.15) + (255,), width=11 * scale
            )

        self._ring_photo = ImageTk.PhotoImage(img.resize((128, 128), Image.Resampling.LANCZOS))
        self.create_image(0, 0, anchor="nw", image=self._ring_photo)
        self.create_text(64, 56, text=f"{self.soc:.1f}%", font=("Consolas", 15, "bold"), fill=txt)
        self.create_text(64, 75, text=f"{self.wh:.3f} Wh", font=("Consolas", 9), fill=mut)


def style_treeview(mode="Dark"):
    style = ttk.Style()
    style.theme_use("clam")
    bg = pick(PALETTE["card"], mode)
    fg = pick(PALETTE["text"], mode)
    head_bg = "#E5EFE0" if mode == "Light" else "#10271B"
    head_fg = "#17261B" if mode == "Light" else "#9BE7B4"
    border_col = pick(PALETTE["border"], mode)
    sel_bg = PALETTE["green"]

    style.configure(
        "Eco.Treeview",
        background=bg,
        foreground=fg,
        fieldbackground=bg,
        rowheight=29,
        borderwidth=0,
        relief="flat",
        font=("Segoe UI", 10),
    )
    style.configure(
        "Eco.Treeview.Heading",
        background=head_bg,
        foreground=head_fg,
        bordercolor=border_col,
        relief="flat",
        padding=(6, 7),
        font=("Segoe UI", 9, "bold"),
    )
    style.map("Eco.Treeview", background=[("selected", sel_bg)], foreground=[("selected", "#FFFFFF")])
    style.map("Eco.Treeview.Heading", background=[("active", border_col)])


def configure_tree_zebra(tree, mode="Dark"):
    tree.tag_configure("even", background=pick(PALETTE["row_even"], mode), foreground=pick(PALETTE["text"], mode))
    tree.tag_configure("odd", background=pick(PALETTE["row_odd"], mode), foreground=pick(PALETTE["text"], mode))


def insert_zebra_row(tree, idx, values):
    tag = "even" if idx % 2 == 0 else "odd"
    tree.insert("", "end", values=values, tags=(tag,))


def styled_entry(parent, placeholder="", width=None):
    kw = {
        "placeholder_text": placeholder,
        "fg_color": PALETTE["input_bg"],
        "border_color": PALETTE["border"],
        "text_color": PALETTE["text"],
    }
    if width is not None:
        kw["width"] = width
    return ctk.CTkEntry(parent, **kw)


def styled_option(parent, variable, values, command=None):
    return ctk.CTkOptionMenu(
        parent,
        variable=variable,
        values=values,
        command=command,
        fg_color=PALETTE["green"],
        button_color=PALETTE["green_bright"],
        button_hover_color=PALETTE["green"],
        dropdown_fg_color=PALETTE["card"],
        dropdown_text_color=PALETTE["text"],
    )


def _ctk_icon(kind, size=15, color="#22C55E", light_color=None):
    dark_img = make_icon(kind, size=size, color=color)
    light_img = make_icon(kind, size=size, color=light_color or color)
    return ctk.CTkImage(light_image=light_img, dark_image=dark_img, size=(size, size))


class NeonHorizonCard(tk.Canvas):
    """Clickable Pillow-rendered neon-glass time-horizon card with sparkline silhouette."""

    def __init__(self, master, win_key, title, accent_hex, icon_kind="time", active=False, on_click=None, mode="Dark", **kwargs):
        super().__init__(
            master,
            height=96,
            highlightthickness=0,
            bd=0,
            cursor="hand2" if on_click else "",
            bg=pick(PALETTE["bg"], mode),
            **kwargs,
        )
        self.win_key = win_key
        self.title_txt = title
        self.accent_hex = accent_hex
        self.icon_kind = icon_kind
        self.active = active
        self.mode = mode
        self.val_txt = "0 steps"
        self.sub_txt = "0.00 J • 0.00 mWh"
        self._bg_photo = None
        self._icon_photo = None
        self._last_state = (0, 0, None, None)
        self.bind("<Configure>", self._on_resize)
        if on_click:
            self.bind("<Button-1>", lambda _e: on_click(self.win_key))

    def _on_resize(self, event):
        if event.width > 40 and event.height > 40:
            state = (event.width, event.height, self.mode, self.active)
            if state != self._last_state:
                self._redraw(event.width, event.height)

    def set_mode(self, mode):
        self.mode = mode
        self.configure(bg=pick(PALETTE["bg"], mode))
        self._redraw(self.winfo_width() or 190, self.winfo_height() or 96)

    def set_active(self, active):
        if bool(active) == self.active:
            return
        self.active = bool(active)
        self._redraw(self.winfo_width() or 190, self.winfo_height() or 96)

    def set_values(self, val_text=None, sub_text=None):
        if val_text is not None:
            self.val_txt = val_text
        if sub_text is not None:
            self.sub_txt = sub_text
        if self.find_withtag("val_lbl"):
            self.itemconfigure("val_lbl", text=self.val_txt)
        if self.find_withtag("sub_lbl"):
            self.itemconfigure("sub_lbl", text=self.sub_txt)

    def _redraw(self, w, h):
        self._last_state = (w, h, self.mode, self.active)
        self.delete("all")
        img = render_horizon_card(w, h, self.accent_hex, self.mode, active=self.active, radius=12)
        self._bg_photo = ImageTk.PhotoImage(img)
        self.create_image(0, 0, anchor="nw", image=self._bg_photo)

        ic_img = make_icon(self.icon_kind, size=14, color=self.accent_hex)
        self._icon_photo = ImageTk.PhotoImage(ic_img)
        self.create_image(13, 18, anchor="w", image=self._icon_photo)

        title_col = "#CBE7D2" if self.mode == "Dark" else pick(PALETTE["muted"], self.mode)
        sub_col = "#8BB297" if self.mode == "Dark" else pick(PALETTE["muted"], self.mode)
        val_col = self.accent_hex if not (self.active and self.mode == "Dark") else "#FBBF24"

        self.create_text(33, 18, anchor="w", text=self.title_txt, font=("Segoe UI", 9, "bold"), fill=title_col)
        self.create_text(13, int(h * 0.52), anchor="w", text=self.val_txt, font=("Consolas", 18, "bold"), fill=val_col, tags="val_lbl")
        self.create_text(13, h - 15, anchor="w", text=self.sub_txt, font=("Segoe UI", 9), fill=sub_col, tags="sub_lbl")


class SerialDiagnosticsDrawer(ctk.CTkFrame):
    """Collapsible USB-C serial inspector showing live TX/RX packets, ESP32 prints, and errors."""

    def __init__(self, master, on_send=None, mode="Dark", **kwargs):
        super().__init__(
            master,
            fg_color=PALETTE["card"],
            border_width=1,
            border_color=PALETTE["border"],
            corner_radius=12,
            **kwargs,
        )
        self.on_send = on_send
        self.mode = mode
        self.is_open = False
        self.rx_count = 0
        self.tx_count = 0
        self.last_rx_ts = None
        self._last_age_text = "Last: --"
        self.board_mode = "BENCH"

        self.grid_columnconfigure(0, weight=1)
        self._build_ui()
        self.set_mode(mode)
        self.log_event("info", "INFO", "Diagnostics ready. Connect ESP32 or click Quick Step for offline preview.")

    def _build_ui(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=10, pady=5)

        self.toggle_btn = ctk.CTkButton(
            bar, text="▸ Serial Diagnostics", width=155, height=26, corner_radius=8,
            fg_color=PALETTE["card_soft"], hover_color=PALETTE["sidebar_hover"],
            border_width=1, border_color=PALETTE["border"], text_color=PALETTE["text"],
            font=ctk.CTkFont(size=11, weight="bold"), command=self.toggle,
        )
        self.toggle_btn.pack(side="left")

        self.mode_pill = ctk.CTkLabel(
            bar, text="MODE: BENCH", font=ctk.CTkFont(family="Consolas", size=10, weight="bold"),
            fg_color=PALETTE["card_soft"], text_color=PALETTE["amber"], corner_radius=8, padx=8, pady=2,
        )
        self.mode_pill.pack(side="left", padx=(8, 4))

        self.cnt_pill = ctk.CTkLabel(
            bar, text="RX: 0  |  TX: 0", font=ctk.CTkFont(family="Consolas", size=10),
            text_color=PALETTE["muted"], padx=6,
        )
        self.cnt_pill.pack(side="left", padx=4)

        self.age_pill = ctk.CTkLabel(
            bar, text="Last: --", font=ctk.CTkFont(family="Consolas", size=10),
            text_color=PALETTE["muted"], padx=6,
        )
        self.age_pill.pack(side="left", padx=4)

        ctk.CTkButton(
            bar, text="Clear", width=56, height=24, corner_radius=7,
            fg_color="transparent", hover_color=PALETTE["sidebar_hover"],
            border_width=1, border_color=PALETTE["border"], text_color=PALETTE["muted"],
            font=ctk.CTkFont(size=10, weight="bold"), command=self.clear_log,
        ).pack(side="right", padx=(4, 0))

        ctk.CTkButton(
            bar, text="Ping (?)", width=68, height=24, corner_radius=7,
            fg_color=PALETTE["card_soft"], hover_color=PALETTE["sidebar_hover"],
            border_width=1, border_color=PALETTE["border"], text_color=PALETTE["green_bright"],
            font=ctk.CTkFont(size=10, weight="bold"), command=lambda: self._dispatch("?"),
        ).pack(side="right", padx=4)

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid_columnconfigure(0, weight=1)

        term_wrap = ctk.CTkFrame(self.body, fg_color="transparent")
        term_wrap.grid(row=0, column=0, sticky="ew", padx=10, pady=(2, 6))
        term_wrap.grid_columnconfigure(0, weight=1)

        self.console = tk.Text(
            term_wrap, height=6, wrap="word", relief="flat", borderwidth=0,
            highlightthickness=1, font=("Consolas", 9), state="disabled",
        )
        self.console.grid(row=0, column=0, sticky="ew")
        sb = ctk.CTkScrollbar(term_wrap, command=self.console.yview, height=96)
        sb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        self.console.configure(yscrollcommand=sb.set)

        ctl = ctk.CTkFrame(self.body, fg_color="transparent")
        ctl.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))
        self.cmd_entry = styled_entry(ctl, "Send ESP32 command (e.g. ?, S, M0, M1, R, L0, L1)...")
        self.cmd_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.cmd_entry.bind("<Return>", lambda _e: self._send_from_entry())
        ctk.CTkButton(
            ctl, text="Send", width=68, height=28, corner_radius=8,
            fg_color=PALETTE["green"], hover_color=PALETTE["green_bright"],
            font=ctk.CTkFont(size=11, weight="bold"), command=self._send_from_entry,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            ctl, text="Copy Log", width=78, height=28, corner_radius=8,
            fg_color=PALETTE["card_soft"], hover_color=PALETTE["sidebar_hover"],
            border_width=1, border_color=PALETTE["border"], text_color=PALETTE["text"],
            font=ctk.CTkFont(size=11), command=self.copy_log,
        ).pack(side="left")

    def toggle(self):
        self.set_open(not self.is_open)

    def set_open(self, flag):
        self.is_open = bool(flag)
        if self.is_open:
            self.body.grid(row=1, column=0, sticky="ew")
            self.toggle_btn.configure(text="▾ Serial Diagnostics")
        else:
            self.body.grid_forget()
            self.toggle_btn.configure(text="▸ Serial Diagnostics")

    def set_mode(self, mode):
        self.mode = mode
        bg = "#07120C" if mode == "Dark" else "#F4F8F1"
        fg = "#D7F3DF" if mode == "Dark" else "#17261B"
        bd = "#1B3F2B" if mode == "Dark" else "#C8DAC0"
        self.console.configure(bg=bg, fg=fg, highlightbackground=bd, highlightcolor=bd, insertbackground=fg)
        self.console.tag_configure("ts", foreground="#689176" if mode == "Dark" else "#64748B")
        self.console.tag_configure("tx", foreground="#FBBF24" if mode == "Dark" else "#B45309")
        self.console.tag_configure("rx_data", foreground="#34D399" if mode == "Dark" else "#15803D")
        self.console.tag_configure("rx_cap", foreground="#38BDF8" if mode == "Dark" else "#0369A1")
        self.console.tag_configure("status", foreground="#C084FC" if mode == "Dark" else "#7E22CE")
        self.console.tag_configure("err", foreground="#F87171" if mode == "Dark" else "#B91C1C")
        self.console.tag_configure("raw", foreground="#A7D7B8" if mode == "Dark" else "#334155")
        self.console.tag_configure("info", foreground="#84A98E" if mode == "Dark" else "#475569")

    def set_board_mode(self, board_mode):
        clean = (board_mode or "BENCH").upper()
        self.board_mode = clean
        col = PALETTE["green_bright"] if "TILE" in clean or "M1" in clean else PALETTE["amber"]
        self.mode_pill.configure(text=f"MODE: {clean}", text_color=col)

    def _dispatch(self, cmd):
        if self.on_send:
            self.on_send(cmd)

    def _send_from_entry(self):
        cmd = self.cmd_entry.get().strip()
        if not cmd:
            return
        self.cmd_entry.delete(0, "end")
        self._dispatch(cmd)

    def log_event(self, tag, prefix, text, count_rx=False, count_tx=False):
        import time as _t

        ts = _t.strftime("%H:%M:%S")
        if count_rx:
            self.rx_count += 1
            self.last_rx_ts = _t.monotonic()
        if count_tx:
            self.tx_count += 1
        if count_rx or count_tx:
            self.cnt_pill.configure(text=f"RX: {self.rx_count}  |  TX: {self.tx_count}")
            self.tick_age()

        self.console.configure(state="normal")
        self.console.insert("end", f"[{ts}] ", "ts")
        self.console.insert("end", f"[{prefix}] ", tag)
        self.console.insert("end", f"{text}\n", tag)
        line_count = int(self.console.index("end-1c").split(".")[0])
        if line_count > 160:
            self.console.delete("1.0", f"{line_count - 120}.0")
        self.console.see("end")
        self.console.configure(state="disabled")

    def tick_age(self):
        import time as _t

        if self.last_rx_ts is None:
            txt = "Last: --"
            col = PALETTE["muted"]
        else:
            age = _t.monotonic() - self.last_rx_ts
            col = PALETTE["green_bright"] if age < 3.5 else (PALETTE["amber"] if age < 10.0 else PALETTE["muted"])
            txt = f"Last: {age:.1f}s ago"
        if txt != self._last_age_text:
            self._last_age_text = txt
            self.age_pill.configure(text=txt, text_color=col)

    def clear_log(self):
        self.rx_count = 0
        self.tx_count = 0
        self.last_rx_ts = None
        self.cnt_pill.configure(text="RX: 0  |  TX: 0")
        self.age_pill.configure(text="Last: --", text_color=PALETTE["muted"])
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")

    def copy_log(self):
        txt = self.console.get("1.0", "end").strip()
        if txt:
            self.clipboard_clear()
            self.clipboard_append(txt)


class MeasurementRunsView(ctk.CTkFrame):
    """CRUD + soft-delete + mWh->Joules analytics view for measurement_runs."""

    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.selected_run_id = None
        self._build_ui()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        form = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        form.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        form.grid_columnconfigure((0, 1, 2, 3), weight=1)

        hdr = ctk.CTkFrame(form, fg_color="transparent")
        hdr.grid(row=0, column=0, columnspan=4, sticky="ew", padx=16, pady=(12, 6))
        ctk.CTkLabel(
            hdr, text="  100-Step Benchmark Trial Editor (measurement_runs)",
            image=_ctk_icon("runs", 16, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=PALETTE["text"]
        ).pack(side="left")

        self.comp_var = ctk.StringVar(value="1: PZT-5A Piezo Mat")
        self.op_entry = styled_entry(form, "Operator Name (e.g. L. Britania)")
        self.steps_entry = styled_entry(form, "Steps (100)")
        self.steps_entry.insert(0, "100")
        self.mwh_entry = styled_entry(form, "Energy (mWh)")
        self.mwh_entry.insert(0, "0.20")
        self.volts_entry = styled_entry(form, "Peak Volts (V)")
        self.volts_entry.insert(0, "0.00")
        self.path_var = ctk.StringVar(value="Path A")
        self.status_var = ctk.StringVar(value="Completed")

        self.comp_menu = styled_option(form, self.comp_var, ["No Component"])
        self.path_menu = styled_option(form, self.path_var, ["Path A", "Path B"])
        self.path_menu.configure(fg_color=PALETTE["card_soft"], button_color="#1D442E", text_color=PALETTE["text"])
        self.status_menu = styled_option(form, self.status_var, ["Pending", "Completed", "Invalid"])

        self.comp_menu.grid(row=1, column=0, padx=12, pady=6, sticky="ew")
        self.op_entry.grid(row=1, column=1, padx=12, pady=6, sticky="ew")
        self.steps_entry.grid(row=1, column=2, padx=12, pady=6, sticky="ew")
        self.mwh_entry.grid(row=1, column=3, padx=12, pady=6, sticky="ew")

        self.volts_entry.grid(row=2, column=0, padx=12, pady=6, sticky="ew")
        self.path_menu.grid(row=2, column=1, padx=12, pady=6, sticky="ew")
        self.status_menu.grid(row=2, column=2, padx=12, pady=6, sticky="ew")

        self.preview_lbl = ctk.CTkLabel(
            form, text="Auto-Calc: 0.72 J | 0.0072 J/step",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=PALETTE["gold"]
        )
        self.preview_lbl.grid(row=2, column=3, padx=12, pady=6, sticky="w")
        self.steps_entry.bind("<KeyRelease>", lambda _e: self._update_preview())
        self.mwh_entry.bind("<KeyRelease>", lambda _e: self._update_preview())

        btns = ctk.CTkFrame(form, fg_color="transparent")
        btns.grid(row=3, column=0, columnspan=4, sticky="ew", padx=12, pady=(4, 12))
        ctk.CTkButton(btns, text="+ Create Run", fg_color=PALETTE["amber"], hover_color="#D97706", text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=self._create_run).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Update Selected", fg_color=PALETTE["blue"], hover_color=PALETTE["blue_hover"], text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=self._update_run).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Set Active for Live Telemetry", fg_color=PALETTE["cyan"], hover_color=PALETTE["cyan_hover"], text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=self._set_active).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="× Soft Delete", fg_color=PALETTE["danger"], hover_color="#DC2626", text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=lambda: self._toggle_delete(True)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Restore", fg_color="#475569", hover_color="#64748B", text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=lambda: self._toggle_delete(False)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text=" Export CSV", image=_ctk_icon("download", 14, "#EBF7EE", light_color="#17261B"), compound="left", fg_color=PALETTE["card_soft"], hover_color=PALETTE["sidebar_hover"], border_width=1, border_color=PALETTE["border"], text_color=PALETTE["text"], corner_radius=9, command=self._export_csv).pack(side="right")

        fbar = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=12)
        fbar.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(fbar, text="", image=_ctk_icon("search", 15, "#84A98E")).pack(side="left", padx=(12, 4), pady=8)
        self.search_entry = styled_entry(fbar, "Search operator or component...", width=260)
        self.search_entry.pack(side="left", padx=(0, 8), pady=8)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        self.filter_status = ctk.StringVar(value="ALL")
        styled_option(fbar, self.filter_status, ["ALL", "Pending", "Completed", "Invalid"], command=lambda _v: self.refresh()).pack(side="left", padx=6, pady=8)

        self.show_deleted = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(fbar, text="Show Soft-Deleted", variable=self.show_deleted, fg_color=PALETTE["green_bright"], hover_color=PALETTE["green"], text_color=PALETTE["text"], command=self.refresh).pack(side="left", padx=12, pady=8)

        split = ctk.CTkFrame(self, fg_color="transparent")
        split.grid(row=2, column=0, sticky="nsew")
        split.grid_columnconfigure(0, weight=3)
        split.grid_columnconfigure(1, weight=2)
        split.grid_rowconfigure(0, weight=1)

        tbl_card = ctk.CTkFrame(split, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        tbl_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tbl_card.grid_rowconfigure(1, weight=1)
        tbl_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tbl_card, text="  Runs Log",
            image=_ctk_icon("db", 15, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=PALETTE["text"]
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 4))

        cols = ("run_id", "component", "operator", "steps", "mwh", "joules", "j_step", "peak_v", "path", "status")
        self.tree = ttk.Treeview(tbl_card, columns=cols, show="headings", style="Eco.Treeview")
        for c, w in zip(cols, (48, 128, 88, 46, 52, 54, 58, 54, 52, 68)):
            self.tree.heading(c, text=c.upper())
            self.tree.column(c, width=w, minwidth=40, anchor="center" if c in ("run_id", "steps", "mwh", "joules", "j_step", "peak_v") else "w")
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(10, 0), pady=(2, 10))
        sb = ctk.CTkScrollbar(tbl_card, command=self.tree.yview)
        sb.grid(row=1, column=1, sticky="ns", padx=(2, 8), pady=(2, 10))
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        chart_card = ctk.CTkFrame(split, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        chart_card.grid(row=0, column=1, sticky="nsew")
        ctk.CTkLabel(
            chart_card, text="  Harvested Energy per Run (Joules)",
            image=_ctk_icon("trend", 15, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=PALETTE["text"]
        ).pack(anchor="w", padx=14, pady=(10, 2))
        self.fig = Figure(figsize=(4.2, 3.0), dpi=96)
        self.ax = self.fig.add_subplot(111)
        apply_matplotlib_theme(self.fig, self.ax, "Dark")
        self.ax.set_ylim(-0.05, 0.05)
        self.fig.tight_layout()
        self.canvas = FigureCanvasTkAgg(self.fig, master=chart_card)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=(2, 10))

    def _update_preview(self):
        try:
            j, jps = self.app.db.compute_run_metrics(self.mwh_entry.get(), self.steps_entry.get())
            self.preview_lbl.configure(text=f"Auto-Calc: {j:.2f} J | {jps:.4f} J/step")
        except Exception:
            self.preview_lbl.configure(text="Auto-Calc: invalid input")

    def _get_selected_component_id(self):
        val = self.comp_var.get()
        if ":" in val:
            return int(val.split(":", 1)[0])
        return None

    def _create_run(self):
        if not self.app.db.connected:
            return messagebox.showwarning("PostgreSQL Offline", "Connect to PostgreSQL first.")
        cid = self._get_selected_component_id()
        if cid is None:
            return messagebox.showwarning("Missing Component", "Add a component first.")
        try:
            row = self.app.db.create_run(
                component_id=cid,
                operator_name=self.op_entry.get(),
                steps_count=int(self.steps_entry.get()),
                energy_mwh=float(self.mwh_entry.get()),
                adc_peak_volts=float(self.volts_entry.get() or 0.0),
                charging_path=self.path_var.get(),
                status=self.status_var.get(),
            )
            self.app.active_run_id = row["run_id"]
            self.app.refresh_all()
            self.app.trigger_sia_sync(immediate=True)
        except Exception as exc:
            messagebox.showerror("Validation Error", str(exc))

    def _update_run(self):
        if not self.selected_run_id:
            return messagebox.showinfo("Select Run", "Select a row in the table first.")
        cid = self._get_selected_component_id()
        try:
            self.app.db.update_run(
                self.selected_run_id,
                component_id=cid,
                operator_name=self.op_entry.get(),
                steps_count=int(self.steps_entry.get()),
                energy_mwh=float(self.mwh_entry.get()),
                adc_peak_volts=float(self.volts_entry.get() or 0.0),
                charging_path=self.path_var.get(),
                status=self.status_var.get(),
            )
            self.app.refresh_all()
            self.app.trigger_sia_sync(immediate=True)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def _toggle_delete(self, flag):
        if not self.selected_run_id:
            return
        self.app.db.soft_delete_run(self.selected_run_id, deleted=flag)
        self.app.refresh_all()
        self.app.trigger_sia_sync(immediate=True)

    def _set_active(self):
        if not self.selected_run_id:
            return
        self.app.active_run_id = self.selected_run_id
        self.app.refresh_active_run_label()
        messagebox.showinfo("Active Run Set", f"Live ESP32 telemetry will now log into Run #{self.selected_run_id}.")

    def _export_csv(self):
        if not self.app.db.connected:
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="ecostep_measurement_runs.csv")
        if path:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(self.app.db.export_runs_csv())
            messagebox.showinfo("Exported", f"Saved runs report to:\n{path}")

    def _on_select(self, _evt):
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0], "values")
        self.selected_run_id = int(vals[0])
        self.op_entry.delete(0, "end")
        self.op_entry.insert(0, vals[2])
        self.steps_entry.delete(0, "end")
        self.steps_entry.insert(0, vals[3])
        self.mwh_entry.delete(0, "end")
        self.mwh_entry.insert(0, vals[4])
        self.volts_entry.delete(0, "end")
        self.volts_entry.insert(0, vals[7])
        self.path_var.set(vals[8])
        self.status_var.set(vals[9].replace(" [DEL]", ""))
        self._update_preview()

    def refresh(self):
        mode = ctk.get_appearance_mode()
        configure_tree_zebra(self.tree, mode)
        fg = pick(PALETTE["text"], mode)
        if not self.app.db.connected:
            self.ax.clear()
            apply_matplotlib_theme(self.fig, self.ax, mode)
            self.ax.set_ylim(-0.05, 0.05)
            self.ax.set_ylabel("Joules (J)", color=fg, fontsize=8)
            self.fig.tight_layout()
            self.canvas.draw_idle()
            return

        comps = self.app.db.list_components()
        comp_opts = [f"{c['component_id']}: {c['component_name'][:28]}" for c in comps]
        if comp_opts:
            self.comp_menu.configure(values=comp_opts)
            if self.comp_var.get() not in comp_opts:
                self.comp_var.set(comp_opts[0])

        rows = self.app.db.list_runs(
            include_deleted=self.show_deleted.get(),
            status=self.filter_status.get(),
            search=self.search_entry.get().strip(),
        )
        self.tree.delete(*self.tree.get_children())
        for idx, r in enumerate(rows):
            st = f"{r['status']} [DEL]" if r["is_deleted"] else r["status"]
            insert_zebra_row(
                self.tree, idx,
                (
                    r["run_id"], r["component_name"][:22], r["operator_name"] or "",
                    r["steps_count"], f"{float(r['energy_mwh']):.2f}",
                    f"{float(r['energy_joules']):.2f}", f"{float(r['joules_per_step']):.4f}",
                    f"{float(r['adc_peak_volts']):.2f}", r["charging_path"], st,
                ),
            )

        fg = pick(PALETTE["text"], mode)
        self.ax.clear()
        apply_matplotlib_theme(self.fig, self.ax, mode)
        active = [r for r in rows if not r["is_deleted"]][:8][::-1]
        if active:
            labels = [f"#{r['run_id']}" for r in active]
            vals = [float(r["energy_joules"]) for r in active]
            self.ax.bar(labels, vals, color=PALETTE["green_bright"], edgecolor=PALETTE["emerald_glow"], linewidth=0.9, alpha=0.9)
        else:
            self.ax.set_ylim(-0.05, 0.05)
            self.ax.set_xlim(-2.5, -0.5)
        self.ax.set_ylabel("Joules (J)", color=fg, fontsize=8)
        self.fig.tight_layout()
        self.canvas.draw_idle()


class SignTestsView(ctk.CTkFrame):
    """CRUD view for sign_tests (5V Emergency Evacuation LED Sign Full/Dim verification)."""

    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.selected_test_id = None
        self._build_ui()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        form = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        form.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        form.grid_columnconfigure((0, 1, 2, 3), weight=1)

        ctk.CTkLabel(
            form, text="  5V Emergency Sign Load & Runtime Verification (sign_tests)",
            image=_ctk_icon("bolt", 16, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=PALETTE["text"]
        ).grid(row=0, column=0, columnspan=4, sticky="w", padx=16, pady=(12, 6))

        self.run_var = ctk.StringVar(value="")
        self.mode_var = ctk.StringVar(value="Full")
        self.ma_entry = styled_entry(form, "Load Current (mA)")
        self.ma_entry.insert(0, "25.0")
        self.min_entry = styled_entry(form, "Runtime (minutes)")
        self.min_entry.insert(0, "3.1")
        self.status_var = ctk.StringVar(value="Completed")
        self.avail_var = ctk.BooleanVar(value=True)

        self.run_menu = styled_option(form, self.run_var, ["No Runs"])
        self.mode_menu = styled_option(form, self.mode_var, ["Full", "Dim"], command=lambda _v: self._update_preview())
        self.status_menu = styled_option(form, self.status_var, ["Completed", "Ongoing"])

        self.run_menu.grid(row=1, column=0, padx=12, pady=6, sticky="ew")
        self.mode_menu.grid(row=1, column=1, padx=12, pady=6, sticky="ew")
        self.ma_entry.grid(row=1, column=2, padx=12, pady=6, sticky="ew")
        self.min_entry.grid(row=1, column=3, padx=12, pady=6, sticky="ew")

        self.status_menu.grid(row=2, column=0, padx=12, pady=6, sticky="ew")
        ctk.CTkCheckBox(form, text="Sign Mode Active (is_available)", variable=self.avail_var, fg_color=PALETTE["green_bright"], hover_color=PALETTE["green"], text_color=PALETTE["text"]).grid(row=2, column=1, padx=12, pady=6, sticky="w")
        self.preview_lbl = ctk.CTkLabel(
            form, text="Resistor: 1.5 kΩ | P = 5V × 25.0mA = 125.00 mW",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=PALETTE["gold"]
        )
        self.preview_lbl.grid(row=2, column=2, columnspan=2, padx=12, pady=6, sticky="w")
        self.ma_entry.bind("<KeyRelease>", lambda _e: self._update_preview())

        btns = ctk.CTkFrame(form, fg_color="transparent")
        btns.grid(row=3, column=0, columnspan=4, sticky="ew", padx=12, pady=(4, 12))
        ctk.CTkButton(btns, text="+ Log Sign Test", fg_color=PALETTE["amber"], hover_color="#D97706", text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=self._add_test).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Update Selected", fg_color=PALETTE["blue"], hover_color=PALETTE["blue_hover"], text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=self._update_test).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="× Delete Selected", fg_color=PALETTE["danger"], hover_color="#DC2626", text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=self._delete_test).pack(side="left")

        fbar = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=12)
        fbar.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(fbar, text="Filter Mode:", text_color=PALETTE["muted"]).pack(side="left", padx=(12, 6), pady=8)
        self.filter_mode = ctk.StringVar(value="ALL")
        styled_option(fbar, self.filter_mode, ["ALL", "Full", "Dim"], command=lambda _v: self.refresh()).pack(side="left", padx=6, pady=8)

        tbl_card = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        tbl_card.grid(row=2, column=0, sticky="nsew")
        tbl_card.grid_rowconfigure(1, weight=1)
        tbl_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tbl_card, text="  Sign Verification Log",
            image=_ctk_icon("db", 15, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=PALETTE["text"]
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 4))

        cols = ("test_id", "run_id", "sign_mode", "resistor", "load_ma", "power_mw", "runtime_min", "status", "available")
        self.tree = ttk.Treeview(tbl_card, columns=cols, show="headings", style="Eco.Treeview")
        for c, w in zip(cols, (65, 65, 80, 80, 90, 95, 100, 95, 85)):
            self.tree.heading(c, text=c.upper())
            self.tree.column(c, width=w, anchor="center")
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(10, 0), pady=(2, 10))
        sb = ctk.CTkScrollbar(tbl_card, command=self.tree.yview)
        sb.grid(row=1, column=1, sticky="ns", padx=(2, 8), pady=(2, 10))
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

    def _update_preview(self):
        res = "1.5 kΩ" if self.mode_var.get() == "Full" else "10 kΩ"
        try:
            ma = float(self.ma_entry.get())
            mw = self.app.db.compute_sign_power_mw(ma)
            self.preview_lbl.configure(text=f"Resistor: {res} | P = 5V × {ma:.1f}mA = {mw:.2f} mW")
        except Exception:
            self.preview_lbl.configure(text=f"Resistor: {res} | Invalid current (0-5000 mA)")

    def _add_test(self):
        if not self.app.db.connected:
            return
        val = self.run_var.get()
        if ":" not in val:
            return messagebox.showwarning("Missing Run", "Create a measurement run first.")
        rid = int(val.split(":", 1)[0])
        try:
            self.app.db.add_sign_test(
                run_id=rid,
                sign_mode=self.mode_var.get(),
                load_ma=float(self.ma_entry.get()),
                runtime_minutes=float(self.min_entry.get()),
                status=self.status_var.get(),
                is_available=self.avail_var.get(),
            )
            self.app.refresh_all()
            self.app.trigger_sia_sync(immediate=True)
        except Exception as exc:
            messagebox.showerror("Validation Error", str(exc))

    def _update_test(self):
        if not self.selected_test_id:
            return
        try:
            self.app.db.update_sign_test(
                self.selected_test_id,
                sign_mode=self.mode_var.get(),
                load_ma=float(self.ma_entry.get()),
                runtime_minutes=float(self.min_entry.get()),
                status=self.status_var.get(),
                is_available=self.avail_var.get(),
            )
            self.app.refresh_all()
            self.app.trigger_sia_sync(immediate=True)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def _delete_test(self):
        if not self.selected_test_id:
            return
        tid = self.selected_test_id
        self.app.db.delete_sign_test(tid)
        self.selected_test_id = None
        self.app.refresh_all()
        self.app.sia_sync.delete_remote_sign_test_async(tid)

    def _on_select(self, _evt):
        sel = self.tree.selection()
        if not sel:
            return
        v = self.tree.item(sel[0], "values")
        self.selected_test_id = int(v[0])
        self.mode_var.set(v[2])
        self.ma_entry.delete(0, "end")
        self.ma_entry.insert(0, v[4])
        self.min_entry.delete(0, "end")
        self.min_entry.insert(0, v[6])
        self.status_var.set(v[7])
        self.avail_var.set(v[8] == "True")
        self._update_preview()

    def refresh(self):
        if not self.app.db.connected:
            return
        configure_tree_zebra(self.tree, ctk.get_appearance_mode())
        runs = self.app.db.list_runs(include_deleted=False)
        opts = [f"{r['run_id']}: {r['operator_name']} ({r['charging_path']})" for r in runs]
        if opts:
            self.run_menu.configure(values=opts)
            if self.run_var.get() not in opts:
                self.run_var.set(opts[0])

        rows = self.app.db.list_sign_tests(sign_mode=self.filter_mode.get())
        self.tree.delete(*self.tree.get_children())
        for idx, r in enumerate(rows):
            insert_zebra_row(
                self.tree, idx,
                (
                    r["test_id"], r["run_id"], r["sign_mode"], r["resistor_value"],
                    f"{float(r['load_ma']):.2f}", f"{float(r['power_mw']):.2f}",
                    f"{float(r['runtime_minutes']):.2f}", r["status"], str(r["is_available"]),
                ),
            )


class ComponentsView(ctk.CTkFrame):
    """CRUD view for components (technical specs & inspection status; no pricing)."""

    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.selected_comp_id = None
        self._build_ui()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        form = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        form.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        form.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(
            form, text="  Project Asset & Component Inventory (components — Functional Specs Only)",
            image=_ctk_icon("cube", 16, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=PALETTE["text"]
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(12, 6))

        self.name_entry = styled_entry(form, "Component Name")
        self.cat_var = ctk.StringVar(value="Electronics")
        self.qty_entry = styled_entry(form, "Quantity (1)")
        self.qty_entry.insert(0, "1")
        self.spec_entry = styled_entry(form, "Technical Specifications / Ratings")
        self.source_entry = styled_entry(form, "Source / Configuration Notes")
        self.insp_var = ctk.StringVar(value="Passed")

        self.name_entry.grid(row=1, column=0, padx=12, pady=6, sticky="ew")
        styled_option(form, self.cat_var, ["Structure", "Drive", "Electronics", "Storage"]).grid(row=1, column=1, padx=12, pady=6, sticky="ew")
        self.qty_entry.grid(row=1, column=2, padx=12, pady=6, sticky="ew")

        self.spec_entry.grid(row=2, column=0, padx=12, pady=6, sticky="ew")
        self.source_entry.grid(row=2, column=1, padx=12, pady=6, sticky="ew")
        styled_option(form, self.insp_var, ["Passed", "Pending", "Replace"]).grid(row=2, column=2, padx=12, pady=6, sticky="ew")

        btns = ctk.CTkFrame(form, fg_color="transparent")
        btns.grid(row=3, column=0, columnspan=3, sticky="ew", padx=12, pady=(4, 12))
        ctk.CTkButton(btns, text="+ Add Component", fg_color=PALETTE["green_bright"], hover_color=PALETTE["green"], text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=self._add_comp).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text=" Update Selected", image=_ctk_icon("pencil", 13, "#FFFFFF"), compound="left", fg_color=PALETTE["blue"], hover_color=PALETTE["blue_hover"], text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=self._update_comp).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text=" Delete Selected", image=_ctk_icon("trash", 13, "#FFFFFF"), compound="left", fg_color=PALETTE["danger"], hover_color="#DC2626", text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), corner_radius=9, command=self._del_comp).pack(side="left")

        fbar = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=12)
        fbar.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(fbar, text="", image=_ctk_icon("search", 15, "#84A98E")).pack(side="left", padx=(12, 4), pady=8)
        self.search_entry = styled_entry(fbar, "Search components...", width=240)
        self.search_entry.pack(side="left", padx=(0, 8), pady=8)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        self.filter_cat = ctk.StringVar(value="ALL")
        self.filter_insp = ctk.StringVar(value="ALL")
        styled_option(fbar, self.filter_cat, ["ALL", "Structure", "Drive", "Electronics", "Storage"], command=lambda _v: self.refresh()).pack(side="left", padx=6, pady=8)
        styled_option(fbar, self.filter_insp, ["ALL", "Passed", "Pending", "Replace"], command=lambda _v: self.refresh()).pack(side="left", padx=6, pady=8)
        ctk.CTkButton(
            fbar, text=" Clear Filters", image=_ctk_icon("refresh", 13, "#EBF7EE", light_color="#17261B"), compound="left",
            width=112, height=28, corner_radius=8,
            fg_color=PALETTE["card_soft"], hover_color=PALETTE["sidebar_hover"],
            border_width=1, border_color=PALETTE["border"], text_color=PALETTE["text"],
            font=ctk.CTkFont(size=11, weight="bold"), command=self._clear_filters
        ).pack(side="right", padx=12, pady=8)

        tbl_card = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        tbl_card.grid(row=2, column=0, sticky="nsew")
        tbl_card.grid_rowconfigure(1, weight=1)
        tbl_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tbl_card, text="  Component Specification Ledger",
            image=_ctk_icon("db", 15, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=PALETTE["text"]
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 4))

        cols = ("id", "component_name", "category", "specification", "qty", "source_notes", "inspection")
        self.tree = ttk.Treeview(tbl_card, columns=cols, show="headings", style="Eco.Treeview")
        for c, w in zip(cols, (45, 220, 95, 270, 50, 180, 85)):
            self.tree.heading(c, text=c.upper())
            self.tree.column(c, width=w, anchor="center" if c in ("id", "qty", "inspection") else "w")
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(10, 0), pady=(2, 10))
        sb = ctk.CTkScrollbar(tbl_card, command=self.tree.yview)
        sb.grid(row=1, column=1, sticky="ns", padx=(2, 8), pady=(2, 10))
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

    def set_mode(self, mode):
        configure_tree_zebra(self.tree, mode)

    def _clear_filters(self):
        self.search_entry.delete(0, "end")
        self.filter_cat.set("ALL")
        self.filter_insp.set("ALL")
        self.refresh()

    def _add_comp(self):
        if not self.app.db.connected:
            return
        try:
            self.app.db.add_component(
                self.name_entry.get(), self.cat_var.get(), self.spec_entry.get(),
                int(self.qty_entry.get()), self.source_entry.get(), self.insp_var.get(),
            )
            self.app.refresh_all()
            self.app.trigger_sia_sync(immediate=True)
        except Exception as exc:
            messagebox.showerror("Validation Error", str(exc))

    def _update_comp(self):
        if not self.selected_comp_id:
            return
        try:
            self.app.db.update_component(
                self.selected_comp_id, self.name_entry.get(), self.cat_var.get(),
                self.spec_entry.get(), int(self.qty_entry.get()),
                self.source_entry.get(), self.insp_var.get(),
            )
            self.app.refresh_all()
            self.app.trigger_sia_sync(immediate=True)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def _del_comp(self):
        if not self.selected_comp_id:
            return
        try:
            cid = self.selected_comp_id
            self.app.db.delete_component(cid)
            self.selected_comp_id = None
            self.app.refresh_all()
            self.app.sia_sync.delete_remote_component_async(cid)
        except Exception as exc:
            messagebox.showerror("Cannot Delete", f"Component is referenced by existing runs.\n{exc}")

    def _on_select(self, _evt):
        sel = self.tree.selection()
        if not sel:
            return
        v = self.tree.item(sel[0], "values")
        self.selected_comp_id = int(v[0])
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, v[1])
        self.cat_var.set(v[2])
        self.spec_entry.delete(0, "end")
        self.spec_entry.insert(0, v[3])
        self.qty_entry.delete(0, "end")
        self.qty_entry.insert(0, v[4])
        self.source_entry.delete(0, "end")
        self.source_entry.insert(0, v[5])
        self.insp_var.set(v[6])

    def refresh(self):
        if not self.app.db.connected:
            return
        configure_tree_zebra(self.tree, ctk.get_appearance_mode())
        rows = self.app.db.list_components(
            category=self.filter_cat.get(),
            status=self.filter_insp.get(),
            search=self.search_entry.get().strip(),
        )
        self.tree.delete(*self.tree.get_children())
        for idx, r in enumerate(rows):
            insert_zebra_row(
                self.tree, idx,
                (
                    r["component_id"], r["component_name"], r["category"],
                    r["specification"], r["quantity"], r["source_notes"] or "",
                    r["inspection_status"],
                ),
            )


class TimeAnalyticsView(ctk.CTkFrame):
    """Clickable horizon counters (1h/10h/24h/48h/7d), radial Battery SoC, Loads & Equivalences."""

    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.current_window = "24h"
        self.usb_loads = 0
        self.led_12v_on = False
        self.sign_mode = "Dim"
        self.battery_cap_wh = 10.0
        self._build_ui()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Row 0: 5 Clickable Neon Horizon Counter Cards with sparklines
        cards_row = ctk.CTkFrame(self, fg_color="transparent")
        cards_row.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        cards_row.grid_columnconfigure((0, 1, 2, 3, 4), weight=1)

        self.period_cards = {}
        specs = [
            ("1h", "LAST 1 HOUR", PALETTE["green_bright"], "hourglass"),
            ("10h", "10H QCU SHIFT", PALETTE["green_bright"], "calendar"),
            ("24h", "1 DAY (24H)", PALETTE["amber"], "calendar"),
            ("48h", "2 DAYS (48H)", PALETTE["teal"], "calendar"),
            ("7d", "1 WEEK (7D)", PALETTE["purple"], "calendar"),
        ]
        for idx, (key, title, accent, icon_k) in enumerate(specs):
            card = NeonHorizonCard(
                cards_row, key, title, accent, icon_kind=icon_k,
                active=(key == self.current_window), on_click=self.set_window, mode="Dark",
            )
            card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 5, 0 if idx == 4 else 5))
            self.period_cards[key] = card

        # Row 1: Chart + Battery Ring & Loads
        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        mid.grid_columnconfigure(0, weight=3)
        mid.grid_columnconfigure(1, weight=2)
        mid.grid_rowconfigure(0, weight=1)

        chart_card = ctk.CTkFrame(mid, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        chart_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        chart_card.grid_rowconfigure(1, weight=1)
        chart_card.grid_columnconfigure(0, weight=1)

        head = ctk.CTkFrame(chart_card, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))
        ctk.CTkLabel(
            head, text="  Time-Based Power & Footstep Horizon",
            image=_ctk_icon("trend", 15, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=PALETTE["text"]
        ).pack(side="left")

        btn_bar = ctk.CTkFrame(head, fg_color="transparent")
        btn_bar.pack(side="right")
        self.win_btns = {}
        for w in ("1h", "10h", "24h", "48h", "7d"):
            b = ctk.CTkButton(
                btn_bar, text=w.upper(), width=44, height=26, corner_radius=8,
                fg_color=PALETTE["green"] if w == self.current_window else "transparent",
                border_width=1, border_color=PALETTE["border"],
                text_color="#FFFFFF" if w == self.current_window else PALETTE["text"],
                command=lambda win=w: self.set_window(win),
            )
            b.pack(side="left", padx=2)
            self.win_btns[w] = b

        self.fig = Figure(figsize=(5.6, 3.0), dpi=96)
        self.ax = self.fig.add_subplot(111)
        self.ax2 = self.ax.twinx()
        apply_matplotlib_theme(self.fig, self.ax, "Dark", ax2=self.ax2)
        self.ax2.grid(False)
        self.ax2.yaxis.set_label_position("right")
        self.ax2.yaxis.tick_right()
        self.fig.tight_layout()
        self.canvas = FigureCanvasTkAgg(self.fig, master=chart_card)
        self.canvas.get_tk_widget().grid(row=1, column=0, sticky="nsew", padx=10, pady=(2, 6))

        seed_row = ctk.CTkFrame(chart_card, fg_color="transparent")
        seed_row.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 10))
        self.window_sum_lbl = ctk.CTkLabel(seed_row, text="Window total: 0 steps • 0.00 J", font=ctk.CTkFont(size=11), text_color=PALETTE["muted"])
        self.window_sum_lbl.pack(side="left")
        ctk.CTkButton(seed_row, text=" Clear Demo", image=_ctk_icon("trash", 12, "#EBF7EE", light_color="#17261B"), compound="left", width=98, height=27, corner_radius=8, fg_color=PALETTE["card_soft"], hover_color=PALETTE["sidebar_hover"], border_width=1, border_color=PALETTE["border"], text_color=PALETTE["text"], command=self._clear_demo).pack(side="right", padx=(6, 0))
        ctk.CTkButton(seed_row, text="▶ Seed 7-Day Demo", width=132, height=27, corner_radius=8, fg_color=PALETTE["green"], hover_color=PALETTE["green_bright"], text_color="#FFFFFF", font=ctk.CTkFont(weight="bold"), command=self._seed_demo).pack(side="right")

        load_card = ctk.CTkFrame(mid, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        load_card.grid(row=0, column=1, sticky="nsew")

        ctk.CTkLabel(
            load_card, text="  Projected Bank & Connected Loads (Scale Sim)",
            image=_ctk_icon("bolt", 15, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=PALETTE["text"]
        ).pack(anchor="w", padx=16, pady=(12, 4))

        # Top Battery Ring + Cadence/Cap side-by-side
        ring_row = ctk.CTkFrame(load_card, fg_color="transparent")
        ring_row.pack(fill="x", padx=12, pady=2)
        self.batt_ring = BatteryRingCanvas(ring_row, mode="Dark")
        self.batt_ring.pack(side="left", padx=(0, 8))

        cap_col = ctk.CTkFrame(ring_row, fg_color="transparent")
        cap_col.pack(side="left", fill="both", expand=True, pady=8)
        self.cadence_lbl = ctk.CTkLabel(cap_col, text="Cadence: 0.0 spm", font=ctk.CTkFont(size=12, weight="bold"), text_color=PALETTE["amber"])
        self.cadence_lbl.pack(anchor="w", pady=(4, 6))
        ctk.CTkLabel(cap_col, text="Buffer Cap (Wh):", font=ctk.CTkFont(size=11), text_color=PALETTE["muted"]).pack(anchor="w")
        cap_inputs = ctk.CTkFrame(cap_col, fg_color="transparent")
        cap_inputs.pack(fill="x", pady=4)
        self.cap_entry = styled_entry(cap_inputs, "10.0", width=70)
        self.cap_entry.insert(0, "10.0")
        self.cap_entry.pack(side="left", padx=(0, 6))
        ctk.CTkButton(cap_inputs, text="Set", width=48, height=26, fg_color=PALETTE["green"], command=self._apply_cap).pack(side="left")

        usb_box = ctk.CTkFrame(load_card, fg_color=PALETTE["card_soft"], corner_radius=10)
        usb_box.pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(usb_box, text="5V USB Phone Chargers (2.5 W / phone)", font=ctk.CTkFont(size=11, weight="bold"), text_color=PALETTE["text"]).pack(anchor="w", padx=10, pady=(8, 4))
        self.usb_seg = ctk.CTkSegmentedButton(
            usb_box, values=["0", "1", "2", "3", "4"], command=self._on_usb_change,
            fg_color=PALETTE["card"], selected_color=PALETTE["green"], unselected_color=PALETTE["card"], text_color=PALETTE["text"]
        )
        self.usb_seg.set("0")
        self.usb_seg.pack(fill="x", padx=10, pady=(0, 8))

        sw_box = ctk.CTkFrame(load_card, fg_color=PALETTE["card_soft"], corner_radius=10)
        sw_box.pack(fill="x", padx=14, pady=4)
        self.led12_sw = ctk.CTkSwitch(sw_box, text="12V Campus Pathway LED (3.0 W)", text_color=PALETTE["text"], progress_color=PALETTE["amber"], command=self._on_loads_update)
        self.led12_sw.pack(anchor="w", padx=10, pady=(8, 4))
        self.sign_seg = ctk.CTkSegmentedButton(
            sw_box, values=["Dim (10kΩ)", "Full (1.5kΩ)"], command=self._on_sign_change,
            fg_color=PALETTE["card"], selected_color=PALETTE["amber"], unselected_color=PALETTE["card"], text_color=PALETTE["text"]
        )
        self.sign_seg.set("Dim (10kΩ)")
        self.sign_seg.pack(fill="x", padx=10, pady=(2, 8))

        self.load_draw_lbl = ctk.CTkLabel(load_card, text="Total Output Draw: 17.5 mW (3.5 mA)", font=ctk.CTkFont(family="Consolas", size=12, weight="bold"), text_color=PALETTE["text"])
        self.load_draw_lbl.pack(anchor="w", padx=16, pady=(4, 10))

        # Row 2: Device Equivalence Calculator (Neon-glass cards + Calculate button)
        eq_card = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_width=1, border_color=PALETTE["border"], corner_radius=14)
        eq_card.grid(row=2, column=0, sticky="ew")
        eq_card.grid_columnconfigure((0, 1, 2, 3), weight=1)

        eq_head = ctk.CTkFrame(eq_card, fg_color="transparent")
        eq_head.grid(row=0, column=0, columnspan=4, sticky="ew", padx=14, pady=(8, 4))
        ctk.CTkLabel(
            eq_head, text="  Device Equivalence Calculator",
            image=_ctk_icon("calc", 15, "#22C55E"), compound="left",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=PALETTE["text"]
        ).pack(side="left")
        ctk.CTkButton(
            eq_head, text=" Calculate", image=_ctk_icon("calc", 13, "#FFFFFF"), compound="left",
            width=98, height=26, corner_radius=8, fg_color=PALETTE["green"], hover_color=PALETTE["green_bright"],
            text_color="#FFFFFF", font=ctk.CTkFont(size=11, weight="bold"), command=self._apply_cap,
        ).pack(side="right")

        self.eq_phone = self._make_eq_box(eq_card, 0, "4,000 mAh SMARTPHONE", "0.00%", "0.000 full 15.4 Wh charges", PALETTE["green_bright"], "phone")
        self.eq_talk = self._make_eq_box(eq_card, 1, "EMERGENCY TALK-TIME", "0.0 min", "At 1.2 W cellular draw", PALETTE["amber"], "live")
        self.eq_sign = self._make_eq_box(eq_card, 2, "5V EVACUATION SIGN", "0.0 min", "Full (1.5kΩ): 0.0 min", PALETTE["purple"], "bolt")
        self.eq_led12 = self._make_eq_box(eq_card, 3, "12V PATHWAY LAMP", "0.0 min", "At 3.0 W campus LED load", PALETTE["green_bright"], "lamp")
        self.eq_cards = (self.eq_phone, self.eq_talk, self.eq_sign, self.eq_led12)

    def _make_eq_box(self, parent, col, title, val, sub, accent, icon_kind):
        card = NeonKpiCard(parent, title, "SIM", val, sub, accent, icon_kind=icon_kind, mode="Dark", height=86)
        card.grid(row=1, column=col, sticky="ew", padx=(12 if col == 0 else 6, 12 if col == 3 else 6), pady=(0, 10))
        return card

    def set_mode(self, mode):
        self.batt_ring.set_mode(mode)
        for c in self.period_cards.values():
            c.set_mode(mode)
        for c in self.eq_cards:
            c.set_mode(mode)

    def set_window(self, win):
        self.current_window = win
        mode = ctk.get_appearance_mode()
        for k, b in self.win_btns.items():
            active = k == win
            b.configure(
                fg_color=PALETTE["green"] if active else "transparent",
                text_color="#FFFFFF" if active else pick(PALETTE["text"], mode),
            )
        for k, c in self.period_cards.items():
            c.set_active(k == win)
        self.refresh()

    def _apply_cap(self):
        try:
            self.battery_cap_wh = max(0.5, min(200.0, float(self.cap_entry.get())))
        except ValueError:
            self.battery_cap_wh = 10.0
        self.refresh()

    def _on_usb_change(self, val):
        self.usb_loads = int(val)
        self.refresh()

    def _on_sign_change(self, val):
        self.sign_mode = "Full" if "Full" in val else "Dim"
        if self.app.worker.connected:
            self.app.worker.send_command("L1" if self.sign_mode == "Full" else "L0")
        self.refresh()

    def _on_loads_update(self):
        self.led_12v_on = bool(self.led12_sw.get())
        self.refresh()

    def _seed_demo(self):
        if not self.app.db.connected:
            return messagebox.showwarning("PostgreSQL Offline", "Connect to PostgreSQL first.")
        cnt = self.app.db.seed_demo_7d()
        self.app.refresh_all()
        self.app.trigger_sia_sync(immediate=True)
        messagebox.showinfo("7-Day Demo Seeded", f"Inserted {cnt} realistic QCU campus step entries across 7 days.")

    def _clear_demo(self):
        if not self.app.db.connected:
            return
        demo_ids = self.app.db.list_demo_sia_run_ids()
        deleted = self.app.db.clear_demo_data()
        self.app.refresh_all()
        self.app.sia_sync.delete_remote_runs_async(demo_ids)
        messagebox.showinfo("Demo Cleared", f"Removed {deleted} 'Demo Shift Sim' runs.")

    def refresh(self):
        mode = ctk.get_appearance_mode()
        self.set_mode(mode)
        if not self.app.db.connected:
            fg = pick(PALETTE["text"], mode)
            self.ax.clear()
            self.ax2.clear()
            apply_matplotlib_theme(self.fig, self.ax, mode, ax2=self.ax2)
            self.ax2.grid(False)
            self.ax2.yaxis.set_label_position("right")
            self.ax2.yaxis.tick_right()
            self.ax.set_ylabel("Energy (J)", color=PALETTE["green_bright"], fontsize=9)
            self.ax2.set_ylabel("Footsteps", color=PALETTE["amber"], fontsize=9)
            self.ax.set_title(f"Power & Footstep Generation ({self.current_window.upper()})", color=fg, fontsize=10)
            self.fig.tight_layout()
            self.canvas.draw_idle()
            return

        periods = self.app.db.get_period_counters()
        for k, card in self.period_cards.items():
            d = periods[k]
            card.set_values(f"{d['steps']:,} steps", f"{d['joules']:.2f} J • {d['mwh']:.2f} mWh")

        summary = self.app.db.get_dashboard_summary()
        cadence = self.app.db.get_cadence_spm(minutes=5)
        eq = analytics.compute_battery_and_equivalences(
            summary["total_joules"],
            battery_cap_wh=self.battery_cap_wh,
            usb_loads=self.usb_loads,
            led_12v_on=self.led_12v_on,
            sign_mode=self.sign_mode,
        )

        self.batt_ring.update_soc(eq["soc_pct"], eq["wh_stored"])
        self.cadence_lbl.configure(text=f"Cadence: {cadence:.1f} spm")
        self.load_draw_lbl.configure(text=f"Total Output Draw: {eq['load_mw']:.1f} mW ({eq['load_ma']:.1f} mA)")

        self.eq_phone.set_values(f"{eq['phone_4000mah_pct']:.2f}%", f"{eq['phones_full_count']:.3f} full 15.4 Wh charges")
        self.eq_talk.set_values(f"{eq['emergency_talk_min']:.1f} min", "At 1.2 W cellular draw")
        self.eq_sign.set_values(f"{eq['sign_dim_runtime_min']:.1f} min (Dim)", f"Full (1.5kΩ): {eq['sign_full_runtime_min']:.1f} min")
        self.eq_led12.set_values(f"{eq['led_12v_runtime_min']:.1f} min", "At 3.0 W campus LED load")

        ts = self.app.db.get_timeseries(self.current_window)
        self.window_sum_lbl.configure(text=f"Window ({ts['window'].upper()}) total: {ts['total_steps']:,} steps • {ts['total_joules']:.2f} J")

        fg = pick(PALETTE["text"], mode)
        for k, b in self.win_btns.items():
            active = k == self.current_window
            b.configure(
                fg_color=PALETTE["green"] if active else "transparent",
                text_color="#FFFFFF" if active else fg,
            )

        self.ax.clear()
        self.ax2.clear()
        apply_matplotlib_theme(self.fig, self.ax, mode, ax2=self.ax2)
        self.ax2.grid(False)
        self.ax2.yaxis.set_label_position("right")
        self.ax2.yaxis.tick_right()

        x = list(range(len(ts["labels"])))
        b1 = self.ax.bar(x, ts["joules"], color=PALETTE["green_bright"], edgecolor=PALETTE["emerald_glow"], linewidth=0.8, alpha=0.82, label="Energy (J)")
        l1 = self.ax2.plot(x, ts["steps"], color=PALETTE["amber"], marker="o", markersize=3.5, linewidth=1.9, label=f"Footsteps ({ts['window'].upper()})")

        step_tick = max(1, len(x) // 6)
        self.ax.set_xticks(x[::step_tick])
        self.ax.set_xticklabels(ts["labels"][::step_tick], rotation=0)
        self.ax.set_ylabel("Energy (J)", color=PALETTE["green_bright"], fontsize=9)
        self.ax2.set_ylabel("Footsteps", color=PALETTE["amber"], fontsize=9)
        self.ax.set_title(f"Power & Footstep Generation ({ts['window'].upper()})", color=fg, fontsize=10)
        handles = [b1] + l1
        labels_leg = [h.get_label() for h in handles]
        self.ax.legend(handles, labels_leg, loc="upper right", frameon=False, labelcolor=fg, fontsize=8, ncol=2)
        self.fig.tight_layout()
        self.canvas.draw_idle()
