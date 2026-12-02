#!/usr/bin/env python3
"""常用 ffmpeg/ffprobe 任务封装（仅依赖 Python 标准库）。"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AUDIO_CODECS = {
    "mp3": ("libmp3lame", "mp3"),
    "m4a": ("aac", "m4a"),
    "wav": ("pcm_s16le", "wav"),
    "flac": ("flac", "flac"),
}


def resolve_bin(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"找不到 {name}，请安装 ffmpeg 并加入 PATH")
    return path


def run(cmd: list[str], capture: bool = False) -> str:
    print("[run] " + " ".join(str(c) for c in cmd))
    try:
        if capture:
            return subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        subprocess.run(cmd, check=True)
        return ""
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"命令执行失败（退出码 {exc.returncode}）: {' '.join(str(c) for c in cmd)}") from exc


def even(value: int) -> int:
    return value - (value % 2)


def concat_list(paths: list[Path], durations: list[float] | None = None) -> str:
    lines = []
    for index, path in enumerate(paths):
        escaped = str(path.resolve()).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
        if durations:
            lines.append(f"duration {durations[index]}")
    return "\n".join(lines) + "\n"


def write_temp_list(text: str, suffix: str = ".txt") -> Path:
    fd, name = tempfile.mkstemp(suffix=suffix, prefix="ffmpeg_list_")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    return Path(name)


def escape_subtitle_path(path: str) -> str:
    value = str(Path(path).resolve()).replace("\\", "/")
    return value.replace(":", "\\:").replace("'", "\\'")


def expand_images(patterns: list[str]) -> list[Path]:
    found: list[Path] = []
    for pattern in patterns:
        matched = sorted(glob.glob(pattern))
        if not matched and Path(pattern).is_file():
            matched = [pattern]
        if not matched:
            raise RuntimeError(f"没有匹配到图片: {pattern}")
        found.extend(Path(item) for item in matched)
    if not found:
        raise RuntimeError("没有可用图片")
    return found


# ---------------------------------------------------------------- commands


def cmd_check(args: argparse.Namespace) -> None:
    for name in ("ffmpeg", "ffprobe"):
        binary = resolve_bin(name)
        output = run([binary, "-version"], capture=True).splitlines()[0]
        print(f"{name}: {binary} | {output}")


def cmd_probe(args: argparse.Namespace) -> None:
    ffprobe = resolve_bin("ffprobe")
    output = run(
        [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(args.input)],
        capture=True,
    )
    if args.json:
        print(output)
        return
    data = json.loads(output)
    fmt = data.get("format", {})
    print(f"文件: {args.input}")
    print(f"时长: {fmt.get('duration', '未知')}s  大小: {fmt.get('size', '未知')} bytes")
    print(f"格式: {fmt.get('format_name', '未知')}")
    for stream in data.get("streams", []):
        kind = stream.get("codec_type")
        if kind == "video":
            print(
                f"  视频: {stream.get('codec_name')} {stream.get('width')}x{stream.get('height')} "
                f"fps={stream.get('r_frame_rate')} pix_fmt={stream.get('pix_fmt')}"
            )
        elif kind == "audio":
            print(
                f"  音频: {stream.get('codec_name')} {stream.get('sample_rate')}Hz "
                f"channels={stream.get('channels')}"
            )
        elif kind == "subtitle":
            print(f"  字幕: {stream.get('codec_name')} lang={stream.get('tags', {}).get('language')}")


def cmd_images_to_video(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    images = expand_images(args.images)
    width, height = even(args.width), even(args.height)
    fps = args.fps
    duration = args.duration

    if args.ken_burns:
        with tempfile.TemporaryDirectory(prefix="ffmpeg_kb_") as tmp:
            clips: list[Path] = []
            for index, image in enumerate(images):
                clip = Path(tmp) / f"clip_{index:04d}.mp4"
                vf = (
                    f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                    f"crop={width}:{height},"
                    f"zoompan=z='min(zoom+0.0008,1.12)':d=1:"
                    f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps={fps},"
                    f"setsar=1"
                )
                cmd = [
                    ffmpeg, "-y", "-loop", "1", "-t", str(duration), "-i", str(image),
                    "-vf", vf, "-an", "-c:v", "libx264", "-preset", args.preset,
                    "-crf", str(args.crf), "-pix_fmt", "yuv420p", str(clip),
                ]
                run(cmd)
                clips.append(clip)
            list_file = write_temp_list(concat_list(clips))
            cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(list_file)]
            if args.audio:
                cmd += ["-i", str(args.audio)]
            cmd += ["-c", "copy"]
            if args.audio:
                cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
            cmd.append(str(args.output))
            run(cmd)
    else:
        # 用 concat 滤镜按输入时长拼接，避免 concat demuxer 对图片时长估计不准
        inputs: list[str] = []
        for image in images:
            inputs += ["-loop", "1", "-t", str(duration), "-i", str(image)]
        parts = []
        for index in range(len(images)):
            parts.append(
                f"[{index}:v]fps={fps},"
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1[v{index}]"
            )
        parts.append("".join(f"[v{i}]" for i in range(len(images))) + f"concat=n={len(images)}:v=1:a=0[out]")
        cmd = [
            ffmpeg, "-y", *inputs,
            "-filter_complex", ";".join(parts),
            "-map", "[out]",
            "-c:v", "libx264", "-preset", args.preset,
            "-crf", str(args.crf), "-pix_fmt", "yuv420p",
        ]
        if args.audio:
            cmd += [
                "-i", str(args.audio), "-map", f"{len(images)}:a:0",
                "-c:a", "aac", "-b:a", "192k", "-shortest",
            ]
        cmd.append(str(args.output))
        run(cmd)
    print(f"已生成: {args.output}")


def cmd_merge_av(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    cmd = [ffmpeg, "-y"]
    if args.loop_audio:
        cmd += ["-stream_loop", "-1"]
    cmd += [
        "-i", str(args.video),
        "-i", str(args.audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", args.bitrate,
    ]
    if args.shortest:
        cmd.append("-shortest")
    cmd.append(str(args.output))
    run(cmd)
    print(f"已生成: {args.output}")


def cmd_burn_subs(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    vf = f"subtitles='{escape_subtitle_path(args.subtitle)}'"
    if args.style:
        vf += f":force_style='{args.style}'"
    cmd = [
        ffmpeg, "-y", "-i", str(args.video),
        "-vf", vf,
        "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
        "-pix_fmt", "yuv420p", "-c:a", "copy",
        str(args.output),
    ]
    run(cmd)
    print(f"已生成: {args.output}")


def cmd_extract_audio(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    codec, ext = AUDIO_CODECS[args.format]
    output = Path(args.output)
    if not output.suffix:
        output = output.with_suffix(f".{ext}")
    cmd = [
        ffmpeg, "-y", "-i", str(args.video), "-vn",
        "-c:a", codec, "-b:a", args.bitrate, str(output),
    ]
    run(cmd)
    print(f"已生成: {output}")


def cmd_trim(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    duration = args.duration
    if args.end and args.start:
        try:

            def to_seconds(value: str) -> float:
                parts = value.split(":")
                if len(parts) == 3:
                    return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
                if len(parts) == 2:
                    return int(parts[0]) * 60 + float(parts[1])
                return float(value)

            duration = str(to_seconds(args.end) - to_seconds(args.start))
        except ValueError as exc:
            raise RuntimeError(f"无法解析 --end/--start: {exc}") from exc
    cmd = [ffmpeg, "-y"]
    if args.start:
        cmd += ["-ss", str(args.start)]
    cmd += ["-i", str(args.input)]
    if duration:
        cmd += ["-t", str(duration)]
    if args.copy:
        cmd += ["-c", "copy"]
    else:
        cmd += [
            "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        ]
    cmd.append(str(args.output))
    run(cmd)
    print(f"已生成: {args.output}")


def cmd_resize(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    if args.width and args.height:
        width, height = even(args.width), even(args.height)
        if args.fit == "cover":
            vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
        elif args.fit == "contain":
            vf = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
        else:
            vf = f"scale={width}:{height}"
    elif args.width:
        vf = f"scale={even(args.width)}:-2"
    elif args.height:
        vf = f"scale=-2:{even(args.height)}"
    else:
        raise RuntimeError("至少指定 --width 或 --height")
    vf += ",setsar=1"
    cmd = [
        ffmpeg, "-y", "-i", str(args.input), "-vf", vf,
        "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
        "-pix_fmt", "yuv420p", "-c:a", "copy", str(args.output),
    ]
    run(cmd)
    print(f"已生成: {args.output}")


def cmd_concat(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    paths = [Path(item) for item in args.inputs]
    list_file = write_temp_list(concat_list(paths))
    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(list_file)]
    if args.reencode:
        cmd += [
            "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        ]
    else:
        cmd += ["-c", "copy"]
    cmd.append(str(args.output))
    run(cmd)
    print(f"已生成: {args.output}")


def cmd_compress(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    cmd = [
        ffmpeg, "-y", "-i", str(args.input),
        "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
        "-pix_fmt", "yuv420p",
    ]
    if args.scale:
        cmd += ["-vf", f"scale={args.scale}"]
    cmd += ["-c:a", "aac", "-b:a", args.bitrate, str(args.output)]
    run(cmd)
    print(f"已生成: {args.output}")


def cmd_gif(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    cmd = [ffmpeg, "-y"]
    if args.start:
        cmd += ["-ss", str(args.start)]
    if args.duration:
        cmd += ["-t", str(args.duration)]
    width = even(args.width)
    filter_complex = (
        f"fps={args.fps},scale={width}:-1:flags=lanczos,split[a][b];"
        f"[a]palettegen[p];[b][p]paletteuse"
    )
    cmd += ["-i", str(args.input), "-filter_complex", filter_complex, "-an", "-loop", "0", str(args.output)]
    run(cmd)
    print(f"已生成: {args.output}")


def cmd_thumbnail(args: argparse.Namespace) -> None:
    ffmpeg = resolve_bin("ffmpeg")
    vf = f"scale={even(args.width)}:-2" if args.width else "scale=iw:-2"
    cmd = [
        ffmpeg, "-y", "-ss", str(args.time), "-i", str(args.input),
        "-frames:v", "1", "-vf", vf, "-update", "1", str(args.output),
    ]
    run(cmd)
    print(f"已生成: {args.output}")


# ---------------------------------------------------------------- parser


def quality_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--crf", type=int, default=23, help="H.264 质量，18 高质 28 高压缩，默认 23")
    parser.add_argument("--preset", default="medium", help="编码预设，默认 medium")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ffmpeg 常用媒体任务封装")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="检查 ffmpeg/ffprobe 是否可用").set_defaults(func=cmd_check)

    p = sub.add_parser("probe", help="探测媒体信息")
    p.add_argument("input")
    p.add_argument("--json", action="store_true", help="输出原始 JSON")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("images-to-video", help="图片序列转视频")
    p.add_argument("--images", nargs="+", required=True, help="图片路径或通配符，如 img/*.png")
    p.add_argument("--output", required=True)
    p.add_argument("--duration", type=float, default=3.0, help="每张图片秒数，默认 3")
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--audio", help="背景音乐文件")
    p.add_argument("--ken-burns", action="store_true", help="缓慢推近效果")
    quality_args(p)
    p.set_defaults(func=cmd_images_to_video)

    p = sub.add_parser("merge-av", help="音视频合成")
    p.add_argument("--video", required=True)
    p.add_argument("--audio", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--bitrate", default="192k")
    p.add_argument("--loop-audio", action="store_true")
    p.add_argument("--shortest", action="store_true")
    p.set_defaults(func=cmd_merge_av)

    p = sub.add_parser("burn-subs", help="烧录字幕")
    p.add_argument("--video", required=True)
    p.add_argument("--subtitle", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--style", help="force_style 字符串")
    quality_args(p)
    p.set_defaults(func=cmd_burn_subs)

    p = sub.add_parser("extract-audio", help="提取音频")
    p.add_argument("--video", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--format", choices=list(AUDIO_CODECS), default="mp3")
    p.add_argument("--bitrate", default="192k")
    p.set_defaults(func=cmd_extract_audio)

    p = sub.add_parser("trim", help="裁剪片段")
    p.add_argument("--input", required=True)
    p.add_argument("--start", help="起始时间，如 00:00:10")
    p.add_argument("--duration", help="持续秒数")
    p.add_argument("--end", help="结束时间")
    p.add_argument("--output", required=True)
    p.add_argument("--copy", action="store_true", help="流复制，速度快但不精确")
    quality_args(p)
    p.set_defaults(func=cmd_trim)

    p = sub.add_parser("resize", help="缩放视频")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--fit", choices=["cover", "contain", "stretch"], default="contain")
    quality_args(p)
    p.set_defaults(func=cmd_resize)

    p = sub.add_parser("concat", help="拼接视频")
    p.add_argument("--inputs", nargs="+", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--reencode", action="store_true", help="编码不一致时强制重编码")
    quality_args(p)
    p.set_defaults(func=cmd_concat)

    p = sub.add_parser("compress", help="压缩视频")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--scale", help="缩放，如 1280:-2")
    p.add_argument("--bitrate", default="128k")
    quality_args(p)
    p.set_defaults(func=cmd_compress)

    p = sub.add_parser("gif", help="视频转 GIF")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--fps", type=int, default=12)
    p.add_argument("--width", type=int, default=480)
    p.add_argument("--start")
    p.add_argument("--duration", type=float)
    p.set_defaults(func=cmd_gif)

    p = sub.add_parser("thumbnail", help="提取缩略图")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--time", default="00:00:03")
    p.add_argument("--width", type=int, default=480)
    p.set_defaults(func=cmd_thumbnail)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        args.func(args)
        return 0
    except (RuntimeError, KeyError, json.JSONDecodeError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
