#!/usr/bin/env python3
"""忠实性审计：抓夸大、无出处数字、高风险措辞、缺核对表。

用法：
    python audit_claims.py <稿件.md> [--source 原文.txt] [--anchors 5]

--source  可选。原文纯文本（PDF 转出的 txt/md）。给出后逐个核对稿件数字是否在原文出现。
--anchors 报告里列出前 N 处无锚点数字，默认 8。

退出码：有 FAIL 返回 1。FAIL 包括：缺核对表；原文里找不到的数字（给了 source 时）。
"""

import re
import sys
from pathlib import Path

ABS_WORDS = ["首次", "首个", "唯一", "完全", "必然", "所有患者", "彻底", "从未", "零误差", "百分之百"]
CAUSAL_WORDS = ["导致", "引起", "造成", "使得", "证明了", "证实了", "这意味着", "说明该"]
CLINICAL_WORDS = ["临床可用", "可直接用于", "替代", "确诊", "筛查标准", "常规使用", "投入临床"]

ANCHOR_RE = re.compile(r"(p\.\s*\d+|pp\.\s*\d+|Fig\.?\s*\d|Figure\s*\d|Table\s*[IVX0-9]+|原文|表\s*[IVX0-9\d]|图\s*\d|页\s*\d|DOI)")
NUM_RE = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[–\-~至]\s*(\d+(?:\.\d+)?)")


def norm_num(s):
    return s.replace(",", "").strip()


def is_interesting(tok, line):
    """只审计有信息量的数字，避免把年份、节号当数据。"""
    t = tok.replace(",", "")
    if re.fullmatch(r"(19|20)\d{2}", t):
        return False
    if re.search(r"\d+\s*(导联|通道|维|个导联|帧/秒|秒|mSv)", line) and re.search(r"(?<!\d)" + re.escape(t) + r"\s*(导联|通道|维)", line):
        return False
    if "." in t:
        return True
    digits = t.lstrip("0")
    if len(digits) >= 3:
        return True
    if "%" in line and t in line:
        return True
    return False


def exempt_near(line, word, window=16):
    """否定语境不算夸大：不能替代、尚未证实、并不唯一。"""
    for m in re.finditer(re.escape(word), line):
        s = max(0, m.start() - window)
        e = min(len(line), m.end() + window)
        ctx = line[s:e]
        if re.search(r"不能|无法|尚未|并不意味着|不应|不足|不够|并非|不是", ctx):
            return True
    return False


