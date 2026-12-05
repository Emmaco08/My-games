#!/usr/bin/env python3
"""Generate seamless 1024x1024 procedural PBR textures (Albedo, Normal, Roughness) & Lagos Chronicles icon."""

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


def height_to_normal(height: np.ndarray, strength: float = 3.5) -> Image.Image:
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack([(nx / norm) * 0.5 + 0.5, (ny / norm) * 0.5 + 0.5, (nz / norm) * 0.5 + 0.5], axis=-1)
    return Image.fromarray(np.clip(rgb * 255.0, 0, 255).astype(np.uint8), mode="RGB")


def save_pbr_set(name: str, albedo_rgb: np.ndarray, height: np.ndarray, rough: np.ndarray, normal_strength: float = 3.5) -> None:
    Image.fromarray(np.clip(albedo_rgb, 0, 255).astype(np.uint8), mode="RGB").save(TEX_DIR / f"{name}_albedo.png")
    height_to_normal(height, strength=normal_strength).save(TEX_DIR / f"{name}_normal.png")
    Image.fromarray(np.clip(rough * 255.0, 0, 255).astype(np.uint8), mode="L").save(TEX_DIR / f"{name}_roughness.png")
    print(f"[tex] Generated PBR set: {name} (albedo, normal, roughness)")


def gen_asphalt(rng: np.random.Generator) -> None:
    grain = tileable_noise(rng, SIZE, [(0.8, 0.55), (2.5, 0.25), (14.0, 0.20)])
    base = 34.0 + grain * 26.0
    rgb = np.stack([base, base + 1.5, base + 4.0], axis=-1)

    # Subtle twin tire-track wear + crisp white edge stripes & center dashed yellow-white Lagos road stripe
    x = np.linspace(0, 1, SIZE, endpoint=False)[None, :]
    y = np.linspace(0, 1, SIZE, endpoint=False)[:, None]
    wear = np.exp(-((x - 0.30) ** 2) / 0.008) + np.exp(-((x - 0.70) ** 2) / 0.008)

    # Center dashed stripe (amber/white)
    dash_mask = (np.abs(x - 0.50) < 0.014) & ((y * 4.0) % 1.0 < 0.55)
    edge_mask = np.broadcast_to((np.abs(x - 0.05) < 0.012) | (np.abs(x - 0.95) < 0.012), (SIZE, SIZE))

    rgb[dash_mask] = np.array([232.0, 196.0, 62.0]) * (0.85 + 0.15 * grain[dash_mask, None])
    rgb[edge_mask] = np.array([228.0, 228.0, 224.0]) * (0.85 + 0.15 * grain[edge_mask, None])

    rough = 0.86 - 0.22 * wear + (grain - 0.5) * 0.12
    rough[dash_mask | edge_mask] = 0.58
    save_pbr_set("asphalt", rgb, grain, np.clip(rough, 0.45, 0.95), normal_strength=4.5)


