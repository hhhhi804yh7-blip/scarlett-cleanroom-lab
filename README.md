<h1 align="center">
  <a href="https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab">
    <img src="assets/banner.svg" alt="Scarlett Clean-Room Lab — RAGE 9 &amp; Xbox Series PC Porting Diagnostics" width="100%">
  </a>
</h1>

<p align="center">
  Clean-room <b>Grand Theft Auto VI (RAGE 9 / Xbox Series Scarlett)</b> PC porting diagnostics, hardware bottleneck benchmarks,<br>
  an <code>RDNA2 → Wave32 SPIR-V 1.3</code> shader lifter prototype, Virtual UMA (<code>xmem</code>) placeholder memory tests,<br>
  and a standalone zero-dependency <b>Preflight Doctor</b> (<code>python -I</code>).
</p>

<p align="center">
  <a href="https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/actions/workflows/ci.yml"><img src="https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/actions/workflows/ci.yml/badge.svg?style=flat-square" alt="CI Status"></a>
  <a href="https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/releases"><img src="https://img.shields.io/github/v/release/hhhhi804yh7-blip/scarlett-cleanroom-lab?style=flat-square&color=ff8a3d" alt="Latest Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1a1b2e?style=flat-square" alt="License: MIT"></a>
  <a href="https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/issues/new?template=submit-gpu-result.yml"><img src="https://img.shields.io/badge/PRs_%26_GPUs-welcome-ff5c8a?style=flat-square" alt="PRs Welcome"></a>
  <img src="https://img.shields.io/badge/game_files-zero_clean_room-00b894?style=flat-square" alt="Zero Game Files">
</p>

<p align="center">
  <a href="#ecosystem-overview">Pipeline Map</a> ·
  <a href="#quick-start-zero-dependencies">Quick Start</a> ·
  <a href="#simple-explanation-for-testers--gamers">Simple Guide</a> ·
  <a href="#technical-deep-dive-for-systems--graphics-engineers">Deep Architecture</a> ·
  <a href="#measured-baseline-rtx-5050-8-gb">RTX 5050 Data</a> ·
  <a href="#community-gpu-comparison-wall">GPU Wall</a> ·
  <a href="#format--architecture-glossary">Glossary</a> ·
  <a href="#safety--clean-room-scope">Safety &amp; Scope</a>
</p>

---

## Ecosystem Overview

Running the leaked Xbox Series X|S (`Scarlett`, RAGE 9 `v1.0.2.1`) build on PC requires bridging a console-unified architecture (8-core Zen 2, 16 GB unified GDDR6, `RDNA2 / GFX10.3` precompiled shaders, `d3d12_xs`, `kernelx`, `xmem`, `BCPack`) onto discrete PC hardware (`Windows` / `Linux`, separated `RAM` + `VRAM`, `PCIe` bus, and `Wave32` NVIDIA/Intel subgroups).

<p align="center">
  <img src="assets/ecosystem-map.svg" alt="60 FPS Clean-Room Architecture Strip" width="100%">
</p>

