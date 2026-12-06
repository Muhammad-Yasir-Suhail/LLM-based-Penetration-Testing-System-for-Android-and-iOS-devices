#!/usr/bin/env bash
# End-to-end run used by the GitHub Actions emulator job.
# The emulator is already running (started by the workflow); the driver attaches to it.
set -uo pipefail

APK="${APK:-apks/AndroGoat.apk}"
PKG="${PKG:-owasp.sat.agoat}"
MIN_SCREENS="${MIN_SCREENS:-20}"
OUT="${OUT:-e2e_graph.json}"

if [ ! -f "$APK" ]; then
  echo "APK not found at $APK (commit it to member3/apks/)" >&2
  exit 2
fi

adb devices
python -u -m emulator_driver run --attach --apk "$APK" --package "$PKG" \
    --out "$OUT" --verbose --min-screens "$MIN_SCREENS" 2>&1 | tee e2e.log
status=${PIPESTATUS[0]}

if [ "$status" -ne 0 ]; then
  echo "run failed (exit $status), saving a screenshot for the log"
  adb exec-out screencap -p > e2e_fail.png || true
fi

if [ -n "${GITHUB_STEP_SUMMARY:-}" ] && [ -f "$OUT" ]; then
  python - "$OUT" >> "$GITHUB_STEP_SUMMARY" <<'PY'
import json, sys
g = json.load(open(sys.argv[1]))
print(f"### Emulator E2E: {len(g['screens'])} screens, {len(g['edges'])} edges")
PY
fi
exit "$status"
