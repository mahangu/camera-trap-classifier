#!/usr/bin/env python3
"""
Merge batch JSONs, normalize taxonomy, apply camera-scoped bounded burst grouping,
auto-sort high-confidence frames, build an interactive review.html contact sheet,
and apply human overrides back to predictions.csv + sorted/.

Pure Python 3 standard library only (zero third-party dependencies).

Usage:
  python3 finalize.py --run-dir ./run_site1 --burst-window 10 --burst-max-span 30 --sort-mode hardlink
  python3 finalize.py --run-dir ./run_site1 --apply-overrides ./reviewed_overrides.csv --sort-mode hardlink
"""
import argparse
import csv
import datetime
import html
import json
import os
import re
import shutil
import sys
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import taxonomy

WIN_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def parse_iso_ts(ts_str: str):
    if not ts_str:
        return None
    try:
        return datetime.datetime.fromisoformat(ts_str.strip())
    except ValueError:
        return None


def cross_os_basename(path_str: str) -> str:
    return re.split(r"[/\\]", str(path_str).rstrip("/\\"))[-1]


def safe_folder_name(label: str, sorted_root: Path) -> Path:
    s = re.sub(r"[^\w\-. ]+", "_", label.strip())
    s = s.replace("..", "_").strip(". ")
    if not s or s.upper() in WIN_RESERVED:
        s = f"_{s}" if s else "unknown"
    target = (sorted_root / s).resolve()
    root_res = sorted_root.resolve()
    try:
        target.relative_to(root_res)
    except ValueError:
        target = (root_res / "unknown").resolve()
    return target


def link_or_copy(src: Path, dst: Path, mode: str):
    if dst.exists() or mode == "none":
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if mode == "hardlink":
        try:
            os.link(src, dst)
            return
        except OSError:
            pass
    if mode == "symlink":
        try:
            os.symlink(src.resolve(), dst)
            return
        except OSError:
            pass
    shutil.copy2(src, dst)


