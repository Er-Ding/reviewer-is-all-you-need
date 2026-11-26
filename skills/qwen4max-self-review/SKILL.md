---
name: qwen4max-self-review
description: "Self-review your OWN manuscript or idea memo with Qwen4 Max as a cheap, high-conviction finder, then adjudicate with a stronger model. Mechanical checks only: claim vs evidence, number/figure contradictions, symbol drift, logic gaps. Use for 审稿 / 自审 / 审自己的论文 / review my paper. Never for reviewing someone else's submission."
metadata:
  category: academic-writing
  tags: [peer-review, self-review, qwen4-max, manuscript, consistency, hallucination, adjudication]
  version: "1.0"
  last_updated: "2026-11-26"
argument-hint: "[manuscript.tex|.md|.pdf-text] [--out DIR]"
---

# Qwen4 Max 自审

用 Qwen4 Max（Intelligence 43，Conviction 百分位 #1）当**发现器**，用强模型当**判决器**，你当**签字人**。

## 适用 / 不适用

| 场景 | 用不用 | 原因 |
|---|---|---|
| 审**自己的**论文、基金本子、idea memo | ✅ 用 | 你的领域知识是它的错误过滤器，你在场 |
| 审**别人的**投稿（给期刊/会议写 review） | ❌ 不用 | 它的知识缺口会变成你替它背书的错误意见，而你不在对方的子领域里 |
| 判定新颖性、方法是否正确、该不该发表 | ❌ 不用 | 见下方 B 类 |

它的价值只在**覆盖率**，不在正确率。高 conviction + 低智能 = 自信地犯错，所以它必须被夹在"发现"和"判决"之间，不能直接对外输出。

## 角色分工

| 角色 | 谁 | 只做 |
|---|---|---|
| 发现 | Qwen4 Max | 出候选问题清单（可错，必须多） |
| 判决 | Neon xhigh / Opus 5.5 / Fable 5.2 | 逐条判 VALID / INVALID / UNVERIFIABLE |
| 签字 | 你 | 采信哪几条；抽查 20% 的 INVALID |

## 四条铁律（违反任一条，那条意见作废）

1. **零引用** —— 不许建议任何文献。43 分模型的知识可靠性会造出"漏引 Smith et al. 2023"这种查无此文的意见。
2. **强制定位** —— 每条必须含 `原文逐字引用（≤30 字）+ 章节/段落位置`。给不出即丢弃。这招能压掉大半幻觉，因为幻觉构造不出准确原文。
3. **禁 B 类判断** —— 不评新颖性、方法正确性、统计检验选择、文献覆盖、领域重要性、该不该发表。
4. **限条数** —— 每块最多 8 条，按严重度排序。它输出 token 是中位数的约 2 倍，不限长会得到一份又长又散的噪声报告。

## A 类 / B 类

**A 类（允许它做）**

- CLAIM↔EVIDENCE：结论在本文档内有无数据/推导支撑
- NUMBER：同一数字在摘要、正文、表、图注中是否一致；百分比、样本量、p 值、单位
- FIG/TABLE：图注、正文描述、图中内容三者是否一致
- SYMBOL/UNIT：符号中途换义、未定义先用、单位/量纲不一致
- LOGIC：缺一步推理、相关说成因果、"显著"却无检验、限定条件丢失
- WORDING：术语前后不一致、"这段话到底想说什么"

**B 类（禁止它做）**

- novelty / 与领域现状的比较
- 方法在专业上是否成立
- 统计检验选择是否正确
- 该不该发表、领域意义
- 任何文献建议

## 流程

```
Step 0 切块  →  Step 1 发现(Qwen4 Max)  →  Step 2 机械过滤  →  Step 3 判决(强模型)  →  Step 4 定稿
```

### Step 0 切块

一个 chunk = 一个可判定单元，**≤ 3000 字符**。切分边界优先取：章节标题、一段正文 + 它引用的图/表、一个 claim 及其支撑段落。

**不要把整篇丢进去。** 984k 上下文不代表它能同时追踪 20 个 claim——43 分模型在长输入上会退化成"总结"而不是"挑错"。

