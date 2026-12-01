# المخطط الهندسي الشامل لتشغيل بورت GTA VI على PC بسرعة 60 FPS ثابتة بدون تقطيع

> [!IMPORTANT]
> **التمييز المنهجي في هذا المستند:**
> تستند أرقام خط الأساس وتشخيص المشاكل أدناه إلى البيانات المرصودة من موقع **PortWatch VI** ومختبر **PortWatch Lab** (تحديث ديسمبر 2026)، بينما تمثّل التصاميم والميزانيات والتقنيات الهندسية الواردة في الأقسام التالية **المعمارية المقترحة وخارطة التنفيذ (Proposed Target Architecture)** لتحويل البورت من حالته الحالية (`2–21 FPS`) إلى أداء مستقر يبلغ **60 FPS ثابتة (`≤ 16.67 ms` للإطار)** بدون تقطيع.

---

## 1. الملخص التنفيذي وميزانية الـ 60 FPS الصارمة

### 1.1 خط الأساس الحالي (لماذا تفشل البورتات الحالية؟)
بحسب قياسات `portwatch-vi.xyz` لنسخة Xbox Series المسربة (`v1.0.2.1`، بحجم `~209 GB` وتحتوي `~26,500–26,698` برنامج شيدر RDNA2) على دقة `1440p → 4K` بدون Frame Generation:
- أفضل بورت مفتوح حالياً (**`VIctory-xmem`**) يحقق وسيط **`20.5–21 FPS`** (~`48 ms` للإطار) على Linux/AMD.
- بورتات Windows/NVIDIA مثل **`mandy`** تتوقف عند **`~21 FPS`** حتى على **`RTX 5090`** (مقابل `20.7 FPS` على `RTX 5080`)، ما يثبت وجود **اختناق معالج ومزامنة وشيدرات (`CPU/Sync/Translator Bottleneck`)** وليس ضعفاً في كرت الشاشة.
- في `ReVIctory` و`SlaktarnVI` ينهار أداء كروت NVIDIA إلى **`2–3.2 FPS`** مقابل `17.2–22.6 FPS` على AMD بسبب عدم توافق ترجمة شيدرات RDNA2.
- تضخم الذاكرة يسبّب نفاد VRAM بنسبة **`56%–100%`** على كروت `8 GB` واستهلاك RAM يصل إلى **`25–53+ GB`** (كما في `foxhound` و`Whiplash-AMD`).

### 1.2 ميزانية الإطار الهندسية المستهدفة (`16.67 ms` لـ 60 FPS)
لتحقيق **60.0 FPS ثابتة** (مع `1% Low ≥ 57 FPS` و**صفر Shader Stutter**) على جهاز الفئة المرجعية (`RTX 4070 / RX 7800 XT` + `Ryzen 7 7700X` + `16–32 GB RAM` + `NVMe SSD`)، تُقسّم ميزانية الإطار البالغة **16.67 ms** وفق الجدول التالي:

| المرحلة | الميزانية القصوى | الأهداف الهندسية المطلوبة |
| :--- | :---: | :--- |
| **محاكاة CPU والمنطق + تسجيل الأوامر (`Parallel Command Recording`)** | **`≤ 5.0 ms`** | فصل التوقيت، تحويل أقفال `kernelx` إلى Lock-Free، وتوليد قوائم الأوامر على أنوية متعددة. |
| **هندسة المشهد والـ Culling وGBuffer (`GPU Geometry`)** | **`≤ 3.5 ms`** | Bindless Descriptors، تمرير `ExecuteIndirect` مباشر، وإلغاء حواجز الذاكرة الزائدة. |
| **الإضاءة وتتبع الأشعة (`RTGI / Reflections / Shadows`)** | **`≤ 4.2 ms`** | Caching ثنائي المستوى للـ BVH، تقنية Ray Query / SER، وتقليص الأشعة مع Denosing زمني. |
| **المعالجة اللاحقة والترقية والعرض (`Post + Upscale + Present`)** | **`≤ 2.3 ms`** | DLSS / FSR 3.1 / XeSS / TSR بدقة داخلية مرنة + Reflex / Anti-Lag 2. |
| **هامش الأمان للتقلبات (`Frame-Time Headroom`)** | **`1.67 ms`** | لمنع أي تجاوز لحد الـ `16.67 ms` وضمان استقرار Frame Pacing. |
| **المجموع المستهدف** | **`16.67 ms`** | **60.0 FPS ثابتة (`0` تقطيع شيدرات، `0` كراش OOM)** |

