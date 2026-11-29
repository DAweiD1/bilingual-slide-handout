---
name: bilingual-slide-handout
description: >
  把英文课程课件（PPT 导出的 PDF）做成「英文原版截图 + 中文翻译 + 中文讲解」的逐页对照讲义。
  两种产物对应两条独立流程：要打印 / PDF → 走 PDF 流程（build_handout.py，A4 横向、一页对一页）；
  要网页 / HTML / 交互 / 手机看 → 走 HTML 流程（build_web.py，单文件，带目录、搜索、自测模式、术语表）。
  用户没指定产物时默认 PDF 并在交付时提示可加 HTML 版；两种都要走流程 C。
  当用户给出英文课件/PPT/PDF，要求中英对照、逐页翻译、精读讲义、双语笔记、复习资料，
  或说「按这个样式把第 X 章也做了」「照上次那样做一份」时使用。
allowed-tools:
  - Read
  - Write
  - Edit
  - Bash
  - Glob
  - Grep
  - AskUserQuestion
metadata:
  trigger: 英文课件 → 逐页「截图 + 中文翻译 + 中文讲解」对照讲义（按需选 PDF / HTML 流程）
  source: 基于 FINA 5XXX《固定收益分析》第 1 章讲义的制作与 20+ 轮返工固化
  revision: "2026-11-30"
---

# 双语课件讲义（bilingual slide handout）

输入一份英文课件 PDF（每页一张幻灯片），输出与原课件 **严格逐页对应** 的讲义。
**先按用户要的产物选流程，再动手**；两条流程共用同一份内容，只有后半段不同。

## 零、先选流程（动手前必做）

| 用户怎么说 | 产物 | 走哪条流程 |
|---|---|---|
| 「出 PDF」「打印」「A4」「交作业」「上次那种 PDF」 | PDF | **流程 A** |
| 「HTML」「网页版」「双击打开」「手机上能看」「要搜索 / 交互 / 自测」 | HTML | **流程 B** |
| 「两种都要」「PDF 和网页各来一份」 | PDF + HTML | **流程 C**（先 A 后 B） |
| 没提产物 | PDF（历史默认） | **流程 A**，交付时补一句「需要的话可以再出 HTML 版」 |

**四条铁律：**

1. **内容只写一份**：`content.json` 是两种产物唯一的内容源。HTML 不另写内容、不改页序、不重排讲解。
2. **按请求交付**：要 HTML 就交 HTML（拿 PDF 顶替 = 不合格）；要 PDF 就交 PDF（想加 HTML 先问一句）。
3. **差异只在后半段**：拆页、写内容是公共步骤；取色只服务 PDF（A/C 必做，B 可跳过）；
   术语表只服务 HTML（B/C 可选，A 不需要）。
4. **中途换产物**（先要 PDF、后来又要 HTML）：不用重写内容，补 `out_html`（+ 可选 `glossary`）后直接跑流程 B；
   反过来要先补 `extract_colors.py` 和 `out_pdf`，再跑流程 A。

### 两条流程对照

| 步骤 | 流程 A（PDF） | 流程 B（HTML） |
|---|---|---|
| 拆页 `render_slides.py` | 必需 | 必需 |
| 写 `content.json` | 必需 | 必需（同一份） |
| `extract_colors.py` 取色 | **必需** | 可跳过（HTML 不使用 `colors`） |
| `glossary.json` 术语表 | 不需要 | 可选，15–35 条最佳 |
| course.json 关键字段 | `out_pdf` | `out_html`（+ `glossary`） |
| 构建脚本 | `build_handout.py` | `build_web.py` |
| 自检 | 构建内置体检 + `qa/page-XX.png` | `qa_web.py` + `qa-web/*.png` |
| 产物 | `out/*.pdf`（A4 横向） | `out/*.html`（单文件 1–2 MB，离线可用） |
| 交付命名 | `课程号_章号_章名_中英对照精读讲义.pdf` | `课程号_章号_中英对照精读讲义.html` |

## 一、硬规则 · 内容与 PDF（流程 A / C 适用，违反要返工）

