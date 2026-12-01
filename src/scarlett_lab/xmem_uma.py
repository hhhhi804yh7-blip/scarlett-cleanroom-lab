"""Clean-room Windows VirtualAlloc2 (MEM_RESERVE_PLACEHOLDER) xmem UMA & LRU VRAM budget benchmark."""

from __future__ import annotations

from collections import OrderedDict
import ctypes
from ctypes import byref, c_size_t, c_uint32, c_uint64, c_void_p
from dataclasses import dataclass
import time
from typing import Any

MEM_COMMIT = 0x00001000
MEM_RESERVE = 0x00002000
MEM_RELEASE = 0x00008000
MEM_RESERVE_PLACEHOLDER = 0x00040000
MEM_REPLACE_PLACEHOLDER = 0x00004000
MEM_PRESERVE_PLACEHOLDER = 0x00000002
PAGE_NOACCESS = 0x01
PAGE_READWRITE = 0x04


class MEMORYSTATUSEX(ctypes.Structure):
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


def _get_win_vm_apis() -> tuple[Any, Any, Any, Any, Any]:
    k32 = ctypes.WinDLL("kernel32.dll")
    kbase = ctypes.WinDLL("kernelbase.dll")

    get_cur_proc = k32.GetCurrentProcess
    get_cur_proc.restype = c_void_p

    valloc2 = kbase.VirtualAlloc2
    valloc2.argtypes = [c_void_p, c_void_p, c_size_t, c_uint32, c_uint32, c_void_p, c_uint32]
    valloc2.restype = c_void_p

    valloc = k32.VirtualAlloc
    valloc.argtypes = [c_void_p, c_size_t, c_uint32, c_uint32]
    valloc.restype = c_void_p

    vfree = k32.VirtualFree
    vfree.argtypes = [c_void_p, c_size_t, c_uint32]
    vfree.restype = c_uint32

    mem_status = k32.GlobalMemoryStatusEx
    mem_status.argtypes = [ctypes.POINTER(MEMORYSTATUSEX)]
    mem_status.restype = c_uint32

    return get_cur_proc, valloc2, valloc, vfree, mem_status


def query_system_ram_status() -> dict[str, int]:
    _, _, _, _, mem_status = _get_win_vm_apis()
    ms = MEMORYSTATUSEX()
    ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not mem_status(byref(ms)):
        raise ctypes.WinError()
    return {
        "total_phys_bytes": int(ms.ullTotalPhys),
        "avail_phys_bytes": int(ms.ullAvailPhys),
        "memory_load_pct": int(ms.dwMemoryLoad),
    }


def benchmark_virtual_uma_placeholders(
    reserve_mb: int = 256,
    chunk_kb: int = 256,
    commit_cycles: int = 256,
) -> dict[str, Any]:
    """Benchmark real Windows VirtualAlloc2 placeholder reserve/split/commit vs naive alloc/free cycles."""
    get_cur_proc, valloc2, valloc, vfree, _ = _get_win_vm_apis()
    proc = get_cur_proc()
    reserve_bytes = reserve_mb * 1024 * 1024
    chunk_bytes = chunk_kb * 1024
    if reserve_bytes < chunk_bytes * commit_cycles:
        raise ValueError("reserve_bytes must hold all benchmark placeholder chunks")

    # 1. Naive VirtualAlloc(RESERVE|COMMIT) + VirtualFree cycles (simulating unpooled allocations)
    t0 = time.perf_counter()
    for _ in range(commit_cycles):
        ptr = valloc(None, chunk_bytes, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE)
        if not ptr:
            raise ctypes.WinError()
        ctypes.memset(ptr, 0xA5, 4096)  # Touch first page so OS actually faults & commits
        if not vfree(ptr, 0, MEM_RELEASE):
            raise ctypes.WinError()
    naive_ms = (time.perf_counter() - t0) * 1000.0

    # 2. VirtualAlloc2 MEM_RESERVE_PLACEHOLDER -> split -> commit/reuse ring (xmem UMA style)
    t1 = time.perf_counter()
    base = valloc2(proc, None, reserve_bytes, MEM_RESERVE | MEM_RESERVE_PLACEHOLDER, PAGE_NOACCESS, None, 0)
    if not base:
        raise ctypes.WinError()
    reserve_ms = (time.perf_counter() - t1) * 1000.0

    sub_ptrs: list[int] = []
    t2 = time.perf_counter()
    try:
        # Split placeholder regions sequentially from the front of the reserved UMA arena
        for i in range(commit_cycles):
            sub_addr = base + i * chunk_bytes
            is_last_full = (i * chunk_bytes + chunk_bytes == reserve_bytes)
            if not is_last_full:
                ok = vfree(c_void_p(sub_addr), chunk_bytes, MEM_RELEASE | MEM_PRESERVE_PLACEHOLDER)
                if not ok:
                    raise ctypes.WinError()
            sub_ptrs.append(sub_addr)

        # Commit each placeholder block with MEM_REPLACE_PLACEHOLDER
        for sub_addr in sub_ptrs:
            p = valloc2(proc, c_void_p(sub_addr), chunk_bytes, MEM_RESERVE | MEM_COMMIT | MEM_REPLACE_PLACEHOLDER, PAGE_READWRITE, None, 0)
            if not p:
                raise ctypes.WinError()
            ctypes.memset(p, 0x5A, 4096)
        placeholder_ms = (time.perf_counter() - t2) * 1000.0
    finally:
        # Release all individual replaced chunks + remaining tail placeholder
        for sub_addr in sub_ptrs:
            vfree(c_void_p(sub_addr), 0, MEM_RELEASE)
        tail_offset = commit_cycles * chunk_bytes
        if tail_offset < reserve_bytes:
            vfree(c_void_p(base + tail_offset), 0, MEM_RELEASE)

    return {
        "reserve_mb": reserve_mb,
        "chunk_kb": chunk_kb,
        "cycles": commit_cycles,
        "naive_alloc_free_ms": round(naive_ms, 3),
        "uma_placeholder_reserve_ms": round(reserve_ms, 3),
        "uma_split_commit_ms": round(placeholder_ms, 3),
        "effective_committed_mb": round((commit_cycles * chunk_bytes) / (1024 * 1024), 2),
    }


