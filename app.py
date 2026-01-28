"""视频字幕翻译工具 - 主应用"""

import os
import json
import asyncio
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
from fastapi.responses import FileResponse

from services.downloader import download_video
from services.translator import translate_subtitles, translate_with_ai
from services.clipper import clip_video, burn_subtitles
from services.subtitle_parser import parse_srt, parse_vtt, save_srt

app = FastAPI(title="视频字幕翻译工具")

# 配置路径
BASE_DIR = Path(__file__).parent
UPLOAD_DIR = BASE_DIR / "uploads"
PROJECT_DIR = BASE_DIR / "projects"
STATIC_DIR = BASE_DIR / "static"

UPLOAD_DIR.mkdir(exist_ok=True)
PROJECT_DIR.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/projects", StaticFiles(directory=PROJECT_DIR), name="projects")

templates = Jinja2Templates(directory=BASE_DIR / "templates")

# WebSocket 连接管理
class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket, client_id: str):
        await websocket.accept()
        self.active_connections[client_id] = websocket

    def disconnect(self, client_id: str):
        self.active_connections.pop(client_id, None)

    async def send_progress(self, client_id: str, data: dict):
        if client_id in self.active_connections:
            await self.active_connections[client_id].send_json(data)

manager = ConnectionManager()


@app.get("/")
async def index(request: Request):
    """主页面"""
    return templates.TemplateResponse("index.html", {"request": request})


@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    """WebSocket 连接"""
    await manager.connect(websocket, client_id)
    try:
        while True:
            data = await websocket.receive_text()
            # 保持连接活跃
    except WebSocketDisconnect:
        manager.disconnect(client_id)


@app.post("/api/process-url")
async def process_url(url: str = Form(...), client_id: str = Form(...)):
    """处理 YouTube URL"""
    try:
        project_id = str(uuid.uuid4())[:8]
        project_path = PROJECT_DIR / project_id
        project_path.mkdir(exist_ok=True)

        # 发送进度
        await manager.send_progress(client_id, {
            "type": "progress",
            "stage": "download",
            "message": "正在下载视频...",
            "percent": 10
        })

        # 下载视频
        result = await download_video(url, project_path,
            progress_callback=lambda msg, pct: asyncio.create_task(
                manager.send_progress(client_id, {"type": "progress", "stage": "download", "message": msg, "percent": pct})
            ))

        await manager.send_progress(client_id, {
            "type": "complete",
            "stage": "download",
            "project_id": project_id,
            "video_path": f"/projects/{project_id}/{result['video_file']}",
            "subtitle_path": f"/projects/{project_id}/{result['subtitle_file']}" if result.get('subtitle_file') else None,
            "subtitles": result.get('subtitles', []),
            "duration": result.get('duration', 0)
        })

        return {"success": True, "project_id": project_id}

    except Exception as e:
        await manager.send_progress(client_id, {
            "type": "error",
            "message": str(e)
        })
        return {"success": False, "error": str(e)}


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...), client_id: str = Form(...)):
    """上传本地视频"""
    try:
        project_id = str(uuid.uuid4())[:8]
        project_path = PROJECT_DIR / project_id
        project_path.mkdir(exist_ok=True)

        # 保存视频文件
        video_path = project_path / file.filename
        with open(video_path, "wb") as f:
            content = await file.read()
            f.write(content)

        await manager.send_progress(client_id, {
            "type": "complete",
            "stage": "upload",
            "project_id": project_id,
            "video_path": f"/projects/{project_id}/{file.filename}",
            "subtitle_path": None,
            "subtitles": []
        })

        return {"success": True, "project_id": project_id}

    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/api/translate")
