#!/usr/bin/env python3
"""
Stage and sanitize camera-trap images into anonymized, leak-free batches.
Pure Python 3 standard library only (zero third-party dependencies).

Usage:
  python3 prepare.py --input ./raw_photos --out ./run_site1 --batch-size 16
  python3 prepare.py --input ./labeled_site --out ./eval_site1 --labeled --batch-size 16
  python3 prepare.py --out ./run_site1 --status
  python3 prepare.py --out ./run_site1 --list-pending [--json]
  python3 prepare.py --out ./run_site1 --get-batch 1
"""
import argparse
import csv
import datetime
import json
import os
import random
import re
import shutil
import struct
import sys
from collections import Counter
from pathlib import Path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

FILENAME_TS_PATTERNS = [
    re.compile(r"(20\d{2})[\s_\-](\d{2})[\s_\-](\d{2})[\s_\-T](\d{2})[\s_\-:](\d{2})[\s_\-:](\d{2})"),
    re.compile(r"(20\d{2})(\d{2})(\d{2})[_\-T]?(\d{2})(\d{2})(\d{2})"),
]


def _read_exif_tags_from_tiff(tiff: bytes) -> dict:
    """Minimal stdlib TIFF/EXIF IFD parser targeting capture timestamps & camera IDs."""
    tags = {}
    if len(tiff) < 8:
        return tags
    endian = tiff[:2]
    if endian == b"II":
        bo = "<"
    elif endian == b"MM":
        bo = ">"
    else:
        return tags
    magic, ifd0_off = struct.unpack(bo + "HI", tiff[2:8])
    if magic != 42:
        return tags

    def parse_ifd(offset):
        if offset <= 0 or offset + 2 > len(tiff):
            return {}
        out = {}
        count = struct.unpack(bo + "H", tiff[offset : offset + 2])[0]
        pos = offset + 2
        for _ in range(count):
            if pos + 12 > len(tiff):
                break
            tag, ftype, cnt, val_off = struct.unpack(bo + "HHII", tiff[pos : pos + 12])
            pos += 12
            if ftype == 2 and cnt > 0:  # ASCII
                if cnt <= 4:
                    raw = tiff[pos - 4 : pos - 4 + cnt]
                elif val_off + cnt <= len(tiff):
                    raw = tiff[val_off : val_off + cnt]
                else:
                    continue
                out[tag] = raw.split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()
            elif tag == 0x8769 and ftype == 4:  # ExifIFDPointer
                out[tag] = val_off
        return out

    ifd0 = parse_ifd(ifd0_off)
    tags.update(ifd0)
    if 0x8769 in ifd0:
        tags.update(parse_ifd(ifd0[0x8769]))
    return tags


def parse_jpeg_exif(path: Path) -> dict:
    """Walk JPEG APP1 segments to parse EXIF tags without third-party libraries."""
    try:
        with open(path, "rb") as f:
            if f.read(2) != b"\xff\xd8":
                return {}
            while True:
                marker_b = f.read(2)
                if len(marker_b) < 2 or marker_b[0] != 0xFF:
                    break
                marker = marker_b[1]
                while marker == 0xFF:
                    b = f.read(1)
                    if not b:
                        return {}
                    marker = b[0]
                if marker in (0xD9, 0xDA):  # EOI / SOS
                    break
                if marker in (0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7):
                    continue
                len_b = f.read(2)
                if len(len_b) < 2:
                    break
                seg_len = struct.unpack(">H", len_b)[0]
                if seg_len < 2:
                    break
                if marker == 0xE1:  # APP1
                    payload = f.read(seg_len - 2)
                    if payload.startswith(b"Exif\x00\x00"):
                        return _read_exif_tags_from_tiff(payload[6:])
                else:
                    f.seek(seg_len - 2, os.SEEK_CUR)
    except Exception:
        return {}
    return {}


def parse_exif_dt_str(s: str):
    m = re.match(r"(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})", s or "")
    if not m:
        return None
    try:
        dt = datetime.datetime(*(int(x) for x in m.groups()))
        if dt.year < 1990 or dt.year > 2100:
            return None
        return dt.isoformat(sep=" ")
    except ValueError:
        return None


