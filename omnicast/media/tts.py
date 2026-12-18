"""Giọng đọc tiếng Việt: bọc VieNeu-TTS v3 Turbo (chép từ ClipForge ``studio/media/tts.py`` commit 545be41).

``config.TTS_ENGINE == "mock"`` (biến môi trường ``OMNICAST_TTS=mock``, test luôn bật) → ``MockTTS``: tiếng bíp dài theo
số chữ, không cần GPU/mô hình — để chạy thử toàn bộ quy trình video.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

if os.name == "nt" and not shutil.which("ffmpeg"):
    # Windows: ffmpeg cài bằng winget nhưng terminal mở từ trước chưa nhận PATH mới → tự tìm
    for _bin in Path(os.environ.get("LOCALAPPDATA", "")).glob("Microsoft/WinGet/Packages/Gyan.FFmpeg*/*/bin"):
        if (_bin / "ffmpeg.exe").exists():
            os.environ["PATH"] = f"{_bin}{os.pathsep}{os.environ['PATH']}"
            break

from omnicast import config  # noqa: E402

_tts = None
_engine = ""


class MockTTS:
    """Thay VieNeu khi chạy thử: cùng các hàm/thuộc tính mà code dùng; mỗi chữ ≈ 0,06 s tiếng bíp."""
    sample_rate = 24000

    def __init__(self):
        self._default_voice = "Giọng mẫu"
        self._preset_voices: dict = {"Giọng mẫu": {"description": "giả lập", "gender": "", "style": "tu_nhien",
                                                   "speaker_emb": np.zeros(4, dtype=np.float32), "codes": None}}

    def list_preset_voices(self) -> list[tuple[str, str]]:
        return [(f"{n} (giả lập)", n) for n in self._preset_voices]

    def infer(self, text: str, voice=None, ref_audio=None, temperature: float = 0.8, apply_watermark: bool = True):
        n = int(self.sample_rate * max(0.3, min(12.0, 0.06 * len(str(text)))))
        t = np.arange(n, dtype=np.float32) / self.sample_rate
        tone = 330 + 40 * (len(str(voice or "")) % 5)
        return (0.2 * np.sin(2 * np.pi * tone * t) * np.minimum(1, np.minimum(t, t[::-1]) * 20)).astype(np.float32)

    def infer_batch(self, texts: list[str], **kw):
        return [self.infer(t, **kw) for t in texts]

    def add_voice(self, name: str, ref_audio: str, denoise: bool = True, description: str = "") -> None:
        if not Path(ref_audio).is_file(): raise FileNotFoundError(ref_audio)
        self._preset_voices[name] = {"description": description, "gender": "", "style": "tu_nhien",
                                     "speaker_emb": np.ones(4, dtype=np.float32), "codes": None}

    def remove_voice(self, name: str) -> None:
        self._preset_voices.pop(name, None)


def get_tts(device: str = "auto"):
    """Nạp model một lần (lazy) rồi dùng lại."""
    global _tts, _engine
    if _tts is None or _engine != config.TTS_ENGINE:
        if config.TTS_ENGINE == "mock":
            _tts = MockTTS()
        else:
            try:
                from vieneu import Vieneu
            except ImportError as exc:
                raise RuntimeError("Chưa cài giọng đọc VieNeu: uv pip install -e \".[media,gpu]\" "
                                   "(hoặc đặt OMNICAST_TTS=mock để chạy thử)") from exc
            _tts = Vieneu(device=device)
        _engine = config.TTS_ENGINE
        load_custom_voices(_tts)
    return _tts


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w\-]+", "_", name.strip(), flags=re.UNICODE).strip("_") or "voice"


# ── Giọng clone ────────────────────────────────────────────────────────────────
def load_custom_voices(tts) -> list[str]:
    names = []
    for f in sorted(config.VOICES_DIR.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        tts._preset_voices[data["name"]] = {
            "description": data.get("description", ""),
            "gender": data.get("gender", ""),
            "style": "tu_nhien",
            "speaker_emb": np.asarray(data["speaker_emb"], dtype=np.float32),
            "codes": None if data.get("codes") is None else np.asarray(data["codes"], dtype=np.int64),
        }
        names.append(data["name"])
    return names


def clone_voice(name: str, ref_audio: str, denoise: bool = True, description: str = "") -> str:
    """Clone giọng từ file audio mẫu (3–8 giây, rõ tiếng) và lưu vào voices/."""
    tts = get_tts()
    name = name.strip()
    tts.add_voice(name, ref_audio, denoise=denoise, description=description)
    v = tts._preset_voices[name]
    config.VOICES_DIR.mkdir(parents=True, exist_ok=True)
    (config.VOICES_DIR / f"{_safe_name(name)}.json").write_text(json.dumps({
        "name": name,
        "description": description,
        "speaker_emb": np.asarray(v["speaker_emb"]).reshape(-1).tolist(),
        "codes": None if v["codes"] is None else np.asarray(v["codes"]).tolist(),
    }, ensure_ascii=False), encoding="utf-8")
    return name


def delete_voice(name: str) -> None:
    get_tts().remove_voice(name)
    (config.VOICES_DIR / f"{_safe_name(name)}.json").unlink(missing_ok=True)


def list_voices() -> list[tuple]:
    """[(nhãn hiển thị, tên giọng)] — giọng clone lên đầu."""
    tts = get_tts()
    custom = set(load_custom_voices(tts)) if config.VOICES_DIR.exists() else set()
    presets = [(label, n) for label, n in tts.list_preset_voices() if n not in custom]
    return [(f"🎙️ {n} (clone)", n) for n in sorted(custom)] + presets


# ── Sinh giọng nói ─────────────────────────────────────────────────────────────
def split_segments(text: str) -> list[str]:
    """Tách kịch bản thành các đoạn theo dòng trống (mỗi đoạn = 1 cảnh)."""
    return [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def synthesize(text: str, voice: str | None = None, ref_audio: str | None = None,
               temperature: float = 0.8, watermark: bool = True) -> np.ndarray:
    tts = get_tts()
    return tts.infer(text, voice=voice, ref_audio=ref_audio,
                     temperature=temperature, apply_watermark=watermark)


def concat(wavs: list[np.ndarray], sample_rate: int, gap_s: float = 0.4) -> np.ndarray:
    silence = np.zeros(int(sample_rate * gap_s), dtype=np.float32)
    out = []
    for i, w in enumerate(wavs):
        if i:
            out.append(silence)
        out.append(np.asarray(w, dtype=np.float32))
    return np.concatenate(out) if out else np.array([], dtype=np.float32)


def _atempo_chain(speed: float) -> str:
    # atempo chỉ nhận 0.5–2.0 mỗi bước → ghép nhiều bước nếu cần
    steps = []
    while speed > 2.0:
        steps.append(2.0); speed /= 2.0
    while speed < 0.5:
        steps.append(0.5); speed /= 0.5
    steps.append(speed)
    return ",".join(f"atempo={s:.4f}" for s in steps)


def save_audio(audio: np.ndarray, out_path: str | Path, sample_rate: int, speed: float = 1.0) -> Path:
    """Lưu WAV hoặc MP3 (theo đuôi file). speed != 1 dùng ffmpeg đổi tốc độ, giữ cao độ."""
    import soundfile as sf
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix.lower() == ".wav" and abs(speed - 1.0) < 1e-3:
        sf.write(str(out_path), audio, sample_rate)
        return out_path
    if not shutil.which("ffmpeg"):
        raise RuntimeError("Cần ffmpeg để xuất MP3 hoặc đổi tốc độ: sudo apt install ffmpeg")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        sf.write(tmp.name, audio, sample_rate)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", tmp.name]
    if abs(speed - 1.0) >= 1e-3:
        cmd += ["-filter:a", _atempo_chain(speed)]
    if out_path.suffix.lower() == ".mp3":
        cmd += ["-codec:a", "libmp3lame", "-b:a", "192k"]
    cmd.append(str(out_path))
    try:
        subprocess.run(cmd, check=True)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return out_path
