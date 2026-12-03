#!/usr/bin/env python3
"""从 PDF 中按图注裁出原文插图（含矢量图），输出 PNG。

原理：定位 "Fig. N." 图注块，向上取同栏内紧邻的图区，按 300 dpi 渲染裁切。
这样矢量图、位图、多面板图都能完整保留，不会漏掉坐标轴和标注。

用法：
    python extract_figures.py <input.pdf> <outdir> [--figs 1,3,5] [--dpi 300] [--pad 4]
"""

import re
import sys
from pathlib import Path

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        print("缺少 pymupdf：python -m pip install pymupdf")
        sys.exit(2)

CAP_RE = re.compile(r"^\s*(?:Fig\.?|Figure)\s*(\d+)")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        print("usage: python extract_figures.py <input.pdf> <outdir> [--figs 1,3,5] [--dpi 300]")
        return 2
    pdf, outdir = Path(args[0]), Path(args[1])
    outdir.mkdir(parents=True, exist_ok=True)
    want = None
    if "--figs" in sys.argv:
        want = {int(x) for x in sys.argv[sys.argv.index("--figs") + 1].split(",")}
    dpi = int(sys.argv[sys.argv.index("--dpi") + 1]) if "--dpi" in sys.argv else 300
    pad = float(sys.argv[sys.argv.index("--pad") + 1]) if "--pad" in sys.argv else 4

    doc = pymupdf.open(str(pdf))
    saved = []
    for pno in range(doc.page_count):
        page = doc[pno]
        W = page.rect.width
        blocks = [b for b in page.get_text("blocks") if b[6] == 0]
        for b in blocks:
            m = CAP_RE.match(b[4] or "")
            if not m:
                continue
            num = int(m.group(1))
            if want and num not in want:
                continue
            x0, y0, x1, y1 = b[:4]
            full = (x1 - x0) > 0.6 * W
            left = 36 if full else max(0, x0 - pad)
            right = W - 36 if full else min(W, x1 + pad)
            # 向上找同栏内最近的正文块，作为图区上边界
            top = 54
            for o in blocks:
                if o is b:
                    continue
                ox0, oy0, ox1, oy1 = o[:4]
                if oy1 <= y0 + 1 and ox1 > left and ox0 < right:
                    top = max(top, oy1 + 2)
            clip = pymupdf.Rect(left, top, right, y0 - 2)
            if clip.height < 40:
                print(f"跳过 Fig.{num}（p.{pno+1}）：图区高度仅 {clip.height:.0f}pt")
                continue
            pix = page.get_pixmap(clip=clip, dpi=dpi)
            out = outdir / f"fig{num}.png"
            pix.save(str(out))
            saved.append((num, pno + 1, out, clip.width, clip.height, pix.width, pix.height))
            print(f"Fig.{num} p.{pno+1} → {out.name}  区域 {clip.width:.0f}×{clip.height:.0f}pt  像素 {pix.width}×{pix.height}")

    if not saved:
        print("未找到匹配图注；确认 PDF 有文字层，或用 --figs 指定图号")
        return 1
    print(f"共导出 {len(saved)} 张")
    return 0


if __name__ == "__main__":
    sys.exit(main())
