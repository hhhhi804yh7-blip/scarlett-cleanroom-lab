"""Run all live GPU probes, RDNA2->SPIR-V compilation/execution tests, UMA & BCPack benchmarks, and write reports."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import platform
from typing import Any

from scarlett_lab.bcpack_bench import benchmark_bc1_throughput
from scarlett_lab.frame_pacing import benchmark_frame_pacing_60fps
from scarlett_lab.gpu_probe import VulkanComputeContext, collect_gpu_telemetry, telemetry_to_dict
from scarlett_lab.rdna2_lifter import (
    benchmark_lifter_throughput,
    build_sample_rdna2_fma_like_kernel,
    decode_rdna2_words,
    emit_spirv_compute,
    lift_rdna2_to_ssa,
    optimize_ssa_ir,
)
from scarlett_lab.xmem_uma import (
    benchmark_8gb_residency_policy,
    benchmark_virtual_uma_placeholders,
    query_system_ram_status,
)


def run_live_spirv_gpu_benchmark() -> dict[str, Any]:
    """Lift a clean-room RDNA2 kernel to Wave32 SPIR-V and execute it on the live Vulkan GPU."""
    raw_words = build_sample_rdna2_fma_like_kernel()
    decoded = decode_rdna2_words(raw_words)
    ssa = lift_rdna2_to_ssa(decoded, name="rdna2_wave32_live_probe", initial_wave_width=64)
    opt = optimize_ssa_ir(ssa, target_wave_width=32)
    spirv_words = emit_spirv_compute(opt)

    n = 4096
    in_a = [float((i % 97) + 1) * 0.5 for i in range(n)]
    in_b = [float((i % 53) + 2) * 0.25 for i in range(n)]
    expected = [((a * b) + a) - b for a, b in zip(in_a, in_b)]

    with VulkanComputeContext() as ctx:
        vk_res = ctx.run_spirv_compute(spirv_words, in_a, in_b, local_size_x=opt.local_size_x)

    max_err = max(abs(got - exp) for got, exp in zip(vk_res["output"], expected))
    return {
        "elements": n,
        "pruned_waitcnt": opt.pruned_waitcnt,
        "eliminated_dead_ops": opt.eliminated_dead_ops,
        "lowered_wave64_ops": opt.lowered_wave64_ops,
        "spirv_bytes": vk_res["spirv_bytes"],
        "shader_module_ms": vk_res["shader_module_ms"],
        "cold_pipeline_ms": vk_res["cold_pipeline_ms"],
        "warm_pipeline_ms": vk_res["warm_pipeline_ms"],
        "pipeline_cache_bytes": vk_res["pipeline_cache_bytes"],
        "gpu_dispatch_wait_ms": vk_res["gpu_dispatch_wait_ms"],
        "max_abs_error": max_err,
        "gpu_verified": max_err < 1e-4,
    }


def render_markdown_report(data: dict[str, Any]) -> str:
    gpu = data["gpu_telemetry"]
    live_vk = data["live_vulkan_spirv_gpu"]
    lifter = data["rdna2_lifter_cpu"]
    uma = data["xmem_virtual_uma"]
    residency = data["vram_8gb_residency_sim"]
    bc1 = data["bc1_cpu_throughput"]
    pacing = data["frame_pacing_60fps"]
    ram = data["system_ram"]

    lines = [
        "# Live Hardware Telemetry & Clean-Room Benchmark Results",
        "",
        f"- **Timestamp (UTC):** `{data['timestamp_utc']}`",
        f"- **OS / Python:** `{data['platform']}` / `Python {data['python_version']}`",
        f"- **GPU:** `{gpu['device_name']}` (Driver `{gpu['nvidia_driver']}`, Vulkan `{gpu['vulkan_api_version']}`, PCIe Gen{gpu['pcie_gen']} x{gpu['pcie_width']})",
        f"- **VRAM / System RAM:** `{gpu['device_local_heap_bytes'] / 1024**3:.2f} GiB` VRAM · `{ram['total_phys_bytes'] / 1024**3:.2f} GiB` RAM (`{ram['avail_phys_bytes'] / 1024**3:.2f} GiB` free)",
        f"- **BAR (`HOST_VISIBLE | DEVICE_LOCAL`) Heap:** `{gpu['bar_device_host_visible_bytes'] / 1024**2:.1f} MiB` (`ReBAR Enabled: {gpu['rebar_enabled']}`)",
        f"- **Subgroup Size:** `min={gpu['min_subgroup_size']}`, `max={gpu['max_subgroup_size']}`, `default={gpu['subgroup_size']}`",
        "",
        "## 1. Vulkan 60 FPS Extension Readiness (Measured on Hardware)",
        "",
        "| Extension | Supported |",
        "| :--- | :---: |",
    ]
    for ext, ok in gpu["supported_60fps_extensions"].items():
        lines.append(f"| `{ext}` | {'YES' if ok else 'NO'} |")

    lines += [
        "",
        "## 2. Live RDNA2 -> Wave32 SPIR-V Execution on GPU",
        "",
        f"- **RDNA2 Lifter Optimizations Applied:** `pruned_waitcnt={live_vk['pruned_waitcnt']}`, `eliminated_dead_ops={live_vk['eliminated_dead_ops']}`, `lowered_wave64_ops={live_vk['lowered_wave64_ops']}`",
        f"- **Generated SPIR-V Size:** `{live_vk['spirv_bytes']} bytes`",
        f"- **`vkCreateShaderModule` Latency:** `{live_vk['shader_module_ms']} ms`",
        f"- **Cold `vkCreateComputePipelines` Latency:** `{live_vk['cold_pipeline_ms']} ms` (populated `{live_vk['pipeline_cache_bytes']} bytes` cache)",
        f"- **Warm `vkCreateComputePipelines` Latency (Cached):** `{live_vk['warm_pipeline_ms']} ms`",
        f"- **Live GPU Compute Dispatch (`{live_vk['elements']}` elements):** `{live_vk['gpu_dispatch_wait_ms']} ms` (`max_abs_error={live_vk['max_abs_error']:.2e}`, verified=`{live_vk['gpu_verified']}`)",
        f"- **CPU Lifter Throughput (`{lifter['iterations']}` iterations):** `{lifter['per_shader_us']} us/shader` (`{lifter['projected_seq_26500_lifter_ms']} ms` single-thread projection for 26,500 shaders)",
        "",
        "## 3. Windows VirtualAlloc2 (`xmem` Placeholder UMA) & 8 GB VRAM Residency",
        "",
        f"- **Naive `VirtualAlloc` + Touch + `VirtualFree` ({uma['cycles']} x {uma['chunk_kb']} KiB):** `{uma['naive_alloc_free_ms']} ms`",
        f"- **`VirtualAlloc2` `MEM_RESERVE_PLACEHOLDER` ({uma['reserve_mb']} MiB arena):** `{uma['uma_placeholder_reserve_ms']} ms`",
        f"- **Placeholder Split + `MEM_REPLACE_PLACEHOLDER` Commit ({uma['effective_committed_mb']} MiB):** `{uma['uma_split_commit_ms']} ms`",
        f"- **8 GB Residency Stress (`1,500` streaming accesses across `14.4 GiB` working set):**",
        f"  - Unbounded (No Eviction): hits physical `{residency['physical_vram_mib']} MiB` OOM at step **`{residency['naive_oom_step']}`** (total requested `{residency['naive_final_used_mib']} MiB`)",
        f"  - 85%-Capped LRU Residency (`{residency['lru_budget_mib']} MiB` cap): peak `{residency['lru_peak_used_mib']} MiB`, `{residency['lru_evictions']}` evictions, `{residency['lru_cache_hits']}` hits, **`{residency['lru_oom_events']}` OOM events**",
        "",
        "## 4. BC1 Block Texture CPU Vectorized Baseline vs GPU Budget",
        "",
        f"- **2048x2048 Equivalent (`{bc1['blocks_decoded']}` blocks, `{bc1['decoded_rgba_mib']} MiB` RGBA8):** `{bc1['cpu_vectorized_ms']} ms` (`{bc1['decoded_throughput_mib_s']} MiB/s`)",
        f"- **Exceeds 16.67 ms 60 FPS frame budget if decoded on CPU in one frame?** `{bc1['exceeds_16_67ms_budget_on_cpu']}` (proves why `BCPack` must move to Async Compute GPU shaders)",
        "",
        "## 5. Decoupled 30 Hz Physics -> 60 FPS Interpolation",
        "",
        f"- **10s Simulation (`{pacing['render_frames']}` render frames, `{pacing['physics_ticks_30hz']}` 30 Hz ticks):** monotonic=`{pacing['strictly_increasing_60fps_motion']}`, overhead=`{pacing['cpu_overhead_per_frame_us']} us/frame`",
        "",
        "## 6. Automated Hardware Findings",
        "",
    ]
    for f in gpu["findings"]:
        lines.append(f"- {f}")
    if gpu["loader_warnings"]:
        lines += ["", "## 7. Detected Vulkan Loader Warnings on Test Machine", ""]
        for w in gpu["loader_warnings"]:
            lines.append(f"- `{w}`")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    results_dir = root / "results"
    docs_dir = root / "docs"
    results_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    gpu_tel = collect_gpu_telemetry()
    data: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "system_ram": query_system_ram_status(),
        "gpu_telemetry": telemetry_to_dict(gpu_tel),
        "live_vulkan_spirv_gpu": run_live_spirv_gpu_benchmark(),
        "rdna2_lifter_cpu": benchmark_lifter_throughput(),
        "xmem_virtual_uma": benchmark_virtual_uma_placeholders(),
        "vram_8gb_residency_sim": benchmark_8gb_residency_policy(
            physical_vram_mib=gpu_tel.nvidia_vram_mib or int(gpu_tel.device_local_heap_bytes / (1024 * 1024))
        ),
        "bc1_cpu_throughput": benchmark_bc1_throughput(),
        "frame_pacing_60fps": benchmark_frame_pacing_60fps(),
    }

    json_path = results_dir / "rtx5050_baseline.json"
    json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    md_path = docs_dir / "BENCHMARK_RESULTS_RTX5050.md"
    md_path.write_text(render_markdown_report(data), encoding="utf-8")

    print(f"Saved JSON results: {json_path}")
    print(f"Saved Markdown report: {md_path}")


if __name__ == "__main__":
    main()
