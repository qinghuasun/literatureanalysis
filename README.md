# literature-paper-analysis

面向高校科研场景的文献深度解读技能（Claude/Agent Skills 规范）：把一篇论文 PDF 变成**忠实、可溯源、可直接发布的图文解读稿**（Markdown → HTML / Word / 公众号）。

## 能力

- **全流程管线**：PDF 全文提取 → 证据卡 → 文体选择 → 领域扫描 → 四拍写作 → 原文插图裁切 → 结构自检 → 忠实性审计 → 多格式发布。
- **六种文体模板**（assets/）：综述digest / 单篇深读 / 快卡片 / 方法审计 / 临床证据 / 单篇速览。
- **忠实性双检**（scripts/）：
  - `check_analysis.py`：结构自检（篇幅、图注、AI 味词、来源层级声明）；
  - `audit_claims.py`：数字溯源审计（正文数字 ↔ 核对表登记 ↔ 原文锚点三向核对，绝对化/因果化措辞拦截）。
- **专家级深读**（references/expert-depth.md）：写稿前领域扫描、六视角分析、数字深读、裁决句式。
- **原文插图裁切**（extract_figures.py）：按图注定位，300 dpi 含矢量图完整裁切，含页眉陷阱处理。

## 目录

```
SKILL.md                  # 技能入口：触发条件 + 7 步工作流
references/               # 文体模板、证据规则、忠实性审计、专家深读、图注规范
scripts/                  # pdf_to_text / extract_figures / check_analysis / audit_claims / build_preview
assets/                   # 六种文体的结构模板
```

## 依赖

Python 3.10+；`pymupdf`、`markdown`、`python-docx`。

## 实跑记录

已用本技能完成三篇全流程解读（AG-STDF / IEEE TBME、ECGomics / Health Data Science、Zappon 2026 / arXiv 心房数字孪生），均为"原文插图 + 双检 FAIL 0"交付。

## 使用

技能目录放入 agent 的 skills 根目录（如 `.user_skills/`）即可被自动发现；单脚本亦可独立调用：

```bash
python scripts/pdf_to_text.py paper.pdf out.txt
python scripts/extract_figures.py paper.pdf figures/ --figs 1,3 --dpi 300
python scripts/check_analysis.py 解读稿.md
python scripts/audit_claims.py 解读稿.md 核对表.md paper.pdf
python scripts/build_preview.py 解读稿.md
```
