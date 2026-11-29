#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 content.json 构建成「可交互的」单文件 HTML 讲义（英文原版 + 中文翻译 + 中文讲解）。

与 build_handout.py 共用同一份 course.json / content.json：
  build_handout.py  -> A4 横向 PDF（打印、逐页严格对应）
  build_web.py      -> 单文件 HTML（屏幕阅读：目录、搜索、三种阅读模式、术语速查、原图放大）

用法：
    python3 build_web.py --config course.json
    python3 build_web.py --config course.json --out dist/ch03.html

产物：out_html 指定的 .html（图片以 WebP 无损内嵌，双击即开，离线可用）
附带：work/web-build.json（页数、术语命中、告警）

依赖：Pillow（WebP 转码；不可用时退回 PNG 内嵌）
"""
import argparse
import base64
import hashlib
import html
import io
import json
import pathlib
import re
import sys

import mathkit

VERSION = "1.1"
HERE = pathlib.Path(__file__).resolve().parent
ASSETS = HERE / "web"

DEFAULTS = {
    "labels": {"translation": "翻译", "explanation": "讲解"},
    "doc_tag": "中英对照精读讲义",
}

# 块类型 -> HTML
LEVELS = {"l0": 0, "l1": 1, "l2": 2}


def esc_md(text):
    """只做 HTML 转义；粗体 / 斜体由 rich() 依次处理，避免单星号吃掉双星号。"""
    return html.escape(text or "", quote=False)


class Builder:
    def __init__(self, cfg, base):
        self.cfg = cfg
        self.base = base
        self.labels = dict(DEFAULTS["labels"], **(cfg.get("labels") or {}))
        self.content = self._read_json(cfg.get("content", "content.json"))
        self.pages = sorted(self.content["pages"], key=lambda p: p["n"])
        self.page_state = None      # 当前页「已链接过」的术语 id
        self.used_terms = set()
        self.warnings = []
        self.term_links = 0
        self._tokens = {}
        self.glossary = self._load_glossary()
        self.term_index = self._build_term_index()

    # ---------------------------------------------------------------- 读取
    def _path(self, p):
        q = pathlib.Path(p)
        return q if q.is_absolute() else (self.base / q)

    def _read_json(self, p):
        with open(self._path(p), encoding="utf-8") as f:
            return json.load(f)

    def _load_glossary(self):
        p = self.cfg.get("glossary")
        if not p:
            return []
        path = self._path(p)
        if not path.exists():
            self.warnings.append(f"未找到术语表 {p}，跳过术语速查")
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("terms", data) if isinstance(data, dict) else data
        out = []
        for i, t in enumerate(entries, 1):
            if not t.get("zh") or not t.get("def"):
                continue
            out.append({
                "id": str(t.get("id") or i),
                "zh": t["zh"],
                "en": t.get("en", ""),
                "def": t["def"],
                "aliases": t.get("aliases") or [t["zh"]],
            })
        return out

    def _build_term_index(self):
        pairs = []
        for g in self.glossary:
            for alias in g["aliases"]:
                pairs.append((alias, g))
        pairs.sort(key=lambda x: -len(x[0]))
        return pairs

    def _match_term(self, text):
        t = text.strip()
        for alias, g in self.term_index:
            if t == alias:
                return g
            if len(alias) >= 4 and t.startswith(alias) and t[len(alias)] in "（(：:，,、":
                return g
        return None

    # ---------------------------------------------------------------- 术语
    def _term_button(self, g, inner):
        self.page_state.add(g["id"])
        self.used_terms.add(g["id"])
        self.term_links += 1
        title = html.escape(f'{g["zh"]}（{g["en"]}）：{g["def"]}' if g["en"]
                            else f'{g["zh"]}：{g["def"]}', quote=True)
        return (f'<button type="button" class="term" data-g="{g["id"]}" '
                f'title="{title}" aria-label="术语：{html.escape(g["zh"], quote=True)}">{inner}</button>')

    def termify(self, escaped):
        """把 **粗体** 渲染成 <strong>；整段粗体命中术语表时变成可点击的术语按钮。"""
        def repl(m):
            content = m.group(1)
            g = self._match_term(html.unescape(content)) if self.page_state is not None else None
            if g is None or g["id"] in self.page_state:
                return f"<strong>{content}</strong>"
            return self._term_button(g, content)

        return re.sub(r"\*\*(.+?)\*\*", repl, escaped)

    @staticmethod
    def _boundary_ok(text, pos, alias):
        """英文缩写要求左右不是字母数字，避免 LIBOR 命中 LIBORX 之类。"""
        if not alias.isascii():
            return True
        before = text[pos - 1] if pos > 0 else ""
        after = text[pos + len(alias)] if pos + len(alias) < len(text) else ""
        return not (before.isalnum() or after.isalnum())

    def _scan_terms(self, raw):
        """在普通正文里插入「每页首次出现」的术语占位符（粗体留给 termify）。"""
        if self.page_state is None or not self.term_index:
            return raw
        out, i, n = [], 0, len(raw)
        while i < n:
            best = None          # (pos, alias, term)
            for alias, g in self.term_index:
                if g["id"] in self.page_state:
                    continue
                pos = raw.find(alias, i)
                while pos >= 0 and not self._boundary_ok(raw, pos, alias):
                    pos = raw.find(alias, pos + len(alias))
                if pos < 0:
                    continue
                if (best is None or pos < best[0]
                        or (pos == best[0] and len(alias) > len(best[1]))):
                    best = (pos, alias, g)
            if best is None:
                out.append(raw[i:])
                break
            pos, alias, g = best
            out.append(raw[i:pos])
            token = f"\x00{len(self._tokens)}\x00"
            self._tokens[token] = (g, alias)
            self.page_state.add(g["id"])
            out.append(token)
            i = pos + len(alias)
        return "".join(out)

    def _link_plain(self, raw):
        """只扫描粗体之外的片段，避免与 termify 抢同一个词。"""
        parts = re.split(r"(\*\*.+?\*\*)", raw)
        for idx in range(0, len(parts), 2):
            parts[idx] = self._scan_terms(parts[idx])
        return "".join(parts)

    def _tokens_to_buttons(self, html_text):
        def repl(m):
            item = self._tokens.pop(m.group(0), None)
            if not item:
                return ""
            g, alias = item
            return self._term_button(g, html.escape(alias, quote=False))

        return re.sub(r"\x00\d+\x00", repl, html_text)

    def render_label(self, raw):
        """讲解每条要点前的粗体小标题：命中术语表时变成可点击术语。"""
        g = None
        if self.page_state is not None:
            g = self._match_term(raw)
        if g is not None and g["id"] not in self.page_state:
            return self._term_button(g, html.escape(raw, quote=False))
        return html.escape(raw, quote=False)

    def _rich_text(self, text, terms=True):
        text = mathkit.unescape_dollars(text)
        if terms and self.page_state is not None:
            text = self._link_plain(text)
        s = self.termify(esc_md(text))
        s = re.sub(r"\*(?!\s)([^*]+?)\*", r"<em>\1</em>", s)
        return self._tokens_to_buttons(s)

    def rich(self, text, terms=True):
        """文本片段逐段处理；$...$ 交给 KaTeX，其余走粗体/术语/斜体管线。"""
        raw = text or ""
        if not mathkit.has_math(raw):
            return self._rich_text(raw, terms)
        out = []
        for kind, payload in mathkit.split_inline(raw):
            out.append(mathkit.inline_tag(payload) if kind == "math"
                       else self._rich_text(payload, terms))
        return "".join(out)

    def render_table(self, blk):
        cols = blk.get("cols") or []
        rows = blk.get("rows") or []
        dark = " dark" if blk.get("dark") else ""
        head = "".join(
            f"<th>{self.rich(c)}</th>" for c in cols
        )
        body = []
        for row in rows:
            cells = "".join(
                (f'<td class="n">{self.rich(c)}</td>' if i else f"<td>{self.rich(c)}</td>")
                for i, c in enumerate(row)
            )
            body.append(f"<tr>{cells}</tr>")
        thead = f"<thead><tr>{head}</tr></thead>" if cols else ""
        return ('<div class="tbl-box"><div class="tbl-wrap">'
                f'<table class="tbl{dark}">{thead}<tbody>{"".join(body)}</tbody></table>'
                '</div><p class="tbl-hint">← 左右滑动可看完整表格 →</p></div>')

    def render_eqtab(self, blk):
        rows = blk.get("rows") or []
        ann = set(blk.get("ann_rows") or [])
        out = ['<div class="tbl-box"><div class="tbl-wrap"><table class="eqtab">']
        for ri, row in enumerate(rows):
            cls = []
            if ri == 0:
                cls.append("first")
            if ri == len(rows) - 1:
                cls.append("last")
            if ri in ann:
                cls.append("ann")
            tds = []
            for ci, cell in enumerate(row):
                extra = " lbl" if ci == 0 else ""
                if ri in ann and cell:
                    extra += " brace"
                klass = "".join(cls) + extra
                tds.append(f'<td class="{klass}">{self.rich(cell)}</td>')
            out.append("<tr>" + "".join(tds) + "</tr>")
        out.append('</table></div><p class="tbl-hint">← 左右滑动可看完整算式 →</p></div>')
        return "".join(out)

    def render_roadmap(self, rows):
        items = []
        for key, text, pages in rows:
            nums = re.findall(r"\d+", str(pages))
            target = nums[0] if nums else "1"
            items.append(
                f'<li><a href="#p{target}"><span class="rm-k">{self.rich(key)}</span>'
                f'<span class="rm-t">{self.rich(text)}</span>'
                f'<span class="rm-p">{self.rich(str(pages))}</span></a></li>'
            )
        return ('<div class="roadmap"><p class="rm-h">本章路线图</p>'
                f'<ol class="rm">{"".join(items)}</ol></div>')

    def render_translation(self, blocks):
        """按层级把 l0/l1/l2 归并成嵌套列表，标题/表格单独成块。"""
        out, pending = [], []

        def flush():
            if not pending:
                return
            out.append(self._flush_list(pending))
            pending.clear()

        for b in blocks:
            k = b.get("k")
            if k in LEVELS:
                pending.append((LEVELS[k], b.get("t", "")))
                continue
            flush()
            if k == "h1":
                out.append(f'<h3 class="tr-h1">{self.rich(b.get("t"), terms=False)}</h3>')
            elif k == "h":
                out.append(f'<h4 class="tr-h">{self.rich(b.get("t"), terms=False)}</h4>')
            elif k == "p":
                out.append(f'<p class="tr-p">{self.rich(b.get("t"))}</p>')
            elif k == "note":
                out.append(f'<p class="tr-note">{self.rich(b.get("t"))}</p>')
            elif k == "fm":
                out.append(f'<div class="fm">{self.rich(b.get("t"))}</div>')
            elif k == "tt":
                out.append(self.render_table(b))
            elif k == "eqtab":
                out.append(self.render_eqtab(b))
            elif k == "math":
                out.append(mathkit.display_tag(b.get("t", "")))
            else:
                out.append(f'<p class="tr-p">{self.rich(b.get("t", ""))}</p>')
        flush()
        return "".join(out)

    def _flush_list(self, items):
        """[(level, text)] -> 按 l0/l1/l2 层级嵌套的 <ul>。

        stack 记录「当前层级的子列表 + 该层级最后一个节点」，遇到更深一层时
        挂到上一个节点下面，遇到同级/更浅时回溯；缺失的中间层级会被压平。
        """
        root = []
        stack = [(-1, root, None)]          # (level, children_list, node)
        for level, text in items:
            while len(stack) > 1 and stack[-1][0] >= level:
                stack.pop()
            parent_level, parent_children, parent_node = stack[-1]
            node = {"text": text, "children": []}
            if level > parent_level:
                if parent_node is None:
                    parent_children.append(node)
                else:
                    parent_node["children"].append(node)
                stack.append((level, node["children"], node))
            else:
                parent_children.append(node)
                stack[-1] = (parent_level, parent_children, node)
        return self._render_list(root, 0)

    def _render_list(self, nodes, depth):
        lvl = min(depth, 2)
        lis = []
        for node in nodes:
            children = self._render_list(node["children"], depth + 1) if node["children"] else ""
            lis.append(f"<li>{self.rich(node['text'])}{children}</li>")
        return f'<ul class="bl l{lvl}">{"".join(lis)}</ul>'

    def render_explanation(self, ex):
        lead = ex.get("lead") or ""
        parts = []
        if lead:
            parts.append(f'<p class="ex-lead">{self.rich(lead)}</p>')
        pts = ex.get("points") or []
        if pts:
            lis = []
            for pt in pts:
                m = re.match(r"^\*\*(.+?)\*\*(\s*[：:]\s*|\s+)?", pt, re.S)
                if m and len(html.unescape(m.group(1))) <= 26:
                    label = self.render_label(m.group(1))
                    sep = m.group(2) or ""
                    sep = "：" if (not sep or "：" in sep or ":" in sep) else " "
                    rest = pt[m.end():]
                    lis.append(f'<li><span class="pl">{label}</span>'
                               f'{html.escape(sep, quote=False)}{self.rich(rest)}</li>')
                else:
                    lis.append(f"<li>{self.rich(pt)}</li>")
            parts.append(f'<ul class="pts">{"".join(lis)}</ul>')
        if ex.get("roadmap"):
            parts.append(self.render_roadmap(ex["roadmap"]))
        return "".join(parts)

    # ---------------------------------------------------------------- 图片
    def image_uri(self, path):
        """优先 WebP 无损内嵌（体积约 PNG 的 1/3），失败退回 PNG。"""
        cache_dir = self._path("work/web_img")
        try:
            from PIL import Image
        except Exception:
            self.warnings.append("未安装 Pillow，图片按原 PNG 内嵌")
            return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode(), None

        st = path.stat()
        key = f"{path.stem}-{int(st.st_mtime)}-{st.st_size}"
        cache = cache_dir / (key + ".webp")
        if cache.exists():
            data = cache.read_bytes()
        else:
            try:
                with Image.open(path) as im:
                    im = im.convert("RGB")
                    buf = io.BytesIO()
                    im.save(buf, "WEBP", lossless=True, quality=100, method=4)
                    data = buf.getvalue()
                cache_dir.mkdir(parents=True, exist_ok=True)
                cache.write_bytes(data)
            except Exception as e:  # pragma: no cover
                self.warnings.append(f"WebP 转换失败（{path.name}: {e}），退回 PNG")
                return ("data:image/png;base64," +
                        base64.b64encode(path.read_bytes()).decode(), None)
        try:
            from PIL import Image as _I
            with _I.open(io.BytesIO(data)) as im2:
                size = im2.size
        except Exception:
            size = None
        return "data:image/webp;base64," + base64.b64encode(data).decode(), size

    def slide_path(self, page):
        name = page.get("slide")
        if not name:
            name = f"c{page['n']:02d}.png" if page.get("crop") else f"s{page['n']:02d}.png"
        return self._path(self.cfg.get("slides_dir", "slides")) / name

    # ---------------------------------------------------------------- 标题
    @staticmethod
    def clean_title(raw):
        t = re.sub(r"\s+", " ", (raw or "").strip())
        t = re.sub(r"^\d+(?:\.\d+)*[\s\u3000.．、]*", "", t)
        return t or (raw or "").strip()

    def zh_title(self, page):
        first_h = None
        for b in page.get("translation", []):
            if b.get("k") == "h1":
                return self.clean_title(b.get("t"))
            if b.get("k") == "h" and first_h is None:
                first_h = b.get("t")
        return self.clean_title(first_h or page.get("title_en") or f"第 {page['n']} 页")

    @staticmethod
    def major(section):
        m = re.match(r"(\d+\.\d+)", section or "")
        return m.group(1) if m else None

    def roadmap_map(self):
        for p in self.pages:
            ex = p.get("explanation") or {}
            if ex.get("roadmap"):
                return {str(r[0]): str(r[1]) for r in ex["roadmap"]}
        return {}

    # ---------------------------------------------------------------- 组装
    def render_page(self, page):
        n = page["n"]
        self.page_state = set()
        title_en = re.sub(r"\s+", " ", page.get("title_en") or "").strip()
        section = page.get("section") or ""
        img_uri, size = self.image_uri(self.slide_path(page))
        wh = f' width="{size[0]}" height="{size[1]}"' if size else ""
        alt = html.escape(f"英文原版第 {n} 页：{title_en}", quote=True)
        title_attr = html.escape(title_en, quote=True)

        head = [
            f'<span class="pg-no">P{n}</span>',
            f'<span class="pg-sec">{html.escape(section)}</span>' if section else "",
            f'<h2 class="pg-title-en">{html.escape(title_en)}</h2>' if title_en else "",
            f'<a class="pg-link" href="#p{n}" title="本页链接">#</a>',
        ]
        tr = self.render_translation(page.get("translation") or [])
        ex = self.render_explanation(page.get("explanation") or {})
        self.page_state = None
        return f'''<section class="page" id="p{n}" data-n="{n}">
  <header class="pg-head">{"".join(head)}</header>
  <div class="page-grid">
    <figure class="plate">
      <div class="plate-frame">
        <img class="plate-img" src="{img_uri}" data-n="{n}" data-title="{title_attr}"
             alt="{alt}"{wh} loading="lazy" decoding="async">
      </div>
      <button class="plate-zoom" type="button" aria-label="放大第 {n} 页英文原版" title="放大原图">⤢</button>
    </figure>
    <div class="reading">
      <section class="tr" aria-label="第 {n} 页翻译">
        <div class="sec-lbl">{html.escape(self.labels["translation"])}</div>
        <div class="tr-body">{tr}</div>
      </section>
      <section class="ex" aria-label="第 {n} 页讲解">
        <div class="sec-lbl">{html.escape(self.labels["explanation"])}</div>
        <div class="ex-body">{ex}</div>
        <button class="reveal" type="button" aria-expanded="false">显示讲解</button>
      </section>
    </div>
  </div>
</section>'''

    def render_body(self):
        rmap = self.roadmap_map()
        parts, seen = [], set()
        for page in self.pages:
            mj = self.major(page.get("section"))
            # 只在该节第一次出现时插入分隔标题：原课件页序会把同一节的图表页放到后面，
            # 重复插标题会让目录看起来跳来跳去。
            if mj and mj not in seen:
                desc = rmap.get(mj, "")
                parts.append(
                    f'<div class="sec-sep"><span class="ss-k">{html.escape(mj)}</span>'
                    f'<span class="ss-t">{self.rich(desc)}</span></div>' if desc else
                    f'<div class="sec-sep"><span class="ss-k">{html.escape(mj)}</span></div>'
                )
                seen.add(mj)
            parts.append(self.render_page(page))
        return "\n".join(parts)

    def render_toc(self):
        rmap = self.roadmap_map()
        groups = []   # [(key, label, [(page, title)])]
        idx = {}
        for page in self.pages:
            mj = self.major(page.get("section"))
            key = mj or "__open__"
            if key not in idx:
                if key == "__open__":
                    label = "开篇"
                else:
                    label = rmap.get(key, "")
                idx[key] = len(groups)
                groups.append((key, label, []))
            groups[idx[key]][2].append((page, self.zh_title(page)))

        out = []
        for key, label, items in groups:
            head = ""
            if key == "__open__":
                head = '<span class="t">开篇</span>'
            else:
                head = (f'<span class="k">{html.escape(key)}</span>'
                        f'<span class="t">{self.rich(label)}</span>')
            links = "".join(
                f'<a href="#p{page["n"]}" data-n="{page["n"]}">'
                f'<span class="num">{page["n"]}</span>'
                f'<span class="t">{self.rich(title)}</span></a>'
                for page, title in items
            )
            out.append(f'<div class="toc-g"><p class="toc-h">{head}</p>{links}</div>')
        return "".join(out)

    def render_glossary(self):
        if not self.glossary:
            return '<p class="search-empty">还没有为本章编写术语表（glossary.json）。</p>'
        items = []
        for g in self.glossary:
            en = f' <span class="g-en">{html.escape(g["en"])}</span>' if g["en"] else ""
            items.append(
                f'<article class="g-item" id="g-{html.escape(g["id"])}">'
                f'<h3>{html.escape(g["zh"])}{en}</h3>'
                f'<p>{self.rich(g["def"])}</p></article>'
            )
        return "".join(items)

    def search_text(self, page):
        chunks = []
        for b in page.get("translation") or []:
            k = b.get("k")
            if k in ("h", "h1", "p", "note", "fm"):
                chunks.append(b.get("t", ""))
            elif k == "l0" or k == "l1" or k == "l2":
                chunks.append(b.get("t", ""))
            elif k == "tt":
                chunks.extend(" ".join(row) for row in b.get("rows") or [])
                chunks.extend(b.get("cols") or [])
            elif k == "eqtab":
                chunks.extend(" ".join(row) for row in b.get("rows") or [])
        ex = page.get("explanation") or {}
        if ex.get("lead"):
            chunks.append(ex["lead"])
        chunks.extend(ex.get("points") or [])
        for row in ex.get("roadmap") or []:
            chunks.extend(str(c) for c in row)
        text = "。".join(c for c in chunks if c)
        text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
        text = re.sub(r"\*(?!\s)([^*]+?)\*", r"\1", text)
        text = mathkit.plain(text)
        return re.sub(r"\s+", " ", text)

    def doc_data(self):
        return {
            "docId": self.cfg.get("doc_id") or self._slug(self.cfg.get("title", "handout")),
            "title": self.cfg.get("title", ""),
            "course": self.cfg.get("course", ""),
            "chapter": self.cfg.get("chapter", ""),
            "labels": self.labels,
            "pages": [
                {"n": p["n"], "title": self.zh_title(p),
                 "section": p.get("section", ""), "text": self.search_text(p)}
                for p in self.pages
            ],
            "glossary": [
                {"id": g["id"], "zh": g["zh"], "en": g["en"], "def": g["def"]}
                for g in self.glossary
            ],
        }

    @staticmethod
    def _slug(s):
        return hashlib.sha1(s.encode("utf-8")).hexdigest()[:10]

    # ---------------------------------------------------------------- 校验
    def validate(self):
        errs = []
        ns = [p["n"] for p in self.pages]
        if ns != list(range(1, len(ns) + 1)):
            errs.append(f"页码必须从 1 连续到 N，实际 {ns}")
        src = self.cfg.get("source_pdf")
        if src:
            pdf = self._path(src)
            if pdf.exists():
                try:
                    import fitz
                    with fitz.open(pdf) as doc:
                        if doc.page_count != len(self.pages):
                            errs.append(f"页数不符：课件 {doc.page_count} 页，内容 {len(self.pages)} 页")
                except Exception:
                    self.warnings.append("未安装 PyMuPDF，跳过与原 PDF 的页数校验")
            else:
                self.warnings.append(f"找不到 source_pdf：{src}")
        for p in self.pages:
            if not (p.get("translation") or []):
                errs.append(f"第 {p['n']} 页没有 translation")
            if not (p.get("explanation") or {}).get("points"):
                self.warnings.append(f"第 {p['n']} 页讲解为空")
            if not self.slide_path(p).exists():
                errs.append(f"第 {p['n']} 页缺截图：{self.slide_path(p)}")
        unused = [g["zh"] for g in self.glossary if g["id"] not in self.used_terms]
        if unused:
            self.warnings.append("术语表里这些词没有在正文/讲解中命中（可能只出现在页标题里，不影响术语速查面板）：" + "、".join(unused))
        return errs, unused

    # ---------------------------------------------------------------- 构建
    def build(self, out_path):
        # 先渲染（术语命中统计在渲染过程中产生），再校验
        body = self.render_body()
        errs, unused = self.validate()
        if errs:
            for e in errs:
                print(f"[FAIL] {e}", file=sys.stderr)
            return None
        toc = self.render_toc()
        gloss = self.render_glossary()
        data = json.dumps(self.doc_data(), ensure_ascii=False).replace("</", "<\\/")

        title = self.cfg.get("title") or f'{self.cfg.get("course", "")} {self.cfg.get("chapter", "")}'
        desc = (f'{self.cfg.get("course", "")} {self.cfg.get("chapter", "")}'
                f' 中英对照精读讲义：英文原版 + 中文翻译 + 中文讲解，共 {len(self.pages)} 页')

        shell = (ASSETS / "shell.html").read_text(encoding="utf-8")
        css = (ASSETS / "style.css").read_text(encoding="utf-8")
        js = (ASSETS / "app.js").read_text(encoding="utf-8")

        repl = {
            "{{TITLE}}": html.escape(title),
            "{{DESC}}": html.escape(desc, quote=True),
            "{{COURSE}}": html.escape(self.cfg.get("course", "")),
            "{{CHAPTER}}": html.escape(self.cfg.get("chapter", "")),
            "{{DOC_TAG}}": html.escape(self.cfg.get("doc_tag", DEFAULTS["doc_tag"])),
            "{{DOC_ID}}": html.escape(self._slug(title)),
            "{{N}}": str(len(self.pages)),
            "{{TOC}}": toc,
            "{{BODY}}": body,
            "{{GLOSSARY}}": gloss,
            "{{GCOUNT}}": str(len(self.glossary)),
            "{{DATA}}": data,
        }
        for k, v in repl.items():
            shell = shell.replace(k, v)
        shell = shell.replace("{{CSS}}", css)
        shell = shell.replace("{{KATEX_CSS}}", mathkit.head_snippets())
        shell = shell.replace("{{KATEX_JS}}", mathkit.body_snippets())
        shell = shell.replace("{{JS}}", js)

        out = pathlib.Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(shell, encoding="utf-8")

        n_inline, n_display = mathkit.stats(self.pages)
        report = {
            "version": VERSION,
            "pages": len(self.pages),
            "math_inline": n_inline,
            "math_display": n_display,
            "glossary": len(self.glossary),
            "term_links": self.term_links,
            "unused_terms": unused,
            "warnings": self.warnings,
            "size_mb": round(out.stat().st_size / 1048576, 2),
            "out": str(out),
        }
        work = self._path(self.cfg.get("work_dir", "work"))
        work.mkdir(parents=True, exist_ok=True)
        (work / "web-build.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        print(f"[ok] {out}  ({report['size_mb']} MB)")
        print(f"     页数 {len(self.pages)} · 术语 {len(self.glossary)} 条 · "
              f"正文术语链接 {self.term_links} 处 · 公式 {n_inline + n_display} 条")
        for w in self.warnings:
            print(f"[warn] {w}")
        return report


def main():
    ap = argparse.ArgumentParser(description="构建交互式 HTML 讲义（单文件、离线可用）")
    ap.add_argument("--config", required=True, help="course.json 路径")
    ap.add_argument("--out", help="覆盖 out_html 输出路径")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    cfg_path = pathlib.Path(args.config).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    base = cfg_path.parent

    b = Builder(cfg, base)
    if not args.quiet:
        print(f"build_web v{VERSION} · {cfg.get('course', '')} {cfg.get('chapter', '')}")
    out = args.out or cfg.get("out_html")
    if not out:
        print("[FAIL] course.json 缺少 out_html，且未给 --out：HTML 流程（B）需要它。"
              "如果这次只要 PDF，请改用 build_handout.py（PDF 流程 A）；"
              "两种都要见 SKILL.md 的流程 C。", file=sys.stderr)
        return 1
    out = out if pathlib.Path(out).is_absolute() else (base / out)
    report = b.build(out)
    return 0 if report else 1


if __name__ == "__main__":
    sys.exit(main())