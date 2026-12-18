"""Lồng tiếng video từ file phụ đề: SRT/VTT → TTS từng câu → căn theo thời gian → ghép vào video.

Chép nguyên từ ClipForge ``studio/media/dub.py`` commit 545be41 (chỉ đổi import + thư mục output).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from omnicast import config
from omnicast.media import tts as core

NATURAL_SPEED = 1.15   # tăng tốc tới mức này để vừa khung sub mà tai gần như không nhận ra
MIN_GAP = 0.08         # khoảng lặng tối thiểu giữa 2 câu (giây)


@dataclass
class Cue:
    index: int
    start: float
    end: float
    text: str


# ── Đọc phụ đề ─────────────────────────────────────────────────────────────────
_TS = r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})|(\d{2}):(\d{2})[,.](\d{1,3})"


def _ts(m: re.Match) -> float:
    if m.group(1) is not None:
        h, mi, s, ms = m.group(1, 2, 3, 4)
    else:
        h, (mi, s, ms) = "0", m.group(5, 6, 7)
    return int(h) * 3600 + int(mi) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse_subtitles(content: str) -> list[Cue]:
    """Đọc SRT hoặc WebVTT. Bỏ tag HTML/ASS, gộp các dòng của cùng một câu."""
    content = content.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    arrow = re.compile(rf"({_TS})\s*-->\s*({_TS})")
    cues = []
    for block in re.split(r"\n\s*\n", content):
        lines = block.strip().split("\n")
        for i, line in enumerate(lines):
            m = arrow.search(line)
            if not m:
                continue
            times = list(re.finditer(_TS, line))
            text = " ".join(lines[i + 1:])
            text = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", text)
            text = re.sub(r"\s+", " ", text).strip()
            if text:
                cues.append(Cue(len(cues) + 1, _ts(times[0]), _ts(times[1]), text))
            break
    cues.sort(key=lambda c: c.start)
    return cues


# ── Xử lý audio ────────────────────────────────────────────────────────────────
def trim_silence(wav: np.ndarray, sr: int, thresh_db: float = -40.0, pad_s: float = 0.03) -> np.ndarray:
    if wav.size == 0:
        return wav
    win = max(1, int(sr * 0.01))
    n = len(wav) // win
    if n == 0:
        return wav
    rms = np.sqrt(np.mean(wav[: n * win].reshape(n, win) ** 2, axis=1) + 1e-12)
    loud = np.where(20 * np.log10(rms / (np.max(np.abs(wav)) + 1e-9)) > thresh_db)[0]
    if loud.size == 0:
        return wav
    pad = int(sr * pad_s)
    return wav[max(0, loud[0] * win - pad): min(len(wav), (loud[-1] + 1) * win + pad)]


def time_stretch(wav: np.ndarray, sr: int, speed: float) -> np.ndarray:
    """Đổi tốc độ, giữ cao độ (ffmpeg atempo qua pipe, không tạo file tạm)."""
    if abs(speed - 1.0) < 1e-3 or wav.size == 0:
        return wav
    cmd = ["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0",
           "-filter:a", core._atempo_chain(speed), "-f", "f32le", "pipe:1"]
    out = subprocess.run(cmd, input=wav.astype(np.float32).tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def probe(path: str) -> dict:
    """Thời lượng video và có track âm thanh hay không."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                        "-of", "json", path], capture_output=True, text=True, check=True)
    info = json.loads(r.stdout)
    return {"duration": float(info["format"]["duration"]),
            "has_audio": any(s.get("codec_type") == "audio" for s in info.get("streams", []))}


# ── Lồng tiếng ─────────────────────────────────────────────────────────────────
# Cache giọng từng câu (đã cắt lặng, chưa đổi tốc độ) → sửa 1 câu thì chỉ sinh lại câu đó
_wav_cache: dict[tuple, np.ndarray] = {}
_CACHE_MAX = 2000


