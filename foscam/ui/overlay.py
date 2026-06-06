"""Paneles HUD flotantes con transparencia real (Toplevel + alpha)."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional, Tuple

import customtkinter as ctk

from foscam.ui import theme as th

OVERLAY_HOVER_ALPHA = 0.94
_HOVER_LEAVE_MS = 60


def _default_idle_alpha() -> float:
    return th.overlay_idle_alpha()


class OverlayWindow:
    """Panel HUD sobre el vídeo; semitransparente hasta hover."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        idle_alpha: Optional[float] = None,
        hover_alpha: float = OVERLAY_HOVER_ALPHA,
        fg_color: Optional[str] = None,
        corner_radius: int = 12,
        framed: bool = True,
    ):
        self.master = master
        self._idle_alpha = float(idle_alpha if idle_alpha is not None else _default_idle_alpha())
        self._hover_alpha = float(hover_alpha)
        self._framed = framed
        self._hovered = False
        self._leave_after: Optional[str] = None
        self._geom: tuple[int, int, int, int] = (0, 0, 1, 1)
        self._pinned_rel: Optional[Tuple[int, int]] = None
        self._on_moved: Optional[Callable[[int, int], None]] = None
        self._drag_start: Optional[tuple[int, int, int, int]] = None

        self.win = ctk.CTkToplevel(master)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.transient(master)
        self.win.attributes("-alpha", self._idle_alpha)

        if framed:
            frame_kw = dict(
                fg_color=fg_color or th.OVERLAY_BG,
                corner_radius=corner_radius,
                border_width=1,
                border_color=th.OVERLAY_BORDER,
            )
        else:
            frame_kw = dict(
                fg_color="transparent",
                corner_radius=corner_radius,
                border_width=0,
            )
        self.body = ctk.CTkFrame(self.win, **frame_kw)
        self.body.pack(fill=tk.BOTH, expand=True)
        self._destroyed = False
        self.win.bind("<Enter>", self._on_pointer_enter, add="+")
        self.win.bind("<Leave>", self._on_pointer_leave, add="+")

    def register_widget(self, widget: tk.Misc) -> None:
        """Compat: el hover se detecta a nivel de ventana."""
        _ = widget

    @property
    def pinned_rel(self) -> Optional[Tuple[int, int]]:
        return self._pinned_rel

    def set_pinned_rel(self, x: Optional[int], y: Optional[int]) -> None:
        if x is None or y is None:
            self._pinned_rel = None
        else:
            self._pinned_rel = (int(x), int(y))

    def clear_pinned(self) -> None:
        self._pinned_rel = None

    def enable_drag(
        self,
        drag_widget: tk.Misc,
        *,
        on_moved: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        self._on_moved = on_moved
        drag_widget.bind("<ButtonPress-1>", self._drag_start_event, add="+")
        drag_widget.bind("<B1-Motion>", self._drag_motion_event, add="+")
        drag_widget.bind("<ButtonRelease-1>", self._drag_end_event, add="+")

    def _root_box(self) -> tuple[int, int, int, int]:
        root = self.master.winfo_toplevel()
        return (
            root.winfo_rootx(),
            root.winfo_rooty(),
            max(1, root.winfo_width()),
            max(1, root.winfo_height()),
        )

    def _clamp_screen_pos(self, x: int, y: int, w: int, h: int) -> tuple[int, int]:
        rx, ry, rw, rh = self._root_box()
        x = max(rx, min(int(x), rx + rw - max(1, w)))
        y = max(ry, min(int(y), ry + rh - max(1, h)))
        return x, y

    def _drag_start_event(self, event) -> None:
        if self._destroyed:
            return
        self._drag_start = (event.x_root, event.y_root, self._geom[0], self._geom[1])

    def _drag_motion_event(self, event) -> None:
        if self._destroyed or self._drag_start is None:
            return
        sx, sy, ox, oy = self._drag_start
        w, h = self._geom[2], self._geom[3]
        nx, ny = self._clamp_screen_pos(ox + event.x_root - sx, oy + event.y_root - sy, w, h)
        self.set_geometry(nx, ny, w, h, user_placed=True)

    def _drag_end_event(self, _event) -> None:
        if self._destroyed:
            return
        self._drag_start = None
        if self._pinned_rel and self._on_moved:
            self._on_moved(self._pinned_rel[0], self._pinned_rel[1])

    def _on_pointer_enter(self, _event=None) -> None:
        if self._destroyed:
            return
        if self._leave_after is not None:
            try:
                self.master.after_cancel(self._leave_after)
            except tk.TclError:
                pass
            self._leave_after = None
        self._set_hovered(True)

    def _on_pointer_leave(self, _event=None) -> None:
        if self._destroyed:
            return
        if self._leave_after is not None:
            try:
                self.master.after_cancel(self._leave_after)
            except tk.TclError:
                pass
        self._leave_after = self.master.after(_HOVER_LEAVE_MS, self._check_pointer_left)

    def _check_pointer_left(self) -> None:
        self._leave_after = None
        if self._destroyed:
            return
        try:
            x, y = self.master.winfo_pointerxy()
            w = self.win.winfo_containing(x, y)
        except tk.TclError:
            return
        if w is None or not self._is_descendant(w, self.win):
            self._set_hovered(False)

    @staticmethod
    def _is_descendant(widget: tk.Misc, ancestor: tk.Misc) -> bool:
        w: Optional[tk.Misc] = widget
        while w is not None:
            if w == ancestor:
                return True
            try:
                w = w.master
            except (tk.TclError, AttributeError):
                break
        return False

    def _set_hovered(self, hovered: bool) -> None:
        if self._hovered == hovered:
            return
        self._hovered = hovered
        try:
            alpha = self._hover_alpha if hovered else self._idle_alpha
            self.win.attributes("-alpha", alpha)
        except tk.TclError:
            pass

    def set_geometry(
        self, x: int, y: int, width: int, height: int, *, user_placed: bool = False,
    ) -> None:
        if self._destroyed:
            return
        width = max(1, int(width))
        height = max(1, int(height))
        x, y = self._clamp_screen_pos(x, y, width, height)
        geom = (int(x), int(y), width, height)
        if user_placed:
            rx, ry, _, _ = self._root_box()
            self._pinned_rel = (x - rx, y - ry)
        if geom == self._geom:
            return
        self._geom = geom
        try:
            self.win.geometry(f"{width}x{height}+{int(x)}+{int(y)}")
        except tk.TclError:
            pass

    def place_relative(
        self, rel_x: int, rel_y: int, width: int, height: int, *, user_placed: bool = False,
    ) -> None:
        rx, ry, _, _ = self._root_box()
        self.set_geometry(rx + rel_x, ry + rel_y, width, height, user_placed=user_placed)

    def reset_idle(self) -> None:
        """Fuerza opacidad en reposo (p. ej. al mostrar el panel)."""
        self._hovered = False
        if self._leave_after is not None:
            try:
                self.master.after_cancel(self._leave_after)
            except tk.TclError:
                pass
            self._leave_after = None
        try:
            self.win.attributes("-alpha", self._idle_alpha)
        except tk.TclError:
            pass

    def show(self) -> None:
        self.reset_idle()
        try:
            x, y, w, h = self._geom
            self.win.geometry(f"{w}x{h}+{x}+{y}")
            self.win.deiconify()
            self.win.lift()
        except tk.TclError:
            pass

    def hide(self) -> None:
        try:
            self.win.withdraw()
        except tk.TclError:
            pass

    def lift(self) -> None:
        try:
            self.win.lift()
        except tk.TclError:
            pass

    def destroy(self) -> None:
        self._destroyed = True
        if self._leave_after is not None:
            try:
                self.master.after_cancel(self._leave_after)
            except tk.TclError:
                pass
            self._leave_after = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass
