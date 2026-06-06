"""Widgets reutilizables del visor."""

from typing import Callable, List, Optional

import tkinter as tk

import customtkinter as ctk

from foscam.audio_gate import METER_DB_MAX, METER_DB_MIN, db_to_meter_ratio
from foscam.ui import theme as th


class GlassPanel(ctk.CTkFrame):
    """Panel HUD semitransparente (simulado con hex glass)."""

    def __init__(self, master, *, corner_radius: int = th.RADIUS_LG, **kwargs):
        panel = th.overlay_panel_kwargs(corner_radius=corner_radius)
        panel.update(kwargs)
        super().__init__(master, **panel)


class Badge(ctk.CTkLabel):
    """Etiqueta de estado con fondo semántico."""

    _KINDS = {
        "neutral": (th.TEXT_MUTED, th.BADGE_NEUTRAL_BG),
        "open": (th.GATE_OPEN, th.BADGE_OPEN_BG),
        "closed": (th.GATE_CLOSED, th.BADGE_CLOSED_BG),
        "alarm": (th.STATE_ALARM, th.BADGE_ALARM_BG),
        "ok": (th.STATE_OK, th.BADGE_OK_BG),
        "live": (th.STATE_LIVE, th.BADGE_OPEN_BG),
    }

    def __init__(self, master, text: str = "N/D", kind: str = "neutral", **kwargs):
        fg, bg = self._KINDS.get(kind, self._KINDS["neutral"])
        super().__init__(
            master,
            text=text,
            font=th.small_font(),
            text_color=fg,
            fg_color=bg,
            corner_radius=th.RADIUS_SM,
            padx=8,
            pady=2,
            **kwargs,
        )

    def set_kind(self, text: str, kind: str = "neutral") -> None:
        fg, bg = self._KINDS.get(kind, self._KINDS["neutral"])
        self.configure(text=text, text_color=fg, fg_color=bg)


class IconButton(ctk.CTkButton):
    """Botón con tooltip al pasar el ratón."""

    def __init__(self, master, *, tooltip: str = "", **kwargs):
        super().__init__(master, **kwargs)
        self._tooltip_text = tooltip
        self._tip_win: Optional[tk.Toplevel] = None
        if tooltip:
            self.bind("<Enter>", self._show_tip, add="+")
            self.bind("<Leave>", self._hide_tip, add="+")

    def _show_tip(self, _event=None) -> None:
        if not self._tooltip_text or self._tip_win is not None:
            return
        try:
            x = self.winfo_rootx() + 8
            y = self.winfo_rooty() + self.winfo_height() + 4
            self._tip_win = tw = tk.Toplevel(self)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            lbl = tk.Label(
                tw,
                text=self._tooltip_text,
                bg=th.CHROME_BG,
                fg=th.TEXT,
                font=(th.font_family(), 10),
                padx=6,
                pady=3,
                relief=tk.SOLID,
                borderwidth=1,
            )
            lbl.pack()
        except tk.TclError:
            self._tip_win = None

    def _hide_tip(self, _event=None) -> None:
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except tk.TclError:
                pass
            self._tip_win = None


class TabBar(ctk.CTkFrame):
    """Barra de pestañas sobre CTkSegmentedButton."""

    TAB_IDS = ("monitor", "audio", "motion", "advanced")
    TAB_LABELS = {
        "monitor": "Monitor",
        "audio": "Audio",
        "motion": "Mov.",
        "advanced": "Adv.",
    }

    def __init__(
        self,
        master,
        *,
        initial: str = "monitor",
        on_change: Optional[Callable[[str], None]] = None,
        **kwargs,
    ):
        super().__init__(master, fg_color="transparent", **kwargs)
        self._on_change = on_change
        self._current = initial if initial in self.TAB_IDS else "monitor"
        labels = [self.TAB_LABELS[t] for t in self.TAB_IDS]
        self._seg = ctk.CTkSegmentedButton(
            self,
            values=labels,
            command=self._on_segment,
            font=th.caption_font(),
            height=28,
        )
        self._seg.pack(fill=tk.X)
        self._seg.set(self.TAB_LABELS[self._current])

    def _on_segment(self, label: str) -> None:
        for tab_id, tab_label in self.TAB_LABELS.items():
            if tab_label == label:
                self._current = tab_id
                if self._on_change:
                    self._on_change(tab_id)
                return

    @property
    def current(self) -> str:
        return self._current

    def select(self, tab_id: str) -> None:
        if tab_id not in self.TAB_IDS:
            return
        self._current = tab_id
        self._seg.set(self.TAB_LABELS[tab_id])


