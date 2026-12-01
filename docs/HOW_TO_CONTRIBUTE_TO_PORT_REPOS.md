# كيف تساعد البورتات وتنشر إضافاتك في مستودعاتهم بشكل صحيح واحترافي

> [!IMPORTANT]
> **قاعدة ذهبية:** لا تقم أبداً بنشر Pull Requests أو Issues عشوائية مكررة عبر عدة مستودعات بواسطة سكربت تلقائي! ذلك يُصنّف كـ **Spam** ويؤدي لإغلاق مساهماتك أو تعليق حسابك على GitHub. كل مستودع له لغة برمجة وبنية ملفات وقواعد مساهمة خاصة به.

---

## 1. خريطة المستودعات النشطة وقنوات النشر الصحيحة (بحسب الفحص الفعلي)

| المستودع | اللغة والبنية | حالة الـ Issues | كيف تشارك فيه بشكل مباشر ومقبول؟ |
| :--- | :--- | :---: | :--- |
| **`ProjectLeonida/mandy`** | Python + C++ (`runtime/`) + Rust (`d3d12/`) | **مفتوحة (`259`)** | يرحّب بملفات نتائج الـ GPU في `gpu-test-results/` (**كرت `RTX 5050` غير موجود عندهم حتى الآن!**)، وبمساهمات `python -I` النظيفة بعد حجز المهمة في `Coordinating who works on what`. |
| **`readmet3xt-lab/foxhound`** | Rust Workspace (`crates/victory-gpu`, `victory-hle`, `victory-shader`, `launcher/`) | **مفتوحة (`281`)** | تقديم Issue تقني موثق بالأرقام لأزمة نفاد VRAM/RAM أو PR لـ `victory-gpu` / `victory-hle` مبني بـ `cargo test`. |
| **`lobomfz/VIctory-xmem`** | Rust Workspace (`crates/victory-gpu`, `victory-hle`, `victory-shader`, ...) | **مفتوحة (`73`)** | فتح Issue تقني أو PR لموديول `victory-shader` / `victory-gpu` (مثل تحسين `VkPipelineCache` أو كاش الشيدرات). |
| **`eikkapine/victory-amd`** | Rust | **مفتوحة (`73`)** | تقارير تتبع الأشعة والكراشات أو تحسينات `victory-gpu`. |
| **`ReTerryDavis/ReVIctory`** | Rust | **مغلقة (`issues=False`)** | لا يمكن فتح Issues فيه حالياً؛ أي مساهمة فيه تكون عبر PR مركز بعد اختبار Rust محلياً أو عبر المجتمع في Fluxer. |

---

## 2. فرصتك المباشرة الأسرع: إضافة سجل `RTX 5050` في `ProjectLeonida/mandy` (بدون GTA VI!)

