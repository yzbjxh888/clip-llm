<div align="center">
  <img src="assets/png/clipllm02-128.png" width="88" alt="clip-llm icon">
  <h1>clip-llm</h1>
  <p><strong>复制一段内容，先看清它是什么，再让 AI 按你想要的角度讲清楚。</strong></p>
  <p>装在电脑上的「智能词典」· 会先判断内容类型，再选解释方式 · 本地优先</p>
  <p>
    <a href="https://github.com/yzbjxh888/clip-llm/releases"><img src="https://img.shields.io/badge/version-0.2.60-7aa7ff" alt="version"></a>
    <img src="https://img.shields.io/badge/python-3.10%2B-green" alt="python">
    <img src="https://img.shields.io/badge/platform-linux-orange" alt="platform">
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="license"></a>
  </p>
</div>

<p align="center">
  <img src="assets/screenshots/09-result-english-word-menu.png" width="420" alt="复制内容后弹出的选择菜单">
  <img src="assets/screenshots/10-result-english-word-detail.png" width="420" alt="结构化解释结果">
</p>
<p align="center"><em>左：复制「settings」后弹出的菜单——先认出是「英语单词」，再列出几种解释方式。右：点选后的结果，读音、义项、词源分块显示，底部还能继续追问。</em></p>

---

## 这是什么

看到一段英文、一个公式、一段代码或一张截图，你通常会整段丢给大模型问一句「这是什么」。这有三个麻烦：每次都要重新想怎么问、答案角度单一、你想要的信息常常没讲到。

clip-llm 把这个动作拆成三步，找了个**专门的「判断员」先认内容**：

1. **判断员认一认**（核心）——你复制内容后，一个擅长做选择题的小模型（叫 SystemOne）先看一眼，从你事先定好的类别里挑一个，比如「英语单词」「LaTeX 公式」「拉丁句子」。它只回答"这是哪一类"，不写长文，所以又快又省。
2. **软件摆出菜单**——按认出来的类别，把这个类别下你配好的几种解释方式列出来让你选。
3. **你选一个，大模型才动手**——只把你点的那种角度连同原文发给**你自己配的**大模型（任何 OpenAI 兼容接口都行，不绑定某一家）。结果排成好看的卡片，还能接着问。

> 一句话：**判断员负责认"这是什么"，你决定"想看哪一面"，大模型负责"把这一面讲清楚"。**

最关键的是：**有哪些类别、每类怎么解释，全是你自己说了算**。改一处设置，菜单和模板会自动跟着变（后面「类别清单」一节会讲）。

就算一个模型都没配，软件也能打开、界面也能看，只是不会真的联网问——方便你先试试手感。

---

## 上手

### 安装

