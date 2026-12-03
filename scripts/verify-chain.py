"""只读核对：决策模型类别 → 模板 → 查询方式 四环一致性。不写任何配置。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from clipllm02.studio.config import config_path  # noqa: E402

path = config_path()
if not path.is_file():
    raise SystemExit(f"配置文件不存在：{path}\n请先启动一次桌面程序并保存设置。")
try:
    data = json.loads(path.read_text(encoding="utf-8"))
except (OSError, ValueError) as exc:
    raise SystemExit(f"读取配置失败：{path}：{exc}") from exc
cats = set(data.get("decision_model_categories") or {})
routes = data.get("routes") or {}
prompts = data.get("route_prompts") or {}
intents = [i for i in (data.get("intents") or []) if isinstance(i, dict)]

constrained = {
    rid for rid, pack in routes.items()
    if isinstance(pack, dict) and (
        pack.get("source_from_decision_model") is True
        or pack.get("derived_template_source") == "decision_model")
}
stale_routes = sorted(constrained - cats)
missing_routes = sorted(cats - set(routes))
orphan_intents = sorted(
    str(i.get("id")) for i in intents
    if i.get("primary_route") not in (None, "") and i.get("primary_route") not in routes
)
empty_groups = sorted(
    rid for rid in routes
    if not [i for i in intents if i.get("primary_route") == rid]
)

print(f"配置：{path}")
print(f"类别 {len(cats)} / 路由 {len(routes)} / 模板覆盖 {len(prompts)} / 查询方式 {len(intents)}")
print(f"受 B 约束的路由 {len(constrained)}")
print("--- 不一致项（应全为空）---")
print("受约束但已不在类别清单的路由:", stale_routes)
print("类别清单里有但没有路由的:", missing_routes)
print("主路由指向不存在路由的查询方式:", orphan_intents)
print("没有查询方式的空分组:", empty_groups)
print("--- 设计内的自由输入项（可忽略）---")
print([i.get("id") for i in intents
       if i.get("primary_route") in (None, "") and i.get("free_input_only")])
