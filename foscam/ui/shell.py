"""Layout principal del visor CustomTkinter (HUD overlay sobre vídeo)."""

from typing import Callable, List, Optional

import tkinter as tk

import customtkinter as ctk

from foscam.ui import theme as th
from foscam.ui.overlay import OverlayWindow
from foscam.ui.sidebar import SidebarBuilder
from foscam.ui.widgets import (
    HelpPanel,
    IconButton,
    IndicatorStrip,
    ReconnectBanner,
    StatusPill,
    StatusToast,
)


class ViewerShell:
    """Construye y expone widgets del visor con HUD semitransparente."""

    _OVERLAY_MARGIN = 8
    _TOOLBAR_H = 56
    _FOOTER_H = 36

    def __init__(self, root: ctk.CTk, host: str, camera_title: Optional[str] = None):
        self.root = root
        self.host = host
        self._camera_title = camera_title or host
        self._help_open = False
        self._hud_mode = "full"
        self._sidebar_collapsed = False
        self._sidebar_tab = "monitor"
        self._overlays: List[OverlayWindow] = []
        self._chrome_parts: List[ctk.CTkFrame] = []
        self._sync_after_id: Optional[str] = None
        self._alive = True
        self._on_tab_change: Optional[Callable[[str], None]] = None
        self._on_panel_moved: Optional[Callable[[str, int, int], None]] = None
        self._toast: Optional[StatusToast] = None
        self._toolbar_pinned: Optional[tuple[int, int]] = None
        self._sidebar_pinned: Optional[tuple[int, int]] = None
        self._place_drag_start: Optional[tuple[int, int, int, int]] = None
        self._place_drag_pin_attr: Optional[str] = None

    def build(
        self,
        *,
        initial_volume: int,
        gate_db: float,
        gate_min: int,
        gate_max: int,
        params_display: str,
        on_snapshot,
        on_disconnect,
        on_mute_toggle,
        on_volume_change,
        on_gate_change,
        on_gate_preset,
        on_display_resize,
        on_toggle_help,
        on_toggle_hud=None,
        on_toggle_sidebar=None,
        motion=None,
        on_motion_change=None,
        sidebar_tab: str = "monitor",
        on_tab_change=None,
        on_ptz_move=None,
        on_ptz_stop=None,
        on_ptz_reset=None,
        on_ptz_toast=None,
        toolbar_pos: Optional[tuple] = None,
        sidebar_pos: Optional[tuple] = None,
        on_panel_moved=None,
    ) -> None:
        self._on_panel_moved = on_panel_moved
        self._sidebar_tab = sidebar_tab if sidebar_tab in ("monitor", "audio", "motion", "advanced") else "monitor"
        self._on_tab_change = on_tab_change
        self.root.configure(fg_color=th.BG_APP)
        scale = th.get_ui_scale()
        margin = int(self._OVERLAY_MARGIN * scale)
        toolbar_h = int(self._TOOLBAR_H * scale)
        footer_h = int(self._FOOTER_H * scale)

        self.video_stack = ctk.CTkFrame(self.root, fg_color=th.BG_VIDEO, corner_radius=0)
        self.video_stack.pack(fill=tk.BOTH, expand=True)

        self.video_label = tk.Label(
            self.video_stack, text="Conectando…", bg=th.BG_VIDEO,
            fg=th.TEXT_MUTED, anchor=tk.CENTER,
        )
        self.video_label.pack(fill=tk.BOTH, expand=True)
        self.video_label.bind("<Configure>", on_display_resize)

        self.reconnect_overlay = self._make_overlay(framed=True)
        self.reconnect_banner = ReconnectBanner(self.reconnect_overlay.body)
        self.reconnect_banner.pack(padx=8, pady=8)
        self.reconnect_overlay.hide()

        self.indicator_overlay = self._make_overlay(framed=True)
        self.indicator_strip = IndicatorStrip(
            self.indicator_overlay.body, on_toggle_hud=on_toggle_hud or self.toggle_hud,
        )
        self.indicator_strip.pack(padx=4, pady=4)
        self.indicator_overlay.register_widget(self.indicator_strip)

        self._build_toolbar(
            on_snapshot, on_disconnect, on_mute_toggle,
            on_toggle_hud,
            toolbar_pos=toolbar_pos,
        )
        self._build_footer(on_toggle_help)
        self._build_sidebar(
            initial_volume, gate_db, gate_min, gate_max,
            on_volume_change, on_gate_change, on_gate_preset,
            on_toggle_sidebar,
            motion=motion,
            on_motion_change=on_motion_change,
            params_display=params_display,
            on_ptz_move=on_ptz_move,
            on_ptz_stop=on_ptz_stop,
            on_ptz_reset=on_ptz_reset,
            on_ptz_toast=on_ptz_toast,
            sidebar_pos=sidebar_pos,
        )
        self._build_help_panel()

        self._margin = margin
        self._toolbar_h = toolbar_h
        self._footer_h = footer_h
        self.root.bind("<Configure>", self._schedule_sync_overlays, add="+")
        self.root.after(50, self.sync_overlays)
        self._apply_hud_layout()

    def _video_box(self) -> tuple[int, int]:
        try:
            w = max(1, self.video_stack.winfo_width())
            h = max(1, self.video_stack.winfo_height())
            return w, h
        except tk.TclError:
            return 1, 1

    def _register_chrome(self, frame: ctk.CTkFrame) -> ctk.CTkFrame:
        self._chrome_parts.append(frame)
        return frame

    def _show_chrome(self) -> None:
        self._sync_chrome_geometry()
        for part in self._chrome_parts:
            part.lift()

    def _hide_chrome(self) -> None:
        for part in self._chrome_parts:
            part.place_forget()

    def _sync_chrome_geometry(self) -> None:
        vw, vh = self._video_box()
        m = self._margin
        rw = max(1, self.root.winfo_width())
        right_x = m + max(120, rw - 2 * m)
        ft_h = self._measure_footer_height()
        self._footer_h = ft_h
        self.footer_left.place(x=m, y=vh - m, anchor=tk.SW)
        self.footer_right.place(x=right_x, y=vh - m, anchor=tk.SE)

    def _make_overlay(self, *, framed: bool = False, **kwargs) -> OverlayWindow:
        overlay = OverlayWindow(self.root, framed=framed, **kwargs)
        self._overlays.append(overlay)
        return overlay

    def _sidebar_pixel_width(self) -> int:
        if self._hud_mode == "minimal":
            self.indicator_strip.update_idletasks()
            return max(
                int(220 * th.get_ui_scale()),
                self.indicator_strip.winfo_reqwidth() + 16,
            )
        if self._sidebar_collapsed:
            return th.sidebar_collapsed_width()
        return th.sidebar_width()

    def _content_width(self, rw: int) -> int:
        return max(120, rw - 2 * self._margin)

    def _measure_toolbar_size(self) -> tuple[int, int]:
        if not hasattr(self, "toolbar"):
            return int(320 * th.get_ui_scale()), int(44 * th.get_ui_scale())
        self.toolbar.update_idletasks()
        w = max(int(320 * th.get_ui_scale()), self.toolbar.winfo_reqwidth() + 8)
        h = max(int(44 * th.get_ui_scale()), self.toolbar.winfo_reqheight() + 8)
        return w, h

    def _measure_footer_height(self) -> int:
        self.footer_left.update_idletasks()
        self.footer_right.update_idletasks()
        return max(
            int(28 * th.get_ui_scale()),
            self.footer_left.winfo_reqheight(),
            self.footer_right.winfo_reqheight(),
        ) + 4

    def _schedule_sync_overlays(self, _event=None) -> None:
        if not self._alive:
            return
        if self._sync_after_id is not None:
            return
        self._sync_after_id = self.root.after(80, self._do_scheduled_sync)

    def _do_scheduled_sync(self) -> None:
        self._sync_after_id = None
        self.sync_overlays()

    def _root_box(self) -> tuple[int, int, int, int]:
        rx = self.root.winfo_rootx()
        ry = self.root.winfo_rooty()
        rw = max(1, self.root.winfo_width())
        rh = max(1, self.root.winfo_height())
        return rx, ry, rw, rh

    def sync_overlays(self) -> None:
        if not self._alive:
            return
        try:
            rx, ry, rw, rh = self._root_box()
        except tk.TclError:
            return

        m = self._margin

        if self._hud_mode == "full":
            ft_h = self._measure_footer_height()
            self._footer_h = ft_h

            self._show_chrome()
            self._sync_toolbar_place()
            self._sync_sidebar_place()
            self.indicator_overlay.hide()
            self._sync_help_geometry(rx, ry, rw, rh, ft_h)
        else:
            self._hide_chrome()
            if hasattr(self, "toolbar"):
                self.toolbar.place_forget()
            if hasattr(self, "sidebar"):
                self.sidebar.place_forget()
            self.help_overlay.hide()
            self._sync_indicator_geometry(rx, ry, rw, rh)

        self._update_hud_button()

        for overlay in self._overlays:
            try:
                if str(overlay.win.state()) != "withdrawn":
                    overlay.reset_idle()
            except tk.TclError:
                pass

    def _clamp_video_pos(self, x: int, y: int, widget: ctk.CTkFrame) -> tuple[int, int]:
        vw, vh = self._video_box()
        widget.update_idletasks()
        try:
            ww = int(widget.cget("width"))
            wh = int(widget.cget("height"))
        except (tk.TclError, ValueError, TypeError):
            ww, wh = 0, 0
        if ww <= 1:
            ww = max(1, widget.winfo_reqwidth())
        if wh <= 1:
            wh = max(1, widget.winfo_reqheight())
        return (
            max(0, min(int(x), max(0, vw - ww))),
            max(0, min(int(y), max(0, vh - wh))),
        )

    def _enable_place_drag(
        self,
        widget: ctk.CTkFrame,
        *,
        drag_widgets,
        pin_attr: str,
        on_moved: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        def start(event) -> None:
            self._place_drag_start = (
                event.x_root, event.y_root, widget.winfo_x(), widget.winfo_y(),
            )
            self._place_drag_pin_attr = pin_attr

        def motion(event) -> None:
            if self._place_drag_start is None or self._place_drag_pin_attr != pin_attr:
                return
            sx, sy, ox, oy = self._place_drag_start
            nx, ny = self._clamp_video_pos(
                ox + event.x_root - sx, oy + event.y_root - sy, widget,
            )
            widget.place(x=nx, y=ny, anchor=tk.NW)
            setattr(self, pin_attr, (nx, ny))

        def end(_event) -> None:
            if self._place_drag_pin_attr != pin_attr:
                return
            self._place_drag_start = None
            self._place_drag_pin_attr = None
            pos = getattr(self, pin_attr, None)
            if pos and on_moved:
                on_moved(pos[0], pos[1])

        for w in drag_widgets:
            w.bind("<ButtonPress-1>", start, add="+")
            w.bind("<B1-Motion>", motion, add="+")
            w.bind("<ButtonRelease-1>", end, add="+")

    def _sync_toolbar_place(self) -> None:
        if not hasattr(self, "toolbar"):
            return
        m = self._margin
        if self._toolbar_pinned:
            x, y = self._toolbar_pinned
        else:
            x, y = m, m
        x, y = self._clamp_video_pos(x, y, self.toolbar)
        self.toolbar.place(x=x, y=y, anchor=tk.NW)
        self.toolbar.lift()

    def _sync_sidebar_place(self) -> None:
        if not hasattr(self, "sidebar"):
            return
        vw, vh = self._video_box()
        m = self._margin
        w = th.sidebar_collapsed_width() if self._sidebar_collapsed else th.sidebar_width()
        side_h = max(120, vh - 2 * m)
        if self._sidebar_pinned:
            x, y = self._sidebar_pinned
        else:
            x = max(m, vw - w - m)
            y = m
        x = max(0, min(int(x), max(0, vw - w)))
        y = max(0, min(int(y), max(0, vh - side_h)))
        if self._sidebar_pinned:
            self._sidebar_pinned = (x, y)
        self.sidebar.configure(width=w, height=side_h)
        self.sidebar.place(x=x, y=y, anchor=tk.NW)
        self.sidebar.lift()
        self._update_sidebar_inner()
        if hasattr(self, "sidebar_toggle_btn"):
            self.sidebar_toggle_btn.configure(text="«" if not self._sidebar_collapsed else "»")

    def _sync_indicator_geometry(self, rx: int, ry: int, rw: int, rh: int) -> None:
        m = self._margin
        self.indicator_strip.update_idletasks()
        w = max(int(220 * th.get_ui_scale()), self.indicator_strip.winfo_reqwidth() + 16)
        h = max(int(180 * th.get_ui_scale()), self.indicator_strip.winfo_reqheight() + 16)
        x = rx + rw - w - m
        y = ry + rh - h - m
        self.indicator_overlay.set_geometry(x, y, w, h)
        self.indicator_overlay.show()

    def _sync_help_geometry(
        self, rx: int, ry: int, rw: int, rh: int, footer_h: int,
    ) -> None:
        m = self._margin
        content_w = self._content_width(rw)
        y_off = footer_h + m
        if self._help_open:
            self.help_panel.update_idletasks()
            hh = max(160, self.help_panel.winfo_reqheight() + 8)
            self.help_overlay.set_geometry(rx + m, ry + rh - y_off - hh, content_w, hh)
            self.help_overlay.show()
        else:
            self.help_overlay.hide()

    def _sync_reconnect_geometry(self) -> None:
        try:
            rx, ry, rw, rh = self._root_box()
        except tk.TclError:
            return
        self.reconnect_banner.update_idletasks()
        w = max(260, self.reconnect_banner.winfo_reqwidth() + 24)
        h = max(56, self.reconnect_banner.winfo_reqheight() + 24)
        x = rx + (rw - w) // 2
        y = ry + (rh - h) // 2
        self.reconnect_overlay.set_geometry(x, y, w, h)

    def _panel_moved(self, panel: str, rel_x: int, rel_y: int) -> None:
        if self._on_panel_moved:
            self._on_panel_moved(panel, rel_x, rel_y)

    def _build_toolbar(self, on_snapshot, on_disconnect, on_mute, on_toggle_hud, toolbar_pos=None):
        host = self.video_label
        self.toolbar = self._register_chrome(
            ctk.CTkFrame(host, **th.transparent_chrome_panel_kwargs(corner_radius=10)),
        )
        bar = ctk.CTkFrame(self.toolbar, fg_color="transparent")
        bar.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.pack(side=tk.LEFT, fill=tk.Y)
        self._toolbar_drag_handle = ctk.CTkLabel(
            left, text="⋮⋮", width=16, font=th.caption_font(),
            text_color=th.TEXT_MUTED, cursor="fleur",
        )
        self._toolbar_drag_handle.pack(side=tk.LEFT, padx=(0, 4))
        left_inner = ctk.CTkFrame(left, fg_color="transparent")
        left_inner.pack(side=tk.LEFT)
        self.status_pill = StatusPill(left_inner, compact=True)
        self.status_pill.pack(side=tk.LEFT, padx=(0, th.SPACE_S))
        titles = ctk.CTkFrame(left_inner, fg_color="transparent")
        titles.pack(side=tk.LEFT)
        self.title_var = tk.StringVar(value=self._camera_title)
        self.host_var = tk.StringVar(value=self.host)
        ctk.CTkLabel(
            titles, textvariable=self.title_var, font=th.title_font(),
            text_color=th.TEXT,
        ).pack(anchor=tk.W)
        ctk.CTkLabel(
            titles, textvariable=self.host_var, font=th.muted_font(),
            text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W)
        self.fps_var = tk.StringVar(value="")
        ctk.CTkLabel(
            titles, textvariable=self.fps_var, font=th.muted_font(),
            text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W)

        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side=tk.RIGHT)

        self.disconnect_btn = IconButton(
            right, text="Salir", width=72, height=32,
            tooltip="Cerrar visor",
            **th.chrome_button_kwargs(danger=True),
            command=on_disconnect,
        )
        self.disconnect_btn.pack(side=tk.RIGHT, padx=4)

        self.hud_btn = IconButton(
            right, text="HUD", width=52, height=32,
            tooltip="Alternar HUD completo / indicadores (H)",
            **th.chrome_button_kwargs(),
            command=on_toggle_hud or self.toggle_hud,
        )
        self.hud_btn.pack(side=tk.RIGHT, padx=4)

        self.mute_btn = IconButton(
            right, text="Silenciar", width=90, height=32,
            tooltip="Silenciar o activar audio",
            **th.chrome_button_kwargs(),
            command=on_mute,
        )
        self.mute_btn.pack(side=tk.RIGHT, padx=4)

        self.snapshot_btn = IconButton(
            right, text="Captura", width=90, height=32,
            tooltip="Guardar captura del frame actual",
            **th.chrome_button_kwargs(accent=True),
            command=on_snapshot,
        )
        self.snapshot_btn.pack(side=tk.RIGHT, padx=4)

        if toolbar_pos and len(toolbar_pos) >= 2:
            self._toolbar_pinned = (
                int(toolbar_pos[0]), int(toolbar_pos[1]),
            )
        self._enable_place_drag(
            self.toolbar,
            drag_widgets=(self._toolbar_drag_handle, titles),
            pin_attr="_toolbar_pinned",
            on_moved=lambda x, y: self._panel_moved("toolbar", x, y),
        )

    def _build_footer(self, on_toggle_help):
        host = self.video_label
        self.footer_left = self._register_chrome(
            ctk.CTkFrame(host, **th.chrome_panel_kwargs(corner_radius=8)),
        )
        self.status_var = tk.StringVar(value=f"Conectando a {self.host}…")
        self._status_label = ctk.CTkLabel(
            self.footer_left, textvariable=self.status_var, anchor=tk.W,
            font=th.small_font(), text_color=th.TEXT,
        )
        self._status_label.pack(side=tk.LEFT, padx=(4, 8), pady=2)
        self._toast = StatusToast(self.root, self.status_var, self._status_label)

        self.footer_right = self._register_chrome(
            ctk.CTkFrame(host, **th.chrome_panel_kwargs(corner_radius=8)),
        )
        panel = self.footer_right

        self.btn_help_toggle = IconButton(
            panel, text="Ayuda ▾", width=88, height=28,
            tooltip="Atajos de teclado y ayuda",
            **th.chrome_button_kwargs(),
            command=on_toggle_help,
        )
        self.btn_help_toggle.pack(side=tk.RIGHT, padx=(2, 4), pady=2)

    def _build_sidebar(
        self, vol, gate_db, gate_min, gate_max, on_vol, on_gate, on_preset, on_toggle_sidebar,
        motion=None, on_motion_change=None, params_display="",
        on_ptz_move=None, on_ptz_stop=None, on_ptz_reset=None, on_ptz_toast=None,
        sidebar_pos=None,
    ):
        host = self.video_label
        self.sidebar = self._register_chrome(
            ctk.CTkFrame(host, **th.transparent_chrome_panel_kwargs(corner_radius=12)),
        )
        SidebarBuilder(self).build(
            self.sidebar,
            vol=vol,
            gate_db=gate_db,
            gate_min=gate_min,
            gate_max=gate_max,
            on_vol=on_vol,
            on_gate=on_gate,
            on_preset=on_preset,
            on_toggle_sidebar=on_toggle_sidebar,
            motion=motion,
            on_motion_change=on_motion_change,
            params_display=params_display,
            initial_tab=self._sidebar_tab,
            on_tab_change=self._handle_tab_change,
            on_ptz_move=on_ptz_move,
            on_ptz_stop=on_ptz_stop,
            on_ptz_reset=on_ptz_reset,
            on_ptz_toast=on_ptz_toast,
        )
        if sidebar_pos and len(sidebar_pos) >= 2:
            self._sidebar_pinned = (int(sidebar_pos[0]), int(sidebar_pos[1]))
        drag_widgets = [self._sidebar_drag_handle]
        header = getattr(self, "_sidebar_header", None)
        if header is not None:
            drag_widgets.append(header)
        self._enable_place_drag(
            self.sidebar,
            drag_widgets=tuple(drag_widgets),
            pin_attr="_sidebar_pinned",
            on_moved=lambda x, y: self._panel_moved("sidebar", x, y),
        )

    def _handle_tab_change(self, tab_id: str) -> None:
        self._sidebar_tab = tab_id
        if self._on_tab_change:
            self._on_tab_change(tab_id)

    def _build_help_panel(self):
        self.help_overlay = self._make_overlay(framed=False)
        self.help_panel = HelpPanel(self.help_overlay.body)
        self.help_panel.pack(fill=tk.BOTH, expand=True)
        self.help_overlay.hide()

    def set_motion_zoom_state(self, label: str) -> None:
        if hasattr(self, "_motion_zoom_state_var"):
            self._motion_zoom_state_var.set(f"Zoom: {label}")
        self.indicator_strip.set_zoom_state(label)

    def set_motion_ptz_caps(self, has_ptz: bool, has_optical: bool) -> None:
        if not hasattr(self, "_motion_ptz_caps_var"):
            return
        parts = []
        parts.append("PTZ" if has_ptz else "sin PTZ")
        parts.append("zoom óptico" if has_optical else "zoom digital")
        self._motion_ptz_caps_var.set(" · ".join(parts))

    def set_motion_profile_names(self, names: list, active: Optional[str] = None) -> None:
        if not hasattr(self, "_motion_profile_menu"):
            return
        values = ["(ninguno)"] + list(names)
        self._motion_profile_menu.configure(values=values)
        self._motion_profile_menu.set(active or "(ninguno)")

    def sync_motion_toggles(self, show_live: bool, show_zones: bool, auto_zoom: bool) -> None:
        if hasattr(self, "_motion_live_var"):
            self._motion_live_var.set(show_live)
        if hasattr(self, "_motion_zones_var"):
            self._motion_zones_var.set(show_zones)
        if hasattr(self, "_motion_auto_var"):
            self._motion_auto_var.set(auto_zoom)

    def sync_motion_from_settings(self, motion: dict) -> None:
        """Refresca controles del sidebar tras preset/perfil."""
        self.sync_motion_toggles(
            motion.get("show_live_overlay", False),
            motion.get("show_configured_zones", False),
            motion.get("auto_zoom_enabled", False),
        )
        if hasattr(self, "_motion_sens_slider"):
            self._motion_sens_slider.set(float(motion.get("sensitivity", 50)))
        if hasattr(self, "_motion_return_slider"):
            self._motion_return_slider.set(float(motion.get("auto_zoom_return_sec", 5)))
        if hasattr(self, "_motion_mode"):
            self._motion_mode.set(str(motion.get("auto_zoom_mode", "auto")))
        if hasattr(self, "_motion_ptz_speed"):
            self._motion_ptz_speed.set(float(motion.get("auto_zoom_ptz_speed", 2)))
        if hasattr(self, "_motion_live_style"):
            self._motion_live_style.set(str(motion.get("live_overlay_style", "boxes")))
        if hasattr(self, "_motion_zones_source"):
            self._motion_zones_source.set(str(motion.get("zones_config_source", "auto")))
        if hasattr(self, "_motion_snap_dir"):
            self._motion_snap_dir.delete(0, tk.END)
            self._motion_snap_dir.insert(0, str(motion.get("snapshot_dir", "~/Pictures/foscam-motion")))
        for key, var in getattr(self, "_motion_adv_vars", {}).items():
            parts = key.split(".")
            nested = motion
            for p in parts[:-1]:
                nested = nested.get(p, {}) if isinstance(nested, dict) else {}
            val = nested.get(parts[-1]) if isinstance(nested, dict) else None
            if val is None:
                flat = motion.get(key.replace(".", "_"))
                if flat is not None:
                    val = flat
            if val is not None:
                var.set(bool(val))
        if motion.get("active_profile"):
            self.set_motion_profile_names(motion.get("profile_names", []), motion.get("active_profile"))

    @property
    def hud_mode(self) -> str:
        return self._hud_mode

    @property
    def sidebar_tab(self) -> str:
        return self._sidebar_tab

    def set_hud_mode(self, mode: str) -> None:
        if mode not in ("full", "minimal"):
            return
        self._hud_mode = mode
        if mode == "minimal":
            self._help_open = False
            self.btn_help_toggle.configure(text="Ayuda ▾")
        self._apply_hud_layout()

    set_hud_visible = set_hud_mode

    def toggle_hud(self) -> str:
        self.set_hud_mode("minimal" if self._hud_mode == "full" else "full")
        return self._hud_mode

    def set_sidebar_collapsed(self, collapsed: bool) -> None:
        self._sidebar_collapsed = bool(collapsed)
        if self._hud_mode == "full":
            self.sync_overlays()

    def toggle_sidebar_collapsed(self) -> bool:
        if self._hud_mode != "full":
            return self._sidebar_collapsed
        self._sidebar_collapsed = not self._sidebar_collapsed
        self.sync_overlays()
        return self._sidebar_collapsed

    def _apply_hud_layout(self) -> None:
        self.sync_overlays()

    def _update_sidebar_inner(self) -> None:
        if self._sidebar_collapsed:
            self._sidebar_body.pack_forget()
            self._sidebar_collapsed_view.pack(fill=tk.BOTH, expand=True)
        else:
            self._sidebar_collapsed_view.pack_forget()
            self._sidebar_body.pack(fill=tk.BOTH, expand=True)

    def _update_hud_button(self) -> None:
        accent = th.ACCENT if self._hud_mode == "minimal" else th.TEXT_MUTED
        self.hud_btn.configure(border_color=accent, text_color=accent if self._hud_mode == "minimal" else th.TEXT)
        self.indicator_strip.hud_btn.configure(
            border_color=accent, text_color=accent if self._hud_mode == "minimal" else th.TEXT,
        )

    def set_connection_state(self, state: str) -> None:
        self.status_pill.set_state(state)
        self.indicator_strip.status_pill.set_state(state)

    def toggle_help(self) -> bool:
        if self._hud_mode != "full":
            return False
        self._help_open = not self._help_open
        if self._help_open:
            self.btn_help_toggle.configure(text="Ayuda ▴")
        else:
            self.btn_help_toggle.configure(text="Ayuda ▾")
        self.sync_overlays()
        return self._help_open

    def set_camera_title(self, name: str) -> None:
        self._camera_title = name
        self.title_var.set(name)

    def set_display_fps(self, fps: Optional[float], decode_fps: Optional[float] = None) -> None:
        if fps is None or fps <= 0:
            self.fps_var.set("")
            return
        if decode_fps is not None and decode_fps > 0:
            self.fps_var.set(f"{fps:.1f} fps · stream {decode_fps:.1f}")
        else:
            self.fps_var.set(f"{fps:.1f} fps")

    def set_params_display(self, text: str) -> None:
        if hasattr(self, "_params_label"):
            self._params_label.configure(text=text)

    def set_status_baseline(self, text: str) -> None:
        if self._toast:
            self._toast.set_baseline(text)

    def set_status_toast(self, message: str, level: str = "info", ms: int = 3500) -> None:
        if self._toast:
            self._toast.show(message, level=level, ms=ms)

    def highlight_gate_preset(self, db: float) -> None:
        for preset_db, btn in getattr(self, "_preset_buttons", {}).items():
            if abs(preset_db - float(db)) < 0.5:
                btn.configure(fg_color=th.ACCENT_MUTED, border_color=th.ACCENT, text_color=th.TEXT)
            else:
                btn.configure(
                    fg_color=th.CHROME_BTN_BG, border_color=th.CHROME_BTN_BORDER, text_color=th.TEXT,
                )

    def set_mute_button(self, muted: bool) -> None:
        if muted:
            self.mute_btn.configure(
                text="Activar audio", fg_color=th.DANGER,
                border_color=th.DANGER, border_width=1, text_color=th.BG_APP,
            )
        else:
            self.mute_btn.configure(
                text="Silenciar", fg_color=th.CHROME_BTN_BG,
                border_color=th.CHROME_BTN_BORDER, border_width=1, text_color=th.TEXT,
            )

    def set_gate_state(self, open_: Optional[bool]) -> None:
        self._apply_gate_badge(self.gate_state_badge, self._gate_state_var, open_)
        self.indicator_strip.set_gate_state(open_)

    def _apply_gate_badge(self, badge, var, open_: Optional[bool]) -> None:
        if open_ is None:
            var.set("N/D")
            badge.set_kind("N/D", "neutral")
        elif open_:
            var.set("ABIERTA")
            badge.set_kind("ABIERTA", "open")
        else:
            var.set("CERRADA")
            badge.set_kind("CERRADA", "closed")

    def set_alarm_badge(self, state: Optional[bool]) -> None:
        self._apply_alarm_badge(self.alarm_badge, self._camera_alarm_label_var, state)
        self.indicator_strip.set_alarm_badge(state)

    def _apply_alarm_badge(self, badge, var, state: Optional[bool]) -> None:
        if state is None:
            var.set("N/D")
            badge.set_kind("N/D", "neutral")
        elif state:
            var.set("ACTIVA")
            badge.set_kind("ACTIVA", "alarm")
        else:
            var.set("OK")
            badge.set_kind("OK", "ok")

    def show_reconnect_banner(self) -> None:
        self._sync_reconnect_geometry()
        self.reconnect_overlay.show()

    def hide_reconnect_banner(self) -> None:
        self.reconnect_overlay.hide()

    def destroy_overlays(self) -> None:
        self._alive = False
        if self._sync_after_id is not None:
            try:
                self.root.after_cancel(self._sync_after_id)
            except tk.TclError:
                pass
            self._sync_after_id = None
        for overlay in self._overlays:
            overlay.destroy()
        self._overlays.clear()

    @property
    def sidebar_collapsed(self) -> bool:
        return self._sidebar_collapsed

    def get_panel_positions(self) -> dict:
        return {
            "toolbar_pos": list(self._toolbar_pinned) if self._toolbar_pinned else None,
            "sidebar_pos": list(self._sidebar_pinned) if self._sidebar_pinned else None,
        }

    def reset_panel_positions(self) -> None:
        self._toolbar_pinned = None
        self._sidebar_pinned = None
        self.sync_overlays()

    @property
    def chrome_for_fullscreen(self) -> list:
        return [
            *self._chrome_parts,
            self.help_overlay,
            self.indicator_overlay,
            self.reconnect_overlay,
        ]
