#!/bin/bash
# 把 Telegram 窗口裝成開機（登入）自動啟動的背景服務。
#   安裝：scripts/install-bot-service.sh
#   移除：scripts/install-bot-service.sh uninstall
# 用 caffeinate -i 執行：窗口開著時 Mac 不會自己睡著（螢幕照樣可以關）。
set -euo pipefail
LABEL="com.shorts-pilot.bot"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PY="$REPO/.venv/bin/python"
LOGDIR="$HOME/Library/Application Support/shorts-pilot"

if [[ "${1:-}" == "uninstall" ]]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "✅ 已移除 Telegram 窗口服務"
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
    <string>$PY</string><string>-m</string><string>shorts_pilot.cli</string><string>bot</string>
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>$CLAUDE_DIR:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>LANG</key><string>zh_TW.UTF-8</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$LOGDIR/bot-service.log</string>
  <key>StandardErrorPath</key><string>$LOGDIR/bot-service.log</string>
</dict></plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
sleep 3
if launchctl print "gui/$(id -u)/$LABEL" | grep -q "state = running"; then
  echo "✅ Telegram 窗口已在背景執行，手機上應該會收到「窗口上線了」"
else
  echo "❌ 沒有跑起來，看紀錄：tail -n 30 \"$LOGDIR/bot-service.log\""
  exit 1
fi
