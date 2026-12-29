#!/usr/bin/env python3
"""
Strictly blind evaluation scorer for camera-trap-classifier runs.
Compares predictions.csv against manifest_private.csv.
Pure Python 3 standard library only.

Usage:
  python3 evaluate.py --run-dir ./eval_site1 [--label-map region.synonyms.json]
"""
import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import taxonomy


def compute_macro_f1(y_true, y_pred):
    classes = sorted(set(y_true))
    f1s = []
    for c in classes:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == c and p == c)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != c and p == c)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == c and p != c)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        f1s.append(f1)
    return (sum(f1s) / len(f1s)) if f1s else 0.0


def main():
    ap = argparse.ArgumentParser(description="Score blind predictions against manifest_private.csv.")
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--label-map", type=Path, action="append", default=[],
                    help="Optional JSON synonym/alias map(s) for canonical evaluation.")
    ap.add_argument("--no-normalize", action="store_true", help="Compare exact raw strings without taxonomy normalization.")
    args = ap.parse_args()

    run_dir = args.run_dir.resolve()
    priv_path = run_dir / "manifest_private.csv"
    pred_path = run_dir / "predictions.csv"
    if not priv_path.exists():
        print(f"ERROR: Missing {priv_path}", file=sys.stderr)
        sys.exit(1)
    if not pred_path.exists():
        print(f"ERROR: Missing {pred_path} (run finalize.py first).", file=sys.stderr)
        sys.exit(1)

    synonyms = {} if args.no_normalize else taxonomy.load_synonyms(args.label_map)

    def norm(lbl: str) -> str:
        if not lbl:
            return ""
        return lbl.strip() if args.no_normalize else taxonomy.normalize_label(lbl, synonyms=synonyms)[0]

    truth = {}
    with open(priv_path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("true_label"):
                truth[r["anon_id"]] = norm(r["true_label"])

    if not truth:
        print("ERROR: No true_label values found in manifest_private.csv (was prepare.py run with --labeled?).", file=sys.stderr)
        sys.exit(1)

    preds = {}
    with open(pred_path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            preds[r["anon_id"]] = r

    ids = sorted(set(truth) & set(preds))
    if not ids:
        print("ERROR: 0 overlapping anon_ids between manifest_private.csv and predictions.csv.", file=sys.stderr)
        sys.exit(1)

    missing = len(set(truth) - set(preds))
    if missing:
        print(f"WARN: {missing} labeled images missing from predictions.csv\n")

    y_true = [truth[k] for k in ids]
    y_raw = [norm(preds[k]["predicted_label"]) for k in ids]
    y_fin = [norm(preds[k].get("final_label") or preds[k]["predicted_label"]) for k in ids]

    raw_cor = sum(1 for t, p in zip(y_true, y_raw) if t == p)
    fin_cor = sum(1 for t, p in zip(y_true, y_fin) if t == p)
    burst_changed_n = sum(1 for k in ids if str(preds[k].get("burst_changed", "")).lower() == "true")

    raw_mf1 = compute_macro_f1(y_true, y_raw)
    fin_mf1 = compute_macro_f1(y_true, y_fin)

    print(f"=== BLIND EVALUATION ({len(ids)} images, {len(set(y_true))} classes) ===")
    print(f"Raw zero-shot accuracy : {raw_cor}/{len(ids)} = {100*raw_cor/len(ids):.2f}%  (Macro-F1: {100*raw_mf1:.1f}%)")
    if burst_changed_n > 0 or fin_cor != raw_cor:
        delta = 100 * (fin_cor - raw_cor) / len(ids)
        print(f"Final (burst/reviewed) : {fin_cor}/{len(ids)} = {100*fin_cor/len(ids):.2f}%  ({delta:+.2f} pp, {burst_changed_n} burst-updated, Macro-F1: {100*fin_mf1:.1f}%)")

    # Multi-label recall if secondary_labels present
    has_sec = any(preds[k].get("secondary_labels") for k in ids)
    if has_sec:
        ml_cor = 0
        for k, t, p in zip(ids, y_true, y_fin):
            secs = [norm(x) for x in (preds[k].get("secondary_labels") or "").split(";") if x.strip()]
            if t == p or t in secs:
                ml_cor += 1
        print(f"Multi-label recall     : {ml_cor}/{len(ids)} = {100*ml_cor/len(ids):.2f}%  (true in primary U secondary)")

    # Wildlife-only
    wild_idx = [i for i, t in enumerate(y_true) if not taxonomy.is_non_wildlife(t, synonyms)]
    if wild_idx and len(wild_idx) < len(ids):
        w_raw = sum(1 for i in wild_idx if y_raw[i] == y_true[i])
        w_fin = sum(1 for i in wild_idx if y_fin[i] == y_true[i])
        print(f"Wildlife-only ({len(wild_idx):5d})  : raw={100*w_raw/len(wild_idx):.2f}% | final={100*w_fin/len(wild_idx):.2f}%")

    # Empty (Ghost) binary detection metrics
    ghost_gt = [i for i, t in enumerate(y_true) if taxonomy.is_empty_label(t, synonyms)]
    if ghost_gt:
        tp = sum(1 for t, p in zip(y_true, y_fin) if taxonomy.is_empty_label(t, synonyms) and taxonomy.is_empty_label(p, synonyms))
        fp = sum(1 for t, p in zip(y_true, y_fin) if not taxonomy.is_empty_label(t, synonyms) and taxonomy.is_empty_label(p, synonyms))
        fn = sum(1 for t, p in zip(y_true, y_fin) if taxonomy.is_empty_label(t, synonyms) and not taxonomy.is_empty_label(p, synonyms))
        g_prec = tp / (tp + fp) if (tp + fp) else 0.0
        g_rec = tp / (tp + fn) if (tp + fn) else 0.0
        g_f1 = (2 * g_prec * g_rec / (g_prec + g_rec)) if (g_prec + g_rec) else 0.0
        wild_fn_to_ghost = sum(1 for i in wild_idx if taxonomy.is_empty_label(y_fin[i], synonyms))
        print("\n=== EMPTY (GHOST) DETECTION (final_label) ===")
        print(f"  Ghost Precision : {tp}/{tp+fp} = {100*g_prec:.1f}%")
        print(f"  Ghost Recall    : {tp}/{tp+fn} = {100*g_rec:.1f}%  (F1: {100*g_f1:.1f}%)")
        if wild_idx:
            print(f"  Wildlife -> Ghost FN rate: {wild_fn_to_ghost}/{len(wild_idx)} = {100*wild_fn_to_ghost/len(wild_idx):.2f}%")

    print("\n=== CONFIDENCE ROUTING (raw vs final) ===")
    for c in ("high", "medium", "low"):
        sub = [i for i, k in enumerate(ids) if preds[k]["confidence"] == c]
        if sub:
            rc = sum(1 for i in sub if y_raw[i] == y_true[i])
            fc = sum(1 for i in sub if y_fin[i] == y_true[i])
            print(f"  {c:8s}: raw={rc:5d}/{len(sub):5d} ({100*rc/len(sub):5.1f}%) | final={fc:5d}/{len(sub):5d} ({100*fc/len(sub):5.1f}%)  [{100*len(sub)/len(ids):5.1f}% of imgs]")
    hi_sub = [i for i, k in enumerate(ids) if preds[k]["confidence"] == "high"]
    hi_fin_cor = sum(1 for i in hi_sub if y_fin[i] == y_true[i])
    rev_n = len(ids) - len(hi_sub)
    hitl = 100 * (hi_fin_cor + rev_n) / len(ids)
    print(f"  -> Auto-accept high ({100*len(hi_sub)/len(ids):.1f}%) + manual review med/low ({100*rev_n/len(ids):.1f}%) => {hitl:.2f}% ceiling")

    ptot = Counter()
    pcor = Counter()
    conf_m = defaultdict(Counter)
    for t, p in zip(y_true, y_fin):
        ptot[t] += 1
        conf_m[t][p] += 1
        if t == p:
            pcor[t] += 1

    print("\n=== PER-CLASS ACCURACY (final_label) ===")
    for cls, n in ptot.most_common():
        print(f"  {cls:34s} {pcor[cls]:5d}/{n:5d} = {100*pcor[cls]/n:5.1f}%")

    print("\n=== TOP 15 CONFUSIONS (true -> pred) ===")
    errs = Counter()
    for t, cnts in conf_m.items():
        for p, cnt in cnts.items():
            if t != p:
                errs[(t, p)] = cnt
    for (t, p), cnt in errs.most_common(15):
        print(f"  {t:28s} -> {p:28s} : {cnt}")


if __name__ == "__main__":
    main()
