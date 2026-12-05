#!/usr/bin/env python3
"""Generate authentic Nigerian & Third Mainland Bridge PBR textures (Albedo, Normal, Roughness) + App Icon."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "game" / "assets" / "textures"
ICON_PATH = REPO_ROOT / "game" / "icon.png"

SIZE = 1024


def tileable_noise(rng: np.random.Generator, size: int, sigma_list: list[tuple[float, float]]) -> np.ndarray:
    acc = np.zeros((size, size), dtype=np.float32)
    for sigma, weight in sigma_list:
        raw = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)
        blurred = gaussian_filter(raw, sigma=sigma, mode="wrap")
        std = float(blurred.std()) + 1e-6
        acc += (blurred / std) * weight
    acc -= acc.min()
    acc /= max(float(acc.max()), 1e-6)
    return acc


def height_to_normal(height: np.ndarray, strength: float = 4.0) -> Image.Image:
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack([(nx / norm) * 0.5 + 0.5, (ny / norm) * 0.5 + 0.5, (nz / norm) * 0.5 + 0.5], axis=-1)
    return Image.fromarray(np.clip(rgb * 255.0, 0, 255).astype(np.uint8), mode="RGB")


def save_pbr_set(name: str, albedo_rgb: np.ndarray, height: np.ndarray, rough: np.ndarray, normal_strength: float = 4.0, size: int = SIZE) -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    img_a = Image.fromarray(np.clip(albedo_rgb, 0, 255).astype(np.uint8), mode="RGB")
    img_n = height_to_normal(height, strength=normal_strength)
    img_r = Image.fromarray(np.clip(rough * 255.0, 0, 255).astype(np.uint8), mode="L")
    if img_a.size[0] != size:
        img_a = img_a.resize((size, size), Image.Resampling.LANCZOS)
        img_n = img_n.resize((size, size), Image.Resampling.LANCZOS)
        img_r = img_r.resize((size, size), Image.Resampling.LANCZOS)
    img_a.save(TEX_DIR / f"{name}_albedo.png")
    img_n.save(TEX_DIR / f"{name}_normal.png")
    img_r.save(TEX_DIR / f"{name}_roughness.png")
    print(f"[tex] Generated PBR set: {name} ({size}x{size})")


def gen_tmb_asphalt(rng: np.random.Generator) -> None:
    # Weathered Third Mainland Bridge 4-lane highway asphalt with steel expansion joints & tire tracks
    grain = tileable_noise(rng, SIZE, [(0.8, 0.52), (3.0, 0.28), (18.0, 0.20)])
    base = 42.0 + grain * 26.0
    rgb = np.stack([base, base + 1.5, base + 3.5], axis=-1)

    x = np.linspace(0, 1, SIZE, endpoint=False)[None, :]
    y = np.linspace(0, 1, SIZE, endpoint=False)[:, None]

    # Dual lane tire-wear darkening
    wear = (
        np.exp(-((x - 0.20) ** 2) / 0.004)
        + np.exp(-((x - 0.36) ** 2) / 0.004)
        + np.exp(-((x - 0.64) ** 2) / 0.004)
        + np.exp(-((x - 0.80) ** 2) / 0.004)
    )
    rgb *= (1.0 - 0.14 * wear)[:, :, None]

    # White dashed lane dividers (at x = 0.50 and subtle shoulders)
    dash = ((y * 3.0) % 1.0 < 0.52)
    center_dash = np.broadcast_to((np.abs(x - 0.50) < 0.012) & dash, (SIZE, SIZE))
    edge_yellow = np.broadcast_to((np.abs(x - 0.045) < 0.013) | (np.abs(x - 0.955) < 0.013), (SIZE, SIZE))
    # Bridge deck steel expansion joint across full width once per tile
    exp_joint = np.broadcast_to(y < 0.016, (SIZE, SIZE))

    rgb[center_dash] = np.array([235.0, 235.0, 228.0]) * (0.86 + 0.14 * grain[center_dash, None])
    rgb[edge_yellow] = np.array([232.0, 190.0, 48.0]) * (0.86 + 0.14 * grain[edge_yellow, None])
    rgb[exp_joint] = np.array([86.0, 90.0, 96.0]) + grain[exp_joint, None] * 18.0

    height = grain * 0.85 - np.where(exp_joint, 0.35, 0.0)
    rough = 0.86 - 0.18 * wear + (grain - 0.5) * 0.10
    rough[center_dash | edge_yellow] = 0.62
    rough[exp_joint] = 0.42
    save_pbr_set("tmb_asphalt", rgb, height, np.clip(rough, 0.38, 0.95), normal_strength=4.5)


def gen_tmb_kerb(rng: np.random.Generator) -> None:
    # Iconic Lagos diagonal black-and-yellow striped concrete Jersey barrier & kerb
    s = 512
    grain = tileable_noise(rng, s, [(1.0, 0.5), (6.0, 0.3), (20.0, 0.2)])
    yy, xx = np.mgrid[0:s, 0:s]
    # Diagonal stripes repeating 4x along U
    diag = (((xx * 4.0) / s) + ((yy * 1.6) / s)) % 1.0
    is_yellow = diag < 0.52

    rgb = np.zeros((s, s, 3), dtype=np.float32)
    yellow = np.stack([236.0 + grain * 18.0, 186.0 + grain * 16.0, 24.0 + grain * 12.0], axis=-1)
    black = np.stack([28.0 + grain * 18.0, 28.0 + grain * 18.0, 30.0 + grain * 18.0], axis=-1)
    rgb = np.where(is_yellow[:, :, None], yellow, black)
    # Concrete seam joints + road spray grime at base
    grime = np.clip((yy / s) * 0.25, 0.0, 0.22)
    rgb *= (1.0 - grime)[:, :, None]

    height = grain * 0.65
    rough = 0.78 + (grain - 0.5) * 0.12
    save_pbr_set("tmb_kerb", rgb, height, rough, normal_strength=3.2, size=512)


def gen_tmb_sign() -> None:
    # Authentic green Nigerian Federal Highway overhead gantry signboard
    w, h = 1024, 512
    img = Image.new("RGB", (w, h), (10, 108, 62))
    draw = ImageDraw.Draw(img)
    # White outer reflective border
    draw.rounded_rectangle([14, 14, w - 14, h - 14], radius=22, outline=(242, 246, 240), width=12)
    draw.line([(w // 2, 26), (w // 2, h - 26)], fill=(242, 246, 240), width=6)

    # Try DejaVu Sans Bold if installed
    font_lg = None
    font_sm = None
    for fp in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if Path(fp).exists():
            font_lg = ImageFont.truetype(fp, 44)
            font_sm = ImageFont.truetype(fp, 30)
            break
    if font_lg is None:
        font_lg = ImageFont.load_default()
        font_sm = ImageFont.load_default()

    # Left panel: ADENIJI ADELE / LAGOS ISLAND
    draw.text((48, 56), "ADENIJI ADELE", fill=(252, 252, 246), font=font_lg)
    draw.text((48, 122), "LAGOS ISLAND / RING RD", fill=(230, 240, 232), font=font_sm)
    draw.text((48, 186), "MARINA  /  CARTER BR.", fill=(246, 208, 72), font=font_sm)
    # Upward white arrow
    draw.polygon([(245, 290), (205, 352), (228, 352), (228, 440), (262, 440), (262, 352), (285, 352)], fill=(250, 252, 246))

    # Right panel: ADEKUNLE / EBUTE METTA / OWORONSHOKI
    draw.text((548, 56), "ADEKUNLE  •  YABA", fill=(252, 252, 246), font=font_lg)
    draw.text((548, 122), "EBUTE METTA  /  MAKOKO", fill=(230, 240, 232), font=font_sm)
    draw.text((548, 186), "OWORONSHOKI  •  F265", fill=(246, 208, 72), font=font_sm)
    draw.polygon([(768, 290), (728, 352), (751, 352), (751, 440), (785, 440), (785, 352), (808, 352)], fill=(250, 252, 246))

    img.save(TEX_DIR / "tmb_sign_albedo.png")
    print("[tex] Generated tmb_sign_albedo.png (1024x512)")


def gen_paving(rng: np.random.Generator) -> None:
    grain = tileable_noise(rng, SIZE, [(1.0, 0.5), (6.0, 0.3), (24.0, 0.2)])
    rows, cols = 16, 8
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    row_idx = (yy * rows) // SIZE
    shift = (row_idx % 2) * (SIZE // (cols * 2))
    u = ((xx + shift) * cols) % SIZE
    v = (yy * rows) % SIZE
    seam = (u < 14) | (v < 14)

    block_hash = ((row_idx * 37 + ((xx + shift) * cols // SIZE) * 17) % 11) / 10.0
    base_r = 152.0 + block_hash * 20.0 + (grain - 0.5) * 20.0
    base_g = 144.0 + block_hash * 18.0 + (grain - 0.5) * 18.0
    base_b = 132.0 + block_hash * 16.0 + (grain - 0.5) * 16.0
    rgb = np.stack([base_r, base_g, base_b], axis=-1)
    rgb[seam] *= 0.62

    height = grain * 0.5 + np.where(seam, 0.0, 0.5)
    height = gaussian_filter(height, sigma=1.2, mode="wrap")
    rough = np.where(seam, 0.94, 0.78 + (grain - 0.5) * 0.12)
    save_pbr_set("paving", rgb, height, rough, normal_strength=5.5)


def gen_ng_plaster(rng: np.random.Generator) -> None:
    # Single-story clean Nigerian sandcrete plaster with 3 crisp POP-framed casement windows!
    plaster = tileable_noise(rng, SIZE, [(1.2, 0.45), (8.0, 0.35), (28.0, 0.20)])
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    floors, bays = 1, 3
    fy = ((yy * floors) % SIZE) / float(SIZE)
    bx = ((xx * bays) % SIZE) / float(SIZE)
    bay_id = (xx * bays) // SIZE

    rgb = np.stack([
        228.0 + (plaster - 0.5) * 16.0,
        223.0 + (plaster - 0.5) * 16.0,
        214.0 + (plaster - 0.5) * 16.0,
    ], axis=-1)

    damp = fy > 0.90
    rgb[damp] *= 0.85

    pop_outer = (fy >= 0.24) & (fy <= 0.74) & (bx >= 0.16) & (bx <= 0.84)
    pop_hood = (fy >= 0.19) & (fy <= 0.27) & (bx >= 0.12) & (bx <= 0.88)
    win_opening = (fy >= 0.29) & (fy <= 0.70) & (bx >= 0.21) & (bx <= 0.79)
    rgb[pop_outer | pop_hood] = np.array([247.0, 246.0, 241.0])

    rgb[win_opening] = np.array([28.0, 40.0, 52.0])
    if np.any(win_opening):
        warm_win = win_opening & ((bay_id % 3) == 1)
        rgb[warm_win] = np.array([150.0, 126.0, 84.0])

    mullion_v = win_opening & (np.abs(bx - 0.50) < 0.024)
    grille_v = win_opening & (((bx - 0.21) * 9.0) % 1.0 < 0.14)
    grille_h = win_opening & (((fy - 0.29) * 7.0) % 1.0 < 0.13)
    grille = grille_v | grille_h | mullion_v
    rgb[grille] = np.array([22.0, 24.0, 28.0])

    vent = (fy >= 0.10) & (fy <= 0.16) & (bx >= 0.62) & (bx <= 0.84) & ((bx * 20.0) % 1.0 < 0.45)
    rgb[vent] = np.array([75.0, 74.0, 70.0])

    height = 0.60 + plaster * 0.08
    height = np.where(pop_outer | pop_hood, 0.92, height)
    height = np.where(win_opening, 0.12, height)
    height = np.where(grille, 0.48, height)
    height = np.where(vent, 0.22, height)
    height = gaussian_filter(height, sigma=1.1, mode="wrap")

    rough = np.where(win_opening & ~grille, 0.18, 0.84 + (plaster - 0.5) * 0.08)
    save_pbr_set("ng_plaster", rgb, height, rough, normal_strength=6.0)


def gen_ng_tenement(rng: np.random.Generator) -> None:
    # Weathered Ebute Metta / Lagos Island 2-3 story Brazilian tenement:
    # Warm sandstone-ochre masonry, neat cream floor bands, crisp wooden balcony doors & louvre windows
    plaster = tileable_noise(rng, SIZE, [(1.5, 0.45), (10.0, 0.35), (36.0, 0.20)])
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    floors, bays = 2, 5
    fy = ((yy * floors) % SIZE) / float(SIZE)
    bx = ((xx * bays) % SIZE) / float(SIZE)
    bay_id = (xx * bays) // SIZE

    rain = gaussian_filter(rng.normal(0.0, 1.0, (SIZE, SIZE)).astype(np.float32), sigma=(38.0, 2.5), mode="wrap")
    rain = (rain - rain.min()) / max(float(rain.max() - rain.min()), 1e-6)

    rgb = np.stack([
        214.0 + (plaster - 0.5) * 20.0 - rain * 22.0,
        172.0 + (plaster - 0.5) * 18.0 - rain * 18.0,
        118.0 + (plaster - 0.5) * 16.0 - rain * 14.0,
    ], axis=-1)

    slab = (fy < 0.12) | (fy > 0.94)
    rgb[slab] = np.stack([186.0 - rain * 14.0, 180.0 - rain * 14.0, 170.0 - rain * 12.0], axis=-1)[slab]

    is_door_bay = (bay_id % 3 == 1)
    win = (~is_door_bay) & (fy >= 0.24) & (fy <= 0.72) & (bx >= 0.20) & (bx <= 0.80)
    door = is_door_bay & (fy >= 0.20) & (fy <= 0.94) & (bx >= 0.22) & (bx <= 0.78)
    win_frame = (~is_door_bay) & (fy >= 0.21) & (fy <= 0.75) & (bx >= 0.16) & (bx <= 0.84) & ~win
    louvres = win & (((fy - 0.24) * 20.0) % 1.0 < 0.24)

    rgb[win_frame] = np.array([235.0, 232.0, 224.0])
    rgb[win] = np.array([32.0, 42.0, 50.0])
    rgb[louvres] = np.array([154.0, 158.0, 160.0])
    rgb[door] = np.array([82.0, 52.0, 34.0])

    height = 0.65 + plaster * 0.10
    height = np.where(slab | win_frame, 0.90, height)
    height = np.where(win | door, 0.15, height)
    height = gaussian_filter(height, sigma=1.1, mode="wrap")
    rough = np.where(win & ~louvres, 0.26, 0.88 + (plaster - 0.5) * 0.08)
    save_pbr_set("ng_tenement", rgb, height, rough, normal_strength=6.0)


def gen_ng_commercial(rng: np.random.Generator) -> None:
    # Lagos Island Adeniji Adele / Idumagbo 3-5 story commercial plaza:
    # Concrete brise-soleil egg-crate sunbreakers, tinted windows, ground shopfront colors
    noise = tileable_noise(rng, SIZE, [(1.5, 0.4), (10.0, 0.4), (24.0, 0.2)])
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    floors, bays = 4, 8
    fy = ((yy * floors) % SIZE) / float(SIZE)
    bx = ((xx * bays) % SIZE) / float(SIZE)
    floor_id = (yy * floors) // SIZE

    rgb = np.stack([204.0 + noise * 18.0, 198.0 + noise * 18.0, 188.0 + noise * 18.0], axis=-1)
    slab = (fy < 0.18) | (bx < 0.14)
    # Recessed shaded commercial windows
    win = ~slab
    rgb[win] = np.stack([32.0 + noise * 16.0, 62.0 + noise * 22.0, 82.0 + noise * 24.0], axis=-1)[win]
    # Painted Lagos shopfront header fascia on bottom floor (emerald / amber signage strip)
    sign_strip = (floor_id == 3) & (fy < 0.24)
    rgb[sign_strip] = np.array([16.0, 112.0, 64.0])
    # Warm painted concrete fins
    rgb[slab] = np.stack([214.0 + noise * 16.0, 206.0 + noise * 16.0, 192.0 + noise * 14.0], axis=-1)[slab]

    height = np.where(slab, 0.92, 0.16) + noise * 0.06
    height = gaussian_filter(height, sigma=1.2, mode="wrap")
    rough = np.where(slab, 0.78, 0.22 + noise * 0.08)
    save_pbr_set("ng_commercial", rgb, height, rough, normal_strength=6.0)


def gen_ng_timber(rng: np.random.Generator) -> None:
    # Weathered Makoko lagoon timber boards & rough horizontal planks
    s = 512
    grain_x = gaussian_filter(rng.normal(0.0, 1.0, (s, s)).astype(np.float32), sigma=(1.2, 22.0), mode="wrap")
    grain_x = (grain_x - grain_x.min()) / max(float(grain_x.max() - grain_x.min()), 1e-6)
    yy, xx = np.mgrid[0:s, 0:s]
    planks = 14
    py = (yy * planks) % s
    plank_id = (yy * planks) // s
    gap = py < 12
    v_batten = (xx % (s // 4)) < 14
    shade = 0.78 + ((plank_id * 17) % 7) * 0.045

    rgb = np.stack([
        (98.0 + grain_x * 46.0) * shade,
        (72.0 + grain_x * 34.0) * shade,
        (48.0 + grain_x * 24.0) * shade,
    ], axis=-1)
    rgb[gap] *= 0.35
    rgb[v_batten] *= 0.85

    height = np.where(gap, 0.10, np.where(v_batten, 0.90, 0.55 + grain_x * 0.22))
    height = gaussian_filter(height, sigma=1.0, mode="wrap")
    rough = np.where(gap, 0.96, 0.88)
    save_pbr_set("ng_timber", rgb, height, rough, normal_strength=5.0, size=512)


def gen_ng_roof_tile(rng: np.random.Generator) -> None:
    # Neutral stone-coated Nigerian step-tile / long-span aluminum roof (bright neutral so Material tint works)
    noise = tileable_noise(rng, SIZE, [(1.0, 0.5), (6.0, 0.3), (22.0, 0.2)])
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    rib = 0.5 + 0.5 * np.sin((xx / SIZE) * 2.0 * np.pi * 20.0)
    step = ((yy * 10) % SIZE) / float(SIZE)
    step_shadow = step < 0.14

    val = 205.0 + rib * 34.0 + (noise - 0.5) * 22.0
    rgb = np.stack([val, val, val], axis=-1)
    rgb[step_shadow] *= 0.58

    height = rib * 0.55 + (1.0 - step) * 0.35 + noise * 0.10
    height = gaussian_filter(height, sigma=1.0, mode="wrap")
    rough = 0.52 + (noise - 0.5) * 0.16
    save_pbr_set("ng_roof_tile", rgb, height, rough, normal_strength=6.5)


def gen_ng_roof_rust(rng: np.random.Generator) -> None:
    # Weathered & rusted galvanized zinc corrugated "pan" roofing sheets (Makoko & old tenements)
    s = 512
    rust_noise = tileable_noise(rng, s, [(2.0, 0.4), (10.0, 0.35), (28.0, 0.25)])
    yy, xx = np.mgrid[0:s, 0:s]
    rib = 0.5 + 0.5 * np.sin((xx / s) * 2.0 * np.pi * 28.0)
    sheet_overlap = ((yy * 6) % s) < 10

    zinc = np.stack([118.0 + rib * 32.0, 120.0 + rib * 32.0, 122.0 + rib * 30.0], axis=-1)
    rust = np.stack([128.0 + rib * 24.0, 62.0 + rib * 12.0, 34.0 + rib * 8.0], axis=-1)
    rust_amt = np.clip((rust_noise - 0.36) * 2.2, 0.0, 1.0)[:, :, None]
    rgb = zinc * (1.0 - rust_amt) + rust * rust_amt
    rgb[sheet_overlap] *= 0.55

    height = rib * 0.65 + rust_noise * 0.20 - np.where(sheet_overlap, 0.25, 0.0)
    rough = 0.64 + rust_amt[:, :, 0] * 0.28
    save_pbr_set("ng_roof_rust", rgb, height, rough, normal_strength=5.8, size=512)


def gen_ng_fence(rng: np.random.Generator) -> None:
    # Nigerian sandcrete block compound wall + decorative breeze-block vent course at top
    s = 512
    grain = tileable_noise(rng, s, [(1.0, 0.5), (5.0, 0.3), (18.0, 0.2)])
    yy, xx = np.mgrid[0:s, 0:s]
    fx = (xx % (s // 6)) / float(s // 6)
    fy = yy / float(s)

    # Cream/beige painted perimeter wall with grey concrete coping & breeze-block cutouts near top
    rgb = np.stack([
        214.0 + (grain - 0.5) * 18.0,
        204.0 + (grain - 0.5) * 16.0,
        186.0 + (grain - 0.5) * 16.0,
    ], axis=-1)

    coping = fy < 0.08
    breeze_band = (fy >= 0.11) & (fy <= 0.26)
    breeze_hole = breeze_band & ((fx - 0.5) ** 2 + ((fy - 0.185) / 0.065) ** 2 < 0.16)
    base_plinth = fy > 0.86

    rgb[coping] = np.array([152.0, 148.0, 142.0])
    rgb[base_plinth] = np.array([116.0, 112.0, 106.0])
    rgb[breeze_hole] = np.array([42.0, 44.0, 48.0])

    height = np.where(breeze_hole, 0.10, np.where(coping | base_plinth, 0.90, 0.65)) + grain * 0.08
    rough = 0.86 + (grain - 0.5) * 0.10
    save_pbr_set("ng_fence", rgb, height, rough, normal_strength=4.5, size=512)


def gen_water_normal(rng: np.random.Generator) -> None:
    waves = tileable_noise(rng, SIZE, [(3.0, 0.40), (9.0, 0.35), (26.0, 0.25)])
    x_ripples = np.sin(np.linspace(0, 2 * np.pi * 12, SIZE)[None, :] + waves * 4.5) * 0.22
    y_ripples = np.cos(np.linspace(0, 2 * np.pi * 16, SIZE)[:, None] + waves * 3.5) * 0.18
    height = waves + x_ripples + y_ripples
    height_to_normal(height, strength=3.4).save(TEX_DIR / "water_normal.png")
    print("[tex] Generated water_normal.png")


def gen_app_icon() -> None:
    # 512x512 Lagos Chronicles Icon: Third Mainland Bridge viaduct over Lagos Lagoon at sunset + ₦ emblem
    s = 512
    arr = np.zeros((s, s, 3), dtype=np.uint8)
    for y in range(s):
        t = y / (s - 1)
        if t < 0.62:
            gt = t / 0.62
            r = int(20 + 225 * (gt ** 1.35))
            g = int(48 + 114 * (gt ** 1.15))
            b = int(98 - 44 * gt)
        else:
            wt = (t - 0.62) / 0.38
            r = int(12 + 10 * (1.0 - wt))
            g = int(76 - 24 * wt)
            b = int(84 - 16 * wt)
        arr[y, :, :] = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))

    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img)

    # Golden tropical sun
    draw.ellipse([172, 134, 340, 302], fill=(255, 208, 90))
    # Perspective concrete box-girder viaduct & twin cylindrical lagoon piers
    draw.polygon([(0, 286), (512, 242), (512, 274), (0, 330)], fill=(44, 48, 56))
    draw.polygon([(0, 286), (512, 242), (512, 250), (0, 296)], fill=(238, 192, 42))
    # Cylindrical bridge piers into lagoon
    for px, pw, top_y in [(78, 22, 318), (196, 18, 298), (314, 14, 282), (424, 12, 268)]:
        draw.rectangle([px - pw // 2, top_y, px + pw // 2, 420], fill=(186, 184, 178))
    # Median twin-arm streetlights along Third Mainland Bridge
    for lx, top_y in [(110, 214), (242, 212), (362, 214)]:
        base_y = int(286 - (lx / 512.0) * 44)
        draw.line([(lx, base_y), (lx, top_y)], fill=(235, 238, 242), width=3)
        draw.line([(lx - 14, top_y + 4), (lx + 14, top_y + 4)], fill=(255, 226, 130), width=3)

    # Emerald & Gold ₦ Naira badge
    draw.ellipse([362, 362, 484, 484], fill=(12, 118, 68), outline=(245, 200, 66), width=8)
    draw.line([(398, 452), (398, 394), (448, 452), (448, 394)], fill=(255, 248, 220), width=11)
    draw.line([(386, 415), (460, 415)], fill=(245, 200, 66), width=7)
    draw.line([(386, 433), (460, 433)], fill=(245, 200, 66), width=7)

    img.save(ICON_PATH)
    print(f"[icon] Generated {ICON_PATH}")


def main() -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    # Clean old Phase 1 facade textures that are replaced by authentic Nigerian sets
    for old_prefix in ("facade_glass", "facade_res", "roof", "asphalt"):
        for suffix in ("albedo", "normal", "roughness"):
            p = TEX_DIR / f"{old_prefix}_{suffix}.png"
            p.unlink(missing_ok=True)
            (TEX_DIR / f"{old_prefix}_{suffix}.png.import").unlink(missing_ok=True)

    rng = np.random.default_rng(2026)
    gen_tmb_asphalt(rng)
    gen_tmb_kerb(rng)
    gen_tmb_sign()
    gen_paving(rng)
    gen_ng_plaster(rng)
    gen_ng_tenement(rng)
    gen_ng_commercial(rng)
    gen_ng_timber(rng)
    gen_ng_roof_tile(rng)
    gen_ng_roof_rust(rng)
    gen_ng_fence(rng)
    gen_water_normal(rng)
    gen_app_icon()


if __name__ == "__main__":
    main()