@dataclass
class ResidencyStats:
    budget_mib: int
    peak_used_mib: int
    total_requests: int
    cache_hits: int
    evictions: int
    oom_events: int


class LruVramResidencyManager:
    """Bounded LRU VRAM residency simulator demonstrating OOM elimination on 8 GB GPUs."""

    def __init__(self, physical_vram_mib: int, safety_ratio: float = 0.85) -> None:
        self.budget_mib = int(physical_vram_mib * safety_ratio)
        self.used_mib = 0
        self.peak_used_mib = 0
        self.items: OrderedDict[int, int] = OrderedDict()
        self.total_requests = 0
        self.cache_hits = 0
        self.evictions = 0
        self.oom_events = 0

    def access(self, asset_id: int, size_mib: int) -> bool:
        self.total_requests += 1
        if asset_id in self.items:
            self.items.move_to_end(asset_id)
            self.cache_hits += 1
            return True
        if size_mib > self.budget_mib:
            self.oom_events += 1
            return False
        while self.used_mib + size_mib > self.budget_mib and self.items:
            _, evicted_sz = self.items.popitem(last=False)
            self.used_mib -= evicted_sz
            self.evictions += 1
        self.items[asset_id] = size_mib
        self.used_mib += size_mib
        if self.used_mib > self.peak_used_mib:
            self.peak_used_mib = self.used_mib
        return True

    def stats(self) -> ResidencyStats:
        return ResidencyStats(
            budget_mib=self.budget_mib,
            peak_used_mib=self.peak_used_mib,
            total_requests=self.total_requests,
            cache_hits=self.cache_hits,
            evictions=self.evictions,
            oom_events=self.oom_events,
        )


def benchmark_8gb_residency_policy(physical_vram_mib: int = 8151) -> dict[str, Any]:
    """Compare unbounded allocation vs 85%-capped LRU residency across 1,500 hot+streaming requests."""
    # Workload: 120 hot assets (~2.8 GiB, 80% accesses) + 480 world-streaming chunks (~11.5 GiB, 20% accesses)
    seq = [((i * 17) % 120) if (i % 5 != 0) else (120 + (((i // 5) * 37) % 480)) for i in range(1500)]
    sizes = [16 + ((aid * 7) % 17) for aid in range(600)]

    # Naive unbounded (no eviction)
    naive_seen: dict[int, int] = {}
    naive_used = 0
    naive_oom_at_step: int | None = None
    for step, aid in enumerate(seq):
        if aid not in naive_seen:
            sz = sizes[aid]
            naive_seen[aid] = sz
            naive_used += sz
            if naive_used > physical_vram_mib and naive_oom_at_step is None:
                naive_oom_at_step = step

    # Bounded LRU Manager
    mgr = LruVramResidencyManager(physical_vram_mib=physical_vram_mib, safety_ratio=0.85)
    for aid in seq:
        mgr.access(aid, sizes[aid])
    st = mgr.stats()

    return {
        "physical_vram_mib": physical_vram_mib,
        "naive_final_used_mib": naive_used,
        "naive_oom_step": naive_oom_at_step,
        "lru_budget_mib": st.budget_mib,
        "lru_peak_used_mib": st.peak_used_mib,
        "lru_evictions": st.evictions,
        "lru_cache_hits": st.cache_hits,
        "lru_oom_events": st.oom_events,
    }