class StatusToast:
    """Mensajes efímeros en la barra de estado."""

    _COLORS = {
        "info": th.TEXT,
        "success": th.SUCCESS,
        "warning": th.WARNING,
        "error": th.DANGER,
    }

    def __init__(self, root: tk.Misc, status_var: tk.StringVar, status_label: ctk.CTkLabel):
        self._root = root
        self._status_var = status_var
        self._status_label = status_label
        self._baseline = status_var.get()
        self._after_id: Optional[str] = None

    def set_baseline(self, text: str) -> None:
        self._baseline = text
        if self._after_id is None:
            self._status_var.set(text)

    def show(self, message: str, level: str = "info", ms: int = 3500) -> None:
        if self._after_id is not None:
            try:
                self._root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        color = self._COLORS.get(level, th.TEXT)
        self._status_var.set(message)
        try:
            self._status_label.configure(text_color=color)
        except tk.TclError:
            pass
        self._after_id = self._root.after(ms, self._restore)

    def _restore(self) -> None:
        self._after_id = None
        self._status_var.set(self._baseline)
        try:
            self._status_label.configure(text_color=th.TEXT)
        except tk.TclError:
            pass


class StatusPill(ctk.CTkFrame):
    """Indicador de estado de conexión."""

    _STYLES = {
        "connecting": (th.WARNING, "Conectando"),
        "live": (th.STATE_LIVE, "En vivo"),
        "error": (th.DANGER, "Error"),
        "offline": (th.TEXT_MUTED, "Desconectado"),
        "reconnecting": (th.WARNING, "Reconectando"),
    }

    def __init__(self, master, *, compact: bool = False, **kwargs):
        if compact:
            panel = dict(fg_color="transparent", corner_radius=th.RADIUS_LG, border_width=0)
        else:
            panel = th.chrome_panel_kwargs(corner_radius=th.RADIUS_LG)
        panel.update(kwargs)
        super().__init__(master, **panel)
        self._dot = ctk.CTkLabel(self, text="●", width=16, font=ctk.CTkFont(size=14))
        self._dot.pack(side=tk.LEFT, padx=(10, 4), pady=6)
        self._label = ctk.CTkLabel(
            self, text="Conectando", font=th.small_font(), text_color=th.TEXT,
        )
        self._label.pack(side=tk.LEFT, padx=(0, 10), pady=6)
        self.set_state("connecting")

    def set_state(self, state: str) -> None:
        color, text = self._STYLES.get(state, self._STYLES["connecting"])
        self._dot.configure(text_color=color)
        self._label.configure(text=text, text_color=th.TEXT)


class SectionCard(ctk.CTkFrame):
    def __init__(self, master, title: str, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        ctk.CTkLabel(self, text=title, font=th.section_font(), text_color=th.ACCENT).pack(
            anchor=tk.W, padx=th.SPACE_M, pady=(th.SPACE_S, th.SPACE_XS),
        )
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill=tk.X, padx=th.SPACE_M, pady=(0, th.SPACE_M))


