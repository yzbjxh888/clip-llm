"""本地类别初判与菜单构建。

- 类别判定只来自 ``classify.classify_text``（本地分类器）与
  ``policy.short_tier_classification``（SystemOne）；领域分类器已移除；
- 分数是启发式评分，**明确不是统计概率**；
- ``build_menu`` 纯本地、零 token、零网络；偏好只影响排序与默认高亮。
"""
from __future__ import annotations

from dataclasses import replace

from .classify import available_categories, classify_text
from .features import evaluate_condition, extract_features
from .policy import length_tier_of, short_tier_classification
from .models import (
    Category, Classification, FeatureSet, InputEnvelope, IntentOption,
    MenuModel, MenuOption, PolicyResult, Preferences, Suggestion, sha256_text,
)


GENERIC_ROUTE = "通用解析"


# 类别判定统一由 classify.classify_text 完成（复用 gd_llm.py 的 L3 有序
# 规则表 + veto）。这里只把判定出的类别映射到该类别下的默认意图，
# 不再维护第二套判定逻辑。
def _pick_intent(settings, fs: FeatureSet, routes: tuple[str, ...]) -> str | None:
    """按 primary_route 找可用意图，不硬编码意图 id，保持可插拔。"""
    for rid in routes:
        pack = settings.routes.get(rid)
        if not pack or not pack.get("enabled", True):
            continue
        candidates = []
        for intent in settings.intents:
            if not intent.enabled or intent.primary_route != rid:
                continue
            if intent.applicable and not evaluate_condition(intent.applicable, fs):
                continue
            candidates.append(intent)
        if candidates:
            candidates.sort(key=lambda i: i.order)
            return candidates[0].id
    return None


def modality_ok(intent, modality: str) -> bool:
    """该方式能否处理这种输入；双模态时文本方式仍可用（处理文字部分）。"""
    if intent.supports_modality(modality):
        return True
    return modality == "mixed" and intent.supports_modality("text")


def vision_category(settings) -> str:
    """图片类别的 id：图片侧只有一条模板，类别即模板 id（图片识别）。"""
    for route_id, pack in (getattr(settings, "routes", None) or {}).items():
        if isinstance(pack, dict) and pack.get("vision"):
            return str(route_id)
    return "图片识别"


def auto_followup_intent(menu, settings) -> str | None:
    """图片识别结果回流后自动续跑用的查询方式。

    取初判的默认项；若默认项仍是图片方式（例如双模态没判出文本类别），
    返回 None，让调用方退回手动选择，避免又发一次视觉请求。
    """
    if menu is None or not menu.default_intent:
        return None
    intent = settings.intent(menu.default_intent)
    if intent is None or intent.primary_route == vision_category(settings):
        return None
    return intent.id


def vision_default_intent(settings) -> str | None:
    """设置里选定的「图片默认查询方式」；配置失效时退到第一条可用图片方式。"""
    want = str(settings.get("desktop_vision_intent", "image.ocr")
               or "image.ocr")
    picked = settings.intent(want)
    vision = vision_category(settings)
    if picked is not None and picked.enabled and picked.primary_route == vision:
        return picked.id
    for intent in sorted(settings.intents, key=lambda i: i.order):
        if intent.enabled and intent.primary_route == vision:
            return intent.id
    return None


