#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交互版 HTML 讲义的浏览器端自检（Playwright + 本机 Chrome）。

对 build_web.py 的产物做结构与交互检查，并把关键界面截成图，便于人工复核：

  * 页数 / 截图解码 / 目录条目 / 分节数量 / 横向溢出 / 顶栏高度同步
  * 对照模式：原文截图 sticky、公式表与表格可横向滚动
  * 搜索：有结果、点进结果后正文有高亮
  * 三种阅读模式（对照 / 沉浸 / 自测）、字号、深浅色
  * 术语抽屉（有术语表时）：能打开、能定位到指定词
  * 原文灯箱：打开、翻页、关闭
  * 移动端 390px：无横向溢出、目录抽屉、搜索可用
  * 打印样式：隐藏顶栏/侧栏、原图改静态排版

用法：
    python3 qa_web.py --html out/xxx.html
    python3 qa_web.py --html out/xxx.html --expect-pages 20 --expect-glossary 33 --expect-sections 6
退出码 1 = 有失败项。
"""
import argparse
import json
import pathlib
import re
import sys

from playwright.sync_api import sync_playwright


class QA:
    def __init__(self, page, out, tag=""):
        self.page, self.out, self.tag = page, out, tag
        self.errors, self.checks = [], {}

    def shot(self, name):
        f = self.out / f"{self.tag}{name}.png"
        self.page.screenshot(path=str(f), full_page=False)
        return f

    def check(self, name, cond, detail=""):
        self.checks[name] = bool(cond)
        if not cond:
            self.errors.append(f"{name}: {detail}")
        return cond

    def jump(self, n):
        self.page.evaluate("n => window.__BSH__.goToPage(n, {instant:true})", n)
        self.page.wait_for_timeout(320)


def pick_query(page):
    """从文档里挑一个真实存在的中文词做搜索词。"""
    q = page.evaluate("""() => {
      const d = window.__DOC__ || {};
      const g = (d.glossary || [])[0];
      if (g && g.zh) return g.zh;
      const t = ((d.pages || [])[2] || (d.pages || [])[0] || {}).text || "";
      const m = t.match(/[\\u4e00-\\u9fa5]{2,4}/);
      return m ? m[0] : "的";
    }""")
    return q


def main():
    ap = argparse.ArgumentParser(description="交互版 HTML 讲义自检")
    ap.add_argument("--html", required=True)
    ap.add_argument("--out", default="qa-web")
    ap.add_argument("--expect-pages", type=int)
    ap.add_argument("--expect-glossary", type=int)
    ap.add_argument("--expect-sections", type=int)
    ap.add_argument("--skip-mobile", action="store_true")
    args = ap.parse_args()

    html_path = pathlib.Path(args.html).resolve()
    if not html_path.exists():
        print(f"[FAIL] 找不到 {html_path}", file=sys.stderr)
        return 2
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    url = html_path.as_uri()

    report = {"info": {}, "checks": {}, "errors": [], "shots": []}
    qa = mqa = tqa = None

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        ctx = browser.new_context(viewport={"width": 1440, "height": 940},
                                  device_scale_factor=1, locale="zh-CN")
        page = ctx.new_page()
        qa = QA(page, out)
        page.on("console", lambda m: report["errors"].append(f"console.{m.type}: {m.text}")
                if m.type == "error" else None)
        page.on("pageerror", lambda e: report["errors"].append(f"pageerror: {e}"))
        page.goto(url, wait_until="load")
        page.wait_for_timeout(800)

        page.evaluate("""async () => {
          const imgs = [...document.querySelectorAll('.plate-img')];
          await Promise.all(imgs.map(i => { i.loading = 'eager'; return i.decode().catch(() => {}); }));
        }""")
        info = page.evaluate("""() => {
          const pages = [...document.querySelectorAll('.page')];
          const imgs = [...document.querySelectorAll('.plate-img')];
          const tb = document.querySelector('.topbar');
          const doc = window.__DOC__ || {};
          return {
            pages: pages.length,
            expectedPages: (doc.pages || []).length,
            imgs: imgs.length,
            broken: imgs.filter(i => !i.complete || i.naturalWidth === 0).length,
            terms: document.querySelectorAll('.term').length,
            toc: document.querySelectorAll('.toc a').length,
            glossary: document.querySelectorAll('.g-item').length,
            seps: document.querySelectorAll('.sec-sep').length,
            labels: document.querySelectorAll('.pl').length,
            secLabels: document.querySelectorAll('.sec-lbl').length,
            tables: document.querySelectorAll('.tbl-box').length,
            title: document.title,
            math: document.querySelectorAll('.math').length,
            mathRendered: document.querySelectorAll('.math[data-rendered="1"]').length,
            mathErrors: document.querySelectorAll('.math[data-rendered="error"]').length,
            hOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            topbarH: tb ? Math.round(tb.getBoundingClientRect().height) : 0,
            topbarVar: getComputedStyle(document.documentElement).getPropertyValue('--topbar').trim(),
            hasApi: !!window.__BSH__,
          };
        }""")
        report["info"] = info
        qa.check("api", info["hasApi"], "window.__BSH__ 不存在")
        qa.check("page_count", info["pages"] == info["expectedPages"] and info["pages"] > 0,
                 f'{info["pages"]} 页 / __DOC__ 有 {info["expectedPages"]} 页')
        if args.expect_pages:
            qa.check("page_count_expected", info["pages"] == args.expect_pages, str(info["pages"]))
        qa.check("images_ok", info["broken"] == 0, f'{info["broken"]} 张图解码失败')
        qa.check("toc_all", info["toc"] == info["pages"], f'{info["toc"]} / {info["pages"]}')
        qa.check("sec_labels", info["secLabels"] == info["pages"] * 2,
                 f'{info["secLabels"]} 个「翻译/讲解」小节标签')
        if args.expect_glossary is not None:
            qa.check("glossary_expected", info["glossary"] == args.expect_glossary,
                     f'{info["glossary"]} 条')
        if args.expect_sections is not None:
            qa.check("sections_expected", info["seps"] == args.expect_sections, str(info["seps"]))
        qa.check("no_h_overflow", info["hOverflow"] <= 0, str(info["hOverflow"]))
        try:
            tv = float(info["topbarVar"].replace("px", ""))
        except ValueError:
            tv = -1
        qa.check("topbar_synced", abs(tv - info["topbarH"]) < 2, f'{info["topbarVar"]} vs {info["topbarH"]}')
        qa.check("terms_linked", info["terms"] > 0, "正文没有术语链接（有 glossary 时应 > 0）")
        if info["math"]:
            qa.check("math_rendered", info["mathRendered"] == info["math"] and info["mathErrors"] == 0,
                     f'{info["mathRendered"]}/{info["math"]} 已渲染，{info["mathErrors"]} 条失败')

        # ---- 对照模式 / sticky / 表格滚动
        qa.jump(3 if info["pages"] >= 3 else 1)
        report["shots"].append(str(qa.shot("01-compare")))
        page.evaluate("window.scrollBy(0, 620)")
        page.wait_for_timeout(350)
        sticky = page.evaluate("""() => {
          const pages = [...document.querySelectorAll('.page')];
          const cur = pages.find(p => {
            const r = p.getBoundingClientRect();
            return r.top <= 160 && r.bottom > 260;
          }) || pages[0];
          const plate = cur ? cur.querySelector('.plate') : null;
          return plate ? Math.round(plate.getBoundingClientRect().top) : null;
        }""")
        report["sticky_top"] = sticky
        qa.check("sticky_plate", sticky is not None and 0 <= sticky <= 160, str(sticky))
        report["tables"] = page.evaluate("""() => [...document.querySelectorAll('.tbl-box')].map(b => ({
          scrollable: b.classList.contains('scrollable'),
          hint: getComputedStyle(b.querySelector('.tbl-hint')).display,
          over: b.querySelector('.tbl-wrap').scrollWidth - b.querySelector('.tbl-wrap').clientWidth
        }))""")
        if report["tables"]:
            qa.check("table_hint", all((not t["scrollable"]) or t["hint"] != "none"
                                      for t in report["tables"]), "可横滚的表格没有显示提示")

        # ---- 搜索
        q = pick_query(page)
        page.fill("#q", q)
        page.wait_for_timeout(400)
        hits = page.evaluate("() => document.querySelectorAll('#search-pop .sr').length")
        report["search"] = {"query": q, "hits": hits}
        qa.check("search_hits", hits > 0, f'「{q}」无结果')
        report["shots"].append(str(qa.shot("02-search")))
        page.press("#q", "Enter")
        page.wait_for_timeout(900)
        report["search"]["hash"] = page.evaluate("() => location.hash")
        report["search"]["marks"] = page.evaluate("() => document.querySelectorAll('mark.hit').length")
        qa.check("search_jump", str(report["search"]["hash"]).startswith("#p"), str(report["search"]))
        qa.check("search_marks", report["search"]["marks"] > 0, str(report["search"]))
        report["shots"].append(str(qa.shot("03-search-hit")))

        # ---- 深色 + 阅读模式
        page.click("#btn-theme")
        page.wait_for_timeout(300)
        report["theme"] = page.evaluate("() => document.documentElement.dataset.theme")
        qa.check("theme_dark", report["theme"] == "dark", str(report["theme"]))
        report["shots"].append(str(qa.shot("04-dark")))
        page.click(".seg button[data-mode='read']")
        page.wait_for_timeout(250)
        qa.check("read_hides_plate", page.evaluate(
            "() => getComputedStyle(document.querySelector('.page .plate')).display") == "none")
        report["shots"].append(str(qa.shot("05-read-mode")))
        page.click("#btn-theme")

        # ---- 自测模式
        page.click(".seg button[data-mode='self']")
        qa.jump(min(4, info["pages"]))
        qa.check("self_hidden", page.evaluate(
            "() => getComputedStyle(document.querySelector('.page .ex-body')).display") == "none")
        report["shots"].append(str(qa.shot("06-self-mode")))
        page.click(".page .reveal")
        page.wait_for_timeout(250)
        qa.check("self_reveal", page.evaluate(
            "() => getComputedStyle(document.querySelector('.page .ex-body')).display") == "block")
        page.click(".seg button[data-mode='compare']")

        # ---- 字号
        before = page.evaluate("() => getComputedStyle(document.documentElement).fontSize")
        page.click("#fs-plus")
        page.wait_for_timeout(200)
        after = page.evaluate("() => getComputedStyle(document.documentElement).fontSize")
        qa.check("font_scale", before != after, f"{before} -> {after}")
        page.click("#fs-minus")

        # ---- 术语抽屉
        if info["glossary"]:
            gid = page.evaluate("() => (window.__DOC__.glossary[0] || {}).id")
            page.evaluate("id => window.__BSH__.openGlossary(id)", gid)
            page.wait_for_timeout(700)
            report["drawer"] = page.evaluate("""() => {
              const body = document.querySelector('.drawer-body');
              const item = document.querySelector('.g-item');
              return {open: !document.querySelector('#drawer').hidden,
                      scrollTop: Math.round(body.scrollTop),
                      visible: item ? item.getBoundingClientRect().top >= body.getBoundingClientRect().top - 5 : false};
            }""")
            qa.check("drawer_open", report["drawer"]["open"], str(report["drawer"]))
            report["shots"].append(str(qa.shot("07-glossary")))
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)
            qa.check("drawer_closed", page.evaluate("() => document.querySelector('#drawer').hidden"))

        # ---- 灯箱
        qa.jump(1)
        page.click(".page .plate-img")
        page.wait_for_timeout(500)
        report["lightbox"] = page.evaluate("""() => ({
          open: !document.querySelector('#lightbox').hidden,
          loaded: document.querySelector('#lb-img').naturalWidth > 0,
          cap: document.querySelector('#lb-cap').textContent})""")
        qa.check("lightbox", report["lightbox"]["open"] and report["lightbox"]["loaded"],
                 str(report["lightbox"]))
        report["shots"].append(str(qa.shot("08-lightbox")))
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(250)
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        qa.check("lightbox_closed", page.evaluate("() => document.querySelector('#lightbox').hidden"))

        # ---- 目录联动 / 进度
        last = info["pages"]
        qa.jump(last)
        page.wait_for_timeout(400)
        report["toc"] = page.evaluate("""() => ({
          active: document.querySelector('.toc a.active')?.getAttribute('data-n'),
          read: document.querySelector('#read-count').textContent,
          pager: document.querySelector('#pager-pos').textContent,
          nextDisabled: document.querySelector('#next-page').disabled})""")
        qa.check("toc_active", report["toc"]["active"] == str(last), str(report["toc"]))
        qa.check("pager_end", report["toc"]["nextDisabled"], str(report["toc"]))
        report["shots"].append(str(qa.shot("09-last-page")))

        # ---- 移动端
        if not args.skip_mobile:
            m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                    locale="zh-CN", is_mobile=True, has_touch=True)
            mp = m.new_page()
            mqa = QA(mp, out, "m-")
            mp.on("pageerror", lambda e: report["errors"].append(f"mobile pageerror: {e}"))
            mp.goto(url, wait_until="load")
            mp.wait_for_timeout(800)
            report["mobile"] = mp.evaluate("""() => ({
              math: document.querySelectorAll('.math').length,
            mathRendered: document.querySelectorAll('.math[data-rendered="1"]').length,
            mathErrors: document.querySelectorAll('.math[data-rendered="error"]').length,
            hOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
              topbarH: Math.round(document.querySelector('.topbar').getBoundingClientRect().height),
              topbarVar: getComputedStyle(document.documentElement).getPropertyValue('--topbar').trim(),
              sidebarX: Math.round(document.querySelector('.sidebar').getBoundingClientRect().left),
              searchVisible: document.querySelector('.search').getBoundingClientRect().height > 20})""")
            mqa.check("no_h_overflow", report["mobile"]["hOverflow"] <= 1, str(report["mobile"]))
            mqa.check("sidebar_offscreen", report["mobile"]["sidebarX"] < 0, str(report["mobile"]))
            mqa.check("search_visible", report["mobile"]["searchVisible"], str(report["mobile"]))
            report["shots"].append(str(mqa.shot("01-top")))
            mqa.jump(3 if info["pages"] >= 3 else 1)
            report["shots"].append(str(mqa.shot("02-page")))
            mp.click("#btn-toc")
            mp.wait_for_timeout(400)
            report["shots"].append(str(mqa.shot("03-toc")))
            mqa.check("sidebar_open", mp.evaluate(
                "() => document.documentElement.classList.contains('sidebar-open')"))
            mp.click(".toc a[data-n]")
            mp.wait_for_timeout(600)
            mqa.check("sidebar_closes", mp.evaluate(
                "() => !document.documentElement.classList.contains('sidebar-open')"))
            m.close()

            t = browser.new_context(viewport={"width": 820, "height": 1000}, locale="zh-CN")
            tp = t.new_page()
            tqa = QA(tp, out, "t-")
            tp.goto(url, wait_until="load")
            tp.wait_for_timeout(700)
            tqa.jump(3 if info["pages"] >= 3 else 1)
            report["shots"].append(str(tqa.shot("01-tablet")))
            t.close()

        # ---- 打印样式
        page.emulate_media(media="print")
        qa.jump(1)
        page.wait_for_timeout(300)
        report["print"] = page.evaluate("""() => ({
          topbar: getComputedStyle(document.querySelector('.topbar')).display,
          plate: getComputedStyle(document.querySelector('.page .plate')).position})""")
        qa.check("print_clean", report["print"]["topbar"] == "none" and report["print"]["plate"] == "static",
                 str(report["print"]))
        report["shots"].append(str(qa.shot("10-print")))
        page.emulate_media(media="screen")
        browser.close()

    report["errors"].extend(qa.errors)
    if mqa:
        report["errors"].extend(mqa.errors)
    if tqa:
        report["errors"].extend(tqa.errors)
    report["checks"] = {**(mqa.checks if mqa else {}), **(tqa.checks if tqa else {}), **qa.checks}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({"info": report["info"], "checks": report["checks"],
                      "errors": report["errors"], "search": report.get("search"),
                      "mobile": report.get("mobile")}, ensure_ascii=False, indent=2))
    print("shots:", len(report["shots"]), "->", out)
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())