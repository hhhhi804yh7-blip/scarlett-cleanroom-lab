"""Clean-room BC1/BC7 block texture decompression & throughput benchmark."""

from __future__ import annotations

import struct
import time
from typing import Any

import numpy as np


def _rgb565_to_rgb888(c: int) -> tuple[int, int, int]:
    r5 = (c >> 11) & 0x1F
    g6 = (c >> 5) & 0x3F
    b5 = c & 0x1F
    r = (r5 << 3) | (r5 >> 2)
    g = (g6 << 2) | (g6 >> 4)
    b = (b5 << 3) | (b5 >> 2)
    return r, g, b


def decode_bc1_block_reference(block: bytes) -> list[tuple[int, int, int, int]]:
    """Decode a single 8-byte BC1 block into 16 RGBA8 pixels (reference scalar implementation)."""
    if len(block) != 8:
        raise ValueError("BC1 block must be exactly 8 bytes")
    c0, c1, indices = struct.unpack("<HHI", block)
    r0, g0, b0 = _rgb565_to_rgb888(c0)
    r1, g1, b1 = _rgb565_to_rgb888(c1)

    palette: list[tuple[int, int, int, int]] = [(r0, g0, b0, 255), (r1, g1, b1, 255)]
    if c0 > c1:
        palette.append(((2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3, 255))
        palette.append(((r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3, 255))
    else:
        palette.append(((r0 + r1) // 2, (g0 + g1) // 2, (b0 + b1) // 2, 255))
        palette.append((0, 0, 0, 0))

    pixels: list[tuple[int, int, int, int]] = []
    for p in range(16):
        code = (indices >> (2 * p)) & 0x3
        pixels.append(palette[code])
    return pixels


def decode_bc1_batch_vectorized(blocks: np.ndarray) -> np.ndarray:
    """Vectorized NumPy BC1 block decoder (N x 8 uint8 -> N x 16 x 4 uint8)."""
    if blocks.ndim != 2 or blocks.shape[1] != 8 or blocks.dtype != np.uint8:
        raise ValueError("Expected shape (N, 8) uint8 array")
    n = blocks.shape[0]
    c0 = blocks[:, 0].astype(np.uint16) | (blocks[:, 1].astype(np.uint16) << 8)
    c1 = blocks[:, 2].astype(np.uint16) | (blocks[:, 3].astype(np.uint16) << 8)
    idx = (
        blocks[:, 4].astype(np.uint32)
        | (blocks[:, 5].astype(np.uint32) << 8)
        | (blocks[:, 6].astype(np.uint32) << 16)
        | (blocks[:, 7].astype(np.uint32) << 24)
    )

    def unpack_rgb(c: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        r5 = (c >> 11) & 0x1F
        g6 = (c >> 5) & 0x3F
        b5 = c & 0x1F
        return ((r5 << 3) | (r5 >> 2)).astype(np.uint16), ((g6 << 2) | (g6 >> 4)).astype(np.uint16), ((b5 << 3) | (b5 >> 2)).astype(np.uint16)

    r0, g0, b0 = unpack_rgb(c0)
    r1, g1, b1 = unpack_rgb(c1)
    four_color = c0 > c1

    pal = np.zeros((n, 4, 4), dtype=np.uint8)
    pal[:, 0, 0], pal[:, 0, 1], pal[:, 0, 2], pal[:, 0, 3] = r0, g0, b0, 255
    pal[:, 1, 0], pal[:, 1, 1], pal[:, 1, 2], pal[:, 1, 3] = r1, g1, b1, 255

    pal[:, 2, 0] = np.where(four_color, (2 * r0 + r1) // 3, (r0 + r1) // 2)
    pal[:, 2, 1] = np.where(four_color, (2 * g0 + g1) // 3, (g0 + g1) // 2)
    pal[:, 2, 2] = np.where(four_color, (2 * b0 + b1) // 3, (b0 + b1) // 2)
    pal[:, 2, 3] = 255

    pal[:, 3, 0] = np.where(four_color, (r0 + 2 * r1) // 3, 0)
    pal[:, 3, 1] = np.where(four_color, (g0 + 2 * g1) // 3, 0)
    pal[:, 3, 2] = np.where(four_color, (b0 + 2 * b1) // 3, 0)
    pal[:, 3, 3] = np.where(four_color, 255, 0)

    shifts = (np.arange(16, dtype=np.uint32) * 2)[None, :]
    codes = (idx[:, None] >> shifts) & 0x3
    return pal[np.arange(n)[:, None], codes]


def analyze_bc7_mode_histogram(blocks: np.ndarray) -> dict[str, int]:
    """Decode BC7 block mode bits (trailing zeros in byte 0, modes 0..7 or reserved)."""
    if blocks.ndim != 2 or blocks.shape[1] != 16 or blocks.dtype != np.uint8:
        raise ValueError("Expected shape (N, 16) uint8 array")
    b0 = blocks[:, 0]
    counts = {f"mode_{m}": 0 for m in range(8)}
    counts["reserved"] = 0
    for val in b0.tolist():
        if val == 0:
            counts["reserved"] += 1
        else:
            mode = (val & -val).bit_length() - 1
            if mode <= 7:
                counts[f"mode_{mode}"] += 1
            else:
                counts["reserved"] += 1
    return counts


def benchmark_bc1_throughput(num_blocks: int = 262_144) -> dict[str, Any]:
    """Benchmark BC1 decoding for a 2048x2048 texture equivalent (262,144 blocks = 2 MiB packed, 16 MiB RGBA8)."""
    rng = np.random.default_rng(42)
    blocks = rng.integers(0, 256, size=(num_blocks, 8), dtype=np.uint8)
    t0 = time.perf_counter()
    rgba = decode_bc1_batch_vectorized(blocks)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    in_mb = (num_blocks * 8) / (1024 * 1024)
    out_mb = rgba.nbytes / (1024 * 1024)
    return {
        "blocks_decoded": num_blocks,
        "packed_mib": round(in_mb, 2),
        "decoded_rgba_mib": round(out_mb, 2),
        "cpu_vectorized_ms": round(elapsed_ms, 3),
        "decoded_throughput_mib_s": round(out_mb / (elapsed_ms / 1000.0), 2),
        "exceeds_16_67ms_budget_on_cpu": elapsed_ms > 16.67,
    }
