# Chép từ ClipForge `studio/media/parts3d.py` commit 545be41: chỉ đổi import; lịch sử chủ đề + cài đặt chung → `content/skill_ctx.py`.
"""parts3d.py — Thư viện linh kiện 3D "trông như thật" cho engine3d của skill (ClipForge chép vào skill).

File này được exec() vào globals của render.py sau engine3d.py (dùng chung Scene3, Cam). Tự đủ: chỉ cần numpy.
Mọi linh kiện: ``p_xxx(S, M, ...)`` — ``S`` là Scene3, ``M`` là ma trận 4×4 đặt linh kiện (vd ``pk_T(x, y, z, rz=…)``).
Trục z hướng lên, đơn vị ≈ mét. Vật liệu thật (MAT) có phản xạ, kim loại phản chiếu môi trường, bóng đổ mềm.
"""
import math
from functools import lru_cache

import numpy as np

# ═════════ ánh sáng & vật liệu ═════════
PK_LIGHT = np.array([0.35, 0.45, 0.82]) / np.linalg.norm([0.35, 0.45, 0.82])     # cùng hướng đèn của engine3d
PK_FILL = np.array([-0.6, -0.55, 0.3]) / np.linalg.norm([-0.6, -0.55, 0.3])
PK_RIM = np.array([70.0, 110.0, 170.0])            # viền sáng xanh lạnh, hợp nền tối của skill

# tên: (màu gốc, độ bóng, độ sắc của vệt bóng, loại: kim | nhua | nham | phat)
MAT = {
    "nhom": ((176, 183, 194), 0.55, 26, "kim"), "nhom_den": ((46, 50, 58), 0.45, 22, "kim"),
    "thep": ((128, 135, 146), 0.7, 40, "kim"), "chrome": ((210, 215, 222), 0.95, 70, "kim"),
    "dong": ((210, 130, 72), 0.6, 32, "kim"), "vang": ((232, 182, 64), 0.7, 40, "kim"),
    "nhua_den": ((34, 37, 43), 0.35, 30, "nhua"), "nhua_xam": ((96, 103, 114), 0.3, 24, "nhua"),
    "nhua_trang": ((226, 230, 235), 0.3, 22, "nhua"), "nhua_xanh": ((40, 96, 190), 0.35, 26, "nhua"),
    "cao_su": ((27, 28, 31), 0.08, 8, "nham"), "pcb": ((18, 98, 62), 0.35, 30, "nhua"),
    "pcb_den": ((20, 24, 28), 0.4, 30, "nhua"), "pcb_xanh": ((22, 62, 130), 0.35, 30, "nhua"),
    "kinh": ((30, 50, 72), 0.95, 90, "nhua"), "kinh_trong": ((120, 170, 210), 0.9, 80, "nhua"),
    "son_cam": ((240, 116, 30), 0.45, 30, "nhua"), "son_vang": ((242, 188, 38), 0.45, 30, "nhua"),
    "son_xanh": ((36, 110, 205), 0.45, 30, "nhua"), "son_do": ((214, 42, 42), 0.45, 30, "nhua"),
    "son_xanh_la": ((40, 170, 90), 0.45, 30, "nhua"), "son_trang": ((236, 238, 240), 0.5, 34, "nhua"),
    "go": ((172, 124, 76), 0.08, 8, "nham"), "carton": ((190, 144, 92), 0.04, 6, "nham"),
    "da": ((226, 176, 142), 0.15, 12, "nham"), "toc": ((40, 30, 26), 0.2, 16, "nham"),
    "vai": ((54, 66, 88), 0.04, 6, "nham"), "vai_jean": ((50, 78, 120), 0.04, 6, "nham"),
    "be_tong": ((98, 102, 108), 0.04, 6, "nham"),
}


def pk_mat(m):
    """Vật liệu: tên trong MAT, màu (r,g,b) (nhựa), hoặc ("phat", (r,g,b)) = tự phát sáng (đèn, màn hình)."""
    if isinstance(m, str):
        return MAT.get(m, MAT["nhua_xam"])
    if len(m) == 2 and m[0] == "phat":
        return (tuple(m[1]), 0.0, 1, "phat")
    if len(m) == 4 and isinstance(m[0], tuple):
        return m
    return (tuple(int(c) for c in m[:3]), 0.35, 26, "nhua")


def pk_shade(cp, Cn, N, mat):
    col, ks, sh, kind = pk_mat(mat)
    base = np.array(col, float)
    if kind == "phat":
        return np.tile(base, (len(Cn), 1)).astype(int)
    V = cp - Cn
    V /= np.linalg.norm(V, axis=1)[:, None] + 1e-9
    nl = np.clip(N @ PK_LIGHT, 0, 1)
    nf = np.clip(N @ PK_FILL, 0, 1)
    H = V + PK_LIGHT
    H /= np.linalg.norm(H, axis=1)[:, None] + 1e-9
    spec = np.clip(np.einsum("ij,ij->i", N, H), 0, 1) ** sh * ks
    ndv = np.clip(np.einsum("ij,ij->i", N, V), 0, 1)
    rim = (1 - ndv) ** 3
    if kind == "kim":       # kim loại: phản chiếu "bầu trời" sáng phía trên, dải sáng ngang chân trời
        rz = (2 * ndv[:, None] * N - V)[:, 2]
        env = 0.22 + 0.5 * np.clip(rz * 0.8 + 0.3, 0, 1) + 0.45 * np.exp(-((rz - 0.08) / 0.14) ** 2)
        lum = 0.3 * nl + 0.75 * env
        out = base * lum[:, None] + spec[:, None] * (0.45 * base + 0.55 * 255) + rim[:, None] * PK_RIM * 0.25
    else:
        hemi = 0.5 + 0.5 * N[:, 2]
        lum = 0.2 + 0.14 * hemi + 0.64 * nl + 0.16 * nf
        out = base * lum[:, None] + 255 * spec[:, None] + rim[:, None] * PK_RIM * (0.3 if kind == "nhua" else 0.18)
    return np.clip(out, 0, 255).astype(int)


# ═════════ ma trận ═════════
def pk_rx(a):
    c, s = math.cos(a), math.sin(a)
    M = np.eye(4)
    M[1:3, 1:3] = [[c, -s], [s, c]]
    return M


def pk_ry(a):
    c, s = math.cos(a), math.sin(a)
    M = np.eye(4)
    M[0, 0], M[0, 2], M[2, 0], M[2, 2] = c, s, -s, c
    return M


def pk_rz(a):
    c, s = math.cos(a), math.sin(a)
    M = np.eye(4)
    M[0:2, 0:2] = [[c, -s], [s, c]]
    return M


def pk_T(x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0):
    """Ma trận đặt vật: dời (x,y,z) rồi xoay rz·ry·rx (radian)."""
    M = pk_rz(rz) @ pk_ry(ry) @ pk_rx(rx)
    M[:3, 3] = (x, y, z)
    return M


def pk_P(M, x=0.0, y=0.0, z=0.0):
    """Điểm (x,y,z) trong hệ toạ độ M → toạ độ thế giới (dùng cho S.label, mũi tên…)."""
    return (M @ np.array([x, y, z, 1.0]))[:3]


def pk_ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def pk_lerp(a, b, k):
    return np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * k


# ═════════ lưới (mesh) ═════════
# mesh = (P (m,4,3) các tứ giác — tam giác lặp đỉnh cuối, N (m,3) pháp tuyến ngoài, caps [(pts (k,3), n)])
def _pack(quads, norms, caps=()):
    P = np.array(quads, float).reshape(-1, 4, 3) if quads else np.zeros((0, 4, 3))
    N = np.array(norms, float).reshape(-1, 3) if norms else np.zeros((0, 3))
    return P, N, tuple(caps)


@lru_cache(maxsize=1024)
def pk_lathe(profile, n=28):
    """Khối tròn xoay quanh trục z. profile = ((r, z), …) đi từ đáy lên đỉnh (mặt ngoài nằm bên phải)."""
    prof = np.array(profile, float)
    ang = np.linspace(0, 2 * np.pi, n + 1)
    c, s = np.cos(ang), np.sin(ang)
    am = (ang[:-1] + ang[1:]) / 2
    Ps, Ns = [], []
    for j in range(len(prof) - 1):
        (r0, z0), (r1, z1) = prof[j], prof[j + 1]
        dr, dz = r1 - r0, z1 - z0
        L = math.hypot(dr, dz)
        if L < 1e-9:
            continue
        nr, nz = dz / L, -dr / L

        def ring(r, z, k0, k1):
            return np.stack([r * c[k0:k1], r * s[k0:k1], np.full(k1 - k0, z)], -1)
        q = np.stack([ring(r0, z0, 0, n), ring(r0, z0, 1, n + 1), ring(r1, z1, 1, n + 1), ring(r1, z1, 0, n)], 1)
        Ps.append(q)
        Ns.append(np.stack([nr * np.cos(am), nr * np.sin(am), np.full(n, nz)], -1))
    if not Ps:
        return _pack([], [])
    return np.concatenate(Ps), np.concatenate(Ns), ()


