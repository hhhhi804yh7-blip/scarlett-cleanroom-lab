import sys
import unittest

from scarlett_lab.xmem_uma import (
    LruVramResidencyManager,
    benchmark_8gb_residency_policy,
    benchmark_virtual_uma_placeholders,
    query_system_ram_status,
)


class TestXmemUma(unittest.TestCase):
    @unittest.skipIf(sys.platform != "win32", "Windows GlobalMemoryStatusEx API")
    def test_system_ram_query(self) -> None:
        st = query_system_ram_status()
        self.assertGreater(st["total_phys_bytes"], 1024**3)
        self.assertGreater(st["avail_phys_bytes"], 0)

    @unittest.skipIf(sys.platform != "win32", "Windows VirtualAlloc2 API")
    def test_windows_virtual_alloc2_placeholders(self) -> None:
        res = benchmark_virtual_uma_placeholders(reserve_mb=64, chunk_kb=256, commit_cycles=64)
        self.assertEqual(res["cycles"], 64)
        self.assertEqual(res["effective_committed_mb"], 16.0)
        self.assertGreater(res["uma_split_commit_ms"], 0.0)

    def test_8gb_lru_residency_prevents_oom(self) -> None:
        mgr = LruVramResidencyManager(physical_vram_mib=8151, safety_ratio=0.85)
        for idx in range(500):
            ok = mgr.access(idx, 32)
            self.assertTrue(ok)
        st = mgr.stats()
        self.assertEqual(st.oom_events, 0)
        self.assertLessEqual(st.peak_used_mib, st.budget_mib)

        cmp_res = benchmark_8gb_residency_policy(8151)
        self.assertIsNotNone(cmp_res["naive_oom_step"])
        self.assertEqual(cmp_res["lru_oom_events"], 0)


if __name__ == "__main__":
    unittest.main()
