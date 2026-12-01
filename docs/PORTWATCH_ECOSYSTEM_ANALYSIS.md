# PortWatch VI Ecosystem Analysis & Bottleneck Matrix (Dec 2026 Snapshot)

Based on public community telemetry published on `portwatch-vi.xyz` and `PortWatch Lab` (standard test target: `1440p` upscaled to `4K`, Quality upscaling, **no Frame Generation**, normalized to an `RTX 4070 / Ryzen 7 7700X`-class reference PC):

## 1. Observed Active Builds & Root Bottlenecks
- **Leading Open Build (`VIctory-xmem`):** Reaches `79%` progress (`20.5–21 FPS` median, up to `28.5 FPS` on `RX 9070 XT` on Linux/AMD) largely by constraining memory footprint to `11–12 GB VRAM` and `13–16 GB RAM`.
- **Memory & OOM Failures:** Unbounded/leaking allocations cause `56%–100%` VRAM OOM rates on `8 GB` cards across `ReVIctory`, `mandy`, `Eikkapine`, `foxhound`, `Whiplash-NVIDIA`, and `NVIctory`, with `foxhound` exceeding `26.4 GB VRAM` and `53 GB RAM` with RT enabled.
- **NVIDIA Wave/Shader Divergence:** Direct RDNA2 translation builds exhibit massive vendor skew (e.g., `ReVIctory`: `17.2 FPS` AMD vs `2 FPS` NVIDIA; `SlaktarnVI`: `22.6 FPS` AMD vs `3.2 FPS` NVIDIA).
- **CPU / Translation Ceiling:** On `mandy`, an `RTX 5090` (`21 FPS`) matches an `RTX 5080` (`20.7 FPS`), confirming the primary ceiling lies in CPU synchronization, `D3D12.X` translation, and shader overhead rather than raw GPU TFLOPS.
- **Ray Tracing & Texture Codecs:** Enabling RT collapses performance (`mandy` `14 -> 5.5 FPS`, `Eikkapine` jumps to `7.34 crashes/hr`), while CPU-bound `BCPack` (`BC7` incomplete) leaves full-detail textures at `14%–47%`.

## 2. Clean-Room Technical Solutions Implemented / Prototyped in This Repo
1. **Hardware & Extension Telemetry (`gpu_probe.py`):** Probes live Vulkan 1.4 extensions (`descriptor_buffer`, `descriptor_heap`, `graphics_pipeline_library`, `memory_budget`, `ray_query`, `SER`), subgroup width (`32` vs `64`), and PCIe BAR heap size (`ReBAR` detection).
2. **RDNA2 -> Wave32 SPIR-V 1.3 Lifter (`rdna2_lifter.py`):** Demonstrates `s_waitcnt` pruning, DCE, `Wave64 -> Wave32` lowering, and live `VkPipelineCache` cold-vs-warm compilation timing on real GPU hardware.
3. **Virtual UMA & 8 GB Residency (`xmem_uma.py`):** Demonstrates Windows `VirtualAlloc2` (`MEM_RESERVE_PLACEHOLDER`) arena reservation and 85%-capped LRU VRAM eviction (`0` OOM events).
4. **Block Texture CPU Baseline (`bcpack_bench.py`):** Quantifies why CPU-side block decompression overflows `16.67 ms` budgets and must run on GPU Async Compute.
5. **Decoupled Simulation Timing (`frame_pacing.py`):** Verifies fixed-timestep (`30 Hz`) physics decoupled from smooth `60/120 FPS` interpolated rendering.
