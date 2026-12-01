"""Factory field library for the field-card UI.

Pure data, no Qt widgets and no user config: the field ids are the union of
``spec/builtin_settings.json`` routes' ``fields`` (54 in the shipped spec),
Chinese names come from ``json_render.FIELD_LABELS``, and source categories
are derived from the same spec. Nothing is hard-coded here.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..settings import DEFAULT_SPEC_DIR
from .json_render import FIELD_LABELS


def factory_field_library(spec_dir: str | Path | None = None) -> list[dict[str, Any]]:
    """Return [{id, label, sources}] sorted by field id, one row per field."""
    root = Path(spec_dir) if spec_dir else Path(DEFAULT_SPEC_DIR)
    spec = json.loads((root / "builtin_settings.json").read_text(encoding="utf-8"))
    sources: dict[str, list[str]] = {}
    for category, pack in (spec.get("routes") or {}).items():
        for field in (pack.get("fields") or []):
            fid = str(field)
            if fid not in sources:
                sources[fid] = []
            sources[fid].append(str(category))
    return [
        {
            "id": fid,
            "label": str(FIELD_LABELS.get(fid, fid)),
            "sources": sorted(set(sources[fid])),
        }
        for fid in sorted(sources)
    ]
