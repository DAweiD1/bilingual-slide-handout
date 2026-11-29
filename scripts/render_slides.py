#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把课件 PDF 拆成逐页 PNG，并生成写作辅助文件。

用法：
    python3 render_slides.py SOURCE.pdf --out WORKDIR [--zoom 3] \
        [--crop 5,6,9,12] [--detect]

输出（均在 WORKDIR 下）：
    slides/s01.png ...      每页整页截图（zoom 倍，默认 3x）
    slides/c05.png ...      指定页的裁白版本（仅 --crop 指定的页）
    source-text.md          每页可提取文字（写内容时对照用）
    candidates.json         无文字/少文字页清单（大概率是图表页，建议裁剪）
    render-manifest.json    页数、每页文字字数、图片尺寸

依赖：PyMuPDF
"""
import argparse
import json
import pathlib
import sys

try:
    import fitz  # PyMuPDF
except ImportError:
    sys.exit("缺少 PyMuPDF：pip install pymupdf")


def content_bbox(pixmap, white_threshold=248, pad=22):
    """返回非白色内容的包围盒（像素），加 pad 边距。"""
    import numpy as np
    from PIL import Image

    arr = np.frombuffer(pixmap.samples, dtype=np.uint8)
    arr = arr.reshape(pixmap.height, pixmap.width, pixmap.n)
    rgb = arr[:, :, :3]
    mask = (rgb < white_threshold).any(axis=2)
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return None
    x0 = max(int(xs.min()) - pad, 0)
    y0 = max(int(ys.min()) - pad, 0)
    x1 = min(int(xs.max()) + 1 + pad, pixmap.width)
    y1 = min(int(ys.max()) + 1 + pad, pixmap.height)
    return (x0, y0, x1, y1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--out", required=True, help="工作目录")
    ap.add_argument("--zoom", type=float, default=3.0, help="渲染倍率，默认 3")
    ap.add_argument("--crop", default="", help="要裁白的页码，逗号分隔，如 5,6,9")
    ap.add_argument("--detect", action="store_true", help="只分析不出图")
    ap.add_argument("--pages", default="", help="只处理指定页，如 1-6 或 1,3,5")
    args = ap.parse_args()

    src = pathlib.Path(args.pdf).expanduser().resolve()
    work = pathlib.Path(args.out).expanduser().resolve()
    slides = work / "slides"
    slides.mkdir(parents=True, exist_ok=True)
    crop_pages = {int(x) for x in args.crop.split(",") if x.strip().isdigit()}
    only = set()
    for part in args.pages.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            if a.isdigit() and b.isdigit():
                only.update(range(int(a), int(b) + 1))
        elif part.isdigit():
            only.add(int(part))

    doc = fitz.open(src)
    manifest = {"source": str(src), "pages": len(doc), "zoom": args.zoom, "items": []}
    text_parts = []
    candidates = []

    for i, page in enumerate(doc, start=1):
        text = (page.get_text() or "").strip()
        if only and i not in only:
            continue
        text_parts.append(f"\n\n---\n\n## 第 {i} 页（文字 {len(text)} 字）\n\n{text}")
        pix = page.get_pixmap(matrix=fitz.Matrix(args.zoom, args.zoom))
        name = f"s{i:02d}.png"
        if not args.detect:
            pix.save(slides / name)
        item = {
            "n": i,
            "file": name,
            "width": pix.width,
            "height": pix.height,
            "aspect": round(pix.width / pix.height, 4),
            "text_chars": len(text),
            "cropped": False,
        }
        if len(text) < 40:
            candidates.append({"n": i, "text_chars": len(text), "aspect": item["aspect"]})

        if i in crop_pages:
            if args.detect:
                bbox = None
            else:
                from PIL import Image

                bbox = content_bbox(pix)
            if bbox:
                from PIL import Image

                img = Image.open(slides / name)
                cname = f"c{i:02d}.png"
                img.crop(bbox).save(slides / cname)
                cw, ch = img.crop(bbox).size
                item.update({"cropped": True, "crop_file": cname,
                             "crop_width": cw, "crop_height": ch,
                             "crop_aspect": round(cw / ch, 4)})
        if args.detect and i in crop_pages:
            bbox = content_bbox(pix)
            if bbox:
                item.update({"cropped": True,
                             "crop_aspect": round((bbox[2] - bbox[0]) / (bbox[3] - bbox[1]), 4)})
        manifest["items"].append(item)

    if not args.detect:
        (work / "source-text.md").write_text(
            f"# {src.name} 逐页文字\n" + "".join(text_parts), encoding="utf-8")
    (work / "render-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    (work / "candidates.json").write_text(
        json.dumps({"figure_page_candidates": candidates}, ensure_ascii=False, indent=1),
        encoding="utf-8")

    print(f"页数 {manifest['pages']}｜输出目录 {slides}")
    if candidates:
        print("疑似图表页（建议用 --crop 处理）：",
              ", ".join(str(c["n"]) for c in candidates))
    for it in manifest["items"]:
        if it["cropped"]:
            print(f"  裁剪 p{it['n']}: aspect {it['aspect']} -> {it['crop_aspect']}")


if __name__ == "__main__":
    main()
