#!/usr/bin/env python3
import time

from openpilot.cereal import messaging
from opendbc.can.dbc import DBC


DURATION = 90
db = DBC("tesla_model3_party")
msgs = {addr: db.addr_to_msg[addr] for addr in (0x286, 0x39B, 0x488)}

def aps_states(data):
  return (data[1] >> 4) & 0x7, (data[0] >> 4) & 0x7
sm = messaging.SubMaster([
  "pandaStates", "selfdriveState", "carState", "controlsState", "can", "sendcan",
])

last = {}
send_count = 0
window_start = time.monotonic()
next_summary = window_start
start = window_start


def val(addr, name, data):
  sig = msgs[addr].sigs[name]
  raw = sig.get_raw_value(data)
  if sig.is_signed and raw & (1 << (sig.size - 1)):
    raw -= 1 << sig.size
  return raw


print("APS PROBE START", time.strftime("%F %T"), flush=True)
while time.monotonic() - start < DURATION:
  sm.update(20)
  now = time.monotonic()
  stamp = time.strftime("%H:%M:%S")

  if sm.updated["selfdriveState"]:
    sd = sm["selfdriveState"]
    value = f"enabled={sd.enabled} active={sd.active} state={sd.state} alert={sd.alertType}"
    if last.get("sd") != value:
      last["sd"] = value
      print(f"{stamp} SELFDRIVE {value}", flush=True)

  if sm.updated["carState"]:
    car = sm["carState"]
    value = f"gear={car.gearShifter} standstill={car.standstill} cruise={car.cruiseState.enabled}/{car.cruiseState.available}"
    if last.get("car") != value:
      last["car"] = value
      print(f"{stamp} CAR {value} v={car.vEgo:.2f} torque={car.steeringTorque:.2f}", flush=True)

  if sm.updated["controlsState"]:
    cc = sm["controlsState"]
    value = f"enabled={getattr(cc, 'enabled', None)} active={getattr(cc, 'active', None)} state={getattr(cc, 'state', None)}"
    if last.get("cc") != value:
      last["cc"] = value
      print(f"{stamp} CONTROLS {value}", flush=True)

  if sm.updated["can"]:
    for frame in sm["can"]:
      data = bytes(frame.dat)
      if frame.address == 0x286:
        value = (val(frame.address, "DI_autoparkState", data),
                 val(frame.address, "DI_cruiseState", data), frame.src)
        if last.get("di") != value:
          last["di"] = value
          print(f"{stamp} RX_DI bus={frame.src} autopark={value[0]} cruise={value[1]} raw={data.hex().upper()}", flush=True)
      elif frame.address == 0x39B:
        value = (val(frame.address, "DAS_autopilotState", data),
                 val(frame.address, "DAS_autoparkReady", data), frame.src)
        if last.get("das") != value:
          last["das"] = value
          print(f"{stamp} RX_DAS bus={frame.src} autopilot={value[0]} ready={value[1]} raw={data.hex().upper()}", flush=True)
      elif frame.address == 0x3C9:
        eac, behavior = aps_states(data)
        value = (eac, behavior, frame.src)
        if last.get("aps") != value:
          last["aps"] = value
          print(f"{stamp} RX_APS bus={frame.src} eac={value[0]} behavior={value[1]} raw={data.hex().upper()}", flush=True)
      elif frame.address == 0x488:
        control_type = val(frame.address, "DAS_steeringControlType", data)
        angle = val(frame.address, "DAS_steeringAngleRequest", data)
        value = (angle, control_type, frame.src)
        if control_type != 0 and last.get("rx_steer") != value:
          last["rx_steer"] = value
          print(f"{stamp} RX_STEER bus={frame.src} type={control_type} angle={angle} raw={data.hex().upper()}", flush=True)

  if sm.updated["sendcan"]:
    for frame in sm["sendcan"]:
      if frame.address != 0x488:
        continue
      data = bytes(frame.dat)
      control_type = val(frame.address, "DAS_steeringControlType", data)
      angle = val(frame.address, "DAS_steeringAngleRequest", data)
      value = (angle, control_type, frame.src)
      if last.get("tx_steer") != value:
        last["tx_steer"] = value
        print(f"{stamp} TX_STEER bus={frame.src} type={control_type} angle={angle} raw={data.hex().upper()}", flush=True)
      send_count += 1

  if now >= next_summary:
    next_summary = now + 1.0
    rate = send_count / max(now - window_start, 1e-3)
    if abs(rate - last.get("rate", -1)) > 0.5:
      last["rate"] = rate
      print(f"{stamp} TX_0x488 {rate:.1f}Hz", flush=True)
    send_count = 0
    window_start = now

print("APS PROBE END", time.strftime("%F %T"), flush=True)
