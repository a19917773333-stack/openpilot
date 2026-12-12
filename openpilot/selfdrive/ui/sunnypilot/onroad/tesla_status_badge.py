import raylib_nb as rl

from openpilot.selfdrive.ui.sunnypilot.onroad.catch_up_badge import (
  BOTTOM_MARGIN,
  PAD_Y as CATCH_UP_PAD_Y,
  RIGHT_MARGIN,
  TEXT_SIZE as CATCH_UP_TEXT_SIZE,
)
from openpilot.selfdrive.ui.sunnypilot.onroad.developer_ui import get_bottom_dev_ui_offset
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget


FSD_BRIDGE_LAT_TEXT = "FSD Bridge Lat"
FSD_BRIDGE_LONG_TEXT = "FSD Bridge Long"
SERVICE_MODE_TEXT = "Service Mode"
CATCH_UP_TEXT = "No Accel Limit"
TEXT_SIZE = 48
PAD_X = 24
PAD_Y = 14
BADGE_GAP = 10
BG_COLOR = rl.Color(0, 0, 0, 130)
FSD_BRIDGE_LAT_COLOR = rl.Color(0x38, 0xbd, 0xf8, 0xff)
FSD_BRIDGE_LONG_COLOR = rl.Color(0x80, 0xd8, 0xa6, 0xff)
SERVICE_MODE_COLOR = rl.Color(0xf5, 0x9e, 0x0b, 0xff)


class TeslaStatusBadgeRenderer(Widget):
  def __init__(self):
    super().__init__()
    self._font = gui_app.font(FontWeight.SEMI_BOLD)
    self._badges: list[tuple[str, rl.Color]] = []
    self._catch_up_active = False

    self._panel_w = max(
      measure_text_cached(self._font, text, TEXT_SIZE).x
      for text in (FSD_BRIDGE_LAT_TEXT, FSD_BRIDGE_LONG_TEXT, SERVICE_MODE_TEXT)
    ) + PAD_X * 2
    self._panel_h = measure_text_cached(self._font, SERVICE_MODE_TEXT, TEXT_SIZE).y + PAD_Y * 2
    self._catch_up_h = measure_text_cached(self._font, CATCH_UP_TEXT, CATCH_UP_TEXT_SIZE).y + CATCH_UP_PAD_Y * 2

  def update(self):
    car_state_sp = ui_state.sm["carStateSP"]
    self._catch_up_active = bool(getattr(car_state_sp, "catchUpActive", False))

    self._badges = []
    if getattr(car_state_sp, "serviceModeActive", False):
      self._badges.append((SERVICE_MODE_TEXT, SERVICE_MODE_COLOR))
    if getattr(car_state_sp, "fsdBridgeLongActive", False):
      self._badges.append((FSD_BRIDGE_LONG_TEXT, FSD_BRIDGE_LONG_COLOR))
    if getattr(car_state_sp, "fsdBridgeLatActive", False):
      self._badges.append((FSD_BRIDGE_LAT_TEXT, FSD_BRIDGE_LAT_COLOR))

  def _draw_badge(self, x: float, y: float, text: str, color: rl.Color) -> None:
    panel = rl.Rectangle(x, y, self._panel_w, self._panel_h)
    rl.draw_rectangle_rounded(panel, 0.08, 10, BG_COLOR)
    text_width = measure_text_cached(self._font, text, TEXT_SIZE).x
    rl.draw_text_ex(
      self._font,
      text,
      rl.Vector2(x + (self._panel_w - text_width) / 2, y + PAD_Y),
      TEXT_SIZE,
      0,
      color,
    )

  def _render(self, rect: rl.Rectangle):
    if not self._badges:
      return

    x = rect.x + rect.width - RIGHT_MARGIN - self._panel_w
    y = rect.y + rect.height - BOTTOM_MARGIN - self._panel_h - get_bottom_dev_ui_offset()
    if self._catch_up_active:
      y -= self._catch_up_h + BADGE_GAP

    for index, (text, color) in enumerate(self._badges):
      self._draw_badge(x, y - index * (self._panel_h + BADGE_GAP), text, color)
