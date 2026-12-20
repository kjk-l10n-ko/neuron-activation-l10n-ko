#!/usr/bin/env python3
"""assets/fonts/ 의 한글 대체 폰트(게임 폰트 파일명 그대로)를 Noto Sans KR 가변 폰트에서 다시 만든다.

GDevelop 은 폰트를 파일명으로 찾으므로 파일명만 원래 게임 폰트와 같으면 된다.
글자: KS X 1001 한글 2350자 + 번역문(PO, extras)과 adapter 가 넣는 문자열의 모든 문자 + 라틴/문장부호.
번역을 고친 뒤 새 글자가 생기면 apply 전에 이 스크립트를 다시 돌린다.

usage: python3 scripts/make_fonts.py
"""
import json
import os
import sys

import polib
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "..", "tools-l10n-ko")
SRC = os.path.join(ROOT, "..", "..", "font-libs", "assets", "구글", "Noto Sans KR", "NotoSansKR-VariableFont_wght.ttf")
OUT = os.path.join(ROOT, "assets", "fonts")
# 게임 폰트 파일명 -> Noto Sans KR 굵기
WEIGHTS = {
    "Montserrat-BoldItalic.ttf": 700, "Montserrat-Italic-VariableFont_wght.ttf": 400, "Montserrat-Medium.ttf": 500,
    "Montserrat-SemiBold.ttf": 600, "Montserrat-SemiBoldItalic.ttf": 600, "Roboto-BlackItalic.ttf": 900,
    "Roboto-Bold.ttf": 700, "Roboto-BoldItalic.ttf": 700, "Roboto-Regular.ttf": 400, "mononoki-Regular.ttf": 400,
}


def charset():
    cs = {chr(c) for c in range(0x20, 0x7F)} | {chr(c) for c in range(0xA0, 0x100)}
    cs |= {chr(c) for c in range(0x2010, 0x2070)} | set("™←↑→↓★☆●○■□▲△▼▽♪")
    for hi in range(0xB0, 0xC9):  # KS X 1001 한글 영역 (EUC-KR B0A1..C8FE)
        for lo in range(0xA1, 0xFF):
            cs.add(bytes([hi, lo]).decode("euc-kr"))
    for e in polib.pofile(os.path.join(ROOT, "locales", "game_ko_approved.po")):
        cs |= set(e.msgstr)
    sys.path.insert(0, TOOLS)
    from adapters import neuronactivation as na
    for v in list(na._extras().values()) + list(na.EXTRA_JAP.values()):
        cs |= set(v)  # \n 같은 이스케이프는 ASCII 라 이미 들어 있다
    cs |= set("".join(na.SPEAKERS.values()) + "".join(na.DATA_JS.values()) + na.LANG_LABEL_NEW)
    return {c for c in cs if c.isprintable() or c == " "}


def main():
    cs = charset()
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    for fn, w in WEIGHTS.items():
        font = instancer.instantiateVariableFont(TTFont(SRC), {"wght": w})
        sub = subset.Subsetter(opts)
        sub.populate(text="".join(sorted(cs)))
        sub.subset(font)
        font.save(os.path.join(OUT, fn))
    print("%d fonts, %d chars -> %s" % (len(WEIGHTS), len(cs), OUT))


if __name__ == "__main__":
    main()
