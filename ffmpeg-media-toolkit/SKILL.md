---
name: ffmpeg-media-toolkit
description: 使用 ffmpeg/ffprobe 处理图片、音频和视频。当用户要求图片转视频、幻灯片/照片视频、音视频合成、加背景音乐、烧录字幕、提取音频、裁剪、缩放、拼接、压缩、转格式、生成 GIF/缩略图，或需要排查 ffmpeg 中文路径/字幕报错时使用本技能。
agent_created: true
---

# FFmpeg 图像音视频工具箱

## Overview

把常见媒体处理任务收敛到一个 CLI 脚本 `scripts/ffmpeg_tasks.py`，避免每次现查ffmpeg参数。脚本仅依赖 Python 标准库和本机的 `ffmpeg` / `ffprobe`，不引入额外 Python 包。

## When to Use

- 图片序列转视频（含 Ken Burns 缓慢缩放效果）
- 视频配音、背景音乐合成、音视频分离
- 字幕烧录、格式转换、压缩、裁剪、缩放、拼接
- 生成 GIF、提取封面/缩略图
- 排查 ffmpeg 命令报错，尤其是 Windows 中文路径和字幕滤镜

## Quick Start

先确认环境：

```bash
python scripts/ffmpeg_tasks.py check
```

探测源文件信息：

```bash
python scripts/ffmpeg_tasks.py probe input.mp4
```

所有子命令都把 ffmpeg 参数拼成列表传给 `subprocess`，不需要写 shell 脚本；输出文件已存在时统一加 `-y` 覆盖。

## Task Catalog

### 图片转视频（幻灯片）

```bash
# 多张图片，每张 3 秒，1920x1080
python scripts/ffmpeg_tasks.py images-to-video --images img/*.png --output out.mp4 --duration 3

# 带 Ken Burns 缓慢推近 + 背景音乐
python scripts/ffmpeg_tasks.py images-to-video --images img/*.png --output out.mp4 \
  --duration 3 --ken-burns --audio bgm.mp3 --fps 24
```

图片会按文件名字母序排列；尺寸自动等比缩放并补黑边到目标分辨率。

### 音视频合成 / 配音

```bash
python scripts/ffmpeg_tasks.py merge-av --video video.mp4 --audio voice.mp3 --output final.mp4
python scripts/ffmpeg_tasks.py merge-av --video video.mp4 --audio bgm.mp3 --output final.mp4 --loop-audio
```

默认视频流直接复制（不重编码），音频转 AAC；`--shortest` 按较短的流截断。

### 烧录字幕

```bash
python scripts/ffmpeg_tasks.py burn-subs --video in.mp4 --subtitle zh.srt --output out.mp4
python scripts/ffmpeg_tasks.py burn-subs --video in.mp4 --subtitle zh.srt --output out.mp4 \
  --style "FontName=Microsoft YaHei,FontSize=24,PrimaryColour=&H00FFFFFF"
```

字幕路径中的冒号、反斜杠会自动转义成 ffmpeg 滤镜可识别形式。若仍报错，把 srt 复制到纯 ASCII 路径再试。

### 提取音频

```bash
python scripts/ffmpeg_tasks.py extract-audio --video in.mp4 --output audio.mp3 --format mp3 --bitrate 192k
```

支持 `mp3` / `m4a` / `wav` / `flac`。

### 裁剪 / 缩放 / 拼接 / 压缩

```bash
python scripts/ffmpeg_tasks.py trim --input in.mp4 --start 00:00:10 --duration 30 --output clip.mp4
python scripts/ffmpeg_tasks.py resize --input in.mp4 --width 1280 --height 720 --fit contain --output small.mp4
python scripts/ffmpeg_tasks.py concat --inputs a.mp4 b.mp4 c.mp4 --output merged.mp4
python scripts/ffmpeg_tasks.py compress --input in.mp4 --output out.mp4 --crf 26 --preset medium
```

`--fit` 可选 `cover`（裁切填满）、`contain`（补边完整显示）、`stretch`（拉伸）。

### GIF 与缩略图

```bash
python scripts/ffmpeg_tasks.py gif --input in.mp4 --output out.gif --fps 12 --width 480 --start 5 --duration 4
python scripts/ffmpeg_tasks.py thumbnail --input in.mp4 --output cover.png --time 00:00:03
```

## 常用 ffmpeg 原生命令

脚本未覆盖的需求直接查 `references/ffmpeg_recipes.md`，里面有转码、变速、旋转、去水印、画中画、硬字幕、HLS 切片等配方。

## Windows 踩坑

1. **中文文件名/路径**：ffmpeg 在 PowerShell/cmd 下可能按 GBK 解码命令行。优先用 ASCII 路径；脚本内部用 `subprocess` 列表传参，可绕过大部分 shell 转义问题。
2. **字幕滤镜报错 `No such file or directory`**：`subtitles=C:\path\zh.srt` 里的 `:` 和 `\` 会被当成滤镜语法。脚本会自动转成 `subtitles='C\:/path/zh.srt'`；手动写命令时也要这样转义。
3. **中文字幕字体**：`force_style` 里用 `FontName=Microsoft YaHei`，否则方框乱码。
4. **shell 引号差异**：Git Bash 里单引号和 PowerShell 里不一样。用脚本传参，不要手拼带引号的长命令。
5. **H.264 编码兼容性**：始终加 `-pix_fmt yuv420p`，否则部分播放器无法播放。
6. **无声音频轨**：`merge-av` 用 `-map 0:v:0 -map 1:a:0` 明确指定流，避免选错。

## 与 YouTube 自动化流水线的配合

典型顺序：AI 图片 → `images-to-video --ken-burns` → Edge-TTS 生成旁白 → `merge-av` → `burn-subs`（如有字幕）→ `compress` 控制体积成片。

## Resources

### scripts/
- `ffmpeg_tasks.py` — 全部任务子命令，含环境检查、媒体探测、图片转视频、音视频合成、字幕、裁剪、缩放、拼接、压缩、GIF、缩略图。

### references/
- `ffmpeg_recipes.md` — 原生 ffmpeg 命令配方、参数说明、Windows 常见报错处理。
