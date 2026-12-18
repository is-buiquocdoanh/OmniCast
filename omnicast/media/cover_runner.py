# Chép từ ClipForge `studio/media/cover_runner.py` commit 545be41: chỉ đổi import; lịch sử chủ đề + cài đặt chung → `content/skill_ctx.py`.
"""Vẽ RIÊNG mô hình 3D của một video (không khung, không chữ cảnh) để ghép lên ảnh bìa / thumbnail.

Chạy trong tiến trình riêng (render.py của skill dùng biến toàn cục):
    python cover_runner.py <render.py> <jobs.json>
``jobs.json`` = danh sách {mode, tl, sp, w, h, az, el, zoom, accent, out}: ``tl`` = thời điểm trong cảnh (giây),
``sp`` = thời lượng lời đọc của cảnh, ``az``/``el`` = xoay thêm camera (radian) để có góc nhìn khác,
``zoom`` > 1 = camera lại gần. Ảnh ra PNG nền trong suốt.
"""
import importlib.util
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def render_one(mod, job: dict) -> None:
    mode, w, h = job["mode"], int(job["w"]), int(job["h"])
    tl, sp = float(job["tl"]), float(job["sp"])
    acc = tuple(job.get("accent") or mod.C["accent"])
    cam = dict(mod.CAMS[mode](tl))
    cam["az"] = cam.get("az", 0.0) + float(job.get("az", 0.0))
    cam["el"] = cam.get("el", 0.5) + float(job.get("el", 0.0))
    cam["dist"] = cam.get("dist", 1.0) / max(0.3, float(job.get("zoom", 1.0)))
    ss = mod.SS
    img = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    scene = mod.Scene3(mod.Cam(w, h, **cam))
    sub = mod.layer(w, h)
    mod.MODELS[mode](scene, ImageDraw.Draw(sub, "RGBA"), tl, sp, acc, w, h, 0, 0)   # giống view3d của skill
    scene.render(ImageDraw.Draw(img, "RGBA"))
    img = img.reduce(ss)
    img.alpha_composite(sub)
    img.save(job["out"])


def main() -> None:
    render_py, jobs_json = sys.argv[1:3]
    sys.path.insert(0, str(Path(render_py).parent))
    spec = importlib.util.spec_from_file_location("skill_render_cover", render_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.panel = lambda *a, **k: None          # bỏ hộp chú thích chữ trong khung 3D: ảnh bìa chỉ cần mô hình
    scene3 = getattr(mod, "Scene3", None)
    if scene3 is not None and hasattr(scene3, "_pk_orig"):
        # Bản parts3d trong skill có thể cũ (vẽ mất nền trong suốt) → nạp lại bản mới nhất của tool
        scene3.render = scene3._pk_orig
        del scene3._pk_orig
        pk = Path(__file__).with_name("parts3d.py")
        exec(compile(pk.read_text(encoding="utf-8"), str(pk), "exec"), mod.__dict__)
    done = 0
    for job in json.loads(Path(jobs_json).read_text(encoding="utf-8")):
        try:
            render_one(mod, job)
            done += 1
        except Exception as exc:   # noqa: BLE001 — một mô hình lỗi thì bỏ, ảnh bìa dùng mô hình khác
            print(f"! {job.get('mode')}: {exc}", flush=True)
    print(f"▶ {done} ảnh mô hình", flush=True)


if __name__ == "__main__":
    main()