### 1.3 توزيع ميزانية التطوير (`1,000,000 USD` لمدة 6–9 أشهر)

| الفريق / المسار | الحصة المالية | نطاق المسؤولية الحرجة |
| :--- | :---: | :--- |
| **فريق مترجم الشيدرات (`RDNA2 → SPIR-V / DXIL`)** | `280,000 USD` | بناء IR Lifter بدقة البت، محوّل Wave32/64، ومخزن PSO الاستباقي (AOT). |
| **فريق طبقة الرسوميات (`D3D12.X → D3D12 / Vulkan`)** | `240,000 USD` | Fast-path pass-through، Bindless، Async Compute، وBVH/RTGI Optimization. |
| **فريق الذاكرة والبث (`xmem / Virtual UMA / BCPack`)** | `200,000 USD` | Virtual UMA، استغلال ReBAR، LRU Residency، وفك ضغط `BCPack` على GPU. |
| **فريق النظام والتوقيت (`HLE / Static Recomp / Pacing`)** | `160,000 USD` | `kernelx`/`xgameruntime` Lock-Free، وفصل محاكاة 30Hz عن عرض 60 FPS. |
| **الامتثال النظيف والقياس الآلي (`Clean-Room & QA Lab`)** | `120,000 USD` | عزل Clean-Room لحماية المشروع من DMCA + مصفوفة اختبارات على 15 جهازاً. |

---

## 2. المعمارية الشاملة للبورت (`Target Runtime Architecture`)

```mermaid
flowchart TD
    A["Retail / User-Provided Files (RPF9 + BCPack + Shaders)"] --> B["Clean-Room Loader / Static Recompiler"]
    B --> C["Lock-Free HLE Runtime (kernelx, xgameruntime, Timing)"]
    B --> D["Virtual UMA & xmem Manager (ReBAR + LRU Budget)"]
    A --> E["Async I/O (DirectStorage / io_uring) + GPU BCPack Compute"]
    E --> D
    B --> F["AOT RDNA2 Shader Lifter (ISA -> SSA IR -> DXIL / SPIR-V)"]
    F --> G["Pre-Compiled PSO & GPL Cache (0 Runtime Stutter)"]
    C --> H["D3D12.X Fast-Path Layer (28 Shared IDs + Bindless)"]
    G --> H
    D --> H
    H --> I["Async Compute Queue (BVH Update, RTGI Denoise, BCPack)"]
    H --> J["Graphics Queue (Multi-Threaded Command Lists)"]
    I --> K["Decoupled 60 FPS Interpolated Present + Reflex / Anti-Lag 2"]
    J --> K
```

---

## 3. الركيزة الأولى: محرك الذاكرة الموحدة الافتراضية (`xmem & Virtual UMA`)

> [!WARNING]
> تضخم الذاكرة ونفاد `VRAM/RAM` هما السبب المباشر لانهيار الفريمات على كروت `8 GB` و`12 GB` (حيث وصلت نسبة الـ OOM في بعض البورتات إلى `60%–100%`) واستهلاك `>53 GB RAM` في `foxhound`.

