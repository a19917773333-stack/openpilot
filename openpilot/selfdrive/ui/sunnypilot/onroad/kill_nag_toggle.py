"""
Tesla Kill Nag quick toggle for the onroad screen.

Draws a square switch in the bottom-left corner of the camera view and flips the
persistent param "TeslaKillNag". pandad packs that param into the Tesla feature
flags and sends it over USB (0xF4); the panda applies bit0 to the safety layer.
"""
import raylib_nb as rl

from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

PARAM_KEY = "TeslaKillNag"

SWITCH_SIZE = 150
SWITCH_MARGIN_X = 24
SWITCH_MARGIN_BOTTOM = 140
SWITCH_ROUNDNESS = 0.18

COLOR_ON = rl.Color(0x16, 0x7F, 0x40, 215)
COLOR_ON_PRESSED = rl.Color(0x12, 0x69, 0x35, 235)
COLOR_OFF = rl.Color(0x20, 0x20, 0x20, 190)
COLOR_OFF_PRESSED = rl.Color(0x34, 0x34, 0x34, 225)
COLOR_BORDER = rl.Color(0xFF, 0xFF, 0xFF, 70)


class KillNagToggle(Widget):
  """Bottom-left square switch bound to the TeslaKillNag param."""

  def __init__(self):
    super().__init__()
    self._font_bold = gui_app.font(FontWeight.BOLD)
    self._font_medium = gui_app.font(FontWeight.MEDIUM)
    self.set_rect(rl.Rectangle(0, 0, SWITCH_SIZE, SWITCH_SIZE))

  @property
  def active(self) -> bool:
    return ui_state.params.get_bool(PARAM_KEY)

  def toggle(self) -> None:
    ui_state.params.put_bool(PARAM_KEY, not self.active)

  def anchored_rect(self, content_rect: rl.Rectangle) -> rl.Rectangle:
    return rl.Rectangle(int(content_rect.x + SWITCH_MARGIN_X),
                        int(content_rect.y + content_rect.height - SWITCH_SIZE - SWITCH_MARGIN_BOTTOM),
                        SWITCH_SIZE, SWITCH_SIZE)

  def _render(self, rect: rl.Rectangle) -> None:
    active = self.active
    if active:
      background = COLOR_ON_PRESSED if self.is_pressed else COLOR_ON
    else:
      background = COLOR_OFF_PRESSED if self.is_pressed else COLOR_OFF

    rl.draw_rectangle_rounded(rect, SWITCH_ROUNDNESS, 12, background)
    rl.draw_rectangle_rounded_lines_ex(rect, SWITCH_ROUNDNESS, 12, 3, COLOR_BORDER)

    self._draw_centered("KILL", rect, 20, 30, self._font_medium, rl.Color(255, 255, 255, 220))
    self._draw_centered("NAG", rect, 54, 46, self._font_bold, rl.WHITE)
    state_color = rl.Color(255, 255, 255, 235) if active else rl.Color(190, 190, 190, 205)
    self._draw_centered("ON" if active else "OFF", rect, 110, 26, self._font_medium, state_color)

  @staticmethod
  def _draw_centered(text, rect, y_offset, size, font, color) -> None:
    width = measure_text_cached(font, text, size).x
    rl.draw_text_ex(font, text,
                    rl.Vector2(rect.x + (rect.width - width) / 2, rect.y + y_offset), size, 0, color)