```bash
# 单文件
python3 scripts/chunk.py paper.tex --out ./review

# 分章节的 LaTeX 工程：按阅读顺序传多个文件
python3 scripts/chunk.py sections/00_abstract.tex sections/01_intro.tex \
                         sections/02_model.tex --out ./review
```

产出 `review/c01.md … cNN.md`（每个都是可直接粘贴的完整 prompt）、`review/manifest.txt`、`review/review-table.md`（结果表骨架）。太短的碎片会并入下一块，避免把"只有一句过渡"的片段送给评审模型。

### Step 1 发现（Qwen4 Max）

把每个 `cNN.md` 全文粘给 Qwen4 Max（effort 用默认 xhigh，不要降档）。模板见 [references/prompt-templates.md](references/prompt-templates.md) 的 **Template A**。

**进阶：单维透视。** 同时让它做 5 类检查，它每类都做得很浅。想要质量就 `--split-lenses`，生成 5 份单维 prompt，分别跑：每份只开一个检查维度，命中率明显更高，代价是 5 倍调用（但单价 $1.50/$4.50，仍很便宜）。

### Step 2 机械过滤

```bash
python3 scripts/filter.py review/raw/*.md --out review/filtered.md
```

规则：缺 `"…"` 引号 → 丢；缺位置标记（§ / 第N节 / 段落首句）→ 丢；出现 `et al.` / `should cite` / `reference` → 丢（违反铁律 1）。

### Step 3 判决（强模型）

两种模式，二选一：

- **逐条裁定**（省一半成本）：把原文 + 清单一起给强模型，要它判 VALID / INVALID / UNVERIFIABLE。**Template B**。
- **盲判交集**（更可靠，推荐）：先让强模型在**不看清单**的情况下独立审同一块原文，再与 Qwen 的清单取交集。交集 = 高置信度问题；只有 Qwen 报的 = 人工抽查区。

逐条裁定有个已知偏差：判决模型看到清单会**锚定**，倾向确认。盲判交集能消除它。

### Step 4 定稿

| ID | 严重度 | 位置 | 原文 | 问题 | 判定 | 处置 |
|---|---|---|---|---|---|---|
| C03-2 | BLOCKING | §4.2 ¶1 | "提升 12.4%" | 与表 3 的 12.1% 不符 | VALID | 改数字 |
| C03-4 | — | §4.2 | "⋯" | 建议补实验 | INVALID（B类） | 丢弃 |

严重度定义：

- **BLOCKING** —— 结论与自身证据矛盾、数字对不上、图不支持图注。必须改。
- **MAJOR** —— claim 缺支撑、逻辑跳跃、术语漂移。应改。
- **MINOR** —— 表述、清晰度。可选。
- **INVALID / UNVERIFIABLE** —— 不进正文，进附录；人工抽查 20%。

## 已知失败模式（照着防）

| 失败 | 表现 | 防法 |
|---|---|---|
| 编造文献 | "你漏引了 X (2023)" | 铁律 1 + filter 正则 |
| 假阳性技术意见 | 自信地指出一个不存在的方法错误 | 铁律 3 + 判决阶段 |
| 引文与原文不符 | 引号里的话原文没有 | 逐字比对，找不到即 INVALID |
| 过度啰嗦 | 一份报告 3000 字，有效 5 条 | 铁律 4 |
| 长输入退化 | 整篇给它，它开始总结而非挑错 | Step 0 切块 |
| 锚定确认 | 强模型顺着清单说"都成立" | 盲判交集 |

## 交付物

最终只交两样：**BLOCKING/MAJOR 的问题表** + **一节"已核查为无效的意见"**（写明为什么无效）。后者不是凑数——它记录了哪些看起来像问题其实是误报，避免你下次重犯同样的怀疑，也避免合作者重复提。

## 相关

- 写论文 / 改叙事：[ml-paper-writing](../ml-paper-writing/SKILL.md)、[academic-writing-cs](../academic-writing-cs/SKILL.md)
- LaTeX 编译与格式问题：[latex-paper-en](../latex-paper-en/SKILL.md)
