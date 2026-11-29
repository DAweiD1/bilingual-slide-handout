#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LaTeX 公式支持（KaTeX）——三种产物共用的小工具。

内容写法
--------
* 行内公式：正文里写 ``$...$``（如 ``$Z(t,T)$``、``$\\max(S-K,0)$``）。
* 独立公式：``content.json`` 里用块类型 ``{"k": "math", "t": "..."}``。
* 字面美元符号写 ``\\$``。

产物实现
--------
构建时把公式输出成 ``<span class="math" data-tex="...">``（独立公式再包一层
``.math-block``），并内嵌 KaTeX 的 CSS（字体转 base64）与 JS，由浏览器在加载后
渲染成真正的数学排版；单文件、离线、打印/PDF 同样有效（Chrome 打印前已渲染）。

KaTeX 版本与许可：``scripts/web/vendor/katex/``（MIT，见 LICENSE）。
"""
import functools
import html
import pathlib
import re

KATEX_DIR = pathlib.Path(__file__).resolve().parent / "web" / "vendor" / "katex"

# 行内公式：$...$（不跨行、不吞 **粗体、支持 \$ 转义、不匹配 $$）
INLINE_RE = re.compile(r"(?<!\\)\$(?!\$)((?:\\.|[^$\\])+?)(?<!\\)\$(?!\$)")
FONT_URL_RE = re.compile(r"url\((['\"]?)fonts/([A-Za-z0-9_\-.]+)\.(woff2|woff|ttf)\1\)")

# ---------------------------------------------------------------- 解析
def has_math(text):
    return bool(text) and "$" in text and INLINE_RE.search(text) is not None


def split_inline(text):
    """'a $x$ b' -> [('text','a '), ('math','x'), ('text',' b')]"""
    text = text or ""
    out, last = [], 0
    for m in INLINE_RE.finditer(text):
        if m.start() > last:
            out.append(("text", text[last:m.start()]))
        out.append(("math", m.group(1).strip()))
        last = m.end()
    if last < len(text):
        out.append(("text", text[last:]))
    return out or [("text", "")]


def unescape_dollars(text):
    """把作者写的字面 \\$ 还原成 $。"""
    return (text or "").replace("\\$", "$")


def plain(text):
    """给搜索索引用的纯文本：去掉 $ 包裹与常见 TeX 命令。"""
    def repl(m):
        t = m.group(1)
        t = re.sub(r"\\[a-zA-Z]+", " ", t)
        t = re.sub(r"[{}^_\\]", "", t)
        return " " + t + " "

    text = INLINE_RE.sub(repl, text or "")
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- 输出片段
def _fallback(tex):
    return f'<span class="math-src">{html.escape(tex, quote=False)}</span>'


def inline_tag(tex):
    return (f'<span class="math" data-tex="{html.escape(tex, quote=True)}" '
            f'data-display="0">{_fallback(tex)}</span>')


def display_tag(tex):
    return (f'<div class="math-block"><span class="math" '
            f'data-tex="{html.escape(tex, quote=True)}" '
            f'data-display="1">{_fallback(tex)}</span></div>')


# ---------------------------------------------------------------- 资源
@functools.lru_cache(maxsize=1)
def katex_css():
    """KaTeX 样式；woff2 字体转 data URI（单文件离线可用），woff/ttf 兜底删掉。"""
    css = (KATEX_DIR / "katex.min.css").read_text(encoding="utf-8")

    def repl(m):
        name = m.group(2)
        if m.group(3) != "woff2":
            return ""                      # 只保留 woff2
        p = KATEX_DIR / "fonts" / f"{name}.woff2"
        if not p.exists():
            return ""
        b64 = __import__("base64").b64encode(p.read_bytes()).decode()
        return f"url(data:font/woff2;base64,{b64})"

    css = FONT_URL_RE.sub(repl, css)
    # 清理残留的、指向文件的 url()
    css = re.sub(r",?\s*url\(['\"]?fonts/[^)]+\)\s*format\([^)]*\)", "", css)
    if "fonts/" in css:
        import warnings
        warnings.warn("KaTeX CSS 仍有未内嵌的字体引用", RuntimeWarning)
    return css


def katex_js():
    return (KATEX_DIR / "katex.min.js").read_text(encoding="utf-8")


MATH_CSS = """
/* ---------------- 数学公式（KaTeX） ---------------- */
.math { font-size: 0.95em; }                    /* 行内公式略小于正文 */
ul.pts .math, .tr-p .math, .bl .math { font-size: 0.93em; }  /* 列表/段落里再收一点，防横向溢出 */
.math-block {
  font-size: 0.86em;               /* 独立公式略小于正文，避免超出栏宽 */
  margin: 0.55rem 0 0.5rem;
  padding: 0.1rem 0;
  overflow-x: auto; overflow-y: hidden;
  text-align: center;
}
.math-block .katex-display { margin: 0; }
.math-src {
  font-family: ui-monospace, "SF Mono", Menlo, monospace;
  font-size: 0.88em; color: var(--muted, #6c7a8a);
}
.katex { color: inherit; }
.katex .text, .katex .cjk_fallback, .katex .cjk,
.katex .mord.mtight { font-family: KaTeX_Main, "PingFang SC", "Hiragino Sans GB", serif; }
.katex-display > .katex { white-space: nowrap; }
@media print {
  /* 打印/PDF 里再收一点，避免公式把右栏顶出 A4 页高 */
  .math-block { font-size: 0.82em; margin: 0.35rem 0 0.3rem; }
  ul.pts .math, .tr-p .math, .bl .math { font-size: 0.88em; }
}
"""

RENDER_JS = """
(function () {
  function renderMath() {
    var nodes = document.querySelectorAll('.math[data-tex]');
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (el.getAttribute('data-rendered')) continue;
      try {
        katex.render(el.getAttribute('data-tex'), el, {
          displayMode: el.getAttribute('data-display') === '1',
          throwOnError: false, strict: false, trust: false
        });
        el.setAttribute('data-rendered', '1');
      } catch (e) {
        el.setAttribute('data-rendered', 'error');
      }
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () {});
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', renderMath);
  } else { renderMath(); }
  window.renderMath = renderMath;
})();
"""


def head_snippets():
    """<head> 里要插入的内容：KaTeX 样式 + 公式覆盖样式。"""
    return f"<style>{katex_css()}</style><style>{MATH_CSS}</style>"


def body_snippets():
    """</body> 前要插入的内容：KaTeX 脚本 + 渲染调用。"""
    return f"<script>{katex_js()}</script><script>{RENDER_JS}</script>"


def stats(pages):
    """统计公式数量，便于构建日志。"""
    n_inline = n_display = 0
    for p in pages:
        texts = []
        for b in p.get("translation", []):
            if b.get("k") == "math":
                n_display += 1
            for key in ("t",):
                if b.get(key):
                    texts.append(b[key])
            for row in b.get("rows", []) or []:
                texts.extend(row)
            texts.extend(b.get("cols", []) or [])
        ex = p.get("explanation") or {}
        texts.append(ex.get("lead") or "")
        texts.extend(ex.get("points") or [])
        for row in ex.get("roadmap") or []:
            texts.extend(str(c) for c in row)
        n_inline += sum(len(INLINE_RE.findall(t)) for t in texts if t)
    return n_inline, n_display


if __name__ == "__main__":
    print("katex dir:", KATEX_DIR, "exists:", KATEX_DIR.exists())
    print("css bytes:", len(katex_css()), "js bytes:", len(katex_js()))
    print(split_inline("价格 $P=\\dfrac{C}{(1+y)^t}$ 与 $\\max(S-K,0)$"))
    print(plain("价格 $P=\\dfrac{C}{(1+y)^t}$ 与 $\\max(S-K,0)$"))