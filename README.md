# scarlett-cleanroom-lab

[![CI](https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/hhhhi804yh7-blip/scarlett-cleanroom-lab)](https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Clean-Room Xbox Series-to-PC Porting Diagnostics (`Preflight Doctor`), `RDNA2 -> SPIR-V` Shader Lifter Prototype, Virtual UMA (`xmem`) Benchmark & Live Vulkan 1.4 Telemetry Suite.**

> **Clean-Room & Honest Scope Notice:**  
> This repository contains **zero copyrighted game files, binaries, assets, shaders, or keys**. It is an independent, clean-room systems/graphics engineering laboratory designed to measure hardware readiness, diagnose 60 FPS bottlenecks (`8 GB` VRAM OOM, disabled Resizable BAR, `Wave64 -> Wave32` divergence, `VkPipelineCache` stutter, Windows Pagefile commit exhaustion, stale Vulkan layers), and run reproducible GPU/memory microbenchmarks without needing any game files.

---

## Instant Quick Check (No Clone / Zero Dependencies)

Download [`port_preflight.py`](https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/releases/latest/download/port_preflight.py) (or run from repo) using **only Python 3.11+ standard library**:

```powershell
python -I tools\port_preflight.py --doctor
```

It checks in ~2 seconds:
- Physical VRAM vs `HOST_VISIBLE | DEVICE_LOCAL` BAR (`ReBAR` ON/OFF detection — e.g., catching `214 MiB` BAR caps)
- RAM + **Windows Pagefile / Commit headroom** (catching commit OOM risks before testing `23–53 GB` builds)
- Vulkan hardware **Subgroup Width** (`32..32` Wave32-only vs `32..64` Wave64-capable)
- Key 60 FPS Vulkan extensions (`VK_EXT_descriptor_buffer`, `VK_EXT_graphics_pipeline_library`, `VK_EXT_memory_budget`, `VK_KHR_ray_query`)
- Missing or duplicate implicit **Vulkan Loader Layer JSON** warnings

---

## Key Measured Findings (`RTX 5050 8GB` + `Ryzen 5 3600X` + `16 GB RAM`)

Run directly on Windows 11 + Vulkan `1.4.351` (full logs: [`docs/BENCHMARK_RESULTS_RTX5050.md`](docs/BENCHMARK_RESULTS_RTX5050.md) · [`results/rtx5050_baseline.json`](results/rtx5050_baseline.json)):

- **Pipeline Stutter Proof (`VkPipelineCache`):** Cold `vkCreateComputePipelines` on a `744 B` lifted SPIR-V compute kernel took **`21.74 ms`** on first uncached driver compile (`3.19 ms` driver-cached) vs **`0.0139 ms`** warm (`VkPipelineCache`) — **~230x–1,560x speedup**.
- **Live GPU Execution:** Lifted RDNA2 `Wave64 -> Wave32` SPIR-V 1.3 kernel executed on live `RTX 5050` in **`0.1842 ms`** (`4096` elements, `max_abs_error = 0.00e+00`).
- **8 GB VRAM & Virtual UMA (`VirtualAlloc2`):** `256 MiB` `MEM_RESERVE_PLACEHOLDER` reserve took **`0.003 ms`**. Under a `14.4 GiB` streaming stress workload, unbounded allocation hit `8151 MiB` OOM at step `1215`, while an 85%-capped LRU residency policy (`6,928 MiB`) achieved `1,104` cache hits, `109` evictions, and **`0` OOM events**.
- **Block Texture Decoding (`BC1`):** Vectorized CPU decoding of a `2048x2048` equivalent (`262,144` blocks) took **`89.99 ms`** (`>5x` over a `16.67 ms` 60 FPS budget), proving block decompression (`BCPack`) must execute on GPU Async Compute.

---

## Community GPU Comparison Wall

Run `python -I tools\port_preflight.py --doctor` and [submit your GPU row](https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/issues/new?template=submit-gpu-result.yml) (or open a PR)!

| GPU | Driver | VRAM | ReBAR (BAR Heap) | Subgroup | Critical Vulkan Exts (out of 4) | System RAM |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `NVIDIA GeForce RTX 5050` | `617.42` | `7.73 GiB` | `No (214.0 MiB)` | `32..32` | `4/4` | `15.93 GiB` |

*(Submit yours: `RTX 3060`, `RTX 4070`, `RTX 5070/5080`, `RX 7800 XT`, `RX 9070 XT`, `Intel Arc`!)*

---

## Full Lab & Unit Tests

```powershell
git clone https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab.git
cd scarlett-cleanroom-lab
$env:PYTHONPATH = "$PWD\src"

# 1. Run all unit & live Vulkan GPU tests
python -m unittest discover -s tests -v

# 2. Run zero-dependency standalone preflight doctor (Python stdlib only)
python -I tools/port_preflight.py --doctor

# 3. Run full hardware probe & benchmarks (requires numpy; updates docs/ and results/)
python -m scarlett_lab.run_all
```

---

## ملخص عربي سريع
مختبر وأداة فحص نظيفة (`Clean-Room`) خالية تماماً من أي ملفات أو أصول محمية؛ تقيس جاهزية كرت الشاشة والذاكرة (`VRAM`, `ReBAR`, `Pagefile`, `Subgroup 32/64`)، وتثبت بالأرقام الفعلية أسباب انهيار الفريمات على PC، وتساعد المختبرين والمطورين في تجاوز حاجز الـ **60 FPS** بدون تقطيع.

## Documentation
- [How to Contribute & Publish to Port Repos (AR)](docs/HOW_TO_CONTRIBUTE_TO_PORT_REPOS.md)
- [60 FPS Architecture Blueprint (AR)](docs/ARCHITECTURE_60FPS_BLUEPRINT.md)
- [Shader Compiler & Recompiler Research](docs/SHADER_ENGINE_RESEARCH.md)
- [PortWatch VI Ecosystem Analysis](docs/PORTWATCH_ECOSYSTEM_ANALYSIS.md)
- [Latest Measured RTX 5050 Benchmarks](docs/BENCHMARK_RESULTS_RTX5050.md)
