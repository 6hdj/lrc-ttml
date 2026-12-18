#!/usr/bin/env python3
"""karatimer 评测脚本的纯逻辑自检（不联网、不需要音频/模型）。"""
from __future__ import annotations

import os
import sys
import importlib.util

spec = importlib.util.spec_from_file_location(
    "karatimer_eval", os.path.join(os.path.dirname(__file__), "karatimer_eval.py"))
ke = importlib.util.module_from_spec(spec)
sys.modules["karatimer_eval"] = ke
spec.loader.exec_module(ke)


def check(label, cond, detail=""):
    if not cond:
        raise AssertionError(f"{label} 失败：{detail}")
    print(f"  ✓ {label}")


def main():
    check("片假名归一化", ke.norm_kana("キョウ") == "きょう", ke.norm_kana("キョウ"))
    check("MM:SS.mmm 解析", ke.parse_clock("00:18.681") == 18681.0, ke.parse_clock("00:18.681"))
    check("HH:MM:SS.mmm 解析", ke.parse_clock("01:02:03.500") == 3723500.0,
          ke.parse_clock("01:02:03.500"))

    gt = [ke.Unit("あ", 0, 100), ke.Unit("い", 100, 200), ke.Unit("う", 200, 300)]
    pred = [ke.Unit("あ", 10, 110), ke.Unit("う", 190, 290), ke.Unit("え", 300, 400)]
    pairs = ke.edit_match(gt, pred)
    check("编辑距离精确匹配", [(g.text, p.text) for g, p in pairs] == [("あ", "あ"), ("う", "う")],
          str(pairs))

    song = ke.Song("x", "", "", [ke.Line("あいう", gt)])
    pred_lines = [{"units": [
        {"text": "あ", "start": 0.0, "end": 0.1},
        {"text": "い", "start": 0.1, "end": 0.2},
        {"text": "う", "start": 0.2, "end": 0.3},
    ]}]
    row = ke.score_song(song, pred_lines)
    check("满分打分", row["hit_50"] == 3 and row["hit_100"] == 3 and row["missing"] == 0, str(row))
    check("MAE=0", row["mae_start_ms"] == 0.0 and row["mae_end_ms"] == 0.0, str(row))

    # 预测少一个 / 偏移 150ms：分母仍为 3，未命中计入 missing
    pred_lines = [{"units": [
        {"text": "あ", "start": 0.15, "end": 0.25},
        {"text": "う", "start": 0.35, "end": 0.45},
    ]}]
    row = ke.score_song(song, pred_lines)
    check("缺一个单元仍按分母 3", row["gt"] == 3 and row["missing"] == 1, str(row))
    check("150ms 偏移不算 100ms 命中", row["hit_100"] == 0 and row["hit_200"] == 2, str(row))
    print("karatimer 评测逻辑自检通过")


if __name__ == "__main__":
    main()
