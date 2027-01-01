"""Benchmark & save perceptually weighted (YCbCr + skin-tone) 8-palette refit for 72x128 Saiyanfeld.
Keeps c0 = (16, 18, 32) fixed navy, outputs ace_tas/v72_percep_pals.npz (and compares PSNR vs RGB refit).
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
import numpy as np

ACE_DIR = Path(__file__).resolve().parent
SRC = Path(os.environ.get("SOURCE_VIDEO", str(ACE_DIR.parent / "input.mp4")))

W, H = 72, 128
TW, TH = W // 8, H // 8  # 9 x 16
NFRAMES = 143
BG_C0 = np.array([16, 18, 32], dtype=np.float32)


def extract_frames() -> np.ndarray:
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(SRC),
        "-vf", f"fps=7.143,scale={W}:{H}:flags=lanczos",
        "-frames:v", str(NFRAMES), "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ])
    return np.frombuffer(raw, dtype=np.uint8).reshape(-1, H, W, 3)[:NFRAMES]


def rgb_to_pyuv(rgb: np.ndarray) -> np.ndarray:
    """Perceptually scaled YCbCr (emphasizing luminance & warm skin/red/orange chroma)."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = -0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 0.5 * r - 0.418688 * g - 0.081312 * b
    # Weight Y strongly for sharp facial contours + Cr slightly higher for skin/orange/red belt fidelity
    return np.stack([y * 1.45, cb * 0.90, cr * 1.25], axis=-1)


def quant_bgr555_rgb(arr: np.ndarray) -> np.ndarray:
    return (np.clip(np.round(arr / 8.0), 0, 31) * 8.0).astype(np.float32)


def fit_percep_palettes(tiles_rgb: np.ndarray, weights: np.ndarray, init_pals: np.ndarray, n_iter: int = 24) -> np.ndarray:
    N = tiles_rgb.shape[0]
    tiles_p = rgb_to_pyuv(tiles_rgb)
    pals = init_pals.astype(np.float32).copy()
    pals[:, 0] = BG_C0

    for _ in range(n_iter):
        pals_p = rgb_to_pyuv(pals)
        errs = np.empty((8, N), dtype=np.float32)
        assigns = np.empty((8, N, 64), dtype=np.uint8)
        for pk in range(8):
            d = np.sum((tiles_p[:, :, None, :] - pals_p[pk][None, None, :, :]) ** 2, axis=-1)
            assigns[pk] = np.argmin(d, axis=-1).astype(np.uint8)
            errs[pk] = np.min(d, axis=-1).sum(axis=1)
        bp = np.argmin(errs, axis=0)

        new_pals = pals.copy()
        for pk in range(8):
            mask = bp == pk
            if not np.any(mask):
                continue
            pts = tiles_rgb[mask]
            wt = weights[mask][:, None]
            q = assigns[pk, mask]
            for ci in range(1, 4):
                cm = q == ci
                if np.any(cm):
                    ws = np.sum(wt * cm)
                    if ws > 0:
                        mean_rgb = np.sum(pts * (wt * cm)[:, :, None], axis=(0, 1)) / ws
                        new_pals[pk, ci] = quant_bgr555_rgb(mean_rgb)
        new_pals[:, 0] = BG_C0
        if np.allclose(new_pals, pals):
            break
        pals = new_pals
    return np.clip(np.round(pals), 0, 255).astype(np.uint8)


def roi_weights() -> np.ndarray:
    w = np.full((TH, TW), 0.25, dtype=np.float32)
    for r in range(TH):
        for c in range(TW):
            if 0.05 * TH <= r <= 0.45 * TH and 0.15 * TW <= c <= 0.85 * TW:
                w[r, c] = 2.80  # Stronger face/eyes/mouth priority
            elif 0.35 * TH <= r <= 0.85 * TH and 0.10 * TW <= c <= 0.90 * TW:
                w[r, c] = 0.65  # Body/gi/cape/belt
    return w


def eval_psnr(frs: np.ndarray, scenes: np.ndarray, tbls: np.ndarray) -> tuple[float, float]:
    sq_all, sq_face = [], []
    for f in range(NFRAMES):
        sc = int(scenes[f])
        pals = tbls[sc].astype(np.float32)
        pals_p = rgb_to_pyuv(pals)
        fr = frs[f].astype(np.float32).reshape(TH, 8, TW, 8, 3).transpose(0, 2, 1, 3, 4)
        fr_p = rgb_to_pyuv(fr)
        best_e = np.full((TH, TW), np.inf, dtype=np.float32)
        recon = np.empty_like(fr)
        for pk in range(8):
            d = np.sum((fr_p[:, :, :, :, None, :] - pals_p[pk][None, None, None, None, :, :]) ** 2, axis=-1)
            q = np.argmin(d, axis=-1)
            e = np.min(d, axis=-1).sum(axis=(2, 3))
            upd = e < best_e
            if np.any(upd):
                best_e[upd] = e[upd]
                recon[upd] = pals[pk][q[upd]]
        se = (fr - recon) ** 2
        sq_all.append(np.mean(se))
        sq_face.append(np.mean(se[1:7, 1:8]))
    psnr = lambda m: float(10.0 * np.log10((255.0 ** 2) / m))
    return psnr(np.mean(sq_all)), psnr(np.mean(sq_face))


def main() -> None:
    frs = extract_frames()
    rw = roi_weights()
    ref_p = ACE_DIR / "v72_refit_pals.npz"
    if ref_p.exists():
        ref = np.load(ref_p)
        base_tbls, scenes = ref["tbls"], ref["scenes"]
    else:
        scenes = np.array([1 if (6.167 <= f / 7.14 < 12.125) else 0 for f in range(NFRAMES)], dtype=np.int32)
        rng = np.random.default_rng(42)
        base_tbls = np.zeros((2, 8, 4, 3), dtype=np.uint8)
        for sc in range(2):
            pix = frs[scenes == sc].reshape(-1, 3)
            for pk in range(8):
                base_tbls[sc, pk, 0] = BG_C0.astype(np.uint8)
                base_tbls[sc, pk, 1:] = pix[rng.choice(len(pix), size=3, replace=False)]

    b_all, b_face = eval_psnr(frs, scenes, base_tbls)
    print(f"Init 8-pal         : ALL={b_all:.2f} dB  FACE={b_face:.2f} dB")

    new_tbls = np.zeros_like(base_tbls)
    for sc in range(2):
        idx = np.where(scenes == sc)[0]
        fr_sc = frs[idx].astype(np.float32).reshape(-1, TH, 8, TW, 8, 3).transpose(0, 1, 3, 2, 4, 5)
        tiles = fr_sc.reshape(-1, 64, 3)
        wts = np.tile(rw.reshape(1, -1), (len(idx), 1)).reshape(-1)
        new_tbls[sc] = fit_percep_palettes(tiles, wts, base_tbls[sc], n_iter=24)

    p_all, p_face = eval_psnr(frs, scenes, new_tbls)
    print(f"Percep YCbCr 8-pal : ALL={p_all:.2f} dB  FACE={p_face:.2f} dB  (delta ALL={p_all-b_all:+.2f}, FACE={p_face-b_face:+.2f})")

    np.savez(ACE_DIR / "v72_percep_pals.npz", tbls=new_tbls, scenes=scenes)
    print("Saved ace_tas/v72_percep_pals.npz")


if __name__ == "__main__":
    main()