async def translate(
    project_id: str = Form(...),
    client_id: str = Form(...),
    use_ai: bool = Form(False),
    api_key: Optional[str] = Form(None)
):
    """翻译字幕"""
    try:
        project_path = PROJECT_DIR / project_id

        # 查找字幕文件
        srt_files = list(project_path.glob("*.srt"))
        vtt_files = list(project_path.glob("*.vtt"))

        if srt_files:
            subtitles = parse_srt(srt_files[0])
        elif vtt_files:
            subtitles = parse_vtt(vtt_files[0])
        else:
            raise HTTPException(400, "未找到字幕文件")

        total = len(subtitles)
        translated = []

        await manager.send_progress(client_id, {
            "type": "progress",
            "stage": "translate",
            "message": "开始翻译...",
            "percent": 0
        })

        # 分批翻译
        batch_size = 10
        for i in range(0, total, batch_size):
            batch = subtitles[i:i+batch_size]

            if use_ai and api_key:
                batch_translated = await translate_with_ai(batch, api_key)
            else:
                batch_translated = await translate_subtitles(batch)

            translated.extend(batch_translated)

            percent = min(95, int((i + len(batch)) / total * 100))
            await manager.send_progress(client_id, {
                "type": "subtitle_update",
                "subtitles": batch_translated,
                "start_index": i,
                "percent": percent
            })

        # 保存翻译后的字幕
        output_path = project_path / "translated_zh.srt"
        save_srt(translated, output_path)

        await manager.send_progress(client_id, {
            "type": "complete",
            "stage": "translate",
            "subtitle_path": f"/projects/{project_id}/translated_zh.srt",
            "subtitles": translated,
            "percent": 100
        })

        return {"success": True}

    except Exception as e:
        await manager.send_progress(client_id, {
            "type": "error",
            "message": str(e)
        })
        return {"success": False, "error": str(e)}


@app.post("/api/analyze-chapters")
async def analyze_chapters(
    project_id: str = Form(...),
    client_id: str = Form(...),
    api_key: Optional[str] = Form(None)
):
    """AI 分析生成章节"""
    try:
        project_path = PROJECT_DIR / project_id

        # 读取字幕
        srt_files = list(project_path.glob("*.srt"))
        if not srt_files:
            raise HTTPException(400, "未找到字幕文件")

        subtitles = parse_srt(srt_files[0])

        await manager.send_progress(client_id, {
            "type": "progress",
            "stage": "chapters",
            "message": "AI 正在分析内容...",
            "percent": 30
        })

        # 使用 AI 分析章节
        from services.chapter_analyzer import analyze_chapters as do_analyze
        chapters = await do_analyze(subtitles, api_key)

        await manager.send_progress(client_id, {
            "type": "complete",
            "stage": "chapters",
            "chapters": chapters,
            "percent": 100
        })

        return {"success": True, "chapters": chapters}

    except Exception as e:
        await manager.send_progress(client_id, {
            "type": "error",
            "message": str(e)
        })
        return {"success": False, "error": str(e)}


@app.post("/api/export")
async def export_clip(
    project_id: str = Form(...),
    client_id: str = Form(...),
    start_time: float = Form(...),
    end_time: float = Form(...),
    burn_subtitle: bool = Form(True),
    bilingual: bool = Form(False),
    add_dubbing: bool = Form(False)
):
    """导出剪辑片段"""
    try:
        project_path = PROJECT_DIR / project_id
        video_files = list(project_path.glob("*.mp4"))
        if not video_files:
            raise HTTPException(400, "未找到视频文件")

        video_path = video_files[0]
        output_name = f"clip_{int(start_time)}_{int(end_time)}.mp4"
        output_path = project_path / output_name

        await manager.send_progress(client_id, {
            "type": "progress",
            "stage": "export",
            "message": "正在剪辑视频...",
            "percent": 20
        })

        # 剪辑视频
        temp_clip = project_path / "temp_clip.mp4"
        await clip_video(video_path, temp_clip, start_time, end_time)

        await manager.send_progress(client_id, {
            "type": "progress",
            "stage": "export",
            "message": "正在处理字幕...",
            "percent": 50
        })

        # 烧录字幕
        if burn_subtitle:
            subtitle_file = project_path / "translated_zh.srt"
            if subtitle_file.exists():
                await burn_subtitles(temp_clip, subtitle_file, output_path, start_time, bilingual)
                temp_clip.unlink()
            else:
                temp_clip.rename(output_path)
        else:
            temp_clip.rename(output_path)

        await manager.send_progress(client_id, {
            "type": "complete",
            "stage": "export",
            "download_url": f"/projects/{project_id}/{output_name}",
            "percent": 100
        })

        return {"success": True, "download_url": f"/projects/{project_id}/{output_name}"}

    except Exception as e:
        await manager.send_progress(client_id, {
            "type": "error",
            "message": str(e)
        })
        return {"success": False, "error": str(e)}


@app.get("/api/download/{project_id}/{filename}")
async def download_file(project_id: str, filename: str):
    """下载文件"""
    file_path = PROJECT_DIR / project_id / filename
    if not file_path.exists():
        raise HTTPException(404, "文件不存在")
    return FileResponse(file_path, filename=filename)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8088)