class VuMeter(ctk.CTkFrame):
    """Medidor de nivel audio con línea de umbral."""

    def __init__(self, master, width=None, height=None, **kwargs):
        if width is None or height is None:
            dw, dh = th.audio_meter_size()
            width = dw if width is None else width
            height = dh if height is None else height
        super().__init__(master, fg_color="transparent", **kwargs)
        self._meter_w = width
        self._meter_h = height
        self._gate_db = -38.0
        self._enabled = True
        self.canvas = ctk.CTkCanvas(
            self, width=width, height=height, bg=th.VU_TRACK,
            highlightthickness=0, bd=0,
        )
        self.canvas.pack(fill=tk.X)

    def set_gate_db(self, db: float) -> None:
        self._gate_db = db

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def _db_to_x(self, db: float) -> int:
        ratio = db_to_meter_ratio(db, METER_DB_MIN, METER_DB_MAX)
        return int(ratio * (self._meter_w - 4)) + 2

    def redraw_db(self, level_db: float) -> None:
        """Barra y umbral en la misma escala dBFS (-60…0)."""
        c = self.canvas
        c.delete("all")
        if self._enabled:
            fill_w = max(0, self._db_to_x(level_db) - 1)
            if fill_w > 0:
                c.create_rectangle(
                    1, 1, 1 + fill_w, self._meter_h - 1,
                    fill=th.VU_FILL, outline="",
                )
        gx = self._db_to_x(self._gate_db)
        c.create_line(gx, 1, gx, self._meter_h - 1, fill=th.STATE_ALARM, width=2)

    def redraw(self, level_pct: float) -> None:
        """Compat: convierte porcentaje legacy a dB y delega."""
        ratio = max(0.0, min(1.0, float(level_pct) / 100.0))
        level_db = METER_DB_MIN + ratio * (METER_DB_MAX - METER_DB_MIN)
        self.redraw_db(level_db)


