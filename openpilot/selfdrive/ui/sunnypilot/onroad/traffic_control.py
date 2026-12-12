from __future__ import annotations

from dataclasses import dataclass
import time

import pyray as rl

from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.onroad.hud_renderer import UI_CONFIG
from openpilot.sunnypilot.selfdrive.traffic_control.controller import TrafficControlPhase
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget


RED = rl.Color(255, 72, 72, 255)
AMBER = rl.Color(255, 190, 50, 255)
GREEN = rl.Color(53, 220, 118, 255)
LAMP_OFF = rl.Color(65, 69, 76, 220)
BORDER = rl.Color(255, 255, 255, 38)
TRAFFIC_CARD_WIDTH = 128.0
TRAFFIC_CARD_HEIGHT = 256.0
TRAFFIC_CARD_TOP_OFFSET = 47.0
TRAFFIC_LIGHT_HOUSING_WIDTH = 104.0
TRAFFIC_LIGHT_HOUSING_HEIGHT = 232.0
TRAFFIC_LIGHT_RADIUS = 20.0
CONTROL_OUTLINE = rl.Color(64, 156, 255, 255)
TRAFFIC_INFO_WIDTH = 196.0
TRAFFIC_INFO_HEIGHT = 148.0
TRAFFIC_INFO_GAP = 12.0
TRAFFIC_INFO_TOP_OFFSET = 42.0
CAPTURE_SECONDS = 1.0
RAW_LIGHT_LABELS = {0: "NONE", 1: "RED", 2: "GREEN", 3: "YELLOW", 4: "OFF"}
RAW_LIGHT_COLORS = {1: RED, 2: GREEN, 3: AMBER, 4: LAMP_OFF}


def traffic_card_rect(rect: rl.Rectangle) -> rl.Rectangle:
  return rl.Rectangle(
    rect.x + 46.0,
    rect.y + UI_CONFIG.header_height + TRAFFIC_CARD_TOP_OFFSET,
    TRAFFIC_CARD_WIDTH,
    TRAFFIC_CARD_HEIGHT,
  )


def traffic_info_rect(icon: rl.Rectangle) -> rl.Rectangle:
  return rl.Rectangle(
    icon.x + icon.width + TRAFFIC_INFO_GAP,
    icon.y + TRAFFIC_INFO_TOP_OFFSET,
    TRAFFIC_INFO_WIDTH,
    TRAFFIC_INFO_HEIGHT,
  )


def traffic_control_highlighted(state: TrafficSignalDisplayState) -> bool:
  # Blue means control is applied in the current plan.
  return bool(state.visible and state.control_active and not state.driver_override_active
              and state.phase not in (int(TrafficControlPhase.off), int(TrafficControlPhase.passed)))


@dataclass(frozen=True)
class TrafficSignalDisplayState:
  visible: bool = False
  has_signal: bool = False
  control_active: bool = False
  driver_override_active: bool = False
  light_state: int = 0
  phase: int = int(TrafficControlPhase.off)
  flashing: bool = False
  raw_valid: bool = False
  raw_light_state: int = -1
  stop_line_distance: float = 0.0

  @classmethod
  def from_plan(cls, target, raw_target=None, *, valid: bool = True) -> TrafficSignalDisplayState:
    if not valid:
      return cls()
    phase = int(target.phase)
    mode = int(target.mode)
    light = int(target.lightState)
    raw_distance = float(target.rawDistance)
    raw_light = int(getattr(raw_target, "lightState", -1)) if raw_target is not None else -1
    stop_line_distance = float(getattr(raw_target, "distance", 255.0)) if raw_target is not None else 255.0
    raw_valid = bool(
      raw_target is not None
      and bool(getattr(raw_target, "available", False))
      and bool(getattr(target, "rawObservationFresh", False))
      and raw_light in RAW_LIGHT_LABELS
      and 0.0 <= stop_line_distance < 255.0
    )
    # Explicit DBC OFF (4) has no ordinary RED/GREEN quality. Only a confirmed
    # flash STOP may animate it as the dark half of a flashing-green signal.
    confirmed_off_flash = phase == int(TrafficControlPhase.flashingGreenStop) and light == 4
    has_signal = bool(
      (int(target.quality) > 0 or confirmed_off_flash)
      and 0.0 <= raw_distance <= 200.0
      and (0 <= light <= 3 or confirmed_off_flash)
      and phase != int(TrafficControlPhase.passed)
    )
    return cls(
      visible=mode == 4,
      has_signal=has_signal,
      control_active=bool(target.applied),
      driver_override_active=bool(target.driverOverrideActive),
      light_state=light,
      phase=phase,
      flashing=has_signal and phase == int(TrafficControlPhase.flashingGreenStop),
      raw_valid=raw_valid,
      raw_light_state=raw_light if raw_valid else -1,
      stop_line_distance=stop_line_distance if raw_valid else 0.0,
    )


