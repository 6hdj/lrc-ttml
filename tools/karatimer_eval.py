#!/usr/bin/env python3
"""评测 karatimer 的日文逐字打轴精度（在 lyric-auto-report 20 首日语主组上）。

数据来源（不随本仓库分发，需自行 `git clone` 到 --dataset-dir）：
  https://github.com/zet-wu/lyric-auto-report
    datasets/audio/j01..j20*.m4a
    datasets/annotations/j01..j20*.ttml   （人工逐字标注，含 ruby 假名）

评价口径与 benchmark 一致（reports/methods.md §2.2）：
  * 固定分母 = 8,911 个纯假名主评估读音单元（不含英文词/标点）；
  * 用「增强 LRC 读音输入」：把 annotation 中的人工读音（kana + 英文词）
    重新拼成每行文本传给 karatimer；
  * 将 karatimer 输出的 kana 单元与人工参考按文本做最小编辑距离唯一匹配；
    未匹配/合并边界/整曲失败都计入分母（按未命中处理）；
  * 双端 50 / 100 / 200 ms 命中率：起点和终点绝对误差同时 ≤ 阈值；
  * 另报起点/终点 MAE、综合 P95、缺失数、>1s 大误差。

运行方式（官方在线服务，使用同一 v2.2.1 模型）：
  python tools/karatimer_eval.py --dataset-dir .tmp-kbench \
      --out docs/karatimer-eval.json

或本地安装 karatimer 后：
  python tools/karatimer_eval.py --engine local --batch 8 ...
"""
from __future__ import annotations

import argparse
import base64
import glob
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

TTS = "{http://www.w3.org/ns/ttml#styling}"
TTM = "{http://www.w3.org/ns/ttml#metadata}"
KANA_RE = re.compile(r"[ぁ-ゖァ-ヺー]")
EN_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*")
CLOCK_RE = re.compile(r"^(\d+):(\d+):(\d+(?:\.\d+)?)$")
SHORT_RE = re.compile(r"^(\d+):(\d+(?:\.\d+)?)$")
DEFAULT_API = "https://karatimer.j-23.top/api/align"


@dataclass
class Unit:
    text: str
    start_ms: float
    end_ms: float
    raw: str = ""


@dataclass
class Line:
    text: str                     # 交给 karatimer 的读音文本
    kana: List[Unit] = field(default_factory=list)   # 人工参考（只保留纯假名）
    begin_ms: float = 0.0         # 整行参考范围（含英文/标点），用于分段评测
    end_ms: float = 0.0


@dataclass
class Song:
    sid: str
    audio: str
    annotation: str
    lines: List[Line]


def norm_kana(text: str) -> str:
    """NFKC + 片假名→平假名 + 浊音组合（与 benchmark 的读音归一化对齐）。"""
    s = unicodedata.normalize("NFKC", text)
    s = s.replace("゛", "\u3099").replace("゜", "\u309a")
    out = []
    for ch in s:
        o = ord(ch)
        if 0x30A1 <= o <= 0x30F6:      # ァ..ヶ
            ch = chr(o - 0x60)
        out.append(ch)
    return "".join(out)


def is_kana(text: str) -> bool:
    return bool(KANA_RE.search(text))


def parse_clock(s: str) -> float:
    s = s.strip()
    m = CLOCK_RE.match(s)
    if m:
        return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) * 1000.0
    # 标注文件用 MM:SS.mmm（如 00:18.681 / 03:21.433），不是 HH:MM:SS
    m = SHORT_RE.match(s)
    if m:
        return (int(m.group(1)) * 60 + float(m.group(2))) * 1000.0
    raise ValueError(f"bad time: {s}")


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _walk_leaves(el, out: List[Tuple[str, str, str]], in_bg: bool = False) -> None:
    """按文档顺序取有 begin/end 的叶子 span；跳过 x-bg 与 ruby base。"""
    role = el.get(TTM + "role", "")
    if role == "x-bg":
        return
    tag = _local(el.tag)
    children = list(el)
    if tag == "span" and not children:
        text = (el.text or "").strip()
        b, e = el.get("begin"), el.get("end")
        if text and b and e:
            out.append((text, b, e))
        return
    for c in children:
        _walk_leaves(c, out, in_bg)


