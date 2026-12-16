#!/usr/bin/env python3
"""issue #3 第二轮回归：

1. 双左括号的逐字 LRC（`[[00:45.99]<00:45.99>将...`）必须识别为增强 LRC，
   不能掉回纯文本；
2. ASR 与歌词 0% 匹配（模型不完整 / 选错文件）时必须给出可操作错误，
   不能继续写出全 0 时间轴的 TTML。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from preprocess import detect_lyric_format, parse_lyrics  # noqa: E402
from pipeline import alignment_failure_reason  # noqa: E402


WORD_LRC = """[[00:45.99]<00:45.99> <00:45.99>将<00:46.18>爱<00:46.35>情<00:46.53>肆<00:46.70>无<00:46.98>忌<00:47.19>惮<00:47.42>的<00:48.08>挥<00:48.30>霍<00:48.62>
[00:49.21]<00:49.21> <00:49.21>心<00:49.41>都<00:49.62>碎<00:49.90>了<00:50.94>还<00:51.12>要<00:51.28>计<00:51.44>较<00:51.69>些<00:51.97>什<00:52.24>么<00:52.70>
"""


class _FakeReport:
    def __init__(self, total, matched):
        self.total_units = total
        self.matched_units = matched


def check(label, cond, detail=""):
    if not cond:
        raise AssertionError(f"{label} 失败：{detail}")
    print(f"  ✓ {label}")


def main():
    check("识别为增强 LRC", detect_lyric_format(WORD_LRC).startswith("增强 LRC"),
          detect_lyric_format(WORD_LRC))
    lines = parse_lyrics(WORD_LRC)
    check("双左括号行不丢锚点", len(lines) == 2 and lines[0].line_start == 45.99
          and lines[1].line_start == 49.21, str([(l.line_start, l.text) for l in lines]))
    check("字级标签剥离", lines[0].text == "将爱情肆无忌惮的挥霍", lines[0].text)

    msg = alignment_failure_reason(_FakeReport(326, 0), 29)
    check("0% 匹配给出错误", bool(msg) and "匹配率 0.0%" in msg, msg)
    check("错误提示模型不完整/重新下载", "不完整" in msg and "模型管理" in msg, msg)
    msg2 = alignment_failure_reason(_FakeReport(326, 29), 29)
    check("只识别 29/326 字也必须失败", bool(msg2), msg2)
    check("正常匹配不报错", alignment_failure_reason(_FakeReport(326, 300), 300) == "")
    check("短歌词不误报", alignment_failure_reason(_FakeReport(5, 0), 0) == "")
    print("issue #3 第二轮回归通过")


if __name__ == "__main__":
    main()
