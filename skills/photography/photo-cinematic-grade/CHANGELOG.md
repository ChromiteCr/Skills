# Code changes

## 0.22.0 (2026-12-22)

Connected six original Oklab / OkLCh looks to the floating SDR reader and renderer. Added scene measurements, ranked suggestions without automatic selection, local skin-color key estimation, a common contact sheet, film stills, high-quality JPEG, true RGB16 output, full-resolution comparison and the `deliver` bundle. Verified the written 33³ cube against every source pixel before spatial effects. Preserved the three original integer looks and their CLI defaults. `analyze` now also requires NumPy and OpenCV.

Added end-to-end tests, measured four public samples, and moved three test fixture directories out of Git metadata. See `references/look-library.md` for the measured limits and the scope of manual review. Earlier claims about pending work below describe the release that made them.

## 0.21.0 (2026-10-21)

Completed the resumed precision-preserving input increment for audit 3.3. The standalone load_float_image API reads one immutable source snapshot and returns normalized display-referred encoded sRGB float64 with provenance. Noninterlaced opaque RGB16 PNG retains all sample bits through PNG filters and EXIF orientation. Existing RGB8/L8 JPEG/PNG decoding is shared without changing the legacy load_image or CLI contracts.

RGB16 accepts only the exact bundled standard sRGB ICC identity profile, or explicitly confirmed untagged sRGB. Arbitrary 16-bit ICC conversion, including Display P3, is unavailable and rejected rather than reduced to RGB8. Chunk CRC/order, compressed-stream bounds, dimensions, color declarations and EXIF are checked; alpha, animation, HDR signals and unsupported formats fail explicitly. The API creates no output files and excludes private metadata from provenance.

This resumed run passed 459 unique skill tests, including 32 new SYNTHETIC input tests. Repeated suite entry points are not extra independent cases. Constructed code ramps, random byte patterns, metadata and malformed containers are software/math probes, not photographs, observed scene measurements or user-confirmed creative settings. Coverage includes all 65,536 codes, all five PNG filters, eight orientations, low-byte retention, existing floating color-core and 16-bit export roundtrips, bounded failures, source immutability, privacy and legacy compatibility. Existing assertions and fixtures are unchanged; suite registration is additive.

The item was resumed from base cd3cfcbb3ebc267f213df15fb950430036ed9888 with its uncommitted implementation preserved. Reconcile reported that main had advanced and required a validated checkpoint before integration. Historical 0.4.1 prototype code was not recovered or reproduced. This is a new, limited input implementation, not full plan 3.3 acceptance. Full floating grading CLI integration, arbitrary RGB16 profiles, six planned looks and real-photo visual acceptance remain pending.

SKILL.md and SKILL_INDEX.md receive mechanical version updates only. Reusable capability/workflow documentation still requires Skill Workshop proposal and approval; the tool was unavailable, so no such prose was applied. Library version is unchanged under VERSIONING.md.

## 0.20.0 (2026-10-19)

Added the read-only `cinegrade.py analyze SOURCE [--assume-srgb]` command. It emits a complete JSON report to stdout with measured hue-sector pixel counts and weights, mean HSV saturation, global RGB channel means and centered channel offsets. Every EXIF-oriented, ICC-normalized RGB8 pixel is measured without resizing or sampling. The existing snapshot loader retains its format, profile and metadata protections. No image or report file is written, and existing rendering, candidate order, recipes and legacy report versions are unchanged.

The six half-open hue sectors follow the conventional piecewise RGB-to-HSV definition, with explicit degree boundaries, equal pixel-area weights and separate achromatic accounting. They are a new engineering measurement definition, not recovered prototype behavior or perceptually uniform OkLCh bands. No saturation threshold or creative coefficient is assumed. Undefined chromatic fractions are null for all-gray images. Global channel imbalance is disclosed as scene-dependent evidence; cast verdict and white-balance correction remain null without a known neutral reference. Balanced channel means also do not establish neutral illumination.

All 18 new SYNTHETIC tests passed on their first targeted run. The complete skill suite then passed 427 unique tests, including those 18; repeated entry points are not additional independent cases. The fixtures are constructed mathematical colors, dimensions and privacy/error probes, not photographs, observed scene data or photographer-confirmed creative settings. Coverage includes all hue seams and immediate code neighbors, an independent colorsys oracle, achromatic and near-gray cases, population weighting, channel-mean arithmetic, source immutability, actual ICC/orientation handling, private metadata exclusion and fresh-process read-only CLI repeatability. Existing assertions and fixtures are unchanged; test registration is additive.

