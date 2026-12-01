# scarlett-cleanroom-lab

**Clean-Room Xbox Series-to-PC Porting Diagnostics, `RDNA2 -> SPIR-V` Shader Lifter Prototype, Virtual UMA (`xmem`) Benchmark & Live Vulkan 1.4 Telemetry Suite.**

> **Clean-Room & Honest Scope Notice:**  
> This repository contains **zero copyrighted game files, binaries, assets, shaders, or keys**. It is an independent, clean-room systems/graphics engineering laboratory designed to measure hardware readiness, prototype core compatibility-layer optimizations (`RDNA2 -> Wave32 SPIR-V`, `VkPipelineCache`, `VirtualAlloc2` UMA placeholders, LRU VRAM residency, `BC1/BC7` throughput, and decoupled `30 Hz -> 60 FPS` pacing), and collect reproducible community hardware benchmarks.

---

## Why This Exists (The 60 FPS Bottleneck Problem)
Public testing on PortWatch Lab shows current Xbox Series compatibility layers stalling around `2–21 FPS` (even on high-end GPUs) due to five concrete bottlenecks:
1. **Shader Compilation Stutter & Wave64 Divergence:** Cold pipeline creation exceeds `16.67 ms` per shader, and RDNA2 Wave64 patterns stall on 32-wide NVIDIA warps (`subgroupSize = 32`).
2. **VRAM & RAM Exhaustion (`OOM`):** Lack of unified memory (`xmem`) bounds causes `56%–100%` OOM rates on `8 GB` GPUs and `25–53+ GB` RAM spikes.
3. **Resizable BAR / Staging Overhead:** Systems with ReBAR disabled (`214 MiB` BAR heap) suffer heavy PCIe staging stalls without explicit ring buffers.
4. **CPU-Side Texture Decoding:** Decoding compressed blocks on CPU easily blows past a `16.67 ms` frame budget and must execute on GPU Async Compute.
5. **Coupled Simulation Timing:** Fixed `30 Hz` console logic requires decoupled `60/120 FPS` state interpolation to avoid physics drift.

---

## Verified Baseline Measurements (`RTX 5050 8GB` + `Ryzen 5 3600X` + `16 GB RAM`)
Run directly on real Windows 11 + Vulkan `1.4.351` hardware (see full generated output in [`docs/BENCHMARK_RESULTS_RTX5050.md`](docs/BENCHMARK_RESULTS_RTX5050.md) and [`results/rtx5050_baseline.json`](results/rtx5050_baseline.json)):

- **Hardware Detected:** `NVIDIA GeForce RTX 5050` (`7.73 GiB` VRAM, Driver `617.42`, `subgroupSize = 32`, `ReBAR = False` with `214 MiB` BAR heap).
- **11 Critical 60 FPS Vulkan Extensions:** All supported (`VK_EXT_descriptor_buffer`, `VK_EXT_descriptor_heap`, `VK_EXT_graphics_pipeline_library`, `VK_EXT_memory_budget`, `VK_EXT_memory_decompression`, `VK_KHR_ray_query`, `VK_NV_ray_tracing_invocation_reorder`, etc.).
- **Live RDNA2 -> Wave32 SPIR-V 1.3 Execution on RTX 5050:**
  - Cold `vkCreateComputePipelines` (with empty app `VkPipelineCache`): **`3.19 ms`** (and **`21.74 ms`** on first-ever cold driver compile!)
  - Warm `vkCreateComputePipelines` (with serialized `VkPipelineCache`): **`0.0139 ms`** (**~230x faster** than empty cache, eliminating shader stutter)
  - Live `4096`-element GPU dispatch: **`0.1842 ms`** (`max_abs_error = 0.00e+00`)
- **`VirtualAlloc2` Placeholder Arena (`256 MiB`):** **`0.003 ms`** reserve, **`0` OOM** with 85%-capped LRU VRAM residency (`6,928 MiB` cap, `1,104` cache hits, `109` evictions vs unbounded OOM at step `1215`).
- **Vectorized CPU `BC1` Decode (`2048x2048` equivalent):** **`89.99 ms`** (`>5x` over `16.67 ms` budget -> proves Async Compute `BCPack` necessity).

---

## Quick Start & Run Tests Locally

Requires **Python 3.11+**, `numpy`, and a Vulkan-capable GPU (`Windows 10/11` for `VirtualAlloc2` tests):

```powershell
git clone https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab.git
cd scarlett-cleanroom-lab
$env:PYTHONPATH = "$PWD\src"

# 1. Run all unit & live Vulkan GPU tests
python -m unittest discover -s tests -v

# 2. Run zero-dependency standalone preflight check (Python stdlib only, works with -I)
python -I tools/port_preflight.py

# 3. Run full hardware probe & benchmarks (updates docs/ and results/)
python -m scarlett_lab.run_all
```

## How the Community Can Help & Test
Contributors with **AMD RDNA2/3/4**, **NVIDIA RTX 30/40/50**, or **Intel Arc** GPUs can:
1. Run `python -m scarlett_lab.run_all` and compare `ReBAR` heap sizes, `subgroupSize`, and `cold` vs `warm` `VkPipelineCache` timings across drivers.
2. Submit clean-room PRs for:
   - Additional RDNA2 `VOP3A` / `SMEM` / `MUBUF` instruction decoders & `Wave32` lowering passes in `src/scarlett_lab/rdna2_lifter.py`
   - Full `BC7` mode `0..7` block decoder & Vulkan Compute shader implementation in `src/scarlett_lab/bcpack_bench.py`
   - `VK_EXT_graphics_pipeline_library` & `VK_EXT_descriptor_buffer` microbenchmarks in `src/scarlett_lab/gpu_probe.py`

---

## ملخص عربي سريع
هذا المستودع مختبر نظيف (**Clean-Room**) خالٍ تماماً من أي ملفات أو أصول محمية، صُمم لقياس جاهزية العتاد وكروت الشاشة (بما فيها كروت `8 GB` مثل `RTX 5050`) وبناء نماذج أولية مفتوحة لحل موانع الـ **60 FPS** (مترجم `RDNA2 -> Wave32 SPIR-V` مع تنفيذ حي على `vulkan-1.dll`، محاكي `xmem` عبر `VirtualAlloc2` وإدارة LRU للـ VRAM، قياس `BC1/BC7`، وفصل التوقيت `30 Hz -> 60 FPS`).

## Documentation
- [How to Contribute & Publish to Port Repos (AR)](docs/HOW_TO_CONTRIBUTE_TO_PORT_REPOS.md)
- [60 FPS Architecture Blueprint (AR)](docs/ARCHITECTURE_60FPS_BLUEPRINT.md)
- [Shader Compiler & Recompiler Research](docs/SHADER_ENGINE_RESEARCH.md)
- [PortWatch VI Ecosystem Analysis](docs/PORTWATCH_ECOSYSTEM_ANALYSIS.md)
- [Latest Measured RTX 5050 Benchmarks](docs/BENCHMARK_RESULTS_RTX5050.md)
