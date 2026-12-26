#!/bin/zsh
# shorts-pilot 一鍵安裝（可以重複執行，已裝好的會跳過）
#
#   zsh scripts/install.sh --check   只檢查這台 Mac，不安裝任何東西
#   zsh scripts/install.sh           安裝 shorts-pilot（Homebrew 套件、Python 環境、字型、資料夾），最後跑環境檢查
#   zsh scripts/install.sh --studio  連 AI 工作室一起裝（下載約 60GB，會先問你）
#
# 不需要 sudo，不會改系統設定。Homebrew 和 Claude Code 的登入要你自己做（見 docs/INSTALL.md 第 1 步）。
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
STUDIO="${AI_STUDIO:-$HOME/ai-studio}"
STUDIO_REPO="https://github.com/jimmylee719/local-aI-generated.git"
BREW_PKGS=(uv ffmpeg ffmpeg-full opencc whisper-cpp gh)   # git 隨 Homebrew 的開發者工具一起裝好
MODE="${1:-install}"

say()  { print -P "\n%F{cyan}== $1 ==%f"; }
ok()   { print -P "  %F{green}✓%f $1"; }
bad()  { print -P "  %F{red}✗%f $1"; PROBLEMS=$((PROBLEMS + 1)); }
warn() { print -P "  %F{yellow}!%f $1"; }
have() { command -v "$1" >/dev/null 2>&1; }
PROBLEMS=0

for p in /opt/homebrew/bin /usr/local/bin "$HOME/.local/bin"; do
  [[ -d $p && ":$PATH:" != *":$p:"* ]] && PATH="$p:$PATH"
done
export PATH

check() {
  say "這台 Mac"
  [[ "$(uname -m)" == "arm64" ]] && ok "Apple 晶片" || bad "不是 Apple 晶片（需要 M1 以後）"
  local mem=$(( $(sysctl -n hw.memsize) / 1073741824 ))
  (( mem >= 16 )) && ok "記憶體 ${mem}GB" || bad "記憶體 ${mem}GB（需要 16GB 以上）"
  local free=$(df -g "$HOME" | awk 'NR==2 {print $4}')
  if [[ -d "$STUDIO/comfyui" ]]; then
    (( free >= 15 )) && ok "硬碟還有 ${free}GB" || bad "硬碟只剩 ${free}GB（成品需要至少 15GB）"
  else
    (( free >= 80 )) && ok "硬碟還有 ${free}GB" || bad "硬碟只剩 ${free}GB（含 AI 工作室需要約 80GB）"
  fi
  local ver=$(sw_vers -productVersion)
  (( ${ver%%.*} >= 14 )) && ok "macOS $ver" || bad "macOS $ver（需要 14 以後）"

  say "要你自己裝的"
  have brew && ok "Homebrew" || bad "Homebrew 沒裝 → 到 https://brew.sh 複製首頁的指令貼到終端機（要輸入 Mac 密碼）"
  if have claude; then ok "Claude Code $(claude --version 2>/dev/null | head -1)"
  else bad "Claude Code 沒裝 → curl -fsSL https://claude.ai/install.sh | bash，再執行 claude 並輸入 /login"; fi

  say "Homebrew 套件"
  if have brew; then
    for p in $BREW_PKGS; do brew list --versions $p >/dev/null 2>&1 && ok $p || warn "$p 還沒裝（安裝時會裝）"; done
  fi

  say "AI 工作室（$STUDIO）"
  if [[ -f "$STUDIO/scripts/gen-batch.py" ]]; then
    ok "程式已下載"
    [[ -x "$STUDIO/comfyui/.venv/bin/python" ]] && ok "軟體環境已裝" || warn "軟體環境還沒裝 → cd ~/ai-studio && zsh setup/install.sh"
    [[ -f "$STUDIO/comfyui/models/diffusion_models/z-image-turbo-Q5_K_M.gguf" ]] && ok "模型已下載（詳細看最後的環境檢查）" \
      || warn "模型還沒下載 → cd ~/ai-studio && python3 -I setup/download_models.py"
  else
    warn "還沒裝 → zsh scripts/install.sh --studio，或照 docs/INSTALL.md 3-2"
  fi

  say "shorts-pilot（$REPO）"
  [[ -x "$REPO/.venv/bin/shorts-pilot" ]] && ok "Python 環境已裝" || warn "Python 環境還沒裝（安裝時會裝）"
}