### 3.1 محاكاة الذاكرة الموحدة بدون نسخ مزدوج (Zero-Copy Virtual UMA)
- **تخصيص العناوين الافتراضية المتطابق مع الكونسول:**
  - على Windows: استخدام `VirtualAlloc2` مع `MEM_RESERVE_PLACEHOLDER` لدعم صفحات `64 KB` و`2 MB` (`Large Pages`) بنفس خريطة عناوين Xbox `xmem` (`XMemAlloc` / `XMemAllocAttributes`).
  - على Linux: استخدام `memfd_create` + `userfaultfd` (أو mapping مباشر) لتجنب تكاليف التحويل عبر Wine/Proton في مسارات الذاكرة الساخنة.
- **استغلال Resizable BAR (`ReBAR`) / SAM:**
  - تفعيل `D3D12_HEAP_TYPE_GPU_UPLOAD` (في D3D12 Agility SDK) و`VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | HOST_VISIBLE_BIT` (في Vulkan) للبيانات المتبادلة باستمرار (Constant Buffers، Dynamic Vertices، Ray Tracing TLAS)، مما يلغي عمليات الـ Staging Copy المتكررة عبر ناقل PCIe.

### 3.2 إدارة ميزانية الـ VRAM ومنع الـ Thrashing (`Smart Residency Manager`)
- استعلام حي لمساحة الذاكرة المتاحة عبر `IDXGIAdapter3::QueryVideoMemoryInfo` أو `VK_EXT_memory_budget` في كل إطار.
- فرض حد أمان صارم (`Safety Ceiling`) بنسبة **85%** من الـ VRAM الفيزيائية (مثلاً `6.8 GB` لكروت `8 GB`، و`10.2 GB` لكروت `12 GB`).
- **تطبيق `Eviction` ذكي ومبكر:**
  - تتبّع آخر إطار استُخدم فيه كل Resource عبر Timestamp رقمي (`FrameFenceValue`).
  - تفريغ Mipmaps عالية الدقة (`Mip 0/1`) أو موارد المناطق البعيدة باستخدام `ID3D12Device::Evict` / `MakeResident` بشكل لا تزامني **قبل** أن يضطر تعريف الكرت لنقل الصفحات تلقائياً لـ System RAM (الذي يدمّر الأداء).
- **Resource Heap Aliasing:** إعادة استخدام نفس الـ `ID3D12Heap` عبر `CreatePlacedResource` لـ Render Targets المؤقتة التي لا تتقاطع زمنياً داخل الإطار (`Transient Frame Graph`)، ما يوفّر **`30%–45%`** من استهلاك VRAM الرسومي.

### 3.3 حل تسرب الذاكرة (`Memory Leak Elimination`)
- تزويد `xmem` و`d3d12_xs` بـ **Generational Handle Tracker** يربط كل تخصيص بـ `Fence Value`؛ وبمجرد انتهاء الـ GPU من الإطار تُحرر الموارد المؤقتة (Command Allocators، Staging Buffers، Scratch Buffers لـ BVH) تلقائياً في **Ring-Buffer Allocator** ثابت الحجم لمنع استنزاف `53 GB RAM`.

---

## 4. الركيزة الثانية: مترجم شيدرات RDNA2 احترافي (`AOT Shader Lifter`)

> [!CAUTION]
> الترجمة الحرفية لشيدرات RDNA2 وقت التشغيل هي السبب الرئيسي في انهيار كروت NVIDIA إلى `2 FPS` في `ReVIctory` و`3.2 FPS` في `SlaktarnVI` وفي التقطعات القوية.

### 4.1 مسار الرفع متعدّد المراحل (`RDNA2 ISA → SSA IR → DXIL / SPIR-V`)
بما أن اللعبة تحتوي عدداً محدوداً ومعروفاً من الشيدرات (`~26,500–26,698` برنامج)، يجب التعامل معها **كمُصرّف تحسين حقيقي (Optimizing Compiler)** لا كمجرّد مترجم تعليمة-بتعليمة:

1. **التحليل البنيوي وإعادة بناء الـ Control Flow (`CFG Structurization`):**
   - فك تشفير تعليمات RDNA2 (`SALU`, `VALU`, `SMEM`, `VMEM`, `IMAGE`, `EXP`, `GDS`) وبناء رسم تدفق تحكم منظم (`Structured SSA IR`).