@lru_cache(maxsize=1024)
def pk_rbox(dx, dy, dz, r=0.0, div=1):
    """Hộp bo/vát cạnh (tâm ở gốc). div > 1 chia nhỏ mặt lớn (giúp vật nhỏ đặt lên trên không bị che)."""
    h = np.array([dx, dy, dz], float) / 2
    r = min(float(r), float(h.min()) * 0.9)
    quads, norms = [], []
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        ub, uc = h[b] - r, h[c] - r
        for sgn in (-1, 1):
            n = np.zeros(3)
            n[a] = sgn
            for ib in range(div):
                for ic in range(div):
                    b0, b1 = -ub + 2 * ub * ib / div, -ub + 2 * ub * (ib + 1) / div
                    c0, c1 = -uc + 2 * uc * ic / div, -uc + 2 * uc * (ic + 1) / div
                    quad = []
                    for bb, cc in ((b0, c0), (b1, c0), (b1, c1), (b0, c1)):
                        p = np.zeros(3)
                        p[a], p[b], p[c] = sgn * h[a], bb, cc
                        quad.append(p)
                    quads.append(quad)
                    norms.append(n)
    if r > 1e-9:
        for a, b in ((0, 1), (1, 2), (0, 2)):
            c = 3 - a - b
            for sa in (-1, 1):
                for sb in (-1, 1):
                    pts = []
                    for cc in (-(h[c] - r), h[c] - r):
                        p1, p2 = np.zeros(3), np.zeros(3)
                        p1[a], p1[b], p1[c] = sa * h[a], sb * (h[b] - r), cc
                        p2[a], p2[b], p2[c] = sa * (h[a] - r), sb * h[b], cc
                        pts.append((p1, p2))
                    quads.append([pts[0][0], pts[0][1], pts[1][1], pts[1][0]])
                    n = np.zeros(3)
                    n[a], n[b] = sa, sb
                    norms.append(n / math.sqrt(2))
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    ax = (sx * h[0], sy * (h[1] - r), sz * (h[2] - r))
                    ay = (sx * (h[0] - r), sy * h[1], sz * (h[2] - r))
                    az = (sx * (h[0] - r), sy * (h[1] - r), sz * h[2])
                    quads.append([ax, ay, az, az])
                    norms.append(np.array([sx, sy, sz]) / math.sqrt(3))
    return _pack(quads, norms)


@lru_cache(maxsize=512)
def pk_extrude(poly, h):
    """Đùn đa giác 2D ((x, y), …) dọc trục z từ -h/2 tới h/2 (đa giác lõm cũng được)."""
    P = np.array(poly, float)
    if np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]) < 0:
        P = P[::-1]
    quads, norms = [], []
    for i in range(len(P)):
        p, q = P[i], P[(i + 1) % len(P)]
        d = q - p
        L = math.hypot(*d)
        if L < 1e-9:
            continue
        quads.append([(p[0], p[1], -h / 2), (q[0], q[1], -h / 2), (q[0], q[1], h / 2), (p[0], p[1], h / 2)])
        norms.append((d[1] / L, -d[0] / L, 0))
    top = np.c_[P, np.full(len(P), h / 2)]
    bot = np.c_[P, np.full(len(P), -h / 2)]
    return (*_pack(quads, norms)[:2], ((top, np.array([0, 0, 1.0])), (bot, np.array([0, 0, -1.0]))))


@lru_cache(maxsize=256)
def pk_capsule(L, r, n=14):
    """Viên thuốc dọc z từ 0 tới L (bán kính r) — tay chân, khớp."""
    prof = [(r * math.sin(t), r - r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 4)]
    prof += [(r * math.cos(t), L - r + r * math.sin(t)) for t in np.linspace(0, math.pi / 2, 4)]
    return pk_lathe(tuple(prof), n)


@lru_cache(maxsize=256)
def pk_sphere(r, n=18, m=9):
    return pk_lathe(tuple((r * math.sin(t), -r * math.cos(t)) for t in np.linspace(0, math.pi, m + 1)), n)


def pk_cyl(r, h, n=24, r_top=None):
    """Trụ (hoặc nón cụt) đặc, đáy ở z=0, đỉnh ở z=h."""
    rt = r if r_top is None else r_top
    return pk_lathe(((0, 0), (r, 0), (rt, h), (0, h)), n)


@lru_cache(maxsize=256)
def pk_ring(r_in, r_out, h, n=28):
    """Vành khuyên (ống ngắn) đáy z=0."""
    return pk_lathe(((r_in, h), (r_in, 0), (r_out, 0), (r_out, h), (r_in, h)), n)


def pk_tube(path, r, n=8):
    """Ống mềm (dây cáp) theo danh sách điểm."""
    pts = np.asarray(path, float)
    quads, norms = [], []
    ang = np.linspace(0, 2 * np.pi, n + 1)
    for i in range(len(pts) - 1):
        p, q = pts[i], pts[i + 1]
        t = q - p
        L = np.linalg.norm(t)
        if L < 1e-9:
            continue
        t /= L
        u = np.cross(t, [0, 0, 1.0]) if abs(t[2]) < 0.9 else np.cross(t, [1.0, 0, 0])
        u /= np.linalg.norm(u)
        v = np.cross(t, u)
        for k in range(n):
            d0 = math.cos(ang[k]) * u + math.sin(ang[k]) * v
            d1 = math.cos(ang[k + 1]) * u + math.sin(ang[k + 1]) * v
            quads.append([p + r * d0, p + r * d1, q + r * d1, q + r * d0])
            dm = d0 + d1
            norms.append(dm / np.linalg.norm(dm))
    return _pack(quads, norms)


@lru_cache(maxsize=128)
def pk_gear_poly(r, teeth, depth=None):
    depth = depth or r * 0.14
    pts = []
    for i in range(teeth):
        a = 2 * math.pi * i / teeth
        st = 2 * math.pi / teeth
        for frac, rr in ((0.0, r - depth), (0.18, r), (0.5, r), (0.68, r - depth)):
            pts.append(((rr) * math.cos(a + frac * st), (rr) * math.sin(a + frac * st)))
    return tuple(pts)


def p_mesh(S, M, mesh, mat, a=1.0, cull=True, bias=0.0, edge=None):
    """Vẽ mesh vào cảnh với vật liệu thật. bias > 0: ưu tiên vẽ sau (vật nằm trên bề mặt khác)."""
    if a <= 0.01:
        return
    P, N, caps = mesh
    R, t = M[:3, :3], M[:3, 3]
    cp, fw = S.cam.cp, S.cam.fw
    groups = []
    if len(P):
        W = P @ R.T + t
        groups.append((W, N @ R.T))
    for pts, n in caps:
        groups.append((((pts @ R.T) + t)[None], (n @ R.T)[None]))
    S.pk = True                                  # cảnh có linh kiện thật → vẽ bằng z-buffer (che khuất đúng từng điểm ảnh)
    for W, Nw in groups:
        Cn = W.mean(1)
        rel = Cn - cp
        dt = np.einsum("ij,ij->i", Nw, rel)
        if cull:
            keep = dt < 0
            if not keep.any():
                continue
            W, Nw, Cn, rel = W[keep], Nw[keep], Cn[keep], rel[keep]
        else:
            Nw = np.where((dt > 0)[:, None], -Nw, Nw)
        fills = pk_shade(cp, Cn, Nw, mat)
        depth = rel @ fw - bias
        for k in range(len(W)):
            S.faces.append((float(depth[k]), W[k], tuple(int(v) for v in fills[k]), a, edge))