def synth_cues(texts: list[str], voice: str | None, temperature: float, watermark: bool,
               force: set | None = None, log: Callable[[str], None] = print) -> list[np.ndarray]:
    """Sinh giọng cho các câu, dùng lại cache. ``force`` = chỉ số câu bắt buộc sinh lại (đổi ngẫu nhiên)."""
    tts = core.get_tts()
    keys = [(t, voice, round(temperature, 3), watermark) for t in texts]
    todo = [i for i, k in enumerate(keys) if k not in _wav_cache or (force and i in force)]
    if todo:
        log(f"🔊 Đang sinh giọng cho {len(todo)}/{len(texts)} câu...")
        wavs = tts.infer_batch([texts[i] for i in todo], voice=voice, temperature=temperature,
                               apply_watermark=watermark)
        if len(_wav_cache) > _CACHE_MAX:
            _wav_cache.clear()
        for i, w in zip(todo, wavs, strict=False):
            _wav_cache[keys[i]] = trim_silence(np.asarray(w, dtype=np.float32), tts.sample_rate)
    return [_wav_cache[k] for k in keys]


def build_dub_track(cues: list[Cue], voice: str | None = None, max_speed: float = 1.4,
                    temperature: float = 0.8, total_duration: float | None = None,
                    watermark: bool = True, force: set | None = None,
                    log: Callable[[str], None] = print):
    """Sinh audio cho từng câu và đặt đúng vị trí thời gian. Trả về (audio, sample_rate, báo cáo)."""
    sr = core.get_tts().sample_rate
    wavs = synth_cues([c.text for c in cues], voice, temperature, watermark, force=force, log=log)

    placed = []   # (start_sample, wav)
    report = []
    cursor = 0.0  # thời điểm câu trước kết thúc thực tế
    overflow_from = None  # câu gần nhất bị tràn, gây trễ dây chuyền
    for i, (cue, wav) in enumerate(zip(cues, wavs, strict=False)):
        length = len(wav) / sr
        start = max(cue.start, cursor + MIN_GAP) if i else cue.start
        next_start = cues[i + 1].start if i + 1 < len(cues) else (total_duration or cue.end + 2.0)
        # khung tính từ lúc câu thực sự bắt đầu → câu bị trễ có thể tăng tốc nhẹ để đuổi kịp
        slot = max(0.1, cue.end - start)
        avail = max(slot, next_start - start - MIN_GAP)

        if length <= slot:
            speed = 1.0
        elif length / slot <= NATURAL_SPEED:
            speed = length / slot                       # tăng tốc nhẹ để vừa khung sub
        elif length <= avail:
            speed = 1.0                                 # đọc lấn sang khoảng trống trước câu sau
        else:
            speed = min(max_speed, length / avail)      # tăng tốc để không đè câu sau
        if speed > 1.0:
            wav = time_stretch(wav, sr, speed)
            length = len(wav) / sr

        end = start + length
        status = "ok"
        if end > next_start + 0.01 and i + 1 < len(cues):
            status = f"tràn {end - next_start:.2f}s"
            overflow_from = cue.index
        elif start - cue.start > 0.15:
            status = f"trễ {start - cue.start:.2f}s (do câu {overflow_from} tràn)"
        cursor = end
        placed.append((int(start * sr), wav))
        report.append({"#": cue.index, "start": cue.start, "end": cue.end, "audio": round(length, 2),
                       "speed": round(speed, 2), "status": status, "text": cue.text,
                       "at": round(start, 3),
                       "level": "ok" if status == "ok" else ("overflow" if status.startswith("tràn") else "late")})

    total = max(total_duration or 0.0, cursor + 0.3)
    track = np.zeros(int(total * sr) + 1, dtype=np.float32)
    for pos, wav in placed:
        track[pos: pos + len(wav)] += wav[: len(track) - pos]
    return np.clip(track, -1.0, 1.0), sr, report


def write_srt(cues: list[Cue], path: str | Path) -> Path:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    body = "\n".join(f"{i}\n{ts(c.start)} --> {ts(c.end)}\n{c.text}\n" for i, c in enumerate(cues, 1))
    Path(path).write_text(body, encoding="utf-8")
    return Path(path)


def cover_filter(cover: dict) -> str:
    """Che vùng sub gốc in cứng. cover = {x, y, w, h} (tỉ lệ 0–1 của khung hình), mode = blur | box."""
    x, y, w, h = (min(1.0, max(0.0, float(cover[k]))) for k in ("x", "y", "w", "h"))
    if cover.get("mode") == "box":
        return f"drawbox=x=iw*{x:.4f}:y=ih*{y:.4f}:w=iw*{w:.4f}:h=ih*{h:.4f}:color=black:t=fill"
    return (f"split[cv0][cv1];[cv1]crop=iw*{w:.4f}:ih*{h:.4f}:iw*{x:.4f}:ih*{y:.4f},gblur=sigma=28:steps=3[cvb];"
            f"[cv0][cvb]overlay=main_w*{x:.4f}:main_h*{y:.4f}")


