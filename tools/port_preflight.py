"""Standalone zero-dependency preflight & diagnostic tool for GTA VI / Xbox Series PC ports.

Runs cleanly under `python -I` using ONLY the Python standard library so any port repo
or community tester can run it without third-party dependencies.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import byref, c_char_p, c_int32, c_uint32, c_uint64, c_void_p, pointer
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
from typing import Any

VK_SUCCESS = 0
VK_STRUCTURE_TYPE_APPLICATION_INFO = 0
VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO = 1
VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PROPERTIES_2 = 1000059006
VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_BUDGET_PROPERTIES_EXT = 1000237000
VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT = 0x00000001
VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT = 0x00000002
VK_API_VERSION_1_3 = (1 << 22) | (3 << 12)


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", c_uint32),
        ("dwMemoryLoad", c_uint32),
        ("ullTotalPhys", c_uint64),
        ("ullAvailPhys", c_uint64),
        ("ullTotalPageFile", c_uint64),
        ("ullAvailPageFile", c_uint64),
        ("ullTotalVirtual", c_uint64),
        ("ullAvailVirtual", c_uint64),
        ("ullAvailExtendedVirtual", c_uint64),
    ]


class _VkApplicationInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("pApplicationName", c_char_p),
        ("applicationVersion", c_uint32),
        ("pEngineName", c_char_p),
        ("engineVersion", c_uint32),
        ("apiVersion", c_uint32),
    ]


class _VkInstanceCreateInfo(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("flags", c_uint32),
        ("pApplicationInfo", ctypes.POINTER(_VkApplicationInfo)),
        ("enabledLayerCount", c_uint32),
        ("ppEnabledLayerNames", ctypes.POINTER(c_char_p)),
        ("enabledExtensionCount", c_uint32),
        ("ppEnabledExtensionNames", ctypes.POINTER(c_char_p)),
    ]


class _VkExtensionProperties(ctypes.Structure):
    _fields_ = [("extensionName", ctypes.c_char * 256), ("specVersion", c_uint32)]


class _VkPhysicalDeviceProperties(ctypes.Structure):
    _fields_ = [
        ("apiVersion", c_uint32),
        ("driverVersion", c_uint32),
        ("vendorID", c_uint32),
        ("deviceID", c_uint32),
        ("deviceType", c_uint32),
        ("deviceName", ctypes.c_char * 256),
        ("pipelineCacheUUID", ctypes.c_ubyte * 16),
        ("limits_and_sparse", ctypes.c_ubyte * 528),
    ]


class _VkMemoryType(ctypes.Structure):
    _fields_ = [("propertyFlags", c_uint32), ("heapIndex", c_uint32)]


class _VkMemoryHeap(ctypes.Structure):
    _fields_ = [("size", c_uint64), ("flags", c_uint32)]


class _VkPhysicalDeviceMemoryProperties(ctypes.Structure):
    _fields_ = [
        ("memoryTypeCount", c_uint32),
        ("memoryTypes", _VkMemoryType * 32),
        ("memoryHeapCount", c_uint32),
        ("memoryHeaps", _VkMemoryHeap * 16),
    ]


class _VkMemoryBudgetExt(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("heapBudget", c_uint64 * 16),
        ("heapUsage", c_uint64 * 16),
    ]


class _VkMemoryProps2(ctypes.Structure):
    _fields_ = [
        ("sType", c_uint32),
        ("pNext", c_void_p),
        ("memoryProperties", _VkPhysicalDeviceMemoryProperties),
    ]


def _query_windows_memory() -> dict[str, Any]:
    k32 = ctypes.WinDLL("kernel32.dll")
    ms = _MEMORYSTATUSEX()
    ms.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMORYSTATUSEX)]
    k32.GlobalMemoryStatusEx.restype = c_uint32
    if not k32.GlobalMemoryStatusEx(byref(ms)):
        raise ctypes.WinError()
    pagefile_bytes = max(0, int(ms.ullTotalPageFile) - int(ms.ullTotalPhys))
    return {
        "total_ram_gib": round(ms.ullTotalPhys / 1024**3, 2),
        "avail_ram_gib": round(ms.ullAvailPhys / 1024**3, 2),
        "pagefile_gib": round(pagefile_bytes / 1024**3, 2),
        "total_commit_gib": round(ms.ullTotalPageFile / 1024**3, 2),
        "avail_commit_gib": round(ms.ullAvailPageFile / 1024**3, 2),
        "memory_load_pct": int(ms.dwMemoryLoad),
    }


def _query_vulkan_basics() -> dict[str, Any]:
    vk = ctypes.WinDLL("vulkan-1.dll")
    vk.vkCreateInstance.argtypes = [ctypes.POINTER(_VkInstanceCreateInfo), c_void_p, ctypes.POINTER(c_uint64)]
    vk.vkCreateInstance.restype = c_int32
    vk.vkDestroyInstance.argtypes = [c_uint64, c_void_p]
    vk.vkDestroyInstance.restype = None
    vk.vkEnumeratePhysicalDevices.argtypes = [c_uint64, ctypes.POINTER(c_uint32), ctypes.POINTER(c_uint64)]
    vk.vkEnumeratePhysicalDevices.restype = c_int32
    vk.vkGetPhysicalDeviceProperties.argtypes = [c_uint64, ctypes.POINTER(_VkPhysicalDeviceProperties)]
    vk.vkGetPhysicalDeviceProperties.restype = None
    vk.vkEnumerateDeviceExtensionProperties.argtypes = [c_uint64, c_char_p, ctypes.POINTER(c_uint32), ctypes.POINTER(_VkExtensionProperties)]
    vk.vkEnumerateDeviceExtensionProperties.restype = c_int32
    vk.vkGetPhysicalDeviceMemoryProperties2.argtypes = [c_uint64, ctypes.POINTER(_VkMemoryProps2)]
    vk.vkGetPhysicalDeviceMemoryProperties2.restype = None

    app = _VkApplicationInfo(VK_STRUCTURE_TYPE_APPLICATION_INFO, None, b"port_preflight", 1, b"preflight", 1, VK_API_VERSION_1_3)
    ici = _VkInstanceCreateInfo(VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, None, 0, pointer(app), 0, None, 0, None)
    inst = c_uint64(0)
    if vk.vkCreateInstance(byref(ici), None, byref(inst)) != VK_SUCCESS:
        raise RuntimeError("vkCreateInstance failed")

    try:
        cnt = c_uint32(0)
        vk.vkEnumeratePhysicalDevices(inst, byref(cnt), None)
        if cnt.value == 0:
            raise RuntimeError("No Vulkan GPU found")
        devs = (c_uint64 * cnt.value)()
        vk.vkEnumeratePhysicalDevices(inst, byref(cnt), devs)
        pd = devs[0]

        props = _VkPhysicalDeviceProperties()
        vk.vkGetPhysicalDeviceProperties(pd, byref(props))

        ext_cnt = c_uint32(0)
        vk.vkEnumerateDeviceExtensionProperties(pd, None, byref(ext_cnt), None)
        exts = (_VkExtensionProperties * ext_cnt.value)()
        vk.vkEnumerateDeviceExtensionProperties(pd, None, byref(ext_cnt), exts)
        ext_set = {e.extensionName.decode("utf-8", errors="ignore") for e in exts}

        budget = _VkMemoryBudgetExt(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_BUDGET_PROPERTIES_EXT, None)
        mem2 = _VkMemoryProps2(
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PROPERTIES_2,
            c_void_p(ctypes.addressof(budget)) if "VK_EXT_memory_budget" in ext_set else None,
        )
        vk.vkGetPhysicalDeviceMemoryProperties2(pd, byref(mem2))
        mp = mem2.memoryProperties

        hv_dl_heaps: set[int] = set()
        for idx in range(mp.memoryTypeCount):
            flags = mp.memoryTypes[idx].propertyFlags
            if (flags & (VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)) == (
                VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT
            ):
                hv_dl_heaps.add(mp.memoryTypes[idx].heapIndex)

        vram_bytes = 0
        bar_bytes = 0
        for h_idx in range(mp.memoryHeapCount):
            heap = mp.memoryHeaps[h_idx]
            if heap.flags & 0x1:
                if h_idx in hv_dl_heaps and heap.size <= 512 * 1024 * 1024:
                    bar_bytes = max(bar_bytes, int(heap.size))
                else:
                    vram_bytes = max(vram_bytes, int(heap.size))
        if bar_bytes == 0 and hv_dl_heaps:
            for h_idx in hv_dl_heaps:
                bar_bytes = max(bar_bytes, int(mp.memoryHeaps[h_idx].size))

        ver = props.apiVersion
        return {
            "gpu_name": props.deviceName.decode("utf-8", errors="ignore"),
            "vulkan_api": f"{(ver >> 22) & 0x7F}.{(ver >> 12) & 0x3FF}.{ver & 0xFFF}",
            "vram_gib": round(vram_bytes / 1024**3, 2),
            "bar_mib": round(bar_bytes / 1024**2, 1),
            "rebar_enabled": bar_bytes > 512 * 1024 * 1024,
            "has_descriptor_buffer": "VK_EXT_descriptor_buffer" in ext_set,
            "has_graphics_pipeline_library": "VK_EXT_graphics_pipeline_library" in ext_set,
            "has_memory_budget": "VK_EXT_memory_budget" in ext_set,
            "has_ray_query": "VK_KHR_ray_query" in ext_set,
        }
    finally:
        vk.vkDestroyInstance(inst, None)


def _query_vulkaninfo_subgroups_and_warnings() -> dict[str, Any]:
    warnings: list[str] = []
    sg_min = sg_max = sg_def = None
    try:
        proc = subprocess.run(["vulkaninfo"], capture_output=True, text=True, timeout=15, check=False)
        for line in (proc.stderr + "\n" + proc.stdout).splitlines():
            if line.startswith(("ERROR:", "WARNING:")):
                warnings.append(line.strip())
            if sg_def is None:
                m = re.search(r"^\s*subgroupSize\s*=\s*(\d+)", line)
                if m:
                    sg_def = int(m.group(1))
            if sg_min is None:
                m = re.search(r"^\s*minSubgroupSize\s*=\s*(\d+)", line)
                if m:
                    sg_min = int(m.group(1))
            if sg_max is None:
                m = re.search(r"^\s*maxSubgroupSize\s*=\s*(\d+)", line)
                if m:
                    sg_max = int(m.group(1))
    except OSError:
        pass
    return {
        "subgroup_default": sg_def,
        "subgroup_min": sg_min,
        "subgroup_max": sg_max,
        "loader_warnings": warnings,
    }


def _query_nvidia_driver() -> str | None:
    try:
        smi = subprocess.run(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if smi.returncode == 0 and smi.stdout.strip():
            return smi.stdout.strip().splitlines()[0].strip()
    except OSError:
        pass
    return None


def build_doctor_actions(report: dict[str, Any]) -> list[str]:
    """Generate non-destructive, actionable remediation steps from detected bottlenecks."""
    actions: list[str] = []
    mem = report["memory"]
    if not report["rebar_enabled"]:
        actions.append(
            f"[ReBAR] Current BAR is {report['bar_mib']} MiB. Reboot to BIOS/UEFI -> enable 'Above 4G Decoding' + 'Resizable BAR Support' (and disable CSM) if your motherboard/CPU supports it."
        )
    if mem["total_ram_gib"] <= 16.5 and mem["total_commit_gib"] < 36.0:
        actions.append(
            f"[Pagefile] Total commit is {mem['total_commit_gib']} GiB (RAM {mem['total_ram_gib']} GiB + Pagefile {mem['pagefile_gib']} GiB). Increase Windows custom Pagefile on an SSD (e.g. Initial 16384 MB / Max 32768 MB via sysdm.cpl -> Advanced -> Performance -> Virtual Memory) to prevent 23-53 GB commit OOM."
        )
    for w in report["loader_warnings"]:
        if "Failed to open JSON file" in w:
            actions.append(f"[Vulkan Layer Missing] Stale implicit layer manifest detected ({w.split('Failed to open JSON file')[-1].strip()}). Reinstall that overlay or inspect HKLM\\SOFTWARE\\Khronos\\Vulkan\\ImplicitLayers.")
        elif "duplicate" in w.lower():
            actions.append("[Vulkan Layer Duplicate] Duplicate OBS/overlay Vulkan hook JSON registered (32-bit/64-bit collision). Update OBS Studio or disable unused overlay hooks if startup fails.")
    if report["subgroup_range"] == [32, 32]:
        actions.append("[Wave32 Hardware] Your GPU supports 32-wide subgroups only. Prefer Wave32-aware builds or test with LEONIDA_W64_EMULATE=1 when running RDNA2 compute tests.")
    if not actions:
        actions.append("[Healthy] No critical host bottlenecks detected for clean-room GPU tests.")
    return actions


def collect_preflight_report() -> dict[str, Any]:
    mem = _query_windows_memory()
    vk = _query_vulkan_basics()
    sg = _query_vulkaninfo_subgroups_and_warnings()
    driver = _query_nvidia_driver()

    risks: list[str] = []
    recommendations: list[str] = []

    if vk["vram_gib"] <= 8.2:
        risks.append(f"8GB-class VRAM ({vk['vram_gib']} GiB): high OOM risk on unbounded builds (e.g. foxhound/ReVIctory).")
        recommendations.append("Keep RT off initially and ensure >=16-32 GB Windows pagefile headroom.")
    if not vk["rebar_enabled"]:
        risks.append(f"Resizable BAR disabled/capped ({vk['bar_mib']} MiB HOST_VISIBLE|DEVICE_LOCAL BAR).")
        recommendations.append("Enable Resizable BAR / Above 4G Decoding in BIOS if supported, or use a port with explicit staging ring-buffers.")
    if mem["total_ram_gib"] <= 16.5:
        risks.append(
            f"16GB-class RAM ({mem['total_ram_gib']} GiB total, {mem['avail_ram_gib']} GiB free, Pagefile {mem['pagefile_gib']} GiB): ports consuming 23-53 GB RAM will hit OOM."
        )
        recommendations.append("Close background apps before testing and prefer memory-bounded builds like VIctory-xmem.")
    if sg["subgroup_min"] == 32 and sg["subgroup_max"] == 32:
        risks.append("Wave32-only subgroup hardware (32..32): builds lacking Wave64->Wave32 lowering may stall on NVIDIA.")
        recommendations.append("On NVIDIA, test Wave32-aware builds (mandy, foxhound, Whiplash-NVIDIA) or enable wave64 emulation flags in test suites.")
    if sg["loader_warnings"]:
        risks.append(f"{len(sg['loader_warnings'])} Vulkan loader warning(s) detected (stale overlays/hooks).")
        recommendations.append("Run with `--doctor` to inspect exact stale/duplicate Vulkan layer entries.")

    report: dict[str, Any] = {
        "os": platform.platform(),
        "gpu_name": vk["gpu_name"],
        "driver_version": driver,
        "vulkan_api": vk["vulkan_api"],
        "vram_gib": vk["vram_gib"],
        "bar_mib": vk["bar_mib"],
        "rebar_enabled": vk["rebar_enabled"],
        "subgroup_range": [sg["subgroup_min"], sg["subgroup_max"]],
        "extensions": {
            "descriptor_buffer": vk["has_descriptor_buffer"],
            "graphics_pipeline_library": vk["has_graphics_pipeline_library"],
            "memory_budget": vk["has_memory_budget"],
            "ray_query": vk["has_ray_query"],
        },
        "memory": mem,
        "loader_warnings": sg["loader_warnings"],
        "risks": risks,
        "recommendations": recommendations,
    }
    report["doctor_actions"] = build_doctor_actions(report)
    return report


def format_community_table_row(report: dict[str, Any]) -> str:
    ext = report["extensions"]
    smin, smax = report["subgroup_range"]
    rebar_str = f"Yes ({report['bar_mib']} MiB)" if report["rebar_enabled"] else f"No ({report['bar_mib']} MiB)"
    ext_ok = sum(1 for v in ext.values() if v)
    return (
        f"| `{report['gpu_name']}` | `{report['driver_version'] or 'N/A'}` | `{report['vram_gib']} GiB` | "
        f"`{rebar_str}` | `{smin}..{smax}` | `{ext_ok}/4` | `{report['memory']['total_ram_gib']} GiB` |"
    )


def format_markdown_card(report: dict[str, Any], include_doctor: bool = False) -> str:
    mem = report["memory"]
    ext = report["extensions"]
    smin, smax = report["subgroup_range"]
    lines = [
        "### Port Preflight Diagnostic Card",
        f"- **OS:** `{report['os']}`",
        f"- **GPU:** `{report['gpu_name']}` (Driver `{report['driver_version'] or 'N/A'}`, Vulkan `{report['vulkan_api']}`)",
        f"- **VRAM / BAR:** `{report['vram_gib']} GiB` VRAM · `{report['bar_mib']} MiB` BAR (`ReBAR={report['rebar_enabled']}`)",
        f"- **RAM / Pagefile / Commit:** `{mem['avail_ram_gib']} / {mem['total_ram_gib']} GiB` free RAM · `{mem['pagefile_gib']} GiB` pagefile · `{mem['avail_commit_gib']} / {mem['total_commit_gib']} GiB` commit",
        f"- **Subgroup Range:** `{smin}..{smax}`",
        f"- **Key Extensions:** `descriptor_buffer={ext['descriptor_buffer']}`, `gpl={ext['graphics_pipeline_library']}`, `memory_budget={ext['memory_budget']}`, `ray_query={ext['ray_query']}`",
        "",
        "**Detected Bottleneck Risks:**",
    ]
    for r in report["risks"]:
        lines.append(f"- {r}")
    lines += ["", "**Recommended Mitigations:**"]
    for rec in report["recommendations"]:
        lines.append(f"- {rec}")
    if include_doctor:
        lines += ["", "**Preflight Doctor Actions:**"]
        for act in report["doctor_actions"]:
            lines.append(f"- {act}")
        lines += ["", "**Community Table Row (copy to README / Issue):**", format_community_table_row(report)]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clean-room Windows/Vulkan port preflight diagnostic & doctor")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    parser.add_argument("--doctor", action="store_true", help="Include concrete remediation steps and community table row")
    parser.add_argument("--out", type=Path, help="Optional output file path (written UTF-8 with LF line endings)")
    args = parser.parse_args(argv)

    if sys.platform != "win32":
        print("port_preflight.py currently targets Windows (kernel32/vulkan-1.dll).", file=sys.stderr)
        return 2

    report = collect_preflight_report()
    output_text = (json.dumps(report, indent=2) + "\n") if args.json else format_markdown_card(report, include_doctor=args.doctor)

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output_text, encoding="utf-8", newline="\n")
    else:
        print(output_text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