def suggest(envelope: InputEnvelope, policy: PolicyResult,
            settings) -> Suggestion:
    fs = extract_features(envelope, settings.thresholds)
    warnings = tuple(policy.warnings) + tuple(policy.confirmations)

    # 纯图片资产没有文本特征可判，类别初判交给图片专用领域
    classification = (classify_text(envelope.text or "", settings,
                                    source=envelope.source)
                      if (envelope.text or "").strip() else None)

    if classification is not None and not envelope.assets:
        # 图片类别只在有图时成立；否则「其他 ▾」里会多出一个点进去全是
        # 图片方式的类别，选中后必然发不出请求。
        classification = replace(classification, candidates=tuple(
            c for c in classification.candidates
            if c.id != vision_category(settings)))

    if envelope.assets:
        # 截图/图片输入：类别就是「图片识别」本身（模板 = 图片路由）。
        # 文本框里的内容只是附加要求，判定出的文本类别降为可切换的候选，
        # 否则会出现「截了图，标题却写中文词语」。
        category_id = vision_category(settings)
        pick = settings.routes.get(category_id) or {}
        chips: tuple[Category, ...] = ()
        if classification is not None:
            chips = (
                Category(id=classification.category, label=classification.label,
                         evidence=(f"初判规则：{classification.reason}",)),
                *tuple(c for c in classification.candidates
                       if c.id != classification.category))
        classification = Classification(
            category=category_id,
            label=str(pick.get("label") or category_id),
            reason="image_asset", candidates=chips)

    suggested = None
    if classification:
        suggested = _pick_intent(settings, fs,
                                 (classification.category, "通用解析"))
    if envelope.assets:
        # 默认高亮「设置 → 图片默认查询方式」，用户仍可在类别里换其他方式。
        suggested = vision_default_intent(settings) or suggested
    # 领域这套退出判定链路后，level 只有「有分类结果=HIGH / 无结果=LOW」；
    # suggested_route 直接取分类器判出的类别（即主路由 id）。
    level = "HIGH" if classification is not None else "LOW"
    hint = (classification.category if classification is not None
            and settings.routes.get(classification.category, {}).get("enabled", True)
            else None)
    return Suggestion(
        envelope_id=envelope.envelope_id,
        modality=envelope.modality,
        features=fs,
        domain_candidates=(),
        level=level,
        warnings=warnings,
        suggested_route=hint,
        suggested_intent=suggested,
        classification=classification,
    )


def _intent_state(intent, suggestion: Suggestion, settings):
    """返回 (是否可用, 不可用原因)。"""
    if not intent.enabled:
        return False, "该意图已在设置中关闭"
    if not intent.supports_modality(suggestion.modality):
        return False, f"不适用于 {suggestion.modality} 输入"
    if intent.primary_route:
        pack = settings.routes.get(intent.primary_route)
        if not pack:
            return False, "主路由不存在"
        if not pack.get("enabled", True):
            return False, f"主路由 {intent.primary_route} 已禁用"
    if intent.applicable and not evaluate_condition(intent.applicable, suggestion.features):
        return False, "对当前输入不适用"
    for inc in intent.includes:
        pack = settings.routes.get(inc.get("route_id"))
        if not pack or not pack.get("enabled", True):
            return False, f"引用路由 {inc.get('route_id')} 不可用"
    return True, ""


DECISION_NO_RESULT_NOTICE = (
    "决策模型初判无结果：本次不显示类别高亮，请手动选择查询方式，"
    "或在设置页切换分类来源。")

# v22：决策模型无结果但本地有判定时的轻量回退提示（推翻 FR-020）。
DECISION_FALLBACK_NOTICE = "决策模型无结果，已用本地分类。"


def suggest_with_short_source(envelope: InputEnvelope, policy: PolicyResult,
                              settings, *, cancel=None) -> Suggestion:
    """按 ``short_classifier_source`` 决定 ≤80 短段初判的类别来源。

    v22：决策模型失败时回退本地分类结果（推翻 FR-020）；本地也无结果时才
    保留「请手动选」提示。中段、超长与图片输入保持原有本地初判路径。
    """
    base = suggest(envelope, policy, settings)
    if (envelope.assets or not policy.allowed
            or length_tier_of(len(envelope.text or "")) != "short_0_80"):
        return base
    if settings.short_classifier_source != "decision_model":
        # 本地分类器沿用 suggest() 既有结果（含候选类别过滤），不重复判定。
        return base
    classified = short_tier_classification(envelope, settings, cancel=cancel)
    if classified is not None:
        return replace(base, classification=classified,
                       suggested_route=classified.category, level="HIGH")
    # v22：失败分支回退 base 的本地分类结果（category/candidates/level/
    # suggested_route 原样保留）；本地也无结果（如空白文本）才提示手动选择。
    notice = (DECISION_FALLBACK_NOTICE if base.classification is not None
              else DECISION_NO_RESULT_NOTICE)
    return replace(base, warnings=base.warnings + (notice,))


