"""API của Studio lồng tiếng (``web/studio.html``): giọng đọc, tải file, xem trước, xuất video, đọc nhanh, clone giọng.

Chép từ ClipForge ``studio/api/studio.py`` commit 545be41; đổi tiền tố ``/api/…`` → ``/api/studio/…`` và thêm
``/api/studio/project/{id}`` (mở phụ đề của dự án video AI trong Studio).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from omnicast import config
from omnicast.content import video_plan
from omnicast.files import upload_path, url_for
from omnicast.jobs import gpu_lock
from omnicast.media import dub
from omnicast.media import tts as core

router = APIRouter(prefix="/api/studio", tags=["Studio"])


class CueIn(BaseModel):
    start: float
    end: float
    text: str


class BgmClip(BaseModel):
    file: str               # file id trong uploads
    start: float            # vị trí trên timeline (giây)
    src_in: float = 0.0     # lấy từ giây thứ mấy của file nhạc
    dur: float
    volume: float = 1.0
    fade_in: float = 0.0
    fade_out: float = 0.0


class Segment(BaseModel):
    start: float            # giây trong file video gốc
    end: float


class DubReq(BaseModel):
    cues: list[CueIn]
    voice: str | None = None
    temperature: float = 0.8
    max_speed: float = 1.4
    watermark: bool = True
    video: str | None = None
    force: list[int] = []                   # chỉ số câu cần sinh lại
    original_volume: float = 0.0            # các trường dưới chỉ dùng khi xuất
    bgm: str | None = None
    bgm_volume: float = 0.15
    burn_subs: bool = False
    background: str | None = None        # nền gốc đã tách giọng
    background_volume: float = 1.0
    cover: dict[str, Any] | None = None  # vùng che sub gốc {x, y, w, h, mode}
    bgm_clips: list[BgmClip] = []
    segments: list[Segment] = []         # các đoạn video giữ lại khi cắt trên timeline (rỗng = nguyên video)


class TtsReq(BaseModel):
    text: str
    voice: str | None = None
    speed: float = 1.0
    temperature: float = 0.8
    fmt: str = "mp3"
    watermark: bool = True


class SubsReq(BaseModel):
    text: str


@router.get("/voices")
def voices():
    tts = core.get_tts()
    return {"default": tts._default_voice,
            "voices": [{"id": n, "label": label, "custom": "(clone)" in label} for label, n in core.list_voices()]}


@router.get("/voice_sample/{name}")
def voice_sample(name: str):
    path = config.samples() / f"{hashlib.md5((config.TTS_ENGINE + name).encode()).hexdigest()}.mp3"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with gpu_lock:
            wav = core.synthesize(f"Xin chào, mình là {name}. Rất vui được đọc cho video của bạn.", voice=name)
        core.save_audio(wav, path, core.get_tts().sample_rate)
    return FileResponse(path)


@router.delete("/voices/{name}")
def delete_voice(name: str):
    core.delete_voice(name)
    return {"ok": True}


@router.post("/upload")
async def upload(file: UploadFile = File(...)):
    name = core._safe_name(Path(file.filename or "file").stem)[:40]
    ext = Path(file.filename or "").suffix.lower()[:6]
    fid = f"{uuid.uuid4().hex[:8]}_{name}{ext}"
    config.uploads().mkdir(parents=True, exist_ok=True)
    path = config.uploads() / fid
    path.write_bytes(await file.read())
    info: dict = {"id": fid, "name": file.filename, "url": url_for(path)}
    if ext in (".srt", ".vtt"):
        cues = dub.parse_subtitles(path.read_text(encoding="utf-8", errors="replace"))
        info["cues"] = [{"start": c.start, "end": c.end, "text": c.text} for c in cues]
    else:
        try:
            info.update(dub.probe(str(path)))
        except Exception:   # noqa: BLE001 — file không phải video/âm thanh: vẫn trả về mã file
            pass
    return info


@router.post("/parse_subs")
def parse_subs(req: SubsReq):
    cues = dub.parse_subtitles(req.text)
    if not cues:
        raise HTTPException(400, "Không đọc được câu nào (cần định dạng SRT hoặc VTT).")
    return {"cues": [{"start": c.start, "end": c.end, "text": c.text} for c in cues]}


@router.get("/project/{project_id}")
def project(project_id: str):
    """Phụ đề + metadata của dự án video AI (Studio mở bằng ``studio.html?project=<id>``)."""
    data = video_plan.load(video_plan.project_dir(project_id))
    video = video_plan.project_dir(project_id) / "main.mp4"
    data["video_url"] = url_for(video) if video.is_file() else ""
    return data


def _cues(req: DubReq) -> list[dub.Cue]:
    cues = [dub.Cue(i + 1, c.start, c.end, c.text.strip()) for i, c in enumerate(req.cues) if c.text.strip()]
    if not cues:
        raise HTTPException(400, "Chưa có câu thoại nào.")
    return sorted(cues, key=lambda c: c.start)


def _segments(req: DubReq, info: dict | None) -> list[tuple[float, float]]:
    if not req.segments:
        return []
    if not info:
        raise HTTPException(400, "Chưa có video để cắt.")
    out = [(s.start, s.end) for s in req.segments]
    if len(out) > 200 or any(a < 0 or b - a < 0.1 or b > info["duration"] + 0.05 for a, b in out):
        raise HTTPException(400, "Đoạn video cắt không hợp lệ.")
    return out


def _build(req: DubReq):
    video = upload_path(req.video)
    info = dub.probe(str(video)) if video else None
    segments = _segments(req, info)
    if segments:                         # track giọng dài bằng video sau khi cắt
        info = {**info, "duration": sum(b - a for a, b in segments)}
    with gpu_lock:
        track, sr, report = dub.build_dub_track(
            _cues(req), voice=req.voice, max_speed=req.max_speed, temperature=req.temperature,
            total_duration=info["duration"] if info else None, watermark=req.watermark, force=set(req.force))
    return track, sr, report, video, info, segments


@router.post("/preview")
def preview(req: DubReq):
    import soundfile as sf
    track, sr, report, *_ = _build(req)
    config.previews().mkdir(parents=True, exist_ok=True)
    path = config.previews() / f"preview_{int(time.time() * 1000)}.wav"
    for old in sorted(config.previews().glob("preview_*.wav"))[:-5]:
        old.unlink(missing_ok=True)
    sf.write(str(path), track, sr)
    return {"audio": url_for(path), "report": report, "duration": len(track) / sr}


@router.post("/export")
def export(req: DubReq):
    import soundfile as sf
    track, sr, report, video, info, segments = _build(req)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    stem = Path(req.video).stem.split("_", 1)[-1] if req.video else "dub"
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    voice_wav = config.OUTPUT_DIR / f"{stem}_{stamp}_voice.wav"
    sf.write(str(voice_wav), track, sr)
    voice_wav.with_suffix(".json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    result: dict = {"audio": url_for(voice_wav), "video": None, "report": report}
    if video:
        out = config.OUTPUT_DIR / f"{stem}_{stamp}.mp4"
        srt = dub.write_srt(_cues(req), config.WORKSPACE / f"burn_{stamp}.srt") if req.burn_subs else None
        cut = config.WORKSPACE / f"cut_{stamp}_{uuid.uuid4().hex[:6]}.mp4" if segments else None
        try:
            if cut:
                dub.cut_video(str(video), segments, str(cut), has_audio=info["has_audio"])
                video = cut
            dub.mux_video(str(video), str(voice_wav), str(out), original_volume=req.original_volume,
                          bgm=str(upload_path(req.bgm)) if req.bgm else None, bgm_volume=req.bgm_volume,
                          burn_subs=str(srt) if srt else None, has_audio=info["has_audio"], duration=info["duration"],
                          background=str(upload_path(req.background)) if req.background else None,
                          background_volume=req.background_volume, cover=req.cover,
                          bgm_clips=[{**c.model_dump(), "path": str(upload_path(c.file))} for c in req.bgm_clips])
        finally:
            if srt:
                srt.unlink(missing_ok=True)
            if cut:
                cut.unlink(missing_ok=True)
        result["video"] = url_for(out)
        result["video_ref"] = "output:" + out.name
    return result


@router.post("/tts")
def tts(req: TtsReq):
    segments = core.split_segments(req.text)
    if not segments:
        raise HTTPException(400, "Bạn chưa nhập văn bản.")
    sr = core.get_tts().sample_rate
    with gpu_lock:
        wavs = [core.synthesize(s, voice=req.voice, temperature=req.temperature, watermark=req.watermark)
                for s in segments]
    full = core.concat(wavs, sr)
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = config.OUTPUT_DIR / f"tts_{time.strftime('%Y%m%d_%H%M%S')}.{'wav' if req.fmt == 'wav' else 'mp3'}"
    core.save_audio(full, out, sr, req.speed)
    return {"audio": url_for(out), "duration": len(full) / sr / req.speed}


@router.post("/clone")
async def clone(name: str = Form(...), file: UploadFile = File(...), denoise: bool = Form(True)):
    if not name.strip():
        raise HTTPException(400, "Hãy đặt tên cho giọng.")
    tag = uuid.uuid4().hex[:8]
    config.uploads().mkdir(parents=True, exist_ok=True)
    raw = config.uploads() / f"ref_{tag}{Path(file.filename or '.wav').suffix or '.wav'}"
    wav = config.uploads() / f"ref_{tag}_mono.wav"
    raw.write_bytes(await file.read())
    try:   # chuẩn hoá mọi định dạng (webm ghi âm từ trình duyệt, mp3, video…) → wav mono 48 kHz
        r = await run_in_threadpool(subprocess.run, ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-vn", "-ac", "1",
                                                     "-ar", "48000", str(wav)], capture_output=True, text=True,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            raise HTTPException(400, f"Không đọc được file audio: {r.stderr.strip()[:200]}")

        def work():                      # clone chạy GPU vài giây → không chặn vòng lặp sự kiện
            with gpu_lock:
                core.clone_voice(name, str(wav), denoise=denoise)
        await run_in_threadpool(work)
    finally:
        raw.unlink(missing_ok=True)
        wav.unlink(missing_ok=True)
    return {"ok": True, "name": name.strip()}