def extract_timestamp_and_exif(path: Path):
    """Return (iso_timestamp_or_empty, exif_tags_dict). Prefers filename then EXIF DateTimeOriginal."""
    exif = parse_jpeg_exif(path) if path.suffix.lower() in {".jpg", ".jpeg"} else {}
    # 1. Filename timestamp (try all matches via finditer so bogus numbers don't block valid ones)
    for pat in FILENAME_TS_PATTERNS:
        for m in pat.finditer(path.name):
            try:
                dt = datetime.datetime(*(int(x) for x in m.groups()))
                if 1990 <= dt.year <= 2100:
                    return dt.isoformat(sep=" "), exif
            except ValueError:
                continue
    # 2. EXIF DateTimeOriginal (0x9003) -> DateTimeDigitized (0x9004) -> DateTime (0x0132)
    for tag in (0x9003, 0x9004, 0x0132):
        ts = parse_exif_dt_str(exif.get(tag, ""))
        if ts:
            return ts, exif
    return "", exif


def strip_jpeg_metadata(src: Path, dst: Path) -> bool:
    """Write a copy of a JPEG with APP1-APP15 (EXIF/IPTC/XMP) and COM segments removed."""
    try:
        data = src.read_bytes()
        if not data.startswith(b"\xff\xd8"):
            shutil.copy2(src, dst)
            return False
        out = bytearray(b"\xff\xd8")
        i = 2
        n = len(data)
        while i + 2 <= n:
            if data[i] != 0xFF:
                out.extend(data[i:])
                break
            j = i + 1
            while j < n and data[j] == 0xFF:
                j += 1
            if j >= n:
                break
            marker = data[j]
            if marker == 0xDA:  # Start of Scan — copy rest verbatim
                out.extend(data[i:])
                break
            if marker == 0xD9:  # EOI
                out.extend(b"\xff\xd9")
                break
            if marker in (0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7):
                out.extend(data[i : j + 1])
                i = j + 1
                continue
            if j + 3 > n:
                break
            seg_len = struct.unpack(">H", data[j + 1 : j + 3])[0]
            seg_end = j + 1 + seg_len
            if seg_end > n:
                out.extend(data[i:])
                break
            # Strip APP1..APP15 (0xE1..0xEF) and COM (0xFE); keep APP0/JFIF (0xE0) and image headers
            if not (0xE1 <= marker <= 0xEF or marker == 0xFE):
                out.extend(data[i:seg_end])
            i = seg_end
        dst.write_bytes(bytes(out))
        return True
    except Exception:
        shutil.copy2(src, dst)
        return False


def stage_image(src: Path, dst: Path, mode: str, strip_meta: bool) -> str:
    """Stage src to dst; returns actual mode used ('stripped', 'hardlink', 'symlink', or 'copy')."""
    if strip_meta and src.suffix.lower() in {".jpg", ".jpeg"}:
        strip_jpeg_metadata(src, dst)
        return "stripped"
    if mode == "hardlink":
        try:
            os.link(src, dst)
            return "hardlink"
        except OSError:
            pass
    if mode == "symlink":
        try:
            os.symlink(src.resolve(), dst)
            return "symlink"
        except OSError:
            pass
    shutil.copy2(src, dst)
    return "copy"


def extract_camera_id(rel_path: Path, exif: dict, mode: str, regex_pat, labeled: bool) -> str:
    if mode == "none":
        return ""
    if regex_pat is not None:
        m = regex_pat.search(rel_path.as_posix())
        if m:
            return m.group(1) if m.groups() else m.group(0)
    if mode == "parent":
        if labeled:
            return ""  # never use species folder as camera_id
        return rel_path.parent.as_posix() if str(rel_path.parent) != "." else "root"
    if mode == "exif":
        parts = [exif.get(0x010F, ""), exif.get(0x0110, ""), exif.get(0xA431, "")]
        joined = "_".join(p.strip() for p in parts if p and p.strip())
        return joined
    # auto: if unlabeled & nested, use parent folder; else EXIF camera model/serial if present
    if not labeled and len(rel_path.parts) > 1:
        return rel_path.parent.as_posix()
    parts = [exif.get(0x010F, ""), exif.get(0x0110, ""), exif.get(0xA431, "")]
    return "_".join(p.strip() for p in parts if p and p.strip())