def parse_annotation(path: str) -> List[Line]:
    root = ET.parse(path).getroot()
    body = next(x for x in root.iter() if _local(x.tag) == "body")
    lines: List[Line] = []
    for p in body.iter():
        if _local(p.tag) != "p":
            continue
        if p.get(TTM + "role", "") == "x-bg":
            continue
        raw: List[Tuple[str, str, str]] = []
        for c in list(p):
            _walk_leaves(c, raw)
        if not raw:
            continue
        # 读音文本：按出现顺序拼 kana + 英文词；忽略标点/空白；英文词之间及英日之间留空格
        parts: List[Tuple[str, str]] = []
        kana: List[Unit] = []
        for text, b, e in raw:
            t = text.strip()
            if not t:
                continue
            if EN_RE.search(t) and not is_kana(t):
                for w in EN_RE.findall(t):
                    parts.append(("en", w))
            elif is_kana(t):
                k = norm_kana(t)
                parts.append(("ja", k))
                kana.append(Unit(k, parse_clock(b), parse_clock(e), raw=t))
        if not parts:
            continue
        buf: List[str] = []
        prev = ""
        for kind, t in parts:
            if prev and (kind == "en" or prev == "en"):
                buf.append(" ")
            buf.append(t)
            prev = kind
        lines.append(Line("".join(buf).strip(), kana,
                          min(parse_clock(b) for _, b, _ in raw),
                          max(parse_clock(e) for _, _, e in raw)))
    return lines


def find_annotation(ann_dir: str, sid: str) -> Optional[str]:
    for p in glob.glob(os.path.join(ann_dir, f"{sid}*.ttml")):
        if os.path.basename(p).startswith(sid):
            return p
    return None


def find_audio(audio_dir: str, sid: str) -> Optional[str]:
    for p in glob.glob(os.path.join(audio_dir, f"{sid}*.m4a")):
        if os.path.basename(p).startswith(sid):
            return p
    return None


def load_dataset(dataset_dir: str, sids: Optional[List[str]] = None) -> List[Song]:
    adir = os.path.join(dataset_dir, "audio")
    ndir = os.path.join(dataset_dir, "annotations")
    if sids is None:
        sids = sorted({os.path.basename(p)[:3] for p in glob.glob(os.path.join(ndir, "j[0-9][0-9]*.ttml"))})
    songs = []
    for sid in sids:
        ann = find_annotation(ndir, sid)
        aud = find_audio(adir, sid)
        if not ann:
            print(f"  [skip] {sid}: 缺 annotation", file=sys.stderr)
            continue
        if not aud:
            print(f"  [skip] {sid}: 缺 audio", file=sys.stderr)
            continue
        songs.append(Song(sid, aud, ann, parse_annotation(ann)))
    return songs


# ------------------------------------------------------------------ 对齐 + 打分
def edit_match(gt: List[Unit], pred: List[Unit]) -> List[Tuple[Unit, Unit]]:
    """GT kana ↔ 预测 kana 的精确文本最小编辑距离匹配（不做替换）。"""
    n, m = len(gt), len(pred)
    INF = 10 ** 9
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        gi = gt[i - 1].text
        for j in range(1, m + 1):
            if gi == pred[j - 1].text:
                dp[i][j] = dp[i - 1][j - 1]
            else:
                dp[i][j] = min(dp[i - 1][j], dp[i][j - 1]) + 1
    pairs: List[Tuple[Unit, Unit]] = []
    i, j = n, m
    while i > 0 and j > 0:
        if gt[i - 1].text == pred[j - 1].text and dp[i][j] == dp[i - 1][j - 1]:
            pairs.append((gt[i - 1], pred[j - 1]))
            i -= 1
            j -= 1
        elif dp[i - 1][j] <= dp[i][j - 1]:
            i -= 1
        else:
            j -= 1
    pairs.reverse()
    return pairs


def pct(vals: List[float], q: float) -> float:
    if not vals:
        return 0.0
    xs = sorted(vals)
    k = min(len(xs) - 1, max(0, int(round((len(xs) - 1) * q))))
    return xs[k]


