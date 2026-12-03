"""Category-card / field-card data primitives (ticket 01).

Pure, local, deterministic transforms of the settings dict. Nothing here
writes disk, emits UI, or touches the frozen derivation/prompt/render chains:
category edits reuse ``sync_decision_model_templates`` for downstream
derivation, and a field edit only rewrites that route's ``fields`` and
``sections`` so the two stay in the same order with the same keys.
"""
from __future__ import annotations

import copy
from typing import Any, NoReturn

from .settings import (
    DECISION_MODEL_CATCH_ALL_ID,
    DERIVED_TEMPLATE_SOURCE,
    load_defaults,
    sync_decision_model_templates,
)


class CardValidationError(ValueError):
    """Local gate failed; the caller must stay in Editing/Blocked, never write."""


def _reject(message: str) -> NoReturn:
    raise CardValidationError(message)


def _categories(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("decision_model_categories") or {}


def _require_category(data: dict[str, Any], category_id: Any) -> dict[str, Any]:
    cid = str(category_id or "").strip()
    if cid not in _categories(data):
        _reject(f"类别不存在：{cid}")
    return _categories(data)


def _clear_tombstone(out: dict[str, Any], category_id: str) -> None:
    removed = out.get("removed_decision_categories")
    if isinstance(removed, list) and category_id in removed:
        out["removed_decision_categories"] = [
            item for item in removed if item != category_id]


def add_category(data: dict[str, Any], category_id: Any,
                 description: Any) -> dict[str, Any]:
    """Add a category and derive its route/template/query method from B."""
    cid = str(category_id or "").strip()
    if not cid:
        _reject("类别名不能为空")
    if cid in _categories(data):
        _reject(f"类别名重复：{cid}")
    text = str(description or "").strip()
    if not text:
        _reject("判别描述不能为空")
    out = copy.deepcopy(data)
    out.setdefault("decision_model_categories", {})[cid] = text
    _clear_tombstone(out, cid)
    return sync_decision_model_templates(
        out, previous_categories=_categories(data))


def _rename_references(out: dict[str, Any], old: str, new: str) -> None:
    """Move the route/template keys and every stored reference, in place."""
    for section_name in ("routes", "route_prompts"):
        section = out.get(section_name)
        if isinstance(section, dict) and old in section:
            section[new] = section.pop(old)
    pack = (out.get("routes") or {}).get(new)
    if isinstance(pack, dict):
        if "id" in pack:
            pack["id"] = new
        if "label" in pack:
            pack["label"] = new
    for intent in out.get("intents") or ():
        if not isinstance(intent, dict):
            continue
        for field in ("primary_route", "template_route", "followup_route"):
            if intent.get(field) == old:
                intent[field] = new
        for include in intent.get("includes") or ():
            if isinstance(include, dict) and include.get("route_id") == old:
                include["route_id"] = new
        # 约束链第 3 环：B 新类别派生的查询方式 id/label/hint 三处同名，
        # 改名必须一起搬走，否则界面上仍显示旧类别名（孤儿标签）。
        if (intent.get("derived_template_source") == DERIVED_TEMPLATE_SOURCE
                and str(intent.get("id") or "") == old):
            intent["id"] = new
            if "label" in intent:
                intent["label"] = new
            if "hint" in intent:
                intent["hint"] = f"复用「{new}」模板"


def edit_category(data: dict[str, Any], old_id: Any, new_id: Any,
                  description: Any) -> dict[str, Any]:
    """Rename a category (or only edit its description), keeping all refs aligned."""
    old = str(old_id or "").strip()
    new = str(new_id or "").strip()
    if old not in _require_category(data, old):
        _reject(f"类别不存在：{old}")
    if not new:
        _reject("类别名不能为空")
    if new != old and new in _categories(data):
        _reject(f"类别名重复：{new}")
    text = str(description or "").strip()
    if not text:
        _reject("判别描述不能为空")
    out = copy.deepcopy(data)
    out["decision_model_categories"] = {
        (new if key == old else key): (text if key == old else value)
        for key, value in _categories(data).items()
    }
    if new != old:
        _rename_references(out, old, new)
        _clear_tombstone(out, new)
        # 改名出厂类别 = 旧 id 被删 + 新 id 新增；旧 id 必须留墓碑，
        # 否则下次 load_settings 的 deep_merge 会把出厂旧类别复活。
        factory_ids = set(load_defaults().as_dict()["decision_model_categories"])
        if old in factory_ids:
            removed = out.setdefault("removed_decision_categories", [])
            if old not in removed:
                removed.append(old)
    return out


def _drop_downstream(out: dict[str, Any], cid: str) -> None:
    """Remove the route/template/query-method references of one category."""
    (out.get("routes") or {}).pop(cid, None)
    (out.get("route_prompts") or {}).pop(cid, None)
    remaining = []
    for intent in out.get("intents") or ():
        if not isinstance(intent, dict):
            remaining.append(intent)
            continue
        if intent.get("primary_route") == cid or intent.get("id") == cid:
            continue
        if intent.get("followup_route") == cid:
            intent.pop("followup_route")
        includes = intent.get("includes")
        if isinstance(includes, list):
            intent["includes"] = [
                inc for inc in includes
                if not (isinstance(inc, dict) and inc.get("route_id") == cid)]
        remaining.append(intent)
    out["intents"] = remaining


def delete_category(data: dict[str, Any], category_id: Any) -> dict[str, Any]:
    """Delete a category; factory ids get a tombstone so deep_merge cannot revive it."""
    cid = str(category_id or "").strip()
    if cid == DECISION_MODEL_CATCH_ALL_ID:
        _reject("兜底类别不可删")
    if cid not in _require_category(data, cid):
        _reject(f"类别不存在：{cid}")
    out = copy.deepcopy(data)
    out["decision_model_categories"].pop(cid)
    factory_ids = set(load_defaults().as_dict()["decision_model_categories"])
    if cid in factory_ids:
        out.setdefault("removed_decision_categories", []).append(cid)
    _drop_downstream(out, cid)
    return sync_decision_model_templates(
        out, previous_categories=_categories(data))


def _require_route(data: dict[str, Any], category_id: Any) -> tuple[str, dict]:
    cid = str(category_id or "").strip()
    # 字段操作只要求 route 存在。自建模板（如 my_route）是合法 route 但
    # 不是 decision_model_categories 的键；旧代码在这里调 _require_category
    # 会把自建模板的增/改/删/排序字段全部挡掉（报「类别不存在」）。
    # 不存在的 ID 仍然拒绝，措辞保留「类别不存在」以兼容既有测试/调用方。
    pack = (data.get("routes") or {}).get(cid)
    if not isinstance(pack, dict):
        _reject(f"类别不存在：{cid}")
    return cid, pack


def _section_text(title: Any, question: Any) -> str:
    heading = str(title or "").strip()
    if not heading:
        _reject("显示标题不能为空")
    detail = str(question or "").strip()
    return f"【{heading}】{detail}" if detail else f"【{heading}】"


def _rewrite(out: dict[str, Any], cid: str, fields: list[str],
             sections: dict[str, str]) -> None:
    """One write point: sections follow fields exactly, order and key set."""
    pack = out["routes"][cid]
    pack["fields"] = list(fields)
    pack["sections"] = {key: sections[key] for key in fields if key in sections}


def add_field(data: dict[str, Any], category_id: Any, field_id: Any,
              title: Any, question: Any = "") -> dict[str, Any]:
    """Append one field card and its 【标题】读者问 text."""
    fid = str(field_id or "").strip()
    if not fid:
        _reject("字段名不能为空")
    cid, pack = _require_route(data, category_id)
    if fid in (pack.get("fields") or []):
        _reject(f"字段重复：{fid}")
    text = _section_text(title, question)
    out = copy.deepcopy(data)
    fields = list(out["routes"][cid].get("fields") or [])
    sections = dict(out["routes"][cid].get("sections") or {})
    fields.append(fid)
    sections[fid] = text
    _rewrite(out, cid, fields, sections)
    return out


def _field_index(pack: dict[str, Any], field_id: Any) -> int:
    fid = str(field_id or "").strip()
    try:
        return list(pack.get("fields") or []).index(fid)
    except ValueError:
        _reject(f"字段不存在：{fid}")


def edit_field(data: dict[str, Any], category_id: Any, field_id: Any,
               title: Any, question: Any = "") -> dict[str, Any]:
    """Replace one field card's text; other cards and their order are untouched."""
    cid, pack = _require_route(data, category_id)
    index = _field_index(pack, field_id)
    fid = pack["fields"][index]
    text = _section_text(title, question)
    out = copy.deepcopy(data)
    sections = dict(out["routes"][cid].get("sections") or {})
    sections[fid] = text
    _rewrite(out, cid, list(out["routes"][cid]["fields"]), sections)
    return out


def delete_field(data: dict[str, Any], category_id: Any,
                 field_id: Any) -> dict[str, Any]:
    """Remove one field card and its section together."""
    cid, pack = _require_route(data, category_id)
    index = _field_index(pack, field_id)
    out = copy.deepcopy(data)
    fields = list(out["routes"][cid]["fields"])
    fid = fields.pop(index)
    sections = dict(out["routes"][cid].get("sections") or {})
    sections.pop(fid, None)
    _rewrite(out, cid, fields, sections)
    return out


def move_field(data: dict[str, Any], category_id: Any, field_id: Any,
               delta: int) -> dict[str, Any]:
    """Move a field card one slot up/down; out-of-range moves are no-ops."""
    cid, pack = _require_route(data, category_id)
    index = _field_index(pack, field_id)
    out = copy.deepcopy(data)
    fields = list(out["routes"][cid]["fields"])
    target = index + int(delta)
    if 0 <= target < len(fields):
        fields.insert(target, fields.pop(index))
    sections = dict(out["routes"][cid].get("sections") or {})
    _rewrite(out, cid, fields, sections)
    return out
