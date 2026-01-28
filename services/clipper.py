"""视频剪辑服务"""

import asyncio
import tempfile
import shutil
from pathlib import Path


async def clip_video(input_path: Path, output_path: Path, start_time: float, end_time: float):
    """
    剪辑视频片段

    Args:
        input_path: 输入视频路径
        output_path: 输出视频路径
        start_time: 开始时间（秒）
        end_time: 结束时间（秒）
    """
    duration = end_time - start_time

    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y",
        "-ss", str(start_time),
        "-i", str(input_path),
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "aac",
        str(output_path)
    ]

    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    await process.communicate()


async def burn_subtitles(
    video_path: Path,
    subtitle_path: Path,
    output_path: Path,
    time_offset: float = 0,
    bilingual: bool = False
):
    """
    烧录字幕到视频

    Args:
        video_path: 视频路径
        subtitle_path: 字幕路径
        output_path: 输出路径
        time_offset: 时间偏移（用于剪辑片段）
        bilingual: 是否双语字幕
    """
    # 使用临时目录避免路径空格问题
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_video = Path(tmpdir) / "input.mp4"
        tmp_subtitle = Path(tmpdir) / "subtitle.srt"
        tmp_output = Path(tmpdir) / "output.mp4"

        shutil.copy(video_path, tmp_video)

        # 如果有时间偏移，需要调整字幕时间
        if time_offset > 0:
            adjust_subtitle_timing(subtitle_path, tmp_subtitle, -time_offset * 1000)
        else:
            shutil.copy(subtitle_path, tmp_subtitle)

        # 字幕样式 - 笔记本风格，小字体
        style = "FontSize=12,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=1,MarginV=15"

        cmd = [
            "/opt/homebrew/bin/ffmpeg", "-y",
            "-i", str(tmp_video),
            "-vf", f"subtitles={tmp_subtitle}:force_style='{style}'",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "23",
            "-c:a", "copy",
            str(tmp_output)
        ]

        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        await process.communicate()

        shutil.copy(tmp_output, output_path)


def adjust_subtitle_timing(input_path: Path, output_path: Path, offset_ms: int):
    """调整字幕时间轴"""
    from services.subtitle_parser import parse_srt, ms_to_srt_time

    subtitles = parse_srt(input_path)

    with open(output_path, 'w', encoding='utf-8') as f:
        new_index = 1
        for sub in subtitles:
            new_start = sub["start_ms"] + offset_ms
            new_end = sub["end_ms"] + offset_ms

            if new_end <= 0:
                continue
            if new_start < 0:
                new_start = 0

            f.write(f"{new_index}\n")
            f.write(f"{ms_to_srt_time(new_start)} --> {ms_to_srt_time(new_end)}\n")
            f.write(f"{sub.get('translated') or sub.get('text', '')}\n\n")
            new_index += 1
