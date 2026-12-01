# 60 FPS Clean-Room Engineering Blueprint (Xbox Series Scarlett → PC)

> [!IMPORTANT]
> **Baseline vs. Target Architecture:**  
> Observed baseline metrics in this specification come from public community testing on **PortWatch VI** (`portwatch-vi.xyz`, December 2026) and local hardware probes in [`BENCHMARK_RESULTS_RTX5050.md`](BENCHMARK_RESULTS_RTX5050.md). The subsystems, frame budgets, and optimization passes below represent a **clean-room target architecture** designed to move PC compatibility layers from `2–21 FPS` to a locked **`60.0 FPS` (`≤ 16.67 ms/frame`)** with zero shader stutter.

---

## 1. Plain-Language Summary vs. Systems Goal

- **For Testers & Non-Engine Readers:** Today's ports stutter and run slowly because console shaders (`RDNA2`) are translated on the fly, `8 GB` graphics cards overflow into slow system RAM over PCIe, textures decompress on the CPU instead of the GPU, and `30 FPS` console timing creates stalls. Fixing those five bottlenecks—not buying a faster GPU—is what unlocks `60 FPS`.
- **For Systems & Graphics Engineers:** Even an `RTX 5090` plateaus at `~21 FPS` in `mandy`, proving that CPU-side synchronization, `d3d12_xs` command-list overhead, uncached PSO creation (`21.74 ms` on a single minimal shader), `Wave64 → Wave32` mismatch, and unpooled virtual memory are the dominant constraints.

---

## 2. Target 16.67 ms Frame Budget (`60.0 FPS`, `1% Low ≥ 57 FPS`)

Target reference class: **`RTX 4070 / RX 7800 XT`** + **`Ryzen 7 7700X`** + **`16–32 GB RAM`** + **`NVMe SSD`** (`1440p` upscaled to `4K`, Quality upscaler, no Frame Generation):

| Frame Phase | Max Budget | Core Engineering Mechanisms |
| :--- | :---: | :--- |
| **CPU Simulation + Parallel Command Recording** | **`≤ 5.0 ms`** | Decoupled fixed-timestep physics + interpolation; lock-free `kernelx`/`xgameruntime` (`SRWLock`, `WaitOnAddress`); multi-threaded command-list recording. |
| **GPU Geometry, Culling &amp; GBuffer** | **`≤ 3.5 ms`** | Direct `D3D12` pass-through for shared `d3d12_xs` interfaces (`SCARAB`); `SM 6.6` / `VK_EXT_descriptor_buffer` bindless descriptors; batched Enhanced Barriers. |
| **Lighting &amp; Ray Tracing (`RTGI / Reflections`)** | **`≤ 4.2 ms`** | Two-level BVH caching (static `BLAS`, Async Compute `TLAS`); `RayQuery` + `SER` (`VK_NV_ray_tracing_invocation_reorder`); quarter-res temporal denoising (`ReSTIR GI` / `NRD`). |
| **Post-Processing, Upscaling &amp; Present** | **`≤ 2.3 ms`** | Swapchain-independent `DLSS` / `FSR 3.1` / `XeSS` / `TSR` + `Reflex` / `Anti-Lag 2`. |
| **Frame-Pacing Safety Headroom** | **`1.67 ms`** | Absorbs transient frame spikes so `1% Low` stays above `57 FPS`. |
| **Total Frame Budget** | **`16.67 ms`** | **Locked `60.0 FPS`, `0` shader stutter, `0` OOM crashes** |

---

## 3. Target Runtime Pipeline

```mermaid
flowchart TD
    A["User-Supplied Clean Assets (RPF9 + BCPack + Shaders)"] --> B["Clean-Room Loader / Static Recompiler"]
    B --> C["Lock-Free HLE Runtime (kernelx, xgameruntime, Timing)"]
    B --> D["Virtual UMA & xmem Manager (VirtualAlloc2 + LRU Budget)"]
    A --> E["Async I/O (DirectStorage / io_uring) + GPU BCPack Compute"]
    E --> D
    B --> F["AOT RDNA2 Shader Lifter (ISA -> SSA IR -> DXIL / SPIR-V)"]
    F --> G["Pre-Compiled PSO & GPL Disk Cache (0 Runtime Stutter)"]
    C --> H["D3D12.X Fast-Path Layer (28 Shared IDs + Bindless)"]
    G --> H
    D --> H
    H --> I["Async Compute Queue (BVH Update, RTGI Denoise, BCPack)"]
    H --> J["Graphics Queue (Multi-Threaded Command Lists)"]
    I --> K["Decoupled 60 FPS Interpolated Present + Reflex / Anti-Lag 2"]
    J --> K
```

---

## 4. Seven Core Technical Pillars

