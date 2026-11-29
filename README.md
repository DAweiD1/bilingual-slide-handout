# bilingual-slide-handout

把英文课程课件（PPT 导出的 PDF）做成「**英文原版截图 + 中文翻译 + 中文讲解**」的逐页对照讲义。

同一份内容可以出两种成品：**A4 横向 PDF**（打印）和**单文件交互 HTML**（屏幕/手机阅读：
目录联动、全文搜索、对照 / 沉浸 / 自测三种模式、术语速查、原图放大、阅读进度）。

This is a [Claude Code / DSH](https://github.com/) skill: drop the folder into `~/.claude/skills/`
and ask the agent to turn an English slide deck into a bilingual, page-by-page handout.

## 产出长什么样

### PDF 版

- A4 横向，**第 n 页 = 原课件第 n 页**（不插封面、不偏移）
- 左栏：原幻灯片截图（满栏宽、顶部对齐、轻投影）
- 右栏：`翻译`（1:1，层级/表格/算式照原文，**颜色逐层照抄原文**）+ `讲解`（先解剖概念/公式，再谈延伸）
- 页脚只有一个页码：`第 n 页 / 共 N 页`
- 图表页自动裁白放大；表格宽度自适应（不铺满）
- 公式用 **TeX / KaTeX** 真排版（行内 `$...$`、独立 `math` 块、`\underbrace` 标注），
  构建时把 KaTeX 字体与脚本内嵌进 PDF/HTML，离线可用

### HTML 版（`build_web.py`）

- 单文件、离线可用（图片 WebP 无损内嵌，约 1–2 MB / 20 页），双击就能看
- 左原文截图（滚动时 sticky 跟随）+ 右「翻译 / 讲解」，仍是逐页对应
- 三种阅读模式：`对照` / `沉浸`（单栏宽行距）/ `自测`（先隐藏讲解，回忆后再展开）
- 目录联动 + 已读进度、全文搜索并高亮、术语速查抽屉、原文灯箱放大、`←/→` 翻页、深浅色、字号缩放
- 公式与 PDF 版一致（TeX 渲染，不显示源码）
- 打印样式兜底（A4 横向双栏），正式打印仍用 PDF 版

## 产物路由（先选流程）

| 你要的是 | 产物 | 走哪条 |
|---|---|---|
| 打印 / PDF / A4 / 交作业 | `out/*.pdf` | **流程 A**：`build_handout.py` |
| 网页 / HTML / 双击打开 / 手机看 / 要搜索交互 | `out/*.html` | **流程 B**：`build_web.py` |
| 两份都要 | PDF + HTML | **流程 C**：先 A 后 B（内容只写一份） |

两条流程共用 `content.json`。差异只有三处：取色（A 必需，B 可跳过）、术语表（B 可选，A 不需要）、
以及 course.json 里的输出字段（`out_pdf` / `out_html`）。

## 安装

```bash
git clone https://github.com/DAweiD1/bilingual-slide-handout.git \
    ~/.claude/skills/bilingual-slide-handout
```

依赖：

```bash
python3 -m pip install pymupdf pillow playwright
python3 -m playwright install chromium   # 或用本机 Chrome
```

## 用法（在你要做讲义的目录下）

```bash
SKILL=~/.claude/skills/bilingual-slide-handout
```

### 公共步骤（A、B、C 都要）

```bash
# 1. 拆页（--detect 先看图表页，--crop 指定裁白页）
python3 $SKILL/scripts/render_slides.py 课件.pdf --out . --detect
python3 $SKILL/scripts/render_slides.py 课件.pdf --out . --crop 5,6,9,12

# 2. 写 course.json / content.json（字段见 references/content-schema.md）
```

### 流程 A：PDF

```bash
# A1. 从原 PDF 提取每页每级文字颜色，写回内容文件
python3 $SKILL/scripts/extract_colors.py 课件.pdf --patch content.json

# A2. 构建 + 自动体检（退出码 1 = 不合格）
python3 $SKILL/scripts/build_handout.py --config course.json
```

### 流程 B：HTML

```bash
# B1.（可选）取色；只出 HTML 可跳过
# B2. course.json 补 out_html（+ 可选 glossary）
# B3.（可选）写 glossary.json

# B4. 构建单文件 HTML
python3 $SKILL/scripts/build_web.py --config course.json

# B5. 浏览器自检（退出码 1 = 有失败项）
python3 $SKILL/scripts/qa_web.py --html out/讲义.html --out qa-web
```

**流程 A** 生成 `out/*.pdf`、`qa/page-XX.png`（逐页位图）和 `qa/report.json`；
体检不通过时退出码为 1，并列出页数/尺寸/页码/溢出等问题。
**流程 B** 生成 `out_html` 指定的单文件 `.html` 与 `work/web-build.json`；
`qa_web.py` 截图并断言目录/搜索/模式/术语/灯箱/移动端/打印样式，退出码 1 = 有失败项。

## 目录

```
SKILL.md                      agent 入口：10 条硬规则 + 工作流 + 常见坑
scripts/
  render_slides.py            课件 PDF → 逐页 PNG（含裁白、图表页探测、逐页文字）
  extract_colors.py           从原 PDF 读每页每级文字真实色值，可写回内容文件
  build_handout.py            内容 JSON → HTML → Chrome 打印 PDF + 自动体检
  build_web.py                内容 JSON → 单文件交互 HTML（目录/搜索/模式/术语/灯箱）
  qa_web.py                   HTML 产物的浏览器自检 + 截图
references/
  layout-spec.md              版式规格（页面/两栏/字号/颜色/页眉页脚/表格/公式表）
  content-schema.md           course.json 与 content.json 字段、块类型
  writing-guide.md            翻译忠实度、配色规则、表格与公式表、讲解写法、数字核对
  qa-checklist.md             交付检查清单 + 故障排查
  web-spec.md                 HTML 版规格：交互、扩展字段、glossary.json、定制点
examples/                     可直接改用的 course/content/glossary 样例（第 1 章 6 页）
```

## 设计原则（血泪版）

1. 一页对一页，页数相等是硬校验。
2. 左栏只有截图——图注、导航、术语表、页码都不要。
3. 全文档只有一个页码，放在页脚。
4. 翻译颜色照抄原文：深色→纯黑，青 `#438086`、靛 `#53548A` 等按原 PDF 实测。
5. 表格宽度跟内容走；原文表小就小，不要铺满整行。
6. 公式写 TeX、用 KaTeX 排版；带标注用 `\underbrace`，不要退化成纯文本或表格。
7. 讲解先解剖概念/公式，有余量再延伸；不设单独的「考点提示」块。
8. 数字必须核对：表格逐项比，图表用像素坐标校准。
9. HTML 版只换读法、不换内容：页序、左右对应、译文与讲解都和 PDF 完全一致，不另写一版。

## License

个人学习用 skill，未指定开源协议；转载或复用请先联系作者。