_latest_traffic_display_state = TrafficSignalDisplayState()
_latest_traffic_display_frame = 0


def write_traffic_ui_debug(target, sm) -> None:
  plan_available = bool(
    sm.seen["longitudinalPlanSP"]
    and sm.alive["longitudinalPlanSP"]
    and sm.valid["longitudinalPlanSP"]
  )
  target.trafficPlanAvailable = plan_available
  if plan_available:
    plan = sm["longitudinalPlanSP"].teslaTrafficControl
    target.trafficPlanMonoTime = int(sm.logMonoTime["longitudinalPlanSP"])
    target.trafficPlanLightState = int(plan.lightState)
    target.trafficPlanPhase = int(plan.phase)
  target.trafficDisplayFrame = _latest_traffic_display_frame
  target.trafficDisplayedVisible = _latest_traffic_display_state.visible
  target.trafficDisplayedHasSignal = _latest_traffic_display_state.has_signal
  target.trafficDisplayedLightState = _latest_traffic_display_state.light_state
  target.trafficDisplayedPhase = _latest_traffic_display_state.phase
  target.trafficDisplayedControlActive = _latest_traffic_display_state.control_active


class TrafficControlRenderer(Widget):
  """Traffic signal driven by the final plan, with raw Tesla CAN status."""

  def __init__(self) -> None:
    super().__init__()
    self.state = TrafficSignalDisplayState()
    self._info_font = gui_app.font(FontWeight.SEMI_BOLD)
    self._capture_font = gui_app.font(FontWeight.BOLD)
    self._capture_count: int | None = None
    self._capture_until = 0.0
    self._capture_text = "Traffic light captured"

  @staticmethod
  def _raw_target(sm):
    service = "carStateSP"
    if not (sm.seen.get(service, False) and sm.alive.get(service, False) and sm.valid.get(service, False)):
      return None
    return sm[service].teslaTrafficControl

  def update(self) -> None:
    global _latest_traffic_display_frame, _latest_traffic_display_state
    sm = ui_state.sm
    if not sm.alive["longitudinalPlanSP"] or not sm.valid["longitudinalPlanSP"]:
      self.state = TrafficSignalDisplayState()
      _latest_traffic_display_state = self.state
      _latest_traffic_display_frame = gui_app.frame
      return
    # updated is a one-poll pulse, not an acknowledgement by this renderer.
    # A skipped HUD frame must not leave an older lamp/control outline cached
    # after a newer healthy plan has already arrived.
    self.state = TrafficSignalDisplayState.from_plan(
      sm["longitudinalPlanSP"].teslaTrafficControl,
      self._raw_target(sm),
      valid=bool(sm.valid["longitudinalPlanSP"]),
    )
    _latest_traffic_display_state = self.state
    _latest_traffic_display_frame = gui_app.frame

  def _render(self, rect: rl.Rectangle) -> None:
    self._note_capture()
    self._draw_capture(rect)
    if not self.state.visible:
      return

    icon = traffic_card_rect(rect)
    housing = rl.Rectangle(icon.x + 12, icon.y + 12, TRAFFIC_LIGHT_HOUSING_WIDTH, TRAFFIC_LIGHT_HOUSING_HEIGHT)
    highlighted = traffic_control_highlighted(self.state)
    if highlighted:
      rl.draw_rectangle_rounded(icon, 0.6, 24, rl.Color(CONTROL_OUTLINE.r, CONTROL_OUTLINE.g, CONTROL_OUTLINE.b, 38))
    rl.draw_rectangle_rounded(housing, 0.6, 24, rl.Color(12, 15, 19, 210))
    rl.draw_rectangle_rounded_lines_ex(housing, 0.6, 24, 5.0 if highlighted else 2.0,
                                       CONTROL_OUTLINE if highlighted else BORDER)

    for index, (color, light) in enumerate(zip((RED, AMBER, GREEN), (1, 3, 2), strict=True)):
      center = rl.Vector2(housing.x + housing.width / 2, housing.y + housing.height * (2 * index + 1) / 6)
      active = self.state.has_signal and self.state.light_state == light
      if self.state.has_signal and self.state.flashing and light == 2:
        active = int(gui_app.frame / max(1, gui_app.target_fps // 2)) % 2 == 0
      if active:
        rl.draw_circle_v(center, TRAFFIC_LIGHT_RADIUS + 6, rl.Color(color.r, color.g, color.b, 35))
      rl.draw_circle_v(center, TRAFFIC_LIGHT_RADIUS, color if active else LAMP_OFF)

    self._draw_info_panel(icon)

  def _draw_info_panel(self, icon: rl.Rectangle) -> None:
    panel = traffic_info_rect(icon)
    rl.draw_rectangle_rounded(panel, 0.18, 12, rl.Color(12, 15, 19, 205))
    rl.draw_rectangle_rounded_lines_ex(panel, 0.18, 12, 2, BORDER)

    swatch = rl.Vector2(panel.x + 22, panel.y + 27)
    swatch_color = RAW_LIGHT_COLORS.get(self.state.raw_light_state, LAMP_OFF) if self.state.raw_valid else LAMP_OFF
    rl.draw_circle_v(swatch, 8, swatch_color)

    light_label = RAW_LIGHT_LABELS.get(self.state.raw_light_state, "--") if self.state.raw_valid else "--"
    rl.draw_text_ex(self._info_font, f"RAW {light_label}", rl.Vector2(panel.x + 40, panel.y + 14), 24, 0, rl.WHITE)
    rl.draw_text_ex(self._info_font, "STOP LINE", rl.Vector2(panel.x + 16, panel.y + 66), 20, 0,
                    rl.Color(196, 202, 210, 255))
    distance_text = f"{self.state.stop_line_distance:.1f} m" if self.state.raw_valid else "-- m"
    rl.draw_text_ex(self._info_font, distance_text, rl.Vector2(panel.x + 16, panel.y + 92), 32, 0, rl.WHITE)

  def _note_capture(self) -> None:
    sm = ui_state.sm
    service = "trafficLightCollect"
    started_frame = int(getattr(ui_state, "started_frame", 0))
    if int(sm.recv_frame.get(service, 0)) < started_frame:
      return
    if not (sm.seen.get(service, False) and sm.alive.get(service, False) and sm.valid.get(service, False)):
      return
    count = int(sm[service].savedCount)
    if self._capture_count is None or count < self._capture_count:
      self._capture_count = count
      return
    if count > self._capture_count:
      self._capture_count = count
      self._capture_text = f"Traffic light captured {count}"
      self._capture_until = time.monotonic() + CAPTURE_SECONDS

  def _draw_capture(self, rect: rl.Rectangle) -> None:
    if time.monotonic() >= self._capture_until:
      return
    font_size = 56
    text_size = measure_text_cached(self._capture_font, self._capture_text, font_size)
    pad_x, pad_y = 40, 20
    panel = rl.Rectangle(
      rect.x + (rect.width - text_size.x - pad_x * 2) / 2,
      rect.y + (rect.height - text_size.y - pad_y * 2) / 2,
      text_size.x + pad_x * 2,
      text_size.y + pad_y * 2,
    )
    rl.draw_rectangle_rounded(panel, 0.15, 10, rl.Color(21, 21, 21, 241))
    rl.draw_text_ex(self._capture_font, self._capture_text, rl.Vector2(panel.x + pad_x, panel.y + pad_y),
                    font_size, 0, rl.WHITE)