1. **一页对一页**：PDF 第 n 页 = 原课件第 n 页。不插封面页、不在前面插目录页；页数不相等直接报错。
2. **左栏只有截图**：不放图注、不放「PPT 第 n 页」、不放章节导航、不放术语表。截图满栏宽（148mm），顶部对齐，带浅边框 + 圆角 + 轻投影。
3. **全文档只有一个页码**：页脚右侧 `第 n 页 / 共 N 页`。页眉、图注、正文里都不出现页码或「本文档页 = PPT 页」之类的说明。
4. **右栏两个小节，标题固定**：`翻译`、`讲解`（不要写成「中文对照」「中文讲解」，也不要加英文副标题）。
5. **翻译颜色逐层照抄原文**：原文什么颜色，译文就什么颜色。深色（近黑/深板岩）统一纯黑 `#000`；原文用青/靛的层级照抄色值（见取色步骤）。讲解部分是我们自己的文字，一律黑色。
6. **表格按原文体量做**：有原文参照时按原文的相对大小；表格宽度由内容决定（`width:auto`、居中），**不铺满整行**；白底 + 细横线，不用彩色格子。原文表头是黑底白字的，翻译也做黑底白字。
7. **公式用 TeX 真排版，不要写成纯文本**：行内 `$...$`，独立成行用 `math` 块；带标注用
   `\underbrace{...}_{\text{支付市场}}`。缩写正体（`\mathrm{LIBOR}`）、百分号转义（`\%`）；
   KaTeX 在内嵌资源里渲染（离线，PDF/HTML 都支持）。
   `eqtab` 只在原文确实是二维表格时使用——不要把算式降级成「几行文字 + 表格」的代码感排版。
8. **讲解先解剖、后延伸**：先把本页的概念/公式逐项讲透（是什么、钱怎么流、符号各代表什么），再谈后续章节、现实案例等延伸；有空间才写延伸。
9. **不设「考点提示」块**：不要单独的粉色/彩色提示框，考点内容以普通知识点的形式写进讲解。
10. **数字必须核对**：原文表格逐项比对；图表读数用像素/坐标校准，不凭目测。

## 二、硬规则 · HTML 版（流程 B / C 适用）

11. **不换内容，只换读法**：页序、`翻译` / `讲解` 的对应关系与 PDF 完全一致；HTML 只是更好的屏幕阅读方式。
12. **单文件、离线**：图片 WebP 无损内嵌，不引用本地文件或网络资源；双击即开，可整个文件发给别人。
13. **不做术语表也要能跑**：`glossary.json` 是可选项；没有它时正文粗体照常加粗，术语抽屉显示提示。
14. **自检必须全绿**：交付前跑 `qa_web.py`，有失败项（破图、横向溢出、搜索无结果、模式失效、灯箱打不开）先修再交。
15. **导航交给页面结构**：页码、节号、当前进度由页头/目录/翻页器承担，正文里不重复写页码。

## 三、公共步骤（A、B、C 都要）

### 0. 准备

```bash
python3 -c "import fitz, playwright, PIL; print('ok')"   # PyMuPDF / Playwright / Pillow
```

`.pptx` 先转 PDF：

```bash
soffice --headless --convert-to pdf --outdir ./ 原文件.pptx
```

在工作区建构建目录（例如 `<课程>/.build_ch03/`），`course.json`、`content.json` 放进去。

公式用 TeX 写（`$...$` / `math` 块），KaTeX 资源已随 skill 附带（`scripts/web/vendor/katex/`），
构建时自动内联进 PDF/HTML，**无需联网、无需 Node**；写法见 `references/writing-guide.md` 的「TeX 书写约定」。

### 1. 拆页 + 找图表页

```bash
SKILL=~/.claude/skills/bilingual-slide-handout
python3 $SKILL/scripts/render_slides.py 课件.pdf --out .build_ch03 --detect
python3 $SKILL/scripts/render_slides.py 课件.pdf --out .build_ch03 --crop 5,6,9,12,18
```

产物：`slides/s01.png…`（整页）、`slides/c05.png…`（裁白）、`source-text.md`（逐页文字，写译稿用）、
`candidates.json`（疑似图表页）。图表页在内容里标 `"crop": true`。

### 2. 写内容（分批）

按 `references/content-schema.md` 写 `content.json`。建议先写前 3 页跑通版式，再分批写，
每批 7–10 页构建一次。写作规范见 `references/writing-guide.md`。

> 只做 HTML 时不用等取色：`content.json` 不写 `colors` 也能构建；
> 以后要补 PDF 再跑 `extract_colors.py --patch content.json`。

## 四、流程 A：PDF 版

### A1. 提取原文配色（必做，不要目测）

```bash
python3 $SKILL/scripts/extract_colors.py 课件.pdf                 # 先看每页每级颜色
python3 $SKILL/scripts/extract_colors.py 课件.pdf --patch content.json
```

