"""翻译服务"""

import asyncio
import httpx
from typing import List, Dict


async def translate_subtitles(subtitles: List[Dict]) -> List[Dict]:
    """
    使用免费 Google Translate 翻译字幕

    Args:
        subtitles: 字幕列表

    Returns:
        带翻译的字幕列表
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        for sub in subtitles:
            text = sub["text"]
            if not text.strip():
                sub["translated"] = ""
                continue

            try:
                # 使用 Google Translate 免费 API
                url = "https://translate.googleapis.com/translate_a/single"
                params = {
                    "client": "gtx",
                    "sl": "en",
                    "tl": "zh-CN",
                    "dt": "t",
                    "q": text
                }

                response = await client.get(url, params=params)
                if response.status_code == 200:
                    result = response.json()
                    translated = "".join([item[0] for item in result[0] if item[0]])
                    sub["translated"] = translated
                else:
                    sub["translated"] = text

                # 避免请求过快
                await asyncio.sleep(0.1)

            except Exception as e:
                sub["translated"] = text

    return subtitles


async def translate_with_ai(subtitles: List[Dict], api_key: str) -> List[Dict]:
    """
    使用 Claude API 翻译字幕（更高质量）

    Args:
        subtitles: 字幕列表
        api_key: Anthropic API key

    Returns:
        带翻译的字幕列表
    """
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)

        # 批量翻译
        texts = [sub["text"] for sub in subtitles]
        texts_str = "\n---\n".join([f"{i+1}. {t}" for i, t in enumerate(texts)])

        prompt = f"""请将以下英文字幕翻译成中文。要求：
1. 翻译要自然流畅，适合视频字幕
2. 保持口语化风格
3. 每条字幕单独翻译，用 "---" 分隔
4. 只输出翻译结果，不要编号

字幕内容：
{texts_str}"""

        message = client.messages.create(
            model="claude-3-haiku-20240307",
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}]
        )

        # 解析结果
        result_text = message.content[0].text
        translations = [t.strip() for t in result_text.split("---")]

        for i, sub in enumerate(subtitles):
            if i < len(translations):
                sub["translated"] = translations[i]
            else:
                sub["translated"] = sub["text"]

    except Exception as e:
        # 失败时回退到免费翻译
        return await translate_subtitles(subtitles)

    return subtitles
