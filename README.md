# camera-trap-classifier

A **model-agnostic, zero-dependency Agent Skill & Plugin** for classifying, sorting, and blindly evaluating wildlife camera-trap photos using any frontier vision-language model (`agy` / Antigravity, OpenAI Codex CLI, Claude Code, Gemini CLI, Cursor).

- **Zero ML stack:** No PyTorch, no ImageNet, no BioCLIP, no SpeciesNet, no MegaDetector, no GPU, no API keys.
- **Pure Python 3.8+ standard library** helpers for leak-proof staging, EXIF timestamp parsing & metadata stripping, taxonomy normalization, camera-scoped bounded burst grouping, interactive human review (`review.html`), and blind evaluation.
- **Proven at scale:** Blindly benchmarked across **11,419 real Sri Lankan camera-trap images** (full 1080p–6K frames) with **93.1% accuracy on `high`-confidence frames (89.9% of all photos)** and **99.0% empty (`Ghost`) recall**, plus a **142-image, 26-class paired cross-agent blind benchmark** on both **Antigravity (`agy` / Gemini Neon High)** and **OpenAI Codex CLI (`gpt-6.3-astra`)**.

See [BENCHMARKS.md](./BENCHMARKS.md) for the full 11,419-image breakdown.

---

## Quick Install

### Antigravity (`agy` CLI)
```bash
agy plugin install https://github.com/mahangu/camera-trap-classifier
```
Or copy `skills/camera-trap-classifier/` into your workspace `.agents/skills/` or global `~/.gemini/config/skills/`.

### Claude Code / OpenAI Codex CLI / Open Agent Skills
Clone or copy `skills/camera-trap-classifier/` into your agent's skills directory (e.g. `.agents/skills/camera-trap-classifier/` or `.claude/skills/camera-trap-classifier/`).

For automated read-only batch execution via **OpenAI Codex CLI**, you can also invoke `codex exec` directly per batch after `prepare.py`:
```bash
codex exec --sandbox read-only --skip-git-repo-check --ephemeral \
  --output-schema batch_schema.json \
  -o run_dir/batches/batch_0001.json - < batch_0001_prompt.txt
```
*(Tip: Codex's default `reasoning effort: none` runs quickly and passed 9/9 batches on attempt 1; enabling medium/high reasoning effort helps on subtle nocturnal IR frames.)*

---

## How It Works

1. **Stage & Sanitize (`scripts/prepare.py`):**
   Hardlinks/copies raw photos into anonymized 16-image batches (`batches_manifest.json`), parses true EXIF `DateTimeOriginal` + camera IDs privately into `manifest_private.csv`, and strips JPEG EXIF/IPTC/XMP metadata in `--labeled` blind eval mode so workers can never leak ground truth.
2. **Classify with Any Frontier VLM (`SKILL.md` + `references/protocol.md`):**
   Works **open-vocabulary out of the box** (just give a region like `"Sri Lanka"` — outputs standardized `Genus-species` + `Ghost` / `Homo-sapiens` / `Vehicle`) or with an optional regional guide (e.g., `references/regions/sri-lanka.md`). Checkpoints every batch to `batches/batch_XXXX.json` for crash-safe resume across 10,000+ images.
3. **Normalize, Safe Burst-Group & Auto-Sort (`scripts/finalize.py`):**
   - Normalizes synonyms/casing via `scripts/taxonomy.py` + `references/synonyms.json`
   - Flags `has_human` across primary & `secondary_labels` for privacy workflows
   - Applies camera-scoped bounded timestamp bursts (`10s` gap / `30s` max span) without cross-camera contamination
   - Auto-sorts `high`-confidence frames into `sorted/<species>/` and routes `medium`/`low` frames (~5–10%) to `needs_review/` + a single-file interactive **`review.html`** (uncropped `contain` thumbnails, full-res lightbox with **IR Brightness/Contrast sliders**, keyboard shortcuts, `localStorage` auto-save, and CSV export)
4. **Close the Human Review Loop (`finalize.py --apply-overrides`):**
   Apply `reviewed_overrides.csv` exported from `review.html` directly back into `predictions.csv`, `sorted/`, and `needs_review/`.
5. **Blind Evaluation (`scripts/evaluate.py`):**
   Score any labeled folder strictly blind with raw vs burst accuracy, wildlife-only accuracy, **`Ghost` Precision / Recall / F1**, Wildlife False-Negative Rate, Macro-F1, confidence-routing curve, and top confusions.

---

## Repository Layout

```text
camera-trap-classifier/
├── plugin.json                                     # Antigravity plugin manifest
├── .claude-plugin/plugin.json                      # Claude Code plugin manifest
├── README.md
├── BENCHMARKS.md                                   # 11,419-image blind benchmark results
├── LICENSE                                         # MIT
└── skills/camera-trap-classifier/
    ├── SKILL.md                                    # Universal Agent Skill procedure
    ├── references/
    │   ├── protocol.md                             # High-res, IR, Ghost, multi-species & confidence rules
    │   ├── synonyms.json                           # Global canonical label normalizations
    │   └── regions/
    │       ├── sri-lanka.md                        # Sri Lankan RGB + IR disambiguation field guide
    │       └── sri-lanka.synonyms.json             # Sri Lankan taxonomic & common-name aliases
    └── scripts/                                    # Pure Python 3 stdlib (zero pip install)
        ├── taxonomy.py
        ├── prepare.py
        ├── validate_batch.py
        ├── finalize.py
        └── evaluate.py
```

## Example Prompt to Any Agent
> *"Use the `camera-trap-classifier` skill to classify `./site_BP5_photos` (region: Sri Lanka), auto-sort high-confidence frames, and build `review.html` for uncertain frames."*

> *"Run a blind evaluation with `camera-trap-classifier` on `./labeled_camera_trap/` using the Sri Lanka guide and report accuracy + `Ghost` precision/recall."*
