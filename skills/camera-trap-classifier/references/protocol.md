# Camera-Trap Visual Classification Protocol

Provide these rules to every worker alongside the assigned anonymized image
paths (and optional regional disambiguation guide).

## 1. Strict Blind Isolation
- Inspect **only** the exact anonymized image paths assigned to the batch.
- Never read `manifest_private.csv`, any summary CSV, or inspect raw input
  directories.
- Inspect every image at **full/high resolution** (4–8 images per turn; if your
  image reader exposes a resolution option such as `MediaResolution`, set it to
  `"high"`). Never downscale images into multi-image contact sheets. If your
  agent viewer clips or truncates large 4K–6K images when opened in a group,
  reopen oversized frames 1–2 at a time at full resolution.

## 2. Systematic Frame Scan (Before Calling `Ghost`)
Camera-trap triggers frequently catch animals entering/exiting at frame edges
or camouflaged in leaf litter. Before deciding a frame is empty:
1. Scan all **four quadrants and all four edges** (tails, ears, legs, beaks,
   wings, partial silhouettes).
2. Scan **shaded undergrowth, logs, burrows, water edges, and foreground grass**
   for eye-shine or crouching birds/rodents/reptiles.
3. Scan the **upper background / sky** at night for blurred winged silhouettes
   (bats, owls, or insects close to the lens).

## 3. Explicit Empty-Frame (`Ghost`) Rejection
VLMs have a documented "non-empty bias" and often hallucinate animals in
dappled sunlight, tree roots, rocks, fallen fruit, or wind-blown leaves.
- If, after a thorough scan, **no animal, human, or vehicle is genuinely
  visible**, classify as `Ghost` with `visibility: "NO"`.
- If the frame is heavily fogged, pitch-black, or lens-obscured so you cannot
  verify emptiness, output `Ghost` with `visibility: "NO"` and
  `confidence: "low"` so a human reviewer can check adjacent burst frames.

## 4. Monochrome Infrared (IR) Rules
Nighttime camera-trap images are grayscale near-infrared:
- **Ignore color completely** (dark brown fur often reflects near-IR strongly
  and looks pale grey under flash; bright plumage colors vanish or invert).
- Rely on **morphology and contrast**:
  - Relative body proportions (leg length, neck length, muzzle bluntness)
  - Ear size, shape, and placement (tall pointed vs small rounded vs flat/flush)
  - Tail length, thickness, taper, carriage, and bold banding/rings
  - Coat pattern geometry (longitudinal stripes/spots vs vertical tabby bars vs
    banded quills)
  - Bill length/shape and gape position on birds

## 5. Multi-Species Frames & Primary-Label Precedence
When more than one taxon (or human + vehicle/animal) appears in the same frame,
set `predicted_label` using this deterministic precedence and list all other
visible taxa in `secondary_labels` (never duplicate `predicted_label`, never
include `Ghost` alongside another taxon):
1. **Wild vertebrate** > **Domestic animal** (`Canis-familiaris`, `Felis-catus`)
   > **`Homo-sapiens`** > **`Vehicle`** > **`Ghost`**.
2. **Human + Vehicle privacy rule:**
   - If the primary subject is a **motorized vehicle with a visible driver or
     passenger** (car, tuk-tuk, motorbike, golf cart, riding mower, tractor),
     set `predicted_label: "Vehicle"` and include `"Homo-sapiens"` in
     `secondary_labels`. `finalize.py` automatically sets `has_human=True`
     whenever `Homo-sapiens` appears in *either* column, keeping privacy
     flagging 100% intact while preserving accurate `Vehicle` counts.
   - If the primary subject is a **pedestrian** (e.g., walking past a parked
     vehicle or pushing a hand cart), set `predicted_label: "Homo-sapiens"` and
     include `"Vehicle"` in `secondary_labels` if a vehicle is also visible.
3. **Two wild species:** Put the focal/foreground (or rarer) species in
   `predicted_label` and the other(s) in `secondary_labels`.
4. Estimate `individual_count` (integer ≥ 1 when `visibility != "NO"`, `0` for
   `Ghost`).

## 6. Confidence & Visibility Calibration
Downstream pipelines auto-sort `high` frames and route `medium`/`low` frames to
human review — calibrate honestly:
- **`high`**: Clear diagnostic morphology visible (or unmistakably empty frame
  for `Ghost`). Expected ≥95% accuracy at this tier.
- **`medium`**: Subject is visible or partial, but a key diagnostic trait is
  obscured, blurred, distant, or ambiguous between close congeners (e.g.,
  monochrome IR brown vs grey mongoose, rat size without scale, obscured egret
  bill/feet).
- **`low`**: Severe motion blur, extreme edge sliver, heavy lens fog, pitch
  darkness, or ambiguous shadow requiring human/burst review.

Visibility tags:
- **`YES`**: Subject clearly visible with diagnostic features.
- **`PARTIAL`**: Edge sliver, occluded behind vegetation, heavy motion blur, or
  distant.
- **`NO`**: No subject clearly discernible (`Ghost`, or `low`-confidence guess
  in closed-set wildlife-only evals with no `Ghost` class).

## 7. Label Formatting (Open-Vocabulary & Rubric Modes)
- Always use single clean tokens — **no slashes (`/`), no spaces, no trailing
  parenthetical common names** (put common names in `notes` instead).
- Standardize wildlife labels to **`Genus-species`** Latin binomials (following
  ASM Mammal Diversity Database & IOC/Clements bird taxonomy, e.g.
  `Prionailurus-viverrinus`, `Amaurornis-phoenicurus`, `Varanus-salvator`).
- Use exact non-wildlife tokens: `Ghost`, `Homo-sapiens`, `Vehicle`.
- If a subject is clearly present but cannot be resolved to species, use the
  lowest confident taxon (`Rodentia`, `Chiroptera`, `Anura`, `Corvus-sp`,
  `Aves-unknown`, `Mammalia`) with `confidence: "medium"` or `"low"`.
- In closed-rubric production mode, if an unmistakable species is **not** on
  the checklist, prefix it as `other:<Genus-species>` instead of forcing an
  incorrect checklist label.
