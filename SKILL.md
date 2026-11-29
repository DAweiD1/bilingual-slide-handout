---
name: bilingual-slide-handout
description: >
  把英文课程课件（PPT 导出的 PDF）做成「英文原版截图 + 中文翻译 + 中文讲解」的逐页对照讲义。
  默认出 A4 横向 PDF；同一份内容还能构建成单文件交互 HTML（目录、搜索、自测模式、术语速查、原图放大）。
  当用户给出英文课件/PPT/PDF，要求中英对照、逐页翻译、精读讲义、双语笔记、复习资料，
  或说「按这个样式把第 X 章也做了」「照上次那样做一份」「做成网页版 / HTML 版」时使用。
allowed-tools:
  - Read
  - Write
  - Edit
  - Bash
  - Glob
  - Grep
  - AskUserQuestion
metadata:
  trigger: 英文课件 → 逐页「截图 + 中文翻译 + 中文讲解」对照讲义
  source: 基于 FINA 5XXX《固定收益分析》第 1 章讲义的制作与 20+ 轮返工固化
  revision: "2026-11-30"
---

# 双语课件讲义（bilingual slide handout）

输入一份英文课件 PDF（每页一张幻灯片），输出与原课件 **严格逐页对应**的讲义，两种形态共用一份内容：

| 产物 | 脚本 | 用途 |
|---|---|---|
| A4 横向 PDF | `build_handout.py` | 打印、交作业式阅读；左栏原文截图、右栏「翻译」+「讲解」 |
| **单文件 HTML** | `build_web.py` | 屏幕/手机阅读：目录联动、全文搜索、对照/沉浸/自测三种模式、术语速查、原图放大、阅读进度 |

HTML 版不改变「第 n 页 = 原课件第 n 页」和左右对应关系，只改变读法。

## 一、硬规则（违反就要返工）

1. **一页对一页**：PDF 第 n 页 = 原课件第 n 页。不插封面页、不在前面插目录页；页数不相等直接报错。
2. **左栏只有截图**：不放图注、不放「PPT 第 n 页」、不放章节导航、不放术语表。截图满栏宽（148mm），顶部对齐，带浅边框 + 圆角 + 轻投影。
3. **全文档只有一个页码**：页脚右侧 `第 n 页 / 共 N 页`。页眉、图注、正文里都不出现页码或「本文档页 = PPT 页」之类的说明。
4. **右栏两个小节，标题固定**：`翻译`、`讲解`（不要写成「中文对照」「中文讲解」，也不要加英文副标题）。
5. **翻译颜色逐层照抄原文**：原文什么颜色，译文就什么颜色。深色（近黑/深板岩）统一纯黑 `#000`；原文用青/靛的层级照抄色值（见下文取色流程）。讲解部分是我们自己的文字，一律黑色。
6. **表格按原文体量做**：有原文参照时按原文的相对大小；表格宽度由内容决定（`width:auto`、居中），**不铺满整行**；白底 + 细横线，不用彩色格子。原文表头是黑底白字的，翻译也做黑底白字。
7. **公式图用「公式表」还原**：原文是带框线、带标注（花括号）的算式排版时，不要压成几行公式 + 备注，要用 `eqtab` 块复刻行列与标注。
8. **讲解先解剖、后延伸**：先把本页的概念/公式逐项讲透（是什么、钱怎么流、符号各代表什么），再谈后续章节、现实案例等延伸；有空间才写延伸。
9. **不设「考点提示」块**：不要单独的粉色/彩色提示框，考点内容以普通知识点的形式写进讲解。
10. **数字必须核对**：原文表格逐项比对；图表读数用像素/坐标校准，不凭目测。

## 二、工作流

### 0. 准备

```bash
python3 -c "import fitz, playwright, PIL; print('ok')"   # PyMuPDF / Playwright / Pillow
```

`.pptx` 先转 PDF：

```bash
soffice --headless --convert-to pdf --outdir ./ 原文件.pptx
```

在工作区建构建目录（例如 `<课程>/.build_ch03/`），把 `course.json`、`content.json` 放在里面。

### 1. 拆页 + 找图表页

```bash
python3 ~/.claude/skills/bilingual-slide-handout/scripts/render_slides.py 课件.pdf --out .build_ch03 --detect
python3 .../render_slides.py 课件.pdf --out .build_ch03 --crop 5,6,9,12,18
```

产物：`slides/s01.png…`（整页）、`slides/c05.png…`（裁白）、`source-text.md`（逐页文字，写译稿用）、
`candidates.json`（疑似图表页）。图表页在内容里标 `"crop": true`。

### 2. 提取原文配色（必做，不要目测）

```bash
python3 .../extract_colors.py 课件.pdf                 # 先看每页每级颜色
python3 .../extract_colors.py 课件.pdf --patch content.json
```

规则：项目符号 `•` = 一级、`▫` = 二级、Wingdings 私有区符号（`\uf096` 等）= 三级；
脚本按字号兜底。深色/白色会自动记为「无」（译文用纯黑）。自动结果要肉眼抽查 3–5 页。

### 3. 写内容（分批）

按 `references/content-schema.md` 写 `content.json`。建议先写前 3 页跑通版式，再分批写，
每批 7–10 页构建一次。写作规范见 `references/writing-guide.md`。

### 4. 构建 + 自动体检