### Pillar 1 — Virtual UMA &amp; Bounded VRAM Residency (`xmem` Engine)
- **Virtual Placeholder Arenas:** Reserve contiguous `64 KiB` / `2 MiB` virtual regions via Windows `VirtualAlloc2` (`MEM_RESERVE_PLACEHOLDER` / `MEM_REPLACE_PLACEHOLDER`) or Linux `memfd_create` + `userfaultfd` without duplicate staging copies.
- **ReBAR-Aware Ring Buffers:** Use `D3D12_HEAP_TYPE_GPU_UPLOAD` / `HOST_VISIBLE | DEVICE_LOCAL` when Resizable BAR is active, and fall back cleanly to bounded staging rings (`≤ 64 MiB`) when BAR is capped (e.g., `214 MiB` on default BIOS setups).
- **85% Hard VRAM Ceiling (`LRU` Eviction):** Poll `IDXGIAdapter3::QueryVideoMemoryInfo` / `VK_EXT_memory_budget` and evict cold high-resolution mipmaps (`Mip 0/1`) asynchronously before Windows/Vulkan spills descriptors to system RAM (`~65×` slower over PCIe as measured in `vk_descriptor_bench.exe`).
- **Transient Resource Aliasing:** Place non-overlapping render targets onto shared `ID3D12Heap` / `VkDeviceMemory` regions (`30%–45%` VRAM reduction).

### Pillar 2 — Ahead-of-Time `RDNA2` Shader Lifter (`ISA → SSA IR → SPIR-V / DXIL`)
- **Bit-Accurate Decoding &amp; CFG Structurization:** Reconstruct structured `SESE` loops and branches (`if/else`) from ~26,500–26,698 `GFX10.3` programs while tracking `EXEC` mask saves/restores and divergent waterfall loops.
- **Hazard &amp; Waitcnt Pruning:** Strip redundant console `s_waitcnt` stalls and map true dependencies to Vulkan/D3D12 memory models.
- **Wave64 → Wave32 Lowering:** Convert 64-wide `EXEC` / ballot / subgroup intrinsics to native `Wave32` paths so NVIDIA (`subgroupSize = 32..32`) and Intel cards avoid slow fallback paths.
- **Zero-Stutter Precompilation:** Precompile translated shaders into serialized `VkPipelineCache` / `ID3D12PipelineLibrary` artifacts (`0.0139 ms` warm lookup vs `21.74 ms` uncached cold compile) and split dynamic linking via `VK_EXT_graphics_pipeline_library`.

### Pillar 3 — Zero-Wrapper `d3d12_xs` Fast-Path Graphics Layer
- **Direct VTable Pass-Through:** Route the 28 COM interface IDs shared between `d3d12_xs` and desktop `D3D12` (documented by `SCARAB`) without per-draw wrapper locks.
- **Bindless Descriptor Buffers:** Adopt `SM 6.6` Dynamic Resources / `VK_EXT_descriptor_buffer` (`VK_EXT_descriptor_heap`) to eliminate descriptor-table churn.
- **Barrier Batching &amp; TDR Guard:** Merge adjacent state transitions into batched Enhanced Barriers and slice long Async Compute dispatches into `≤ 2 ms` chunks with `Timeline Semaphores` to avoid `GPU Watchdog` / Windows TDR hangs.

### Pillar 4 — GPU-Driven `BCPack` &amp; `DirectStorage` Streaming
- Replace synchronous CPU texture decompression (`89.99 ms` for one `2048×2048` `BC1` batch on CPU) with `DirectStorage` / `io_uring` async reads feeding `BC1`–`BC7` compute decompression shaders on the `Async Compute` queue.

### Pillar 5 — Scalable Ray Tracing &amp; `RT-Off` Hybrid Lighting
- Cache static `BLAS` acceleration structures in VRAM, rebuild only moving `TLAS` nodes asynchronously, enable `SER` (`VK_NV_ray_tracing_invocation_reorder`) + `RayQuery`, and trace at quarter/half resolution with `ReSTIR GI` / `NRD` denoising.
- Provide a complete `SSGI + Irradiance Probe + SSR` fallback when `RT` is disabled so foliage, interiors, and water remain visually intact.

### Pillar 6 — Decoupled `30 Hz` Simulation → `60–120 FPS` Interpolation
- Separate fixed-timestep console simulation ticks (`1/30 s` or validated `1/60 s`) from swapchain presentation using monotonic sub-frame state interpolation (`0.806 us/frame` overhead), preventing vehicle/boat physics drift while guaranteeing smooth `60+ FPS` motion.

### Pillar 7 — Clean-Room Governance &amp; Automated Acceptance Gate
- Maintain strict **Zero-Asset / Clean-Room** separation (`check_no_game_data.py`), automated CI verification across `Windows` and `Linux`, and continuous profiling (`Tracy` / `PIX` / `RenderDoc` markers) targeting:
  - `≥ 60.0 FPS` (`1% Low ≥ 56.0 FPS`), `0` runtime shader stalls, `≤ 85%` VRAM usage (`0` OOM), and `0` crashes over multi-hour stress loops.
