"""追问自由文本渲染回归门。

根因：_extract_json 把自由文本里的 `fn(x: i32) {}` 中的 `{}` 误判成 JSON，
返回空 dict（data 非 None），render_json_result 走 JSON 分支，
真正的回答被塞进 fringes 后 note[:300] 截断——用户看到回答断在半句。
"""
from pathlib import Path
import re
from clipllm02.studio.json_render import render_json_result


FULL = """没关系，我们用最日常的比喻来重新理解。

把**函数体**想象成一个“加工车间”（比如一个厨房），而**参数**就是“送进车间的原材料”。

以最简单的 `fn(x: i32) {}` 为例：

1. **参数 `x` 是什么**：
   * 它是外面送进车间的一箱苹果（这里假设代号叫 `x`，是个整数）。
2. **函数体 `{}` 是什么**：
   * 它是关起门来处理这箱苹果的具体步骤（比如：削皮、切块、做成苹果派）。

**在 Rust 里稍微特殊的一点是“规矩”：**
Rust 对这个“送原材料”的过程管得很严。默认情况下，原材料送进车间后，车间就**彻底拿走**它了（所有权转移），外面的人就再也没有这箱苹果了。

不知道这样比喻会不会更直观一点？如果有哪个词还是觉得抽象，随时告诉我。"""


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html))


def test_freeform_with_braces_not_truncated():
    html = render_json_result(FULL, font_size=14, dark=False, query_text="函数体")
    text = _plain(html)
    # 正文必须完整：开头、中段、结尾都在
    assert "加工车间" in text, "回答开头丢失"
    assert "所有权转移" in text, "回答中段丢失"
    assert "随时告诉我" in text, "回答结尾被截断"


def test_freeform_with_braces_preserves_length():
    html = render_json_result(FULL, font_size=14, dark=False)
    text = _plain(html)
    # 去掉 HTML 标签后的正文长度应接近原文（允许样式空白差异）
    assert len(text) > len(FULL) * 0.75, (
        f"正文被截断：原文 {len(FULL)} 字，显示 {len(text)} 字")


def test_real_saved_followup_renders_fully():
    p = Path.home() / ".local/share/clip-llm02/library/通用/2026-12-03_函数体_fa4f6b51.md"
    if not p.exists():
        return  # 真实数据在别的机器上就跳过，不依赖它
    raw = p.read_text()
    q = raw.split("## 追问 1：没听懂")[-1].strip()
    text = _plain(render_json_result(q, font_size=14, dark=False, query_text="函数体"))
    assert "随时告诉我" in text, "真实追问结尾被截断"