def apply_events_and_bursts(
    rows: list,
    window_sec: int,
    max_span_sec: int,
    event_gap_sec: int,
    trust_burst: bool,
    assume_single_camera: bool,
    synonyms: dict,
):
    """
    Camera-scoped ecological event grouping + tight bounded trigger-burst propagation.
    - event_id: groups frames within event_gap_sec per camera (never alters labels).
    - burst_id: groups consecutive frames within window_sec AND total span <= max_span_sec per camera.
    - Propagation rules:
        * Never propagates across different cameras.
        * Skips mixed-species bursts or ties (burst_ambiguous=True).
        * Propagates ONLY into low/medium NO/PARTIAL frames, OR Ghost frames bracketed
          by the same high-confidence species before & after within the burst.
        * Any burst-changed frame is downgraded to confidence='medium' (routed to needs_review)
          unless --trust-burst-propagation is explicitly passed.
    """
    # Safety check: if camera_id is missing across multiple distinct parent folders
    no_cam_parents = {
        str(Path(r["original_path"]).parent)
        for r in rows
        if not r.get("camera_id") and r.get("timestamp")
    }
    if window_sec > 0 and len(no_cam_parents) > 1 and not assume_single_camera:
        # Check if parent folders look like species folders vs camera folders
        print(
            f"WARN: {len(no_cam_parents)} distinct parent directories have blank camera_id. "
            f"Pass --assume-single-camera if all photos are from one camera station, or set "
            f"--camera-id-from in prepare.py. Skipping cross-directory burst propagation.",
            file=sys.stderr,
        )
        window_sec = 0

    for r in rows:
        r["event_id"] = ""
        r["burst_id"] = ""
        r["burst_size"] = 1
        r["burst_label"] = r["predicted_label"]
        r["burst_changed"] = False
        r["burst_ambiguous"] = False
        r["burst_context"] = ""

    by_cam = defaultdict(list)
    for r in rows:
        dt = parse_iso_ts(r.get("timestamp", ""))
        if dt is not None:
            cam = r.get("camera_id") or "__single__"
            by_cam[cam].append((dt, r))

    event_seq = 0
    burst_seq = 0
    changed = 0

    for cam in sorted(by_cam):
        timed = sorted(by_cam[cam], key=lambda x: (x[0], x[1]["anon_id"]))

        # 1. Ecological events (never alters labels)
        prev_dt = None
        for dt, r in timed:
            if prev_dt is None or (dt - prev_dt).total_seconds() > event_gap_sec:
                event_seq += 1
            r["event_id"] = f"E{event_seq:05d}"
            prev_dt = dt

        if window_sec <= 0:
            continue

        # 2. Bounded trigger bursts
        bursts = []
        cur = []
        start_dt = None
        prev_dt = None
        for dt, r in timed:
            if (
                prev_dt is None
                or (dt - prev_dt).total_seconds() > window_sec
                or (dt - start_dt).total_seconds() > max_span_sec
            ):
                if cur:
                    bursts.append(cur)
                cur = [(dt, r)]
                start_dt = dt
            else:
                cur.append((dt, r))
            prev_dt = dt
        if cur:
            bursts.append(cur)

        for group in bursts:
            burst_seq += 1
            bid = f"B{burst_seq:05d}"
            hi_animals = Counter(
                r["predicted_label"]
                for _, r in group
                if r["confidence"] == "high" and not taxonomy.is_empty_label(r["predicted_label"], synonyms)
            )
            distinct_hi = list(hi_animals.keys())
            ambiguous = len(distinct_hi) > 1
            dominant = distinct_hi[0] if len(distinct_hi) == 1 else None

            # Precompute high-confidence indices for bracketing check
            dom_indices = [
                idx for idx, (_, rr) in enumerate(group)
                if dominant and rr["confidence"] == "high" and rr["predicted_label"] == dominant
            ]
            first_dom = dom_indices[0] if dom_indices else None
            last_dom = dom_indices[-1] if dom_indices else None

            ctx_summary = ", ".join(f"{k}×{v}" for k, v in hi_animals.most_common(3)) if hi_animals else "no high-conf animal"

            for idx, (_, r) in enumerate(group):
                r["burst_id"] = bid
                r["burst_size"] = len(group)
                r["burst_ambiguous"] = ambiguous
                r["burst_context"] = f"{bid} ({len(group)} frames: {ctx_summary})"
                if not dominant or ambiguous:
                    continue
                raw_lbl = r["predicted_label"]
                if raw_lbl == dominant:
                    continue
                is_empty = taxonomy.is_empty_label(raw_lbl, synonyms)
                is_bracketed = first_dom is not None and first_dom < idx < last_dom
                is_weak_uncertain = (
                    r["confidence"] in {"low", "medium"}
                    and r["visibility"] in {"NO", "PARTIAL"}
                )
                if is_weak_uncertain or (is_empty and is_bracketed):
                    r["burst_label"] = dominant
                    r["burst_changed"] = True
                    changed += 1
                    if not trust_burst and r["confidence"] == "high":
                        r["confidence"] = "medium"

    return changed


