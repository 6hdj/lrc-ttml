# Lyric2TTML v1.3.2 —— 发布验收与 TIFA 缓存加固

发布日期：2026-12-11

## 下载

`Lyric2TTML-winui-v1.3.2-portable.zip`（约 225 MB，解压即用，不含模型/CUDA/用户数据）

## 优化

- **TIFA numba 缓存修补覆盖所有函数**  
  v1.3.1 只处理了 `decoding.py` 的 `@numba.njit(cache=True)`；本版递归扫描 TIFA
  runtime，把 `cache=True` 全部改为 `cache=False`，包括 `parallel=True, cache=True`，
  避免后续函数再次触发 `cannot cache function`。
- **新增发布验收工具** `tools/verify_winui_release.py`  
  发布前检查：
  - 必须包含 WinUI 壳和后端；
  - 禁止携带 models / .hf_cache / uploads / outputs / data；
  - 解压后页面自检 8/8；
  - 自定义 `L2T_MODEL_DIR` 下后端 `--model-cli json` 的 `model_root` / `hf_cache` 正确。

## 验证

- 便携包 225 MB，解压后页面自检 8/8
- 自定义模型目录检查通过
- 阴性对照：
  - 删除后端 exe → 验收失败
  - 夹带 models 权重 → 验收失败

## 说明

- 不改变转换算法与 Apple Music 输出格式。
- 模型、CUDA、用户上传/输出不随便携包发布。
