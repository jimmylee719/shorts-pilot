"""shorts-pilot auth telegram：權杖由你自己貼（畫面不顯示），存進鑰匙圈；再登記你自己的聊天 ID。"""
import getpass
import time

from .. import secrets
from .telegram import CHAT_KEY, TOKEN_KEY, Bot, TelegramError


def auth():
    token = secrets.get(TOKEN_KEY)
    if token and input("鑰匙圈裡已經有 Telegram 權杖，要換新的嗎？輸入 yes 換，直接按 Enter 沿用：").strip() != "yes":
        bot = Bot(token)
    else:
        token = getpass.getpass("貼上 @BotFather 給你的權杖（畫面不會顯示），按 Enter：").strip()
        if not token:
            print("已取消")
            return 1
        bot = Bot(token)
    try:
        me = bot.me()
    except TelegramError as e:
        print("❌ 權杖無效或連不上 Telegram：", e)
        return 1
    secrets.put(TOKEN_KEY, token)
    print(f"✅ 權杖有效，機器人是 @{me['username']}，已存進鑰匙圈")

    print(f"\n現在用手機打開 Telegram，搜尋 @{me['username']}，按「開始」或傳一句話給它。等待中（最多 3 分鐘）…")
    offset, deadline = None, time.time() + 180
    while time.time() < deadline:
        try:
            ups = bot.updates(offset, wait=20)
        except TelegramError as e:
            print("連線問題，重試：", e)
            time.sleep(3)
            continue
        for u in ups:
            offset = u["update_id"] + 1
            msg = u.get("message") or {}
            chat, who = msg.get("chat", {}), msg.get("from", {})
            if chat.get("type") != "private":
                continue
            name = " ".join(x for x in (who.get("first_name"), who.get("last_name")) if x)
            uname = f"@{who['username']}" if who.get("username") else "（沒有使用者名稱）"
            if input(f"收到 {name} {uname} 的訊息。這是你本人嗎？輸入 yes 登記：").strip() == "yes":
                secrets.put(CHAT_KEY, str(chat["id"]))
                bot.updates(offset, wait=0)  # 把這則標成已讀，窗口啟動時不會再處理一次
                bot.send(chat["id"], "✅ 登記完成。之後只有你能使用這個機器人。")
                print("✅ 已登記你的聊天 ID（存在鑰匙圈）。下一步：shorts-pilot bot 啟動窗口")
                return 0
    print("❌ 3 分鐘內沒收到訊息，再執行一次 shorts-pilot auth telegram")
    return 1
