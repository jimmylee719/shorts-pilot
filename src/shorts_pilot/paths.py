"""所有路徑集中在這裡；開源使用者用環境變數覆寫。"""
import os

HOME = os.path.expanduser("~")
STUDIO = os.environ.get("AI_STUDIO", os.path.join(HOME, "ai-studio"))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.join(HOME, "Desktop", "AI素材"))
SHORTS_DIR = os.path.join(OUTPUT, "shorts")
DATA = os.environ.get("SHORTS_PILOT_DATA",
                      os.path.join(HOME, "Library", "Application Support", "shorts-pilot"))
FFMPEG_FULL = os.environ.get("FFMPEG_FULL", "/opt/homebrew/opt/ffmpeg-full/bin")
STUDIO_LOCK = os.path.join(DATA, "studio.lock")
