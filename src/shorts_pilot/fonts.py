"""字幕字型：Noto Sans TC（SIL OFL 1.1，可商用）。
下載 Google Fonts 的可變字型，再切出靜態粗體給 libass 用（可變字型的預設粗細是 Thin）。"""
import os
import urllib.request

from .paths import DATA

FONT_DIR = os.path.join(DATA, "fonts")
FAMILY = "Noto Sans TC"
# libass 只看這個資料夾，裡面只放粗體，避免它挑到可變字型的 Thin
BURN_DIR = os.path.join(FONT_DIR, "burn")
BOLD = os.path.join(BURN_DIR, "NotoSansTC-Bold.ttf")
_BASE = "https://github.com/google/fonts/raw/main/ofl/notosanstc/"
_FILES = {"NotoSansTC[wght].ttf": "NotoSansTC%5Bwght%5D.ttf", "OFL.txt": "OFL.txt"}


def ready():
    return os.path.exists(BOLD) and os.path.exists(os.path.join(FONT_DIR, "OFL.txt"))


def install(log=print):
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    os.makedirs(BURN_DIR, exist_ok=True)
    for name, remote in _FILES.items():
        dst = os.path.join(FONT_DIR, name)
        if not os.path.exists(dst):
            log(f"下載 {name} …")
            urllib.request.urlretrieve(_BASE + remote, dst)
    if not os.path.exists(BOLD):
        vf = TTFont(os.path.join(FONT_DIR, "NotoSansTC[wght].ttf"))
        instancer.instantiateVariableFont(vf, {"wght": 700}, updateFontNames=True).save(BOLD)
    log(f"字型就緒：{BOLD}")
    return BOLD
