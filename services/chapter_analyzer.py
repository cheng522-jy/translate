"""章节分析服务"""

import json
from typing import List, Dict, Optional


async def analyze_chapters(subtitles: List[Dict], api_key: Optional[str] = None) -> List[Dict]:
    """
    使用 AI 分析字幕内容生成章节

    Args:
        subtitles: 字幕列表
        api_key: Anthropic API key (可选)

    Returns:
        章节列表
    """
    if not subtitles:
        return []

    # 如果没有 API key，使用简单的时间分割
    if not api_key:
        return simple_chapter_split(subtitles)

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)

        # 准备字幕文本
        subtitle_text = "\n".join([
            f"[{sub['start_time']}] {sub['text']}"
            for sub in subtitles[:200]  # 限制长度
        ])

        prompt = f"""分析以下视频字幕，生成2-5分钟粒度的章节。

要求：
1. 每个章节2-5分钟
2. 在主题转换点切分
3. 返回 JSON 格式

字幕：
{subtitle_text}

返回格式：
[{{"title": "章节标题", "start_time": "00:00:00", "end_time": "00:02:30", "summary": "简短描述"}}]"""

        message = client.messages.create(
            model="claude-3-haiku-20240307",
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}]
        )

        result = message.content[0].text
        # 提取 JSON
        import re
        json_match = re.search(r'\[.*\]', result, re.DOTALL)
        if json_match:
            chapters = json.loads(json_match.group())
            return chapters

    except Exception as e:
        pass

    return simple_chapter_split(subtitles)


def simple_chapter_split(subtitles: List[Dict], interval_ms: int = 180000) -> List[Dict]:
    """简单按时间间隔分割章节（3分钟）"""
    if not subtitles:
        return []

    chapters = []
    total_duration = subtitles[-1]["end_ms"]

    chapter_num = 1
    current_start = 0

    while current_start < total_duration:
        current_end = min(current_start + interval_ms, total_duration)

        # 找到这个时间段的字幕
        segment_subs = [
            s for s in subtitles
            if s["start_ms"] >= current_start and s["start_ms"] < current_end
        ]

        # 生成标题
        if segment_subs:
            title = segment_subs[0]["text"][:30] + "..."
        else:
            title = f"章节 {chapter_num}"

        chapters.append({
            "title": title,
            "start_ms": current_start,
            "end_ms": current_end,
            "start_time": ms_to_time(current_start),
            "end_time": ms_to_time(current_end),
            "summary": ""
        })

        current_start = current_end
        chapter_num += 1

    return chapters


def ms_to_time(ms: int) -> str:
    """毫秒转时间字符串"""
    hours = ms // 3600000
    minutes = (ms % 3600000) // 60000
    seconds = (ms % 60000) // 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
