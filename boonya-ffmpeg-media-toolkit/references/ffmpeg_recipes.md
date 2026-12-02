# FFmpeg 原生命令配方

脚本 `scripts/ffmpeg_tasks.py` 未覆盖时，直接参考下面的命令。所有命令假设在 Git Bash 中执行；PowerShell 里把 `\` 换成 `/`，并注意引号差异。

## 基础约定

- `-y` 覆盖输出， `-n` 不覆盖。
- `-c:v libx264 -pix_fmt yuv420p` 保证 H.264 兼容性。
- `-crf 18` 高质量，`23` 默认，`28` 高压缩；`-preset` 从 `ultrafast` 到 `veryslow`。
- `-map 0:v:0 -map 1:a:0` 明确选择流，避免选错。
- 时长/时间格式：`00:01:30`、`90`、`1.5`。

## 转码与压缩

```bash
# MP4 转 H.264/AAC 并控制体积
ffmpeg -y -i in.mov -c:v libx264 -crf 26 -preset medium -pix_fmt yuv420p -c:a aac -b:a 128k out.mp4

# 只缩放到 1280 宽，高度等比
ffmpeg -y -i in.mp4 -vf "scale=1280:-2" -c:v libx264 -crf 23 -pix_fmt yuv420p -c:a copy out.mp4

# 提取音频
ffmpeg -y -i in.mp4 -vn -c:a libmp3lame -b:a 192k out.mp3

# 提取视频（去掉音频）
ffmpeg -y -i in.mp4 -an -c:v copy out_silent.mp4
```

## 图片与视频

```bash
# 单张图片 + 音频生成视频
ffmpeg -y -loop 1 -i cover.png -i voice.mp3 -c:v libx264 -tune stillimage \
  -pix_fmt yuv420p -c:a aac -shortest out.mp4

# 图片序列（img001.png ...）转视频
ffmpeg -y -framerate 24 -i img%03d.png -c:v libx264 -pix_fmt yuv420p out.mp4

# Ken Burns 缓慢推近
ffmpeg -y -loop 1 -t 3 -i img.png \
  -vf "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,zoompan=z='min(zoom+0.0008,1.12)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=24,setsar=1" \
  -an -c:v libx264 -pix_fmt yuv420p clip.mp4

# 从视频截取一帧封面
ffmpeg -y -ss 00:00:05 -i in.mp4 -frames:v 1 -q:v 2 cover.jpg

# 视频转 GIF（调色板法，画质好）
ffmpeg -y -ss 5 -t 4 -i in.mp4 \
  -filter_complex "fps=12,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" \
  -loop 0 out.gif
```

## 音视频合成

```bash
# 视频 + 配音，视频不重编码
ffmpeg -y -i video.mp4 -i voice.mp3 -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -shortest final.mp4

# 背景音乐循环直到视频结束
ffmpeg -y -i video.mp4 -stream_loop -1 -i bgm.mp3 -map 0:v:0 -map 1:a:0 \
  -c:v copy -c:a aac -b:a 192k -shortest final.mp4

# 混合原声和背景音乐（原声 1.0，BGM 0.2）
ffmpeg -y -i video.mp4 -i bgm.mp3 -filter_complex \
  "[0:a]volume=1.0[a0];[1:a]volume=0.2[a1];[a0][a1]amix=inputs=2:duration=first[aout]" \
  -map 0:v -map "[aout]" -c:v copy -c:a aac out.mp4

# 调整音量 / 淡入淡出
ffmpeg -y -i in.mp3 -af "volume=1.5,afade=t=in:st=0:d=2,afade=t=out:st=18:d=2" out.mp3
```

## 字幕

```bash
# 烧录 SRT 到画面（中文字体）
ffmpeg -y -i in.mp4 -vf "subtitles='zh.srt':force_style='FontName=Microsoft YaHei,FontSize=24'" \
  -c:v libx264 -crf 20 -pix_fmt yuv420p -c:a copy out.mp4

# Windows 绝对路径：盘符冒号和反斜杠必须转义
ffmpeg -y -i in.mp4 -vf "subtitles='C\:/Users/name/zh.srt'" -c:v libx264 -c:a copy out.mp4

