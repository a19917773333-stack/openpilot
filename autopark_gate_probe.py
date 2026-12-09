#!/usr/bin/env python3
import time

from openpilot.cereal import messaging
from opendbc.can import CANParser
from opendbc.can.dbc import DBC


DURATION = 120
DBC_NAME = "tesla_model3_party"

dbc = DBC(DBC_NAME)
di_msg = dbc.addr_to_msg[0x286]
das_msg = dbc.addr_to_msg[0x39B]
steer_msg = dbc.addr_to_msg[0x488]


def attr(obj, name, default=None):
  try:
    return getattr(obj, name)
  except Exception:
    return default


def signal_value(message, name, data):
  signal = message.sigs[name]
  raw = signal.get_raw_value(data)
  if signal.is_signed and raw & (1 << (signal.size - 1)):
    raw -= 1 << signal.size
  return raw, raw * signal.factor + signal.offset


sm = messaging.SubMaster([
  "deviceState",
  "pandaStates",
  "selfdriveState",
  "carState",
  "controlsState",
  "can",
  "sendcan",
])


last_state = {}
last_di = None
last_das = None
last_send = None
send_488 = 0
window_start = time.monotonic()
next_summary = window_start
start = window_start

print("PROBE START", time.strftime("%F %T"), flush=True)
while time.monotonic() - start < DURATION:
  sm.update(20)
  now = time.monotonic()
  stamp = time.strftime("%H:%M:%S")

  if sm.updated["pandaStates"]:
    for i, panda in enumerate(sm["pandaStates"]):
      value = (
        f"ign={int(panda.ignitionLine)}/{int(panda.ignitionCan)} "
        f"safety={panda.safetyModel}/{panda.safetyParam} blocked={panda.safetyTxBlocked} "
        f"fault={panda.faultStatus} faults={list(panda.faults)} "
        f"can0_txrx={panda.canState0.totalTxCnt}/{panda.canState0.totalRxCnt} "
        f"can1_txrx={panda.canState1.totalTxCnt}/{panda.canState1.totalRxCnt}"
      )
      if last_state.get(f"panda{i}") != value:
        last_state[f"panda{i}"] = value
        print(f"{stamp} PANDA{i} {value}", flush=True)

  if sm.updated["selfdriveState"]:
    state = sm["selfdriveState"]
    value = (
      f"enabled={state.enabled} active={state.active} state={state.state} "
      f"alert={state.alertType}"
    )
    if last_state.get("selfdrive") != value:
      last_state["selfdrive"] = value
      print(f"{stamp} SELFDRIVE {value}", flush=True)

  if sm.updated["carState"]:
    car = sm["carState"]
    value = (
      f"gear={car.gearShifter} v={car.vEgo:.2f} standstill={car.standstill} "
      f"torque={car.steeringTorque:.2f} pressed={car.steeringPressed} "
      f"cruise={car.cruiseState.enabled}/{car.cruiseState.available} "
      f"canValid={car.canValid}"
    )
    if last_state.get("car") != value:
      last_state["car"] = value
      print(f"{stamp} CAR {value}", flush=True)

  if sm.updated["controlsState"]:
    controls = sm["controlsState"]
    value = (
      f"enabled={attr(controls, 'enabled')} active={attr(controls, 'active')} "
      f"state={attr(controls, 'state')} alert={attr(controls, 'alertType')}"
    )
    if last_state.get("controls") != value:
      last_state["controls"] = value
      print(f"{stamp} CONTROLS {value}", flush=True)

  if sm.updated["can"]:
    for frame in sm["can"]:
      data = bytes(frame.dat)
      if frame.address == 0x286:
        autopark, _ = signal_value(di_msg, "DI_autoparkState", data)
        cruise, _ = signal_value(di_msg, "DI_cruiseState", data)
        value = (autopark, cruise, frame.src, data.hex().upper())
        if value != last_di:
          last_di = value
          print(
            f"{stamp} RX_DI bus={frame.src} autopark={autopark} cruise={cruise} raw={data.hex().upper()}",
            flush=True,
          )
      elif frame.address == 0x39B:
        autopilot, _ = signal_value(das_msg, "DAS_autopilotState", data)
        ready, _ = signal_value(das_msg, "DAS_autoparkReady", data)
        value = (autopilot, ready, frame.src, data.hex().upper())
        if value != last_das:
          last_das = value
          print(
            f"{stamp} RX_DAS bus={frame.src} autopilot={autopilot} autopark_ready={ready} raw={data.hex().upper()}",
            flush=True,
          )
      elif frame.address == 0x488:
        angle, _ = signal_value(steer_msg, "DAS_steeringAngleRequest", data)
        control_type, _ = signal_value(steer_msg, "DAS_steeringControlType", data)
        value = (frame.src, angle, control_type, data.hex().upper())
        if value != last_send:
          last_send = value
          print(
            f"{stamp} RX_STEER bus={frame.src} angle={angle:.1f} type={control_type} raw={data.hex().upper()}",
            flush=True,
          )

  if sm.updated["sendcan"]:
    for frame in sm["sendcan"]:
      if frame.address == 0x488:
        send_488 += 1

  if now >= next_summary:
    next_summary = now + 1.0
    elapsed = max(now - window_start, 1e-3)
    rate = send_488 / elapsed
    if abs(rate - last_state.get("send_rate", -1)) > 0.5:
      last_state["send_rate"] = rate
      print(f"{stamp} SEND_0x488 rate={rate:.1f}Hz", flush=True)
    send_488 = 0
    window_start = now

print("PROBE END", time.strftime("%F %T"), flush=True)
