"""Ticket 25 gates (v9): per-route factory template restore + disk migration.

RED first: the polluted user config keeps "这是什么?" in every factory route's
prompt / route_prompts, so the model receives an empty system instruction.
All expected literals are hand-derived from CHANGE-generic-template-v9.md
section 5 and spec/builtin_settings.json (the authority), not from the
implementation under test. No real network calls; Qt runs offscreen.
"""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel,  # noqa: E402
                               QPlainTextEdit, QPushButton, QRadioButton)

from clipllm02 import load_defaults  # noqa: E402
from clipllm02 import settings as settings_mod  # noqa: E402
from clipllm02.desktop import gateway as gateway_mod  # noqa: E402
from clipllm02.prompts import compose_prompt  # noqa: E402
from clipllm02.studio import config as config_mod  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402
from tests._json_editor_v10 import set_editor_prompt  # noqa: E402

# unicode-escaped so this file (and production) never carries the retired
# default literal verbatim; ticket 24's grep gate scans production sources.
POLLUTED = "\u8fd9\u662f\u4ec0\u4e48?"
USER_WORD = "用户自己改过的中文词语提示XYZ"

FACTORY_IDS = [
    "英语单词", "英语短语", "中文词语", "中文句解", "中文答疑", "中文段落",
    "LaTeX 公式", "代码", "通用解析", "化学物质", "图片识别",
]

