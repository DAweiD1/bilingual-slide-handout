# 数据结构：course.json 与 content.json

## 1. course.json（项目配置）

```json
{
  "course": "FINA 5XXX",
  "chapter": "第 1 章　固定收益市场导论",
  "doc_tag": "中英对照精读讲义",
  "source_pdf": "../../课件/01_IntroductionToFixedIncomeMarkets_PPT.pdf",
  "slides_dir": "slides",
  "content": "content.json",
  "out_pdf": "out/FINA5XXX_Ch01_中英对照精读讲义.pdf",
  "out_html": "out/FINA5XXX_Ch01_中英对照精读讲义.html",
  "glossary": "glossary.json",
  "work_dir": "work",
  "qa_dir": "qa",
  "labels": {"translation": "翻译", "explanation": "讲解"},
  "page":  {"width_mm": 297, "height_mm": 210,
            "padding_top": 9.5, "padding_right": 12,
            "padding_bottom": 7.5, "padding_left": 12},
  "columns": {"left_mm": 148, "gap_mm": 7},
  "figure":  {"max_width_mm": 148, "max_height_mm": 126},
  "fonts": {"cjk": "\"PingFang SC\",\"Hiragino Sans GB\",sans-serif",
            "latin": "\"Times New Roman\",Georgia,serif"}
}
```

- 所有相对路径按 **course.json 所在目录** 解析。
- `source_pdf` 建议写：脚本会校验「内容页数 = 原课件页数」，不符直接报错（一页对一页是硬规则）。
- `page / columns / figure / fonts / labels` 可省略，缺省即上面这份（见 `references/layout-spec.md`）。
- `partial`（可选，布尔）+ 每页写 `slide`：仅用于局部试排（非连续页号），正式产物不要用。
- `out_html`（HTML 版必填）+ `glossary`（可选）：`build_web.py` 用；另有可选 `title` / `course_zh` /
  `doc_id`，字段说明见 `references/web-spec.md`。两种产物共用这一份配置与 `content.json`。
- 章节名用全角空格：`第 1 章　固定收益市场导论`。

## 2. content.json（逐页内容）

```json
{
  "pages": [
    {
      "n": 3,
      "section": "1.1",
      "title_en": "The Complexity of Fixed Income Markets",
      "crop": false,
      "slide": null,
      "colors": {"l1": "#53548A"},
      "translation": [
        {"k": "h",  "t": "固定收益市场的复杂性"},
        {"k": "l0", "t": "债务市场已经扩张，如今相关的发行人包括："},
        {"k": "l1", "t": "**国债（主权）证券**：由政府发行（美国、日本、英国等）；"},
        {"k": "fm", "t": "Z(t, T) = 97.477 / 100 = 0.97477"},
        {"k": "note", "t": "t = 2006-08-10，T = 2007-02-08，期限 182 天。"},
        {"k": "tt", "cols": ["市场", "市值", "名义本金"],
                   "rows": [["美国国债", "5,912.2", ""]], "dark": false},
        {"k": "eqtab", "rows": [
            ["公司 A 支付", "：", "(LIBOR + 3%)", "+", "11% − LIBOR", "=", "14%"],
            ["", "", "支付市场", "", "互换交易", "", ""]],
         "ann_rows": [1]}
      ],
      "explanation": {
        "lead": "这页按发行主体与抵押资产把债务市场分成六类。",
        "points": ["**国债**：政府发行……", "**机构债**：……"],
        "roadmap": [["1.1", "引言", "P2—7"]]
      }
    }
  ]
}
```

### 字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `n` | 是 | 页码，1..N 连续；必须等于原课件页号 |
| `section` | 否 | 节号，如 `1.1.2`，进页眉 |
| `title_en` | 否 | 本页英文标题（按原课件标题抄，修正断行），进页眉 |
| `crop` | 否 | `true` = 用裁白图 `c{n}.png`（图表页） |
| `slide` | 否 | 显式指定截图文件名（试排用） |
| `colors` | 否 | 按层级覆盖译文颜色：`{"l0":"#..","l1":"#..","l2":"#.."}`；由 `extract_colors.py --patch` 自动生成 |
| `translation` | 是 | 译文块列表 |
| `explanation` | 是 | `{lead, points[], roadmap?}` |

### translation 块类型

| `k` | 渲染 | 对应原文 |
|---|---|---|
| `h` | 11.2pt 译文标题 | 页面标题 |
| `h1` | 14pt 大标题 | 封面章节名（仅第 1 页） |
| `l0` | 一级项目 ▪（深蓝符号） | 原文 `•` 级 |
| `l1` | 二级项目 ▫（青符号，缩进） | 原文 `▫` 级 |
| `l2` | 三级项目 –（灰符号，更深缩进） | 原文更深一级 |
| `p` | 普通段落 | 原文无项目符号的段落 |
| `fm` | 公式块（浅蓝底 + 青色左边条） | 原文单独成行的算式 |
| `note` | 6.9pt 灰色小注 | 图注、资料来源、表注、译者注 |
| `tt` | 普通表格（`cols`/`rows`，可选 `dark`） | 原文普通表格 |
| `eqtab` | 公式表（`rows` 二维数组 + `ann_rows` 标注行） | 原文确实是二维表格时（算式优先用 `math`） |
| `math` | 独立公式（`t` 为 TeX，KaTeX 渲染，居中） | 原文带标注的算式、求和/分式等长公式 |

内联排版支持 `**粗体**` / `*斜体*` / `$...$`（TeX 行内公式）；不要写 HTML。
字面美元写成 `\$`。

### 公式写法（TeX）

```json
{"k": "l0", "t": "发行价 = 面值 × $Z(t,T)$，到期一次还本"},
{"k": "math", "t": "P=\\sum_{t=1}^{T}\\dfrac{C}{(1+y)^{t}}+\\dfrac{100}{(1+y)^{T}}"}
```

- 行内：`$...$`，用于短符号/表达式；`%` 要写 `\%`，缩写用 `\mathrm{LIBOR}`。
- 独立：`{"k":"math","t":"..."}`，KaTeX 按 display 模式居中渲染；带标注用
  `\underbrace{...}_{\text{支付市场}}`。
- 中文标注放 `\text{...}`；渲染时正文字体自动兜底。
- 构建时把 KaTeX（CSS 字体 base64 + JS）内嵌进产物：PDF 与 HTML 都不联网、单文件可用。
- `eqtab` 仍然保留，但只用于真正的二维表格；普通算式不要再拆成表格。

### explanation

- `lead`：1–2 句「这页在做什么」，灰色显示。
- `points`：4–8 条知识点，每条以 `**短语**：` 开头。
- `roadmap`：仅第 1 页，`[[节号, 主题, 页码范围], …]`，渲染成本章路线图。

### 校验

PDF（`build_handout.py`）检查：页号连续、`translation`/`explanation` 非空、页数与原 PDF 一致、
无溢出、每页有图、页脚页码正确、无 `PPT`/`文档第` 字样、每页文字 > 300 字符。

HTML（`build_web.py`）检查：页号连续、页数与原 PDF 一致、每页有图、translation 非空；
并统计术语链接数、列出「术语表里没在正文命中的词」（多为只出现在页标题里的词，不影响成品）。
