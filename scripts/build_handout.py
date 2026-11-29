#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""课程课件「英文原版截图 + 中文翻译 + 中文讲解」逐页对照讲义生成器。

用法：
    python3 build_handout.py --config course.json

配置与内容结构见 references/content-schema.md；版式见 references/layout-spec.md。
产物：out/*.pdf、qa/page-XX.png（逐页位图，人工复核用）、qa/report.json。

硬性约束（脚本自动校验）：
  * 一页对一页：PDF 第 n 页 = 原课件第 n 页，页数必须相等
  * 每页恰好一张课件截图
  * 全文档只有页脚一个页码「第 n 页 / 共 N 页」
  * 右栏溢出（>0.2mm）判失败，退出码 1

依赖：playwright（本机 Chrome / chromium）、PyMuPDF、Pillow
"""
import argparse
import base64
import html
import json
import pathlib
import re
import sys

import mathkit  # noqa: E402  （$...$ / math 块 → KaTeX）

PX2MM = 25.4 / 96

# ------------------------------------------------------------------ 版式（CSS）
CSS_TEMPLATE = r"""

@page { size: 297mm 210mm; margin: 0; }
:root{
  --navy:#22405C; --teal:#2B7080; --plum:#8A3A63;
  --line:#D9E1E8; --tint:#F5F8FA;
}
*{box-sizing:border-box;}
html,body{margin:0;padding:0;background:#fff;}
body{
  font-family:"PingFang SC","Hiragino Sans GB","Source Han Sans SC",sans-serif;
  color:#000; -webkit-font-smoothing:antialiased;
  font-feature-settings:"palt" 1;
}
.page{
  width:297mm;height:210mm;padding:9.5mm 12mm 7.5mm;
  display:flex;flex-direction:column;overflow:hidden;background:#fff;
  page-break-after:always;position:relative;
}
.page:last-child{page-break-after:auto;}

/* ---------------- 页眉 ---------------- */
.ph{flex:none;height:8.5mm;display:flex;align-items:center;
    border-bottom:0.35pt solid var(--line);padding-bottom:2.2mm;}