def build_menu(suggestion: Suggestion, settings,
               prefs: Preferences | None = None,
               *, category_id: str | None = None) -> MenuModel:
    """生成菜单。

    两条硬规则：
    - **推荐区只放当前类别（主路由）下的查询方式**；``GENERIC_ROUTE`` 通用
      兜底意图只在该类别没有可用专属方式时出现；
    - **LOW（无分类结果）也自动出菜单**：通用兜底 + 各启用类别代表方式，
      类别选项始终来自本地分类器/routes，不再有领域切换 chip。
    """
    prefs = prefs or Preferences()
    menu = settings.menu
    per_route = int(menu.get("other_per_category", 2))
    text_hash = sha256_text(suggestion.features.text)

    # 类别初判：当前类别（判定结果或用户切换）+ 全部可选类别（动态来自 routes）
    classification = suggestion.classification
    labels = {c.id: c.label for c in available_categories(settings)}
    category = category_id or (classification.category
                               if classification else None)
    category_label = labels.get(category, category) if category else None
    category_chips: tuple[Category, ...] = ()
    if classification:
        all_cats = [Category(id=classification.category,
                             label=classification.label,
                             evidence=(f"初判规则：{classification.reason}",)),
                    *classification.candidates]
        seen: set[str] = set()
        ordered: list[Category] = []
        for item in all_cats:
            if item.id not in seen:
                seen.add(item.id)
                ordered.append(item)
        category_chips = tuple(sorted(
            ordered, key=lambda c: 0 if c.id == category else 1))

    usable: list[MenuOption] = []
    grayed: list[MenuOption] = []
    for intent in settings.intents:
        if intent.free_input_only:
            continue                       # 自由输入单独成区
        ok, reason = _intent_state(intent, suggestion, settings)
        if ok:
            usable.append(MenuOption(intent=intent))
        else:
            grayed.append(MenuOption(intent=intent, enabled=False,
                                     disabled_reason=reason))

    # 领域这套退出后，「专属 vs 通用」改由主路由决定。
    specific = [o for o in usable if o.intent.primary_route
                and o.intent.primary_route != GENERIC_ROUTE]
    fallback = [o for o in usable if not o.intent.primary_route
                or o.intent.primary_route == GENERIC_ROUTE]

    def sort_key(opt: MenuOption):
        # 旧脚本 9 套系统提示词（*.legacy / 自定义模板）在其类别内排最前
        legacy_rank = -1 if (getattr(opt.intent, "use_legacy_template", False)
                             or opt.intent.id.endswith(".legacy")) else 0
        return (legacy_rank, opt.intent.order,
                -prefs.frequency(opt.intent.id))

    def category_pick(rid: str, *, loose: bool) -> list[MenuOption]:
        """该类别下的多面向解读；用户主动切换类别时忽略 applicable。"""
        out: list[MenuOption] = []
        for intent in settings.intents:
            if intent.free_input_only or not intent.enabled \
                    or intent.primary_route != rid:
                continue
            if not modality_ok(intent, suggestion.modality):
                continue        # 文本输入里不列图片方式（反之亦然）
            if not loose:
                ok, _ = _intent_state(intent, suggestion, settings)
                if not ok:
                    continue
            out.append(MenuOption(intent=intent))
        out.sort(key=sort_key)
        if rid == vision_category(settings):
            # 设置里的「图片默认排最前」仍然生效
            default_intent = vision_default_intent(settings)
            out.sort(key=lambda o: (0 if o.intent.id == default_intent else 1,
                                    sort_key(o)))
        return out

    def build_recommended() -> list[MenuOption]:
        """常用查询方式 = 该模板下的全部查询方式，数量与设置一一对应。"""
        if category:
            picked = category_pick(category, loose=bool(category_id))
            # 类别由分类器决定时，该类别下的查询方式不应再被 applicable
            # 二次否决：否则标题写「中文句解」，推荐区却退回通用解析。
            if not picked and not category_id:
                picked = category_pick(category, loose=True)
        else:
            picked = sorted(specific, key=sort_key)
        if not picked:
            picked = sorted(fallback, key=sort_key)
        return picked

    rec_ids: set[str] = set()

    # 领域 chip 彻底退出：MenuModel 保留 domain_chips 字段但恒为空元组，
    # 下拉数据来源只有 category_chips（空时由 query_tab 用全部启用类别补齐）。
    chips: tuple[()] = ()

    recommended = build_recommended()
    rec_ids.update(o.intent.id for o in recommended)

    def other_route_ids() -> list[str]:
        """「其他角度」的类别来源：分类器候选 → 全部启用 routes。"""
        ids: list[str] = []
        if classification is not None:
            ids.extend(c.id for c in classification.candidates)
        for c in available_categories(settings):
            if c.enabled and c.id not in ids:
                ids.append(c.id)
        vision = vision_category(settings)
        return [rid for rid in ids
                if rid != category and rid != GENERIC_ROUTE and rid != vision]

    # 其他视角是各查询路由都能用的公共提示词：无论有无分类结果，
    # 都优先显示 other_views.items（用户配置的中文通用视角）。
    others: list[MenuOption] = []
    other_views = settings.get("other_views") or {}
    max_others = int(other_views.get("max_items", 6))
    views = [
        view for view in (other_views.get("items") or ())
        if isinstance(view, dict) and view.get("enabled", True)
        and str(view.get("id") or "").strip()
    ]
    if views:
        for view in views[:max_others]:
            intent = IntentOption.from_other_view(view)
            if intent is not None:
                others.append(MenuOption(intent=intent, section="other"))
    else:
        # 未配置其他视角时回退：每个启用类别取代表查询方式，
        # LOW 与 HIGH 用同一套类别语义，只是 KL 分支取的数量不同。
        limit = 4 if suggestion.level == "LOW" else 3
        for rid in other_route_ids()[:limit]:
            for opt in category_pick(rid, loose=True)[:per_route]:
                if opt.intent.id in rec_ids:
                    continue
                others.append(MenuOption(intent=opt.intent, section="other"))
                rec_ids.add(opt.intent.id)
                if len(others) >= max_others:
                    break
            if len(others) >= max_others:
                break

    if menu.get("show_disabled_items") != "grayed":
        grayed = []

    default_intent = None
    policy_name = menu.get("default_intent_policy", "last_used")
    auto = (recommended[0].intent.id
            if category_id and recommended else suggestion.suggested_intent)
    usable_ids = {o.intent.id for o in recommended}
    if policy_name == "last_used":
        last = prefs.last_intent(text_hash)
        if last and last in usable_ids:
            default_intent = last      # 用户习惯优先于分类器
        elif auto and auto in usable_ids:
            default_intent = auto      # 首次查询：自动意图初判
    elif policy_name == "first" and recommended:
        default_intent = recommended[0].intent.id
    elif policy_name == "auto" and auto and auto in usable_ids:
        default_intent = auto
    if default_intent is None and recommended:
        default_intent = recommended[0].intent.id

    all_options = tuple(recommended) + tuple(others)
    return MenuModel(
        envelope_id=suggestion.envelope_id,
        level=suggestion.level,
        domain_chips=chips,
        category=category,
        category_label=category_label,
        category_chips=category_chips,
        recommended=tuple(recommended),
        others=tuple(others),
        grayed=tuple(grayed),
        default_intent=default_intent,
        formats=_formats(settings, all_options),
        free_input=_free_input(settings),
        tools=_tools(suggestion, settings, all_options),
        warnings=suggestion.warnings,
    )


def _formats(settings, options) -> tuple[str, ...]:
    enabled = tuple(settings.formats.get("enabled") or ("static",))
    supported = {f for o in options for f in o.intent.supported_formats}
    out = [f for f in enabled if f == "static" or f in supported]
    return tuple(out or ["static"])


def _free_input(settings) -> dict:
    fi = settings.free_input
    return {
        "enabled": bool(settings.menu.get("free_input_enabled", True)),
        "modes": ["instruction", "prompt"],
        "mode": str(fi.get("mode", "instruction")),
        "max_chars": int(fi.get("max_chars", 2000)),
        "max_prompt_chars": int(fi.get("max_prompt_chars", 4000)),
        "style_refs": list(settings.enabled_route_ids()),
    }


def _tools(suggestion, settings, options) -> tuple:
    contexts = {suggestion.modality, "text", "image"}
    for opt in options:
        if opt.intent.primary_route:
            contexts.add(opt.intent.primary_route)
    return settings.enabled_search_providers(tuple(contexts))
