#!/usr/bin/env python3
"""v1.3+ WinUI 便携包发布前验收。

用法：
    python tools/verify_winui_release.py dist/Lyric2TTML-winui-v1.3.1-portable.zip

检查：
1. zip 里必须有 winui/Lyric2TTML.exe 与 winui/backend/Lyric2TTML.Service.exe；
2. **绝不能**带 models / .hf_cache / uploads / outputs / 用户 TTML；
3. 解压后 WinUI 页面自检 8/8；
4. 后端 --model-cli json 在 L2T_MODEL_DIR 下返回自定义 model_root/hf_cache。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def fail(msg: str) -> None:
    print(f"  [FAIL] {msg}")
    raise SystemExit(1)


def check_zip(zip_path: str) -> Path:
    if not os.path.isfile(zip_path):
        fail(f"文件不存在：{zip_path}")
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
    print(f"  zip：{zip_path}（{os.path.getsize(zip_path)/1024/1024:.0f} MB，{len(names)} 项）")
    if not any(n == "winui/Lyric2TTML.exe" for n in names):
        fail("zip 根目录下没有 winui/Lyric2TTML.exe")
    if not any(n == "winui/backend/Lyric2TTML.Service.exe" for n in names):
        fail("zip 里没有 winui/backend/Lyric2TTML.Service.exe")
    # 随包分发的 CAM++ 小资源（ONNX 图 27MB + 网络定义 45KB）必须带上；
    # 其余 models/（Whisper/TIFA/Demucs/CAM++ 权重）不得打进 zip。
    bundled = {
        "winui/backend/models/campplus/campplus.onnx",
        "winui/backend/models/campplus/campplus.onnx.json",
        "winui/backend/models/campplus_src/amp.py",
        "winui/backend/models/campplus_src/components.py",
        "winui/backend/models/campplus_src/model.py",
        "winui/backend/models/campplus_src/utils.py",
    }
    missing = sorted(bundled - set(names))
    if missing:
        fail("便携包缺少随包 CAM++ 资源（模型管理会显示缺失）：" + "、".join(missing))
    extra_models = [n for n in names
                    if n.startswith("winui/backend/models/") and n not in bundled]
    if extra_models:
        fail("便携包夹带了应下载的模型/权重：" + "、".join(extra_models[:5]))
    forbidden = ("winui/backend/.hf_cache/", "winui/backend/uploads/",
                 "winui/backend/outputs/", "winui/backend/data/")
    hit = [n for n in names if any(n.startswith(p) for p in forbidden)]
    if hit:
        fail("便携包包含了用户数据/模型缓存：" + "、".join(hit[:5]))
    return Path(zip_path)


def extract(zip_path: Path) -> Path:
    root = Path(tempfile.mkdtemp(prefix="l2t-release-"))
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(root)
    win = root / "winui"
    if not win.is_dir():
        fail("解压后没有 winui 目录")
    return root


def run_pages_smoke(win: Path) -> None:
    exe = win / "Lyric2TTML.exe"
    report = win / "pages-smoke.txt"
    if report.exists():
        report.unlink()
    env = dict(os.environ)
    env["L2T_HEADLESS"] = "1"
    p = subprocess.run([str(exe), "--pages-smoke"], cwd=str(win), env=env,
                       capture_output=True, timeout=180)
    if p.returncode != 0 or not report.is_file():
        fail(f"页面自检失败（exit={p.returncode}）：{(p.stdout+p.stderr)[-500:]!r}")
    text = report.read_text(encoding="utf-8", errors="replace")
    bad = [ln for ln in text.splitlines() if "OK" not in ln]
    if bad:
        fail("页面自检有失败项：" + "；".join(bad[:5]))
    print(f"  页面自检：{len([x for x in text.splitlines() if 'OK' in x])} / {len(text.splitlines())} 通过")


def run_model_root(win: Path, root: Path) -> None:
    backend = win / "backend" / "Lyric2TTML.Service.exe"
    custom = root / "custom-model-root"
    custom.mkdir()
    env = dict(os.environ)
    env["L2T_HEADLESS"] = "1"
    env["L2T_MODEL_DIR"] = str(custom)
    env["L2T_HF_CACHE"] = str(custom / "hf_cache")
    p = subprocess.run([str(backend), "--model-cli", "json"], cwd=str(win),
                       env=env, capture_output=True, timeout=180)
    text = (p.stdout + b"\n" + p.stderr).decode("utf-8", "replace")
    if p.returncode != 0:
        fail(f"后端 --model-cli json 失败（exit={p.returncode}）：{text[-500:]}")
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        fail("后端没有返回 JSON：" + text[-500:])
    data = json.loads(m.group(0))
    got_root = os.path.normcase(os.path.abspath(data.get("model_root", "")))
    got_hf = os.path.normcase(os.path.abspath(data.get("hf_cache", "")))
    want_root = os.path.normcase(os.path.abspath(str(custom)))
    want_hf = os.path.normcase(os.path.abspath(str(custom / "hf_cache")))
    if got_root != want_root:
        fail(f"自定义 model_root 没生效：{got_root} != {want_root}")
    if got_hf != want_hf:
        fail(f"自定义 hf_cache 没生效：{got_hf} != {want_hf}")
    # 随包 CAM++ 资源必须在“空模型目录”下也能就绪（用户截图里这两项曾缺失）
    by_id = {m.get("id"): m for m in data.get("models", [])}
    for mid in ("campplus-onnx", "campplus-src"):
        st = by_id.get(mid) or {}
        if st.get("status") != "ready":
            fail(f"随包资源 {mid} 未就绪：{st.get('status')} / {st.get('detail')}")
    print(f"  自定义模型目录：model_root / hf_cache 正确")
    print(f"  随包 CAM++：campplus-onnx / campplus-src 已就绪")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    zip_path = Path(sys.argv[1]).resolve()
    root = None
    try:
        print("== 检查便携包 ==")
        check_zip(str(zip_path))
        root = extract(zip_path)
        win = root / "winui"
        run_pages_smoke(win)
        run_model_root(win, root)
        print("  ✅ 发布验收通过")
        return 0
    except subprocess.TimeoutExpired:
        print("  [FAIL] 子进程超时")
        return 1
    finally:
        if root is not None:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