بحسب [`ProjectLeonida/mandy/docs/testing.md`](https://github.com/ProjectLeonida/mandy/blob/main/docs/testing.md) و[`CONTRIBUTING.md`](https://github.com/ProjectLeonida/mandy/blob/main/CONTRIBUTING.md):
- قائمة `gpu-test-results/` تحتوي `RTX5060Laptop`, `RTX5070`, `RTX5080`, `RTX5090` ولا تحتوي **`RTX5050`**!
- يختبر `mandy` شيدرات RDNA2 صغيرة مكتوبة يدوياً (`runtime/test/shaders`) — **لا تحتاج تحميل GTA VI أبداً**، ويمكنك استخدام **نسخة الـ CI الجاهزة (`Without a compiler: a CI-built runtime`)** من Actions دون الحاجة لتثبيت Visual Studio!

### الخطوات العملية للنشر في `mandy`:
1. شغّل أداة الفحص الجديدة المرفقة في هذا المستودع (`python -I tools/port_preflight.py`) للحصول على بطاقة عتاد جهازك (`GPU`, `Driver`, `Vulkan`, `Subgroup 32..32`, `BAR 214 MiB`).
2. اعمل Fork لمستودع `ProjectLeonida/mandy` وحمّل آخر Build Artifact لنظام Windows من تبويب Actions في `mandy` (أو ابنِه محلياً بـ VS 2022 + Vulkan SDK).
3. نفّذ الاختبارين المطلوبين (Native و `LEONIDA_W64_EMULATE=1`) وأضف النتيجة في ملف `gpu-test-results/RTX5050-Windows.txt` ثم افتح **Pull Request نظيف** من فرع منفصل (وليس `main`).

---

## 3. حزمة أنماط الإصلاح المباشرة للمطورين (`Reference Patch Patterns`)

> **تنبيه دقة:** الأنماط التالية هي قوالب هندسية نظيفة مستخلصة من أبحاث وقياسات `scarlett-cleanroom-lab` لإدماجها داخل كود Rust (`victory-gpu` / `victory-hle`) أو C++ (`runtime/`) الخاص بكل مستودع بعد ربطها بأنواع وهياكل المستودع وبنائها بـ `cargo test` / `ctest`. (لم تُجمّع هذه القوالب باللغة الأصلية هنا لعدم وجود مترجم Rust/C++ على جهاز القياس، بينما أداة `tools/port_preflight.py` والاختبارات الـ 12 في `tests/` مبنية ومختبرة فعلياً).

### أ) سقف الذاكرة الذكي `85% LRU Residency Gate` (لـ `foxhound/crates/victory-gpu`)
لحل مشكلة انهيار كروت `8 GB` (`60%–100% OOM`) وقيود `214 MiB BAR`:
```rust
// Clean-room reference pattern for victory-gpu / victory-hle
pub struct VramBudgetGate {
    pub hard_cap_bytes: u64,   // e.g. 85% of VK_EXT_memory_budget / DXGI Budget
    pub bar_staging_cap: u64,  // e.g. 64 MiB ring buffer when ReBAR == false (214 MiB BAR)
    pub current_bytes: u64,
}

impl VramBudgetGate {
    pub fn can_allocate_or_evict(&mut self, needed: u64, mut evict_oldest: impl FnMut() -> Option<u64>) -> bool {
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

### ب) خفض `Wave64 -> Wave32` وحفظ `VkPipelineCache` (لـ `victory-shader` / `victory-pipeline`)
استناداً إلى القياس الحي على `RTX 5050` (`21.74 ms` cold مقابل `0.0139 ms` warm):
1. تسلسُل وحفظ `vkGetPipelineCacheData` على القرص مرتبطاً بـ `pipelineCacheUUID` وإصدار المترجم.
2. فحص `minSubgroupSize == 32 && maxSubgroupSize == 32` عند الإقلاع لتفعيل مسار تقسيم أقنعة الـ 64-بت تلقائياً.

---

## 4. قوالب جاهزة للمشاركة في الـ Issues / Discussions (انسخ وعدّل حسب الاختبار)

### قالب موثق لمستودع `readmet3xt-lab/foxhound` أو `lobomfz/VIctory-xmem`:
> **Title:** `[Telemetry & Proposal] 8GB VRAM / 214 MiB ReBAR-off constraints + VkPipelineCache stutter measurements (RTX 5050)`
>
> Hi maintainers,
> While profiling clean-room Vulkan 1.4 constraints on an 8 GB NVIDIA card (`RTX 5050`, Driver `617.42`, `Ryzen 5 3600X`, `16 GB RAM`), we observed two concrete bottlenecks directly relevant to `victory-gpu` / `victory-hle`:
> 1. **Capped BAR without ReBAR:** `HOST_VISIBLE | DEVICE_LOCAL` heap is only `214.0 MiB` (`7.73 GiB` total VRAM), so unpooled staging or unbounded allocation hits OOM quickly on 8 GB cards. Using a `VirtualAlloc2` (`MEM_RESERVE_PLACEHOLDER`) arena + an 85% LRU residency cap (`6,928 MiB`) eliminated OOM across a `14.4 GiB` streaming stress workload (`1,104` hits, `109` evictions, `0` OOM).
> 2. **Pipeline Cache & Subgroup Width:** Cold `vkCreateComputePipelines` on a minimal `744 B` SPIR-V module measured `21.74 ms` on first driver compile (`3.19 ms` driver-cached) vs `0.0139 ms` with `VkPipelineCache`, and subgroup width is strictly `32..32`.
>
> We published a zero-dependency stdlib preflight probe (`tools/port_preflight.py`) and reproducible benchmarks at `https://github.com/hhhhi804yh7-blip/scarlett-cleanroom-lab` (clean-room, no game assets). Happy to help test `victory-gpu` / `victory-hle` PRs on this 8 GB `RTX 5050` + `16 GB RAM` setup!

---

## 5. أداة المساعدة الجاهزة للمشاركة (`tools/port_preflight.py`)
يمكن لأي مطور أو مختبر تشغيل هذا الملف المفرد (`python -I tools/port_preflight.py`) بدون تثبيت أي حزم خارجية للحصول فوراً على بطاقة تشخيص كاملة للعتاد والتحذيرات، كما يتبع قواعد الـ stdlib والـ `-I` الصارمة المعتمدة في `ProjectLeonida/mandy`.
