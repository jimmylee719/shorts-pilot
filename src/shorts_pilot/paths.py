"""所有路徑集中在這裡；開源使用者用環境變數覆寫。"""
import os

HOME = os.path.expanduser("~")
STUDIO = os.environ.get("AI_STUDIO", os.path.join(HOME, "ai-studio"))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.join(HOME, "Desktop", "AI素材"))
# 所有跟社群經營有關的成品（圖文影音、文案、週報）放這裡，依日期分資料夾
SOCIAL_HOME = os.environ.get("SHORTS_PILOT_HOME", os.path.join(HOME, "Desktop", "社群經營"))
# ComfyUI 只能寫進 AI素材 裡面，所以生圖、配樂先暫存在這，做完再搬進 SOCIAL_HOME
STAGING = os.path.join(OUTPUT, "_shorts-pilot暫存")
DATA = os.environ.get("SHORTS_PILOT_DATA",
                      os.path.join(HOME, "Library", "Application Support", "shorts-pilot"))
FFMPEG_FULL = os.environ.get("FFMPEG_FULL", "/opt/homebrew/opt/ffmpeg-full/bin")
# 生成鎖放在 AI 工作室自己的 logs/ 裡：shorts-pilot 的所有入口（Telegram、控制台、夜間排程、命令列）共用，
# 之後 AI 工作室控制台也拿同一把，兩邊就不會同時生成把 16GB 撐爆
STUDIO_LOCK = os.environ.get("STUDIO_LOCK", os.path.join(STUDIO, "logs", "studio.lock"))
# AI 工作室控制台的工作紀錄（只讀）：有排隊或執行中的工作就先等它
STUDIO_CONSOLE_HISTORY = os.path.join(STUDIO, "projects", "_console", "history.json")
