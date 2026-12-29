#!/usr/bin/env python3
"""
Shared taxonomy normalization & synonym resolution helpers.
Pure Python 3 standard library only.
"""
import json
import re
from pathlib import Path

EMPTY_CANONICAL = "Ghost"
HUMAN_CANONICAL = "Homo-sapiens"
VEHICLE_CANONICAL = "Vehicle"

NON_WILDLIFE_CANONICAL = {EMPTY_CANONICAL, HUMAN_CANONICAL, VEHICLE_CANONICAL}

HIGHER_TAXA = {
    "mammalia", "aves", "reptilia", "amphibia", "anura", "rodentia",
    "chiroptera", "carnivora", "primates", "lepidoptera-sp", "aves-unknown",
    "unknown-bird", "unknown",
}

DEFAULT_SYNONYMS_PATH = Path(__file__).resolve().parent.parent / "references" / "synonyms.json"


def load_synonyms(extra_paths=None) -> dict:
    """Load default synonyms plus any regional/user JSON synonym maps (case-insensitive keys)."""
    merged = {}
    paths = [DEFAULT_SYNONYMS_PATH]
    if extra_paths:
        for p in extra_paths:
            if p:
                paths.append(Path(p))
    for p in paths:
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            for k, v in data.items():
                merged[normalize_key(k)] = v
    return merged


def normalize_key(label: str) -> str:
    s = label.strip().lower()
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s)  # strip trailing "(common name)"
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s


def normalize_label(raw_label, synonyms: dict = None, strip_other_prefix: bool = True):
    """
    Normalize a raw label string into canonical form.
    Returns (canonical_label, out_of_rubric: bool, was_aliased: bool).
    """
    if not isinstance(raw_label, str):
        return "", False, False
    s = raw_label.strip()
    if not s:
        return "", False, False

    out_of_rubric = False
    if strip_other_prefix and s.lower().startswith("other:"):
        out_of_rubric = True
        s = s[6:].strip()

    # Strip trailing parenthetical common names, e.g. "Felis-catus (domestic cat)"
    s_clean = re.sub(r"\s*\([^)]*\)\s*$", "", s).strip()
    if not s_clean:
        s_clean = s

    key = normalize_key(s_clean)
    if synonyms and key in synonyms:
        canon = synonyms[key]
        return canon, out_of_rubric, (canon != raw_label.strip())

    # Preserve exact non-wildlife / higher-taxon casing
    if key in {"ghost", "empty", "blank", "none", "no-animal", "empty-frame"}:
        return EMPTY_CANONICAL, out_of_rubric, (EMPTY_CANONICAL != raw_label.strip())
    if key in {"homo-sapiens", "homo-sapien", "human", "person", "people"}:
        return HUMAN_CANONICAL, out_of_rubric, (HUMAN_CANONICAL != raw_label.strip())
    if key in {"vehicle", "car", "motorbike", "truck", "golf-cart", "bicycle"}:
        return VEHICLE_CANONICAL, out_of_rubric, (VEHICLE_CANONICAL != raw_label.strip())

    # Standardize binomial-like tokens: Genus-species (capitalize genus, lowercase epithet)
    # Only apply hyphen normalization if it looks like a Latin binomial (2-3 alphabetic tokens)
    parts = [p for p in re.split(r"[\s_\-]+", s_clean) if p]
    if len(parts) in (2, 3) and all(p.isalpha() for p in parts):
        # Keep special lowercased common labels unchanged if not in synonyms? Better: standardize Genus-species
        canon = "-".join([parts[0].capitalize()] + [p.lower() for p in parts[1:]])
        return canon, out_of_rubric, (canon != raw_label.strip())
    if len(parts) == 1 and parts[0].isalpha():
        low = parts[0].lower()
        if low in HIGHER_TAXA:
            canon = low.capitalize()
            return canon, out_of_rubric, (canon != raw_label.strip())

    return s_clean, out_of_rubric, (s_clean != raw_label.strip())


def is_empty_label(label: str, synonyms: dict = None) -> bool:
    canon, _, _ = normalize_label(label, synonyms=synonyms)
    return canon == EMPTY_CANONICAL


def is_non_wildlife(label: str, synonyms: dict = None) -> bool:
    canon, _, _ = normalize_label(label, synonyms=synonyms)
    return canon in NON_WILDLIFE_CANONICAL
