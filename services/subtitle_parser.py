"""字幕解析服务"""

import re
from pathlib import Path
from typing import List, Dict


def time_to_ms(time_str: str) -> int:
    """SRT 时间格式转毫秒"""
    time_str = time_str.replace(',', '.').strip()
    parts = time_str.split(':')
    hours = int(parts[0])
    minutes = int(parts[1])
    seconds = float(parts[2])
    return int((hours * 3600 + minutes * 60 + seconds) * 1000)


def ms_to_srt_time(ms: int) -> str:
    """毫秒转 SRT 时间格式"""
    hours = ms // 3600000
    minutes = (ms % 3600000) // 60000
    seconds = (ms % 60000) // 1000
    millis = ms % 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def parse_srt(srt_path: Path) -> List[Dict]:
    """解析 SRT 字幕文件"""
    with open(srt_path, 'r', encoding='utf-8') as f:
        content = f.read()

    pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.+?)(?=\n\n|\Z)'
    matches = re.findall(pattern, content, re.DOTALL)

    subtitles = []
    for match in matches:
        subtitles.append({
            "index": int(match[0]),
            "start_ms": time_to_ms(match[1]),
            "end_ms": time_to_ms(match[2]),
            "start_time": match[1],
            "end_time": match[2],
            "text": match[3].strip().replace('\n', ' '),
            "translated": ""
        })

    return subtitles


def parse_vtt(vtt_path: Path) -> List[Dict]:
    """解析 VTT 字幕文件"""
    with open(vtt_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # 移除 VTT 头部
    content = re.sub(r'^WEBVTT\n.*?\n\n', '', content, flags=re.DOTALL)

    pattern = r'(\d{2}:\d{2}:\d{2}\.\d{3}) --> (\d{2}:\d{2}:\d{2}\.\d{3}).*?\n(.+?)(?=\n\n|\Z)'
    matches = re.findall(pattern, content, re.DOTALL)

    subtitles = []
    for i, match in enumerate(matches, 1):
        start_time = match[0].replace('.', ',')
        end_time = match[1].replace('.', ',')
        subtitles.append({
            "index": i,
            "start_ms": time_to_ms(start_time),
            "end_ms": time_to_ms(end_time),
            "start_time": start_time,
            "end_time": end_time,
            "text": re.sub(r'<[^>]+>', '', match[2].strip().replace('\n', ' ')),
            "translated": ""
        })

    return subtitles


def save_srt(subtitles: List[Dict], output_path: Path):
    """保存为 SRT 格式"""
    with open(output_path, 'w', encoding='utf-8') as f:
        for i, sub in enumerate(subtitles, 1):
            start = sub.get("start_time") or ms_to_srt_time(sub["start_ms"])
            end = sub.get("end_time") or ms_to_srt_time(sub["end_ms"])
            text = sub.get("translated") or sub.get("text", "")

            f.write(f"{i}\n")
            f.write(f"{start} --> {end}\n")
            f.write(f"{text}\n\n")


def save_bilingual_srt(subtitles: List[Dict], output_path: Path):
    """保存为双语 SRT 格式"""
    with open(output_path, 'w', encoding='utf-8') as f:
        for i, sub in enumerate(subtitles, 1):
            start = sub.get("start_time") or ms_to_srt_time(sub["start_ms"])
            end = sub.get("end_time") or ms_to_srt_time(sub["end_ms"])
            original = sub.get("text", "")
            translated = sub.get("translated", "")

            f.write(f"{i}\n")
            f.write(f"{start} --> {end}\n")
            f.write(f"{original}\n{translated}\n\n")
