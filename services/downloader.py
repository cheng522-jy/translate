"""视频下载服务"""

import asyncio
import subprocess
import json
from pathlib import Path


async def download_video(url: str, output_dir: Path, progress_callback=None) -> dict:
    """
    下载 YouTube 视频和字幕

    Returns:
        dict: {video_file, subtitle_file, duration, subtitles}
    """
    output_dir.mkdir(exist_ok=True)

    # 获取视频信息
    info_cmd = ["yt-dlp", "--dump-json", url]
    process = await asyncio.create_subprocess_exec(
        *info_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    stdout, _ = await process.communicate()
    info = json.loads(stdout.decode())

    video_id = info.get("id", "video")
    duration = info.get("duration", 0)

    if progress_callback:
        await progress_callback("获取视频信息...", 15)

    # 下载视频 (最高 1080p)
    video_output = output_dir / f"{video_id}.mp4"
    download_cmd = [
        "yt-dlp",
        "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "--merge-output-format", "mp4",
        "-o", str(video_output),
        url
    ]

    if progress_callback:
        await progress_callback("下载视频中...", 30)

    process = await asyncio.create_subprocess_exec(
        *download_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    await process.communicate()

    if progress_callback:
        await progress_callback("下载字幕中...", 70)

    # 下载字幕
    subtitle_output = output_dir / f"{video_id}"
    subtitle_cmd = [
        "yt-dlp",
        "--skip-download",
        "--write-sub",
        "--write-auto-sub",
        "--sub-lang", "en",
        "--convert-subs", "srt",
        "-o", str(subtitle_output),
        url
    ]

    process = await asyncio.create_subprocess_exec(
        *subtitle_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    await process.communicate()

    # 查找下载的字幕文件
    subtitle_file = None
    subtitles = []

    for ext in [".en.srt", ".srt"]:
        possible_file = output_dir / f"{video_id}{ext}"
        if possible_file.exists():
            subtitle_file = possible_file.name
            from services.subtitle_parser import parse_srt
            subtitles = parse_srt(possible_file)
            break

    if progress_callback:
        await progress_callback("完成!", 100)

    return {
        "video_file": video_output.name,
        "subtitle_file": subtitle_file,
        "duration": duration,
        "subtitles": subtitles
    }
