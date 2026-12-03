#!/usr/bin/env python3
"""把带原文插图的解读稿转成两种发布形态：
   1) 自包含 HTML（图片 base64 内嵌，双击即可看）
   2) Word（图片按位插入，便于粘进公众号编辑器）

用法：
   python build_preview.py <稿件.md> [--outdir 输出目录]
"""

import base64
import mimetypes
import re
import sys
from pathlib import Path

import markdown
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
INLINE_CODE = re.compile(r"`([^`]+)`")


def to_html(md_text, base):
    def repl(m):
        alt, src = m.group(1), m.group(2)
        p = (base / src)
        if not p.exists():
            return m.group(0)
        mime = mimetypes.guess_type(p.name)[0] or "image/png"
        b64 = base64.b64encode(p.read_bytes()).decode()
        return f'<figure><img alt="{alt}" src="data:{mime};base64,{b64}"></figure>'

    body = IMG_RE.sub(repl, md_text)
    html = markdown.markdown(body, extensions=["tables", "fenced_code", "sane_lists"])
    css = """
body{max-width:820px;margin:32px auto;padding:0 20px;font-family:-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;line-height:1.85;color:#222;font-size:16px}
h1{font-size:26px;line-height:1.4;margin:16px 0 24px}
h2{font-size:20px;margin:34px 0 12px;padding-left:10px;border-left:4px solid #d33}
p{margin:14px 0}
table{border-collapse:collapse;width:100%;font-size:14px;margin:18px 0}
th,td{border:1px solid #ddd;padding:8px 10px;text-align:left}
th{background:#faf3f3}
figure{margin:22px 0;text-align:center}
img{max-width:100%;border:1px solid #eee}
figcaption{font-size:13px;color:#888;margin-top:6px}
blockquote{border-left:3px solid #eee;margin:14px 0;padding:6px 14px;color:#555;background:#fafafa}
em{color:#666}
"""
    return f"<!doctype html><html lang='zh'><meta charset='utf-8'><title>{Path(base).name}</title><style>{css}</style><body>{html}</body></html>"


def add_rich(par, text, size=None, color=None, italic=False):
    text = text.replace("\\*", "*")
    pos = 0
    for m in re.finditer(r"\*\*(.+?)\*\*|`(.+?)`", text):
        if m.start() > pos:
            r = par.add_run(text[pos:m.start()])
            r.italic = italic
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = color
        seg = m.group(1) if m.group(1) else m.group(2)
        r = par.add_run(seg)
        if m.group(1):
            r.bold = True
        else:
            r.font.name = "Consolas"
        r.italic = italic
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = color
        pos = m.end()
    if pos < len(text):
        r = par.add_run(text[pos:])
        r.italic = italic
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = color


def to_docx(md_text, base, out):
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "微软雅黑"
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")

    lines = md_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        s = line.strip()
        if not s:
            i += 1
            continue
        if s == "---":
            i += 1
            continue
        m = IMG_RE.fullmatch(s)
        if m:
            p = base / m.group(2)
            if p.exists():
                doc.add_picture(str(p), width=Cm(15.5))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not re.fullmatch(r"[:\-\s|]+", lines[i].strip()):
                    rows.append(cells)
                i += 1
            if rows:
                ncol = max(len(r) for r in rows)
                tb = doc.add_table(rows=0, cols=ncol)
                tb.style = "Table Grid"
                for ri, row in enumerate(rows):
                    cells = tb.add_row().cells
                    for ci in range(ncol):
                        txt = row[ci] if ci < len(row) else ""
                        par = cells[ci].paragraphs[0]
                        add_rich(par, txt, size=9)
                        if ri == 0:
                            for r in par.runs:
                                r.bold = True
            continue
        if s.startswith("# "):
            p = doc.add_paragraph()
            add_rich(p, s[2:].strip(), size=17)
            for r in p.runs:
                r.bold = True
            i += 1
            continue
        if s.startswith("## "):
            p = doc.add_paragraph()
            add_rich(p, s[3:].strip(), size=13.5)
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = RGBColor(0xB0, 0x1E, 0x1E)
            i += 1
            continue
        if s.startswith("> "):
            p = doc.add_paragraph()
            add_rich(p, s[2:].strip(), size=9.5, color=RGBColor(0x66, 0x66, 0x66))
            i += 1
            continue
        if s.startswith("*原文") or (s.startswith("*") and s.endswith("*") and "Fig" in s):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_rich(p, s.strip("*"), size=9, color=RGBColor(0x77, 0x77, 0x77), italic=True)
            i += 1
            continue
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.space_after = Pt(6)
        add_rich(p, s, size=10.5)
        i += 1

    doc.save(out)
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print("usage: python build_preview.py <稿件.md> [--outdir dir]")
        return 2
    md_path = Path(args[0])
    base = md_path.parent
    outdir = Path(args[args.index("--outdir") + 1]) if "--outdir" in sys.argv else base
    outdir.mkdir(parents=True, exist_ok=True)
    text = md_path.read_text(encoding="utf-8")

    html_path = outdir / (md_path.stem + ".html")
    html_path.write_text(to_html(text, base), encoding="utf-8")
    print("HTML:", html_path, f"{html_path.stat().st_size/1024:.0f} KB")

    docx_path = outdir / (md_path.stem + ".docx")
    to_docx(text, base, docx_path)
    print("DOCX:", docx_path, f"{docx_path.stat().st_size/1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