> [!IMPORTANT]
> **Why Current Community Ports Stall at 2–21 FPS (PortWatch VI Telemetry):**  
> Community testing on [PortWatch VI](https://portwatch-vi.xyz) (`1,684` testers, `2,547` reports at `1440p → 4K`, Quality upscaler, no Frame Generation) shows even an `RTX 5090` plateauing near **`~21 FPS`** on `mandy`, while `8 GB` GPUs suffer **`56%–100%` OOM crash rates**, `foxhound` exceeds `26.4 GB VRAM` / `53 GB RAM`, and NVIDIA cards drop to **`2–3.2 FPS`** on unlowered RDNA2 builds (`ReVIctory`, `SlaktarnVI`). **The ceiling is architectural, not raw TFLOPS.**

---

## Quick Start (Zero Dependencies)

Run the standalone **Preflight Doctor** with Python 3.11+ standard library only—no `git clone`, no third-party packages, and **no game files required**:

```powershell
# Download standalone script from v0.1.0 release or run from repo root
python -I tools\port_preflight.py --doctor
```

<details>
<summary><b>What the Preflight Doctor checks &amp; full benchmark suite commands</b></summary>

1. **Physical VRAM vs BAR Heap (`ReBAR` check):** Detects capped `214 MiB` `HOST_VISIBLE | DEVICE_LOCAL` PCIe BAR heaps where Resizable BAR is disabled.
2. **RAM, Pagefile &amp; Commit Limit:** Reports free physical RAM, configured Windows pagefile size, and total commit headroom against `23–53 GB` port spikes.
3. **Subgroup Width (`32..32` vs `32..64`):** Flags NVIDIA/Intel Wave32-only hardware requiring Wave64 emulation or lowering.
4. **60 FPS Vulkan Extensions:** Checks `VK_EXT_descriptor_buffer`, `VK_EXT_graphics_pipeline_library`, `VK_EXT_memory_budget`, and `VK_KHR_ray_query`.
5. **Broken Vulkan Layer Manifests:** Detects missing or duplicate implicit Vulkan layer JSON files that cause startup instability.

To run the full benchmark &amp; live GPU suite locally (`numpy` required):

```powershell
git clone https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab.git
cd scarlett-cleanroom-lab
$env:PYTHONPATH = "$PWD\src"

# Run all 14 unit + live Vulkan GPU tests
python -m unittest discover -s tests -v

# Collect hardware telemetry & update docs/BENCHMARK_RESULTS_RTX5050.md + results/
python -m scarlett_lab.run_all
```

</details>

---

## Simple Explanation (For Testers & Gamers)

If you are not a compiler or graphics-driver developer, here is what prevents GTA VI PC compatibility layers from running at a smooth **60 FPS**—in plain language:

| Bottleneck | Plain-Language Explanation | What Happens on Your PC | Target Fix |
| :--- | :--- | :--- | :--- |
| **1. Shader Stutter** | The game uses ~26,500 console GPU programs (`RDNA2`). Translating one new shader while driving takes longer than a whole `16.67 ms` frame (`21.74 ms` measured!). | Freezes, micro-stutters, or `1–5 FPS` slideshows. | Pre-compile all shaders into a **disk `VkPipelineCache`** (`0.0139 ms` warm lookup). |
| **2. Wave64 vs Wave32** | Xbox GPUs process 64 threads per group (`Wave64`). NVIDIA GPUs only process 32 (`Wave32`). | NVIDIA cards stall or drop to **`2 FPS`** in AMD-tuned ports. | Rewrite 64-wide wave instructions into clean 32-wide instructions (`Wave32`). |
| **3. 8 GB VRAM &amp; No ReBAR** | Xbox shares one fast memory pool between CPU and GPU. PCs split `RAM` and `VRAM` over a `PCIe` cable. When `8 GB` VRAM fills up, data spills to slow `RAM`. | Textures turn blurry (`14%–47%`), or the game crashes with **Out-Of-Memory (OOM)**. | Enforce an **85% VRAM budget (`LRU` eviction)** + explicit staging buffers. |
| **4. CPU Texture Decoding** | Textures are compressed in `BCPack`. Unpacking one `2048×2048` texture on the CPU took **`89.99 ms`** in our test—more than 5 frames lost! | Stutters during fast driving and missing world textures. | Move `BCPack` decompression onto the **GPU (`Async Compute`)**. |
| **5. Coupled 30 FPS Physics** | Console logic expects `30` ticks/sec (`33.33 ms`). Simply unlocking the cap can break vehicle/boat physics or script timers. | Unstable steering/physics or stuck `30 FPS` caps. | Keep physics at a fixed tick and **interpolate visuals smoothly at `60–120 FPS`**. |

---

## Technical Deep Dive (For Systems & Graphics Engineers)

To sustain **`≤ 16.67 ms` frame times** (`60.0 FPS` with `1% Low ≥ 57 FPS` and zero pipeline stalls), the PC translation layer must solve five low-level architectural constraints:

| Module | Subsystem | Implemented Mechanism &amp; Engineering Strategy |
| :--- | :--- | :--- |
| **[`rdna2_lifter.py`](src/scarlett_lab/rdna2_lifter.py)** | `RDNA2 ISA → SPIR-V 1.3` | Decodes `SOPP`/`VOP1`/`VOP2` instructions into SSA IR, prunes redundant `s_waitcnt` hazards, eliminates dead VGPR computations, lowers `Wave64` `EXEC` syncs to `Wave32`, and emits valid `SPIR-V 1.3` compute binaries executed directly on `vulkan-1.dll`. |
| **[`gpu_probe.py`](src/scarlett_lab/gpu_probe.py)** | `Vulkan 1.3 / 1.4 Live Probe` | Queries `VK_EXT_memory_budget`, `HOST_VISIBLE \| DEVICE_LOCAL` BAR limits, `VkPhysicalDeviceProperties`, and executes real `vkCreateShaderModule` → `vkCreateComputePipelines` (cold vs serialized `VkPipelineCache`) → `vkCmdDispatch` readback verification. |
| **[`xmem_uma.py`](src/scarlett_lab/xmem_uma.py)** | `xmem` Virtual UMA &amp; Residency | Calls Windows `kernelbase.dll!VirtualAlloc2` (`MEM_RESERVE_PLACEHOLDER` / `MEM_REPLACE_PLACEHOLDER`) for `64 KiB`/`2 MiB` console-aligned virtual reservations, paired with an 85%-capped `OrderedDict` LRU residency manager eliminating OOM across a `14.4 GiB` streaming working set. |
| **[`bcpack_bench.py`](src/scarlett_lab/bcpack_bench.py)** | `BC1` / `BC7` Block Decoding | Exact `BC1` 4×4 RGB565 reference + vectorized NumPy decoder (`177.81 MiB/s` CPU baseline) and `BC7` mode `0..7` bit-histogram decoder—quantifying why decompression must run via `Async Compute`. |
| **[`frame_pacing.py`](src/scarlett_lab/frame_pacing.py)** | Decoupled `30 Hz → 60 FPS` | Fixed-timestep (`1/30 s`) lookahead physics accumulator paired with sub-frame linear state interpolation (`0.806 us/frame` overhead), maintaining identical deterministic physics across `60 Hz`, `120 Hz`, and variable frame-time jitter. |

<details>
<summary><b>Full 16.67 ms Target Frame-Time Budget &amp; Production Recommendations</b></summary>

1. **CPU Simulation + Multi-Threaded Command Recording (`≤ 5.0 ms`):** Lock-free `kernelx`/`xgameruntime` (`SRWLock`, `WaitOnAddress`), direct pass-through for the 28 `d3d12_xs` interface IDs shared with desktop D3D12 (per `SCARAB`), and Enhanced Barriers / split-barrier batching.
2. **GPU Geometry &amp; Bindless Culling (`≤ 3.5 ms`):** `SM 6.6` Dynamic Resources / `VK_EXT_descriptor_buffer` (`VK_EXT_descriptor_heap`) to prevent descriptor-table CPU overhead and PCIe spills.
3. **Ray Tracing &amp; Hybrid Fallback (`≤ 4.2 ms`):** Two-level BVH caching (static `BLAS`, dynamic `TLAS` via Async Compute), `VK_NV_ray_tracing_invocation_reorder` (SER), `VK_KHR_ray_query`, and quarter-res temporal denoising (`ReSTIR GI` / `NRD`), plus a clean `SSGI + Probe` fallback for `RT off`.
4. **Post-Processing, Upscaling &amp; Present (`≤ 2.3 ms` + `1.67 ms` safety headroom):** Independent swapchain scaling (`1080p`/`1440p`/`4K`) with `DLSS` / `FSR 3.1` / `XeSS` + `Reflex` / `Anti-Lag 2`.

</details>

---

## Measured Baseline (`RTX 5050 8 GB`)

All metrics below were measured directly on **`Windows 11 (10.0.26300)`**, **`AMD Ryzen 5 3600X`**, **`15.93 GiB RAM`**, and **`NVIDIA GeForce RTX 5050`** (`7.73 GiB` VRAM, Driver `617.42`, Vulkan `1.4.351`, `PCIe Gen3 x8`):

| Benchmark / Probe | Unoptimized / Cold | Optimized / Warm | Impact |
| :--- | :--- | :--- | :--- |
| **`vkCreateComputePipelines` (`744 B` lifted SPIR-V)** | `21.7409 ms` *(first uncached compile)* / `3.1908 ms` *(driver-cached)* | **`0.0139 ms`** *(serialized `VkPipelineCache`)* | **~230×–1,560× faster** — removes shader compile stutter |
| **Live `4096`-elem SPIR-V GPU Compute Dispatch** | — | **`0.1842 ms`** (`max_abs_error = 0.00e+00`) | Verified hardware Wave32 execution on `RTX 5050` |
| **RDNA2 Lifter CPU Throughput (`2,000` runs)** | — | **`54.736 us/shader`** (`1.45 s` for 26.5k shaders) | Fast AOT lifting (`2 waitcnt` + `1 dead op` pruned) |
| **`VirtualAlloc2` `256 MiB` Placeholder Arena** | `1.674 ms` *(256 naive alloc/free cycles)* | **`0.003 ms`** *(arena reserve)* / `2.161 ms` *(split+commit)* | Zero-overhead virtual address reservation |
| **8 GB VRAM Stress (`1,500` requests, `14.4 GiB` set)** | OOM at step **`1215`** (`9,535 MiB` requested) | **`0` OOM** (`6,928 MiB` 85% LRU cap, `1,104` hits) | Eliminates `8 GB` out-of-memory crashes |
| **Vectorized CPU `BC1` Decode (`2048×2048` equiv.)** | **`89.985 ms`** (`177.81 MiB/s`) | Move to **Async Compute GPU Shader** | `5.4×` over `16.67 ms` frame budget on CPU |
| **Decoupled `30 Hz → 60 FPS` State Interpolation** | Variable-`dt` drift on jitter | **`0.806 us/frame`** (exact monotonic motion) | Deterministic physics across `60`/`120 FPS` |

---

## Community GPU Comparison Wall

Run `python -I tools\port_preflight.py --doctor` and [submit your GPU result](https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab/issues/new?template=submit-gpu-result.yml) to help map `ReBAR`, `Subgroup`, and `VRAM` limits across hardware:

| GPU | Driver | VRAM | ReBAR (`BAR` Heap) | Subgroup | 60 FPS Vulkan Exts | System RAM |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `NVIDIA GeForce RTX 5050` | `617.42` | `7.73 GiB` | `No (214.0 MiB)` | `32..32` | `4/4` | `15.93 GiB` |

---

## Format & Architecture Glossary

| Term | Description |
| :--- | :--- |
| **`RDNA2` (`GFX10.3`)** | AMD GPU ISA used by Xbox Series X\|S (`Wave32`/`Wave64`, `EXEC` masks, `s_waitcnt`). |
| **`d3d12_xs` / `D3D12.X`** | Xbox Series console Direct3D 12 runtime; shares 28 core COM interface IDs with desktop D3D12 (`SCARAB` findings) plus console memory-placement extensions. |
| **`xmem` / `VirtualAlloc2`** | Xbox virtual/physical memory allocator; maps cleanly to Windows `MEM_RESERVE_PLACEHOLDER` arenas on PC. |
| **`BCPack`** | Xbox Series GPU block-compression stream wrapper around `BC1`–`BC7` texture payloads inside `.ttpf` / `RPF9`. |
| **`ReBAR` (`214 MiB` BAR)** | Resizable BAR; when disabled in BIOS, CPU-visible `DEVICE_LOCAL` VRAM drops to `~214–256 MiB`, forcing staged ring-buffers. |
| **`VkPipelineCache` / `GPL`** | Vulkan pipeline caching and `VK_EXT_graphics_pipeline_library` used to eliminate runtime shader compilation stalls. |

---

## Safety & Clean-Room Scope

> [!CAUTION]
> **No game executables, no keys, no retail assets.**  
> This repository contains **zero files extracted from Grand Theft Auto VI** or any commercial title. All tests run exclusively against synthetic instruction streams, synthetic `BC1`/`BC7` bit-blocks, and clean-room Windows/Vulkan APIs. Nothing here bypasses DRM, anti-cheat, or online services.

---

## Documentation Index

| Document | Topic |
| :--- | :--- |
| [`docs/ARCHITECTURE_60FPS_BLUEPRINT.md`](docs/ARCHITECTURE_60FPS_BLUEPRINT.md) | Complete 7-pillar engineering specification and `16.67 ms` 60 FPS budget |
| [`docs/SHADER_ENGINE_RESEARCH.md`](docs/SHADER_ENGINE_RESEARCH.md) | Architectural synthesis of `shadPS4`, `vkd3d-proton`, `Mesa ACO`, `DXC`, and `SPIRV-Tools` |
| [`docs/PORTWATCH_ECOSYSTEM_ANALYSIS.md`](docs/PORTWATCH_ECOSYSTEM_ANALYSIS.md) | PortWatch VI telemetry analysis (Dec 2026) and bottleneck root-cause matrix |
| [`docs/HOW_TO_CONTRIBUTE_TO_PORT_REPOS.md`](docs/HOW_TO_CONTRIBUTE_TO_PORT_REPOS.md) | Practical guide and reference Rust/Vulkan patterns for port maintainers |
| [`docs/BENCHMARK_RESULTS_RTX5050.md`](docs/BENCHMARK_RESULTS_RTX5050.md) | Full raw hardware probe and benchmark printout (`RTX 5050` + `Ryzen 5 3600X`) |
