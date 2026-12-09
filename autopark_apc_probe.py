#!/usr/bin/env python3
import time

from openpilot.cereal import messaging
from opendbc.can.dbc import DBC


DURATION = 120
APC_STATES = frozenset((5, 6, 7, 8, 9, 10, 11))

dbc = DBC("tesla_model3_party")
das_msg = dbc.addr_to_msg[0x2B9]
di_msg = dbc.addr_to_msg[0x286]
steer_msg = dbc.addr_to_msg[0x488]


def signal_value(message, name, data):
  signal = message.sigs[name]
  raw = signal.get_raw_value(data)
  if signal.is_signed and raw & (1 << (signal.size - 1)):
    raw -= 1 << signal.size
  return raw, raw * signal.factor + signal.offset


sm = messaging.SubMaster([
  "pandaStates",
  "selfdriveState",
  "carState",
  "can",
  "sendcan",
])

last = {}
send_488 = 0
window_start = time.monotonic()
next_summary = window_start
start = window_start

print("APC PROBE START", time.strftime("%F %T"), flush=True)
while time.monotonic() - start < DURATION:
  sm.update(20)
  now = time.monotonic()
  stamp = time.strftime("%H:%M:%S")

  if sm.updated["pandaStates"]:
    panda = sm["pandaStates"][0]
    value = f"ign={int(panda.ignitionLine)}/{int(panda.ignitionCan)} safety={panda.safetyModel}"
    if last.get("panda") != value:
      last["panda"] = value
      print(f"{stamp} PANDA {value}", flush=True)

  if sm.updated["selfdriveState"]:
    state = sm["selfdriveState"]
    value = f"enabled={state.enabled} active={state.active} state={state.state}"
    if last.get("selfdrive") != value:
      last["selfdrive"] = value
      print(f"{stamp} SELFDRIVE {value}", flush=True)

  if sm.updated["carState"]:
    car = sm["carState"]
    value = f"gear={car.gearShifter} standstill={car.standstill} cruise={car.cruiseState.enabled}"
    if last.get("car") != value:
      last["car"] = value
      print(f"{stamp} CAR {value} v={car.vEgo:.2f}", flush=True)

  if sm.updated["can"]:
    for frame in sm["can"]:
      data = bytes(frame.dat)
      if frame.address == 0x2B9:
        acc_state, _ = signal_value(das_msg, "DAS_accState", data)
        value = (acc_state, acc_state in APC_STATES, frame.src)
        if last.get("acc") != value:
          last["acc"] = value
          print(
            f"{stamp} ACC_STATE bus={frame.src} value={acc_state} "
            f"apc={acc_state in APC_STATES}",
            flush=True,
          )
      elif frame.address == 0x286:
        autopark, _ = signal_value(di_msg, "DI_autoparkState", data)
        value = (autopark, frame.src)
        if last.get("autopark") != value:
          last["autopark"] = value
          print(f"{stamp} DI_AUTOPARK bus={frame.src} value={autopark}", flush=True)

  if sm.updated["sendcan"]:
    send_488 += sum(frame.address == 0x488 for frame in sm["sendcan"])

  if now >= next_summary:
    next_summary = now + 1.0
    rate = send_488 / max(now - window_start, 1e-3)
    print(f"{stamp} TX_0x488 {rate:.1f}Hz", flush=True)
    send_488 = 0
    window_start = now

print("APC PROBE END", time.strftime("%F %T"), flush=True)