2. **حذف حواجز الانتظار الكونسولية (`s_waitcnt` & Barrier Pruning):**
   - الكود المترجم لـ RDNA2 يمتلئ بتعليمات `s_waitcnt` و`s_barrier` الدقيقة؛ تمريرها حرفياً يدمر توازي المعالجات الرسومية الحديثة. يقوم الـ Lifter بتحليل اعتمادية البيانات الحقيقية وتحويلها إلى حواجز ذاكرة قياسية فقط عند الضرورة.
3. **تكييف عرض الموجات (`Wave64 → Wave32 / Adaptive Subgroup Lowering`):** *(أهم إصلاح لكروت NVIDIA!)*
   - كروت AMD قد تشغّل الشيدر بـ `Wave64` أو `Wave32`، بينما تعمل كروت NVIDIA دائماً بـ **Warp 32**.
   - أي شيدر يعتمد على `EXEC mask` لـ 64 خيطاً أو دوال مثل `v_mbcnt` / `ds_swizzle` / `dpp` ينكسر أو يتضاعف تنفيذه على NVIDIA إذا تُرجم ببطء.
   - **الحل:** تقسيم العمليات المعتمدة على 64 بت قناع (`64-bit ballot`) إلى زوج عمليات أو توليد مسارين (`Wave32 Native Path` لكروت NVIDIA/RDNA3+ و`Wave64 Path` عند الحاجة) مع إعادة كتابة عمليات الـ Shuffle لـ `WaveReadLaneAt` / `subgroupShuffle` القياسية.
4. **تقليل ضغط السجلات (`Register Pressure & Rematerialization`):**
   - الشيدرات المرفوعة تعاني من تضخم المتغيرات المؤقتة، ما يدفع تعريف الكرت إلى **Register Spilling** في الذاكرة المحلية البطيئة. نطبّق تمريرات `Dead Code Elimination` و`Copy Propagation` و`Scalarization` عبر LLVM/DXC/SPIRV-Opt قبل تسليم الشيدر للتعريف.

### 4.2 القضاء التام على Shader Stutter (`100% Pre-Compiled PSO Cache`)
- **التجميع المسبق عند أول تشغيل (AOT Shader Compilation Pool):**
  - استخراج فهرس الشيدرات وتجميع جميع الـ **~26,500 شيدر** والـ Pipelines الشائعة على جميع أنوية المعالج عند شاشة الإقلاع الأولى مع شريط تقدم واضح، وحفظها في **Binary Cache** محلي (مشابه لـ `Fossilize` في Vulkan و`ID3D12PipelineLibrary` في D3D12) مرتبط بنسخة تعريف الكرت.
- **استخدام Graphics Pipeline Library (`VK_EXT_graphics_pipeline_library`) / D3D12 State Objects:**
  - فصل تجميع Vertex Input وFragment/Rasterizer state بحيث إذا ظهر تركيب نادر أثناء اللعب، يتم ربطه في أقل من **`< 0.1 ms`** على خيط خلفي مع الحفاظ على استمرارية الـ `60 FPS` دون أي تجمّد.

---

## 5. الركيزة الثالثة: طبقة `D3D12.X` عالية السرعة (`Fast-Path Graphics`)

> [!TIP]
> كشف مشروع `SCARAB` أن `d3d12_xs` يشترك في **28 Interface ID** مطابقة لـ `D3D12` على PC؛ استغلال هذا التطابق يلغي الحاجة لتغليف كل استدعاء دالة.

