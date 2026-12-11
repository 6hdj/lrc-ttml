# Lyric2TTML v1.3.3 —— FLAC/MP3 人声分离修复

发布日期：2026-12-12

## 下载

`Lyric2TTML-winui-v1.3.3-portable.zip`（约 225 MB，解压即用，不含模型/CUDA/用户数据）

## 修复

- **FLAC/MP3 分离报 `invalid_output: file does not start with RIFF id`**  
  Demucs Worker 0.1.0 用 stdlib `wave` 读输入时长，非 WAV 会直接失败。
  现在调用 Worker 前先用 ffmpeg 转成临时 WAV，成功后再清理。
- 分离失败会导致 TIFA 在原始混音上对齐，逐字时间明显错误；本版恢复使用分离后
  人声轨，TIFA 时间恢复正常。

## 验证

- 用实际 FLAC（178s）测试 Worker：转换 WAV → 分离成功，GPU `htdemucs`，输出 WAV 有效
- WinUI 构建成功；页面自检 8/8
- 发布验收工具通过；不含模型/用户数据

## 说明

- 不改变转换算法与 Apple Music 输出格式。
- 模型、CUDA、用户上传/输出不随便携包发布。
