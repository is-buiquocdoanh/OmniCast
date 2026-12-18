# Chép từ ClipForge `studio/media/skill_runner.py` commit 545be41: chỉ đổi import; lịch sử chủ đề + cài đặt chung → `content/skill_ctx.py`.
"""Chạy render.py của một Claude skill nhưng thay giọng edge-tts bằng file giọng VieNeu đã sinh sẵn.

Chạy trong tiến trình riêng (render.py dùng biến toàn cục):
    python skill_runner.py <render.py> <video.json> <thư_mục_ra> <voices.json>
``voices.json`` = danh sách đường dẫn WAV, mỗi cảnh một file. render.py đo thời lượng từng file để canh
hình và vietsub karaoke → khớp tuyệt đối với giọng đọc.
"""
import importlib.util
import json
import shutil
import sys
from pathlib import Path


def main() -> None:
    render_py, video_json, out_dir, voices_json = sys.argv[1:5]
    voices = json.loads(Path(voices_json).read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location("skill_render", render_py)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(render_py).parent))
    spec.loader.exec_module(mod)

    def vieneu_voices(texts, outdir, voice, rate):
        if len(voices) != len(texts):
            raise RuntimeError(f"Số file giọng ({len(voices)}) khác số cảnh ({len(texts)}).")
        return [Path(v) for v in voices]

    mod.edge_tts_all = vieneu_voices
    # Theme của tool (nền + bảng màu) — skill gốc chỉ có 1 giao diện nên video nào cũng giống nhau.
    # "--keep-look": kit tải từ claude.ai → giữ nguyên giao diện như bản trên web.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    if "--keep-look" not in sys.argv[5:]:
        try:
            from omnicast.media import skill_style
            theme = skill_style.apply_theme(mod, json.loads(Path(video_json).read_text(encoding="utf-8")))
            print(f"▶ Theme: {theme}", flush=True)
        except Exception as exc:   # noqa: BLE001 — theme hỏng thì dựng bằng giao diện gốc
            print(f"! Bỏ qua theme: {exc}", flush=True)
    # ffmpeg (filter subtitles, Windows) không đọc được đường dẫn font dài/khác ổ → chép font cạnh thư mục ra
    fonts = Path(getattr(mod, "FONTS", ""))
    if fonts.is_dir():
        local = Path(out_dir).resolve() / "fonts"
        shutil.copytree(fonts, local, dirs_exist_ok=True)
        mod.FONTS = local
    sys.argv = [render_py, video_json, "-o", out_dir, "--tts", "edge"]
    mod.main()


if __name__ == "__main__":
    main()