.ph-l{display:flex;align-items:center;gap:2.4mm;min-width:0;}
.mark{width:2.6mm;height:2.6mm;background:var(--navy);display:inline-block;flex:none;}
.brand{font-size:8.2pt;font-weight:600;color:#000;letter-spacing:.04em;}
.sep{color:#A9B7C4;font-size:7.4pt;}
.sep.thin{margin-left:1mm;margin-right:1mm;}
.ch{font-size:7.6pt;color:#000;white-space:nowrap;}
.en-t{font-family:"Times New Roman",Georgia,serif;font-size:7.2pt;font-style:italic;
      color:#6C7C8C;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}

/* ---------------- 主体两栏 ---------------- */
.main{flex:1;min-height:0;display:grid;grid-template-columns:148mm 1fr;
      column-gap:7mm;padding-top:4.2mm;}
.col-left{display:flex;flex-direction:column;min-height:0;}
.plate{width:100%;display:flex;flex-direction:column;align-items:center;}
.col-right{display:flex;flex-direction:column;min-height:0;
      border-left:0.25pt solid #E7EDF2;padding-left:6mm;margin-left:-2.6mm;}

/* ---------------- 左栏：课件截图（带投影） ---------------- */
.slide{margin:0 auto;border:0.3pt solid #D8E0E8;border-radius:0.8mm;overflow:hidden;
       box-shadow:0 1.4mm 3mm rgba(28,38,50,.12);background:#fff;flex:none;}
.slide img{display:block;width:100%;height:auto;}

/* ---------------- 右栏：小节标签 ---------------- */
.sec{display:flex;align-items:center;gap:2.6mm;flex:none;}
.sec-zh{font-size:8.6pt;font-weight:700;color:#000;letter-spacing:.06em;white-space:nowrap;}
.sec i{flex:1;border-top:0.35pt solid var(--line);}
.sec2{margin-top:3.6mm;}

/* ---------------- 右栏：中文翻译 ---------------- */
.trans{margin-top:2.1mm;}
.trans .h{font-size:11.2pt;font-weight:600;color:#000;line-height:1.3;
          letter-spacing:.01em;margin:0 0 1.9mm;}
.trans .h + .h{margin-top:-0.4mm;}
.trans .h1{font-size:14pt;font-weight:600;color:#000;line-height:1.28;
           margin:0.4mm 0 1.2mm;}
.trans .note{font-size:6.9pt;color:#8D9BA8;line-height:1.5;margin-top:1.4mm;}
.trans .p{font-size:9.3pt;line-height:1.56;margin:1.1mm 0;text-align:justify;}
.trans .l0,.trans .l1,.trans .l2{position:relative;font-size:9.3pt;line-height:1.56;
       margin:1.05mm 0;padding-left:3.7mm;text-align:justify;color:#000;}
.trans .l1{padding-left:7.6mm;font-size:9.0pt;}
.trans .l2{padding-left:11.4mm;font-size:8.8pt;}
.trans .l0::before{content:"▪";position:absolute;left:0.2mm;top:-0.15mm;color:var(--navy);font-size:7.4pt;}
.trans .l1::before{content:"▫";position:absolute;left:4mm;top:0;color:var(--teal);font-size:7.4pt;}
.trans .l2::before{content:"–";position:absolute;left:7.8mm;top:0;color:#8A99A7;font-size:7.4pt;}
.trans strong,.expl strong{font-weight:600;color:#000;}
.trans em,.expl em{font-style:italic;}
.trans .fm{font-family:"Times New Roman",Georgia,serif;font-size:9.2pt;line-height:1.5;
           background:#F4F8FA;border-left:0.9mm solid var(--teal);border-radius:0.4mm;
           padding:1.5mm 2.4mm;margin:1.3mm 0;color:#000;letter-spacing:.01em;}
.trans table{width:auto;max-width:100%;border-collapse:collapse;margin:1.8mm auto 1.2mm;
             font-size:7.4pt;border-top:0.7pt solid #000;border-bottom:0.7pt solid #000;}
.trans thead th{color:#000;font-weight:600;text-align:left;
                padding:1mm 1.4mm;border-bottom:0.5pt solid #000;}
.trans tbody td{padding:0.6mm 1.4mm;color:#000;}
.trans table.eqtab{border:none;margin:1.4mm auto 1.6mm;font-size:9.2pt;
                   width:auto;max-width:100%;
                   font-family:"Times New Roman",Georgia,serif;}
.trans table.eqtab td{padding:0.7mm 0.9mm;text-align:center;color:#000;border:none;
                      font-family:"Times New Roman",Georgia,serif;white-space:nowrap;}
.trans table.eqtab td.lbl{font-family:"PingFang SC","Hiragino Sans GB",sans-serif;
                          font-size:8.6pt;text-align:left;white-space:nowrap;}
.trans table.eqtab td.first{border-top:0.7pt solid #000;padding-top:1.1mm;}
.trans table.eqtab td.last{border-bottom:0.7pt solid #000;padding-bottom:1.1mm;}
.trans table.eqtab td.ann{padding-top:0.3mm;padding-bottom:2.2mm;}
.trans table.eqtab td.brace{border-top:0.5pt solid #000;padding-top:0.6mm;
                            font-family:"PingFang SC","Hiragino Sans GB",sans-serif;
                            font-size:7.2pt;line-height:1.35;white-space:nowrap;}
.trans th.num,.trans td.num{text-align:right;font-family:"Times New Roman",Georgia,serif;}

/* 原表黑底白字表头（如 P16 互换利率表） */
.trans table.dark thead th{background:#000;color:#fff;border-bottom:0.5pt solid #000;
                           padding:0.9mm 1.4mm;}

/* ---------------- 右栏：讲解 ---------------- */
.expl{margin-top:2.1mm;}
.expl .lead{font-size:8.6pt;line-height:1.62;color:#555;margin:0 0 2mm;text-align:justify;}
.expl ul.pts{list-style:none;margin:0;padding:0;}
.expl ul.pts li{position:relative;font-size:8.4pt;line-height:1.6;margin:0 0 1.35mm;
                padding-left:4.2mm;text-align:justify;color:#000;}
.expl ul.pts li::before{content:"·";position:absolute;left:0.8mm;top:-0.4mm;
                        color:var(--teal);font-weight:700;font-size:11pt;}

/* ---------------- 第 1 页：路线图 ---------------- */
.roadmap{margin-top:3.4mm;border:0.3pt solid #E1E8EE;border-radius:0.8mm;
         background:#FCFDFE;padding:2.4mm 3mm 1.4mm;}
.rm-h{font-size:6.6pt;font-weight:600;color:#000;letter-spacing:.1em;margin-bottom:1.4mm;}
.roadmap table{width:100%;border-collapse:collapse;}
.roadmap td{font-size:7.2pt;color:#000;padding:0.85mm 0;border-top:0.2pt solid #EDF2F6;}
.roadmap tr:first-child td{border-top:none;}
.roadmap td.rm-k{width:9mm;color:#000;font-weight:600;font-family:"Times New Roman",Georgia,serif;}
.roadmap td.rm-p{width:16mm;text-align:right;color:#8C9AA7;font-size:6.8pt;}

/* ---------------- 页脚：唯一页码 ---------------- */
.pf{flex:none;height:5mm;display:flex;align-items:flex-end;justify-content:space-between;
    border-top:0.35pt solid var(--line);margin-top:2.6mm;padding-top:1.6mm;
    font-size:6.4pt;color:#93A1AE;letter-spacing:.03em;}
.pf-r{color:var(--navy);font-weight:600;letter-spacing:.08em;font-size:6.9pt;}

"""

DEFAULTS = {
    "page": {"width_mm": 297, "height_mm": 210,
             "padding_top": 9.5, "padding_right": 12,
             "padding_bottom": 7.5, "padding_left": 12},
    "columns": {"left_mm": 148, "gap_mm": 7},
    "figure": {"max_width_mm": 148, "max_height_mm": 126},
    "fonts": {
        "cjk": '"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans CJK SC",sans-serif',
        "latin": '"Times New Roman",Georgia,serif',
    },
    "labels": {"translation": "翻译", "explanation": "讲解"},
}

PINGFANG_TOKEN = '"PingFang SC","Hiragino Sans GB","Source Han Sans SC",sans-serif'
TIMES_TOKEN = '"Times New Roman",Georgia,serif'


# ------------------------------------------------------------------ 工具
def _esc_text(t):
    t = mathkit.unescape_dollars(t)
    t = html.escape(t or "", quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"\*(?!\s)([^*]+?)\*", r"<em>\1</em>", t)


def esc(t):
    """HTML 转义 + **粗体** / *斜体*；$...$ 交给 KaTeX 渲染。"""
    t = t or ""
    if not mathkit.has_math(t):
        return _esc_text(t)
    out = []
    for kind, payload in mathkit.split_inline(t):
        out.append(mathkit.inline_tag(payload) if kind == "math" else _esc_text(payload))
    return "".join(out)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def rel(p, base):
    q = pathlib.Path(p)
    return q if q.is_absolute() else (base / q)


def b64_png(path):
    return "data:image/png;base64," + base64.b64encode(pathlib.Path(path).read_bytes()).decode()


def make_css(cfg):
    css = CSS_TEMPLATE
    p = cfg["page"]
    css = css.replace("297mm 210mm", f'{p["width_mm"]}mm {p["height_mm"]}mm')
    css = css.replace(
        "width:297mm;height:210mm;padding:9.5mm 12mm 7.5mm;",
        f'width:{p["width_mm"]}mm;height:{p["height_mm"]}mm;'
        f'padding:{p["padding_top"]}mm {p["padding_right"]}mm {p["padding_bottom"]}mm {p["padding_left"]}mm;')
    css = css.replace("min-height:0;display:grid;grid-template-columns:148mm 1fr;",
                      f'min-height:0;display:grid;grid-template-columns:{cfg["columns"]["left_mm"]}mm 1fr;')
    css = css.replace("column-gap:7mm;", f'column-gap:{cfg["columns"]["gap_mm"]}mm;')
    css = css.replace(PINGFANG_TOKEN, cfg["fonts"]["cjk"])
    css = css.replace(TIMES_TOKEN, cfg["fonts"]["latin"])
    return css + mathkit.katex_css() + mathkit.MATH_CSS


# ------------------------------------------------------------------ 内容渲染
def render_block(b, colors):
    k = b["k"]
    if k == "math":
        return mathkit.display_tag(b["t"])
    if k == "tt":
        cols, rows = b["cols"], b["rows"]
        head = "".join(f'<th class="{"num" if i else ""}">{esc(c)}</th>'
                       for i, c in enumerate(cols))
        body = "".join(
            "<tr>" + "".join(f'<td class="{"num" if i else ""}">{esc(c)}</td>'
                             for i, c in enumerate(r)) + "</tr>" for r in rows)
        klass = ' class="dark"' if b.get("dark") else ""
        return f'<table{klass}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
    if k == "eqtab":
        rows, ann_rows = b["rows"], set(b.get("ann_rows", []))
        out = ['<table class="eqtab">']
        for ri, row in enumerate(rows):
            cls = []
            if ri == 0:
                cls.append("first")
            if ri == len(rows) - 1:
                cls.append("last")
            if ri in ann_rows:
                cls.append("ann")
            tds = []
            for ci, cell in enumerate(row):
                extra = " lbl" if ci == 0 else ""
                if ri in ann_rows and cell:
                    extra += " brace"
                tds.append(f'<td class="{"".join(cls)}{extra}">{esc(cell)}</td>')
            out.append("<tr>" + "".join(tds) + "</tr>")
        out.append("</table>")
        return "".join(out)
    style = ""
    if colors and k in colors:
        style = f' style="color:{colors[k]}"'
    if k == "note":
        return f'<div class="note">{esc(b["t"])}</div>'
    return f'<div class="{k}"{style}>{esc(b["t"])}</div>'


def render_translation(blocks, colors):
    return "".join(render_block(b, colors) for b in blocks)


def render_roadmap(rows):
    body = "".join(
        f'<tr><td class="rm-k">{esc(r[0])}</td><td>{esc(r[1])}</td>'
        f'<td class="rm-p">{esc(r[2])}</td></tr>' for r in rows)
    return ('<div class="roadmap"><div class="rm-h">本章路线图</div>'
            f'<table><tbody>{body}</tbody></table></div>')


def render_explanation(ex):
    pts = "".join(f"<li>{esc(p)}</li>" for p in ex.get("points", []))
    roadmap = render_roadmap(ex["roadmap"]) if ex.get("roadmap") else ""
    return f'<p class="lead">{esc(ex["lead"])}</p><ul class="pts">{pts}</ul>{roadmap}'


def slide_asset(page, slides_dir):
    if page.get("slide"):
        return pathlib.Path(slides_dir) / page["slide"]
    nz = f'{page["n"]:02d}'
    name = f"c{nz}.png" if page.get("crop") else f"s{nz}.png"
    return pathlib.Path(slides_dir) / name


def slide_style(page, slides_dir, fig):
    if not page.get("crop"):
        return f'width:{fig["max_width_mm"]}mm'
    from PIL import Image
    with Image.open(slide_asset(page, slides_dir)) as im:
        w, h = im.size
    aspect = w / h
    if fig["max_width_mm"] / aspect <= fig["max_height_mm"]:
        return f'width:{fig["max_width_mm"]}mm'
    return f'width:{fig["max_height_mm"] * aspect:.1f}mm'


def render_page(page, cfg, slides_dir):
    n, total = page["n"], cfg["_total"]
    img = b64_png(slide_asset(page, slides_dir))
    style = slide_style(page, slides_dir, cfg["figure"])
    colors = page.get("colors") or {}
    return f"""
<section class="page" id="p{n}">
  <header class="ph">
    <div class="ph-l">
      <span class="mark"></span>
      <span class="brand">{esc(cfg['course'])}</span>
      <span class="sep">·</span>
      <span class="ch">{esc(cfg['chapter'])}</span>
      <span class="sep thin">|</span>
      <span class="en-t">{esc(page.get('section', ''))}　{esc(page.get('title_en', ''))}</span>
    </div>
  </header>

  <main class="main">
    <div class="col-left">
      <div class="plate">
        <figure class="slide" style="{style}"><img src="{img}" alt="slide {n}"></figure>
      </div>
    </div>

    <div class="col-right">
      <div class="sec"><span class="sec-zh">{cfg['labels']['translation']}</span><i></i></div>
      <div class="trans">{render_translation(page['translation'], colors)}</div>

      <div class="sec sec2"><span class="sec-zh">{cfg['labels']['explanation']}</span><i></i></div>
      <div class="expl">{render_explanation(page['explanation'])}</div>
    </div>
  </main>

  <footer class="pf">
    <span class="pf-l">{esc(cfg.get('doc_tag', '中英对照精读讲义'))}</span>
    <span class="pf-r">第 {n} 页 / 共 {total} 页</span>
  </footer>
</section>"""


def build_html(cfg, pages, slides_dir):
    css = make_css(cfg)
    body = "".join(render_page(p, cfg, slides_dir) for p in pages)
    title = f"{cfg['course']} {cfg['chapter']} · {cfg.get('doc_tag', '中英对照精读讲义')}"
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>{esc(title)}</title><style>{css}</style></head>
<body>{body}
{mathkit.body_snippets()}</body></html>"""


# ------------------------------------------------------------------ PDF
def launch_browser(pw):
    errors = []
    for kwargs in ({"channel": "chrome"}, {"channel": "msedge"}, {}):
        try:
            return pw.chromium.launch(**kwargs)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{kwargs}: {e}")
    raise RuntimeError("无法启动浏览器（Chrome/chromium）：\n" + "\n".join(errors))


def print_pdf(html_path, out_pdf):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = launch_browser(pw)
        page = browser.new_page(viewport={"width": 1400, "height": 990})
        page.goto(pathlib.Path(html_path).as_uri(), wait_until="load")
        page.emulate_media(media="print")   # 体检按打印样式量，和最终 PDF 一致
        page.wait_for_timeout(400)
        try:
            page.wait_for_function("document.fonts.status === 'loaded'", timeout=15000)
            page.wait_for_function(
                "document.querySelectorAll('.math[data-rendered]').length === "
                "document.querySelectorAll('.math').length", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(600)
        report = page.evaluate(
            """() => {
              const MM = 25.4 / 96;
              const out = [];
              document.querySelectorAll('.page').forEach(p => {
                const badImg = [...p.querySelectorAll('img')].filter(i => !i.complete || !i.naturalWidth).length;
                const spill = (sel) => {
                  const el = p.querySelector(sel);
                  if (!el || !el.lastElementChild) return 0;
                  const r = el.getBoundingClientRect();
                  const c = el.lastElementChild.getBoundingClientRect();
                  return Math.round((c.bottom - r.bottom) * MM * 10) / 10;
                };
                let math_over = 0;
                p.querySelectorAll('.math-block').forEach(mb => {
                  math_over = Math.max(math_over,
                    Math.round((mb.scrollWidth - mb.clientWidth) * MM * 10) / 10);
                });
                out.push({id: p.id, math_over_mm: math_over,
                          overflow_mm: Math.round((p.scrollHeight - p.clientHeight) * MM * 10) / 10,
                          right_spill_mm: spill('.col-right'),
                          left_spill_mm: spill('.col-left'),
                          bad_img: badImg});
              });
              return out;
            }""")
        out_pdf.parent.mkdir(parents=True, exist_ok=True)
        page.pdf(path=str(out_pdf), prefer_css_page_size=True, print_background=True)
        browser.close()
    return report


def polish_pdf(out_pdf, cfg, pages):
    import fitz
    doc = fitz.open(out_pdf)
    doc.set_metadata({
        "title": f"{cfg['course']} {cfg['chapter']} · {cfg.get('doc_tag', '中英对照精读讲义')}",
        "subject": cfg.get("subject", "英文课件截图 + 中文翻译 + 中文讲解"),
        "author": cfg.get("author", cfg["course"]),
        "keywords": cfg.get("keywords", "中英对照,课件,讲义"),
    })
    toc = []
    for pg in pages:
        cn = next((b.get("t") for b in pg["translation"] if b["k"] in ("h1", "h")), pg.get("title_en", ""))
        toc.append([1, f"{pg['n']:02d}　{(cn or '').replace('**', '')}", pg["n"]])
    doc.set_toc(toc)
    doc.saveIncr()
    doc.close()


# ------------------------------------------------------------------ 体检
def qa(out_pdf, cfg, pages, overflow_report, qa_dir):
    import fitz
    qa_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(out_pdf)
    problems = []
    info = {"pages_pdf": len(doc), "pages_content": len(pages),
            "size_mm": [round(doc[0].rect.width / 72 * 25.4, 1),
                        round(doc[0].rect.height / 72 * 25.4, 1)] if len(doc) else None}
    if len(doc) != len(pages):
        problems.append(f"PDF 页数 {len(doc)} ≠ 内容页数 {len(pages)}")
    want = (cfg["page"]["width_mm"], cfg["page"]["height_mm"])
    if info["size_mm"] and (abs(info["size_mm"][0] - want[0]) > 0.5 or
                            abs(info["size_mm"][1] - want[1]) > 0.5):
        problems.append(f"页面尺寸 {info['size_mm']} 与期望 {want} 不符")

    for item, pg in zip(overflow_report, pages):
        n = int(item["id"].lstrip("p"))
        worst = max(item["overflow_mm"], item["right_spill_mm"])
        if worst > 0.2:
            problems.append(f"P{n} 右栏溢出 {worst}mm：删文字、合并知识点或降字号")
        if item["bad_img"]:
            problems.append(f"P{n} 有 {item['bad_img']} 张图片未加载")

    for i, page in enumerate(doc, start=1):
        txt = page.get_text()
        if len(page.get_images(full=True)) < 1:
            problems.append(f"P{i} 缺课件截图")
        if f"第 {i} 页" not in txt:
            problems.append(f"P{i} 页脚页码缺失或不符")
        if "PPT" in txt or "文档第" in txt:
            problems.append(f"P{i} 含多余页码/对应关系字样")
        if len(txt) < 300:
            problems.append(f"P{i} 文字过少（{len(txt)} 字），检查是否漏内容")
        page.get_pixmap(matrix=fitz.Matrix(1.75, 1.75)).save(qa_dir / f"page-{i:02d}.png")

    report = {"info": info, "problems": problems, "pages": overflow_report}
    (qa_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    return report


# ------------------------------------------------------------------ 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, help="course.json")
    ap.add_argument("--html-only", action="store_true")
    args = ap.parse_args()

    cfg_path = pathlib.Path(args.config).expanduser().resolve()
    base = cfg_path.parent
    cfg = load_json(cfg_path)
    merged = json.loads(json.dumps(DEFAULTS))
    for k, v in cfg.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k].update(v)
        else:
            merged[k] = v
    cfg = merged

    pages = sorted(load_json(rel(cfg["content"], base))["pages"], key=lambda p: p["n"])
    cfg["_total"] = len(pages)
    partial = bool(cfg.get("partial")) or all(p.get("slide") for p in pages)
    if [p["n"] for p in pages] != list(range(1, len(pages) + 1)) and not partial:
        sys.exit("内容页号必须从 1 连续递增（试排可加 \"partial\": true 或给每页写 \"slide\"）")
    for pg in pages:
        for key in ("translation", "explanation"):
            if not pg.get(key):
                sys.exit(f"第 {pg['n']} 页缺少 {key}")

    if cfg.get("source_pdf") and not partial:
        import fitz
        n_src = len(fitz.open(rel(cfg["source_pdf"], base)))
        if n_src != len(pages):
            sys.exit(f"内容 {len(pages)} 页 ≠ 原课件 {n_src} 页：必须一页对一页")

    if not cfg.get("out_pdf"):
        sys.exit("course.json 缺少 out_pdf：PDF 流程（A）需要它。"
                 "如果这次只要 HTML，请改用 build_web.py（HTML 流程 B）；"
                 "两种都要见 SKILL.md 的流程 C。")
    slides_dir = rel(cfg["slides_dir"], base)
    work = rel(cfg.get("work_dir", "."), base)
    work.mkdir(parents=True, exist_ok=True)
    out_pdf = rel(cfg["out_pdf"], base)
    qa_dir = rel(cfg.get("qa_dir", "qa"), base)

    html_path = work / "preview.html"
    html_path.write_text(build_html(cfg, pages, slides_dir), encoding="utf-8")
    if args.html_only:
        print(f"HTML: {html_path}")
        return 0

    overflow = print_pdf(html_path, out_pdf)
    polish_pdf(out_pdf, cfg, pages)
    report = qa(out_pdf, cfg, pages, overflow, qa_dir)

    i = report["info"]
    print(f"PDF: {out_pdf}（{i['pages_pdf']} 页，{i['size_mm'][0]}×{i['size_mm'][1]} mm）")
    if report["problems"]:
        print(f"发现 {len(report['problems'])} 个问题：")
        for p in report["problems"]:
            print("  -", p)
        return 1
    print("体检通过：页数/尺寸/截图/页码/溢出 均正常")
    return 0


if __name__ == "__main__":
    sys.exit(main())
