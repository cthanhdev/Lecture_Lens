"""Thin static HTTP server for LectureLens TEST Studio UI (port 8088)."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
import uvicorn

BASE_DIR = Path(__file__).resolve().parent
INDEX_PATH = BASE_DIR / "templates" / "index.html"
SAMPLE_AUDIO_PATH = BASE_DIR / "fixtures" / "sample_lecture_vi.wav"

app = FastAPI(title="LectureLens Thin Test UI")


@app.get("/", response_class=HTMLResponse)
async def serve_index() -> HTMLResponse:
    if not INDEX_PATH.exists():
        raise HTTPException(status_code=404, detail="index.html not found")
    return HTMLResponse(content=INDEX_PATH.read_text(encoding="utf-8"))


@app.get("/sample-audio")
async def serve_sample_audio() -> FileResponse:
    if not SAMPLE_AUDIO_PATH.exists():
        raise HTTPException(status_code=404, detail="Sample audio not found")
    return FileResponse(
        path=str(SAMPLE_AUDIO_PATH),
        media_type="audio/wav",
        filename="sample_lecture_vi.wav",
    )


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8088)