install_studio() {
  say "AI 工作室"
  if [[ ! -f "$STUDIO/scripts/gen-batch.py" ]]; then
    print "要下載 AI 工作室到 $STUDIO：軟體約 8GB、模型約 51GB，網路慢要好幾個小時（中斷了重跑會接著下載）。"
    read -q "?現在下載嗎？[y/N] " || { print "\n  略過。之後執行 zsh scripts/install.sh --studio"; return; }
    print
    git clone "$STUDIO_REPO" "$STUDIO" || { bad "下載 AI 工作室失敗"; return; }
  fi
  (cd "$STUDIO" && zsh setup/install.sh) || { bad "AI 工作室的軟體環境沒裝好，看上面的錯誤，修好後重跑"; return; }
  (cd "$STUDIO" && python3 -I setup/download_models.py --list)
  read -q "?下載上面全部的模型嗎（約 51GB）？[y/N] " || { print "\n  略過模型。之後：cd ~/ai-studio && python3 -I setup/download_models.py"; return; }
  print
  (cd "$STUDIO" && python3 -I setup/download_models.py) || bad "模型下載沒完成：重跑 cd ~/ai-studio && python3 -I setup/download_models.py 會接著下載"
}

install() {
  check
  if ! have brew; then
    print -P "\n%F{red}先裝 Homebrew 才能繼續%f（https://brew.sh，要輸入 Mac 密碼，所以要你自己來）。裝好再跑一次這個腳本。"
    exit 1
  fi
  PROBLEMS=0

  say "安裝 Homebrew 套件"
  local missing=()
  for p in $BREW_PKGS; do brew list --versions $p >/dev/null 2>&1 || missing+=($p); done
  if (( ${#missing} )); then brew install $missing || bad "brew install 失敗：看上面的錯誤"; else ok "都裝好了"; fi

  [[ "$MODE" == "--studio" ]] && install_studio

  say "安裝 shorts-pilot 的 Python 環境"
  cd "$REPO" || exit 1
  [[ -x .venv/bin/python ]] || uv venv --python 3.13 || { bad "uv venv 失敗"; exit 1; }
  uv pip install -q -e '.[publish,dev]' && ok "套件已安裝" || { bad "套件安裝失敗"; exit 1; }

  say "字幕字型 Noto Sans TC"
  .venv/bin/shorts-pilot fonts && ok "字型就緒" || bad "字型下載失敗（檢查網路後重跑）"

  say "成品資料夾"
  mkdir -p "${SHORTS_PILOT_HOME:-$HOME/Desktop/社群經營}" "${AI_OUTPUT:-$HOME/Desktop/AI素材}" && ok "~/Desktop/社群經營、~/Desktop/AI素材"

  have claude || bad "還沒裝 Claude Code：做片要用它寫腳本 → curl -fsSL https://claude.ai/install.sh | bash，再 claude 裡輸入 /login"

  say "環境檢查（shorts-pilot doctor）"
  .venv/bin/shorts-pilot doctor
  local code=$?

  print -P "\n%F{cyan}== 下一步 ==%f"
  if [[ ! -f "$STUDIO/scripts/gen-batch.py" ]]; then
    print "  1. 裝 AI 工作室：zsh scripts/install.sh --studio"
  fi
  print "  · 做第一支測試片（不會上傳，約 15 分鐘）："
  print "      cd $REPO && .venv/bin/shorts-pilot make \"Why cats knock things off tables\" --motion kenburns"
  print "  · 開控制台：cd $REPO && .venv/bin/shorts-pilot panel --open"
  print "  · 接 YouTube、Telegram、每天自動做片：照 docs/INSTALL.md 第 4 步以後做"
  (( code == 0 && PROBLEMS == 0 ))
}

case "$MODE" in
  --check) check; print; (( PROBLEMS == 0 )) && print "沒有問題，可以安裝：zsh scripts/install.sh" || print "有 $PROBLEMS 個問題要先處理（看上面的 ✗）";;
  install|--studio) install;;
  *) print "用法：zsh scripts/install.sh [--check | --studio]"; exit 2;;
esac
