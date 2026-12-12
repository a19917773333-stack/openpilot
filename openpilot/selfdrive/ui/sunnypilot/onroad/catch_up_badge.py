import raylib_nb as rl

from openpilot.selfdrive.ui.sunnypilot.onroad.developer_ui import get_bottom_dev_ui_offset
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget


NO_ACCEL_LIMIT_TEXT = "No Accel Limit"
TEXT_SIZE = 56
PAD_X = 28
PAD_Y = 18
RIGHT_MARGIN = 36
BOTTOM_MARGIN = 24
BG_COLOR = rl.Color(0, 0, 0, 130)
NO_ACCEL_LIMIT_COLOR = rl.WHITE


class CatchUpBadgeRenderer(Widget):
  def __init__(self):
    super().__init__()
    self._font = gui_app.font(FontWeight.SEMI_BOLD)
    self._catch_up_active = False

    text_size = measure_text_cached(self._font, NO_ACCEL_LIMIT_TEXT, TEXT_SIZE)
    self._panel_w = text_size.x + PAD_X * 2
    self._panel_h = text_size.y + PAD_Y * 2

  def update(self):
    self._catch_up_active = bool(ui_state.sm["carStateSP"].catchUpActive)

  def _render(self, rect: rl.Rectangle):
    if not self._catch_up_active:
      return

    panel_x = rect.x + rect.width - RIGHT_MARGIN - self._panel_w
    panel_y = rect.y + rect.height - BOTTOM_MARGIN - self._panel_h - get_bottom_dev_ui_offset()
    panel = rl.Rectangle(panel_x, panel_y, self._panel_w, self._panel_h)
    rl.draw_rectangle_rounded(panel, 0.08, 10, BG_COLOR)

    text_width = measure_text_cached(self._font, NO_ACCEL_LIMIT_TEXT, TEXT_SIZE).x
    rl.draw_text_ex(
      self._font,
      NO_ACCEL_LIMIT_TEXT,
      rl.Vector2(panel_x + (self._panel_w - text_width) / 2, panel_y + PAD_Y),
      TEXT_SIZE,
      0,
      NO_ACCEL_LIMIT_COLOR,
    )
