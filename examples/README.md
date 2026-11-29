# 样例怎么用

样例是第 1 章的 6 页（原课件第 1、2、3、4、16、17 页），演示：封面/路线图、层级与配色、
普通表格、黑底表头、公式表。

1. 在工作目录里把样例改名：
   - `course.sample.json` → `course.json`
   - `content.sample.json` → `content.json`
   - `glossary.sample.json` → `glossary.json`（想要术语速查时才需要）
2. 渲染截图到 `slides/`（样例故意用 `slide` 字段映射了原页码，所以文件名是 s01…s04、s16、s17）：
   ```bash
   python3 ~/.claude/skills/bilingual-slide-handout/scripts/render_slides.py 课件.pdf \
       --out . --pages 1-4,16,17
   ```
3. 改 `course.json` 的 `course` / `chapter` / `source_pdf` / 输出路径，然后：
   ```bash
   python3 ~/.claude/skills/bilingual-slide-handout/scripts/build_handout.py --config course.json
   # 交互 HTML 版（course.json 里的 out_html / glossary 已指好）
   python3 ~/.claude/skills/bilingual-slide-handout/scripts/build_web.py --config course.json
   ```

正式做整章时删掉 `slide` 字段，让脚本按 `n` 自动找 `s{n:02d}.png`；页号必须是 1..N 连续。
完整 20 页成品见 `FINA 5XXX Fixed Income Analysis/中英对照讲义/`。