### 5.1 استبدال الأغلفة البطيئة بـ Zero-Overhead Pass-Through
- **تجاوز الـ Wrapper (`VTable Direct Dispatch`):** تمرير الواجهات الـ 28 المشتركة مباشرة إلى `ID3D12Device` / `ID3D12GraphicsCommandList` الأصلي بدون تخصيص أغلفة C++ أو Mutexes في كل `DrawIndexedInstanced`.
- **تغليف امتدادات `_xs` فقط:** حصر المنطق المترجم في الميزات الخاصة بـ Xbox مثل:
  - `Direct Memory Placement` / `Tile Modes` (`XBOX_TILE_MODE` → تحويل الترتيب إلى Linear/Standard Swizzle مرة واحدة عند التحميل أو عبر Compute Shader).
  - `Fast Command Allocator Reset` وإدارة `ExecuteIndirect` للـ GPU-Driven Rendering.

### 5.2 معمارية `Bindless` وحزم الحواجز (`Barrier Batching`)
- **Bindless Descriptor Model (`Shader Model 6.6 Dynamic Resources` / `VK_EXT_descriptor_buffer`):**
  - إزالة عنق الزجاجة الناتج عن تبديل `Descriptor Tables` و`Root Signatures` آلاف المرات في الإطار، عبر وضع جميع القوام والمصفوفات في Heap عملاق واحد وتمرير الفهارس (Indices) مباشرة في Root Constants.
- **دمج الحواجز (`Smart Resource Barrier Batcher`):**
  - البورتات غير المحسّنة ترسل عشرات الحواجز المتفرقة (`ResourceBarrier`) في كل Pass، ما يفرض إيقاف خط الأنابيب (`Pipeline Bubble`). نقوم بتجميع الحواجز وإصدارها كحزمة واحدة فقط عند تغيّر الحالة الفعلي، والانتقال لـ **Enhanced Barriers** في D3D12 لتفادي التحويلات المعممة المكلفة.

### 5.3 منع تعليق الكرت ومراقب الـ GPU (`TDR & GPU Watchdog Protection`)
- تقارير `Leonida` و`XCL` و`PercyScarlett` أشارت إلى توقف الكرت (`GPU Hang`) وتدخّل الـ Watchdog خلال دقائق.
- **الحل:**
  - مزامنة دقيقة بين القوائم (`Graphics`, `Async Compute`, `Copy`) باستخدام `Timeline Semaphores` / `ID3D12Fence` ومنع قراءة موارد غير مكتملة (`Use-After-Free` أو `Uninitialized Resource`).
  - تقسيم المهام الحسابية الثقيلة (مثل التجميع أو فك الضغط أو بناء BVH) إلى دفعات زمنية لا تتجاوز **`2 ms`** للدفعة حتى لا يتجاوز أي Command List حد الـ TDR (`2 ثانية` في Windows) ولا يشتبه الـ Watchdog بتوقف الكرت.

---

## 6. الركيزة الرابعة: بث الأصول وفك ضغط `BCPack` على الـ GPU

ضعف تحميل القوام الكامل (`14%–47%` فقط في أغلب البورتات) والتقطيع أثناء القيادة السريعة ينتجان عن فك ضغط أرشيفات `RPF9` وقوام `.ttpf` المضغوطة بـ **`BCPack`** على المعالج (CPU).

- **محرك `DirectStorage` / `io_uring` المتوازي:**
  - قراءة حزم `RPF9` بشكل لا تزامني مباشرة من SSD إلى ذاكرة التحميل باستخدام طوابير غير حاجزة (`Lock-Free Ring Queues`).
- **مفكك `BCPack` الكامل (`BC1` إلى `BC7`) عبر Async Compute:**
  - بناءً على أبحاث أدوات مثل `bcpack-rs`، تنفيذ خوارزمية فك ضغط `BCPack` بالكامل داخل **Compute Shaders** على صف الـ `Async Compute` بالتوازي مع رسم الإطار، بحيث تُكتب القوام النهائية مباشرة إلى الـ VRAM دون إشغال المعالج المركزي إطلاقاً.
- **Sampler Feedback Streaming:**
  - استخدام بيانات `Sampler Feedback` (أو حساب أولوية الـ Mipmap بالمسافة والسرعة) لرفع جودة قوام الطرق والسيارات والوجوه فوراً ومنع ظهور القوام الضبابية.

---