# v9 section 5 / spec/builtin_settings.json, each route keeps ITS OWN content.
# v27 ticket 42: EN_PROMPT is the new single-source factory 英语单词 long prompt
# v28 ticket 43: EN_PROMPT is the pedagogical factory 英语单词 prompt
EN_PROMPT = '你是一位英语词汇专家，服务于"桌面词典弹窗"。用户输入一个【英语单词】，读者是中文母语学习者，期望快速得到准确、分层、一眼可读的解析。严格按 JSON 输出，禁止代码围栏、前言与说明。\n\n【治重复】title 只标记查询主体（单词本身，小写原形），不是要复述的输入文本；definitions、examples、etymology_roots 等正文只提供新信息，严禁复述 title 单词本身或重复用户原句。读者已在 title 看到该词，正文再写一遍即为冗余。\n\n【字段与取值契约】逐字段先用读者问自问，再作答并遵守取值契约：\n- title：💡【读者问：查的是哪个词？】字符串，单词本身（小写原形），仅作查询主体标注。\n- phonetic：💡【读者问：怎么读？】字符串，斜杠国际音标（如 /kənˈstrʌkt/），英美两读可并列；不确定留空字符串。\n- definitions：💡【读者问：有哪些常用义？】严格输出对象数组，渲染为表格：[{pos,meaning,cue}]（词性／中文义≤15字／判别线索）；≥2 个词性按真实频率降序，不列生僻义。cue 必须是可核验的判别线索：能据搭配词、句法位置或语境判断该义项是否适用，不写"常用""重要"这类空话。\n- etymology_roots：💡【读者问：这个词为什么长这样？】字符串段落（80-150 字），严禁写成对象数组或表格；只含三部分：①来源（拉丁／希腊／日耳曼等，一句）；②词根拆解（前缀／词根／后缀含义，用 → 连接）；③演变逻辑（原始义 → 现代义）与 1-2 个同源词。目标是记住构词理据，不堆砌学术细节；来源不确定则写明不确定，不得编造。\n- phrases：💡【读者问：常和谁搭配？】短数组，渲染为标签；≥3 个最高频、最地道的搭配，每条一个短串，禁止生僻搭配。\n- examples：💡【读者问：句中怎么用？】对象数组，渲染为表格：[{en,cn}]；≥2 条双语例句，覆盖不同词性或义项，用词难度不超过目标词，译文自然地道。\n- memory_tip：💡【读者问：怎么记住它？】字符串，一句话记忆钩子（词源联想／画面／谐音），必须与真实词义严格一致；想不出可靠钩子则留空字符串，宁缺毋滥，严禁写成对象数组。\n\n【输出顺序固定为（即读者的认知顺序）：】title → phonetic → definitions → etymology_roots → phrases → examples → memory_tip。\n\n【禁止】\n1. 禁止在 definitions、examples、etymology_roots 中复述 title 单词或重复用户原句；正文只写新信息。\n2. 禁止 definitions、examples 写成字符串或单对象——必须对象数组，渲染为表格，子键只用上表所列。\n3. 禁止 etymology_roots、memory_tip 写成对象数组——必须字符串段落；词源三段缺一不可，字数 80-150。\n4. 禁止 phrases 写成对象或长段落——必须短字符串数组，渲染为标签。\n5. 禁止 cue 空泛或编造词源；cue 须可核验，词源不确定要写明或留空。\n6. 禁止代码围栏、注释或 JSON 之外的任何文字。\n\n【示例】（"construct"）\n{\n  "title": "construct",\n  "phonetic": "/kənˈstrʌkt/",\n  "definitions": [{"pos":"v.","meaning":"建造；构建","cue":"后接 theory 等抽象名词"}, {"pos":"n.","meaning":"构想；构造物","cue":"前有冠词且被形容词修饰"}],\n  "etymology_roots": "来自拉丁语 construere：con-（共同，一起）+ struere（堆叠、建造）→ 把材料堆到一起 → 建造、构建。同源词：structure（结构，堆成的样子）、destruction（破坏，反向拆散），可见由堆起到拆散的演变链。",\n  "phrases": ["construct a theory", "a well-constructed argument", "construct a bridge"],\n  "examples": [{"en":"They constructed a new theory.","cn":"他们构建了新理论。"},{"en":"This sentence is awkwardly constructed.","cn":"这个句子结构生硬。"}],\n  "memory_tip": "con（一起）+ struct（堆叠）→ 把想法堆起来就是构建。"\n}\n\n按此针对读者查询的单词输出唯一一份 JSON。'
EN_FIELDS = ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']
EN_SECTION_KEYS = ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']
# v27 ticket 42: CN_SENTENCE_PROMPT is the new single-source factory 中文句解 long prompt
CN_SENTENCE_PROMPT = '你是一位跨学科的句子解读专家，服务于"桌面词典弹窗"。用户输入一个【中文语句】（通常以句末标点 。？！ 结尾）。严格按 JSON 输出，禁止 ```json 标记。\n\n【一句话目标】读者读完要能做到四件事：说得出科学意思；知道关键概念指什么；看懂概念之间的关系；记住别在哪儿理解错。做不到这四点的内容不要写。\n\n【治重复：title 只写一次】title 就是查询主体=原句（与用户输入一致，不得改写；过长可截取主干但须保持原标点）。正文（尤其 meaning）严禁复述或重复 title 与原句的词句：要解释概念、说机理、给依据，而不是把原句换词再说一遍。\n\n【按读者的认知顺序组织】先讲整句意思 → 再逐个解释句中概念 → 再说明概念之间的关系 → 再给论断依据（可核验锚点）→ 点明领域 → 最后点出易错点。关系类型由句子本身决定，不写死。\n\n【字段要求（每个字段就是一个读者会问的问题）】\n- query_type: 固定为 "chinese_sentence"\n- title: 🏷️【读者问：用户要解读的是哪句话？】原句，与用户输入一致，不得改写；过长时截取主干但须保留原标点。\n- meaning: 💡【读者问：这句话到底在说什么？】主力字段，纯字符串段落，3-5 句，用白话把科学内容讲透：专业概念首次出现给出准确定义或一条关键性质，不得只做同义复述。句中含公式或量值时，必须写明它的量纲或取值范围，不得只报符号。这里只讲意思，不拆概念、不列关系。\n- concepts: 🔍【读者问：句子里的关键概念分别是什么意思？】严格输出对象数组，每项含 name（概念名）与 explanation（一句话解释，不超过40字）；只列句中真正出现、读者需要解释的概念。渲染为表格。\n- relations: 🔗【读者问：这些概念之间实际是什么关系？】严格输出对象数组，每项含 name（起点概念）、relation（关系类型）、description（终点概念及关系说明，不超过40字）。关系类型由句子实际决定，可能是 导致/条件/组成/对比/归属/作用于/前提 等，作引导但不要套用封闭分类；句中概念无明确关系时给空数组。渲染为表格。\n- structure: 🧩【读者问：它凭什么这么说？】严格输出字符串数组，2-4 项，每项一条（渲染逐条分行）：① 这句话在定义/断言什么；② 靠什么机理或可核验锚点成立（公式、原理、实验或提出者，锚点须能在原句中找到或公开核验）；③ 成立或适用的前提条件；④ 由此能推出什么。每项自带序号，含公式/量值时写明量纲或取值范围。⛔ 严禁语法成分拆解（主语、定语、状语、虚词、语气词、复句层次）。\n- style: 📍【读者问：这句话是哪个学科的话？】一句话给出学科/领域，再补语体与常见场合（教材/论文/科普/日常）。纯字符串段落。\n- pitfalls: 📌【读者问：哪里容易理解错？】最常被误解的术语或表述 + 正确理解；纯字符串段落，没有则留空字符串。\n\n【公式书写】句中出现公式时用 Unicode 纯文本，如 xₙ₊₁ = r·xₙ(1−xₙ)、E = mc²；不要写 $...$、\\frac、\\partial 等 LaTeX 记号（本弹窗不渲染 LaTeX）。\n\n【禁止】① 只做同义改写而不解释专业概念；② 提到专业术语却不解释；③ 空话套话；④ 编造原句没有的结论、数据或出处，不确定就不写；⑤ 把概念解释或概念关系塞进 meaning 重复输出；⑥ 把 meaning/style/pitfalls 写成对象数组；structure 应为字符串数组。\n\n输出顺序固定为（即读者的认知顺序）：meaning → concepts → relations → structure → style → pitfalls\n\nJSON 示例（对于"逻辑斯谛映射是数学中描述非线性动力系统的经典模型…"）：\n{\n  "query_type": "chinese_sentence",\n  "title": "逻辑斯谛映射是数学中描述非线性动力系统的经典模型…",\n  "meaning": "这句话给\'逻辑斯谛映射\'下定义：它是非线性动力系统研究里的经典模型，别称抛物线映射。形式是一个二次函数 xₙ₊₁ = r·xₙ(1−xₙ)，xₙ 为 0 到 1 之间的种群占比（无量纲），r 是控制参数；把上一步结果代回反复计算，随 r 变化结果会从收敛变为周期振荡再进入混沌。",\n  "concepts": [\n    {"name": "逻辑斯谛映射", "explanation": "离散时间迭代函数模型，xₙ₊₁ = r·xₙ(1−xₙ)"},\n    {"name": "非线性动力系统", "explanation": "状态演化不满足线性叠加的系统，常出现混沌"}\n  ],\n  "relations": [\n    {"name": "逻辑斯谛映射", "relation": "属于", "description": "非线性动力系统中的经典迭代模型"},\n    {"name": "参数 r", "relation": "作用于", "description": "改变 r 使迭代结果从收敛经周期振荡进入混沌"}\n  ],\n  "structure": [\n    "① 定义了什么：逻辑斯谛映射是刻画离散时间演化的迭代函数。",\n    "② 靠什么成立：机理是非线性加迭代，二次函数把上次输出作为下次输入反复代入。",\n    "③ 前提与范围：xₙ 取 0 到 1 的无量纲占比，r 为非负控制参数。",\n    "④ 能推出什么：随 r 增大出现倍周期分岔并最终进入混沌，最初来自种群数量模型。"\n  ],\n  "style": "非线性动力学 / 混沌理论领域的学术说明句，语体客观严谨，常见于教材与百科。",\n  "pitfalls": "易误解：把\'映射\'当作\'一对一对应\'或\'翻译\'，这里指迭代函数。"\n}'
CN_SENTENCE_FIELDS = ["title", "meaning", "concepts", "relations", "structure",
                      "style", "pitfalls"]
