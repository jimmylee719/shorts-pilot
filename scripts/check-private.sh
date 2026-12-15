#!/bin/sh
# 提交前檢查：staged 的內容裡不能出現個人資料。
# 要擋的字串寫在 config/private-patterns.txt（一行一個，已在 .gitignore，不會上傳）。
# 安裝：ln -sf ../../scripts/check-private.sh .git/hooks/pre-commit
f="$(git rev-parse --show-toplevel)/config/private-patterns.txt"
[ -f "$f" ] || exit 0
hits=$(git diff --cached -U0 --no-color | grep '^+' | grep -v '^+++' | grep -i -F -f "$f")
if [ -n "$hits" ]; then
  echo "❌ 這次提交裡有個人資料（比對 config/private-patterns.txt），已擋下："
  echo "$hits" | cut -c1-160
  exit 1
fi