def unwrap_batch_rows(raw):
    if isinstance(raw, dict) and isinstance(raw.get("predictions"), list):
        return raw["predictions"]
    if isinstance(raw, list):
        return raw
    return []


def compute_progress(run_dir: Path):
    manifest_path = run_dir / "batches_manifest.json"
    if not manifest_path.exists():
        print(f"ERROR: No batches_manifest.json in {run_dir}", file=sys.stderr)
        sys.exit(1)
    bm = json.loads(manifest_path.read_text(encoding="utf-8"))
    batches_dir = run_dir / "batches"
    done_batches = 0
    done_imgs = 0
    pending = []
    for b in bm["batches"]:
        bnum = b["batch_num"]
        expected = {item["anon_id"] for item in b["items"]}
        bp = batches_dir / f"batch_{bnum:04d}.json"
        ok = False
        if bp.exists():
            try:
                rows = unwrap_batch_rows(json.loads(bp.read_text(encoding="utf-8")))
                found = {
                    r["anon_id"].strip()
                    for r in rows
                    if isinstance(r, dict)
                    and isinstance(r.get("anon_id"), str)
                    and r["anon_id"].strip() in expected
                    and isinstance(r.get("predicted_label"), str)
                    and r["predicted_label"].strip()
                }
                done_imgs += len(found)
                if len(found) == len(expected):
                    ok = True
            except Exception:
                pass
        if ok:
            done_batches += 1
        else:
            pending.append(bnum)
    return bm, done_batches, done_imgs, pending