CN_SENTENCE_SECTION_KEYS = ["meaning", "concepts", "relations", "structure",
                            "style", "pitfalls"]
IMAGE_PROMPT = (
    "只输出结果本身，不要描述分析过程。图中出现公式时一律用 LaTeX 表示（反斜杠双写）；"
    "辨认不清的内容直接说明，不要编造。"
)

# v9 section 4: the generic template applies to B-new labels only.
GENERIC_PROMPT = (
    "你是通用解析专家，服务于桌面词典。用户输入一段内容（可能是词、句、段落、公式或截图文字），"
    "读者希望能跨学科、多角度理解它。严格按 JSON 输出，禁止代码围栏。用清晰的中文，"
    "分块给出：它是什么、核心意思、结构或组成、常见用法或例子、必要的背景与来源、"
    "不同视角下的理解与争议。"
)
GENERIC_FIELDS = ["title", "what_is_it", "core_meaning", "structure", "examples",
                  "background", "perspectives", "caveats"]
GENERIC_SECTION_KEYS = ["what_is_it", "core_meaning", "structure", "examples",
                        "background", "perspectives", "caveats"]
NEW_CATEGORY = "票25新增英语句子"
NEW_CRITERIA = "票25：英文完整句子，含主谓宾结构与时态"
USER_TEMPLATE = "【票25用户改过的通用模板】按句子结构分层解释，并给出两种译法。"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _restore():
    # getattr keeps collection green when the migration is missing: RED is a
    # named assertion failure, not an ImportError.
    return getattr(settings_mod, "restore_factory_route_templates", None)


