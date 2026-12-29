#!/usr/bin/env python3
"""
Validate a single batch prediction JSON file against batches_manifest.json.
Pure Python 3 standard library only.

Usage:
  python3 validate_batch.py --run-dir ./run_site1 --batch 1 [--allowed-labels labels.txt] [--allow-other-prefix] [--json]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import taxonomy

VALID_VIS = {"YES", "PARTIAL", "NO"}
VALID_CONF = {"high", "medium", "low"}


def main():
    ap = argparse.ArgumentParser(description="Validate a completed batch JSON file.")
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--batch", type=int, required=True)
    ap.add_argument("--allowed-labels", type=Path, help="Optional newline-separated file of exact allowed labels.")
    ap.add_argument("--allow-other-prefix", action="store_true",
                    help="Allow 'other:<Genus-species>' labels even when --allowed-labels is set.")
    ap.add_argument("--json", action="store_true", help="Output machine-readable JSON validation report.")
    args = ap.parse_args()

    run_dir = args.run_dir.resolve()
    bm = json.loads((run_dir / "batches_manifest.json").read_text(encoding="utf-8"))
    batch_lookup = {b["batch_num"]: b["items"] for b in bm["batches"]}
    if args.batch not in batch_lookup:
        print(f"ERROR: Batch {args.batch} not found in manifest.", file=sys.stderr)
        sys.exit(1)

    expected = {item["anon_id"] for item in batch_lookup[args.batch]}
    bp = run_dir / "batches" / f"batch_{args.batch:04d}.json"
    if not bp.exists():
        print(f"ERROR: Missing batch file {bp}", file=sys.stderr)
        sys.exit(1)

    allowed = None
    if args.allowed_labels:
        allowed = {line.strip() for line in args.allowed_labels.read_text(encoding="utf-8").splitlines() if line.strip()}

    try:
        raw = json.loads(bp.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        msg = f"Corrupt JSON in {bp.name}: {e}"
        if args.json:
            print(json.dumps({"ok": False, "errors": [msg], "warnings": [], "missing": sorted(expected)}))
        else:
            print(f"INVALID batch {args.batch:04d}: {msg}")
        sys.exit(1)

    rows = raw["predictions"] if isinstance(raw, dict) and "predictions" in raw else raw
    if not isinstance(rows, list):
        msg = "Batch JSON must be a list or {\"predictions\": [...]}"
        if args.json:
            print(json.dumps({"ok": False, "errors": [msg], "warnings": [], "missing": sorted(expected)}))
        else:
            print(f"INVALID batch {args.batch:04d}: {msg}")
        sys.exit(1)

    errors = []
    warnings = []
    seen = set()
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            errors.append(f"row {i}: not a JSON object")
            continue
        raw_aid = r.get("anon_id")
        if not isinstance(raw_aid, str):
            errors.append(f"row {i}: anon_id must be a string")
            continue
        aid = raw_aid.strip()
        if aid not in expected:
            errors.append(f"row {i}: unexpected anon_id '{aid}'")
        elif aid in seen:
            errors.append(f"row {i}: duplicate anon_id '{aid}'")
        else:
            seen.add(aid)

        vis = r.get("visibility")
        if not isinstance(vis, str) or vis not in VALID_VIS:
            errors.append(f"{aid}: invalid visibility {vis!r}")

        conf = r.get("confidence")
        if not isinstance(conf, str) or conf.lower() not in VALID_CONF:
            errors.append(f"{aid}: invalid confidence {conf!r}")

        raw_lbl = r.get("predicted_label")
        if not isinstance(raw_lbl, str) or not raw_lbl.strip():
            errors.append(f"{aid}: predicted_label must be a non-empty string")
            lbl = ""
        else:
            lbl = raw_lbl.strip()
            if "/" in lbl:
                errors.append(f"{aid}: predicted_label '{lbl}' contains '/' (pick one label)")
            if allowed is not None and lbl not in allowed:
                if args.allow_other_prefix and lbl.lower().startswith("other:") and len(lbl) > 6:
                    pass
                else:
                    errors.append(f"{aid}: label '{lbl}' not in allowed set")

        if lbl and taxonomy.is_empty_label(lbl) and vis == "YES":
            warnings.append(f"{aid}: Ghost/empty label paired with visibility='YES'")

        # Optional secondary_labels validation
        sec = r.get("secondary_labels")
        if sec is not None:
            if not isinstance(sec, list) or not all(isinstance(x, str) and x.strip() for x in sec):
                errors.append(f"{aid}: secondary_labels must be a list of non-empty strings")
            else:
                sec_clean = [x.strip() for x in sec]
                if lbl in sec_clean:
                    errors.append(f"{aid}: secondary_labels duplicates predicted_label '{lbl}'")
                if any(taxonomy.is_empty_label(x) for x in sec_clean):
                    errors.append(f"{aid}: secondary_labels must not contain Ghost/empty")

        # Optional individual_count validation
        cnt = r.get("individual_count")
        if cnt is not None:
            if not isinstance(cnt, int) or isinstance(cnt, bool) or cnt < 0:
                errors.append(f"{aid}: individual_count must be a non-negative integer")

    missing = sorted(expected - seen)
    if missing:
        errors.append(f"missing {len(missing)} anon_id(s)")

    if args.json:
        print(json.dumps({
            "ok": len(errors) == 0,
            "batch": args.batch,
            "valid_count": len(seen),
            "expected_count": len(expected),
            "missing": missing,
            "errors": errors,
            "warnings": warnings,
        }, indent=2))
        sys.exit(0 if not errors else 1)

    if warnings:
        for w in warnings[:10]:
            print(f"WARN: {w}", file=sys.stderr)

    if errors:
        print(f"INVALID batch {args.batch:04d} ({len(errors)} error(s)):")
        for e in errors[:20]:
            print(f"  - {e}")
        if missing:
            print(f"  Missing IDs: {' '.join(missing)}")
        sys.exit(1)

    print(f"OK batch {args.batch:04d}: {len(seen)}/{len(expected)} valid predictions")


if __name__ == "__main__":
    main()
