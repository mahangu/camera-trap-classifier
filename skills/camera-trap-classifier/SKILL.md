---
name: camera-trap-classifier
description: >-
  Classify, sort, and blindly evaluate wildlife camera-trap photos using any
  frontier vision-language model (daylight RGB and nocturnal infrared). Use when
  the user wants to identify species in camera-trap folders, separate empty
  ("Ghost") triggers from wildlife/humans/vehicles, auto-sort high-confidence
  photos with a human review queue for uncertain frames, or benchmark accuracy
  blindly against labeled folders.
---

# Camera-Trap Wildlife Classifier

A model-agnostic, zero-dependency Agent Skill for classifying wildlife
camera-trap photos (from dozens to 10,000+ images) with any frontier VLM.
Requires only Python 3.8+ standard library (no PyTorch, no BioCLIP, no
SpeciesNet, no API keys).

Let `<skill_dir>` be the directory containing this `SKILL.md` file. (On Windows,
replace `python3` with `python` or `py -3`.)

## Core Principles

1. **Zero leakage:** Always sanitize images with [prepare.py](./scripts/prepare.py)
   before any worker inspects them. In `--labeled` blind evals, `prepare.py`
   strips JPEG metadata (EXIF/IPTC/XMP), blocks symlinks, and keeps
   `manifest_private.csv` separate from worker inputs. Workers must **never**
   read `manifest_private.csv` or inspect raw input folders.
2. **Full-resolution, small-batch inspection:** Classify in batches of **12–16
   images**, reading **4–8 images per turn** at full/high resolution (e.g.,
   `MediaResolution: "high"` if your image tool exposes a resolution parameter;
   never downscale into contact sheets).
3. **Checkpoint every batch:** Write each completed batch atomically to
   `<run_dir>/batches/batch_XXXX.json` (temp file + rename). On crash or
   restart, skip completed batches automatically.
4. **Confidence routing + closed human loop:** Auto-sort `high`-confidence
   predictions into `sorted/<species>/`, route `medium`/`low` frames (~5–10%)
   to `needs_review/` + `review.html` (with IR contrast sliders & keyboard
   shortcuts), and apply human overrides back with `--apply-overrides`.

## Steps

### 1. Confirm Run Parameters
- **Input directory** containing `.jpg`, `.jpeg`, `.png`, or `.webp` photos.
- **Region / site** (e.g., `"Sri Lanka"`, `"Colombo wetlands, Sri Lanka"`).
- **Camera layout:** single camera station vs multi-camera folder hierarchy
  (used to scope timestamp bursts safely via `--camera-id-from`).
- **Mode:**
  - **Production sort:** unlabeled folder → `sorted/`, `needs_review/`,
    `review.html`, `predictions.csv`.
  - **Blind evaluation (`--labeled`):** labeled species subfolders → isolated
    blind workers → scored report via `evaluate.py`. *(Never browse or list
    `--input` beforehand when running a blind eval.)*
- **Taxonomy mode:**
  - **Open-vocabulary (default):** Standardized `Genus-species` Latin binomials
    plus `Ghost`, `Homo-sapiens`, and `Vehicle`. Works anywhere with zero setup.
  - **Regional guide (optional):** Load a regional disambiguation file from
    `./references/regions/` (e.g., [sri-lanka.md](./references/regions/sri-lanka.md))
    or a user species list. Allow `other:<Genus-species>` in production so
    unexpected species are never forced into the wrong bucket.

### 2. Stage & Sanitize Batches
Run [prepare.py](./scripts/prepare.py):

```bash
python3 <skill_dir>/scripts/prepare.py \
  --input <input_dir> \
  --out <run_dir> \
  --batch-size 16 \
  [--labeled] \
  [--camera-id-from auto]
```

