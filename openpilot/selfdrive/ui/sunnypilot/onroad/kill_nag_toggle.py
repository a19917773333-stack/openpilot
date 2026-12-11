"""
Tesla NAG quick toggles for the onroad screen.

Draws Kill NAG and SL NAG switches side by side in the bottom-left corner of the
camera view. The matching persistent params are packed into the Tesla feature
flags and sent over USB (0xF4) by pandad.
"""
import raylib_nb as rl

from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

PARAM_KILL_NAG = "TeslaKillNag"
PARAM_SL_NAG = "TeslaSLNag"

SWITCH_SIZE = 150
SWITCH_GAP = 12
SWITCH_MARGIN_X = 24
SWITCH_MARGIN_BOTTOM = 140
SWITCH_ROUNDNESS = 0.18

COLOR_KILL_ON = rl.Color(0x16, 0x7F, 0x40, 215)
COLOR_KILL_ON_PRESSED = rl.Color(0x12, 0x69, 0x35, 235)
COLOR_SL_ON = rl.Color(0x16, 0x78, 0xD2, 215)
COLOR_SL_ON_PRESSED = rl.Color(0x11, 0x63, 0xAF, 235)
COLOR_OFF = rl.Color(0x20, 0x20, 0x20, 190)
COLOR_OFF_PRESSED = rl.Color(0x34, 0x34, 0x34, 225)
COLOR_BORDER = rl.Color(0xFF, 0xFF, 0xFF, 70)


class KillNagToggle(Widget):
  """Bottom-left square switch bound to a Tesla NAG param."""

  PARAM_KEY = PARAM_KILL_NAG
  OTHER_PARAM_KEY = PARAM_SL_NAG
  TITLE = "KILL"
  X_OFFSET = 0
  COLOR_ON = COLOR_KILL_ON
  COLOR_ON_PRESSED = COLOR_KILL_ON_PRESSED

  def __init__(self):
    super().__init__()
    self._font_bold = gui_app.font(FontWeight.BOLD)
    self._font_medium = gui_app.font(FontWeight.MEDIUM)
    self.set_rect(rl.Rectangle(0, 0, SWITCH_SIZE, SWITCH_SIZE))

  @property
  def active(self) -> bool:
    return ui_state.params.get_bool(self.PARAM_KEY)

  def toggle(self) -> None:
    enabled = not self.active
    ui_state.params.put_bool(self.PARAM_KEY, enabled)
    if enabled:
      ui_state.params.put_bool(self.OTHER_PARAM_KEY, False)

  def anchored_rect(self, content_rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(int(content_rect.x + SWITCH_MARGIN_X + self.X_OFFSET),
                        int(content_rect.y + content_rect.height - SWITCH_SIZE - SWITCH_MARGIN_BOTTOM),
                        SWITCH_SIZE, SWITCH_SIZE)

  def _render(self, rect: rl.Rectangle) -> None:
    active = self.active
    if active:
      background = self.COLOR_ON_PRESSED if self.is_pressed else self.COLOR_ON
    else:
      background = COLOR_OFF_PRESSED if self.is_pressed else COLOR_OFF

    rl.draw_rectangle_rounded(rect, SWITCH_ROUNDNESS, 12, background)
    rl.draw_rectangle_rounded_lines_ex(rect, SWITCH_ROUNDNESS, 12, 3, COLOR_BORDER)

    self._draw_centered(self.TITLE, rect, 20, 30, self._font_medium, rl.Color(255, 255, 255, 220))
    self._draw_centered("NAG", rect, 54, 46, self._font_bold, rl.WHITE)
    state_color = rl.Color(255, 255, 255, 235) if active else rl.Color(190, 190, 190, 205)
    self._draw_centered("ON" if active else "OFF", rect, 110, 26, self._font_medium, state_color)

  @staticmethod
  def _draw_centered(text, rect, y_offset, size, font, color) -> None:
    width = measure_text_cached(font, text, size).x
    rl.draw_text_ex(font, text,
                    rl.Vector2(rect.x + (rect.width - width) / 2, rect.y + y_offset), size, 0, color)


class SLNagToggle(KillNagToggle):
  """Blue SL NAG switch immediately to the right of Kill NAG."""

  PARAM_KEY = PARAM_SL_NAG
  OTHER_PARAM_KEY = PARAM_KILL_NAG
  TITLE = "SL"
  X_OFFSET = SWITCH_SIZE + SWITCH_GAP
  COLOR_ON = COLOR_SL_ON
  COLOR_ON_PRESSED = COLOR_SL_ON_PRESSED