## 7. الركيزة الخامسة: هندسة تتبع الأشعة والرسوميات للوصول لـ 60 FPS

### 7.1 تحويل تتبع الأشعة (`RTGI / Reflections`) من قاتل للفريمات إلى مسار عملي
لماذا هوت الفريمات مع `RT on` وارتفعت الكراشات في `Eikkapine` (`7.34/ساعة`) و`mandy` (`5.5 FPS`)؟
1. **Two-Level BVH Caching:** الإبقاء على مصفوفات **BLAS** للأبنية والتضاريس الساكنة مخزنة في VRAM دون إعادة بنائها في كل إطار، وتحديث **TLAS** للأجسام المتحركة فقط باستخدام `Async Compute`.
2. **Inline Raytracing (`Ray Query`) + Shader Execution Reordering (`SER`):**
   - استبدال `TraceRay` التقليدية المكلفة في الإضاءة غير المباشرة بـ `RayQuery` حيثما أمكن، وتفعيل **SER** على كروت RTX 40/50 لترتيب الأشعة المتباعدة وتقليل التفرع العشوائي (`Warp Divergence`).
3. **Half/Quarter-Res Tracing + ReSTIR GI / NRD Denoising:**
   - تتبع الأشعة بدقة نصفية أو ربعية (`Checkerboard / Quarter-Res`) مع تجميع زمني عبر **ReSTIR GI** ومرشح تنعيم سريع (**NRD / ReLAX**)، مما يحافظ على الإضاءة الواقعية لنسخة الكونسول بأقل من نصف زمن المعالجة.

### 7.2 مسار الإضاءة البديل (`High-Fidelity RT-Off Fallback`)
- إذا اختار المستخدم تعطيل RT (على الكروت المتوسطة أو الضعيفة)، يتم تفعيل مسار بديل متكامل (`Screen-Space GI + Pre-baked Light Probes + SSR للماء والانعكاسات`) ليمنع تماماً ظهور أوراق الشجر البنفسجية أو الظلال السوداء أو غياب الماء كما في بعض البورتات الحالية.

### 7.3 إصلاح عيوب العرض والترقية القياسية
- **إصلاح مدخلات المضلعات (Vertex & Skinning Fix):** تصحيح تنسيق متجهات الحركة (`Motion Vectors`) ومصفوفات العظام (`Bone Matrices`) لمنع تمطّط أو تخلّف أجزاء السيارات المتحركة.
- **إلغاء الاعتماد على دقة سطح المكتب:** تنفيذ **Swapchain & Internal Render Resolution Scaling** مستقل كلياً بحيث يعمل العرض على `1080p` أو `1440p` أو `4K` بدون الحاجة لحيل `DSR/VSR` أو `gamescope`.
- **حزمة الترقية المتكاملة:** دمج `DLSS 3.7+ Super Resolution` و`FSR 3.1` و`XeSS` للوصول لـ **60 FPS حقيقية**، مع دعم **NVIDIA Reflex / AMD Anti-Lag 2**، وتوفير `Frame Generation` كخيار إضافي منفصل (معطّل افتراضياً في أوضاع القياس القياسية مثل PortWatch Lab).

---

## 8. الركيزة السادسة: فصل المحاكاة (`Decoupled 60 FPS`) ومحاكاة النظام

- **فك ارتباط المنطق والتوقيت (`Time-Step Decoupling`):**
  - نسخة الكونسول مضبوطة حول ميزانية **30 FPS (`33.33 ms`)**. زيادة الفريمات قد تكسر الفيزياء أو منطق السكربتات (مثل قيادة القوارب في مهمة `Gone Fishing` أو فيزياء السيارات).
  - **الحل الهندسي:**
    1. إزالة أي `VSync / 30Hz Frame Cap` في طبقة العرض.
    2. تدقيق متغيرات `dt` (Delta Time)؛ وإبقاء أنظمة الفيزياء/الذكاء الاصطناعي الحساسة على **Fixed Timestep** (`30 Hz` أو `60 Hz` بعد التحقق) مع تطبيق **Render-Frame Interpolation** لمواقع الكاميرا والشخصيات والمركبات عند `60–120+ FPS`.