Helpful resume & large-run commands (for 10,000+ images, never load the entire
`batches_manifest.json` into context):
```bash
python3 <skill_dir>/scripts/prepare.py --out <run_dir> --status
python3 <skill_dir>/scripts/prepare.py --out <run_dir> --list-pending --json
python3 <skill_dir>/scripts/prepare.py --out <run_dir> --get-batch 1
```

### 3. Classify Pending Batches
Read [protocol.md](./references/protocol.md) (and the regional guide if using
one) before dispatching workers.

For every pending batch:
- Spawn a **fresh isolated worker context** (mandatory for `--labeled` blind
  evals; never reuse an orchestrator context that saw folder names).
- Give the worker **only** the batch's `anon_id` + `staged_path` list,
  `protocol.md`, the region name, and (optionally) the regional rubric.
- **Harness adaptation:**
  - If your harness supports parallel workflows or subagents (Antigravity
    `run_workflow` / `invoke_subagent`, Claude Code subagents, etc.), fan out
    in waves of 8–20 workers with retries.
  - Otherwise, process batches sequentially.
- Workers return JSON text matching this schema (the orchestrator writes
  `<run_dir>/batches/batch_XXXX.json` atomically so workers never need write
  access to `<run_dir>`):

```json
[
  {
    "anon_id": "img_000001.jpeg",
    "visibility": "YES",
    "predicted_label": "Amaurornis-phoenicurus",
    "secondary_labels": [],
    "individual_count": 1,
    "confidence": "high",
    "notes": "White-breasted waterhen foraging in center leaf litter; crisp white breast and chestnut undertail."
  }
]
```

- Validate every batch with [validate_batch.py](./scripts/validate_batch.py):
  ```bash
  python3 <skill_dir>/scripts/validate_batch.py --run-dir <run_dir> --batch 1 [--allow-other-prefix]
  ```
  If any `anon_id` is missing or invalid, retry only those missing IDs.

### 4. Finalize, Safe Burst-Group, Sort & Review Queue
Run [finalize.py](./scripts/finalize.py):

```bash
python3 <skill_dir>/scripts/finalize.py \
  --run-dir <run_dir> \
  [--synonyms <skill_dir>/references/regions/sri-lanka.synonyms.json] \
  --burst-window 10 \
  --burst-max-span 30 \
  --sort-mode hardlink
```

This normalizes taxonomy, applies camera-scoped bounded burst grouping (never
silently overwriting high-confidence frames across cameras), and creates:
- `<run_dir>/predictions.csv` (with `raw_predicted_label`, normalized
  `predicted_label`, `secondary_labels`, `has_human`, `event_id`, `burst_id`,
  `final_label`, `notes`)
- `<run_dir>/sorted/<species>/` (auto-sorted `high`-confidence frames)
- `<run_dir>/needs_review/` + `<run_dir>/review.html` (interactive browser UI
  with uncropped `contain` view, IR brightness/contrast lightbox, keyboard
  shortcuts, `localStorage` persistence, and CSV export)

### 4b. Apply Human Review Overrides (Closes the Loop)
After reviewing `review.html` and exporting `reviewed_overrides.csv`, apply
those edits back into `predictions.csv`, `sorted/`, and `needs_review/`:

```bash
python3 <skill_dir>/scripts/finalize.py \
  --run-dir <run_dir> \
  --apply-overrides <path/to/reviewed_overrides.csv> \
  --sort-mode hardlink
```

### 5. Blind Evaluation (When `--labeled` Was Used)
Score strictly against `<run_dir>/manifest_private.csv`:

```bash
python3 <skill_dir>/scripts/evaluate.py \
  --run-dir <run_dir> \
  [--label-map <skill_dir>/references/regions/sri-lanka.synonyms.json]
```

Reports raw and burst-adjusted accuracy, wildlife-only accuracy, **`Ghost`
Precision / Recall / F1** & Wildlife False-Negative Rate, Macro-F1,
confidence-routing curve, multi-label recall, per-class table, and top
confusions.
