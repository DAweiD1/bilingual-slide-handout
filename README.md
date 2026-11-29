# bilingual-slide-handout

把英文课程课件（PPT 导出的 PDF）做成「**英文原版截图 + 中文翻译 + 中文讲解**」的逐页对照讲义。

This is a [Claude Code / DSH](https://github.com/) skill: drop the folder into `~/.claude/skills/`
and ask the agent to turn an English slide deck into a bilingual, page-by-page handout.

## 产出长什么样

- A4 横向，**第 n 页 = 原课件第 n 页**（不插封面、不偏移）
- 左栏：原幻灯片截图（满栏宽、顶部对齐、轻投影）
- 右栏：`翻译`（1:1，层级/表格/算式照原文，**颜色逐层照抄原文**）+ `讲解`（先解剖概念/公式，再谈延伸）
- 页脚只有一个页码：`第 n 页 / 共 N 页`
- 图表页自动裁白放大；表格宽度自适应（不铺满）；带花括号标注的算式用「公式表」复刻

## 安装

```bash
git clone <this-repo> ~/.claude/skills/bilingual-slide-handout
```

依赖：

```bash
python3 -m pip install pymupdf pillow playwright
python3 -m playwright install chromium   # 或用本机 Chrome
```

## 用法（在你要做讲义的目录下）

```bash
SKILL=~/.claude/skills/bilingual-slide-handout

# 1. 拆页（--detect 先看图表页，--crop 指定裁白页）
python3 $SKILL/scripts/render_slides.py 课件.pdf --out . --detect
python3 $SKILL/scripts/render_slides.py 课件.pdf --out . --crop 5,6,9,12

# 2. 从原 PDF 提取每页每级文字颜色，写回内容文件
python3 $SKILL/scripts/extract_colors.py 课件.pdf --patch content.json

# 3. 写好 course.json / content.json（字段见 references/content-schema.md）

# 4. 构建 + 自动体检
python3 $SKILL/scripts/build_handout.py --config course.json
```

构建会生成 `out/*.pdf`、`qa/page-XX.png`（逐页位图）和 `qa/report.json`；
体检不通过时退出码为 1，并列出页数/尺寸/页码/溢出等问题。

## 目录

```
SKILL.md                      agent 入口：10 条硬规则 + 工作流 + 常见坑
scripts/
  render_slides.py            课件 PDF → 逐页 PNG（含裁白、图表页探测、逐页文字）
  extract_colors.py           从原 PDF 读每页每级文字真实色值，可写回内容文件
  build_handout.py            内容 JSON → HTML → Chrome 打印 PDF + 自动体检
references/
  layout-spec.md              版式规格（页面/两栏/字号/颜色/页眉页脚/表格/公式表）
  content-schema.md           course.json 与 content.json 字段、块类型
  writing-guide.md            翻译忠实度、配色规则、表格与公式表、讲解写法、数字核对
  qa-checklist.md             交付检查清单 + 故障排查
examples/                     可直接改用的 course/content 样例（第 1 章 6 页）
```

## 设计原则（血泪版）

1. 一页对一页，页数相等是硬校验。
2. 左栏只有截图——图注、导航、术语表、页码都不要。
3. 全文档只有一个页码，放在页脚。
4. 翻译颜色照抄原文：深色→纯黑，青 `#438086`、靛 `#53548A` 等按原 PDF 实测。
5. 表格宽度跟内容走；原文表小就小，不要铺满整行。
6. 公式图用公式表复刻，不要压成两行公式加备注。
7. 讲解先解剖概念/公式，有余量再延伸；不设单独的「考点提示」块。
8. 数字必须核对：表格逐项比，图表用像素坐标校准。

## License

个人学习用 skill，未指定开源协议；转载或复用请先联系作者。