- **إعادة كتابة `kernelx` و`xgameruntime` بنمط Lock-Free:**
  - استبدال الأقفال الحاجزة (`Mutex` / `CriticalSection`) التي تشل خيوط المعالج بـ `SRWLock`، و`WaitOnAddress`، وقوائم انتظار ذرية (`Lock-Free Queues`).
  - تخطيط خيوط اللعبة (`Thread Affinity`) بما يتناسب مع معالجات PC الحديثة (تجميع خيوط المحرك الحساسة للزمن داخل نفس الـ **CCD** في معالجات AMD X3D وتجنب الـ E-Cores في Intel للخيوط الرئيسية للعرض والمنطق).

---

## 9. الركيزة السابعة: الحماية القانونية (`Clean-Room`) ومصفوفة الاختبار

### 9.1 معمارية مقاومة للـ DMCA (`DMCA-Safe Clean-Room Design`)
بعد إزالة ~7,900 مستودع في 1 ديسمبر 2026 بسبب التفرعات المتصلة وشيفرات/التزامات مشبوهة:
1. **تطبيق قاعدة `Two-Team Clean Room`:** الفريق (أ) يحلل متطلبات الواجهات ويكتب مستند مواصفات تقنية مجردة فقط، والفريق (ب) يكتب الشيفرة البرمجية من الصفر بدون الاطلاع على أي شيفرة ملكية أو مسربة.
2. **صفر أصول أو أسماء محمية في الكود (`Zero-Asset / Generic Xbox Runtime`):** بناء المشروع كـ **طبقة توافق عامة مفتوحة المصدر لألعاب Xbox Series (GDK/Scarlett)** على غرار `Wine/Proton` أو `Xbox2Windows` و`SCARAB`، دون تضمين أي مفاتيح أو ملفات لعبة أو شيدرات أو نصوص متعلقة بلعبة بعينها.
3. **إلغاء الـ GitHub Forks المربوطة بأصول محمية:** كل مساهمة تقتصر على أداة التوافق العامة وملفاتها النظيفة التي تُشغّل برامج الاختبار المنزلية (`Homebrew / Test Probes`) وألعاب GDK المشروعة المملوكة للمستخدم.

### 9.2 منظومة القياس التلقائي وبوابة القبول (`60 FPS Acceptance Gate`)
قبل اعتماد أي إصدار، يُمرّر عبر خط أنابيب قياس آلي (`Tracy Profiler + PIX/RenderDoc Automated Capture`) على العتاد المرجعي:

| معيار القبول (`Acceptance Criterion`) | الحد الأدنى المطلوب للاعتماد |
| :--- | :--- |
| **متوسط الإطارات (`1440p Quality → 4K`, بدون FG)** | **`≥ 60.0 FPS`** على الفئة المرجعية (`RTX 4070 / RX 7800 XT` + `Ryzen 7 7700X`) |
| **استقرار الفريمات (`1% Low` / `0.1% Low`)** | **`≥ 56.0 FPS`** (لا يتجاوز زمن أي إطار عادي `18 ms`) |
| **تقطيع الشيدرات (`Shader Compilation Stutter`)** | **`0` تجمّد** أثناء اللعب بعد انتهاء الـ AOT Cache |
| **استهلاك الذاكرة (`VRAM` / `RAM`)** | **`≤ 7.5 GB VRAM`** على كروت `8 GB` (مع `RT off` وقوام متوسطة) و **`≤ 15 GB RAM`** |
| **نسبة النجاح في العرض البصري (`Fidelity`)** | **`≥ 95%`** (القوام، الماء، المركبات، الظلال، الإضاءة، الواجهة) |
| **الاستقرار الزمني (`Crash Rate`)** | **`0` كراش خلال جلسة قيادة واستكشاف متواصلة لمدة `4 ساعات`** |
