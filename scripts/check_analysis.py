#!/usr/bin/env python3
"""结构自检：检查文献解读稿是否具备可发布的基本要素。

用法：
    python check_analysis.py <稿件.md> [--quiet]

输出：分项 PASS/WARN/FAIL + 需要修改的位置。退出码：有 FAIL 返回 1，否则 0。
只做结构检查，不判断内容正确性。
"""

import re
import sys
from pathlib import Path

AI_WORDS = [
    "综上所述", "值得注意的是", "不仅", "随着", "赋能", "助力", "深度融合",
    "开启了新篇章", "具有重要意义", "效果良好", "显著提升", "未来可期",
    "提供了新思路", "保驾护航", "一站式",
]

LIMIT_KEYS = ("局限", "短板", "不能", "边界", "还差", "尚未", "风险", "代价", "成本")
SOURCE_KEYS = ("DOI", "doi", "[J]", "预印本", "arXiv", "medRxiv")


def split_sections(text):
    lines = text.splitlines()
    heads = []
    for i, line in enumerate(lines):
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            if 2 <= level <= 3:
                heads.append((i, line.lstrip("# ").strip()))
    return lines, heads


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print("usage: python check_analysis.py <稿件.md>")
        return 2
    path = Path(args[0])
    if not path.exists():
        print(f"文件不存在: {path}")
        return 2
    text = path.read_text(encoding="utf-8", errors="ignore")
    lines, heads = split_sections(text)
    body = re.sub(r"\s+", "", text)
    nchar = len(body)

    results = []

    def add(level, name, detail):
        results.append((level, name, detail))

    # 1 篇幅（插图与图注不计入正文字数）
    text_nofig = re.sub(r"^\s*!\[[^\]]*\]\([^)]+\).*$", "", text, flags=re.M)
    text_nofig = re.sub(r"^\s*\*?(?:原文\s*)?(?:Fig\.?\s*\d+|图\s*\d+)[^\n]*$", "", text_nofig, flags=re.M)
    nbody = len(re.sub(r"\s+", "", text_nofig))
    n_img = len(re.findall(r"!\[[^\]]*\]\([^)]+\)", text))
    if nbody < 500:
        add("FAIL", "篇幅", f"{nbody} 字（不含图注），低于速读卡下限 600，疑似只有提纲")
    elif nbody < 1000:
        add("PASS", "篇幅", f"{nbody} 字（速读卡区间）")
    elif nbody < 1800:
        add("WARN", "篇幅", f"{nbody} 字，处于速读卡与标准解读之间，建议确定文体")
    elif nbody <= 6000:
        add("PASS", "篇幅", f"{nbody} 字（标准/深度区间）")
    elif nbody <= 9000 and n_img >= 3:
        add("PASS", "篇幅", f"{nbody} 字，配 {n_img} 张原图（深度图文区间）")
    else:
        add("WARN", "篇幅", f"{nbody} 字，超出 5000，检查是否掺入无关背景")

    # 2 章节
    titles = [t for _, t in heads]
    if len(titles) < 4:
        add("FAIL", "章节", f"只有 {len(titles)} 个二级标题，至少 4 节")
    else:
        add("PASS", "章节", f"{len(titles)} 节")
    weak = [t for t in titles if t in ("研究方法", "实验结果", "结果分析", "讨论", "方法", "结果", "引言", "背景")]
    if weak:
        add("FAIL", "判断句标题", "空标题：" + "、".join(weak) + "，改为结论式标题")
    long_titles = [t for t in titles if len(t) > 26]
    if long_titles:
        add("WARN", "判断句标题", "过长标题：" + "、".join(long_titles[:3]))

    # 3 出处
    has_source = any(k in text for k in SOURCE_KEYS)
    add("PASS" if has_source else "FAIL", "文献出处",
        "已含 DOI/期刊信息" if has_source else "缺 DOI 或完整题录，无法溯源")

    # 4 局限节
    limit_hit = [t for t in titles if any(k in t for k in LIMIT_KEYS)]
    if limit_hit:
        add("PASS", "局限/边界", "有独立节：" + limit_hit[0])
    else:
        has_inline = any(k in text for k in ("未能", "尚未验证", "不能证明", "外推"))
        add("WARN" if has_inline else "FAIL", "局限/边界",
            "只在行文里提及，建议单列一节" if has_inline else "全文没有划清证据边界")

    # 5 数字成对
    perf = re.findall(
        r"(?:AUROC|AUC|准确率|F1|敏感度|特异度|MAE|HR|OR|RR|C-index|C 指数|ρ|相关系数|中位随访)",
        text,
    )
    pairs = (
        text.count("±")
        + len(re.findall(r"(?i)\bvs\b", text))
        + len(re.findall(r"95\s*%\s*CI|95%CI", text))
        + text.count("→")
        + len(re.findall(r"\d+\.\d+（\d", text))
    )
    if len(perf) >= 2 and pairs == 0:
        add("WARN", "数字成对", f"检出 {len(perf)} 处性能数字但无 ±/vs 对照，补基线或区间")
    elif perf:
        add("PASS", "数字成对", f"{len(perf)} 处性能数字，{pairs} 处带对照")
    else:
        add("WARN", "数字成对", "未检出量化结果，确认是否只写了定性结论")

    # 6 图注与配图完整性
    imgs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)
    caps = re.findall(r"^\s*\*?(?:原文\s*)?(?:Fig\.?\s*\d+|图\s*\d+)", text, flags=re.M)
    if imgs:
        missing_files = []
        for src in imgs:
            if src.startswith(("http://", "https://")):
                continue
            if not (path.parent / src).exists():
                missing_files.append(src)
        if missing_files:
            add("FAIL", "图注", f"{len(missing_files)} 张图文件不存在：{missing_files[0]}")
        elif len(caps) < len(imgs):
            add("FAIL", "图注", f"{len(imgs)} 张图只有 {len(caps)} 条图注，每图必须有'原文 Fig.N｜这张图证明了什么'")
        else:
            add("PASS", "图注", f"{len(imgs)} 张原图，{len(caps)} 条图注，文件均在位")
    elif caps:
        add("WARN", "图注", "有图注但无图片文件，确认是否只做文字锚点")
    else:
        add("WARN", "图注", "无图注；有主图时每图至少一句'证明了什么'")

    # 7 AI 味
    hits = []
    for w in AI_WORDS:
        c = text.count(w)
        if c:
            hits.append(f"{w}×{c}")
    if hits:
        add("WARN", "AI 味词", "、".join(hits))
    else:
        add("PASS", "AI 味词", "未命中禁用词")

    # 8 段落长度
    paras = [
        p.strip()
        for p in re.split(r"\n\s*\n", text)
        if p.strip() and not p.strip().startswith("#") and not p.strip().startswith("|")
    ]
    too_long = [(i, len(p)) for i, p in enumerate(paras) if len(p) > 350]
    if too_long:
        add("WARN", "段落长度", f"{len(too_long)} 段超过 350 字，最长 {max(l for _, l in too_long)} 字")
    else:
        add("PASS", "段落长度", "均 ≤350 字")

    # 9 二手来源声明
    if re.search(r"未见原文|二手|仅据.*解读|预印本", text):
        add("PASS", "来源层级", "已声明来源限制/预印本状态")
    else:
        add("PASS", "来源层级", "未声明（若基于全文可忽略）")

    # 报告
    order = {"FAIL": 0, "WARN": 1, "PASS": 2}
    results.sort(key=lambda r: order[r[0]])
    icon = {"PASS": "[PASS]", "WARN": "[WARN]", "FAIL": "[FAIL]"}
    print(f"\n《{path.stem}》 结构自检 · {nchar} 字 · {len(titles)} 节\n" + "-" * 52)
    for level, name, detail in results:
        print(f"{icon[level]} {name:<8} {detail}")
    fails = sum(1 for r in results if r[0] == "FAIL")
    warns = sum(1 for r in results if r[0] == "WARN")
    print("-" * 52)
    print(f"结论：FAIL {fails} · WARN {warns} · PASS {len(results) - fails - warns}")
    if fails:
        print("先修 FAIL 项，再逐条处理 WARN。")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