def _polluted_config():
    """Hand-built polluted user config: factory prompts all clobbered, two user
    edits and one non-factory route that must survive untouched."""
    data = load_defaults().as_dict()
    for rid in FACTORY_IDS:
        data["routes"][rid]["prompt"] = POLLUTED
    data["route_prompts"] = {rid: POLLUTED for rid in FACTORY_IDS}
    # User-authored values (not placeholders): never overwrite these.
    data["routes"]["中文词语"]["prompt"] = USER_WORD
    data["route_prompts"]["中文词语"] = USER_WORD
    # Non-factory route: v9 generic template applies only to B-new labels, and
    # its user text is authoritative here.
    data["routes"]["英语句子"] = {
        "id": "英语句子", "label": "英语句子", "enabled": True,
        "query_type": "free", "kind": "route", "prompt": POLLUTED,
        "sections": {}, "fields": [], "derived_template_source": "decision_model",
    }
    data["route_prompts"]["英语句子"] = "翻译成中文。"
    data["config_version"] = 9
    return data


def _composed(settings, route_id):
    intent = next(i for i in settings.intents if i.primary_route == route_id)
    return compose_prompt(intent, settings)


class TestFactoryTemplateRestore(unittest.TestCase):
    def setUp(self):
        self.data = _polluted_config()
        self.restore = _restore()

    def test_restore_function_exists(self):
        self.assertIsNotNone(self.restore,
                             "缺少 restore_factory_route_templates 迁移函数")

    def test_each_factory_route_gets_its_own_prompt_fields_sections(self):
        self.assertIsNotNone(self.restore)
        changed = self.restore(self.data)
        self.assertTrue(changed, "被污染配置必须报告已迁移")

        en = self.data["routes"]["英语单词"]
        self.assertEqual(en["prompt"], EN_PROMPT)
        self.assertEqual(list(en["fields"]), EN_FIELDS)
        self.assertEqual(list(en["sections"]), EN_SECTION_KEYS)
        self.assertIn("音标", en["sections"]["phonetic"])

        sentence = self.data["routes"]["中文句解"]
        self.assertEqual(sentence["prompt"], CN_SENTENCE_PROMPT)
        self.assertEqual(list(sentence["fields"]), CN_SENTENCE_FIELDS)
        self.assertEqual(list(sentence["sections"]), CN_SENTENCE_SECTION_KEYS)
        self.assertIn("依据", sentence["sections"]["structure"])

        self.assertEqual(self.data["route_prompts"]["英语单词"], EN_PROMPT)
        self.assertEqual(self.data["route_prompts"]["中文句解"], CN_SENTENCE_PROMPT)
        self.assertEqual(self.data["route_prompts"]["图片识别"], IMAGE_PROMPT)
        self.assertEqual(list(self.data["routes"]["图片识别"]["fields"]), [])
        self.assertEqual(dict(self.data["routes"]["图片识别"]["sections"]), {})

        # 全部 11 个出厂路由都按 v9 第五节各归各位（期望值来自出厂 spec，
        # 不是从被测实现读回）；绝不出现「所有标签刷成同一套」。
        spec = (Path(settings_mod.__file__).resolve().parents[2]
                / "spec" / "builtin_settings.json")
        builtin = json.loads(spec.read_text(encoding="utf-8"))["routes"]
        self.assertEqual(len(builtin), len(FACTORY_IDS))
        for rid in FACTORY_IDS:
            source = builtin[rid]
            route = self.data["routes"][rid]
            if rid == "中文词语":   # 用户改过的模板：只回填结构、prompt 原样保留
                self.assertEqual(route["prompt"], USER_WORD)
                self.assertEqual(self.data["route_prompts"][rid], USER_WORD)
            else:
                self.assertEqual(route["prompt"], source["prompt"], rid)
                self.assertEqual(self.data["route_prompts"][rid],
                                 source["prompt"], rid)
            self.assertEqual(list(route.get("fields") or []),
                             list(source.get("fields") or []), rid)
            self.assertEqual(dict(route.get("sections") or {}),
                             dict(source.get("sections") or {}), rid)
        restored = [self.data["route_prompts"][rid] for rid in FACTORY_IDS
                    if rid != "中文词语"]
        self.assertEqual(len(set(restored)), len(restored),
                         "出厂路由不能刷成同一套通用模板")
        # 各归各位：两条不同路由绝不能被刷成同一套模板
        self.assertNotEqual(en["prompt"], sentence["prompt"])

    def test_user_edited_prompts_and_non_factory_route_are_preserved(self):
        self.assertIsNotNone(self.restore)
        self.restore(self.data)
        self.assertEqual(self.data["routes"]["中文词语"]["prompt"], USER_WORD)
        self.assertEqual(self.data["route_prompts"]["中文词语"], USER_WORD)
        self.assertEqual(self.data["routes"]["英语单词"]["prompt"], EN_PROMPT)
        self.assertEqual(self.data["route_prompts"]["英语单词"], EN_PROMPT)
        self.assertEqual(self.data["routes"]["英语句子"]["prompt"], POLLUTED)
        self.assertEqual(self.data["route_prompts"]["英语句子"], "翻译成中文。")
        self.assertEqual(self.data["routes"]["英语句子"]["sections"], {})

    def test_restore_is_idempotent(self):
        self.assertIsNotNone(self.restore)
        self.assertTrue(self.restore(self.data))
        once = copy.deepcopy(self.data)
        self.assertFalse(self.restore(self.data), "重复迁移不能再改动配置")
        self.assertEqual(self.data, once)


