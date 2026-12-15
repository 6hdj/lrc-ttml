# Lyric2TTML v1.4.0 —— 纯文本 TIFA 自动锚点 + 多格式输入/输出

发布日期：2026-12-16

## 下载

`Lyric2TTML-winui-v1.4.0-portable.zip`（约 225 MB，解压即用，不含模型/CUDA/用户数据）

## 新增

### 1. 纯文本歌词也能用 TIFA

以前：纯文本 + TIFA → 明确拒绝，回退 Whisper。

现在：

```text
纯文本歌词
→ Whisper 先跑一遍，得到逐句 LRC 时间
→ 自动生成逐句 LRC 锚点
→ TIFA 用锚点做逐字音素对齐
```

日志会显示：

```text
[锚点] 纯文本歌词：先用 Whisper 生成逐句 LRC 锚点，再交给 TIFA
[锚点] Whisper 生成 N 行 LRC 锚点
[1.5/6] TIFA 完成：字级映射 100.0%
```

如果 Whisper 漏掉开头完全没对上的行（常见于制作人员行），这些行不会生成
0 秒锚点，而是跳过；中间某行没对上时按邻句回推窗口。

### 2. 更多输入格式（自动识别）

| 格式 | 说明 |
|---|---|
| 纯文本 TXT | 逐字时间由 Whisper / TIFA 推断 |
| 标准 LRC | `[mm:ss.xx]歌词` |
| 增强 LRC | `[mm:ss.xx]<mm:ss.xx>字...`，自动剥掉字级标签，保留行锚点 |
| SRT | `HH:MM:SS,mmm --> HH:MM:SS,mmm` |
| WebVTT | `HH:MM:SS.mmm --> HH:MM:SS.mmm` |
| ASS / SSA | `[Events]` 的 `Dialogue:`，自动去 `{...}` 特效标签与 `\N` 换行 |

SRT / VTT / ASS 只提供行级时间；逐字时间仍由后续对齐引擎生成。
WinUI 文件选择器、Web 上传框都已放开这些扩展名。

### 3. 更多输出格式

TTML 仍是主产物（编辑台与 AMLL/Apple 播放器用）；额外支持导出：

| 格式 | 说明 |
|---|---|
| LRC | 标准行级 LRC |
| 增强 LRC | 行级 + `<mm:ss.xx>` 字级时间 |
| SRT | 字幕 |
| ASS | 带 `\k` 卡拉 OK 效果 |
| WebVTT | 网页视频字幕 |

使用方式：

```powershell
python main.py --audio 歌.flac --lyrics 歌.lrc --export lrc,srt,ass,vtt -o 歌.ttml
```

输出目录会生成：

```text
歌.ttml
歌.lrc
歌.srt
歌.ass
歌.vtt
```

WinUI / Web 界面在「额外导出」里勾选，保存 TTML 时一起写出。

## 验证

- 纯文本 + TIFA 短片段实测：Whisper 锚点 → TIFA 字级映射 100%
- SRT / WebVTT / ASS / 增强 LRC 解析测试通过
- LRC / 增强 LRC / SRT / ASS / VTT 导出测试通过
- WinUI 构建通过
- 不改变 TIFA / Whisper 对齐算法本身

## 说明

- 模型、CUDA、用户上传/输出不随便携包发布。
- 额外导出以最终 TTML 为唯一来源；在编辑台改过的内容保存后会进入导出。
