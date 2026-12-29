# Blind Benchmarks (11,419 Real Camera-Trap Images)

Every benchmark below was run **strictly blind**: images were anonymized and
shuffled before classification, ground-truth manifests were never exposed to
workers, and all inference ran on **raw full-resolution frames** with **zero
PyTorch/ImageNet/BioCLIP/SpeciesNet/MegaDetector preprocessing and zero model
fine-tuning**.

## 1. Headline Results Across 11,419 Sri Lankan Camera-Trap Images (Gemini Neon High via `agy` CLI)

| Track | Dataset | Images | Classes | Raw Zero-Shot | Wildlife-Only | `high`-Conf Acc (% of imgs) | After Manual Review (`med`+`low`) | `Ghost` P / R | Bounded Burst (`10s/30s`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | `dataset/` (11 mammals) | 129 | 11 | **96.12%** | 96.12% | **98.2%** (86.0%) | **98.45%** | — | — |
| 1 | `dataset_combined/` (multi-site wildlife) | 1,429 | 25 | **81.18%** | 81.18% | **92.6%** (73.3%) | **94.54%** | — | — |
| 2 | `BP5` (real camera deployment) | 2,966 | 17 | **94.54%** | 92.78% | **95.9%** (95.1%) | **96.06%** | 81.7% / **99.0%** | **94.81%** (+15 / -7) |
| 3 | `GC8` (real camera deployment) | 3,407 | 33 | **94.36%** | 87.42% | **96.7%** (94.8%) | **96.92%** | 75.6% / **100.0%** | **94.66%** (+10 / -0) |
| 4 | `BP10` (dense forest scrub deployment) | 3,488 | 23* | **81.91%** | 74.78% | **86.8%** (87.5%) | **88.47%** | 70.3% / **98.9%** | **83.80%** (+70 / -4) |
| **Total** | **All 5 Datasets (100% coverage)** | **11,419** | — | **88.97%** | **83.47%** | **93.1%** (89.9%) | **93.83%** | **73.8% / 99.0%** | **+95 / -11** across sites |

*\*`BP10` canonical species count merges two duplicate folder names for the same species (`magpie robin` = `Copsychus-saularis`, `bulbul` = `Pycnonotus-luteolus`).*

### Key Finding on Dense-Scrub `BP10`
When Gemini Neon actually detected an animal on `BP10` (`predicted_label != Ghost`, 2,055 frames), **`high`-confidence species identification was 97.70% accurate (1,656/1,695)** (`89.98%` across all confidences). **67.4% of all `BP10` errors (425 of 631)** were cryptic or burst-trailing animals hidden in dense green scrub classified as `Ghost` (`Amaurornis-phoenicurus → Ghost`: 285, `Rodentia → Ghost`: 48, `Urva-fusca → Ghost`: 25). Conservative camera-scoped burst propagation (`10s` gap / `30s` max span) recovered **+70 / -4** errors on `BP10` alone (**94.6% precision**) without touching ML weights.

---

## 2. Head-to-Head vs Traditional Wildlife ML Pipelines

| Benchmark Slice | Prior Claude VLM | Zero-Shot BioCLIP+SpeciesNet+Burst | Raw SpeciesNet v4.0.2a (`LKA`) | Fine-Tuned BioCLIP+DINOv2 SVM (OOF CV) | **Zero-Shot Gemini Neon (Raw Full Frames)** |
|---|---:|---:|---:|---:|---:|
| `dataset/` (129 imgs, 11 mammals) | 45.0% | 96.1%* | 79.8% | — | **96.1%** (no bursts, no crops) |
| `dataset_new/` (464 imgs, 11 mammals) | — | 53.9% | — | **94.2%** (11-way trained) | **86.0%** (25-way zero-shot) |
| `dataset_all/` (565 imgs, 24 species) | — | 59.1% | 74.7% | **85.1%** (24-way trained) | **81.8%** (25-way zero-shot) |
| Rare species (`n ≤ 6`: otter, macaque, thick-knee, whistling-duck) | — | 0–50% | ~50% | **0–33%** (unlearnable under CV) | **100.0%** zero-shot on `GC8` |

*\*BioCLIP+SpeciesNet+burst hit 96.1% on `dataset/` (129 imgs) but collapsed to 53.9% on `dataset_new/` and 59.1% on `dataset_all/` due to catastrophic `Felis-catus` ↔ `Prionailurus-viverrinus` confusion.*

---

## 3. Cross-Agent & Open-Vocabulary Verification

To verify the Skill works **without a species list** and **across different coding agents/models**:

| Test | Agent / Model | Mode | Images | Overall Acc | Wildlife-Only | `Ghost` P / R | `high`-Conf Acc |
|---|---|---|---:|---:|---:|---:|---:|
| Open-vocab multi-site blind test | Antigravity `agy` (Gemini Neon High) | **Open-vocab** (`Region: Sri Lanka`, **no species list**) | 24 (14 classes) | 70.8% (95.8% after 6 flagged `med`/`low` reviews) | 70.6% | 50.0% / 100.0% | **94.4%** (17/18) |
| Cross-agent blind test | **OpenAI Codex CLI `0.180.0`** (`gpt-6.3-astra`) | `protocol.md` + `sri-lanka.md` (`--sandbox read-only`, EXIF-stripped) | 12 (11 classes) | **91.7%** (11/12)* | **100.0%** (8/8) | **100.0% / 100.0%** | **90.9%** (10/11) |

*\*The single mismatch on Codex CLI was a `Vehicle` folder frame showing a person walking alongside a vehicle, where Codex correctly followed `protocol.md`'s `Homo-sapiens > Vehicle` privacy precedence rule.*

---

## 4. Honest Failure Modes (What Still Needs Human Review or Burst Context)

1. **Cryptic / burst-trailing animals in dense vegetation → `Ghost`:** The dominant error mode on `BP5` (67% of errors) and `BP10` (67% of errors). Mitigated by `finalize.py` bounded timestamp burst grouping (`--burst-window 10 --burst-max-span 30`) and inspecting `Ghost` frames inside active `event_id` sequences.
2. **Monochrome IR rat scale (`Bandicota-indica` vs smaller `Rodentia`):** 42 errors in `dataset_combined` where body scale is ambiguous in B&W IR.
3. **Monochrome IR mongoose coat color (`Urva-fusca` vs `Urva-edwardsii`):** 32 errors in `dataset_combined`, 17 in `BP5` — dark brown fur often reflects near-IR flash as pale grey.
4. **White egret congeners (`Ardea-alba` vs `Ardea-intermedia` / `Bubulcus-coromandus` / `Egretta-garzetta`):** 19 errors in `dataset_combined`, 8 in `GC8` when bill gape or feet are obscured.
5. **Motion-blurred nocturnal bats (`Chiroptera`):** 19 errors in `dataset_combined` where blurred dark mid-flight silhouettes were missed or misread.