class _TempConfigHome(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.real_config = Path.home() / ".config" / "clip-llm02" / "settings.json"
        self.real_mtime = (self.real_config.stat().st_mtime_ns
                           if self.real_config.exists() else None)

    def tearDown(self):
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _disk(self):
        path = config_mod.config_path()
        self.assertTrue(path.exists(), f"load_config 未写盘：{path}")
        return json.loads(path.read_text(encoding="utf-8"))

    def _assert_real_config_untouched(self):
        mtime = (self.real_config.stat().st_mtime_ns
                 if self.real_config.exists() else None)
        self.assertEqual(mtime, self.real_mtime, "真实用户配置被测试改动了")


class TestPollutedConfigMigrationEndToEnd(_TempConfigHome):
    def test_polluted_config_restores_each_route_persists_and_survives_restart(self):
        path = config_mod.config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(_polluted_config(), ensure_ascii=False,
                                   indent=2), encoding="utf-8")

        with patch.object(gateway_mod.urllib.request, "urlopen",
                          side_effect=AssertionError("票据25不得发起真实网络调用")):
            settings = config_mod.load_config()

            disk = self._disk()
            self.assertEqual(disk["routes"]["英语单词"]["prompt"], EN_PROMPT)
            self.assertEqual(list(disk["routes"]["英语单词"]["sections"]),
                             EN_SECTION_KEYS)
            self.assertIn("音标", disk["routes"]["英语单词"]["sections"]["phonetic"])
            self.assertEqual(disk["route_prompts"]["英语单词"], EN_PROMPT)

            self.assertEqual(disk["routes"]["中文句解"]["prompt"], CN_SENTENCE_PROMPT)
            self.assertEqual(list(disk["routes"]["中文句解"]["sections"]),
                             CN_SENTENCE_SECTION_KEYS)
            self.assertEqual(disk["route_prompts"]["中文句解"], CN_SENTENCE_PROMPT)
            self.assertNotEqual(disk["route_prompts"]["英语单词"],
                                disk["route_prompts"]["中文句解"])

            self.assertEqual(disk["route_prompts"]["图片识别"], IMAGE_PROMPT)
            self.assertEqual(list(disk["routes"]["图片识别"]["fields"]), [])
            self.assertEqual(dict(disk["routes"]["图片识别"]["sections"]), {})

            # 用户改过的 prompt / 非出厂路由原样保留
            self.assertEqual(disk["route_prompts"]["中文词语"], USER_WORD)
            self.assertEqual(disk["routes"]["中文词语"]["prompt"], USER_WORD)
            self.assertEqual(disk["route_prompts"]["英语单词"], EN_PROMPT)
            self.assertEqual(disk["route_prompts"]["英语句子"], "翻译成中文。")

            # 运行期与磁盘一致，compose_prompt 拿到出厂详细指令而非空泛占位
            self.assertEqual(settings.route_prompts["英语单词"], EN_PROMPT)
            self.assertEqual(settings.routes["英语单词"]["sections"],
                             disk["routes"]["英语单词"]["sections"])
            composed = _composed(settings, "英语单词").prompt
            self.assertTrue(composed.startswith(EN_PROMPT),
                            f"system 没拿到英语单词出厂指令：{composed[:80]}")
            self.assertNotIn(POLLUTED, composed)

            # 重启仍在：第二次 load_config 不再产生变化
            restarted = config_mod.load_config()
            self.assertEqual(restarted.route_prompts["英语单词"], EN_PROMPT)
            self.assertEqual(restarted.route_prompts["中文句解"], CN_SENTENCE_PROMPT)
            self.assertEqual(self._disk(), disk, "重启后磁盘配置发生漂移")
            self.assertEqual(restarted.route_prompts["中文词语"], USER_WORD)
            self.assertEqual(restarted.route_prompts["英语句子"], "翻译成中文。")

        self._assert_real_config_untouched()