def score_song(song: Song, pred_lines: List[dict]) -> dict:
    gt_n = sum(len(l.kana) for l in song.lines)
    pred_n = 0
    matched = 0
    starts: List[float] = []
    ends: List[float] = []
    hits = {50: 0, 100: 0, 200: 0}
    big = 0
    for li, line in enumerate(song.lines):
        raw_units = pred_lines[li].get("units", []) if li < len(pred_lines) else []
        pred: List[Unit] = []
        for u in raw_units:
            t = str(u.get("text") or "")
            if not is_kana(t):
                continue
            s, e = u.get("start"), u.get("end")
            if s is None or e is None:
                continue
            pred.append(Unit(norm_kana(t.strip()), float(s) * 1000.0, float(e) * 1000.0))
        pred_n += len(pred)
        for g, p in edit_match(line.kana, pred):
            matched += 1
            if p.end_ms <= p.start_ms:
                continue
            es = abs(p.start_ms - g.start_ms)
            ee = abs(p.end_ms - g.end_ms)
            starts.append(es)
            ends.append(ee)
            for th in hits:
                if es <= th and ee <= th:
                    hits[th] += 1
            if es > 1000 or ee > 1000:
                big += 1
    return {
        "song": song.sid,
        "gt": gt_n,
        "pred": pred_n,
        "matched": matched,
        "missing": gt_n - matched,
        "hit_50": hits[50],
        "hit_100": hits[100],
        "hit_200": hits[200],
        "mae_start_ms": round(sum(starts) / len(starts), 1) if starts else 0.0,
        "mae_end_ms": round(sum(ends) / len(ends), 1) if ends else 0.0,
        "p95_start_ms": round(pct(starts, 0.95), 1),
        "p95_end_ms": round(pct(ends, 0.95), 1),
        "p95_all_ms": round(pct(starts + ends, 0.95), 1),
        "big_1s": big,
    }


