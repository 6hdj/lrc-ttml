#!/usr/bin/env python3
"""issue #3 回归：无时间戳的 .lrc + TIFA 不能导出全 0 时间轴。

截图里的 `陈冠蒲 - 太多.lrc` 实际没有 `[mm:ss.xx]` 时间戳；旧版
TIFA 在纯文本输入下仍继续，把每行 line_start 当成 0，产出全部
`<p begin="00:00:00.000">` 的文件。

本测试守三件事：
1. 纯文本歌词必须被识别为“无行级时间戳”；
2. TIFA 遇到纯文本必须拒绝（由 pipeline 捕获后回退 Whisper）；
3. 真出现全 0 / 同演唱者重叠的 TTML，ttml_check 必须报错。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from preprocess import parse_lyrics  # noqa: E402
from ttml_check import check_ttml  # noqa: E402
import timing_align  # noqa: E402

PLAIN_LRC = """将爱情肆无忌惮的挥霍
心都碎了还要计较些什么
无论你想要什么都让你带走
"""

BAD_TTML = """<?xml version="1.0" encoding="UTF-8"?>
<tt xmlns="http://www.w3.org/ns/ttml" xmlns:ttm="http://www.w3.org/ns/ttml#metadata" xmlns:itunes="http://music.apple.com/lyric-ttml-internal" xml:lang="zh-Hans">
  <head><metadata><ttm:agent type="person" xml:id="v1"/></metadata></head>
  <body dur="00:00:20.000">
    <div begin="00:00:00.000" end="00:00:20.000">
      <p begin="00:00:00.000" end="00:00:05.000" ttm:agent="v1" xml:id="L1" itunes:key="L1"><span begin="00:00:00.000" end="00:00:01.000">将</span></p>
      <p begin="00:00:00.000" end="00:00:06.000" ttm:agent="v1" xml:id="L2" itunes:key="L2"><span begin="00:00:00.000" end="00:00:01.000">心</span></p>
    </div>
  </body>
</tt>
"""


def test_plain_lrc_has_no_anchors():
    lines = parse_lyrics(PLAIN_LRC)
    assert lines, "应解析出歌词行"
    assert all(l.line_start is None for l in lines), "纯文本不应有行级时间戳"
    print("  ✓ 纯文本 .lrc 被识别为无行级时间戳")


def test_tifa_rejects_plain_lyrics():
    old = timing_align.available
    timing_align.available = lambda: (True, "")  # 只测锚点检查，不依赖本机模型
    try:
        try:
            timing_align.align_lines(
                PLAIN_LRC, "does-not-exist.wav", "out.ttml",
                log=lambda _m: None)
        except ValueError as e:
            assert "逐句时间锚点" in str(e), str(e)
            print("  ✓ TIFA 拒绝纯文本歌词（需要逐句时间锚点）")
        else:
            raise AssertionError("TIFA 不应接受无时间戳的纯文本")
    finally:
        timing_align.available = old


def test_all_zero_timestamps_are_rejected():
    res = check_ttml(BAD_TTML, strict=True)
    assert not res.ok, "全 0 时间轴 + 同演唱者重叠必须判为错误"
    msgs = [str(i.issue) for i in res.errors]
    assert any("重叠" in m for m in msgs), msgs
    print("  ✓ 校验器拒绝全 0 时间轴/同演唱者重叠")


if __name__ == "__main__":
    test_plain_lrc_has_no_anchors()
    test_tifa_rejects_plain_lyrics()
    test_all_zero_timestamps_are_rejected()
    print("issue #3 回归测试通过")