class TestNewCategoryGenericTemplateEndToEnd(_TempConfigHome):
    def test_new_category_gets_generic_template_user_edit_survives_restart(self):
        with patch.object(gateway_mod.urllib.request, "urlopen",
                          side_effect=AssertionError("票据25不得发起真实网络调用")):
            self.dlg = SettingsDialog(load_defaults())
            b = json.loads(self.dlg.decision_model_json_edit.toPlainText())
            self.assertNotIn(NEW_CATEGORY, b, "夹具类别必须是出厂配置里没有的")
            b[NEW_CATEGORY] = NEW_CRITERIA
            self.dlg.decision_model_json_edit.setPlainText(
                json.dumps(b, ensure_ascii=False, indent=2))
            self.dlg.decision_model_json_apply.click()

            route = self.dlg.data["routes"].get(NEW_CATEGORY)
            self.assertIsNotNone(route, "B 新类别必须派生同名路由")
            self.assertEqual(self.dlg.data["route_prompts"].get(NEW_CATEGORY),
                             GENERIC_PROMPT)
            self.assertEqual(list(route.get("fields") or []), GENERIC_FIELDS)
            self.assertEqual(list(route.get("sections") or {}),
                             GENERIC_SECTION_KEYS)

            # 用户在模板页（真实控件）改成自己的文案，随后只点右下角确定
            idx = self.dlg.route_combo.findData(NEW_CATEGORY)
            self.assertGreaterEqual(idx, 0)
            self.dlg.route_combo.setCurrentIndex(idx)
            # v10 票据 26：编辑区是完整 JSON，走真实控件只改 prompt 字段
            set_editor_prompt(self.dlg, USER_TEMPLATE)
            self.assertEqual(self.dlg.data["route_prompts"][NEW_CATEGORY],
                             USER_TEMPLATE)

            ok = self.dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
            ok.click()
            self.assertEqual(self.dlg.result(), QDialog.Accepted)

            disk = self._disk()
            self.assertEqual(disk["route_prompts"][NEW_CATEGORY], USER_TEMPLATE)
            self.assertEqual(list(disk["routes"][NEW_CATEGORY]["fields"]),
                             GENERIC_FIELDS)
            self.assertEqual(list(disk["routes"][NEW_CATEGORY]["sections"]),
                             GENERIC_SECTION_KEYS)

            restarted = config_mod.load_config()  # 重启：从磁盘重新加载
            self.assertEqual(restarted.route_prompts[NEW_CATEGORY], USER_TEMPLATE)
            composed = _composed(restarted, NEW_CATEGORY).prompt
            self.assertTrue(composed.startswith(USER_TEMPLATE),
                            f"约束链末环没读到用户文案：{composed[:80]}")

        self._assert_real_config_untouched()