Selection used audit snapshot base b1f61289bf4f1a8d2ab4313a1e9caefe62cc88ab, SHA-256 39ecb93cf66123107e4f3708d81d4563cf3050069855c325430a0b82f64ea8d9. Owned-clone inspection confirmed analyze was absent. The controller rejected a previously ended run identifier before acquisition; a fresh invocation identifier was then acquired without resetting any item history. A pre-create read command was refused with no_active_item; creation established the owned clone before source inspection. No validation repair was needed during implementation.

This increment completes the selected palette/channel-evidence slice of audit 3.2, not all planned analysis. Brightness-key/dynamic-range and clipping diagnosis, skin fraction, scene-dependent recommendations, six planned looks, full floating CLI integration and real-photo visual acceptance remain pending. The missing historical 0.4.1 prototype was not recovered or reproduced. Full grading integration still requires explicit creative parameters; this command does not invent them. SKILL.md and SKILL_INDEX.md received mechanical version updates only. Capability/workflow prose, including stale existing descriptions, requires Skill Workshop proposal and approval; that tool was unavailable and no reusable prose was applied. Library version is unchanged under VERSIONING.md.

## 0.19.0 (2026-10-18)

Added opt-in `cinegrade.py candidates --distinction-qa` and the numerical `style_distinction_qa` API for AUDIT-AND-IDEAS.md 3.5. Candidate reports now optionally measure every preview pixel against the original and every unordered pair of actual styles. Pairwise failures appear in the CLI warning summary. Existing PNG bytes, recipes, default reports, selection behavior and source/output protection are unchanged. Numeric warnings retain the completed preview bundle and exit 0; they do not mean the photographs passed aesthetic review.

The metric is the arithmetic mean of per-pixel Euclidean distances in normalized Oklab D65, using the existing standard sRGB transfer and Oklab conversion. It never takes the distance of average colors, samples pixels or silently resizes misaligned arrays. The plan supplies the inclusive 0.035 original/vivid and 0.025 pairwise thresholds. The aggregation is an explicitly defined engineering implementation, not a recovered prototype formula. The numerical API requires callers to identify vivid styles explicitly. Existing warm-muted and cool-muted candidates are not the six planned looks; their original comparisons are reference-only with null pass values. The neutral baseline is excluded from style pairs. There is no overall visual-acceptance verdict or automatic selection.

Twenty-three new SYNTHETIC tests passed on the first targeted run. The full skill suite passed 409 unique tests on its first run with this increment. Repeated entry points are not additional independent cases. Constructed colors, ramps, dimensions, strengths and fault injections are mathematical/software fixtures, not real photographs or photographer-confirmed creative settings. Coverage includes an independent scalar color-science oracle, mean-versus-cancellation behavior, exact threshold neighbors, pair enumeration, input preservation, actual written-PNG comparisons, resized measurement scope, CLI warnings, nonreplacement and incomplete writes. Existing assertions and fixtures are unchanged; suite registration is additive.

Failure evidence remains in local controller receipts. A preparatory `run pwd` was refused with no_active_item before clone creation; subsequent creation and owned-clone inspection confirmed that distinction QA was absent. One initial command-construction quoting SyntaxError occurred before any write. Its first repair split source creation from the integration helper, syntax-checked both, and completed successfully. No failed test assertion was weakened or replaced.

Selection used audit snapshot base a38f6f85f2ce5d029d625e920850ebd26aed19ed, SHA-256 39ecb93cf66123107e4f3708d81d4563cf3050069855c325430a0b82f64ea8d9. Previously completed gamut, banding, LUT and 16-bit work was not repeated. This increment provides usable preview diagnostics and a future six-look QA endpoint; six-look recipes, floating CLI integration, real-photo distinction and visual acceptance remain pending. Historical 0.4.1 code and results were not recovered or reproduced. The next functional step should prioritize the missing end-to-end grading path, subject to explicit creative parameters, rather than another peripheral QA-only increment.

SKILL.md and SKILL_INDEX.md received mechanical version updates only. The new capability description and stale existing capability text require a Skill Workshop proposal and approval, which was unavailable in this run. No reusable workflow/reference prose was applied. Library version is unchanged under VERSIONING.md.