def main():
    ap = argparse.ArgumentParser(description="Stage anonymized camera-trap image batches.")
    ap.add_argument("--input", type=Path, help="Input directory containing camera-trap images.")
    ap.add_argument("--out", type=Path, required=True, help="Output run directory.")
    ap.add_argument("--batch-size", type=int, default=16, help="Images per batch (default: 16).")
    ap.add_argument("--seed", type=int, default=42, help="Shuffle seed for blind staging (default: 42).")
    ap.add_argument("--labeled", action="store_true", help="Record folder label as true_label in manifest_private.csv.")
    ap.add_argument("--label-depth", choices=["top", "parent"], default="top",
                    help="With --labeled, take true_label from 'top' subfolder or immediate 'parent' folder (default: top).")
    ap.add_argument("--stage-mode", choices=["hardlink", "copy", "symlink"], default="hardlink",
                    help="How to stage anonymized files (default: hardlink; symlink disallowed with --labeled).")
    ap.add_argument("--strip-metadata", action="store_true",
                    help="Strip JPEG EXIF/IPTC/XMP metadata from staged copies (auto-enabled with --labeled).")
    ap.add_argument("--no-strip-metadata", action="store_true",
                    help="Disable automatic metadata stripping even with --labeled (faster, uses hardlinks).")
    ap.add_argument("--camera-id-from", choices=["auto", "parent", "exif", "none"], default="auto",
                    help="How to populate camera_id for safe burst scoping (default: auto).")
    ap.add_argument("--camera-id-regex", type=str, default="", help="Optional regex applied to relative path to extract camera_id.")
    ap.add_argument("--force", action="store_true", help="Overwrite an existing staged run directory cleanly.")
    ap.add_argument("--status", action="store_true", help="Show batch completion status and exit.")
    ap.add_argument("--list-pending", action="store_true", help="List all pending batch numbers and exit.")
    ap.add_argument("--get-batch", type=int, help="Print worker-safe JSON for batch N and exit.")
    ap.add_argument("--json", action="store_true", help="Machine-readable JSON output for --status / --list-pending.")
    args = ap.parse_args()

    run_dir = args.out.resolve()

    if args.status or args.list_pending or args.get_batch is not None:
        bm, done_b, done_i, pending = compute_progress(run_dir)
        if args.get_batch is not None:
            for b in bm["batches"]:
                if b["batch_num"] == args.get_batch:
                    print(json.dumps(b, indent=2))
                    return
            print(f"ERROR: Batch {args.get_batch} not found.", file=sys.stderr)
            sys.exit(1)
        if args.list_pending:
            if args.json:
                print(json.dumps({"pending_batches": pending, "total_pending": len(pending)}))
            else:
                print(" ".join(str(x) for x in pending))
            return
        if args.json:
            print(json.dumps({
                "run_dir": str(run_dir),
                "done_batches": done_b,
                "total_batches": len(bm["batches"]),
                "done_images": done_i,
                "total_images": bm["total_images"],
                "pending_batches": pending,
            }, indent=2))
            return
        print(f"Run directory : {run_dir}")
        print(f"Batches done  : {done_b}/{len(bm['batches'])}")
        print(f"Images done   : {done_i}/{bm['total_images']} ({100.0*done_i/max(1,bm['total_images']):.1f}%)")
        if pending:
            preview = pending[:20]
            suffix = f" ... (+{len(pending)-20} more; use --list-pending)" if len(pending) > 20 else ""
            print(f"Pending batch#: {preview}{suffix}")
        else:
            print("Status        : ALL BATCHES COMPLETE")
        return

    if args.batch_size < 1:
        print("ERROR: --batch-size must be >= 1.", file=sys.stderr)
        sys.exit(1)
    if args.labeled and args.stage_mode == "symlink":
        print("ERROR: --stage-mode symlink is disallowed with --labeled (leaks original path).", file=sys.stderr)
        sys.exit(1)
    if not args.input or not args.input.is_dir():
        print("ERROR: --input must be an existing directory.", file=sys.stderr)
        sys.exit(1)

    in_dir = args.input.resolve()
    staged_dir = run_dir / "staged"
    batches_dir = run_dir / "batches"
    manifest_json = run_dir / "batches_manifest.json"

    if (manifest_json.exists() or staged_dir.exists()) and not args.force:
        print(
            f"ERROR: {run_dir} already contains a staged run. Use --status to inspect/resume, "
            f"or pass --force to wipe staged/ and re-stage cleanly.",
            file=sys.stderr,
        )
        sys.exit(1)
    if args.force and staged_dir.exists():
        shutil.rmtree(staged_dir)

    staged_dir.mkdir(parents=True, exist_ok=True)
    batches_dir.mkdir(parents=True, exist_ok=True)

    regex_pat = re.compile(args.camera_id_regex) if args.camera_id_regex else None
    strip_meta = (args.strip_metadata or args.labeled) and not args.no_strip_metadata

    entries = []
    skipped_broken = 0
    skipped_non_img = 0
    loose_labeled = 0
    deep_labeled = 0

    for root, dirs, files in os.walk(in_dir):
        root_p = Path(root).resolve()
        # Prune hidden dirs and run_dir if placed inside input
        dirs[:] = [
            d for d in sorted(dirs)
            if not d.startswith(".") and (root_p / d).resolve() != run_dir
        ]
        for fname in sorted(files):
            if fname.startswith("."):  # skip macOS AppleDouble ._*, .DS_Store, etc.
                continue
            p = root_p / fname
            if p.suffix.lower() not in IMAGE_EXTS:
                skipped_non_img += 1
                continue
            if not p.is_file() or not os.access(p, os.R_OK):
                skipped_broken += 1
                continue
            rel = p.relative_to(in_dir)
            true_label = ""
            if args.labeled:
                if len(rel.parts) < 2:
                    loose_labeled += 1
                else:
                    if len(rel.parts) > 2:
                        deep_labeled += 1
                    true_label = rel.parts[0] if args.label_depth == "top" else rel.parts[-2]
            entries.append((p, rel, true_label))

    if not entries:
        print(f"ERROR: No readable images ({sorted(IMAGE_EXTS)}) found under {in_dir}", file=sys.stderr)
        sys.exit(1)

    if loose_labeled:
        print(f"WARN: {loose_labeled} loose image(s) directly under --input have no species folder label.", file=sys.stderr)
    if deep_labeled:
        print(
            f"WARN: {deep_labeled} image(s) are nested >1 subfolder deep under --input "
            f"(using --label-depth={args.label_depth}).",
            file=sys.stderr,
        )
    if skipped_broken:
        print(f"WARN: Skipped {skipped_broken} broken symlink(s) or unreadable file(s).", file=sys.stderr)

    rng = random.Random(args.seed)
    rng.shuffle(entries)

    private_rows = []
    batches_map = {}
    stage_counts = Counter()
    ts_counter = Counter()
    old_ts_count = 0

    for idx, (src_path, rel_path, true_label) in enumerate(entries, start=1):
        bnum = ((idx - 1) // args.batch_size) + 1
        bdir = staged_dir / f"batch_{bnum:04d}"
        bdir.mkdir(parents=True, exist_ok=True)
        anon_id = f"img_{idx:06d}{src_path.suffix.lower()}"
        dst_path = bdir / anon_id

        ts, exif = extract_timestamp_and_exif(src_path)
        if ts:
            ts_counter[ts] += 1
            if ts < "2010-01-01":
                old_ts_count += 1
        cam_id = extract_camera_id(rel_path, exif, args.camera_id_from, regex_pat, args.labeled)
        used_mode = stage_image(src_path, dst_path, args.stage_mode, strip_meta)
        stage_counts[used_mode] += 1

        private_rows.append({
            "anon_id": anon_id,
            "batch_num": bnum,
            "true_label": true_label,
            "camera_id": cam_id,
            "timestamp": ts,
            "original_path": str(src_path),
            "staged_path": str(dst_path),
        })
        # Worker-safe manifest intentionally omits true_label, original_path, camera_id, and timestamp
        batches_map.setdefault(bnum, []).append({
            "anon_id": anon_id,
            "staged_path": str(dst_path),
        })

    private_csv = run_dir / "manifest_private.csv"
    with open(private_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["anon_id", "batch_num", "true_label", "camera_id", "timestamp", "original_path", "staged_path"],
        )
        w.writeheader()
        w.writerows(private_rows)

    public_manifest = {
        "total_images": len(entries),
        "batch_size": args.batch_size,
        "total_batches": len(batches_map),
        "batches": [{"batch_num": bnum, "items": batches_map[bnum]} for bnum in sorted(batches_map)],
    }
    manifest_json.write_text(json.dumps(public_manifest, indent=2), encoding="utf-8")

    # Diagnostics
    n_classes = len({r["true_label"] for r in private_rows if r["true_label"]})
    n_ts = sum(1 for r in private_rows if r["timestamp"])
    n_cams = len({r["camera_id"] for r in private_rows if r["camera_id"]})
    print(f"Staged {len(entries)} images into {len(batches_map)} batches ({args.batch_size}/batch) at {run_dir}")
    print(f"Staging mode counts : {dict(stage_counts)} (skipped non-images: {skipped_non_img})")
    print(f"Timestamps detected : {n_ts}/{len(entries)} | Distinct camera_ids: {n_cams}")
    if old_ts_count > 0 or (ts_counter and ts_counter.most_common(1)[0][1] > 10):
        print(
            f"WARN: Possible camera clock reset detected (pre-2010: {old_ts_count}, "
            f"max identical second: {ts_counter.most_common(1)[0][1] if ts_counter else 0}). "
            f"Consider --burst-window 0 in finalize.py.",
            file=sys.stderr,
        )
    if args.labeled:
        print(f"Labeled eval mode   : {n_classes} classes recorded privately in {private_csv}")
    print(f"Worker-safe manifest: {manifest_json}")


if __name__ == "__main__":
    main()