# 软字幕封装进 MKV（可关闭）
ffmpeg -y -i in.mp4 -i zh.srt -c copy -map 0 -map 1 -metadata:s:s:0 language=chi out.mkv

# 调整字幕时间轴（整体延后 2 秒）
ffmpeg -y -i zh.srt -itsoffset 2 -i zh.srt -map 1 -c:s srt out.srt  # 需先转 ass 更可靠
```

## 剪辑与拼接

```bash
# 精确裁剪（重编码）
ffmpeg -y -ss 00:00:10 -i in.mp4 -t 30 -c:v libx264 -crf 23 -pix_fmt yuv420p -c:a aac clip.mp4

# 快速裁剪（流复制，只能切在关键帧）
ffmpeg -y -ss 00:00:10 -i in.mp4 -t 30 -c copy clip.mp4

# 拼接（编码参数一致时）
printf "file 'a.mp4'\nfile 'b.mp4'\n" > list.txt
ffmpeg -y -f concat -safe 0 -i list.txt -c copy merged.mp4

# 变速（2 倍速，音频变调）
ffmpeg -y -i in.mp4 -filter:v "setpts=0.5*PTS" -filter:a "atempo=2.0" out.mp4
```

## 画面处理

```bash
# 顺时针旋转 90 度
ffmpeg -y -i in.mp4 -vf "transpose=1" -c:v libx264 -pix_fmt yuv420p -c:a copy out.mp4

# 裁剪中心区域 600x400
ffmpeg -y -i in.mp4 -vf "crop=600:400" -c:v libx264 -pix_fmt yuv420p -c:a copy out.mp4

# 去水印（模糊覆盖左上角 200x80 区域）
ffmpeg -y -i in.mp4 -vf "boxblur=10:enable='between(x,0,200)*between(y,0,80)'" -c:a copy out.mp4

# 画中画
ffmpeg -y -i main.mp4 -i pip.mp4 -filter_complex \
  "[1:v]scale=320:-1[pip];[0:v][pip]overlay=W-w-20:20" -c:v libx264 -c:a copy out.mp4

# 加黑色边角遮罩 / 加文字水印
ffmpeg -y -i in.mp4 -vf "drawtext=text='@mychannel':fontfile='C\:/Windows/Fonts/msyh.ttc':fontsize=24:fontcolor=white:x=w-tw-20:y=h-th-20" -c:a copy out.mp4
```

## 推流与切片

```bash
# HLS 切片
ffmpeg -y -i in.mp4 -c:v libx264 -crf 23 -pix_fmt yuv420p -c:a aac \
  -hls_time 10 -hls_playlist_type vod -hls_segment_filename "seg_%03d.ts" index.m3u8

# RTMP 推流
ffmpeg -re -i in.mp4 -c:v libx264 -preset veryfast -pix_fmt yuv420p -c:a aac -f flv rtmp://server/live/key
```

## Windows 常见报错

| 报错 | 原因 | 处理 |
|---|---|---|
| `No such file or directory` 指向字幕 | `subtitles=` 里的 `:` `\` 被当滤镜语法 | 用 `subtitles='C\:/path/zh.srt'`，或先把字幕放到纯 ASCII 路径 |
| 中文字幕显示方框 | 默认字体不含中文 | `force_style='FontName=Microsoft YaHei'` |
| `height not divisible by 2` | H.264 要求偶数分辨率 | `scale=1280:-2` 而不是 `scale=1280:-1` |
| 中文文件名找不到 | shell 按 GBK 解码命令行 | 改用 ASCII 文件名，或用 Python `subprocess` 传参 |
| `Unknown encoder 'libx264'` | ffmpeg 构建不含 x264 | 换用完整构建（如 gyan.dev 的 full build） |
| 播放没有声音 | 音频流未映射 | 加 `-map 0:v:0 -map 1:a:0` 明确指定 |

## 排查技巧

- 先看流信息：`ffprobe -v error -show_streams -show_format -of json in.mp4`
- 验证命令但不出文件：`ffmpeg -v error -i in.mp4 -f null -`
- 只想看错误：`ffmpeg -v error ...`
- 滤镜链复杂时先拆开逐步执行，定位是哪一步失败。
