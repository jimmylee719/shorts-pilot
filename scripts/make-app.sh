#!/bin/bash
# 做一個可以放到 Dock 的「Shorts Pilot.app」：點下去控制台沒開就先啟動，再用瀏覽器打開 http://127.0.0.1:8791。
#   建立：scripts/make-app.sh            （放在 ~/Applications/Shorts Pilot.app）
#   移除：直接把 ~/Applications/Shorts Pilot.app 丟到垃圾桶
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
APP="$HOME/Applications/Shorts Pilot.app"
URL="http://127.0.0.1:8791/"
[[ -x "$REPO/.venv/bin/python" ]] || { echo "❌ 找不到 $REPO/.venv，先完成安裝"; exit 1; }
mkdir -p "$HOME/Applications"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# 路徑用 quoted form 包起來，資料夾名稱有空白也不會出錯
cat > "$TMP/app.applescript" <<OSA
on run
	set theURL to "$URL"
	try
		do shell script "/usr/bin/curl -s -o /dev/null -m 2 " & quoted form of (theURL & "api/status")
	on error
		-- 控制台沒開：有裝背景服務就叫它起來，沒裝就直接在背景開一個
		do shell script "/bin/launchctl kickstart gui/\$(/usr/bin/id -u)/com.shorts-pilot.panel >/dev/null 2>&1 || (cd " & quoted form of "$REPO" & " && /usr/bin/nohup .venv/bin/python -m shorts_pilot.cli panel >/dev/null 2>&1 &)"
		repeat 20 times
			delay 0.5
			try
				do shell script "/usr/bin/curl -s -o /dev/null -m 1 " & quoted form of (theURL & "api/status")
				exit repeat
			end try
		end repeat
	end try
	open location theURL
end run
OSA
rm -rf "$APP"
osacompile -o "$APP" "$TMP/app.applescript"
# 圖示
ICONSET="$TMP/icon.iconset"
mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$REPO/assets/app-icon.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$REPO/assets/app-icon.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/applet.icns"
rm -f "$APP/Contents/Resources/Assets.car"   # 新版 macOS 會優先用這個檔裡的預設圖示
/usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" "$APP/Contents/Info.plist" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Set :CFBundleName Shorts Pilot" "$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string com.shorts-pilot.launcher" "$APP/Contents/Info.plist" 2>/dev/null || true
touch "$APP"
codesign --force --sign - "$APP" >/dev/null 2>&1 || true
echo "✅ 已建立：$APP"
echo "   放到 Dock：在 Finder 打開「應用程式」資料夾旁的 ~/Applications，把 Shorts Pilot 拖到 Dock。"
