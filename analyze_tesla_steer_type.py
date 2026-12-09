#!/usr/bin/env python3
import argparse
from collections import Counter, defaultdict

from openpilot.tools.lib.logreader import LogReader
from opendbc.can.dbc import DBC


def main():
  parser = argparse.ArgumentParser()
  parser.add_argument("rlog")
  args = parser.parse_args()

  db = DBC("tesla_model3_party")
  steer = db.addr_to_msg[0x488].sigs["DAS_steeringControlType"]

  rx = Counter()
  tx = Counter()
  rx_ctx = defaultdict(Counter)
  transitions = []
  last = None
  gear = None
  enabled = None
  v_ego = 0.0

  for msg in LogReader(args.rlog):
    which = msg.which()
    if which == "carState":
      gear = str(msg.carState.gearShifter)
      v_ego = msg.carState.vEgo
    elif which == "selfdriveState":
      enabled = msg.selfdriveState.enabled
    elif which == "can":
      for frame in msg.can:
        if frame.address != 0x488:
          continue
        value = steer.get_raw_value(bytes(frame.dat))
        rx[value] += 1
        rx_ctx[gear][value] += 1
        current = (frame.src, value, gear, enabled, round(v_ego, 1))
        if current != last:
          transitions.append(current)
          last = current
    elif which == "sendcan":
      for frame in msg.sendcan:
        if frame.address == 0x488:
          tx[steer.get_raw_value(bytes(frame.dat))] += 1

  print("RX types:", dict(sorted(rx.items())))
  print("TX types:", dict(sorted(tx.items())))
  for k in sorted(rx_ctx, key=str):
    print(f"RX gear={k}:", dict(sorted(rx_ctx[k].items())))
  print("Transitions:")
  for item in transitions[:80]:
    print(item)


if __name__ == "__main__":
  main()