def cut_video(video: str, segments: list[tuple[float, float]], out_path: str, has_audio: bool = True) -> None:
    """Ghép các đoạn giữ lại [(giây bắt đầu, giây kết thúc)] thành MP4 mới; encode lại để cắt đúng từng khung hình."""
    chains, labels = [], []
    for i, (start, end) in enumerate(segments):
        chains.append(f"[0:v]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[v{i}]")
        labels.append(f"[v{i}]")
        if has_audio:
            chains.append(f"[0:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[a{i}]")
            labels.append(f"[a{i}]")
    audio = 1 if has_audio else 0
    chains.append(f"{''.join(labels)}concat=n={len(segments)}:v=1:a={audio}[v]" + ("[a]" if has_audio else ""))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-filter_complex", ";".join(chains), "-map", "[v]"]
    if has_audio:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", out_path]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("Không cắt được video: " + r.stderr.strip()[-300:])


def mux_video(video: str, dub_wav: str, out_path: str, original_volume: float = 0.0,
              bgm: str | None = None, bgm_volume: float = 0.15, dub_volume: float = 1.0,
              burn_subs: str | None = None, sub_style: str = "FontName=Noto Sans,FontSize=14,Outline=1.5,MarginV=30",
              has_audio: bool = True, duration: float | None = None,
              background: str | None = None, background_volume: float = 1.0,
              cover: dict | None = None, bgm_clips: list[dict] | None = None) -> None:
    """Ghép track lồng tiếng (+ âm gốc, nền gốc đã tách giọng, nhạc nền) vào video.

    Nhạc nền: ``bgm`` = một file tự lặp, hoặc ``bgm_clips`` = các đoạn đã cắt trên timeline
    [{path, start, src_in, dur, volume, fade_in, fade_out}] (âm lượng nhân thêm ``bgm_volume``).
    Tuỳ chọn che/làm mờ vùng sub gốc (``cover``) và in cứng phụ đề mới (đặt vào giữa vùng đã che).
    """
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", dub_wav]
    chains, labels, n = [f"[1:a]volume={dub_volume}[dub]"], ["[dub]"], 2
    if background:
        cmd += ["-i", background]
        chains.append(f"[{n}:a]volume={background_volume}[bg]"); labels.append("[bg]"); n += 1
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", bgm]
        chains.append(f"[{n}:a]volume={bgm_volume}[bgm]"); labels.append("[bgm]"); n += 1
    for k, c in enumerate(bgm_clips or []):
        dur = float(c["dur"])
        if dur <= 0.01:
            continue
        cmd += ["-ss", f"{float(c.get('src_in', 0)):.3f}", "-t", f"{dur:.3f}", "-i", str(c["path"])]
        f = [f"volume={bgm_volume * float(c.get('volume', 1.0)):.3f}"]
        fi, fo = min(float(c.get("fade_in", 0)), dur), min(float(c.get("fade_out", 0)), dur)
        if fi > 0:
            f.append(f"afade=t=in:st=0:d={fi:.3f}")
        if fo > 0:
            f.append(f"afade=t=out:st={dur - fo:.3f}:d={fo:.3f}")
        f.append(f"adelay=delays={int(round(float(c['start']) * 1000))}:all=1")
        chains.append(f"[{n}:a]{','.join(f)}[m{k}]"); labels.append(f"[m{k}]"); n += 1
    if original_volume > 0 and has_audio:
        chains.append(f"[0:a]volume={original_volume}[orig]"); labels.append("[orig]")
    chains.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0[aout]")
    cmd += ["-filter_complex", ";".join(chains), "-map", "0:v:0", "-map", "[aout]"]

    vf, tmp_sub = [], None
    if cover:
        vf.append(cover_filter(cover))
    if burn_subs:
        # copy sang đường dẫn đơn giản để khỏi phải escape ký tự đặc biệt trong filter subtitles
        tmp_sub = Path(tempfile.mkdtemp()) / f"sub{Path(burn_subs).suffix}"
        shutil.copy(burn_subs, tmp_sub)
        if cover:
            # libass dùng khung 288 dòng cho SRT → đặt chữ vào giữa vùng đã che
            bottom = (1 - float(cover["y"]) - float(cover["h"])) * 288
            margin = max(4, round(bottom + max(0.0, float(cover["h"]) * 288 - 18) / 2))
            sub_style = re.sub(r"MarginV=\d+", f"MarginV={margin}", sub_style)
        # đường dẫn Windows (C:\...) phải escape dấu ':' và dùng '/' trong filter
        sub_arg = tmp_sub.as_posix().replace(":", r"\:")
        vf.append(f"subtitles='{sub_arg}':force_style='{sub_style}'")
    if vf:
        cmd += ["-vf", ",".join(vf), "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "copy"]
    cmd += ["-c:a", "aac", "-b:a", "192k"]
    if duration:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-movflags", "+faststart", out_path]
    try:
        subprocess.run(cmd, check=True)
    finally:
        if tmp_sub:
            shutil.rmtree(tmp_sub.parent, ignore_errors=True)


def dub(subtitle_path: str, video: str | None = None, out_path: str | None = None,
        voice: str | None = None, max_speed: float = 1.4, temperature: float = 0.8,
        original_volume: float = 0.0, bgm: str | None = None, bgm_volume: float = 0.15,
        burn_subs: bool = False, watermark: bool = True, log: Callable[[str], None] = print,
        cues: list[Cue] | None = None, background: str | None = None, background_volume: float = 1.0,
        cover: dict | None = None) -> dict:
    """Toàn bộ quy trình. Trả về đường dẫn các file đầu ra và báo cáo căn thời gian.

    ``cues`` (nếu có) dùng thay cho file phụ đề; ``background`` = nền gốc đã tách giọng; ``cover`` = vùng che sub gốc.
    """
    import soundfile as sf
    if cues is None:
        cues = parse_subtitles(Path(subtitle_path).read_text(encoding="utf-8"))
    if not cues:
        raise ValueError("Không đọc được câu nào trong file phụ đề (cần định dạng SRT hoặc VTT).")
    info = probe(video) if video else None
    total = info["duration"] if info else None

    track, sr, report = build_dub_track(cues, voice=voice, max_speed=max_speed, temperature=temperature,
                                        total_duration=total, watermark=watermark, log=log)
    stem = Path(video or subtitle_path or "dub").stem
    out = Path(out_path) if out_path else config.OUTPUT_DIR / f"{stem}_dub{'.mp4' if video else '.wav'}"
    out.parent.mkdir(parents=True, exist_ok=True)
    dub_wav = out.with_name(f"{out.stem}_voice.wav")
    sf.write(str(dub_wav), track, sr)
    result = {"audio": str(dub_wav), "video": None, "report": report}

    if video:
        log("🎬 Đang ghép vào video...")
        srt = subtitle_path
        if burn_subs and (srt is None or not str(srt).lower().endswith((".srt", ".vtt"))):
            srt = str(write_srt(cues, out.with_suffix(".srt")))
        mux_video(video, str(dub_wav), str(out), original_volume=original_volume, bgm=bgm,
                  bgm_volume=bgm_volume, burn_subs=srt if burn_subs else None,
                  has_audio=info["has_audio"], duration=total, background=background,
                  background_volume=background_volume, cover=cover)
        result["video"] = str(out)
    return result


def format_report(report: list[dict]) -> str:
    lines = [f"{'#':>3}  {'Mốc sub':>15}  {'Audio':>6}  {'Tốc độ':>6}  Trạng thái"]
    for r in report:
        flag = "✅" if r["status"] == "ok" else "⚠️ "
        lines.append(f"{r['#']:>3}  {r['start']:6.2f}→{r['end']:6.2f}s  {r['audio']:5.2f}s  "
                     f"{r['speed']:5.2f}x  {flag} {r['status']}  {r['text'][:50]}")
    bad = [r for r in report if r["status"] != "ok"]
    long_ = [str(r["#"]) for r in report if r["status"].startswith("tràn")]
    lines.append(f"\n{len(report) - len(bad)}/{len(report)} câu khớp thời gian." +
                 (f" Câu quá dài so với khung sub: {', '.join(long_)} → rút gọn lời hoặc tăng --max-speed."
                  if long_ else ""))
    return "\n".join(lines)
