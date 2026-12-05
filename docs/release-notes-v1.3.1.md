# Lyric2TTML v1.3.1 —— 自定义模型目录后的 TIFA / Demucs / 播放修复

发布日期：2026-12-05

## 下载

`Lyric2TTML-winui-v1.3.1-portable.zip`（约 225 MB，解压即用，不含模型/CUDA/用户数据）

解压后保留 `winui\`，右键 `winui\Lyric2TTML.exe` → 以管理员身份运行。

## 修复

- **自定义模型目录后 Demucs 报 `no_weights`**  
  `separate.demucs_roots()` 现在优先搜索 `<模型目录>\models\demucs`，Worker 的
  `torch_home` 也跟着该目录，下载到自定义目录的 Demucs 权重能被识别。
- **自定义模型目录后 TIFA 报 `cannot cache function 'viterbi'`**  
  Python 3.14 + numba 对自定义目录中的 TIFA 源文件无法建立缓存定位；
  运行前把 TIFA `decoding.py` 的 `@numba.njit(cache=True)` 改为 `cache=False`，
  保留功能，不再依赖源文件缓存路径。
- **编辑台中文路径音频播放 2~3 秒后卡住**  
  v1.3.0 壳仍使用 `file://` URI；Media Foundation 对非 ASCII 路径解析失败后回退
  HTTP 流，无损 FLAC 边播边供不足。改用：
  `StorageFile.GetFileFromPathAsync` + `MediaSource.CreateFromStorageFile`
  本地直读，中文目录正常播放。

## 验证

- 自定义模型目录：`separate.CACHE_DIR` 指向 `<模型目录>\models\demucs`，权重 `True`
- TIFA：自定义目录可用，推理成功（本地实测 99%+ 字级映射）
- WinUI 构建成功；页面自检 8/8
- C# 测试 137/137

## 说明

- 基座仍为 2026-10-25 成熟转换后端，保留 TIFA / Apple Music 精度基线。
- 模型、CUDA、用户上传/输出不随便携包发布。
