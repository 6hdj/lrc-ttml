"""把生成好的 TTML 导出成常见歌词/字幕格式。

支持：
* ``lrc``  标准 LRC（行级时间）
* ``elrc`` 增强 LRC（行级 + ``<mm:ss.xx>`` 字级时间）
* ``srt``  SubRip 字幕
* ``ass``  Advanced SubStation Alpha（带 ``\\k`` 卡拉 OK 效果）
* ``vtt``  WebVTT

TTML 仍是主产物（编辑台、AMLL/Apple 播放器都吃它）；这些只是**附加导出**。
导出以 TTML 为唯一来源，避免生成链路与导出逻辑各算一套时间。
"""
from __future__ import annotations

import os
import re
from typing import Dict, Iterable, List

from ttml_reader import EditDoc, EditLine, parse_ttml

EXPORT_FORMATS = ("lrc", "elrc", "srt", "ass", "vtt")
_FORMAT_ALIASES = {
    "enhanced-lrc": "elrc", "enhanced": "elrc", "elrc": "elrc",
    "subrip": "srt", "srt": "srt",
    "vtt": "vtt", "webvtt": "vtt",
    "ass": "ass", "ssa": "ass",
    "lrc": "lrc",
}


def normalize_formats(value) -> List[str]:
    """把 ``'lrc,srt'`` / ``['lrc','srt']`` / ``'LRC'`` 归一成去重格式列表。"""
    if value is None or value == "":
        return []
    if isinstance(value, str):
        items = re.split(r"[,;\s]+", value.strip())
    else:
        items = list(value)
    out: List[str] = []
    for raw in items:
        key = str(raw).strip().lower()
        if not key:
            continue
        fmt = _FORMAT_ALIASES.get(key)
        if not fmt:
            raise ValueError(
                f"不支持的导出格式：{raw}（可选：{', '.join(EXPORT_FORMATS)}）")
        if fmt not in out:
            out.append(fmt)
    return out


def _cs(sec: float) -> int:
    return max(0, int(round(max(0.0, float(sec)) * 100)))


def _lrc_time(sec: float) -> str:
    cs = _cs(sec)
    m, rem = divmod(cs, 6000)
    s, c = divmod(rem, 100)
    return f"{m:02d}:{s:02d}.{c:02d}"


def _srt_time(sec: float) -> str:
    ms = max(0, int(round(max(0.0, float(sec)) * 1000)))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, msv = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{msv:03d}"


def _vtt_time(sec: float) -> str:
    return _srt_time(sec).replace(",", ".")


def _ass_time(sec: float) -> str:
    cs = _cs(sec)
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _line_text(line: EditLine) -> str:
    """行文本：主唱 + 和声（括号），与 TTML 里的可见文本一致。"""
    main = "".join(w.text for w in line.words if not w.is_bg) or line.text
    bg = "".join(w.text for w in line.words if w.is_bg)
    return main + (f"（{bg}）" if bg else "")


def _ass_escape(text: str) -> str:
    text = text.replace("\\", "\\\\").replace("{", "｛").replace("}", "｝")
    return text.replace("\r", " ").replace("\n", " ")


def to_lrc(doc: EditDoc, *, enhanced: bool = False) -> str:
    out: List[str] = []
    for line in doc.lines:
        begin = f"[{_lrc_time(line.begin)}]"
        if not enhanced:
            text = " ".join(_line_text(line).split())
            out.append(begin + text)
            continue
        parts: List[str] = []
        words = list(line.words)
        if not words:
            out.append(begin + _line_text(line))
            continue
        for w in words:
            wtxt = w.text.replace("\n", " ")
            if w.is_bg:
                wtxt = wtxt  # 和声直接把字按时间写进增强 LRC
            parts.append(f"<{_lrc_time(w.begin)}>{wtxt}")
        out.append(begin + "".join(parts))
    return "\n".join(out) + "\n"


def to_srt(doc: EditDoc) -> str:
    blocks: List[str] = []
    for i, line in enumerate(doc.lines, 1):
        start = line.begin
        end = line.end if line.end > start else start + 0.5
        blocks.append(f"{i}\n{_srt_time(start)} --> {_srt_time(end)}\n{_line_text(line)}")
    return "\n\n".join(blocks) + "\n"


def to_vtt(doc: EditDoc) -> str:
    blocks: List[str] = ["WEBVTT"]
    for line in doc.lines:
        start = line.begin
        end = line.end if line.end > start else start + 0.5
        blocks.append(f"{_vtt_time(start)} --> {_vtt_time(end)}\n{_line_text(line)}")
    return "\n\n".join(blocks) + "\n"


def to_ass(doc: EditDoc) -> str:
    head = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1920",
        "PlayResY: 1080",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Default,Microsoft YaHei,64,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,"
        "0,0,0,0,100,100,0,0,1,3,1,2,60,60,80,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    events: List[str] = []
    for line in doc.lines:
        start = line.begin
        end = line.end if line.end > start else start + 0.5
        words = list(line.words)
        if words:
            kara: List[str] = []
            for w in words:
                dur = max(0.01, (w.end or w.begin) - w.begin)
                kara.append(f"{{\\k{max(1, int(round(dur * 100)))}}}{_ass_escape(w.text)}")
            body = "".join(kara)
        else:
            body = _ass_escape(_line_text(line))
        events.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{body}")
    return "\n".join(head + events) + "\n"


def render(ttml_text: str, fmt: str) -> str:
    fmt = normalize_formats(fmt)[0]
    doc = parse_ttml(ttml_text)
    if fmt == "lrc":
        return to_lrc(doc, enhanced=False)
    if fmt == "elrc":
        return to_lrc(doc, enhanced=True)
    if fmt == "srt":
        return to_srt(doc)
    if fmt == "ass":
        return to_ass(doc)
    if fmt == "vtt":
        return to_vtt(doc)
    raise ValueError(f"不支持的导出格式：{fmt}")


def _atomic_write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def export_files(ttml_text: str, base_path: str, formats: Iterable[str]) -> Dict[str, str]:
    """按 ``base_path`` 写多个导出文件，返回 ``{格式: 路径}``。

    ``base_path`` 是去掉扩展名的路径，例如 ``E:\\Music\\歌名``。
    同目录下的 ``.lrc`` / ``.srt`` / ``.ass`` / ``.vtt`` 会被覆盖。
    """
    fmts = normalize_formats(formats if isinstance(formats, str) else list(formats))
    result: Dict[str, str] = {}
    for fmt in fmts:
        suffix = ".enhanced.lrc" if fmt == "elrc" else "." + fmt
        path = base_path + suffix
        _atomic_write(path, render(ttml_text, fmt))
        result[fmt] = path
    return result