规则：项目符号 `•` = 一级、`▫` = 二级、Wingdings 私有区符号（`\uf096` 等）= 三级；
脚本按字号兜底。深色/白色会自动记为「无」（译文用纯黑）。自动结果要肉眼抽查 3–5 页。

### A2. 配置 course.json

填 `course` / `chapter` / `doc_tag` / `source_pdf` / `slides_dir` / `content` / `out_pdf`；
版式字段缺省即可（见 `references/content-schema.md`、`references/layout-spec.md`）。

### A3. 构建 + 自动体检

```bash
python3 $SKILL/scripts/build_handout.py --config .build_ch03/course.json
```

脚本：生成 HTML → Chrome 打印 PDF → 写元数据与书签 → 体检。**退出码 1 = 不合格**：
页数不符、页面尺寸错、缺图、页码错、字样残留、右栏溢出（>0.2mm）、文字过少，都会列出来。
产物：`out/*.pdf`、`qa/page-XX.png`（逐页位图）、`qa/report.json`。

### A4. 人工复核

按 `references/qa-checklist.md` 的 B 节，逐页看 `qa/page-XX.png`，抽查颜色、表格、公式、页码。
公式重点看：是否渲染成数学排版（不是 TeX 源码）、上下标与分式正确、独立公式不出栏。

### A5. 交付

成品放到课程目录 `中英对照讲义/`，命名 `课程号_章号_章名_中英对照精读讲义.pdf`。
汇报要点：页数、一页对一页结论、颜色/表格/公式表处理、体检结果。

## 五、流程 B：HTML 版

### B1.（可选）取色

HTML 不使用译文颜色，**只做 HTML 可跳过**；如果以后还要出 PDF，就在这一步把色值补上（A1 命令）。

### B2. 配置 course.json

在 A2 的基础上补：

```json
{
  "title": "FINA 5XXX 第 1 章 固定收益市场导论 · 中英对照精读讲义",
  "out_html": "out/FINA5XXX_Ch01_中英对照精读讲义.html",
  "glossary": "glossary.json"
}
```

`out_html` 必填；`glossary` 可选；`title` / `course_zh` / `doc_id` 可选。字段细节见 `references/web-spec.md`。
`out_pdf` 与 PDF 版式字段在 HTML 流程里不生效，保留不冲突。

### B3. 写术语表（可选，推荐）

`glossary.json`，15–35 条本章核心概念：

```json
{"terms": [{"id": "no-arbitrage", "zh": "无套利", "en": "no arbitrage",
            "def": "一句话释义，脱离上下文也能读懂。", "aliases": ["无套利", "无套利条件"]}]}
```

`aliases` 要覆盖正文里实际出现的粗体写法（如 `抵押品与折扣（haircut）`），否则链不上。
写不出来就先留空，HTML 仍可正常构建。

### B4. 构建

```bash
python3 $SKILL/scripts/build_web.py --config .build_ch03/course.json
```

产物是**单文件 HTML**（图片 WebP 无损内嵌，约 1–2 MB/20 页），双击即开、离线可用；
同时写 `work/web-build.json`（页数、术语链接数、未命中术语、告警）。

### B5. 浏览器自检（必须）

```bash
python3 $SKILL/scripts/qa_web.py --html out/xxx.html --out qa-web \
    --expect-pages 20 --expect-glossary 33 --expect-sections 6
```

检查：页数/破图/目录/分节、sticky 原文、表格横滚提示、搜索并高亮、三种模式、字号、深浅色、
术语抽屉、灯箱、移动端 390px、打印样式、公式渲染。**退出码 1 = 有失败项**，截图在 `qa-web/`；
构建日志会打印「公式 N 条」。

### B6. 人工复核

看 `qa-web/` 截图（桌面 / 深色 / 自测 / 灯箱 / 手机）：字号与行宽是否舒服、术语下划线是否过多、
表格是否可横滚、公式表是否对齐、文案在手机上是否被浮动翻页器挡住。

### B7. 交付

成品放到课程目录 `中英对照讲义/`，命名 `课程号_章号_中英对照精读讲义.html`。
汇报要点：页数、术语条数、自检是否全绿、截图位置、**双击打开**（`file://`）即可用。

## 六、流程 C：两份都要

1. 先跑 **流程 A**（内容与 PDF 定稿：版式问题在 PDF 阶段最容易暴露）。
2. 再补 `out_html` / `glossary`，跑 **流程 B**（复用 `slides/` 与同一份 `content.json`）。
3. 取色只需在 A 做一次；B 不再动内容，只补术语表与 HTML 配置。
4. 交付时两份放同一目录，文件名同章号，报告里分别写 PDF 与 HTML 的验收结果。

