#!/usr/bin/env bash
# 树莓派 kiosk：800×480 全屏 Chromium，崩溃自动重启
set -uo pipefail

URL="${TIMEPET_URL:-http://localhost:8100}"
export DISPLAY="${DISPLAY:-:0}"

# 关闭屏保与 DPMS，避免常驻时钟被熄灭
xset s off 2>/dev/null || true
xset -dpms 2>/dev/null || true

while true; do
  chromium-browser \
    --kiosk \
    --window-size=800,480 \
    --window-position=0,0 \
    --noerrdialogs \
    --disable-infobars \
    --disable-session-crashed-bubble \
    --disable-features=Translate \
    --autoplay-policy=no-user-gesture-required \
    "$URL" || true
  echo "[kiosk] chromium exited, restarting in 2s" >&2
  sleep 2
done