```bash
python3 ~/.claude/skills/bilingual-slide-handout/scripts/build_handout.py --config .build_ch03/course.json
```

脚本会：生成 HTML → Chrome 打印 PDF → 写元数据与书签 → 体检。**退出码 1 = 不合格**：
页数不符、页面尺寸错、缺图、页码错、字样残留、右栏溢出（>0.2mm）、文字过少，都会列出来。

产物：`out/xxx.pdf`、`qa/page-XX.png`（逐页位图）、`qa/report.json`。

### 4b. 构建 HTML 版（要屏幕阅读 / 手机看时）

```bash
python3 ~/.claude/skills/bilingual-slide-handout/scripts/build_web.py --config course.json
```

- course.json 里补 `out_html`（HTML 输出路径）和可选 `glossary`（术语表，见 `references/web-spec.md`）。
- 产物是**单文件** HTML（图片 WebP 无损内嵌，约 1–2 MB），双击即开、离线可用。
- 术语表建议 15–35 条：`{id, zh, en, def, aliases}`；写不出也可以留空。

浏览器自检（截图 + 交互断言）：

```bash
python3 ~/.claude/skills/bilingual-slide-handout/scripts/qa_web.py \
    --html out/xxx.html --out qa-web --expect-pages 20 --expect-glossary 33 --expect-sections 6
```

退出码 1 = 有失败项（破图、横向溢出、搜索无结果、模式失效、灯箱打不开等），截图在 `qa-web/`。

### 5. 人工复核

- PDF：按 `references/qa-checklist.md` 逐页看 `qa/page-XX.png`，抽查颜色、表格、公式表、页码。
- HTML：看 `qa-web/` 截图（桌面 / 深色 / 自测 / 灯箱 / 手机），重点看字号、行宽、表格横滚、术语下划线是否自然。

### 6. 交付

成品放到课程目录下的 `中英对照讲义/`：
- PDF 命名 `课程号_章号_章名_中英对照精读讲义.pdf`
- HTML 命名 `课程号_章号_中英对照精读讲义.html`（与 PDF 同名可省章名）

构建目录保留（`course.json` / `content.json` / `glossary.json` / `slides/`），
下一章复制后改 `course/chapter/source_pdf/content/out_pdf/out_html` 即可。

## 三、常见坑

| 现象 | 原因 | 处理 |
|---|---|---|
| 多出空白页 / 内容被切 | 右栏溢出 | 看体检报告里的溢出 mm 数：删冗余、合并知识点、降 0.1–0.2pt 字号 |
| 中文变方框 | 本机无 PingFang | `course.json` 的 `fonts.cjk` 换成系统字体（如 Noto Sans CJK SC） |
| 表格铺满整行、显空 | 用了 `width:100%` | 保持默认 `width:auto`，靠内容撑开；原文表小就小 |
| 公式排版变成两行公式 | 用了 `fm` 块 | 改用 `eqtab` 块（rows + ann_rows） |
| 颜色对不上原文 | 目测猜色 | 用 `extract_colors.py` 从原 PDF 读数，并抽查 |
| 图片不显示 | 外链图片 | 脚本用 data URI 内嵌；报错先查文件是否存在 |
| 页码重复 | 模板改动 | 只保留页脚 `.pf-r`，其余位置不要写页码 |
| HTML 术语一条都没链接 | glossary.json 的 `aliases` 与正文粗体写法不一致 | 看构建输出的「未命中术语」告警，把正文里的实际写法加进 `aliases` |
| 手机上看公式表被截断 | 表格宽于屏幕 | 正常，`tbl-wrap` 可横滚并有「左右滑动」提示；不要压成换行 |
| 改了 CSS/JS 但 HTML 没变 | 只改了 `scripts/web/` 源文件 | 重新跑 `build_web.py`（它会重新内联样式与脚本） |
| HTML 打不开 / 图片空白 | 用了外链图片或被邮件客户端拦截 | 产物是单文件自包含；直接在本机双击打开，不要用预览类工具 |

## 四、参考文件

- `references/layout-spec.md` — 版式规格：页面/两栏/字号/颜色/页眉页脚/表格/公式表/导读句
- `references/content-schema.md` — `course.json` 与 `content.json` 字段、块类型
- `references/writing-guide.md` — 翻译忠实度、颜色规则、表格与公式表、讲解写法、数字核对
- `references/qa-checklist.md` — 交付检查清单 + 故障排查
- `references/web-spec.md` — **HTML 版规格**：结构、交互、course.json 扩展字段、glossary.json、定制点
- `examples/` — 可直接改用的 course/content/glossary 样例（第 1 章 4 页）
- `scripts/render_slides.py`、`scripts/extract_colors.py`、`scripts/build_handout.py`
- `scripts/build_web.py`、`scripts/qa_web.py` — HTML 构建与浏览器自检

## 五、参考成品

`FINA 5XXX Fixed Income Analysis/中英对照讲义/` 下同名两份：
- `FINA5XXX_Ch01_固定收益市场导论_中英对照精读讲义.pdf`（20 页，第 n 页 = 原课件第 n 页）
- `FINA5XXX_Ch01_中英对照精读讲义.html`（交互版；33 条术语、6 个分节、三种阅读模式）

新任务先看这两份成品确认版式、文风与交互形态。