## 0.18.0 (2026-10-18)

Added optional render --bit-depth 16 for AUDIT-AND-IDEAS.md 3.2. The existing three recipes still grade normalized RGB8. This option expands each resulting code by exactly 257 into a 16-bit RGB PNG; it adds no photographic detail or grading precision. Default 8-bit PNG output and JPEG/PNG input behavior are preserved. JPEG output remains pending. The new report discloses source/grading precision, big-endian sample hashing, the fixed ICC digest and the RGB8 scope of existing QA. Its no-added-precision warning is also visible in the CLI summary. Occupied outputs and originals remain protected; report.json is published last.

The standalone srgb16 module provides final normalized encoded-sRGB to uint16 quantization and lossless PNG encoding. Floating callers retain sub-8-bit differences without an intermediate RGB8 conversion. Quantization rejects nonfinite/out-of-gamut input and rounds to nearest code, ties upward, without dither or implicit gamma conversion. Encoding uses standard PNG RGB color type 2, 16-bit network-order samples, filter-zero rows, CRCs and zlib. Full floating-pipeline CLI integration, 16-bit input, six planned looks and real-photo visual acceptance remain pending. Historical prototype code was not recovered or reproduced.

The bundled 588-byte assets/srgb-output.icc was actually generated locally with Pillow ImageCms.createProfile("sRGB") and littlecms, then retained unchanged with its real creation header. Its measured SHA-256 is e4ec1dcf49e54b320546ca0f33c6d661278599526a3075c1051acfb8129cbaaf. This is standard generated profile data, not photo metadata or invented measurements. The encoder checks the digest. Keeping the asset fixed prevents new profile timestamps from changing otherwise identical output bytes between processes. No profile, dependency or creative recipe was downloaded.

All 27 new SYNTHETIC tests passed on their first targeted run. The full skill suite passed 386 unique cases after one compatibility repair. Constructed ramps, colors, metadata, strengths and fault injections are mathematical fixtures, not real photographs or user-confirmed creative settings. Independent byte-level readback checks samples and CRCs; Pillow RGB8 decoding is deliberately not the precision oracle. Coverage includes all 65,536 codes, half-step neighbors, more than 256 levels through the existing floating APIs, actual ICC parsing/conversion, fresh-process PNG byte identity, source/output preservation, privacy, orientation and incomplete writes. Repeated entry points are not extra independent tests. Existing assertions and fixtures are unchanged; registration is additive.

Failure history is retained. One development-script locator expected two report writers where the source contained three; its first repair corrected the locator before any business-file write. A separate index locator omitted the existing Markdown backticks and stopped after updating only SKILL.md; inspection identified the exact row, and the first repair completed its mechanical index update. The initial full-suite run failed one existing assertion requiring the legacy report skill_version 0.4.0. The first validation repair preserved that contract and records export_version 0.18.0 only for the new 16-bit output. All 386 cases then passed without weakening any assertion.

The audit snapshot base is b7751157a1c7eb5ec0e3464c2b3c741a32212db5, SHA-256 39ecb93cf66123107e4f3708d81d4563cf3050069855c325430a0b82f64ea8d9. Inspection confirmed this export was absent; completed gamut, banding and LUT work was not repeated. SKILL.md and SKILL_INDEX.md received mechanical version updates only. Reusable capability and workflow documentation still requires a Skill Workshop proposal and approval; no workflow/reference prose was applied. Library version is unchanged under VERSIONING.md.

## 0.17.0 (2026-10-17)

Added a usable LUT export/readback path for the EXISTING three integer SDR recipes. cinegrade.py lut takes an explicit source, look, strength and new output directory. It writes a red-fastest 33-cube in encoded sRGB, reads the written bytes back, verifies their hash, parses them and measures every source pixel against the real integer renderer using tetrahedral interpolation and normalized Oklab Euclidean error. The strict p99 < 0.02 limit comes from AUDIT 3.5. A numerical failure preserves grade.cube and a qa_failed report with CLI exit 1; input/I/O failure exits 2. report.json is published last; occupied outputs and originals are preserved.