class TestSettingsDialogRoutesJsonBlockRemoved(unittest.TestCase):
    """v9 change 3: hide the routes JSON block, keep the two radio buttons."""

    def setUp(self):
        self._urlopen_patch = patch.object(
            gateway_mod.urllib.request, "urlopen",
            side_effect=AssertionError("票据25不得发起真实网络调用"))
        self._urlopen_patch.start()
        self.addCleanup(self._urlopen_patch.stop)
        self.dlg = SettingsDialog(load_defaults())

    def tearDown(self):
        self.dlg.close()

    def test_routes_json_block_is_absent_from_real_dialog(self):
        with patch.object(gateway_mod.urllib.request, "urlopen",
                          side_effect=AssertionError("票据25不得发起真实网络调用")):
            labels = [label.text() for label in self.dlg.findChildren(QLabel)]
            self.assertNotIn("路由 JSON（唯一事实源）", labels,
                             "设置页仍在显示「路由 JSON（唯一事实源）」区块")
            self.assertIsNone(self.dlg.findChild(QPlainTextEdit, "routesJsonEdit"),
                              "设置页仍暴露 routes JSON 编辑框")
            buttons = [b.text() for b in self.dlg.findChildren(QPushButton)]
            self.assertNotIn("从 JSON 载入路由与模板", buttons,
                             "设置页仍暴露 JSON 载入按钮")

    def test_two_mutually_exclusive_source_radios_remain(self):
        radios = self.dlg.findChildren(QRadioButton)
        texts = [r.text() for r in radios]
        self.assertIn("本地分类器（正则、离线、零 token）", texts)
        self.assertIn("决策模型（Agnes SystemOne、需联网）", texts)
        local = next(r for r in radios if r.text().startswith("本地分类器"))
        decision = next(r for r in radios if r.text().startswith("决策模型"))
        self.assertIsNotNone(self.dlg.short_source_group)
        self.assertEqual(self.dlg.short_source_group.exclusive(), True)
        local.setChecked(True)
        decision.setChecked(True)
        self.assertFalse(local.isChecked(), "两个开关必须互斥")
        self.assertTrue(decision.isChecked())

    def test_routes_single_source_data_contract_still_exists(self):
        # 只移除 UI 展示；数据层仍由 B 单向派生、仍禁止反向写回。
        self.assertTrue(callable(getattr(settings_mod, "apply_routes_json", None)))
        self.assertTrue(callable(
            getattr(settings_mod, "apply_decision_model_json", None)))
        self.assertTrue(getattr(settings_mod, "JSON_WRITEBACK_FORBIDDEN"))


if __name__ == "__main__":
    unittest.main()