## 七、常见坑

| 现象 | 原因 | 处理 |
|---|---|---|
| 多出空白页 / 内容被切 | 右栏溢出 | 看体检报告里的溢出 mm 数：删冗余、合并知识点、降 0.1–0.2pt 字号 |
| 中文变方框 | 本机无 PingFang | `course.json` 的 `fonts.cjk` 换成系统字体（如 Noto Sans CJK SC） |
| 表格铺满整行、显空 | 用了 `width:100%` | 保持默认 `width:auto`，靠内容撑开；原文表小就小 |
| 公式排版变成两行公式 | 用了 `fm` 块 | 改用 `eqtab` 块（rows + ann_rows） |
| 颜色对不上原文 | 目测猜色 | 用 `extract_colors.py` 从原 PDF 读数，并抽查 |
| 页码重复 | 模板改动 | 只保留页脚 `.pf-r`，其余位置不要写页码 |
| 要 HTML 却只出了 PDF | 流程选错 | 回流程 B：补 `out_html` 后跑 `build_web.py`，内容不用重写 |
| 把 `build_handout.py --html-only` 的产物当成网页版 | 那个只是打印预览用的 HTML | 交互版必须用 `build_web.py`（流程 B）；`--html-only` 只用于排查 PDF 版式 |
| HTML 术语一条都没链接 | `aliases` 与正文粗体写法不一致 | 看构建输出的「未命中术语」告警，把实际写法加进 `aliases` |
| 手机上看公式表被截断 | 表格宽于屏幕 | 正常，`tbl-wrap` 可横滚并有「左右滑动」提示；不要压成换行 |
| 改了 CSS/JS 但 HTML 没变 | 只改了 `scripts/web/` 源文件 | 重新跑 `build_web.py`（样式与脚本是内联进产物的） |
| HTML 打不开 / 图片空白 | 引用了外链图片或被预览工具拦截 | 产物是单文件自包含；直接在本机浏览器双击打开 |
| HTML 体积偏大 | 课件截图多/分辨率高 | 正常，WebP 无损已压到 PNG 的 1/3；不要改外链（会破坏单文件） |
| 公式显示成 `$P=\sum...$` 源码 | 没被 KaTeX 处理：缺 `$` 包裹、`%` 未转义或括号不配对 | 看构建日志的公式数/浏览器 console；按 writing-guide 的 TeX 约定改 |
| 手机/窄栏出现横向滚动条 | 行内公式过长 | 改用 `math` 块独立成行，或把大分式换成 `\frac`、缩短公式 |
| PDF 里公式字体缺字/变形 | KaTeX 字体未嵌入（改过模板） | 确认样式里含 `katex_css()`（字体 base64），打印前等 `document.fonts.ready` |

## 八、参考文件

- `references/layout-spec.md` — PDF 版式规格：页面/两栏/字号/颜色/页眉页脚/表格/公式表/导读句
- `references/content-schema.md` — `course.json` 与 `content.json` 字段、块类型、公式写法（两种产物共用）
- `references/writing-guide.md` — 翻译忠实度、颜色规则、表格与公式表、讲解写法、数字核对
- `references/qa-checklist.md` — 分流程验收清单（A/B/C）+ 故障排查
- `references/web-spec.md` — HTML 版规格：结构、交互、扩展字段、glossary.json、定制点
- `examples/` — 可直接改用的 course/content/glossary 样例（第 1 章 6 页）
- `scripts/render_slides.py`、`scripts/extract_colors.py` — 拆页与取色
- `scripts/mathkit.py` + `scripts/web/vendor/katex/` — 公式渲染（TeX → KaTeX，内嵌离线）
- `scripts/build_handout.py` — 流程 A 构建 + 体检
- `scripts/build_web.py`、`scripts/qa_web.py` — 流程 B 构建与浏览器自检

## 九、参考成品

`FINA 5XXX Fixed Income Analysis/中英对照讲义/` 下同名两份：

- `FINA5XXX_Ch01_固定收益市场导论_中英对照精读讲义.pdf`（流程 A 产物；20 页，第 n 页 = 原课件第 n 页）
- `FINA5XXX_Ch01_中英对照精读讲义.html`（流程 B 产物；33 条术语、6 个分节、三种阅读模式）

新任务先看这两份成品确认版式、文风与交互形态。