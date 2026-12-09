#!/bin/bash
set -euo pipefail

root=/data/openpilot
stage=${1:?staging directory required}
stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup="$root/.fsd-bridge-backup-$stamp"

files=(
  opendbc_repo/opendbc/car/tesla/values.py
  opendbc_repo/opendbc/car/tesla/interface.py
  opendbc_repo/opendbc/car/tesla/carstate.py
  opendbc_repo/opendbc/car/tesla/teslacan.py
  opendbc_repo/opendbc/car/tesla/carcontroller.py
  opendbc_repo/opendbc/car/tesla/tests/test_fsd_bridge.py
  opendbc_repo/opendbc/car/tesla/tests/test_safety_tesla.py
  opendbc_repo/opendbc/sunnypilot/car/tesla/values.py
  opendbc_repo/opendbc/sunnypilot/car/tesla/coop_steering.py
  opendbc_repo/opendbc/sunnypilot/car/interfaces.py
  opendbc_repo/opendbc/dbc/tesla_model3_party.dbc
  opendbc_repo/opendbc/safety/modes/tesla.h
  opendbc_repo/opendbc/safety/tests/test_tesla.py
  openpilot/common/params_keys.h
  openpilot/selfdrive/pandad/pandad.cc
  openpilot/selfdrive/ui/sunnypilot/layouts/settings/device.py
  panda/board/main_comms.h
)

for file in "${files[@]}"; do
  test -f "$stage/$file"
done

for file in "${files[@]}"; do
  mkdir -p "$backup/$(dirname "$file")"
  if test -f "$root/$file"; then
    cp -a "$root/$file" "$backup/$file"
  fi
done

cp -a "$stage/." "$root/"
printf 'backup=%s\n' "$backup"