到 [Releases](https://github.com/yzbjxh888/clip-llm/releases) 下载 `.deb` 安装（以发布页实际版本为准）：

```bash
sudo dpkg -i clipllm02_0.2.46_amd64.deb
clipllm02-doctor        # 自检：解释器、包、界面库、环境是否正常
clipllm02-desktop       # 启动
```

包里自带一个最小运行环境，不用额外装依赖。

### 从源码跑

需要 Python 3.10 以上；桌面界面还要 `PySide6-Essentials 6.8` 以上。

```bash
git clone https://github.com/yzbjxh888/clip-llm.git
cd clip-llm
bash scripts/setup.sh                 # 建好运行环境并跑测试
.venv/bin/clipllm02-desktop           # 启动
```

### 第一次用：填模型

1. 启动后按 `F3` 打开设置。
2. 切到「**模型与图片**」页，填三样：**接口地址、密钥（Key）、模型名称**——填的就是你自己用的那个大模型。

<p align="center">
  <img src="assets/screenshots/19-settings-model-skin.png" width="820" alt="模型与图片设置页">
</p>
<p align="center"><em>填「主模型接口地址 / 密钥 / 名称」三项即可。下面的判断员（决策模型）用环境变量提供密钥，出厂自带 11 个类别，一般不用动。</em></p>

判断员（SystemOne）的密钥走环境变量 `AGNES_API_KEY`；类别清单在「拦截」页的 JSON 框里。

保存后就能用。**任何一项留空都不会发网络请求**——这是故意的，让你先体验。配置只写在本机 `~/.config/clip-llm02/settings.json`，**仓库和安装包的都不含任何密钥**。

---

## 核心：判断员怎么认内容

这一节讲"判断员怎么认、菜单从哪来"。看懂它，设置页就都会用了。

### 类别清单：只改一个地方，处处生效

在「设置 → 拦截」页有这样一个框，它是整个软件的**类别清单**——也是你唯一需要维护的地方：

<p align="center">
  <img src="assets/screenshots/14-settings-policy-skin.png" width="820" alt="拦截页：决策模型类别配置">
</p>
<p align="center"><em>第一行 <code>_instructions</code> 告诉判断员"怎么判"；下面每行「类别名:判别描述」定义一个类别。下方还可以开关各种拦截规则。</em></p>

- **改判断标准**：改第一行引号里的文字。
- **加一类**：加一行 `"新类别": "什么内容算这一类"`，软件会自动生成同名的模板和查询方式。
- **删一类**：删掉那一行，对应模板会跟着删。
- **改某一类的描述**：只改那一行的说明，不动这类内容的模板文案。

里面「通用解析」是兜底用的（其他都认不出来时选它），别删。JSON 写错了只会提示、不会保存，放心改。改完点「保存并派生模板」，再点右下角「确定」才真正存盘。

判断员拿到你复制的内容，就是照这张清单挑一个最合适的类别；软件再按类别把解释方式摆到菜单上。**这条链是单向的**：清单是源头，模板和查询方式都是从它变出来的，所以模板页里选类别时只能选清单里已有的。

### 本地规则：不联网的省钱备选（次要）

默认由判断员来认。如果你不想联网判断，也能切到**本地规则**：用特征匹配粗判类别。它不联网、不花钱、断网也能用，但没判断员准，属于备选。

两者互斥，同一时间只有一个生效。如果判断员调用失败（比如网不通），软件会**自动退回本地分类结果**，并提示「决策模型无结果，已用本地分类」——你总能知道这次判断来自哪里。

---

## 怎么用

### 1. 复制内容 → 看它认出什么

复制文字或图片，窗口会自动弹出来（软件在盯着剪贴板）。最上面那行标签（如「中文词语」「化学物质」）就是判断员刚认出的类别，下面列出这类内容**所有启用的解释方式**。

<p align="center">
  <img src="assets/screenshots/12-result-latin-sentence.png" width="820" alt="复制拉丁句子的初判菜单">
</p>
<p align="center"><em>在网页上复制一句拉丁语，菜单认出是「拉丁句子」，列出解释方式，底部还有通用的「其他角度」。</em></p>

- **认错了？** 点「其他 ▾」手动换一个，只重建菜单、不发请求。
- **想不联网？** 到设置里切成本地规则（上一节说的备选）。
- 解释方式带数字序号，但**不是数字键快捷键**；用鼠标点，或方向键配合回车。
- 点「自定义」会展开输入框，可以直接写你想要的解释要求。
- 底部「其他角度」最多 6 条通用视角（历史背景、争议、应用场景等），跟类别无关，一直在。
- 命中硬拦截规则（密钥、超长、网址等）时**完全静默**——不弹窗、不发请求。

### 2. 选一种方式 → 看结果

点选后在当前标签页里直接换成结果，不另开窗口。不管中文词、英文词、公式还是图片，都会排成表格、定义、列表、公式等好读的样子。

<p align="center">
  <img src="assets/screenshots/11-result-latex-formula.png" width="820" alt="LaTeX 公式的结构化解释">
</p>
<p align="center"><em>复制一段 LaTeX 公式，结果给出读法（怎么念）和结构表（每个符号什么意思）。</em></p>

- 返回内容会排成字段表、列表、定义卡和公式。
- 结果下面的输入框回车就能**追问**，自动带上前面的上下文，在同一张卡片里接着答。
- 在结果上选中文字右键，可以直接复制、搜索，或用选中的字开一个新标签查。

### 3. 图片和截图

<p align="center">
  <img src="assets/screenshots/13-result-image-mechanism.png" width="820" alt="图片识别结果：受力分析图解释">
</p>
<p align="center"><em>复制一张物理受力分析图，软件认出是「机制图」，给出简要解释和要点。</em></p>

- **复制图片**：直接把截图或图片复制到剪贴板，软件会单独盯着并弹菜单。默认超过 **2 MB** 的图不自动弹（可在设置里调，`0` 表示不限）。
- **系统截图**：按 `Ctrl+Alt+S` 框选一块区域。识别后先出菜单，**不会自动往下跑**，由你决定下一步。
- 图片识别有四种内置方式：读文字（OCR）、认表格、理解图片、在原图上标注。
- 图片和文字同时出现时按「图片优先」处理；同一次复制的图片和文字会互相压住，避免弹两次。

---

## 设置：什么都能改

按 `F3` 打开设置，左边是 9 个分区，可以点着切换，也能搜索设置项。右下角四个按钮分别是：还原、确定（保存并关闭）、取消、保存。

<p align="center">
  <img src="assets/screenshots/16-settings-query-methods-skin.png" width="820" alt="查询方式设置页">
</p>

九个分区是：`外观 → 拦截 → 提示词模板 → 查询方式 → 其他视角 → 搜索 → 模型与图片 → 知识库 → 行为`。挑几个常用的说说：

**提示词模板**——决定每种内容"用什么话去问大模型"。分两组：文本模板（判断员认出类别后用）和图片模板（截图识别时用）。改类别只能选清单里已有的，保存时自动同步所有引用。

<p align="center">
  <img src="assets/screenshots/15-settings-prompts-skin.png" width="820" alt="提示词模板页">
</p>

**查询方式**——每个类别下面挂哪些解释角度。上面「类别总开关」控制哪些类别启用；下面每个类别组里是它的查询方式（比如「英语单词」下有综合查询、近义词辨析、易混拼写）。

**其他视角**——不管什么类别都能用的通用角度，勾了就出现在菜单底部的「其他角度」。出厂 6 条（历史背景、发展过程、其他解读、争议观点、实际场景、相近概念对比），每条都能改。

<p align="center">
  <img src="assets/screenshots/17-settings-other-views-skin.png" width="820" alt="其他视角页">
</p>

**搜索**——7 个出厂搜索源（百度、维基、arXiv、Google 学术等），可增删改；结果页选中文字右键就能用。

<p align="center">
  <img src="assets/screenshots/18-settings-search-skin.png" width="820" alt="搜索源设置页">
</p>

**知识库**——查询结果会自动存成本地笔记（Markdown 文件），用 Obsidian / Logseq 都能打开。可以改存放目录、开关保存、整理旧分类。

<p align="center">
  <img src="assets/screenshots/20-settings-library-skin.png" width="820" alt="知识库页">
</p>

改完保存，已经打开的标签会就地刷新，是停在菜单还是结果页都保持原样。快捷键冲突会在保存时拦下来。

---

## 主要功能

| 能做什么 | 说明 |
|---|---|
| 判断员先认内容（核心） | 小模型先判断类别，类别清单是唯一源头，模板和查询方式自动跟着变 |
| 本地规则（备选） | 不联网、零花费的粗判；跟判断员互斥，判断员失败时自动顶上 |
| 解释方式菜单 | 按类别列出几十种解释角度，每条都能改 |
| 结果好看好读 | 自动排成表格、列表、定义卡、公式；深浅主题和字号都能调 |
| 接着追问 | 结果页底部直接问，自动带上前面的上下文 |
| 不用来回开窗 | 一个主窗口里完成「菜单 → 结果 → 追问」 |
| 图片识别 | 复制图片或截图 → 视觉模型；四种内置方式 |
| 网页搜索 | 7 个出厂搜索源，选中文字右键就能用，可增删改 |
| 存成笔记 | 一次查询写一篇本地 Markdown，按类别分文件夹 |
| 结果缓存 | 改字体、换主题不用重新请求模型 |
| 键盘友好 | 10 组快捷键，全都能在设置里改 |

### 默认快捷键

| 键 | 作用 |
|---|---|
| `Esc` | 结果页返回菜单；菜单页隐藏窗口 |
| `Alt+Left` | 从结果返回菜单 |
| `Ctrl+T` / `Ctrl+W` | 新标签 / 关标签 |
| `Ctrl+Tab` | 切换标签 |
| `Ctrl+R` | 重新查询 |
| `Ctrl+I` | 打开独立输入框（中文输入走独立进程） |
| `Ctrl+Alt+S` | 系统截图识别 |
| `Ctrl+Shift+G` | 搜索选中的文字 |
| `F3` | 打开设置 |

---

## 命令行

核心功能不依赖图形界面，可以直接在终端跑：

```bash
clipllm02 describe "NaCl"              # 完整链路：输入 → 特征 → 类别 → 菜单
clipllm02 menu "E=mc²"                 # 只看菜单
clipllm02 compose en_word --show-prompt
clipllm02 validate                     # 检查配置是否合法
clipllm02 selftest                     # 跑测试
```

桌面入口：

```bash
clipllm02-desktop --doctor                        # 环境诊断
clipllm02-desktop --offscreen --smoke "NaCl"      # 无显示器冒烟测试
clipllm02-desktop --register-shortcuts            # 注册 GNOME 全局截图快捷键
```

也可以跑 `python -m clipllm02.studio` / `python -m clipllm02.cli`。设 `CLIPLLM_DIAG=1` 会在终端打印详细日志，排查问题用。

---

## 隐私

- 不上传任何使用数据、不写远端日志；只有你主动点了某个查询方式，才会请求你自己配的模型接口。
- 密钥只存在本机配置文件或环境变量里，**不进仓库、不进安装包**；打包脚本会扫描源码，发现疑似密钥就中止。
- 缓存和笔记都写在本机你指定的目录；把电脑给别人前，记得清一下 `~/.config` 和 `~/.cache`。

---

## 当前的不足（如实说）

- 短文本默认走判断员（要联网、要环境变量里的 Key）；判断员失败会自动回退本地分类并提示（v22）。
- 本地规则的候选分数来自出厂常量，还没做证据加权校准；`physics` 暂时没有独立模板。
- `dedup` / `quota` 在部分入口还没统一接好。
- 还不能用「从本地文件选图片」这个入口；目前图片来自剪贴板和系统截图。`interactive` / `annotate` 只是标记位，没有专门界面。
- `docs/` 是先写规格再写代码的产物，个别章节写的是目标而不是现状；被取代的设计记在 `docs/07_DECISIONS.md`。

详见 [docs/07_DECISIONS.md](docs/07_DECISIONS.md) 与 [docs/11_IMAGE_PIPELINE.md](docs/11_IMAGE_PIPELINE.md)。

---

## 开发

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider   # 全量回归
bash scripts/backup.sh      # 源码快照（不含运行环境），存到 dist/
bash scripts/build_deb.sh   # 打 .deb 包
```

```text
├── spec/                     出厂配置（类别、规则、查询方式、搜索源等）
├── src/clipllm02/
│   ├── classify.py           本地类别粗判（次要备选）
│   ├── policy.py             拦截引擎
│   ├── suggest.py            菜单构建
│   ├── prompts.py            提示词组合
│   ├── settings.py           配置读写与校验
│   ├── paths.py              XDG 目录与默认路径（单一事实源）
│   ├── json_render.py        结果排版（JSON / Markdown → 界面）
│   ├── desktop/              窗口基座、网关、缓存
│   └── studio/               统一桌面应用（唯一入口）
├── docs/                     规格与设计决策（01–11）
├── assets/screenshots/       README 里的真实界面截图
├── scripts/                  安装 / 备份 / 打包脚本
└── tests/                    全量回归测试
```

---

## 许可证

[MIT](LICENSE)。欢迎提 issue 和 PR；这是还在打磨的个人项目，接口和配置结构可能随版本调整。