The new module also provides standalone unit-domain cube serialization, parsing and tetrahedral interpolation for later floating-pipeline integration. It refuses shapers, unsupported directives/domains, nonfinite values, extrapolation and malformed row counts. The integer recipe is sampled at nearest-uint8 grid nodes and is therefore only approximated between nodes; strength zero exports the exact identity. No creative coefficient or default selection was added. All spatial effects, ICC conversion and dither remain outside the LUT. Application color management and interpolation still need external verification.

Twenty-seven new SYNTHETIC tests cover six independently enumerated tetrahedra, red-fastest rows, endpoints, ties, affine transforms, nontrilinear cases, actual disk readback, malformed input, privacy, nonreplacement, I/O faults, strict error threshold and real CLI success/failure. Existing test assertions and fixtures are unchanged; only new suite registration was added. Full skill tests ran 359 unique cases successfully. Repeated entry points are not extra independent cases.

The initial tests exposed batch-dependent BLAS rounding in Oklab QA. Fixed-order matrix accumulation preserved the failed exact batch-invariance assertion. Its new integration test then exposed erroneous divide/overflow flags for a finite 729x3 grid in the existing forward Oklab BLAS path. The second repair uses the same published matrices with explicit three-term accumulation, retaining finite-result guards and all old assertions. Full-suite revalidation passed. A separate command-construction quoting error was caught before writing code and corrected; no failed validation was hidden.

An additional SYNTHETIC 17-cubed uint8 lattice (4,913 pixels, not photographs or full-domain certification), rendered at test strength 100 using unchanged bundled recipes, measured p99 Delta E OK values of 0.0016434085770841316 (neutral), 0.0016802429206397179 (warm-muted), and 0.0015568506579064607 (cool-muted). These are actual results for a deliberately constructed mathematical fixture, not observed scene data or user-confirmed creative settings. The origin, cube hashes and reports are retained locally in the owned clone evidence directory, not distributed as real-photo examples.

Scope was chosen from audit snapshot base 98e5dba4658922f833f93fcba59bd5c113c0aefa, SHA-256 39ecb93cf66123107e4f3708d81d4563cf3050069855c325430a0b82f64ea8d9. Code inspection confirmed LUT export was absent. Historical 0.4.1 code was not recovered or reproduced. Six planned floating looks, the historical pastel dark-region failure, real-photo/visual acceptance and full plan 3.5 remain pending.

SKILL.md and SKILL_INDEX.md received mechanical version updates only. A Skill Workshop proposal is required to update their reusable capability descriptions (which still say LUT is pending) and document this command. No reusable workflow or reference prose was applied. Library version is unchanged under VERSIONING.md because this is an existing skill capability increment.

## 0.16.0 (2026-10-17)

Added the standalone numerical API quantization_banding_qa in scripts/banding_qa.py for plan 3.5. Given actual aligned encoded-sRGB floating references and their uint8 quantized arrays before and after grading, it measures RMS quantization residuals in code values and their signed increase. A strict increase above the plan value of 0.35 warns; the report never supplies whole-photo or perceptual acceptance.

The caller must explicitly supply patch_size. The implementation selects the complete source tile with the smallest mean squared RGB neighbor differences, with raster-order ties, and measures both residuals at the same coordinates. It reports the examined area, selected area and excluded incomplete edges. This tile selection is a new engineering definition, not a recovered prototype algorithm or a photographer-validated method. There is no guessed scale, smoothing coefficient, color recipe or claim that the relatively smoothest tile is actually a smooth scene region.

Lost source quantization error cannot be inferred from an 8-bit photograph. Reference lineage is caller-supplied and explicitly disclosed. Dividing decoded RGB8 by 255 can only support a subsequent encoding-stage measurement, not a zero-loss claim about the source photograph. RMS does not describe error spatial correlation; dither, grain and visual banding still require separate review.

The legacy render/candidates/compare pixels and reports are unchanged; the new function is not wired to CLI because that pipeline does not retain its pre-quantization references. CLI integration belongs with the future floating pipeline. Twenty new SYNTHETIC tests cover hand-calculated residuals, warning boundary, source-only region selection, edge exclusions, invalid data and real quantize_srgb8 API integration. All constructed pixels, seeds and patch sizes are test inputs, not real photographs or user-confirmed creative settings.

SKILL.md and the index received mechanical version changes only. Reusable documentation for this numerical API still needs a Skill Workshop proposal and approval; no workflow or reference prose was applied. Actual photo/visual acceptance and the complete plan 3.5 end-to-end guard remain pending.