class ReconnectBanner(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        wrap = ctk.CTkFrame(
            self, fg_color=th.BADGE_ALARM_BG, corner_radius=th.RADIUS_LG,
            border_width=1, border_color=th.WARNING,
        )
        wrap.pack(padx=4, pady=4)
        ctk.CTkLabel(
            wrap, text="Reconectando stream…",
            font=th.heading_font(), text_color=th.WARNING,
        ).pack(padx=24, pady=16)


class PtzPad(ctk.CTkFrame):
    """Cruceta PTZ con reset central."""

    _LABELS = {
        "ptzMoveUp": "arriba",
        "ptzMoveDown": "abajo",
        "ptzMoveLeft": "izquierda",
        "ptzMoveRight": "derecha",
    }

    def __init__(
        self,
        master,
        on_move,
        on_stop,
        on_reset=None,
        on_move_label=None,
        **kwargs,
    ):
        super().__init__(master, fg_color="transparent", **kwargs)
        self._on_move = on_move
        self._on_stop = on_stop
        self._on_reset = on_reset
        self._on_move_label = on_move_label
        cmds = {
            (0, 1): "ptzMoveUp",
            (2, 1): "ptzMoveDown",
            (1, 0): "ptzMoveLeft",
            (1, 2): "ptzMoveRight",
        }
        arrows = {(0, 1): "▲", (2, 1): "▼", (1, 0): "◀", (1, 2): "▶"}
        for (r, c), cmd in cmds.items():
            btn = ctk.CTkButton(
                self, text=arrows[(r, c)], width=40, height=34,
                **th.chrome_button_kwargs(),
                font=ctk.CTkFont(size=13),
            )
            btn.grid(row=r, column=c, padx=2, pady=2)
            btn.bind("<ButtonPress-1>", lambda e, command=cmd: self._press(command))
            btn.bind("<ButtonRelease-1>", lambda e: self._release())
        reset_btn = ctk.CTkButton(
            self, text="0", width=40, height=34,
            **th.chrome_button_kwargs(accent=True),
            font=th.small_font(),
            command=self._reset,
        )
        reset_btn.grid(row=1, column=1, padx=2, pady=2)

    def _press(self, cmd: str) -> None:
        if self._on_move:
            self._on_move(cmd)
        if self._on_move_label:
            self._on_move_label(self._LABELS.get(cmd, cmd))

    def _release(self) -> None:
        if self._on_stop:
            self._on_stop()

    def _reset(self) -> None:
        if self._on_reset:
            self._on_reset()


class CollapsibleSection(ctk.CTkFrame):
    """Sección de ayuda expandible."""

    def __init__(self, master, title: str, body_text: str, *, open_default: bool = False, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self._open = open_default
        self._btn = ctk.CTkButton(
            self,
            text=f"{'▴' if open_default else '▾'} {title}",
            anchor=tk.W,
            **th.chrome_button_kwargs(),
            font=th.body_font(),
            command=self._toggle,
        )
        self._btn.pack(fill=tk.X, pady=(0, 4))
        self._body = ctk.CTkLabel(
            self, text=body_text, justify=tk.LEFT,
            font=th.small_font(), text_color=th.TEXT_MUTED,
            wraplength=int(680 * th.get_ui_scale()),
        )
        if open_default:
            self._body.pack(anchor=tk.W, padx=th.SPACE_S, pady=(0, th.SPACE_S))

    def _toggle(self) -> None:
        self._open = not self._open
        if self._open:
            title = self._btn.cget("text").split(" ", 1)[-1]
            self._btn.configure(text=f"▴ {title}")
            self._body.pack(anchor=tk.W, padx=th.SPACE_S, pady=(0, th.SPACE_S))
        else:
            title = self._btn.cget("text").split(" ", 1)[-1]
            self._btn.configure(text=f"▾ {title}")
            self._body.pack_forget()


HELP_SECTIONS: List[tuple] = [
    (
        "PTZ y navegación",
        "• Flechas: mover PTZ (soltar para parar)\n"
        "• 0 o botón central cruceta: posición por defecto (ptzReset)\n"
        "• F11: pantalla completa · Esc: salir\n"
        "• [: colapsar panel lateral",
    ),
    (
        "Audio",
        "• a / s: subir / bajar volumen\n"
        "• Umbral de ruido: solo pasa audio por encima del umbral\n"
        "• Puerta ABIERTA / CERRADA según el bloque actual del stream",
    ),
    (
        "Movimiento y zoom",
        "• m: overlay movimiento en vivo\n"
        "• v: zonas MD configuradas\n"
        "• Z: zoom automático\n"
        "• Rojo = cambio en imagen · Azul = zonas MD de la cámara",
    ),
    (
        "HUD e interfaz",
        "• H: HUD completo ↔ modo indicadores\n"
        "• Pestañas del panel: Monitor · Audio · Mov. · Adv.\n"
        "• Escala UI: --ui-scale o clave ui_scale en viewer.json\n"
        "• NVIDIA: auto si hay GPU (--no-nvidia fuerza CPU)",
    ),
]


class HelpPanel(ctk.CTkFrame):
    """Ayuda con secciones colapsables."""

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        ctk.CTkLabel(
            self, text="Atajos y ayuda", font=th.heading_font(), text_color=th.ACCENT,
        ).pack(anchor=tk.W, padx=th.SPACE_L, pady=(th.SPACE_M, th.SPACE_S))
        for title, body in HELP_SECTIONS:
            CollapsibleSection(self, title, body, open_default=(title == "PTZ y navegación")).pack(
                fill=tk.X, padx=th.SPACE_L, pady=2,
            )


class IndicatorStrip(ctk.CTkFrame):
    """Panel compacto de sensores para modo HUD minimal."""

    def __init__(self, master, on_toggle_hud=None, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        pad = int(th.SPACE_S * th.get_ui_scale())
        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(padx=pad, pady=pad)

        header = ctk.CTkFrame(inner, fg_color="transparent")
        header.pack(fill=tk.X, pady=(0, 6))
        self.status_pill = StatusPill(header)
        self.status_pill.pack(side=tk.LEFT)
        self.hud_btn = IconButton(
            header, text="HUD", width=44, height=26,
            tooltip="Alternar HUD completo / indicadores",
            **th.chrome_button_kwargs(),
            font=th.small_font(),
            command=on_toggle_hud or (lambda: None),
        )
        self.hud_btn.pack(side=tk.RIGHT)

        ctk.CTkLabel(inner, text="Actividad", font=th.section_font(), text_color=th.ACCENT).pack(
            anchor=tk.W,
        )

        ctk.CTkLabel(inner, text="Movimiento", font=th.small_font(), text_color=th.TEXT_MUTED).pack(
            anchor=tk.W, pady=(6, 0),
        )
        self._motion_meter = ctk.CTkProgressBar(inner, height=8)
        self._motion_meter.pack(fill=tk.X, pady=(2, 6))
        self._motion_meter.set(0)

        ctk.CTkLabel(inner, text="Audio", font=th.small_font(), text_color=th.TEXT_MUTED).pack(
            anchor=tk.W,
        )
        mw, mh = th.indicator_meter_size()
        self.vu_meter = VuMeter(inner, width=mw, height=mh)
        self.vu_meter.pack(fill=tk.X, pady=(2, 2))

        self._audio_level_label_var = tk.StringVar(value="— dB")
        ctk.CTkLabel(
            inner, textvariable=self._audio_level_label_var,
            font=th.small_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W, pady=(0, 6))

        gate_row = ctk.CTkFrame(inner, fg_color="transparent")
        gate_row.pack(fill=tk.X, pady=(0, 4))
        ctk.CTkLabel(gate_row, text="Puerta", font=th.small_font(), text_color=th.TEXT_MUTED).pack(
            side=tk.LEFT,
        )
        self._gate_state_var = tk.StringVar(value="N/D")
        self.gate_state_badge = Badge(gate_row, text="N/D", kind="neutral")
        self.gate_state_badge.configure(textvariable=self._gate_state_var)
        self.gate_state_badge.pack(side=tk.RIGHT)

        alarm_row = ctk.CTkFrame(inner, fg_color="transparent")
        alarm_row.pack(fill=tk.X, pady=(2, 0))
        ctk.CTkLabel(alarm_row, text="Alarma", font=th.small_font(), text_color=th.TEXT_MUTED).pack(
            side=tk.LEFT,
        )
        self._camera_alarm_label_var = tk.StringVar(value="N/D")
        self.alarm_badge = Badge(alarm_row, text="N/D", kind="neutral")
        self.alarm_badge.configure(textvariable=self._camera_alarm_label_var)
        self.alarm_badge.pack(side=tk.RIGHT)
        self._camera_alarm_meter = ctk.CTkProgressBar(inner, height=8)
        self._camera_alarm_meter.pack(fill=tk.X, pady=(4, 0))
        self._camera_alarm_meter.set(0)

        self._zoom_state_var = tk.StringVar(value="Zoom: normal")
        ctk.CTkLabel(
            inner, textvariable=self._zoom_state_var,
            font=th.small_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W, pady=(6, 0))

    def set_zoom_state(self, label: str) -> None:
        if hasattr(self, "_zoom_state_var"):
            self._zoom_state_var.set(f"Zoom: {label}")

    def set_gate_state(self, open_: Optional[bool]) -> None:
        if open_ is None:
            self._gate_state_var.set("N/D")
            self.gate_state_badge.set_kind("N/D", "neutral")
        elif open_:
            self._gate_state_var.set("ABIERTA")
            self.gate_state_badge.set_kind("ABIERTA", "open")
        else:
            self._gate_state_var.set("CERRADA")
            self.gate_state_badge.set_kind("CERRADA", "closed")

    def set_alarm_badge(self, state: Optional[bool]) -> None:
        if state is None:
            self._camera_alarm_label_var.set("N/D")
            self.alarm_badge.set_kind("N/D", "neutral")
        elif state:
            self._camera_alarm_label_var.set("ACTIVA")
            self.alarm_badge.set_kind("ACTIVA", "alarm")
        else:
            self._camera_alarm_label_var.set("OK")
            self.alarm_badge.set_kind("OK", "ok")
