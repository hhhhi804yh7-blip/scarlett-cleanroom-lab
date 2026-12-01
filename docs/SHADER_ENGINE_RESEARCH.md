# Clean-Room Shader Compiler & Recompiler Architecture Research

This reference synthesizes proven architectural patterns from mature open-source GPU shader compilers and console-to-PC translation layers (**shadPS4**, **vkd3d-proton / dxil-spirv**, **Mesa ACO**, **DirectX Shader Compiler (DXC)**, and **Khronos SPIRV-Tools**).

## 1. Why Naive Shader Translation Fails at 60 FPS

Console titles (e.g., Xbox Series X|S / PS5) bundle tens of thousands of precompiled **AMD RDNA2** (or GCN) GPU binaries rather than high-level HLSL source. Directly emulating those binaries instruction-by-instruction causes:
- **Subgroup/Wave Divergence:** RDNA2 supports Wave32 and Wave64 with explicit 64-bit `EXEC` masks; NVIDIA GPUs execute strictly in 32-wide warps (`minSubgroupSize = maxSubgroupSize = 32`).
- **Pipeline Compilation Stutter:** Cold Vulkan `vkCreateComputePipelines` / `VkPipeline` compilation routinely costs `>20 ms` per shader on desktop drivers—exceeding an entire `16.67 ms` 60 FPS budget on a single unseen shader.
- **Descriptor Binding Overhead:** D3D12-style resource heaps translate slowly into legacy Vulkan descriptor sets unless modern hardware-pointer extensions are used.

## 2. Five-Stage Production Shader Lifter Pipeline

### Stage 1: Bit-Accurate ISA Decoding
Parse scalar (`SOP1`, `SOPP`, `SMEM`), vector (`VOP1`, `VOP2`, `VOP3`), memory (`MUBUF`), and export encodings into structured operands (`VGPR`, `SGPR`, `EXEC`, `VCC`, wait counters).

### Stage 2: SSA IR Construction & CFG Structurization
- Lift decoded ops into **Static Single Assignment (SSA)** IR (analogous to `shadPS4`'s IR or Mesa's `NIR`).
- Reconstruct structured Single-Entry-Single-Exit (`SESE`) control flow (`if/else`, loops) from raw branches, tracking `EXEC` mask saves/restores and identifying divergent scalar loops ("waterfall loops") as in `Mesa ACO` and `shadPS4`.

### Stage 3: Optimization & Hardware Lowering Passes
- **Waitcnt & Hazard Pruning:** Strip redundant console `s_waitcnt` stalls and map true dependencies to Vulkan/D3D12 memory models.
- **Wave64 -> Wave32 Adaptive Lowering:** Lower 64-bit `EXEC` / ballot / subgroup patterns cleanly for `Wave32` targets (`NVIDIA` warps and `RDNA2` native `SIMD32`).
- **Dead-Code Elimination & Register Pressure Reduction:** Minimize `VGPR`/`SGPR` pressure to prevent register spilling in VRAM.
- **Modern Resource Mapping:** Target `VK_EXT_descriptor_buffer` / `VK_EXT_descriptor_heap` (as pioneered in `vkd3d-proton`) or D3D12 SM 6.6 dynamic resources.

### Stage 4: Codegen & Strict Validation
- Emit **SPIR-V** (for Vulkan) or **DXIL** (via `DXC`/LLVM for D3D12).
- Optimize and validate generated modules offline/AOT with **`spirv-opt`** and **`spirv-val`** (`SPIRV-Tools`) before driver ingestion.

### Stage 5: Eliminating Runtime Stutter (`GPL + Disk Cache`)
- Split pipeline compilation via **`VK_EXT_graphics_pipeline_library` (GPL)** so shader stages, vertex inputs, and fragment outputs can link rapidly.
- Serialize translated SPIR-V blobs and driver `VkPipelineCache` binaries to disk (invalidating caches automatically when the lifter version changes, as in `vkd3d-proton`).
