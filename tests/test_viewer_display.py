"""Tests de pacing y decimación del visor."""

import time

from foscam.display_pacing import (
    DISPLAY_IDLE_POLL_MS,
    DISPLAY_PROCESS_MAX_WIDTH,
    DISPLAY_MIN_INTERVAL_MS,
    cap_display_size,
    motion_analysis_needed,
    next_display_delay_ms,
    should_reconnect_after_read_failures,
    should_run_motion_analysis,
    visual_overlays_needed,
)


def test_next_display_delay_drains_queue_immediately():
    assert next_display_delay_ms(1, 0.0) == 0
    assert next_display_delay_ms(2, 0.0) == 0


def test_next_display_delay_respects_max_fps_cap():
    delay = next_display_delay_ms(0, DISPLAY_MIN_INTERVAL_MS - 1)
    assert delay == 1
    delay = next_display_delay_ms(0, DISPLAY_MIN_INTERVAL_MS)
    assert delay == DISPLAY_IDLE_POLL_MS


def test_next_display_delay_idle_poll():
    assert next_display_delay_ms(0, 0.0) == DISPLAY_IDLE_POLL_MS


def test_motion_analysis_needed_all_off():
    assert motion_analysis_needed(
        show_live_overlay=False,
        show_configured_zones=False,
        auto_zoom_enabled=False,
        heatmap_enabled=False,
        snapshot_enabled=False,
        debug_fsm_overlay=False,
    ) is False


def test_motion_analysis_needed_auto_zoom():
    assert motion_analysis_needed(
        show_live_overlay=False,
        show_configured_zones=False,
        auto_zoom_enabled=True,
        heatmap_enabled=False,
        snapshot_enabled=False,
        debug_fsm_overlay=False,
    ) is True


def test_should_run_motion_analysis_skips_when_not_needed():
    now = time.monotonic()
    assert should_run_motion_analysis(
        needed=False,
        frame_index=3,
        last_analysis_monotonic=0.0,
        now_monotonic=now,
    ) is False


def test_should_run_motion_analysis_every_n_frames():
    now = time.monotonic()
    assert should_run_motion_analysis(
        needed=True,
        frame_index=6,
        last_analysis_monotonic=now,
        now_monotonic=now,
    ) is True
    assert should_run_motion_analysis(
        needed=True,
        frame_index=1,
        last_analysis_monotonic=now,
        now_monotonic=now,
    ) is False


def test_should_run_motion_analysis_min_interval():
    now = time.monotonic()
    assert should_run_motion_analysis(
        needed=True,
        frame_index=1,
        last_analysis_monotonic=now - 0.15,
        now_monotonic=now,
    ) is True


def test_cap_display_size_scales_down():
    w, h = cap_display_size(1920, 1080, max_width=DISPLAY_PROCESS_MAX_WIDTH)
    assert w == DISPLAY_PROCESS_MAX_WIDTH
    assert h == 360


def test_cap_display_size_unchanged_when_small():
    assert cap_display_size(800, 600) == (800, 600)


def test_visual_overlays_needed_alarm_border():
    assert visual_overlays_needed(
        show_live_overlay=False,
        show_configured_zones=False,
        privacy_mask_overlay=False,
        has_privacy_masks=False,
        flash_alarm_border=True,
        alarm_active=True,
        debug_fsm_overlay=False,
    ) is True
    assert visual_overlays_needed(
        show_live_overlay=False,
        show_configured_zones=False,
        privacy_mask_overlay=False,
        has_privacy_masks=False,
        flash_alarm_border=True,
        alarm_active=False,
        debug_fsm_overlay=False,
    ) is False


def test_should_reconnect_ignores_a_single_empty_read():
    assert should_reconnect_after_read_failures(1, 0.0) is False
    assert should_reconnect_after_read_failures(9, 5.0) is False
    assert should_reconnect_after_read_failures(10, 1.0) is False
    assert should_reconnect_after_read_failures(10, 2.0) is True
