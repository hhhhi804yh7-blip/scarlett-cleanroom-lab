# Contributing Safely &amp; Effectively to PC Port Repositories

> [!IMPORTANT]
> **Never auto-spam Pull Requests or Issues across third-party repositories.**  
> Every port repository has its own language (`Rust`, `C++20`, `Python`), build tooling, coordination thread, and clean-room rules. High-signal, repo-specific contributions get merged; mass-posted generic patches get closed or flagged.

---

## 1. Landscape of Active Clean-Room &amp; Port Repositories

| Repository | Stack | Issues Open | Best High-Value Contribution Path |
| :--- | :--- | :---: | :--- |
| **`ProjectLeonida/mandy`** | Rust (`d3d12/`), C++20 (`runtime/`), Python | Open | Submit missing `gpu-test-results/` records via `runtime-windows` CI artifacts (claim in the active coordination issue first) or clean `python -I` stdlib fixes. |
| **`readmet3xt-lab/foxhound`** | Rust Workspace (`crates/victory-gpu`, `victory-hle`, `victory-shader`) | Open | Targeted memory/residency findings or tested Rust PRs (`cargo test`) addressing `8 GB` VRAM OOM and `ReBAR`-off staging bottlenecks. |
| **`lobomfz/VIctory-xmem`** | Rust Workspace (`victory-*` crates) | Open | `VkPipelineCache` / `victory-shader` or `xmem` Linux/Windows memory benchmarks with reproducible telemetry. |
| **`Ahmet-Dedeler/awesome-gta6-reverse-engineering`** | Curated Index (`README.md`) | Open | Submit verified, public, clean-room developer tools and specs following `CONTRIBUTING.md`. |
| **`ReTerryDavis/ReVIctory`** | Rust | Disabled | Issues are disabled; coordinate externally or submit targeted, locally compiled Rust PRs. |

---

## 2. Clean-Room Reference Patch Patterns

> **Note:** The Rust snippet below is an uncompiled architectural reference pattern intended to be adapted to the target workspace's `victory-gpu` / `victory-hle` types and validated with `cargo test` inside that repository. All Python modules and tests in `scarlett-cleanroom-lab` are locally executed and CI-verified.

### Reference Pattern: `85%` LRU VRAM Residency Gate (`victory-gpu` / `victory-hle`)
```rust
/// Clean-room bounded residency gate for 8 GB VRAM cards and 214 MiB BAR hosts.
pub struct VramBudgetGate {
    pub hard_cap_bytes: u64,   // e.g. 85% of VK_EXT_memory_budget / DXGI Budget
    pub bar_staging_cap: u64,  // e.g. 64 MiB ring buffer when ReBAR == false
    pub current_bytes: u64,
}

impl VramBudgetGate {
    pub fn reserve_or_evict(
        &mut self,
        needed: u64,
        mut evict_oldest: impl FnMut() -> Option<u64>,
    ) -> bool {
        while self.current_bytes.saturating_add(needed) > self.hard_cap_bytes {
            match evict_oldest() {
                Some(freed) => self.current_bytes = self.current_bytes.saturating_sub(freed),
                None => return false,
            }
        }
        self.current_bytes += needed;
        true
    }
}
```

### Reference Checklist Before Opening Any PR
1. Verify zero game assets, keys, or retail disassembly appear in your diff.
2. Match the target repository's line endings (`LF`), formatting (`rustfmt` / `python -I`), and issue-claiming protocol.
3. Run the repository's own test suite (`cargo test`, `ctest`, or `python -I scripts/smoke.py`) and attach exact unmodified test counts, GPU model, driver version, and OS build.
4. Disclose AI assistance honestly (listing exact model names and verification steps).