def main():
    args = sys.argv[1:]
    if not args:
        print("usage: python audit_claims.py <稿件.md> [--source 原文.txt]")
        return 2
    draft_path = Path(args[0])
    source_path = None
    if "--source" in args:
        source_path = Path(args[args.index("--source") + 1])
    if not draft_path.exists():
        print(f"稿件不存在: {draft_path}")
        return 2

    text = draft_path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()

    source_numbers = set()
    source_raw = ""
    if source_path and source_path.exists():
        source_raw = source_path.read_text(encoding="utf-8", errors="ignore")
        for m in NUM_RE.finditer(source_raw.replace(" ", "")):
            n = norm_num(m.group())
            source_numbers.add(n)
            if "." in n:
                source_numbers.add(n.rstrip("0").rstrip("."))

    findings = []
    num_rows = []
    for i, line in enumerate(lines, 1):
        if line.startswith("#"):
            continue
        for m in NUM_RE.finditer(line):
            tok = m.group()
            if not is_interesting(tok, line):
                continue
            n = norm_num(tok)
            in_table = line.strip().startswith("|")
            anchored = in_table or bool(ANCHOR_RE.search(line))
            in_source = None
            if source_numbers:
                in_source = n in source_numbers or n.rstrip("0").rstrip(".") in source_numbers
            num_rows.append((i, n, anchored, in_source, line.strip()[:70]))

    # 1 核对表
    audit_table = draft_path.with_name(draft_path.stem + "_核对表.md")
    if audit_table.exists():
        findings.append(("PASS", "核对表", f"存在：{audit_table.name}"))
    else:
        findings.append(("FAIL", "核对表", f"缺少 {audit_table.name}，核对未做就不能交付"))

    # 2 数字溯源（核对表登记过的数字视为已人工核对，例如位图表格、图内数值）
    #    但登记行必须带出处标记（p./Fig./Table/图/表），否则不算核对
    table_numbers = set()
    table_unanchored = set()
    if audit_table.exists():
        for tline in audit_table.read_text(encoding="utf-8", errors="ignore").splitlines():
            has_anchor = bool(ANCHOR_RE.search(tline))
            for m in NUM_RE.finditer(tline):
                n = norm_num(m.group())
                (table_numbers if has_anchor else table_unanchored).add(n)
    table_unanchored -= table_numbers
    missing = []
    registered = []
    for r in num_rows:
        if r[3] is False:
            if r[1] in table_numbers or r[1].rstrip("0").rstrip(".") in table_numbers:
                registered.append(r)
            else:
                missing.append(r)
    if source_numbers:
        if missing:
            findings.append(("FAIL", "数字溯源", f"{len(missing)} 处数字在原文未找到，逐条核对"))
        else:
            detail = f"{len(num_rows)} 处数字均可在原文找到"
            if registered:
                detail += f"；{len(registered)} 处仅见于核对表（已人工登记，多为图内数值）"
            findings.append(("PASS", "数字溯源", detail))
    else:
        findings.append(("WARN", "数字溯源", "未提供原文文本，未做数字交叉核对"))

    if table_unanchored:
        findings.append(("WARN", "核对表出处", f"{len(table_unanchored)} 行登记了数字但没有 p./Fig./Table 出处"))

    # 3 锚点（行内锚点是选配；核对表必须覆盖全部数字）
    unanchored = [r for r in num_rows if not r[2]]
    if unanchored:
        findings.append(("INFO", "行内锚点", f"{len(unanchored)} 处数字未带 p./Fig./Table，须由核对表覆盖"))
    else:
        findings.append(("PASS", "行内锚点", "所有数字行均带锚点"))

    # 4 高危措辞
    for words, name, level in (
        (ABS_WORDS, "绝对化措辞", "WARN"),
        (CAUSAL_WORDS, "因果化措辞", "WARN"),
        (CLINICAL_WORDS, "临床效用措辞", "WARN"),
    ):
        hits = []
        for i, line in enumerate(lines, 1):
            if line.startswith("#"):
                continue
            for w in words:
                if w in line and not exempt_near(line, w):
                    hits.append(f"L{i} {w}")
        if hits:
            findings.append((level, name, "、".join(hits[:6]) + ("…" if len(hits) > 6 else "")))
        else:
            findings.append(("PASS", name, "未命中"))

    # 5 区间压缩粗查
    ranges = RANGE_RE.findall(text)
    if ranges:
        findings.append(("PASS", "区间", f"含 {len(ranges)} 处区间，确认未取端点（如 5–10 mSv 不得写成约 5）"))

    # 报告
    order = {"FAIL": 0, "WARN": 1, "INFO": 2, "PASS": 3}
    findings.sort(key=lambda f: order[f[0]])
    icon = {"PASS": "[PASS]", "WARN": "[WARN]", "FAIL": "[FAIL]", "INFO": "[INFO]"}
    print(f"\n《{draft_path.stem}》 忠实性审计")
    print("-" * 56)
    for level, name, detail in findings:
        print(f"{icon[level]} {name:<8} {detail}")

    if unanchored:
        print("-" * 56)
        print("无锚点数字（前若干条，逐条补 p./Fig./Table 或删除）：")
        for i, n, _, _, ctx in unanchored[:8]:
            print(f"  L{i:<4} {n:<10} {ctx}")

    if missing:
        print("-" * 56)
        print("原文未找到的数字（可能是笔误、换算或原文确无）：")
        for i, n, _, _, ctx in missing[:12]:
            print(f"  L{i:<4} {n:<10} {ctx}")

    fails = sum(1 for f in findings if f[0] == "FAIL")
    warns = sum(1 for f in findings if f[0] == "WARN")
    print("-" * 56)
    print(f"结论：FAIL {fails} · WARN {warns} · 数字 {len(num_rows)} 处")
    if fails:
        print("先补核对表、修数字，再谈交付。")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
