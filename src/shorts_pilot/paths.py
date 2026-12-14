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
STUDIO_LOCK = os.path.join(DATA, "studio.lock")