def gen_paving(rng: np.random.Generator) -> None:
    # Interlocking Lagos concrete paving blocks
    grain = tileable_noise(rng, SIZE, [(1.0, 0.5), (6.0, 0.3), (24.0, 0.2)])
    rows, cols = 16, 8
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    row_idx = (yy * rows) // SIZE
    shift = (row_idx % 2) * (SIZE // (cols * 2))
    u = ((xx + shift) * cols) % SIZE
    v = (yy * rows) % SIZE
    seam = (u < 14) | (v < 14)

    # Slight tint variation per brick
    block_hash = ((row_idx * 37 + ((xx + shift) * cols // SIZE) * 17) % 11) / 10.0
    base_r = 148.0 + block_hash * 20.0 + (grain - 0.5) * 22.0
    base_g = 142.0 + block_hash * 18.0 + (grain - 0.5) * 20.0
    base_b = 132.0 + block_hash * 16.0 + (grain - 0.5) * 18.0
    rgb = np.stack([base_r, base_g, base_b], axis=-1)
    rgb[seam] *= 0.62

    height = grain * 0.5 + np.where(seam, 0.0, 0.5)
    height = gaussian_filter(height, sigma=1.2, mode="wrap")
    rough = np.where(seam, 0.94, 0.74 + (grain - 0.5) * 0.14)
    save_pbr_set("paving", rgb, height, rough, normal_strength=6.0)


def gen_facade_glass(rng: np.random.Generator) -> None:
    # 4 stories vertically, 8 window bays horizontally
    noise = tileable_noise(rng, SIZE, [(2.0, 0.4), (16.0, 0.6)])
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    floors, bays = 4, 8
    fy = (yy * floors) % SIZE
    bx = (xx * bays) % SIZE
    floor_id = (yy * floors) // SIZE
    bay_id = (xx * bays) // SIZE

    spandrel = (fy < int(SIZE * 0.24))
    mullion = (bx < int(SIZE * 0.11))
    frame = spandrel | mullion

    # Subtle per-office tint & interior lit/unlit feel
    room_val = ((floor_id * 19 + bay_id * 31) % 7) / 6.0
    glass_r = 34.0 + room_val * 28.0 + noise * 16.0
    glass_g = 76.0 + room_val * 38.0 + noise * 22.0
    glass_b = 104.0 + room_val * 44.0 + noise * 26.0
    # Warm indoor highlight on occasional office windows
    warm_room = ((floor_id * 13 + bay_id * 7) % 5) == 0
    glass_r = np.where(warm_room, glass_r + 36.0, glass_r)
    glass_g = np.where(warm_room, glass_g + 26.0, glass_g)

    rgb = np.stack([glass_r, glass_g, glass_b], axis=-1)
    alucobond = np.stack([182.0 + noise * 18.0, 186.0 + noise * 18.0, 194.0 + noise * 18.0], axis=-1)
    rgb[frame] = alucobond[frame]

    height = np.where(frame, 0.85, 0.15) + noise * 0.06
    height = gaussian_filter(height, sigma=1.5, mode="wrap")
    rough = np.where(frame, 0.42, 0.12 + noise * 0.06)
    save_pbr_set("facade_glass", rgb, height, rough, normal_strength=6.0)


def gen_facade_res(rng: np.random.Generator) -> None:
    # 4 stories vertically, 6 bays horizontally — cream/sand plaster, terracotta trim, recessed windows & balconies
    plaster = tileable_noise(rng, SIZE, [(1.5, 0.45), (10.0, 0.35), (32.0, 0.20)])
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    floors, bays = 4, 6
    fy = ((yy * floors) % SIZE) / float(SIZE)  # 0..1 within floor
    bx = ((xx * bays) % SIZE) / float(SIZE)    # 0..1 within bay
    floor_id = (yy * floors) // SIZE
    bay_id = (xx * bays) // SIZE

    slab_band = fy < 0.14
    window_box = (fy >= 0.28) & (fy <= 0.78) & (bx >= 0.22) & (bx <= 0.78)
    balcony_rail = (fy >= 0.66) & (fy <= 0.82) & (bx >= 0.16) & (bx <= 0.84) & ((bay_id % 2) == 0)

    rgb = np.stack([
        214.0 + (plaster - 0.5) * 24.0,
        196.0 + (plaster - 0.5) * 22.0,
        166.0 + (plaster - 0.5) * 20.0,
    ], axis=-1)

    # Terracotta / warm concrete floor bands
    rgb[slab_band] = np.stack([
        168.0 + plaster * 18.0,
        104.0 + plaster * 14.0,
        74.0 + plaster * 12.0,
    ], axis=-1)[slab_band]

    # Dark recessed window panes + warm window frames
    lit = ((floor_id * 11 + bay_id * 5) % 4) == 0
    win_col = np.array([150.0, 128.0, 86.0]) if False else np.array([38.0, 48.0, 58.0])
    rgb[window_box] = win_col
    if np.any(lit):
        lit_mask = window_box & (((floor_id * 11 + bay_id * 5) % 4) == 0)
        rgb[lit_mask] = np.array([175.0, 145.0, 92.0])

    # Balcony railing bars
    rail_bars = balcony_rail & (((bx * 10.0) % 1.0 < 0.22) | (fy < 0.69))
    rgb[rail_bars] = np.array([45.0, 46.0, 50.0])

    height = np.where(window_box, 0.1, np.where(slab_band, 0.9, 0.65)) + plaster * 0.1
    height[rail_bars] = 0.95
    height = gaussian_filter(height, sigma=1.4, mode="wrap")
    rough = np.where(window_box & ~rail_bars, 0.18, 0.82 + (plaster - 0.5) * 0.10)
    save_pbr_set("facade_res", rgb, height, rough, normal_strength=6.5)


def gen_roof(rng: np.random.Generator) -> None:
    noise = tileable_noise(rng, SIZE, [(1.5, 0.5), (8.0, 0.3), (28.0, 0.2)])
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    rib = 0.5 + 0.5 * np.sin((xx / SIZE) * 2.0 * np.pi * 24.0)
    tile_seam = ((yy * 12) % SIZE) < 20
    rgb = np.stack([
        142.0 + rib * 18.0 + (noise - 0.5) * 26.0,
        74.0 + rib * 10.0 + (noise - 0.5) * 18.0,
        56.0 + rib * 8.0 + (noise - 0.5) * 16.0,
    ], axis=-1)
    rgb[tile_seam] *= 0.72
    height = rib * 0.65 + noise * 0.35 - np.where(tile_seam, 0.25, 0.0)
    rough = 0.66 + (noise - 0.5) * 0.18
    save_pbr_set("roof", rgb, height, rough, normal_strength=5.5)


def gen_water_normal(rng: np.random.Generator) -> None:
    waves = tileable_noise(rng, SIZE, [(3.0, 0.40), (9.0, 0.35), (26.0, 0.25)])
    # Stretch slightly along X for gentle creek current ripples
    x_ripples = np.sin(np.linspace(0, 2 * np.pi * 10, SIZE)[None, :] + waves * 4.5) * 0.22
    y_ripples = np.cos(np.linspace(0, 2 * np.pi * 14, SIZE)[:, None] + waves * 3.5) * 0.18
    height = waves + x_ripples + y_ripples
    height_to_normal(height, strength=3.0).save(TEX_DIR / "water_normal.png")
    print("[tex] Generated water_normal.png")


def gen_app_icon() -> None:
    # 512x512 crisp Lagos Chronicles icon: Lekki-Ikoyi Link Bridge cable pylon + sunset + ₦ emblem
    s = 512
    arr = np.zeros((s, s, 3), dtype=np.uint8)
    for y in range(s):
        t = y / (s - 1)
        if t < 0.66:
            gt = t / 0.66
            r = int(24 + 218 * (gt ** 1.3))
            g = int(46 + 108 * (gt ** 1.1))
            b = int(94 - 38 * gt)
        else:
            wt = (t - 0.66) / 0.34
            r = int(14 + 12 * (1.0 - wt))
            g = int(78 - 22 * wt)
            b = int(112 - 18 * wt)
        arr[y, :, :] = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))

    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img)

    # Golden sun disc
    draw.ellipse([176, 154, 336, 314], fill=(255, 206, 92))
    # Bridge deck
    draw.rectangle([0, 326, s, 352], fill=(22, 26, 34))
    draw.rectangle([0, 326, s, 332], fill=(235, 205, 110))
    # Stay cables
    for ax in (40, 82, 124, 166, 346, 388, 430, 472):
        cy = 104 + int(abs(ax - 256) * 0.25)
        draw.line([(256, cy), (ax, 326)], fill=(244, 240, 224), width=4)
    # Iconic A-frame / twin-leg pylon silhouette
    draw.polygon([(234, 348), (247, 72), (265, 72), (278, 348), (262, 348), (256, 128), (250, 348)], fill=(238, 242, 248))
    draw.rectangle([244, 108, 268, 122], fill=(238, 242, 248))

    # Emerald & Gold ₦ Naira badge in corner
    draw.ellipse([362, 362, 484, 484], fill=(12, 118, 68), outline=(245, 200, 66), width=8)
    # Draw crisp Naira symbol inside badge
    draw.line([(398, 452), (398, 394), (448, 452), (448, 394)], fill=(255, 248, 220), width=11)
    draw.line([(386, 415), (460, 415)], fill=(245, 200, 66), width=7)
    draw.line([(386, 433), (460, 433)], fill=(245, 200, 66), width=7)

    img.save(ICON_PATH)
    print(f"[icon] Generated {ICON_PATH}")


def main() -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(2026)
    gen_asphalt(rng)
    gen_paving(rng)
    gen_facade_glass(rng)
    gen_facade_res(rng)
    gen_roof(rng)
    gen_water_normal(rng)
    gen_app_icon()


if __name__ == "__main__":
    main()