## 0.15.0 (2026-10-16)

Added stage-scoped pixel-count QA to the existing render, candidates and compare receipts. The new gamut_mapping object reports encoded-sRGB channel clamping before strength mixing, with each affected pixel counted once. The strict greater-than-10% warning follows AUDIT-AND-IDEAS.md 3.5 and is also surfaced by CLI summaries. Existing integer transform pixels, two-result grade_pixels API, channel counts and legacy warning lists are preserved. Empty image arrays are rejected because their pixel fraction is undefined.

The independent linear-sRGB gamut mapper remains separate. The new counters exclude source ICC losses, output-detail recovery and visual acceptance. All added fixtures and stress recipes are SYNTHETIC mathematical tests, not photographs or user-confirmed creative settings. No historical prototype was recovered.

SKILL.md has only a mechanical version update. A Skill Workshop proposal is still needed to describe the additive QA fields in the reusable skill documentation; no workflow text was applied in this run. Existing pre-0.15.0 history remains in SKILL.md.

## 0.1.0–0.14.0

| 版本 | 日期 | 变更 | 类型 |
|---|---|---|---|
| 0.14.0 | 2026-10-16 | 新增显式种子线性光单色颗粒、短边高斯相关、增益与超范围阶段 QA；25 项合成测试，旧 CLI 和真实照片未接管或验收 | minor |
| 0.13.0 | 2026-10-16 | 新增显式参数线性光有色边缘光晕、短边高斯正余量与阶段 QA；23 项合成测试，原 CLI 与真实效果仍待集成验收 | minor |
| 0.12.0 | 2026-10-14 | 新增显式参数线性光高光 bloom、短边高斯扩散、超范围保留与统计；23 项合成测试，原 CLI 与真实效果仍待集成验收 | minor |
| 0.11.0 | 2026-10-14 | 新增显式布尔选区 OkLCh 肤色保护，按计划 6°/1.15 倍限幅、保持调后亮度及选区外像素；21 项合成测试，自动选区与成片验收待完成 | minor |
| 0.10.0 | 2026-10-13 | 新增保持线性相对亮度的 sRGB 色域映射、逐像素占比与 >10% 警告、21 项合成测试；修复非连续图像写回，CLI 与真实效果待集成验收 | minor |
| 0.9.0 | 2026-10-13 | 新增编码 sRGB 三角抖动与最终 RGB8 量化、显式幅度/种子、20 项合成测试；CLI 未切换，真实断层与六风格待验收 | minor |
| 0.8.0 | 2026-10-13 | 新增 OkLCh 减法密度，显式正负密度与强度、端点/中性保持、20 项合成测试及微小负密度舍入修复；CLI 与配方未切换，真实效果待验收 | minor |
| 0.7.0 | 2026-10-12 | 新增 Oklab 分离色调，暗部/亮部独立色相与色度增量、端点平滑包络、20 项合成测试；CLI 与配方未切换，真实效果待验收 | minor |
| 0.6.0 | 2026-10-10 | 新增 OkLCh 环形分色相调色，显式窗口/转角/色度/强度、21 项合成测试；保持既有 CLI，真实效果与六风格待验收 | minor |
| 0.5.0 | 2026-10-10 | 新增高光色度滚降浮点阶段，显式起点/强度、保持亮度与色相、16 项合成测试；CLI 与配方未切换，真实效果待验收 | minor |
| 0.4.0 | 2026-10-09 | 新增 float64 sRGB/Oklab/OkLCh 内核及端点固定亮度曲线，新增 22 项数学测试；未接管 CLI、未复现历史原型或完成六风格视觉验收 | minor |
| 0.3.0 | 2026-10-08 | 新增 compare：显式配方/强度、原尺寸左右像素对账、单幅 QA 计数、隐私与失败保护；新增 13 项合成测试；核心六风格管线及真实效果仍未验收 | minor |
| 0.2.0 | 2026-10-07 | 新增 candidates 固定三选小样：一次颜色归一、确定性限边缩放、逐图配方/散列/QA、整组新目录保护及隐私/失败测试；card/compare/lut 仍待实现 | minor |
| 0.1.0 | 2026-10-07 | 首个独立增量：确定性 render、三份基础配方、安全 I/O、技术 EXIF 白名单边车与数值 QA；小样/card/compare/lut 待后续 | minor |