def p_seg(S, A, B, r, mat, a=1.0, bias=0.0, n=14):
    """Viên thuốc nối hai điểm thế giới A→B (tay, chân, thanh nối, trục)."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    d = B - A
    L = float(np.linalg.norm(d))
    if L < 1e-6:
        return
    z = d / L
    x = np.cross(z, [0, 0, 1.0]) if abs(z[2]) < 0.95 else np.cross(z, [1.0, 0, 0])
    x /= np.linalg.norm(x)
    M = np.eye(4)
    M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = x, np.cross(z, x), z, A
    p_mesh(S, M, pk_capsule(round(L, 4), r, n), mat, a, bias=bias)


def p_box(S, M, dims, mat, r=0.0, a=1.0, center=(0, 0, 0), bias=0.0, div=1, cull=True):
    """Hộp bo góc vật liệu thật (thay S.box)."""
    p_mesh(S, M @ pk_T(*center), pk_rbox(*[round(float(v), 5) for v in dims], round(float(r), 5), div), mat, a, cull,
           bias)


def p_glow(S, P, r, col, a=1.0):
    """Chấm sáng có quầng (đèn LED, tia laser) — vẽ đè lên trên cùng."""
    S.dot(P, r, col, a, True)


# ═════════ vẽ bằng z-buffer ═════════
PK_BG = 1e5          # mặt có độ sâu ≥ PK_BG (sàn, bóng) vẽ trước như nền, không tham gia z-buffer


def _pk_render(self, d):
    """Thay Scene3.render cho cảnh có linh kiện p_*: mỗi mặt được tô theo độ sâu từng điểm ảnh nên vật nằm trên,
    lồng vào nhau hay che nhau đều đúng (cách cũ chỉ sắp xếp theo tâm mặt nên hay vẽ chồng sai)."""
    orig = type(self)._pk_orig
    if not getattr(self, "pk", False):
        return orig(self, d)
    from PIL import Image, ImageDraw
    img = d._image
    faces, over = self.faces, self.over
    self.faces, self.over = [f for f in faces if f[0] >= PK_BG], []
    orig(self, d)                                              # nền: sàn + bóng
    rest = [f for f in faces if f[0] < PK_BG]
    buf = np.array(img.convert("RGB"))
    alpha = np.array(img.getchannel("A"), float) if img.mode == "RGBA" else None   # ảnh bìa: nền trong suốt
    Hh, Ww = buf.shape[:2]
    zb = np.zeros((Hh, Ww))
    cam = self.cam
    edges = []
    opaque = [f for f in rest if f[3] >= 0.995]
    trans = sorted((f for f in rest if f[3] < 0.995), key=lambda f: -f[0])
    order = opaque + trans
    # Tính sẵn theo lô (gom theo số đỉnh): chiếu màn hình + mặt phẳng 1/z = a·x + b·y + c của từng mặt
    pre = [None] * len(order)
    groups = {}
    for i, f in enumerate(order):
        groups.setdefault(len(f[1]), []).append(i)
    for idx in groups.values():
        P = np.array([order[i][1] for i in idx], float)                  # (m,k,3)
        V = P - cam.cp
        z = V @ cam.fw
        zc = np.maximum(z, 0.05)
        sx = cam.cx + cam.f * (V @ cam.rt) / zc
        sy = cam.cy - cam.f * (V @ cam.up) / zc
        Nn = np.cross(P, np.roll(P, -1, axis=1)).sum(1)                 # pháp tuyến Newell
        nx, ny, nz = Nn @ cam.rt, Nn @ cam.up, Nn @ cam.fw
        dd = nx * (V[:, 0] @ cam.rt) + ny * (V[:, 0] @ cam.up) + nz * z[:, 0]
        ok = (np.abs(dd) > 1e-12) & (z.min(1) > 0.051)
        dd = np.where(ok, dd, 1.0)
        ca, cb = nx / cam.f / dd, -ny / cam.f / dd
        cc = (nz - nx * cam.cx / cam.f + ny * cam.cy / cam.f) / dd
        izmax = (1.0 / zc).max(1) * 1.0005
        for j, i in enumerate(idx):
            if ok[j]:
                pre[i] = (np.stack([sx[j], sy[j]], -1), ca[j], cb[j], cc[j], izmax[j])
    for f, pr in zip(order, pre, strict=True):
        if pr is None:
            continue
        _, _, fill, al, edge = f
        sp, ca, cb, cc, izmax = pr
        x0, y0 = max(0, int(sp[:, 0].min())), max(0, int(sp[:, 1].min()))
        x1, y1 = min(Ww, int(sp[:, 0].max()) + 2), min(Hh, int(sp[:, 1].max()) + 2)
        if x1 <= x0 or y1 <= y0:
            continue
        m = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in sp.tolist()], fill=1)
        mask = np.asarray(m, bool)
        iz = np.minimum(ca * (np.arange(x0, x1) + 0.5)[None, :] + cb * (np.arange(y0, y1) + 0.5)[:, None] + cc, izmax)
        sub = zb[y0:y1, x0:x1]
        upd = mask & (iz > sub)
        if not upd.any():
            continue
        tile = buf[y0:y1, x0:x1]
        if al >= 0.995:
            sub[upd] = iz[upd]
            tile[upd] = fill[:3]
        else:
            tile[upd] = (tile[upd] * (1 - al) + np.array(fill[:3], float) * al).astype(np.uint8)
        if alpha is not None:
            at = alpha[y0:y1, x0:x1]
            at[upd] = at[upd] + (255 - at[upd]) * min(1.0, al)
        if edge:
            edges.append((sp, edge, al))
    if alpha is None:
        img.paste(Image.fromarray(buf))
    else:
        img.paste(Image.fromarray(np.dstack([buf, alpha.clip(0, 255).astype(np.uint8)]), "RGBA"))
    for sp, (ec, ea), al in edges:
        pts2 = [tuple(map(float, q)) for q in sp]
        d.line(pts2 + [pts2[0]], fill=(*ec, int(255 * al * ea)), width=2 * globals().get("SS", 2))
    self.faces, self.over = [], over
    orig(self, d)                                              # nhãn, đường, chấm sáng vẽ đè lên trên
    self.faces = faces


_Scene3 = globals().get("Scene3")
if _Scene3 is not None and not hasattr(_Scene3, "_pk_orig"):
    _Scene3._pk_orig = _Scene3.render
    _Scene3.render = _pk_render


# ═════════ sàn & bóng ═════════
def p_floor(S, half=2.0, tile=0.25, a=1.0, cx=0.0, cy=0.0, tone=(24, 33, 48), z=0.0):
    """Sàn tối mờ dần ra rìa (kiểu ảnh chụp sản phẩm). Luôn vẽ trước mọi vật."""
    n = int(round(2 * half / tile))
    for i in range(n):
        for j in range(n):
            x0, y0 = cx - half + i * tile, cy - half + j * tile
            dc = math.hypot(x0 + tile / 2 - cx, y0 + tile / 2 - cy) / half
            if dc >= 1:
                continue
            k = 1.0 if (i + j) % 2 else 0.88
            col = tuple(int(c * k) for c in tone)
            pts = np.array([(x0, y0, z), (x0 + tile, y0, z), (x0 + tile, y0 + tile, z), (x0, y0 + tile, z)])
            S.faces.append((1e6 - dc, pts, col, a * (1 - dc ** 2), ((tone[0] + 14, tone[1] + 18, tone[2] + 24), 0.35)))


def p_shadow(S, M, rx, ry, a=0.55, z=0.002):
    """Bóng đổ mềm hình elip dưới vật (rx, ry theo trục x, y của M). Vẽ ngay sau sàn."""
    ang = np.linspace(0, 2 * np.pi, 28, endpoint=False)
    o = M[:3, 3]
    ex, ey = M[:3, 0].copy(), M[:3, 1].copy()
    ex[2] = ey[2] = 0
    for k, sc in enumerate((1.35, 1.15, 1.0, 0.8)):
        pts = np.array([[o[0], o[1], z]] * len(ang)) + np.outer(np.cos(ang) * rx * sc, ex) + np.outer(np.sin(ang) * ry * sc, ey)
        S.faces.append((5e5 - k, pts, (0, 0, 0), a * (0.22 if k else 0.18), None))


# ═════════ linh kiện cơ khí ═════════
def p_wheel(S, M, r=0.1, w=0.06, spin=0.0, tire="cao_su", rim="nhom", a=1.0, spokes=5, tread=True, bias=0.0):
    """Bánh xe có lốp gai + mâm nan + ốc. Trục bánh = trục y của M; spin = góc quay (rad)."""
    F = M @ pk_ry(spin) @ pk_rx(-math.pi / 2)          # trục lathe z → trục y của M
    ri = r * 0.68
    p_mesh(S, F, pk_lathe(((ri, -0.45 * w), (0.9 * r, -0.5 * w), (r, -0.3 * w), (r, 0.3 * w), (0.9 * r, 0.5 * w),
                           (ri, 0.45 * w)), 32), tire, a, bias=bias)
    if tread:
        for k in range(22):
            th = 2 * math.pi * k / 22
            p_box(S, F @ pk_rz(th), (0.07 * r, 0.16 * r, 0.42 * w), tire, 0.01 * r, a,
                  (r * 1.0, 0, 0.22 * w * (1 if k % 2 else -1)), bias + 0.002 * r)
    for side in (1, -1):
        zf = side * 0.4 * w
        G = F @ pk_T(z=zf) @ (pk_rx(math.pi) if side < 0 else np.eye(4))
        p_mesh(S, G, pk_cyl(ri, 0.001), "nhua_den", a, bias=bias + 0.004 * r)
        for k in range(spokes):
            th = 2 * math.pi * k / spokes
            p_box(S, G @ pk_rz(th), (ri * 0.95, 0.16 * ri, 0.05 * w), rim, 0.02 * r, a, (ri * 0.48, 0, 0.03 * w),
                  bias + 0.006 * r)
        p_mesh(S, G, pk_lathe(((0, 0), (0.34 * ri, 0), (0.3 * ri, 0.1 * w), (0, 0.13 * w)), 20), rim, a,
               bias=bias + 0.008 * r)
        p_mesh(S, G, pk_ring(ri * 0.9, ri, 0.06 * w), rim, a, bias=bias + 0.005 * r)
        for k in range(5):
            th = 2 * math.pi * (k + 0.5) / 5
            p_mesh(S, G @ pk_T(0.2 * ri * math.cos(th), 0.2 * ri * math.sin(th), 0.1 * w),
                   pk_cyl(0.035 * ri, 0.04 * w, 8), "chrome", a, bias=bias + 0.01 * r)


def p_motor(S, M, r=0.04, L=0.11, spin=0.0, kind="bldc", body="nhom", a=1.0, cable=True):
    """Động cơ, trục hướng +x của M. kind: bldc (thân tròn có rãnh) | stepper (vuông NEMA) | servo_ac (có encoder).
    Trả về điểm đầu trục (toạ độ thế giới)."""
    F = M @ pk_ry(math.pi / 2)                            # lathe z → +x
    if kind == "stepper":
        p_box(S, M, (L * 0.7, 2 * r, 2 * r), "nhua_den", r * 0.08, a, (L * 0.45, 0, 0))
        for x0 in (0.06 * L, 0.86 * L):
            p_box(S, M, (L * 0.14, 2.02 * r, 2.02 * r), "nhom", r * 0.12, a, (x0 + 0.07 * L, 0, 0), 0.001)
        for sy in (-1, 1):
            for sz in (-1, 1):
                p_mesh(S, M @ pk_T(L * 1.0, sy * 0.72 * r, sz * 0.72 * r, ry=math.pi / 2), pk_cyl(0.09 * r, 0.02 * r, 8),
                       "chrome", a, bias=0.002)
        p_mesh(S, F @ pk_T(z=L * 0.99), pk_cyl(0.42 * r, 0.06 * r), "nhom", a, bias=0.001)
    else:
        p_mesh(S, F, pk_lathe(((0, 0), (0.86 * r, 0), (r, 0.06 * L), (r, 0.94 * L), (0.86 * r, L), (0, L)), 28), body, a)
        for z0 in (0.3, 0.45, 0.6):
            p_mesh(S, F @ pk_T(z=z0 * L), pk_ring(r * 0.99, r * 1.012, 0.05 * L), "nhua_den", a, bias=0.002 * r)
        p_mesh(S, F @ pk_T(z=L), pk_cyl(0.5 * r, 0.08 * r, 24, 0.42 * r), "nhom" if body != "nhom" else "thep", a)
        if kind == "servo_ac":
            p_mesh(S, F @ pk_T(z=-0.35 * L), pk_lathe(((0, 0), (0.8 * r, 0), (0.85 * r, 0.35 * L), (0, 0.35 * L)), 24),
                   "nhua_den", a)
    sh = F @ pk_T(z=L) @ pk_rz(spin)
    p_mesh(S, sh, pk_cyl(0.13 * r, 0.6 * r, 14), "chrome", a, bias=0.001)
    p_box(S, sh, (0.06 * r, 0.1 * r, 0.4 * r), "thep", 0, a, (0.13 * r, 0, 0.35 * r), 0.002)
    if cable:
        p0 = pk_P(M, 0.02 * L, 0, r * 0.8)
        p_mesh(S, np.eye(4), pk_tube([p0, p0 + [-0.25 * L, 0, 0.15 * r], p0 + [-0.6 * L, 0, -0.4 * r]], 0.08 * r, 7),
               "nhua_den", a)
    return pk_P(M, L + 0.6 * r, 0, 0)


def p_gear(S, M, r=0.05, teeth=18, w=0.015, spin=0.0, mat="thep", a=1.0, hub="nhom_den"):
    """Bánh răng nằm trong mặt phẳng xy của M (trục quay = z của M)."""
    G = M @ pk_rz(spin)
    p_mesh(S, G, pk_extrude(pk_gear_poly(round(r, 5), int(teeth)), round(w, 5)), mat, a)
    p_mesh(S, G @ pk_T(z=-w * 0.6), pk_cyl(r * 0.32, w * 1.2), hub, a, bias=0.001)
    p_mesh(S, G @ pk_T(z=-w * 0.65), pk_cyl(r * 0.1, w * 1.3, 12), "chrome", a, bias=0.002)


def p_shaft(S, A, B, r=0.008, mat="chrome", a=1.0):
    p_seg(S, A, B, r, mat, a)


# ═════════ điện tử ═════════
def p_chip(S, M, size=0.03, h=0.004, mat="nhua_den", pins=True, a=1.0, lid=None, bias=0.0):
    """Chip QFP (chân 4 cạnh) đặt trên mặt phẳng xy của M; lid="nhom" = chip có nắp kim loại (SoC)."""
    p_box(S, M, (size, size, h), mat, h * 0.2, a, (0, 0, h / 2), bias)
    if lid:
        p_box(S, M, (size * 0.72, size * 0.72, h * 0.3), lid, h * 0.1, a, (0, 0, h * 1.12), bias + 0.0004)
    if pins:
        k = max(5, int(size / 0.0028))
        pw = size / k * 0.42
        for side in range(4):
            R = pk_rz(side * math.pi / 2)
            for i in range(k):
                u = -size / 2 + (i + 0.5) * size / k
                p_box(S, M @ R, (size * 0.1, pw, h * 0.22), "thep", 0, a, (size / 2 + size * 0.04, u, h * 0.15),
                      bias + 0.0002)
    p_mesh(S, M @ pk_T(-size * 0.32, -size * 0.32, h), pk_cyl(size * 0.05, 0.0002, 10), "nhua_xam", a, bias=bias + 0.0005)


def p_pcb(S, M, w=0.1, dl=0.065, kind="pcb", seed=1, parts=True, a=1.0, t=0.0):
    """Bo mạch (đáy ở z=0 của M) có chip, tụ, điện trở, header, cổng USB, lỗ bắt vít, LED nhấp nháy theo t."""
    th = 0.0016
    p_box(S, M, (w, dl, th), kind, 0.0006, a, (0, 0, th / 2), div=6)
    for sx in (-1, 1):
        for sy in (-1, 1):
            p_mesh(S, M @ pk_T(sx * (w / 2 - 0.004), sy * (dl / 2 - 0.004), th), pk_ring(0.0014, 0.0026, 0.0002, 14),
                   "vang", a, bias=0.0005)
    if not parts:
        return
    rnd = np.random.RandomState(seed)
    top = M @ pk_T(z=th)
    p_chip(S, top @ pk_T(-w * 0.12, 0), min(w, dl) * 0.34, 0.003, a=a, bias=0.001)
    for i in range(2):
        p_chip(S, top @ pk_T(w * 0.2, (i - 0.5) * dl * 0.36), min(w, dl) * 0.16, 0.0018, a=a, bias=0.001)
    for i in range(5):
        x, y = w * (0.36 - 0.06 * i), -dl * 0.32
        p_mesh(S, top @ pk_T(x, y), pk_cyl(0.0032, 0.007, 14), "nhua_xanh" if i % 2 else (20, 30, 40), a, bias=0.001)
        p_mesh(S, top @ pk_T(x, y, 0.007), pk_cyl(0.003, 0.0004, 14), "nhom", a, bias=0.0012)
    for _ in range(14):
        x, y = rnd.uniform(-0.42, 0.42) * w, rnd.uniform(0.05, 0.3) * dl
        p_box(S, top, (0.0026, 0.0013, 0.0008), (40, 36, 30) if rnd.rand() < 0.5 else (170, 140, 90), 0, a,
              (x, y, 0.0004), 0.0008)
    n = int(w / 0.0028)
    p_box(S, top, (n * 0.00254, 0.005, 0.0025), "nhua_den", 0.0003, a, (0, dl / 2 - 0.004, 0.00125), 0.001)
    for i in range(n):
        p_box(S, top, (0.0007, 0.0007, 0.006), "vang", 0, a, ((i - n / 2 + 0.5) * 0.00254, dl / 2 - 0.004, 0.0045),
              0.0015)
    p_box(S, top, (0.009, 0.007, 0.0032), "thep", 0.001, a, (-w / 2 + 0.003, -dl * 0.1, 0.0016), 0.001)
    on = (math.sin(t * 6) > 0)
    p_box(S, top, (0.002, 0.0012, 0.0008), ("phat", (90, 255, 140)) if on else (30, 70, 40), 0, a,
          (w * 0.38, dl * 0.05, 0.0004), 0.001)


def p_fan(S, M, r=0.02, spin=0.0, a=1.0, frame="nhua_den", blade="nhua_den"):
    """Quạt tản nhiệt hướng +z của M: khung vuông, 7 cánh xoay theo spin."""
    p_box(S, M, (2.2 * r, 2.2 * r, 0.3 * r), frame, 0.15 * r, a, (0, 0, 0.15 * r))
    p_mesh(S, M @ pk_T(z=0.3 * r), pk_cyl(r * 1.0, 0.0005, 30), (8, 10, 14), a, bias=0.0005)
    G = M @ pk_T(z=0.32 * r) @ pk_rz(spin)
    blade_poly = ((0.28 * r, -0.12 * r), (0.95 * r, -0.28 * r), (0.98 * r, 0.12 * r), (0.3 * r, 0.12 * r))
    for k in range(7):
        p_mesh(S, G @ pk_rz(2 * math.pi * k / 7) @ pk_rx(0.35), pk_extrude(blade_poly, 0.02 * r), blade, a, cull=False,
               bias=0.001)
    p_mesh(S, G, pk_cyl(0.3 * r, 0.06 * r, 20), blade, a, bias=0.0015)


def p_heatsink(S, M, w=0.06, dl=0.05, h=0.02, fins=11, mat="nhom_den", a=1.0):
    p_box(S, M, (w, dl, 0.18 * h), mat, 0.001, a, (0, 0, 0.09 * h))
    for i in range(fins):
        x = -w / 2 + (i + 0.5) * w / fins
        p_box(S, M, (w / fins * 0.32, dl, h), mat, 0.0003, a, (x, 0, h / 2), 0.0005)


def p_compute(S, M, kind="jetson", fan=0.0, a=1.0, t=0.0):
    """Máy tính nhúng thật: jetson (bo đế đen + module + tản nhiệt + quạt + cổng), pi (Raspberry Pi xanh lá), ipc
    (máy tính công nghiệp không quạt). Đáy ở z=0 của M, mặt cổng hướng -y."""
    if kind == "pi":
        w, dl = 0.085, 0.056
        p_pcb(S, M, w, dl, "pcb", seed=3, parts=False, a=a)
        top = M @ pk_T(z=0.0016)
        p_chip(S, top @ pk_T(-0.012, -0.002), 0.016, 0.0018, a=a, lid="nhom", bias=0.001)
        p_chip(S, top @ pk_T(0.008, -0.002), 0.012, 0.0012, a=a, pins=False, bias=0.001)
        for y in (-0.018, 0.004):
            p_box(S, top, (0.017, 0.013, 0.015), "thep", 0.0008, a, (w / 2 - 0.006, y, 0.0075), 0.001)
        p_box(S, top, (0.021, 0.016, 0.013), "thep", 0.0008, a, (w / 2 - 0.008, 0.019, 0.0065), 0.001)
        p_box(S, top, (0.05, 0.005, 0.0025), "nhua_den", 0.0003, a, (-0.008, dl / 2 - 0.0035, 0.00125), 0.001)
        for i in range(20):
            for j in (0, 1):
                p_box(S, top, (0.0007, 0.0007, 0.006), "vang", 0, a, (-0.032 + i * 0.00254, dl / 2 - 0.0047 + j * 0.0025,
                                                                       0.0045), 0.0015)
        return
    if kind == "ipc":
        p_box(S, M, (0.2, 0.15, 0.06), "nhom_den", 0.004, a, (0, 0, 0.03))
        for i in range(12):
            p_box(S, M, (0.004, 0.15, 0.018), "nhom_den", 0.0008, a, (-0.09 + i * 0.0164, 0, 0.068), 0.001)
        for x, kind_ in ((-0.07, "usb"), (-0.045, "usb"), (-0.015, "lan"), (0.015, "lan"), (0.05, "hdmi")):
            dims = (0.013, 0.004, 0.006) if kind_ == "usb" else (0.015, 0.004, 0.012) if kind_ == "lan" else (0.015, 0.004,
                                                                                                             0.006)
            p_box(S, M, dims, "thep", 0.0006, a, (x, -0.0755, 0.03), 0.001)
        p_box(S, M, (0.006, 0.003, 0.003), ("phat", (80, 220, 255)), 0, a, (0.085, -0.0755, 0.045), 0.001)
        return
    w, dl = 0.1, 0.08
    p_pcb(S, M, w, dl, "pcb_den", seed=5, parts=False, a=a)
    top = M @ pk_T(z=0.0016)
    for x, h in ((-0.036, 0.014), (-0.02, 0.014)):
        p_box(S, top, (0.014, 0.017, h), "thep", 0.0008, a, (x, -dl / 2 + 0.008, h / 2), 0.001)
        p_box(S, top, (0.011, 0.003, 0.0015), "nhua_xanh", 0, a, (x, -dl / 2 - 0.0001, h * 0.3), 0.002)
        p_box(S, top, (0.011, 0.003, 0.0015), "nhua_xanh", 0, a, (x, -dl / 2 - 0.0001, h * 0.75), 0.002)
    p_box(S, top, (0.016, 0.021, 0.0135), "thep", 0.0008, a, (-0.002, -dl / 2 + 0.01, 0.0068), 0.001)
    p_box(S, top, (0.015, 0.008, 0.006), "thep", 0.0008, a, (0.018, -dl / 2 + 0.004, 0.003), 0.001)
    p_mesh(S, top @ pk_T(0.038, -dl / 2 + 0.005, 0.005, rx=math.pi / 2), pk_cyl(0.004, 0.012, 16), "nhua_den", a, bias=0.001)
    mod = top @ pk_T(0.004, 0.008, 0.006)
    for sx in (-1, 1):
        for sy in (-1, 1):
            p_mesh(S, top @ pk_T(0.004 + sx * 0.03, 0.008 + sy * 0.02), pk_cyl(0.0018, 0.006, 8), "vang", a, bias=0.001)
    p_box(S, mod, (0.07, 0.045, 0.0014), "pcb", 0.0005, a, (0, 0, 0.0007), div=3)
    p_heatsink(S, mod @ pk_T(z=0.0014), 0.07, 0.05, 0.02, 13, "nhom_den", a)
    p_fan(S, mod @ pk_T(z=0.0214), 0.019, fan, a)
    p_box(S, top, (0.0025, 0.0015, 0.001), ("phat", (90, 255, 140)) if math.sin(t * 5) > -0.3 else (30, 70, 40), 0,
          a, (0.044, -dl / 2 + 0.003, 0.0005), 0.001)


def p_lidar(S, M, r=0.045, spin=0.0, a=1.0, beam=(255, 60, 70)):
    """Lidar 2D/3D đặt đứng trên M: đế, cửa kính tối, đầu quay. Trả về tâm quang học (để vẽ tia)."""
    h = 1.5 * r
    p_mesh(S, M, pk_lathe(((0, 0), (r, 0), (r, 0.35 * h), (0.96 * r, 0.38 * h), (0, 0.38 * h)), 30), "nhua_den", a)
    p_mesh(S, M @ pk_T(z=0.38 * h), pk_cyl(0.94 * r, 0.36 * h, 30), "kinh", a)
    p_mesh(S, M @ pk_T(z=0.74 * h), pk_lathe(((0, 0), (0.97 * r, 0), (r, 0.12 * h), (0.85 * r, 0.26 * h),
                                              (0, 0.28 * h)), 30), "nhua_den", a)
    head = M @ pk_T(z=0.56 * h) @ pk_rz(spin)
    p_box(S, head, (0.3 * r, 0.42 * r, 0.22 * h), "nhom", 0.02 * r, a, (0.55 * r, 0, 0), 0.0005)
    o = pk_P(head, 0.94 * r, 0, 0)
    p_glow(S, o, 3, beam, 0.9 * a)
    return pk_P(M, 0, 0, 0.56 * h)


def p_depth_cam(S, M, w=0.09, a=1.0, body="nhom"):
    """Camera chiều sâu dạng thanh (kiểu RealSense), mặt kính hướng +x."""
    p_box(S, M, (0.025, w, 0.025), body, 0.011, a)
    p_box(S, M, (0.002, w * 0.9, 0.018), "kinh", 0.002, a, (0.0125, 0, 0), 0.001)
    for y, rr in ((-0.33, 0.0042), (0.0, 0.0034), (0.17, 0.0034), (0.33, 0.0042)):
        G = M @ pk_T(0.0133, y * w, 0, ry=math.pi / 2)
        p_mesh(S, G, pk_ring(rr * 0.75, rr, 0.0006, 18), "nhua_den", a, bias=0.002)
        p_mesh(S, G, pk_cyl(rr * 0.75, 0.0005, 18), (14, 18, 28), a, bias=0.0021)
    p_box(S, M, (0.001, 0.002, 0.002), ("phat", (255, 60, 60)), 0, a, (0.0136, -0.17 * w, 0.0), 0.0025)
    p_mesh(S, M @ pk_T(z=-0.042), pk_cyl(0.005, 0.03, 14), "nhua_den", a)


def p_ultrasonic(S, M, a=1.0):
    """Cảm biến siêu âm (2 "mắt" lưới bạc trên bo xanh), mặt cảm biến hướng +x."""
    G = M @ pk_ry(-math.pi / 2)
    p_box(S, G, (0.045, 0.02, 0.0016), "pcb_xanh", 0.0006, a)
    for y in (-0.013, 0.013):
        E = G @ pk_T(y, 0, -0.0008) @ pk_rx(math.pi)
        p_mesh(S, E, pk_ring(0.007, 0.008, 0.012, 24), "nhom", a, bias=0.001)
        p_mesh(S, E @ pk_T(z=0.0118), pk_cyl(0.007, 0.0003, 24), (60, 64, 70), a, bias=0.0012)


def p_battery(S, M, dims=(0.3, 0.18, 0.12), level=0.8, mat="nhua_xam", a=1.0, label="son_xanh"):
    """Khối pin: thân bo góc, cực +/−, dải nhãn, 5 vạch mức pin phát sáng (level 0–1) ở mặt +x. Đáy z=0."""
    x, y, z = dims
    p_box(S, M, dims, mat, min(dims) * 0.08, a, (0, 0, z / 2), div=2)
    p_box(S, M, (0.004, y * 0.92, z * 0.32), label, 0.001, a, (x / 2 + 0.001, 0, z * 0.55), 0.001)
    for i in range(5):
        on = i < round(level * 5)
        col = ("phat", (90, 240, 120) if level > 0.35 else (255, 170, 60) if level > 0.15 else (255, 70, 70)) if on else (40, 46, 54)
        p_box(S, M, (0.003, y * 0.1, z * 0.08), col, 0, a, (x / 2 + 0.003, (i - 2) * y * 0.13, z * 0.22), 0.002)
    for sy, m in ((-1, "son_do"), (1, "nhua_den")):
        p_mesh(S, M @ pk_T(x * 0.3, sy * y * 0.3, z), pk_cyl(min(dims) * 0.09, min(dims) * 0.08, 18), m, a, bias=0.001)
        p_mesh(S, M @ pk_T(x * 0.3, sy * y * 0.3, z + min(dims) * 0.08), pk_cyl(min(dims) * 0.04, min(dims) * 0.06, 12),
               "dong", a, bias=0.002)


def p_estop(S, M, s=0.04, pressed=0.0, a=1.0):
    """Nút dừng khẩn (nấm đỏ trên đế vàng)."""
    p_box(S, M, (s * 1.4, s * 1.4, s * 0.5), "son_vang", s * 0.12, a, (0, 0, s * 0.25))
    p_mesh(S, M @ pk_T(z=s * 0.5 - pressed * s * 0.15), pk_lathe(((0, 0), (0.35 * s, 0), (0.35 * s, 0.25 * s),
                                                                 (0.6 * s, 0.32 * s), (0.55 * s, 0.48 * s), (0, 0.55 * s)), 24),
           "son_do", a)


def p_cable(S, pts, r=0.005, mat="nhua_den", a=1.0):
    p_mesh(S, np.eye(4), pk_tube(pts, r, 7), mat, a)


# ═════════ robot ═════════
def p_arm(S, M, q=(0, 0, 0, 0, 0, 0), s=1.0, color="son_cam", grip=0.5, a=1.0):
    """Cánh tay robot công nghiệp 6 bậc (cao ≈ 1.1·s). q = 6 góc khớp (rad): q0 xoay đế, q1 vai (+ ngả ra trước),
    q2 khuỷu, q3 xoay cổ tay, q4 gập cổ tay, q5 xoay mặt bích. grip 0 (đóng)…1 (mở). Trả về điểm giữa hai ngón kẹp."""
    j = "nhom_den"
    p_shadow(S, M, 0.3 * s, 0.3 * s, 0.5 * a)
    p_mesh(S, M, pk_lathe(((0, 0), (0.19 * s, 0), (0.19 * s, 0.03 * s), (0.16 * s, 0.07 * s), (0, 0.07 * s)), 32), "nhua_den",
           a)
    for k in range(6):
        th = 2 * math.pi * (k + 0.5) / 6
        p_mesh(S, M @ pk_T(0.165 * s * math.cos(th), 0.165 * s * math.sin(th), 0.05 * s), pk_cyl(0.01 * s, 0.006 * s, 8),
               "chrome", a, bias=0.002)
    F1 = M @ pk_T(z=0.07 * s) @ pk_rz(q[0])
    p_mesh(S, F1, pk_lathe(((0, 0), (0.15 * s, 0), (0.15 * s, 0.1 * s), (0.12 * s, 0.13 * s), (0, 0.13 * s)), 32), color, a)
    p_box(S, F1, (0.2 * s, 0.24 * s, 0.16 * s), color, 0.05 * s, a, (0, 0, 0.2 * s))
    sh = F1 @ pk_T(z=0.24 * s)
    for sy in (-1, 1):
        p_mesh(S, sh @ pk_T(y=sy * 0.12 * s) @ pk_rx(-sy * math.pi / 2), pk_cyl(0.085 * s, 0.03 * s, 28), j, a, bias=0.002)
    p_motor(S, sh @ pk_T(-0.02 * s, 0.13 * s, 0) @ pk_rz(math.pi / 2), 0.05 * s, 0.09 * s, 0, "servo_ac", "nhom", a,
            cable=False)
    F2 = sh @ pk_ry(q[1])
    p_box(S, F2, (0.13 * s, 0.13 * s, 0.56 * s), color, 0.05 * s, a, (0, 0, 0.27 * s), div=2)
    p_box(S, F2, (0.005 * s, 0.09 * s, 0.4 * s), "nhua_den", 0.002 * s, a, (0.066 * s, 0, 0.28 * s), 0.003)
    el = F2 @ pk_T(z=0.54 * s)
    for sy in (-1, 1):
        p_mesh(S, el @ pk_T(y=sy * 0.075 * s) @ pk_rx(-sy * math.pi / 2), pk_cyl(0.07 * s, 0.02 * s, 28), j, a, bias=0.002)
    F3 = el @ pk_ry(q[2])
    p_box(S, F3, (0.16 * s, 0.14 * s, 0.14 * s), color, 0.05 * s, a, (0.02 * s, 0, 0))
    p_mesh(S, F3 @ pk_T(0.08 * s) @ pk_ry(math.pi / 2), pk_cyl(0.06 * s, 0.38 * s, 26, 0.05 * s), color, a)
    F4 = F3 @ pk_T(0.46 * s) @ pk_rx(q[3])
    p_mesh(S, F4 @ pk_rx(math.pi / 2) @ pk_T(z=-0.05 * s), pk_cyl(0.05 * s, 0.1 * s, 24), j, a)
    F5 = F4 @ pk_ry(q[4])
    p_mesh(S, F5 @ pk_ry(math.pi / 2), pk_cyl(0.04 * s, 0.08 * s, 24, 0.035 * s), color, a, bias=0.001)
    F6 = F5 @ pk_T(0.08 * s) @ pk_rx(q[5])
    p_mesh(S, F6 @ pk_ry(math.pi / 2), pk_cyl(0.042 * s, 0.015 * s, 24), "thep", a, bias=0.002)
    p_box(S, F6, (0.04 * s, 0.1 * s, 0.05 * s), "nhua_den", 0.008 * s, a, (0.035 * s, 0, 0), 0.002)
    g = 0.012 * s + 0.03 * s * min(1.0, max(0.0, grip))
    for sy in (-1, 1):
        p_box(S, F6, (0.07 * s, 0.012 * s, 0.035 * s), "nhom", 0.003 * s, a, (0.09 * s, sy * g, 0), 0.003)
    return pk_P(F6, 0.11 * s, 0, 0)


def p_amr(S, M, wheel=0.0, lidar=0.0, color="nhua_trang", light=(60, 220, 255), a=1.0, L=0.9, W=0.6, H=0.3, top=True):
    """Robot tự hành AMR kiểu kho hàng: thân bo góc trắng, váy đen, dải đèn trạng thái, lidar ở góc, bánh chủ động,
    nút dừng khẩn. Đầu xe hướng +x. Trả về ma trận mặt nóc (đặt hàng lên trên bằng ``top_M @ pk_T(...)``)."""
    p_shadow(S, M, L * 0.6, W * 0.6, 0.55 * a)
    for sx in (1, -1):
        for sy in (1, -1):
            p_mesh(S, M @ pk_T(sx * L * 0.36, sy * W * 0.36, 0.0), pk_cyl(0.03, 0.03, 12), "nhua_den", a)
    for sy in (1, -1):
        p_wheel(S, M @ pk_T(0, sy * (W / 2 - 0.035), 0.075), 0.075, 0.05, wheel, a=a, spokes=5)
    p_box(S, M, (L, W, H * 0.35), "nhua_den", 0.04, a, (0, 0, H * 0.32), div=2)
    p_box(S, M, (L * 0.97, W * 0.97, H * 0.62), color, 0.06, a, (0, 0, H * 0.66), div=3)
    for sy in (1, -1):
        p_box(S, M, (L * 0.7, 0.006, 0.012), ("phat", light), 0.003, a, (0, sy * W * 0.485, H * 0.52), 0.004)
    p_box(S, M, (0.006, W * 0.6, 0.012), ("phat", light), 0.003, a, (L * 0.485, 0, H * 0.52), 0.004)
    p_box(S, M, (0.03, W * 0.98, H * 0.18), "cao_su", 0.012, a, (L * 0.49, 0, H * 0.27), 0.002)
    p_box(S, M, (0.03, W * 0.98, H * 0.18), "cao_su", 0.012, a, (-L * 0.49, 0, H * 0.27), 0.002)
    for sx, sy in ((1, 1), (-1, -1)):
        p_box(S, M, (0.09, 0.09, 0.05), (10, 12, 16), 0.01, a, (sx * L * 0.45, sy * W * 0.43, H * 0.32), 0.004)
        p_lidar(S, M @ pk_T(sx * L * 0.44, sy * W * 0.42, H * 0.3), 0.025, lidar, a * 0.95)
    if top:
        p_box(S, M, (L * 0.8, W * 0.8, 0.012), "nhua_xam", 0.004, a, (0, 0, H * 0.975), 0.003, div=2)
    p_estop(S, M @ pk_T(-L * 0.4, W * 0.36, H * 0.97), 0.035, 0, a)
    return M @ pk_T(z=H * 0.98 + 0.006)


def p_humanoid(S, M, pose=None, s=1.0, shell="nhua_trang", joint="nhua_den", visor=True, a=1.0, kind="robot",
               shirt="vai", pants="vai_jean"):
    """Robot hình người (kind="robot") hoặc người (kind="nguoi", da + áo + quần). Cao ≈ 1.7·s, mặt hướng +x, đứng
    trên z=0 của M. pose (rad): than (xoay thân), dau, vai_t/vai_p (vung tay +trước), dang_t/dang_p (dang tay),
    khuyu_t/khuyu_p (gập khuỷu), hong_t/hong_p (đá chân +trước), goi_t/goi_p (gập gối). Dùng pk_walk(phase) để đi."""
    q = dict(pose or {})
    g = lambda k: float(q.get(k, 0.0))  # noqa: E731
    person = kind == "nguoi"
    body_m, arm_m, leg_m = (shirt, shirt, pants) if person else (shell, shell, shell)
    skin, jm = ("da", "da") if person else (shell, joint)
    p_shadow(S, M, 0.22 * s, 0.25 * s, 0.5 * a)
    dn = np.array([0, 0, -1.0])

    def rot(pitch, roll):
        return (pk_ry(-pitch) @ pk_rx(roll))[:3, :3] @ dn
    W = lambda x, y, z: pk_P(M, x * s, y * s, z * s)  # noqa: E731
    for side, sfx in ((1, "_t"), (-1, "_p")):
        R = M[:3, :3]
        hip = W(0, side * 0.1, 0.93)
        knee = hip + R @ rot(g("hong" + sfx), 0) * 0.44 * s
        ankle = knee + R @ rot(g("hong" + sfx) - g("goi" + sfx), 0) * 0.43 * s
        p_seg(S, hip, knee, 0.068 * s, leg_m if person else shell, a)
        p_seg(S, knee, ankle, 0.055 * s, leg_m if person else shell, a)
        if not person:
            p_mesh(S, pk_T(*knee), pk_sphere(0.06 * s, 14, 7), jm, a, bias=0.01 * s)
        F = np.eye(4)
        F[:3, :3], F[:3, 3] = R, ankle
        p_box(S, F, (0.25 * s, 0.1 * s, 0.07 * s), "nhua_den" if not person else "cao_su", 0.03 * s, a, (0.05 * s, 0, -0.03 * s))
    T = M @ pk_T(z=0.95 * s) @ pk_rz(g("than"))
    p_box(S, T, (0.2 * s, 0.32 * s, 0.14 * s), joint if not person else pants, 0.05 * s, a, (0, 0, 0))
    p_box(S, T, (0.24 * s, 0.38 * s, 0.44 * s), body_m, 0.09 * s, a, (0, 0, 0.3 * s), div=2)
    if not person:
        p_box(S, T, (0.02 * s, 0.2 * s, 0.14 * s), "nhua_den", 0.01 * s, a, (0.12 * s, 0, 0.36 * s), 0.01 * s)
        p_box(S, T, (0.004 * s, 0.12 * s, 0.01 * s), ("phat", (60, 220, 255)), 0, a, (0.132 * s, 0, 0.4 * s), 0.02 * s)
    p_seg(S, pk_P(T, 0, 0, 0.5 * s), pk_P(T, 0, 0, 0.6 * s), 0.05 * s, jm if not person else skin, a)
    Hd = T @ pk_T(z=0.68 * s) @ pk_rz(g("dau"))
    if person:
        p_mesh(S, Hd @ pk_T(z=-0.11 * s), pk_capsule(0.24 * s, 0.1 * s, 16), "da", a)
        p_mesh(S, Hd @ pk_T(-0.012 * s, 0, 0.03 * s), pk_sphere(0.105 * s, 16, 8), "toc", a, bias=-0.004 * s)
    else:
        p_box(S, Hd, (0.22 * s, 0.2 * s, 0.24 * s), shell, 0.08 * s, a)
        if visor:
            p_box(S, Hd, (0.03 * s, 0.17 * s, 0.09 * s), "kinh", 0.03 * s, a, (0.1 * s, 0, 0.01 * s), 0.01 * s)
            for y in (-0.04, 0.04):
                p_glow(S, pk_P(Hd, 0.118 * s, y * s, 0.015 * s), 2.5, (90, 230, 255), 0.9 * a)
    for side, sfx in ((1, "_t"), (-1, "_p")):
        shp = pk_P(T, 0, side * 0.23 * s, 0.46 * s)
        Rt = T[:3, :3]
        up_d = Rt @ rot(g("vai" + sfx), side * (0.12 + g("dang" + sfx)))
        elb = shp + up_d * 0.29 * s
        fo_d = Rt @ rot(g("vai" + sfx) + g("khuyu" + sfx), side * (0.12 + g("dang" + sfx)))
        wr = elb + fo_d * 0.27 * s
        p_mesh(S, pk_T(*shp), pk_sphere(0.075 * s, 16, 8), jm if not person else arm_m, a)
        p_seg(S, shp, elb, 0.052 * s, arm_m, a)
        p_seg(S, elb, wr, 0.045 * s, arm_m if not person else skin, a)
        if not person:
            p_mesh(S, pk_T(*elb), pk_sphere(0.05 * s, 14, 7), jm, a, bias=0.01 * s)
        p_seg(S, wr, wr + fo_d * 0.1 * s, 0.04 * s, "nhua_den" if not person else skin, a)
    return pk_P(T, 0, 0, 0.8 * s)


def pk_walk(phase, amp=0.45):
    """Tư thế đi bộ cho p_humanoid theo pha (rad, tăng dần theo thời gian)."""
    sn = math.sin(phase)
    return dict(hong_t=amp * sn, hong_p=-amp * sn, goi_t=max(0.0, -math.sin(phase - 0.6)) * amp * 1.6,
                goi_p=max(0.0, math.sin(phase - 0.6)) * amp * 1.6, vai_t=-amp * 0.8 * sn, vai_p=amp * 0.8 * sn,
                khuyu_t=0.35, khuyu_p=0.35)


def p_quadruped(S, M, phase=0.0, s=1.0, color="nhua_xam", a=1.0, stride=0.35):
    """Robot chó 4 chân (dài ≈ 0.7·s), đầu hướng +x, bước đi theo phase."""
    p_shadow(S, M, 0.42 * s, 0.22 * s, 0.5 * a)
    hb = 0.42 * s
    B = M @ pk_T(z=hb + 0.01 * s * math.sin(2 * phase))
    p_box(S, B, (0.62 * s, 0.24 * s, 0.14 * s), color, 0.05 * s, a, div=2)
    p_box(S, B, (0.3 * s, 0.2 * s, 0.03 * s), "nhua_den", 0.01 * s, a, (-0.05 * s, 0, 0.08 * s), 0.003)
    p_box(S, B, (0.1 * s, 0.18 * s, 0.1 * s), "nhua_den", 0.03 * s, a, (0.33 * s, 0, 0.01 * s), 0.002)
    p_box(S, B, (0.01 * s, 0.13 * s, 0.04 * s), "kinh", 0.008 * s, a, (0.38 * s, 0, 0.01 * s), 0.004)
    for sx, sy, off in ((1, 1, 0), (-1, -1, 0), (1, -1, math.pi), (-1, 1, math.pi)):
        ph = phase + off
        hip = pk_P(B, sx * 0.24 * s, sy * 0.15 * s, -0.02 * s)
        th = stride * math.sin(ph)
        lift = max(0.0, math.cos(ph)) * 0.5
        thigh = (pk_ry(-(th + 0.5)))[:3, :3] @ np.array([0, 0, -1.0])
        knee = hip + M[:3, :3] @ thigh * 0.22 * s
        shin = (pk_ry(-(th - 0.6 - lift)))[:3, :3] @ np.array([0, 0, -1.0])
        foot = knee + M[:3, :3] @ shin * 0.23 * s
        p_mesh(S, pk_T(*hip), pk_sphere(0.05 * s, 14, 7), "nhua_den", a)
        p_seg(S, hip, knee, 0.042 * s, color, a)
        p_seg(S, knee, foot, 0.028 * s, "nhua_den", a)
        p_mesh(S, pk_T(*foot), pk_sphere(0.03 * s, 10, 5), "cao_su", a, bias=0.003 * s)


def p_drone(S, M, prop=0.0, s=1.0, color="nhua_den", a=1.0, blur=True):
    """Drone 4 cánh (rộng ≈ 0.45·s), mũi hướng +x. prop = góc cánh quạt (rad)."""
    p_box(S, M, (0.14 * s, 0.09 * s, 0.045 * s), color, 0.018 * s, a)
    p_box(S, M, (0.11 * s, 0.075 * s, 0.02 * s), "son_trang" if color == "nhua_den" else "nhua_den", 0.009 * s, a,
          (0, 0, 0.028 * s), 0.002)
    for k in range(4):
        th = math.pi / 4 + k * math.pi / 2
        R = M @ pk_rz(th)
        p_box(S, R, (0.17 * s, 0.018 * s, 0.012 * s), color, 0.005 * s, a, (0.12 * s, 0, 0.005 * s))
        mt = R @ pk_T(0.2 * s, 0, 0)
        p_mesh(S, mt, pk_cyl(0.018 * s, 0.026 * s, 18), "nhom_den", a)
        G = mt @ pk_T(z=0.029 * s) @ pk_rz(prop * (1 if k % 2 else -1))
        for b in (0, math.pi):
            p_mesh(S, G @ pk_rz(b) @ pk_rx(0.18), pk_extrude(((0.01 * s, -0.008 * s), (0.12 * s, -0.012 * s),
                                                              (0.125 * s, 0.004 * s), (0.01 * s, 0.008 * s)), 0.002 * s),
                   "nhua_den" if color != "nhua_den" else "nhua_xam", a, cull=False, bias=0.002)
        if blur:
            p_mesh(S, mt @ pk_T(z=0.03 * s), pk_cyl(0.125 * s, 0.0005, 28), (190, 200, 215), 0.12 * a, bias=0.001)
        p_glow(S, pk_P(mt, 0.0, 0, -0.012 * s), 2.5, (60, 255, 120) if k in (0, 3) else (255, 60, 60), 0.85 * a)
    for sy in (-1, 1):
        p_seg(S, pk_P(M, 0.04 * s, sy * 0.05 * s, -0.02 * s), pk_P(M, 0.05 * s, sy * 0.07 * s, -0.09 * s), 0.005 * s,
              "nhua_den", a)
        p_seg(S, pk_P(M, -0.07 * s, sy * 0.07 * s, -0.09 * s), pk_P(M, 0.09 * s, sy * 0.07 * s, -0.09 * s), 0.006 * s,
              "nhua_den", a)
    p_mesh(S, M @ pk_T(0.075 * s, 0, -0.03 * s), pk_sphere(0.022 * s, 16, 8), "nhua_den", a)
    p_mesh(S, M @ pk_T(0.094 * s, 0, -0.03 * s, ry=math.pi / 2), pk_cyl(0.01 * s, 0.006 * s, 16), "kinh", a, bias=0.002)


def p_car(S, M, color="son_xanh", wheel=0.0, s=1.0, a=1.0, lights=True):
    """Ô tô (dài ≈ 1.0·s), đầu xe hướng +x, bánh chạm z=0."""
    p_shadow(S, M, 0.55 * s, 0.27 * s, 0.6 * a)
    body = [(-0.5, 0.07), (-0.43, 0.07)]
    body += [(-0.32 + 0.105 * math.cos(t), 0.09 + 0.105 * math.sin(t)) for t in np.linspace(math.pi, 0, 9)]
    body += [(0.21, 0.07)]
    body += [(0.32 + 0.105 * math.cos(t), 0.09 + 0.105 * math.sin(t)) for t in np.linspace(math.pi, 0, 9)]
    body += [(0.47, 0.07), (0.52, 0.12), (0.515, 0.19), (0.3, 0.235), (-0.3, 0.245), (-0.49, 0.225), (-0.52, 0.14)]
    poly = tuple((round(x * s, 5), round(z * s, 5)) for x, z in body)
    side = M @ pk_rx(math.pi / 2)
    p_mesh(S, side, pk_extrude(poly, round(0.46 * s, 5)), color, a)
    glass = tuple((round(x * s, 5), round(z * s, 5)) for x, z in ((0.24, 0.235), (0.07, 0.355), (-0.2, 0.36), (-0.37, 0.24)))
    p_mesh(S, side, pk_extrude(glass, round(0.4 * s, 5)), "kinh", a)
    roof = tuple((round(x * s, 5), round(z * s, 5)) for x, z in ((0.075, 0.352), (-0.205, 0.356), (-0.2, 0.372), (0.07, 0.37)))
    p_mesh(S, side, pk_extrude(roof, round(0.41 * s, 5)), color, a, bias=0.002 * s)
    p_box(S, M, (0.03 * s, 0.405 * s, 0.12 * s), color, 0.006 * s, a, (-0.07 * s, 0, 0.3 * s), 0.003 * s)
    for sx in (1, -1):
        for sy in (1, -1):
            p_wheel(S, M @ pk_T(0.32 * s * sx, 0.2 * s * sy, 0.09 * s), 0.088 * s, 0.07 * s, wheel, a=a, tread=False)
    if lights:
        for sy in (1, -1):
            p_box(S, M, (0.01 * s, 0.07 * s, 0.025 * s), ("phat", (255, 244, 214)), 0.004 * s, a,
                  (0.515 * s, sy * 0.15 * s, 0.165 * s), 0.004 * s)
            p_box(S, M, (0.01 * s, 0.08 * s, 0.02 * s), ("phat", (255, 50, 50)), 0.004 * s, a,
                  (-0.518 * s, sy * 0.15 * s, 0.19 * s), 0.004 * s)


# ═════════ nhà xưởng, kho, văn phòng ═════════
def p_carton(S, M, dims=(0.3, 0.25, 0.22), a=1.0, label=True):
    """Thùng carton có băng keo + nhãn. Đáy z=0."""
    x, y, z = dims
    p_box(S, M, dims, "carton", 0.006, a, (0, 0, z / 2), div=2)
    p_box(S, M, (x * 1.002, y * 0.18, 0.002), (205, 170, 120), 0, a, (0, 0, z + 0.001), 0.002)
    if label:
        p_box(S, M, (0.002, y * 0.4, z * 0.3), "son_trang", 0, a, (x / 2 + 0.001, -y * 0.15, z * 0.55), 0.002)


def p_pallet(S, M, a=1.0, w=1.2, dl=0.8):
    for i in range(7):
        p_box(S, M, (w, dl / 9, 0.02), "go", 0.002, a, (0, -dl / 2 + (i + 0.5) * dl / 7, 0.13))
    for y in (-dl / 2 + 0.05, 0, dl / 2 - 0.05):
        for x in (-w / 2 + 0.06, 0, w / 2 - 0.06):
            p_box(S, M, (0.12, 0.1, 0.1), "go", 0.004, a, (x, y, 0.07))
        p_box(S, M, (w, 0.1, 0.02), "go", 0.002, a, (0, y, 0.01))


def p_rack(S, M, w=1.6, d=0.6, h=1.8, levels=4, seed=2, a=1.0, boxes=True):
    """Kệ kho hàng: cột xanh, thanh ngang cam, hàng carton ngẫu nhiên (theo seed)."""
    for sx in (-1, 1):
        for sy in (-1, 1):
            p_box(S, M, (0.06, 0.05, h), "son_xanh", 0.006, a, (sx * w / 2, sy * d / 2, h / 2))
    rnd = np.random.RandomState(seed)
    for k in range(levels):
        z = 0.12 + k * (h - 0.15) / levels
        for sy in (-1, 1):
            p_box(S, M, (w, 0.05, 0.08), "son_cam", 0.008, a, (0, sy * d / 2, z), 0.002)
        p_box(S, M, (w, d, 0.01), "thep", 0.002, a, (0, 0, z + 0.045), 0.001, div=2)
        if boxes and k < levels:
            x = -w / 2 + 0.06
            while x < w / 2 - 0.25:
                bw = rnd.uniform(0.22, 0.38)
                if rnd.rand() < 0.85:
                    p_carton(S, M @ pk_T(x + bw / 2, rnd.uniform(-0.03, 0.03), z + 0.05),
                             (bw * 0.92, d * rnd.uniform(0.6, 0.85), rnd.uniform(0.18, min(0.34, (h - 0.15) / levels - 0.1))),
                             a, label=rnd.rand() < 0.6)
                x += bw + 0.02


def p_conveyor(S, M, L=1.6, w=0.45, h=0.6, t=0.0, speed=0.3, a=1.0):
    """Băng tải dọc trục x (dài L), mặt băng ở độ cao h, vạch trên băng chạy theo t·speed. Trả về h."""
    for sy in (-1, 1):
        p_box(S, M, (L, 0.03, 0.09), "nhom", 0.006, a, (0, sy * (w / 2 + 0.015), h - 0.02))
        for sx in (-1, 1):
            p_box(S, M, (0.05, 0.05, h - 0.06), "nhom_den", 0.006, a, (sx * (L / 2 - 0.08), sy * w / 2, (h - 0.06) / 2))
    p_box(S, M, (L - 0.04, w, 0.03), "cao_su", 0.01, a, (0, 0, h - 0.015), div=4)
    for sx in (-1, 1):
        p_mesh(S, M @ pk_T(sx * (L / 2 - 0.02), w / 2, h - 0.03) @ pk_rx(math.pi / 2), pk_cyl(0.03, w, 20), "chrome", a)
    step = 0.12
    off = (t * speed) % step
    x = -L / 2 + 0.04 + off
    while x < L / 2 - 0.04:
        p_box(S, M, (0.012, w * 0.96, 0.001), (52, 54, 60), 0, a, (x, 0, h + 0.0005), 0.002)
        x += step
    return h


def p_server(S, M, units=8, t=0.0, a=1.0):
    """Tủ rack server (cao ≈ 0.2 + units·0.11), mặt trước hướng +x, đèn LED nhấp nháy theo t."""
    hh = 0.2 + units * 0.11
    p_box(S, M, (0.7, 0.62, hh), "nhua_den", 0.01, a, (-0.05, 0, hh / 2), div=2)
    for i in range(units):
        z = 0.12 + i * 0.11
        p_box(S, M, (0.02, 0.56, 0.095), "nhom_den", 0.004, a, (0.305, 0, z + 0.05), 0.003)
        for k in range(10):
            p_box(S, M, (0.003, 0.03, 0.06), (24, 26, 30), 0, a, (0.316, -0.22 + k * 0.035, z + 0.05), 0.004)
        for k in range(3):
            on = math.sin(t * (7 + k * 3.1) + i * 1.7 + k) > 0.2
            col = ((80, 255, 140), (255, 190, 60), (80, 180, 255))[k]
            p_box(S, M, (0.003, 0.008, 0.008), ("phat", col) if on else (30, 34, 40), 0, a, (0.317, 0.17 + k * 0.025, z + 0.05),
                  0.005)


def p_laptop(S, M, open_=1.0, screen=(30, 110, 220), a=1.0, body="nhom"):
    """Laptop (rộng 0.34), bàn phím hướng +z, màn hình phát sáng; open_ 0 (gập) … 1 (mở 110°)."""
    p_box(S, M, (0.24, 0.34, 0.016), body, 0.008, a, (0, 0, 0.008), div=2)
    p_box(S, M, (0.11, 0.3, 0.001), "nhua_den", 0.002, a, (0.02, 0, 0.0165), 0.002)
    p_box(S, M, (0.06, 0.1, 0.001), (70, 76, 86), 0.003, a, (0.09, 0, 0.0165), 0.002)
    L = M @ pk_T(-0.12, 0, 0.016) @ pk_ry(-(math.radians(110) * open_))
    p_box(S, L, (0.235, 0.34, 0.008), body, 0.006, a, (0.1175, 0, 0.004), div=2)
    p_box(S, L, (0.2, 0.31, 0.001), ("phat", screen), 0.002, a, (0.12, 0, 0.0085 if open_ > 0.1 else -0.001), 0.003)


def p_phone(S, M, screen=(30, 110, 220), a=1.0):
    """Điện thoại nằm đứng trong mặt phẳng yz, màn hình hướng +x."""
    p_box(S, M, (0.009, 0.075, 0.16), "nhua_den", 0.008, a)
    p_box(S, M, (0.001, 0.068, 0.15), ("phat", screen), 0.006, a, (0.0046, 0, 0), 0.002)


def p_screen(S, M, w=0.6, h=0.36, color=(30, 110, 220), a=1.0, stand=True):
    """Màn hình/TV trên chân đế, mặt hướng +x."""
    if stand:
        p_box(S, M, (0.16, 0.22, 0.012), "nhom_den", 0.005, a, (0, 0, 0.006))
        p_box(S, M, (0.03, 0.05, 0.22), "nhom_den", 0.01, a, (-0.02, 0, 0.11))
    z0 = 0.2 + h / 2 if stand else h / 2
    p_box(S, M, (0.025, w, h), "nhua_den", 0.01, a, (0, 0, z0), div=2)
    p_box(S, M, (0.002, w * 0.95, h * 0.92), ("phat", color), 0.004, a, (0.013, 0, z0), 0.002)


PARTS = ["p_floor", "p_shadow", "p_mesh", "p_box", "p_seg", "p_glow", "p_wheel", "p_motor", "p_gear", "p_shaft",
         "p_chip", "p_pcb", "p_fan", "p_heatsink", "p_compute", "p_lidar", "p_depth_cam", "p_ultrasonic", "p_battery",
         "p_estop", "p_cable", "p_arm", "p_amr", "p_humanoid", "p_quadruped", "p_drone", "p_car", "p_carton",
         "p_pallet", "p_rack", "p_conveyor", "p_server", "p_laptop", "p_phone", "p_screen"]
