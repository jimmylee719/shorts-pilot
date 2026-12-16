#!/bin/bash
# 把控制台裝成開機（登入）自動啟動的背景服務（http://127.0.0.1:8791）。
#   安裝：scripts/install-panel-service.sh
#   移除：scripts/install-panel-service.sh uninstall
# 用 caffeinate -i 執行：控制台開著時 Mac 不會自己睡著（夜間排程才跑得到）（螢幕照樣可以關）。
set -euo pipefail
LABEL="com.shorts-pilot.panel"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PY="$REPO/.venv/bin/python"
LOGDIR="$HOME/Library/Application Support/shorts-pilot"

if [[ "${1:-}" == "uninstall" ]]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "✅ 已移除控制台服務"
  exit 0
fi

[[ -x "$PY" ]] || { echo "❌ 找不到 $PY，先在 repo 裡建好 .venv"; exit 1; }
CLAUDE_DIR="$(dirname "$(command -v claude || echo "$HOME/.local/bin/claude")")"
mkdir -p "$HOME/Library/LaunchAgents" "$LOGDIR"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/caffeinate</string><string>-i</string>
    <string>$PY</string><string>-m</string><string>shorts_pilot.cli</string><string>panel</string>
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>$CLAUDE_DIR:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>LANG</key><string>zh_TW.UTF-8</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$LOGDIR/panel-service.log</string>
  <key>StandardErrorPath</key><string>$LOGDIR/panel-service.log</string>
</dict></plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
sleep 3
if launchctl print "gui/$(id -u)/$LABEL" | grep -q "state = running"; then
  echo "✅ 控制台已在背景執行：用瀏覽器打開 http://127.0.0.1:8791"
else
  echo "❌ 沒有跑起來，看紀錄：tail -n 30 \"$LOGDIR/panel-service.log\""
  exit 1
fi
