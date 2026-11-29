#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从原课件 PDF 里提取每页、每层级文字的真实颜色，用于给译文配色。

译文要「原文什么颜色，译文就什么颜色」时，不要靠肉眼猜，直接读 PDF 里的文字颜色：
本脚本按字号把正文行分成层级（字号最大的正文层 = 第 1 级，依次往下），
每级取出现最多的颜色；标题单独取色。

用法：
    # 仅查看
    python3 extract_colors.py 课件.pdf

    # 导出 JSON
    python3 extract_colors.py 课件.pdf --json colors.json

    # 直接写回内容文件：给每页加 "colors": {"l0": "#438086", ...}
    # （深色/近黑不写，交给默认纯黑）
    python3 extract_colors.py 课件.pdf --patch content.json

依赖：PyMuPDF
"""
import argparse
import json
import pathlib
import sys
from collections import Counter, defaultdict

try:
    import fitz
except ImportError:
    sys.exit("缺少 PyMuPDF：pip install pymupdf")


def hexc(c):
    return "#%06X" % c


def is_dark(c):
    """近黑 / 深色 → 视作黑色（按「深色字统一纯黑」规则）。"""
    r, g, b = (c >> 16) & 255, (c >> 8) & 255, c & 255
    return (0.299 * r + 0.587 * g + 0.114 * b) < 90 and max(r, g, b) - min(r, g, b) < 40


def _luma(c):
    r, g, b = (c >> 16) & 255, (c >> 8) & 255, c & 255
    return 0.299 * r + 0.587 * g + 0.114 * b


def marker_level(txt):
    """项目符号 → 层级（1/2/3）。本课件用 •、▫、Wingdings 私有区字符（\\uf096）。"""
    if not txt:
        return 0
    c = txt[0]
    if c == "•":
        return 1
    if c == "▫":
        return 2
    if c in "▪◦·–-" or 0xE000 <= ord(c) <= 0xF8FF:
        return 3
    return 0


def page_colors(page):
    """返回 (title_color, {1: c, 2: c, 3: c})；只返回非白色层级。"""
    lines = []
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0:
            continue
        for l in b["lines"]:
            spans = [s for s in l["spans"] if s["text"].strip()]
            if not spans:
                continue
            txt = "".join(s["text"] for s in l["spans"]).strip()
            if not txt or txt.isdigit():
                continue
            cols = Counter()
            for s in spans:
                cols[s["color"]] += len(s["text"])
            lines.append({"txt": txt, "size": max(s["size"] for s in spans),
                          "color": cols.most_common(1)[0][0]})
    if not lines:
        return None, {}

    title_size = max(l["size"] for l in lines)
    title_rows = [l for l in lines if l["size"] >= title_size - 1.5]
    body = [l for l in lines
            if l["size"] < title_size - 1.5 and l["size"] >= 12 and _luma(l["color"]) < 200]

    def dominant(rows):
        if not rows:
            return None
        cands = [l for l in rows if _luma(l["color"]) < 200]
        return Counter(l["color"] for l in cands).most_common(1)[0][0] if cands else None

    levels = {}
    by_marker = {1: [], 2: [], 3: []}
    unmatched = []
    for l in body:
        m = marker_level(l["txt"])
        (by_marker[m] if m else unmatched).append(l)
    for lvl in (1, 2, 3):
        c = dominant(by_marker[lvl])
        if c is not None:
            levels[lvl] = c

    # 缺层级时按字号补：比上一级更小的字号即下一级
    for lvl in (1, 2, 3):
        if lvl in levels:
            continue
        prev = levels.get(lvl - 1)
        if prev is None and lvl > 1:
            continue
        prev_size = None
        if lvl == 1:
            prev_size = 10_000
        elif lvl - 1 in levels:
            rows_prev = by_marker[lvl - 1] or [l for l in body if l["color"] == prev]
            if rows_prev:
                prev_size = sorted(r["size"] for r in rows_prev)[len(rows_prev) // 2]
        if prev_size is None:
            continue
        cands = [l for l in unmatched if l["size"] <= prev_size - 1]
        c = dominant(cands)
        if c is None:
            break
        levels[lvl] = c

    return dominant(title_rows), levels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--json", help="导出颜色 JSON")
    ap.add_argument("--patch", help="把颜色写回内容 JSON（按页号匹配）")
    args = ap.parse_args()

    doc = fitz.open(pathlib.Path(args.pdf).expanduser())
    result = {}
    print(f"{'页':>3}  {'标题':9} {'一级':9} {'二级':9} {'三级':9}")
    for i, page in enumerate(doc, start=1):
        title, levels = page_colors(page)
        entry = {
            "title": hexc(title) if title is not None else None,
            "levels": {str(k): hexc(v) for k, v in levels.items()},
        }
        # 深色统一记作 null，交给默认纯黑
        if title is not None and is_dark(title):
            entry["title"] = None
        for k, v in list(entry["levels"].items()):
            if is_dark(int(v[1:], 16)):
                entry["levels"][k] = None
        result[str(i)] = entry
        print(f"{i:>3}  {entry['title'] or '-':9} "
              f"{entry['levels'].get('1') or '-':9} {entry['levels'].get('2') or '-':9} "
              f"{entry['levels'].get('3') or '-':9}")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
        print(f"\n颜色 JSON: {args.json}")

    if args.patch:
        path = pathlib.Path(args.patch)
        content = json.loads(path.read_text(encoding="utf-8"))
        for page in content["pages"]:
            entry = result.get(str(page["n"]))
            if not entry:
                continue
            colors = {}
            lv = entry["levels"]
            if lv.get("1"):
                colors["l0"] = lv["1"]
            if lv.get("2"):
                colors["l1"] = lv["2"]
            if lv.get("3"):
                colors["l2"] = lv["3"]
            if colors:
                page["colors"] = colors
            else:
                page.pop("colors", None)
        path.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"已写回 {path}（仅非黑色层级会写入 colors）")


if __name__ == "__main__":
    main()
