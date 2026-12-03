#!/usr/bin/env python3
"""把 PDF 转成纯文本，供 audit_claims.py --source 做数字溯源。

优先用 pymupdf（能读出表格文字层），缺失时回退 pypdf。
遇到几乎没有文字的页面（扫描件/纯图页），会列出来提示改用 OCR。

用法：
    python pdf_to_text.py <input.pdf> [output.txt] [--pages 1-13]

依赖：pymupdf（推荐，pip install pymupdf）；pypdf（回退，可选）
"""

import sys
from pathlib import Path

ENGINE = None
try:
    import pymupdf  # 1.24+
    ENGINE = "pymupdf"
except ImportError:
    try:
        import fitz as pymupdf
        ENGINE = "pymupdf"
    except ImportError:
        pymupdf = None

if pymupdf is None:
    try:
        from pypdf import PdfReader
        ENGINE = "pypdf"
    except ImportError:
        print("缺少解析库：python -m pip install pymupdf")
        sys.exit(2)


def parse_pages(arg, total):
    sel = set()
    for part in arg.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            sel.update(range(int(a), int(b) + 1))
        elif part:
            sel.add(int(part))
    return [p for p in sorted(sel) if 1 <= p <= total]


def extract(path, pages):
    """返回 [(页码, 文本)]。"""
    out = []
    if ENGINE == "pymupdf":
        doc = pymupdf.open(str(path))
        for p in pages:
            try:
                out.append((p, doc[p - 1].get_text("text")))
            except Exception as e:
                out.append((p, ""))
                print(f"p.{p} 提取异常：{e}")
        doc.close()
    else:
        reader = PdfReader(str(path))
        for p in pages:
            try:
                out.append((p, reader.pages[p - 1].extract_text() or ""))
            except Exception as e:
                out.append((p, ""))
                print(f"p.{p} 提取异常：{e}")
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print("usage: python pdf_to_text.py <input.pdf> [output.txt] [--pages 1-13]")
        return 2
    src = Path(args[0])
    if not src.exists():
        print(f"文件不存在: {src}")
        return 2
    out = Path(args[1]) if len(args) > 1 else src.with_suffix(".txt")

    total = 0
    if ENGINE == "pymupdf":
        doc = pymupdf.open(str(src))
        total = doc.page_count
        doc.close()
    else:
        total = len(PdfReader(str(src)).pages)

    pages = list(range(1, total + 1))
    if "--pages" in sys.argv:
        pages = parse_pages(sys.argv[sys.argv.index("--pages") + 1], total)

    chunks = []
    low = []
    for p, txt in extract(src, pages):
        if len(txt.strip()) < 60:
            low.append(p)
        chunks.append(f"\n=== p.{p} ===\n{txt}")

    out.write_text("".join(chunks), encoding="utf-8")
    chars = sum(len(c) for c in chunks)
    print(f"引擎 {ENGINE}｜已写出 {out}（{len(pages)}/{total} 页，{chars} 字符）")
    if low:
        print("以下页面文字过少，可能是扫描件/纯图页，需另做 OCR：" + "、".join(f"p.{p}" for p in low))
    return 0


if __name__ == "__main__":
    sys.exit(main())
