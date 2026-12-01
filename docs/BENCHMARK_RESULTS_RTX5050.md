# Live Hardware Telemetry & Clean-Room Benchmark Results

- **Timestamp (UTC):** `2026-12-01T21:49:33.687924+00:00`
- **OS / Python:** `Windows-11-10.0.26300-SP0` / `Python 3.12.10`
- **GPU:** `NVIDIA GeForce RTX 5050` (Driver `617.42`, Vulkan `1.4.351`, PCIe Gen3 x8)
- **VRAM / System RAM:** `7.73 GiB` VRAM · `15.93 GiB` RAM (`4.18 GiB` free)
- **BAR (`HOST_VISIBLE | DEVICE_LOCAL`) Heap:** `214.0 MiB` (`ReBAR Enabled: False`)
- **Subgroup Size:** `min=32`, `max=32`, `default=32`

## 1. Vulkan 60 FPS Extension Readiness (Measured on Hardware)

| Extension | Supported |
| :--- | :---: |
| `VK_EXT_descriptor_buffer` | YES |
| `VK_EXT_descriptor_heap` | YES |
| `VK_EXT_graphics_pipeline_library` | YES |
| `VK_EXT_memory_budget` | YES |
| `VK_EXT_memory_decompression` | YES |
| `VK_KHR_ray_query` | YES |
| `VK_KHR_ray_tracing_pipeline` | YES |
| `VK_NV_ray_tracing_invocation_reorder` | YES |
| `VK_KHR_synchronization2` | YES |
| `VK_KHR_timeline_semaphore` | YES |
| `VK_KHR_unified_image_layouts` | YES |

## 2. Live RDNA2 -> Wave32 SPIR-V Execution on GPU

- **RDNA2 Lifter Optimizations Applied:** `pruned_waitcnt=2`, `eliminated_dead_ops=1`, `lowered_wave64_ops=1`
- **Generated SPIR-V Size:** `744 bytes`
- **`vkCreateShaderModule` Latency:** `0.0078 ms`
- **Cold `vkCreateComputePipelines` Latency:** `3.1908 ms` (populated `7143 bytes` cache)
- **Warm `vkCreateComputePipelines` Latency (Cached):** `0.0139 ms`
- **Live GPU Compute Dispatch (`4096` elements):** `0.1842 ms` (`max_abs_error=0.00e+00`, verified=`True`)
- **CPU Lifter Throughput (`2000` iterations):** `54.736 us/shader` (`1450.49 ms` single-thread projection for 26,500 shaders)

## 3. Windows VirtualAlloc2 (`xmem` Placeholder UMA) & 8 GB VRAM Residency

- **Naive `VirtualAlloc` + Touch + `VirtualFree` (256 x 256 KiB):** `1.674 ms`
- **`VirtualAlloc2` `MEM_RESERVE_PLACEHOLDER` (256 MiB arena):** `0.003 ms`
- **Placeholder Split + `MEM_REPLACE_PLACEHOLDER` Commit (64.0 MiB):** `2.161 ms`
- **8 GB Residency Stress (`1,500` streaming accesses across `14.4 GiB` working set):**
  - Unbounded (No Eviction): hits physical `8151 MiB` OOM at step **`1215`** (total requested `9535 MiB`)
  - 85%-Capped LRU Residency (`6928 MiB` cap): peak `6928 MiB`, `109` evictions, `1104` hits, **`0` OOM events**

## 4. BC1 Block Texture CPU Vectorized Baseline vs GPU Budget

- **2048x2048 Equivalent (`262144` blocks, `16.0 MiB` RGBA8):** `89.985 ms` (`177.81 MiB/s`)
- **Exceeds 16.67 ms 60 FPS frame budget if decoded on CPU in one frame?** `True` (proves why `BCPack` must move to Async Compute GPU shaders)

## 5. Decoupled 30 Hz Physics -> 60 FPS Interpolation

- **10s Simulation (`600` render frames, `300` 30 Hz ticks):** monotonic=`True`, overhead=`0.806 us/frame`

## 6. Automated Hardware Findings

- 8GB-class VRAM ceiling detected (7.73 GiB); strict LRU VRAM residency cap (<=85%) is mandatory to avoid 56%-100% OOM.
- Resizable BAR is capped/disabled (HOST_VISIBLE|DEVICE_LOCAL BAR heap is only 214.0 MiB); requires explicit staging ring-buffer.
- Hardware subgroup width is locked to 32 (Wave32); RDNA2 Wave64 shaders must be lowered to Wave32 to avoid NVIDIA slow-paths.
- PCIe link is Gen3 x8; minimizes tolerance for PCIe VRAM thrashing.
- Detected 4 Vulkan loader warning(s)/error(s) (stale overlay/hook manifests).

## 7. Detected Vulkan Loader Warnings on Test Machine

- `ERROR: [Loader Message] Code 0 : loader_get_json: Failed to open JSON file C:\Program Files (x86)\Epic Games\Epic Online Services\managedArtifacts\98bc04bc842e4906993fd6d6644ffb8d\EOSOverlayVkLayer-Win64.json`
- `WARNING: [Loader Message] Code 0 : windows_read_data_files_in_registry: Registry lookup failed to get layer manifest files.`
- `WARNING: [Loader Message] Code 0 : Removing layer VK_LAYER_WEOBS_HOOK (C:\ProgramData\obs-studio-hook\we-obs-vulkan32.json) because it is a duplicate of VK_LAYER_WEOBS_HOOK (C:\ProgramData\obs-studio-hook\we-obs-vulkan64.json)`
- `WARNING: [Loader Message] Code 0 : Layer VK_LAYER_WEOBS_HOOK uses API version 1.3 which is older than the application specified API version of 1.4. May cause issues.`
