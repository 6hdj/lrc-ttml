#!/usr/bin/env python3
"""输入/输出格式回归：SRT / VTT / ASS / 增强 LRC 输入，LRC/SRT/ASS/VTT 导出。"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from preprocess import parse_lyrics
import lyric_export as le

SRT = """1
00:00:16,560 --> 00:00:18,030
穿梭在人群

2
00:00:18,450 --> 00:00:22,450
身旁是一批
等待拯救的路人乙
"""

VTT = """WEBVTT

00:00:16.560 --> 00:00:18.030
穿梭在人群

cue-2
00:00:18.450 --> 00:00:22.450
身旁是一批等待拯救的路人乙
"""

ASS = """[Script Info]
Title: test

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:16.56,0:00:18.03,Default,,0,0,0,,{\\fad(100,100)}穿梭在人群
Dialogue: 0,0:00:18.45,0:00:22.45,Default,,0,0,0,,身旁是一批\\N等待拯救的路人乙
"""

ELRC = """[00:16.56]<00:16.56>穿<00:16.81>梭<00:17.08>在<00:17.33>人<00:17.44>群
[00:18.45]<00:18.45>身<00:18.78>旁
"""


def check(label, cond, detail=""):
    if not cond:
        raise AssertionError(f"{label} 失败：{detail}")
    print(f"  ✓ {label}")


def main():
    s = parse_lyrics(SRT)
    check("SRT 行数=2", len(s) == 2, str(len(s)))
    check("SRT 行时间", s[0].line_start == 16.56 and s[0].line_end == 18.03, str(s[0]))
    check("SRT 多行合并", s[1].text == "身旁是一批等待拯救的路人乙", s[1].text)

    v = parse_lyrics(VTT)
    check("VTT 行数=2", len(v) == 2, str(len(v)))
    check("VTT 时间", v[1].line_start == 18.45 and v[1].line_end == 22.45, str(v[1]))

    a = parse_lyrics(ASS)
    check("ASS 行数=2", len(a) == 2, str(len(a)))
    check("ASS 去特效/换行", a[0].text == "穿梭在人群" and a[1].text == "身旁是一批等待拯救的路人乙",
          f"{a[0].text!r}/{a[1].text!r}")
    check("ASS 时间", a[0].line_start == 16.56 and a[1].line_end == 22.45, str(a[0]))

    e = parse_lyrics(ELRC)
    check("增强 LRC 去掉字级标签", e[0].text == "穿梭在人群" and e[1].text == "身旁",
          f"{e[0].text!r}/{e[1].text!r}")

    # 导出
    ttml = """<?xml version="1.0" encoding="UTF-8"?>
<tt xmlns="http://www.w3.org/ns/ttml" xmlns:ttm="http://www.w3.org/ns/ttml#metadata" xmlns:itunes="http://music.apple.com/lyric-ttml-internal" xml:lang="zh-Hans">
<head><metadata><ttm:agent type="person" xml:id="v1"/></metadata></head>
<body dur="00:00:30.000"><div begin="00:00:16.000" end="00:00:30.000">
<p begin="00:00:16.560" end="00:00:18.030" ttm:agent="v1" xml:id="L1" itunes:key="L1"><span begin="00:00:16.560" end="00:00:16.810">穿</span><span begin="00:00:16.810" end="00:00:17.080">梭</span></p>
<p begin="00:00:18.450" end="00:00:22.450" ttm:agent="v1" xml:id="L2" itunes:key="L2"><span begin="00:00:18.450" end="00:00:18.780">身</span><span begin="00:00:18.780" end="00:00:22.450">旁</span></p>
</div></body></tt>"""
    d = tempfile.mkdtemp(prefix="l2t-fmt-")
    paths = le.export_files(ttml, os.path.join(d, "song"), ["lrc", "srt", "ass", "vtt", "elrc"])
    check("导出文件齐全", set(paths) == {"lrc", "srt", "ass", "vtt", "elrc"}, str(paths))
    lrc = open(paths["lrc"], encoding="utf-8").read()
    check("LRC 行时间", "[00:16.56]穿梭" in lrc and "[00:18.45]身旁" in lrc, lrc[:120])
    srt = open(paths["srt"], encoding="utf-8").read()
    check("SRT 格式", "00:00:16,560 --> 00:00:18,030" in srt, srt[:120])
    ass = open(paths["ass"], encoding="utf-8").read()
    check("ASS 卡拉 OK", "{\\k" in ass and "Dialogue: 0,0:00:16.56" in ass, ass[-250:])
    vtt = open(paths["vtt"], encoding="utf-8").read()
    check("VTT 头与时间", vtt.startswith("WEBVTT") and "00:00:16.560 --> 00:00:18.030" in vtt, vtt[:120])
    elrc = open(paths["elrc"], encoding="utf-8").read()
    check("增强 LRC 字级时间", "<00:16.56>穿" in elrc, elrc[:120])
    # CLI 传进来的是字符串（逗号分隔），不能按字符拆分
    paths2 = le.export_files(ttml, os.path.join(d, "cli"), "lrc,srt")
    check("CLI 字符串格式列表", set(paths2) == {"lrc", "srt"}, str(paths2))
    check("normalize_formats 兼容大小写/别名",
          le.normalize_formats("LRC,webvtt,enhanced") == ["lrc", "vtt", "elrc"],
          str(le.normalize_formats("LRC,webvtt,enhanced")))
    try:
        le.normalize_formats("docx")
    except ValueError:
        check("非法格式报错", True)
    else:
        raise AssertionError("非法格式应报错")
    from pipeline import LyricToTTML
    check("LRC 锚点时间格式", LyricToTTML._anchor_time(16.564) == "00:16.56"
          and LyricToTTML._anchor_time(59.999) == "01:00.00",
          LyricToTTML._anchor_time(16.564))
    print("输入/输出格式测试通过")


if __name__ == "__main__":
    main()
