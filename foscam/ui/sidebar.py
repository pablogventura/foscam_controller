"""Panel lateral con pestañas del visor."""

from typing import Optional

import tkinter as tk

import customtkinter as ctk

from foscam.ui import theme as th
from foscam.ui.widgets import Badge, PtzPad, SectionCard, TabBar, VuMeter


class SidebarBuilder:
    """Construye el sidebar tabulado y expone widgets en el shell."""

    def __init__(self, shell) -> None:
        self.shell = shell

    def build(
        self,
        panel: ctk.CTkFrame,
        *,
        vol: int,
        gate_db: float,
        gate_min: int,
        gate_max: int,
        on_vol,
        on_gate,
        on_preset,
        on_toggle_sidebar,
        motion=None,
        on_motion_change=None,
        params_display: str = "",
        initial_tab: str = "monitor",
        on_tab_change=None,
        on_ptz_move=None,
        on_ptz_stop=None,
        on_ptz_reset=None,
        on_ptz_toast=None,
    ) -> None:
        s = self.shell
        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.pack(fill=tk.X, padx=th.SPACE_S, pady=(th.SPACE_S, th.SPACE_XS))
        s._sidebar_header = header
        s._sidebar_drag_handle = ctk.CTkLabel(
            header, text="⋮⋮", width=16, font=th.caption_font(),
            text_color=th.TEXT_MUTED, cursor="fleur",
        )
        s._sidebar_drag_handle.pack(side=tk.LEFT, padx=(0, 4))
        ctk.CTkLabel(header, text="Controles", font=th.section_font(), text_color=th.ACCENT).pack(
            side=tk.LEFT,
        )
        s.sidebar_toggle_btn = ctk.CTkButton(
            header, text="«", width=28, height=24,
            **th.chrome_button_kwargs(),
            command=on_toggle_sidebar or s.toggle_sidebar_collapsed,
        )
        s.sidebar_toggle_btn.pack(side=tk.RIGHT)

        s._sidebar_body = ctk.CTkFrame(panel, fg_color="transparent")
        s._sidebar_body.pack(fill=tk.BOTH, expand=True)

        s._sidebar_collapsed_view = ctk.CTkFrame(panel, fg_color="transparent")
        ctk.CTkButton(
            s._sidebar_collapsed_view, text="»", width=28, height=28,
            **th.chrome_button_kwargs(),
            command=on_toggle_sidebar or s.toggle_sidebar_collapsed,
        ).pack(pady=(th.SPACE_S, th.SPACE_XS))
        cw = max(32, th.sidebar_collapsed_width() - 20)
        _, mh = th.indicator_meter_size()
        s._sidebar_mini_motion = ctk.CTkProgressBar(
            s._sidebar_collapsed_view, width=cw, height=6, orientation="horizontal",
        )
        s._sidebar_mini_motion.pack(padx=6, pady=(2, 4))
        s._sidebar_mini_motion.set(0)
        s.sidebar_mini_vu = VuMeter(s._sidebar_collapsed_view, width=cw, height=mh)
        s.sidebar_mini_vu.pack(padx=6, pady=4)
        s._sidebar_mini_db_var = tk.StringVar(value="— dB")
        ctk.CTkLabel(
            s._sidebar_collapsed_view, textvariable=s._sidebar_mini_db_var,
            font=th.caption_font(), text_color=th.TEXT_MUTED, wraplength=cw + 8,
        ).pack(padx=4, pady=(0, th.SPACE_S))

        tab_row = ctk.CTkFrame(s._sidebar_body, fg_color="transparent")
        tab_row.pack(fill=tk.X, padx=th.SPACE_S, pady=(0, th.SPACE_XS))

        def _tab_changed(tab_id: str) -> None:
            self._show_tab(tab_id)
            if on_tab_change:
                on_tab_change(tab_id)

        s._sidebar_tab_bar = TabBar(
            tab_row, initial=initial_tab, on_change=_tab_changed,
        )
        s._sidebar_tab_bar.pack(fill=tk.X)

        s.resolution_var = tk.StringVar(value="")
        s.display_size_var = tk.StringVar(value="")
        s.decode_backend_var = tk.StringVar(value="")
        s.volume_var = tk.StringVar(value="Vol: --")

        s._tab_frames = {}
        for tab_id in TabBar.TAB_IDS:
            frame = ctk.CTkScrollableFrame(
                s._sidebar_body,
                fg_color="transparent",
                width=th.sidebar_width() - 24,
            )
            s._tab_frames[tab_id] = frame

        self._build_monitor_tab(s._tab_frames["monitor"])
        self._build_audio_tab(
            s._tab_frames["audio"], vol, gate_db, gate_min, gate_max, on_vol, on_gate, on_preset,
        )
        if motion is not None and on_motion_change is not None:
            self._build_motion_tab(
                s._tab_frames["motion"], motion, on_motion_change,
                on_ptz_move, on_ptz_stop, on_ptz_reset, on_ptz_toast,
            )
            self._build_advanced_tab(
                s._tab_frames["advanced"], motion, on_motion_change, params_display,
            )

        self._show_tab(initial_tab)

    def _show_tab(self, tab_id: str) -> None:
        s = self.shell
        for tid, frame in s._tab_frames.items():
            if tid == tab_id:
                frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=(0, th.SPACE_S))
            else:
                frame.pack_forget()

    def _build_monitor_tab(self, parent: ctk.CTkScrollableFrame) -> None:
        s = self.shell
        activity = SectionCard(parent, "ACTIVIDAD")
        activity.pack(fill=tk.X, padx=4, pady=(4, 4))

        ctk.CTkLabel(activity.body, text="Movimiento (imagen)", font=th.muted_font()).pack(anchor=tk.W)
        s._motion_meter = ctk.CTkProgressBar(activity.body, height=10)
        s._motion_meter.pack(fill=tk.X, pady=(4, 8))
        s._motion_meter.set(0)

        ctk.CTkLabel(activity.body, text="Nivel audio", font=th.muted_font()).pack(anchor=tk.W)
        mw, mh = th.audio_meter_size()
        s.vu_meter = VuMeter(activity.body, width=mw, height=mh)
        s.vu_meter.pack(fill=tk.X, pady=(4, 0))
        s._audio_level_label_var = tk.StringVar(value="— dB")
        ctk.CTkLabel(
            activity.body, textvariable=s._audio_level_label_var,
            font=th.small_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W)
        ctk.CTkLabel(
            activity.body, text="Línea roja = umbral de ruido",
            font=th.caption_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W, pady=(0, 4))

        status = SectionCard(parent, "ESTADO")
        status.pack(fill=tk.X, padx=4, pady=4)

        gate_row = ctk.CTkFrame(status.body, fg_color="transparent")
        gate_row.pack(fill=tk.X, pady=2)
        ctk.CTkLabel(gate_row, text="Puerta audio", font=th.muted_font()).pack(side=tk.LEFT)
        s._gate_state_var = tk.StringVar(value="N/D")
        s.gate_state_badge = Badge(gate_row, text="N/D", kind="neutral")
        s.gate_state_badge.configure(textvariable=s._gate_state_var)
        s.gate_state_badge.pack(side=tk.RIGHT)

        s._motion_zoom_state_var = tk.StringVar(value="Zoom: normal")
        ctk.CTkLabel(
            status.body, textvariable=s._motion_zoom_state_var,
            font=th.small_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W, pady=(0, 4))

        alarm = SectionCard(parent, "ALARMA")
        alarm.pack(fill=tk.X, padx=4, pady=4)
        ctk.CTkLabel(alarm.body, text="Alarma cámara", font=th.muted_font()).pack(anchor=tk.W)
        s._camera_alarm_meter = ctk.CTkProgressBar(alarm.body, height=10)
        s._camera_alarm_meter.pack(fill=tk.X, pady=4)
        s._camera_alarm_meter.set(0)
        s._camera_alarm_label_var = tk.StringVar(value="N/D")
        s.alarm_badge = Badge(alarm.body, text="N/D", kind="neutral")
        s.alarm_badge.configure(textvariable=s._camera_alarm_label_var)
        s.alarm_badge.pack(anchor=tk.W, pady=(0, 4))

    def _build_audio_tab(
        self, parent, vol, gate_db, gate_min, gate_max, on_vol, on_gate, on_preset,
    ) -> None:
        s = self.shell
        audio = SectionCard(parent, "REPRODUCCIÓN")
        audio.pack(fill=tk.X, padx=4, pady=(4, 4))

        ctk.CTkLabel(audio.body, text="Volumen", font=th.muted_font()).pack(anchor=tk.W)
        s.vol_slider = ctk.CTkSlider(
            audio.body, from_=0, to=100, number_of_steps=100,
            command=lambda v: on_vol(float(v)),
        )
        s.vol_slider.set(vol)
        s.vol_slider.pack(fill=tk.X, pady=(4, 0))
        s._vol_label_var = tk.StringVar(value=f"{int(vol)} %")
        ctk.CTkLabel(
            audio.body, textvariable=s._vol_label_var,
            font=th.small_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W, pady=(0, th.SPACE_S))

        gate = SectionCard(parent, "PUERTA DE RUIDO")
        gate.pack(fill=tk.X, padx=4, pady=4)

        ctk.CTkLabel(gate.body, text="Umbral de ruido", font=th.muted_font()).pack(anchor=tk.W)
        s.gate_slider = ctk.CTkSlider(
            gate.body, from_=gate_min, to=gate_max, number_of_steps=int(gate_max - gate_min),
            command=lambda v: on_gate(float(v)),
        )
        s.gate_slider.set(gate_db)
        s.gate_slider.pack(fill=tk.X, pady=(4, 0))
        s._gate_label_var = tk.StringVar(value=f"{gate_db:.0f} dB")
        ctk.CTkLabel(
            gate.body, textvariable=s._gate_label_var,
            font=th.small_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W, pady=(0, 6))

        presets = ctk.CTkFrame(gate.body, fg_color="transparent")
        presets.pack(fill=tk.X, pady=(0, th.SPACE_S))
        s._preset_buttons = {}
        for label, db in (("Llanto", -38), ("Suave", -48), ("Off", -90)):
            btn = ctk.CTkButton(
                presets, text=label, width=72, height=26,
                **th.chrome_button_kwargs(),
                font=th.small_font(),
                command=lambda d=db: on_preset(d),
            )
            btn.pack(side=tk.LEFT, padx=(0, 6))
            s._preset_buttons[float(db)] = btn
        s.highlight_gate_preset(gate_db)

        ctk.CTkLabel(
            gate.body,
            text="Solo pasa audio por encima del umbral (antes del volumen). "
                 "La línea roja del medidor marca el umbral.",
            font=th.caption_font(), text_color=th.TEXT_MUTED, wraplength=th.sidebar_width() - 40,
            justify=tk.LEFT,
        ).pack(anchor=tk.W)

    def _build_motion_tab(
        self, parent, motion, on_change,
        on_ptz_move, on_ptz_stop, on_ptz_reset, on_ptz_toast,
    ) -> None:
        s = self.shell
        mov = SectionCard(parent, "VISUALIZACIÓN")
        mov.pack(fill=tk.X, padx=4, pady=(4, 4))
        body = mov.body

        s._motion_live_var = tk.BooleanVar(value=bool(motion.get("show_live_overlay", False)))
        ctk.CTkSwitch(
            body, text="Overlay movimiento", variable=s._motion_live_var,
            command=lambda: on_change("show_live_overlay", s._motion_live_var.get()),
        ).pack(anchor=tk.W, pady=2)

        s._motion_zones_var = tk.BooleanVar(value=bool(motion.get("show_configured_zones", False)))
        ctk.CTkSwitch(
            body, text="Zonas MD cámara", variable=s._motion_zones_var,
            command=lambda: on_change("show_configured_zones", s._motion_zones_var.get()),
        ).pack(anchor=tk.W, pady=2)

        s._motion_auto_var = tk.BooleanVar(value=bool(motion.get("auto_zoom_enabled", False)))
        ctk.CTkSwitch(
            body, text="Zoom automático", variable=s._motion_auto_var,
            command=lambda: on_change("auto_zoom.enabled", s._motion_auto_var.get()),
        ).pack(anchor=tk.W, pady=2)

        s._motion_ptz_caps_var = tk.StringVar(value="PTZ: …")
        ctk.CTkLabel(
            body, textvariable=s._motion_ptz_caps_var,
            font=th.caption_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W, pady=(0, 4))

        tune = SectionCard(parent, "AJUSTES")
        tune.pack(fill=tk.X, padx=4, pady=4)
        tb = tune.body

        ctk.CTkLabel(tb, text="Sensibilidad", font=th.muted_font()).pack(anchor=tk.W)
        s._motion_sens_slider = ctk.CTkSlider(
            tb, from_=0, to=100, number_of_steps=100,
            command=lambda v: on_change("sensitivity", float(v)),
        )
        s._motion_sens_slider.set(float(motion.get("sensitivity", 50)))
        s._motion_sens_slider.pack(fill=tk.X, pady=(2, 4))

        ctk.CTkLabel(tb, text="Segundos sin movimiento", font=th.muted_font()).pack(anchor=tk.W)
        s._motion_return_slider = ctk.CTkSlider(
            tb, from_=1, to=30, number_of_steps=29,
            command=lambda v: on_change("auto_zoom.return_sec", float(v)),
        )
        s._motion_return_slider.set(float(motion.get("auto_zoom_return_sec", 5)))
        s._motion_return_slider.pack(fill=tk.X, pady=(2, 4))

        ctk.CTkLabel(tb, text="Modo zoom", font=th.muted_font()).pack(anchor=tk.W)
        s._motion_mode = ctk.CTkOptionMenu(
            tb,
            values=["auto", "digital", "ptz", "ptz_pan_digital_zoom"],
            command=lambda v: on_change("auto_zoom.mode", v),
        )
        s._motion_mode.set(str(motion.get("auto_zoom_mode", "auto")))
        s._motion_mode.pack(fill=tk.X, pady=(2, 4))

        ptz_row = ctk.CTkFrame(tb, fg_color="transparent")
        ptz_row.pack(fill=tk.X, pady=(0, 4))
        ctk.CTkLabel(ptz_row, text="Vel. PTZ", font=th.muted_font()).pack(side=tk.LEFT)
        s._motion_ptz_speed = ctk.CTkSlider(
            ptz_row, from_=0, to=4, number_of_steps=4, width=100,
            command=lambda v: on_change("auto_zoom.ptz_speed", int(round(float(v)))),
        )
        s._motion_ptz_speed.set(float(motion.get("auto_zoom_ptz_speed", 2)))
        s._motion_ptz_speed.pack(side=tk.RIGHT)

        presets = ctk.CTkFrame(tb, fg_color="transparent")
        presets.pack(fill=tk.X, pady=(0, 4))
        for label, key in (("Sensible", "sensitive"), ("Normal", "normal"), ("Estricto", "strict")):
            ctk.CTkButton(
                presets, text=label, width=72, height=26,
                **th.chrome_button_kwargs(), font=th.small_font(),
                command=lambda k=key: on_change("preset", k),
            ).pack(side=tk.LEFT, padx=(0, 6))

        btn_row = ctk.CTkFrame(tb, fg_color="transparent")
        btn_row.pack(fill=tk.X, pady=(0, 4))
        ctk.CTkButton(
            btn_row, text="Actualizar zonas", width=110, height=26,
            **th.chrome_button_kwargs(), font=th.small_font(),
            command=lambda: on_change("refresh_zones", True),
        ).pack(side=tk.LEFT, padx=(0, 6))
        ctk.CTkButton(
            btn_row, text="Probar PTZ", width=90, height=26,
            **th.chrome_button_kwargs(), font=th.small_font(),
            command=lambda: on_change("test_ptz", True),
        ).pack(side=tk.LEFT)

        ctk.CTkLabel(
            tb, text="Rojo = movimiento · Azul = zonas MD",
            font=th.caption_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W, pady=(0, 4))

        ptz_sec = SectionCard(parent, "PTZ MANUAL")
        ptz_sec.pack(fill=tk.X, padx=4, pady=4)
        s.ptz_pad = PtzPad(
            ptz_sec.body,
            on_move=on_ptz_move,
            on_stop=on_ptz_stop,
            on_reset=on_ptz_reset,
            on_move_label=on_ptz_toast,
        )
        s.ptz_pad.pack(pady=4)
        ctk.CTkLabel(
            ptz_sec.body, text="También: flechas del teclado · 0 = reset",
            font=th.caption_font(), text_color=th.TEXT_MUTED,
        ).pack(anchor=tk.W)

        s._on_motion_change = on_change

    def _build_advanced_tab(self, parent, motion, on_change, params_display: str) -> None:
        s = self.shell
        tech = SectionCard(parent, "TÉCNICO")
        tech.pack(fill=tk.X, padx=4, pady=(4, 4))
        s._params_label = ctk.CTkLabel(
            tech.body, text=params_display, justify=tk.LEFT,
            font=th.small_font(), text_color=th.TEXT_MUTED,
            wraplength=th.sidebar_width() - 40,
        )
        s._params_label.pack(anchor=tk.W)
        tech_row = ctk.CTkFrame(tech.body, fg_color="transparent")
        tech_row.pack(anchor=tk.W, pady=(6, 0), fill=tk.X)
        for var in (s.resolution_var, s.display_size_var, s.decode_backend_var, s.volume_var):
            ctk.CTkLabel(
                tech_row, textvariable=var, font=th.small_font(), text_color=th.TEXT_MUTED,
            ).pack(anchor=tk.W, pady=1)

        adv_sec = SectionCard(parent, "MOVIMIENTO AVANZADO")
        adv_sec.pack(fill=tk.X, padx=4, pady=4)
        adv = adv_sec.body
        s._motion_adv_vars = {}
        for key, label, default in (
            ("debug_fsm_overlay", "Debug FSM", False),
            ("ignore_camera_md_disabled", "Ignorar MD off en cámara", False),
            ("require_audio_gate", "Zoom solo con audio", False),
            ("ignore_zones_outside_md", "Solo movimiento en zonas MD", False),
            ("flash_alarm_border", "Borde alarma CGI", False),
            ("privacy_mask_overlay", "Máscaras privacidad OSD", False),
            ("heatmap.enabled", "Mapa de calor", False),
            ("snapshot_on_motion.enabled", "Snapshot al movimiento", False),
            ("auto_zoom.return_use_ptz_reset", "ptzReset al volver", True),
            ("auto_zoom.return_use_zoom_out", "zoomOut al volver", True),
        ):
            var = tk.BooleanVar(value=bool(motion.get(key.replace(".", "_"), default)))
            if "." in key:
                parts = key.split(".")
                nested = motion
                for p in parts[:-1]:
                    nested = nested.get(p, {}) if isinstance(nested, dict) else {}
                var.set(bool(nested.get(parts[-1], default)) if isinstance(nested, dict) else default)
            s._motion_adv_vars[key] = var
            ctk.CTkSwitch(
                adv, text=label, variable=var,
                command=lambda k=key, v=var: on_change(k, v.get()),
            ).pack(anchor=tk.W, pady=1)

        ctk.CTkLabel(adv, text="Perfil", font=th.muted_font()).pack(anchor=tk.W, pady=(6, 0))
        prof_row = ctk.CTkFrame(adv, fg_color="transparent")
        prof_row.pack(fill=tk.X, pady=2)
        s._motion_profile_menu = ctk.CTkOptionMenu(
            prof_row, values=["(ninguno)"] + list(motion.get("profile_names", [])),
            command=lambda v: on_change("active_profile", None if v == "(ninguno)" else v),
        )
        s._motion_profile_menu.set(motion.get("active_profile") or "(ninguno)")
        s._motion_profile_menu.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ctk.CTkButton(
            prof_row, text="Guardar", width=56, height=24, font=th.small_font(),
            command=lambda: on_change("save_profile_prompt", True),
        ).pack(side=tk.RIGHT, padx=(4, 0))
        ctk.CTkButton(
            prof_row, text="Borrar", width=56, height=24, font=th.small_font(),
            **th.chrome_button_kwargs(danger=True),
            command=lambda: on_change("delete_profile", s._motion_profile_menu.get()),
        ).pack(side=tk.RIGHT, padx=(4, 0))

        ctk.CTkLabel(adv, text="Detección", font=th.muted_font()).pack(anchor=tk.W, pady=(8, 0))
        self._add_motion_slider(
            adv, "Retardo activación (s)", "trigger_hold_sec", 0.0, 3.0, 30,
            float(motion.get("trigger_hold_sec", 0.5)), on_change,
        )
        self._add_motion_slider(
            adv, "Umbral movimiento", "trigger_level", 0, 100, 100,
            float(motion.get("trigger_level", 15)), on_change,
        )
        self._add_motion_slider(
            adv, "Zoom máx. digital", "max_digital", 1.0, 5.0, 40,
            float(motion.get("auto_zoom_max_digital", 3.0)), on_change, key_prefix="auto_zoom.",
        )

        ctk.CTkLabel(adv, text="Overlay live", font=th.muted_font()).pack(anchor=tk.W, pady=(8, 0))
        s._motion_live_style = ctk.CTkOptionMenu(
            adv, values=["boxes", "filled", "contour", "crosshair"],
            command=lambda v: on_change("live_overlay_style", v),
        )
        s._motion_live_style.set(str(motion.get("live_overlay_style", "boxes")))
        s._motion_live_style.pack(fill=tk.X, pady=2)

        ctk.CTkLabel(adv, text="Zonas MD fuente", font=th.muted_font()).pack(anchor=tk.W, pady=(8, 0))
        s._motion_zones_source = ctk.CTkOptionMenu(
            adv, values=["auto", "config", "config1", "config2"],
            command=lambda v: on_change("zones_config_source", v),
        )
        s._motion_zones_source.set(str(motion.get("zones_config_source", "auto")))
        s._motion_zones_source.pack(fill=tk.X, pady=2)

        ctk.CTkLabel(adv, text="Carpeta snapshots", font=th.muted_font()).pack(anchor=tk.W, pady=(8, 0))
        s._motion_snap_dir = ctk.CTkEntry(adv, placeholder_text="~/Pictures/foscam-motion")
        s._motion_snap_dir.insert(0, str(motion.get("snapshot_dir", "~/Pictures/foscam-motion")))
        s._motion_snap_dir.bind(
            "<FocusOut>",
            lambda e: on_change("snapshot_on_motion.dir", s._motion_snap_dir.get()),
        )
        s._motion_snap_dir.pack(fill=tk.X, pady=2)

        self._add_motion_slider(
            adv, "Heatmap decay (s)", "decay_sec", 30, 600, 57,
            float(motion.get("heatmap_decay_sec", 120)), on_change, key_prefix="heatmap.",
        )

        s._motion_show_legend = tk.BooleanVar(value=bool(motion.get("show_legend", True)))
        ctk.CTkSwitch(
            adv, text="Mostrar leyenda", variable=s._motion_show_legend,
            command=lambda: on_change("show_legend", s._motion_show_legend.get()),
        ).pack(anchor=tk.W, pady=2)

    def _add_motion_slider(self, parent, label, key, vmin, vmax, steps, initial, on_change, key_prefix=""):
        ctk.CTkLabel(parent, text=label, font=th.muted_font()).pack(anchor=tk.W)
        full_key = f"{key_prefix}{key}" if key_prefix else key
        slider = ctk.CTkSlider(
            parent, from_=vmin, to=vmax, number_of_steps=max(1, steps),
            command=lambda v, k=full_key: on_change(
                k, float(v) if isinstance(vmin, float) else int(round(float(v))),
            ),
        )
        slider.set(initial)
        slider.pack(fill=tk.X, pady=(2, 4))
        attr = f"_motion_slider_{full_key.replace('.', '_')}"
        setattr(self.shell, attr, slider)