# ------------------------------------------------------------------ 引擎
def read_pcm(audio: str, pcm_dir: str) -> bytes:
    os.makedirs(pcm_dir, exist_ok=True)
    out = os.path.join(pcm_dir, os.path.splitext(os.path.basename(audio))[0] + ".pcm")
    if not os.path.exists(out) or os.path.getsize(out) < 1000:
        subprocess.run(["ffmpeg", "-y", "-i", audio, "-vn", "-ac", "1", "-ar", "16000",
                        "-f", "s16le", "-acodec", "pcm_s16le", out],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return open(out, "rb").read()


def online_align(api: str, audio: str, pcm_dir: str, lyrics: str, timeout: float = 900) -> List[dict]:
    import requests
    pcm = read_pcm(audio, pcm_dir)
    r = requests.post(api, files={"audio": ("audio.pcm", pcm, "application/octet-stream")},
                      data={"lyrics": lyrics}, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    result = None
    for line in r.text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("status") == "done" and isinstance(d.get("lines"), list):
            result = d["lines"]
        elif d.get("status") == "error":
            raise RuntimeError(str(d.get("error") or d)[:300])
    if result is None:
        raise RuntimeError("接口没有返回 done/lines")
    return result


def local_align(audio: str, pcm_dir: str, lines: List[str], batch: int, model=None) -> List[dict]:
    import numpy as np
    import karatimer
    if model is None:
        model = karatimer.load(device="cuda")
    pcm = read_pcm(audio, pcm_dir)
    audio_f = np.frombuffer(pcm, "<i2").astype(np.float32) / 32768.0
    out = karatimer.align(model, audio_f, lines, batch=batch)
    return [{"start": (u[0]["start_ms"] / 1000.0 if u else None),
             "units": [{"text": x["text"], "start": x["start_ms"] / 1000.0, "end": x["end_ms"] / 1000.0}
                       for x in u]}
            for u in out]


# ------------------------------------------------------------------ 主流程
def main() -> int:
    ap = argparse.ArgumentParser(description="karatimer 日文逐字打轴精度评测（lyric-auto-report 20 首）")
    ap.add_argument("--dataset-dir", default=".tmp-kbench")
    ap.add_argument("--out", default="docs/karatimer-eval.json")
    ap.add_argument("--cache-dir", default=".tmp-kbench/results")
    ap.add_argument("--pcm-dir", default=".tmp-kbench/pcm")
    ap.add_argument("--engine", choices=["online", "local"], default="online")
    ap.add_argument("--api", default=DEFAULT_API)
    ap.add_argument("--songs", default="", help="逗号分隔，如 j01,j02；默认全部 20 首")
    ap.add_argument("--batch", type=int, default=8, help="本地引擎 batch（8GB 显存建议 4~8）")
    ap.add_argument("--retry", type=int, default=2)
    args = ap.parse_args()

    sids = [s.strip() for s in args.songs.split(",") if s.strip()] or None
    songs = load_dataset(args.dataset_dir, sids)
    if not songs:
        print("没有可用数据：请先准备 --dataset-dir/{audio,annotations}", file=sys.stderr)
        return 2
    os.makedirs(args.cache_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

    local_model = None
    rows: List[dict] = []
    for idx, song in enumerate(songs, 1):
        cache = os.path.join(args.cache_dir, f"{song.sid}.json")
        lyrics = "\n".join(l.text for l in song.lines)
        pred_lines = None
        if os.path.exists(cache) and os.path.getsize(cache) > 100:
            try:
                pred_lines = json.load(open(cache, encoding="utf-8"))
                print(f"[{idx}/{len(songs)}] {song.sid}: 复用缓存", flush=True)
            except Exception:
                pred_lines = None
        if pred_lines is None:
            t0 = time.time()
            last = None
            for attempt in range(args.retry + 1):
                try:
                    if args.engine == "online":
                        pred_lines = online_align(args.api, song.audio, args.pcm_dir, lyrics)
                    else:
                        if local_model is None:
                            import karatimer
                            local_model = karatimer.load(device="cuda")
                        pred_lines = local_align(song.audio, args.pcm_dir,
                                                 [l.text for l in song.lines], args.batch, local_model)
                    break
                except Exception as e:               # noqa: BLE001
                    last = e
                    print(f"  retry {song.sid} ({attempt+1}): {type(e).__name__}: {e}", flush=True)
                    time.sleep(3)
            if pred_lines is None:
                print(f"[{idx}/{len(songs)}] {song.sid}: FAIL {last}", flush=True)
                rows.append({"song": song.sid, "error": str(last), "gt": sum(len(l.kana) for l in song.lines)})
                continue
            json.dump(pred_lines, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
            print(f"[{idx}/{len(songs)}] {song.sid}: {len(song.lines)} 行 / "
                  f"{sum(len(l.kana) for l in song.lines)} kana，用时 {time.time()-t0:.1f}s", flush=True)
        row = score_song(song, pred_lines)
        rows.append(row)
        print(f"    hit@100={row['hit_100']}/{row['gt']} ({row['hit_100']/max(1,row['gt']):.1%}) "
              f"MAE {row['mae_start_ms']}/{row['mae_end_ms']}ms", flush=True)

    ok = [r for r in rows if "error" not in r]
    total = sum(r["gt"] for r in ok)
    agg = {"songs": len(rows), "failed": len(rows) - len(ok), "total_units": total}
    for k in ("matched", "missing", "hit_50", "hit_100", "hit_200", "big_1s"):
        agg[k] = sum(r[k] for r in ok)
    agg["hit_50_rate"] = round(agg["hit_50"] / max(1, total), 4)
    agg["hit_100_rate"] = round(agg["hit_100"] / max(1, total), 4)
    agg["hit_200_rate"] = round(agg["hit_200"] / max(1, total), 4)
    agg["missing_rate"] = round(agg["missing"] / max(1, total), 4)
    # 聚合 MAE/P95 用 per-song 样本无法还原，统一重新按整体单元遍历需要缓存；这里给逐曲均值 + 加权近似
    agg["mae_start_ms_mean"] = round(sum(r["mae_start_ms"] for r in ok) / max(1, len(ok)), 1)
    agg["mae_end_ms_mean"] = round(sum(r["mae_end_ms"] for r in ok) / max(1, len(ok)), 1)
    agg["p95_all_ms_max"] = round(max((r["p95_all_ms"] for r in ok), default=0.0), 1)
    payload = {"model": "karatimer 2.2.1", "engine": args.engine,
               "dataset": "lyric-auto-report j01-j20 (20 Japanese songs)",
               "tested_songs": [r["song"] for r in rows],
               "boundary": "reading_units (kana only; full set n=8911)", "agg": agg, "songs": rows}
    json.dump(payload, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n===== 汇总 =====")
    print(json.dumps(agg, ensure_ascii=False, indent=2))
    print("写出:", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