def write_review_html(run_dir: Path, review_rows: list, all_labels: list):
    """Generate a single-file local HTML contact sheet with IR sliders, shortcuts & localStorage."""
    # Sort review rows by timestamp/burst order for natural side-by-side triage
    sorted_review = sorted(review_rows, key=lambda r: (r.get("camera_id", ""), r.get("timestamp") or "9999", r["anon_id"]))

    labels_safe = (
        json.dumps(sorted(all_labels))
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    run_key = html.escape(run_dir.name, quote=True)

    cards = []
    for idx, r in enumerate(sorted_review):
        rel_posix = Path(r["review_img_path"]).relative_to(run_dir).as_posix()
        rel_url = html.escape(urllib.parse.quote(rel_posix, safe="/"), quote=True)
        aid = html.escape(r["anon_id"], quote=True)
        orig = html.escape(cross_os_basename(r["original_path"]), quote=True)
        pred = html.escape(r["final_label"], quote=True)
        raw_pred = html.escape(r["predicted_label"], quote=True)
        conf = html.escape(r["confidence"], quote=True)
        vis = html.escape(r["visibility"], quote=True)
        notes = html.escape(r["notes"])
        ts = html.escape(r.get("timestamp", ""))
        bctx = html.escape(r.get("burst_context", ""))
        bchanged = "true" if r.get("burst_changed") else "false"
        burst_badge = (
            f'<span class="badge burst">burst: {raw_pred} &rarr; {pred}</span>'
            if r.get("burst_changed")
            else ""
        )
        cards.append(f"""
        <div class="card" data-idx="{idx}" data-anon="{aid}" data-orig="{orig}" data-conf="{conf}" data-vis="{vis}" data-burst="{bchanged}" data-status="unreviewed" data-img="{rel_url}">
          <div class="img-wrap" onclick="openLightbox(this.closest('.card'))">
            <img src="{rel_url}" loading="lazy" alt="{aid}">
          </div>
          <div class="meta">
            <div class="title">
              <strong>{orig}</strong>
              <span class="badge {conf}">{conf}</span>
              <span class="badge vis">{vis}</span>
              <span class="badge st-badge">unreviewed</span>
              {burst_badge}
            </div>
            <div class="sub">{aid}{(' · ' + ts) if ts else ''}{(' · ' + bctx) if bctx else ''}</div>
            <div class="notes">{notes}</div>
            <div class="controls">
              <input list="species-list" class="lbl-input" value="{pred}" data-orig-pred="{raw_pred}" oninput="markEdited(this)">
              <button type="button" class="btn-sm ok" onclick="markConfirmed(this.closest('.card'))">OK</button>
              <button type="button" class="btn-sm ghost" onclick="quickSet(this.closest('.card'),'Ghost')">Ghost</button>
            </div>
          </div>
        </div>""")

    empty_banner = (
        '<div class="empty">All images are high-confidence or already reviewed — nothing left in the review queue!</div>'
        if not sorted_review
        else ""
    )

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Camera-Trap Review Queue ({len(sorted_review)} images)</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #101113; color: #eef0f2; }}
  header {{ position: sticky; top: 0; z-index: 20; background: #17191d; border-bottom: 1px solid #2c3038; padding: 12px 20px; display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; }}
  .bar {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  button, select {{ background: #2563eb; color: #fff; border: none; padding: 7px 12px; border-radius: 6px; cursor: pointer; font-size: 13px; font-weight: 600; }}
  select {{ background: #232730; border: 1px solid #3a404c; font-weight: 500; }}
  button.sec {{ background: #2a2f3a; }}
  button:hover {{ filter: brightness(1.12); }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 14px; padding: 16px 20px; }}
  .card {{ background: #1a1c21; border: 2px solid #2b2f38; border-radius: 8px; overflow: hidden; display: flex; flex-direction: column; }}
  .card.active {{ border-color: #60a5fa; box-shadow: 0 0 0 2px rgba(96,165,250,0.3); }}
  .card[data-status="confirmed"] {{ border-color: #16a34a; }}
  .card[data-status="edited"] {{ border-color: #d97706; }}
  .card.hidden {{ display: none; }}
  .img-wrap {{ width: 100%; height: 230px; background: #000; display: flex; align-items: center; justify-content: center; cursor: zoom-in; }}
  .img-wrap img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
  .meta {{ padding: 10px 12px; font-size: 13px; display: flex; flex-direction: column; gap: 6px; }}
  .title {{ display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }}
  .sub {{ color: #9ca3af; font-size: 11px; }}
  .notes {{ color: #d1d5db; font-size: 12px; line-height: 1.35; }}
  .controls {{ display: flex; gap: 6px; margin-top: 2px; }}
  .lbl-input {{ flex: 1; padding: 6px 8px; border-radius: 4px; border: 1px solid #3f4552; background: #0d0e11; color: #fff; font-size: 13px; }}
  .btn-sm {{ padding: 5px 9px; font-size: 12px; }}
  .btn-sm.ok {{ background: #15803d; }}
  .btn-sm.ghost {{ background: #4b5563; }}
  .badge {{ font-size: 10px; padding: 2px 6px; border-radius: 4px; text-transform: uppercase; font-weight: 700; }}
  .badge.medium {{ background: #854d0e; color: #fef08a; }}
  .badge.low {{ background: #991b1b; color: #fecaca; }}
  .badge.vis {{ background: #374151; color: #e5e7eb; }}
  .badge.burst {{ background: #1e3a8a; color: #bfdbfe; text-transform: none; }}
  .badge.st-badge {{ background: #27272a; color: #a1a1aa; }}
  .card[data-status="confirmed"] .st-badge {{ background: #14532d; color: #bbf7d0; }}
  .card[data-status="edited"] .st-badge {{ background: #78350f; color: #fde68a; }}
  .empty {{ padding: 48px 20px; text-align: center; color: #9ca3af; font-size: 16px; }}
  #lightbox {{ display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.92); z-index: 100; flex-direction: column; }}
  #lightbox.open {{ display: flex; }}
  #lb-bar {{ padding: 10px 18px; background: #17191d; display: flex; gap: 16px; align-items: center; justify-content: space-between; font-size: 13px; }}
  #lb-img-box {{ flex: 1; display: flex; align-items: center; justify-content: center; overflow: hidden; padding: 10px; }}
  #lb-img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
  .keys {{ color: #9ca3af; font-size: 11px; }}
</style>
</head>
<body>
<header>
  <div>
    <h2 style="margin:0;font-size:17px;">Needs Human Review (<span id="prog">0/{len(sorted_review)}</span> reviewed)</h2>
    <div class="keys">Keys: <b>j/k</b> next/prev · <b>Enter</b> confirm · <b>g</b> Ghost · <b>h</b> Homo-sapiens · <b>v</b> Vehicle · <b>e</b> edit · <b>z</b> IR lightbox</div>
  </div>
  <div class="bar">
    <select id="flt-status" onchange="applyFilters()">
      <option value="all">Status: All</option>
      <option value="unreviewed">Unreviewed</option>
      <option value="confirmed">Confirmed</option>
      <option value="edited">Edited</option>
    </select>
    <select id="flt-conf" onchange="applyFilters()">
      <option value="all">Conf: All</option>
      <option value="low">low</option>
      <option value="medium">medium</option>
      <option value="burst">burst-updated</option>
    </select>
    <button type="button" class="sec" onclick="confirmVisible()">Confirm visible</button>
    <button type="button" onclick="exportCSV()">Export reviewed_overrides.csv</button>
  </div>
</header>
<datalist id="species-list"></datalist>
{empty_banner}
<div class="grid" id="grid">
{''.join(cards)}
</div>
<div id="lightbox">
  <div id="lb-bar">
    <span id="lb-title"></span>
    <div class="bar">
      <label>Brightness <input id="ir-b" type="range" min="50" max="260" value="100" oninput="updateFilter()"></label>
      <label>Contrast <input id="ir-c" type="range" min="50" max="260" value="100" oninput="updateFilter()"></label>
      <button type="button" class="sec" onclick="resetFilter()">Reset IR</button>
      <button type="button" onclick="closeLightbox()">Close (Esc/z)</button>
    </div>
  </div>
  <div id="lb-img-box" onclick="closeLightbox()"><img id="lb-img" src="" onclick="event.stopPropagation()"></div>
</div>
<script>
const STORAGE_KEY = 'ctc_review_{run_key}';
const labels = {labels_safe};
const dl = document.getElementById('species-list');
labels.forEach(l => {{ const o = document.createElement('option'); o.value = l; dl.appendChild(o); }});
const cards = Array.from(document.querySelectorAll('.card'));
let activeIdx = 0;

function saveState() {{
  const state = {{}};
  cards.forEach(c => {{
    state[c.dataset.anon] = {{ status: c.dataset.status, val: c.querySelector('.lbl-input').value }};
  }});
  try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); }} catch (e) {{}}
  updateProgress();
}}
function loadState() {{
  try {{
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    const state = JSON.parse(raw);
    cards.forEach(c => {{
      const s = state[c.dataset.anon];
      if (s) {{
        c.querySelector('.lbl-input').value = s.val;
        setStatus(c, s.status, false);
      }}
    }});
  }} catch (e) {{}}
}}
function setStatus(c, st, persist=true) {{
  c.dataset.status = st;
  c.querySelector('.st-badge').textContent = st;
  if (persist) saveState();
}}
function updateProgress() {{
  const done = cards.filter(c => c.dataset.status !== 'unreviewed').length;
  document.getElementById('prog').textContent = done + '/' + cards.length;
}}
function setActive(idx) {{
  const vis = cards.filter(c => !c.classList.contains('hidden'));
  if (!vis.length) return;
  cards.forEach(c => c.classList.remove('active'));
  activeIdx = Math.max(0, Math.min(idx, vis.length - 1));
  vis[activeIdx].classList.add('active');
  vis[activeIdx].scrollIntoView({{ block: 'nearest', behavior: 'smooth' }});
}}
function markEdited(inp) {{
  setStatus(inp.closest('.card'), 'edited');
}}
function markConfirmed(c) {{
  if (!c) return;
  const inp = c.querySelector('.lbl-input');
  setStatus(c, inp.value.trim() === inp.dataset.origPred ? 'confirmed' : 'edited');
  setActive(activeIdx + 1);
}}
function quickSet(c, val) {{
  if (!c) return;
  c.querySelector('.lbl-input').value = val;
  setStatus(c, 'edited');
  setActive(activeIdx + 1);
}}
function confirmVisible() {{
  cards.filter(c => !c.classList.contains('hidden') && c.dataset.status === 'unreviewed').forEach(c => setStatus(c, 'confirmed', false));
  saveState();
}}
function applyFilters() {{
  const fst = document.getElementById('flt-status').value;
  const fcf = document.getElementById('flt-conf').value;
  cards.forEach(c => {{
    const okSt = fst === 'all' || c.dataset.status === fst;
    const okCf = fcf === 'all' || (fcf === 'burst' ? c.dataset.burst === 'true' : c.dataset.conf === fcf);
    c.classList.toggle('hidden', !(okSt && okCf));
  }});
  setActive(0);
}}
function openLightbox(c) {{
  if (!c) return;
  document.getElementById('lb-img').src = c.dataset.img;
  document.getElementById('lb-title').textContent = c.dataset.orig + ' (' + c.dataset.anon + ') — ' + c.querySelector('.lbl-input').value;
  document.getElementById('lightbox').classList.add('open');
  updateFilter();
}}
function closeLightbox() {{ document.getElementById('lightbox').classList.remove('open'); }}
function updateFilter() {{
  const b = document.getElementById('ir-b').value;
  const ct = document.getElementById('ir-c').value;
  document.getElementById('lb-img').style.filter = 'brightness(' + b + '%) contrast(' + ct + '%)';
}}
function resetFilter() {{ document.getElementById('ir-b').value = 100; document.getElementById('ir-c').value = 100; updateFilter(); }}
document.addEventListener('keydown', e => {{
  const lb = document.getElementById('lightbox').classList.contains('open');
  if (e.key === 'Escape' && lb) {{ closeLightbox(); return; }}
  if (document.activeElement && document.activeElement.tagName === 'INPUT') {{
    if (e.key === 'Enter') {{ document.activeElement.blur(); markConfirmed(document.activeElement.closest('.card')); }}
    return;
  }}
  const vis = cards.filter(c => !c.classList.contains('hidden'));
  const cur = vis[activeIdx];
  if (e.key === 'j' || e.key === 'ArrowRight') setActive(activeIdx + 1);
  else if (e.key === 'k' || e.key === 'ArrowLeft') setActive(activeIdx - 1);
  else if (e.key === 'Enter') markConfirmed(cur);
  else if (e.key === 'g') quickSet(cur, 'Ghost');
  else if (e.key === 'h') quickSet(cur, 'Homo-sapiens');
  else if (e.key === 'v') quickSet(cur, 'Vehicle');
  else if (e.key === 'e' && cur) {{ e.preventDefault(); cur.querySelector('.lbl-input').focus(); cur.querySelector('.lbl-input').select(); }}
  else if (e.key === 'z') {{ lb ? closeLightbox() : openLightbox(cur); }}
}});
function exportCSV() {{
  const rows = [['anon_id','original_filename','original_pred','reviewed_label','review_status']];
  cards.forEach(c => {{
    const inp = c.querySelector('.lbl-input');
    rows.push([c.dataset.anon, c.dataset.orig, inp.dataset.origPred, inp.value.trim(), c.dataset.status]);
  }});
  const csv = '\\ufeff' + rows.map(r => r.map(v => '"' + String(v).replace(/"/g, '""') + '"').join(',')).join('\\n');
  const blob = new Blob([csv], {{type: 'text/csv;charset=utf-8'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'reviewed_overrides.csv';
  a.click();
}}
loadState();
updateProgress();
if (cards.length) setActive(0);
</script>
</body>
</html>"""
    (run_dir / "review.html").write_text(page, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Merge batch predictions, normalize taxonomy, apply burst grouping & human overrides.")
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--synonyms", type=Path, action="append", default=[],
                    help="Optional regional/custom synonyms JSON file(s).")
    ap.add_argument("--no-normalize", action="store_true", help="Disable canonical taxonomy normalization.")
    ap.add_argument("--burst-window", type=int, default=10,
                    help="Camera-scoped inter-frame burst gap in seconds (0 to disable, default: 10).")
    ap.add_argument("--burst-max-span", type=int, default=30,
                    help="Maximum total duration of a burst in seconds to prevent chaining (default: 30).")
    ap.add_argument("--event-gap", type=int, default=300,
                    help="Ecological event grouping gap in seconds (never alters labels, default: 300).")
    ap.add_argument("--trust-burst-propagation", action="store_true",
                    help="Keep burst-propagated frames at high confidence instead of routing to needs_review.")
    ap.add_argument("--assume-single-camera", action="store_true",
                    help="Allow burst grouping when camera_id is blank across multiple folders.")
    ap.add_argument("--apply-overrides", type=Path,
                    help="Apply reviewed_overrides.csv exported from review.html back to predictions.csv & sorted/.")
    ap.add_argument("--apply-all-overrides", action="store_true",
                    help="With --apply-overrides, apply even rows marked 'unreviewed'.")
    ap.add_argument("--sort-mode", choices=["hardlink", "symlink", "copy", "none"], default="hardlink")
    ap.add_argument("--multi-sort", choices=["primary", "all"], default="primary",
                    help="Sort into primary species folder only, or into primary + all secondary_labels folders.")
    args = ap.parse_args()

    run_dir = args.run_dir.resolve()
    private_csv = run_dir / "manifest_private.csv"
    batches_dir = run_dir / "batches"
    synonyms = {} if args.no_normalize else taxonomy.load_synonyms(args.synonyms)

    meta = {}
    with open(private_csv, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            meta[r["anon_id"]] = r

    merged = {}
    alias_log = Counter()
    for bp in sorted(batches_dir.glob("batch_*.json")):
        try:
            raw = json.loads(bp.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            print(f"ERROR: Corrupt JSON in {bp}: {e}", file=sys.stderr)
            sys.exit(1)
        rows_raw = raw["predictions"] if isinstance(raw, dict) and isinstance(raw.get("predictions"), list) else raw
        if not isinstance(rows_raw, list):
            print(f"ERROR: {bp} must contain a list or {{\"predictions\": [...]}}", file=sys.stderr)
            sys.exit(1)
        for r in rows_raw:
            if not isinstance(r, dict):
                continue
            raw_aid = r.get("anon_id")
            if not isinstance(raw_aid, str):
                continue
            aid = raw_aid.strip()
            if aid not in meta:
                continue
            raw_lbl = r.get("predicted_label")
            if not isinstance(raw_lbl, str) or not raw_lbl.strip():
                continue
            raw_lbl = raw_lbl.strip()
            if args.no_normalize:
                norm_lbl, out_of_rubric, aliased = raw_lbl, False, False
            else:
                norm_lbl, out_of_rubric, aliased = taxonomy.normalize_label(raw_lbl, synonyms=synonyms)
                if aliased:
                    alias_log[(raw_lbl, norm_lbl)] += 1

            sec_raw = r.get("secondary_labels") or []
            sec_norm = []
            if isinstance(sec_raw, list):
                for s in sec_raw:
                    if isinstance(s, str) and s.strip():
                        sn = s.strip() if args.no_normalize else taxonomy.normalize_label(s, synonyms=synonyms)[0]
                        if sn and sn != norm_lbl and sn not in sec_norm:
                            sec_norm.append(sn)

            vis = r.get("visibility") if isinstance(r.get("visibility"), str) else "YES"
            conf = r.get("confidence").lower() if isinstance(r.get("confidence"), str) else "medium"
            if conf not in {"high", "medium", "low"}:
                conf = "medium"
            notes_v = r.get("notes")
            notes = notes_v.replace("\n", " ").strip() if isinstance(notes_v, str) else ""
            ind_cnt = r.get("individual_count")
            if not isinstance(ind_cnt, int) or isinstance(ind_cnt, bool):
                ind_cnt = 0 if taxonomy.is_empty_label(norm_lbl, synonyms) else 1

            merged[aid] = {
                "anon_id": aid,
                "original_path": meta[aid]["original_path"],
                "staged_path": meta[aid]["staged_path"],
                "camera_id": meta[aid].get("camera_id", ""),
                "timestamp": meta[aid].get("timestamp", ""),
                "visibility": vis,
                "raw_predicted_label": raw_lbl,
                "predicted_label": norm_lbl,
                "out_of_rubric": out_of_rubric,
                "secondary_labels": sec_norm,
                "individual_count": ind_cnt,
                "confidence": conf,
                "review_status": "unreviewed",
                "reviewed_label": "",
                "notes": notes,
            }

    if not merged:
        print("ERROR: 0 valid predictions found across batches/.", file=sys.stderr)
        sys.exit(1)

    missing = sorted(set(meta) - set(merged))
    if missing:
        print(f"WARN: {len(missing)}/{len(meta)} images missing predictions: {missing[:10]}", file=sys.stderr)

    rows = [merged[k] for k in sorted(merged)]
    n_burst_changed = apply_events_and_bursts(
        rows,
        window_sec=args.burst_window,
        max_span_sec=args.burst_max_span,
        event_gap_sec=args.event_gap,
        trust_burst=args.trust_burst_propagation,
        assume_single_camera=args.assume_single_camera,
        synonyms=synonyms,
    )
    for r in rows:
        r["final_label"] = r["burst_label"] if args.burst_window > 0 else r["predicted_label"]

    # Apply human overrides if provided (closes the human-in-the-loop workflow)
    applied_overrides = 0
    if args.apply_overrides:
        with open(args.apply_overrides, encoding="utf-8-sig", newline="") as f:
            for ov in csv.DictReader(f):
                aid = (ov.get("anon_id") or "").strip()
                st = (ov.get("review_status") or "edited").strip().lower()
                rlbl = (ov.get("reviewed_label") or "").strip()
                if aid not in merged or not rlbl:
                    continue
                if st not in {"confirmed", "edited"} and not args.apply_all_overrides:
                    continue
                if not args.no_normalize:
                    rlbl = taxonomy.normalize_label(rlbl, synonyms=synonyms)[0]
                rec = merged[aid]
                rec["review_status"] = st if st in {"confirmed", "edited"} else "confirmed"
                rec["reviewed_label"] = rlbl
                rec["final_label"] = rlbl
                applied_overrides += 1

    # Compute privacy flag (has_human)
    for r in rows:
        all_t = [r["final_label"]] + list(r["secondary_labels"])
        r["has_human"] = any(
            taxonomy.normalize_label(t, synonyms=synonyms)[0] == taxonomy.HUMAN_CANONICAL
            for t in all_t
        )

    out_csv = run_dir / "predictions.csv"
    fields = [
        "anon_id", "original_path", "camera_id", "timestamp", "visibility",
        "raw_predicted_label", "predicted_label", "out_of_rubric",
        "secondary_labels", "individual_count", "has_human", "confidence",
        "event_id", "burst_id", "burst_size", "burst_label", "burst_changed",
        "burst_ambiguous", "review_status", "reviewed_label", "final_label", "notes",
    ]
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            out_r = dict(r)
            out_r["secondary_labels"] = ";".join(r["secondary_labels"])
            w.writerow({k: out_r.get(k, "") for k in fields})

    # Cleanly rebuild sorted/ and needs_review/ so re-runs never leave stale duplicates
    sorted_dir = run_dir / "sorted"
    review_dir = run_dir / "needs_review"
    review_rows = []
    all_labels = sorted({r["final_label"] for r in rows} | {s for r in rows for s in r["secondary_labels"]})

    if args.sort_mode != "none":
        for d in (sorted_dir, review_dir):
            if d.exists():
                shutil.rmtree(d)
        sorted_dir.mkdir(parents=True, exist_ok=True)
        review_dir.mkdir(parents=True, exist_ok=True)

        for r in rows:
            src = Path(r["original_path"])
            if not src.exists():
                src = Path(r["staged_path"])
            out_name = f"{Path(r['anon_id']).stem}__{cross_os_basename(r['original_path'])}"
            is_auto_accepted = (r["confidence"] == "high") or (r["review_status"] in {"confirmed", "edited"})
            if is_auto_accepted:
                target_labels = [r["final_label"]]
                if args.multi_sort == "all":
                    target_labels.extend(r["secondary_labels"])
                for lbl in target_labels:
                    dst = safe_folder_name(lbl, sorted_dir) / out_name
                    link_or_copy(src, dst, args.sort_mode)
            else:
                dst = review_dir / out_name
                link_or_copy(src, dst, args.sort_mode)
                r["review_img_path"] = str(dst)
                review_rows.append(r)

        write_review_html(run_dir, review_rows, all_labels)

    auto_n = sum(1 for r in rows if r["confidence"] == "high" or r["review_status"] in {"confirmed", "edited"})
    rev_n = len(rows) - auto_n
    human_n = sum(1 for r in rows if r["has_human"])
    print(f"Merged {len(rows)}/{len(meta)} predictions -> {out_csv}")
    if alias_log:
        print(f"Taxonomy normalizations : {sum(alias_log.values())} label(s) across {len(alias_log)} alias(es)")
        for (raw_l, norm_l), cnt in alias_log.most_common(10):
            print(f"  {raw_l} -> {norm_l} ({cnt})")
    print(f"Burst propagation ({args.burst_window}s/{args.burst_max_span}s): {n_burst_changed} frame(s) updated")
    if args.apply_overrides:
        print(f"Applied human overrides : {applied_overrides} frame(s)")
    print(f"Auto-sorted (high/rev)  : {auto_n} ({100.0*auto_n/len(rows):.1f}%)")
    print(f"Needs review (med/low)  : {rev_n} ({100.0*rev_n/len(rows):.1f}%)")
    print(f"Frames with humans      : {human_n}")
    if args.sort_mode != "none":
        print(f"Review contact sheet    : {run_dir / 'review.html'}")


if __name__ == "__main__":
    main()
