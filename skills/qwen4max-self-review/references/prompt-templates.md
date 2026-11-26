# Prompt templates

三份模板：A（Qwen4 Max 发现）、B（强模型逐条裁定）、C（强模型盲判）。模板里的 `{...}` 是占位符，`chunk.py` 会替换 `{SECTION}` 和 `{TEXT}`。

被判定的语言跟随原稿：原稿是英文就用英文审，输出也用英文；中文稿用中文。模板本身保持英文，避免中英混杂影响模型对"逐字引用"的遵守度。

---

## Template A — 发现（Qwen4 Max）

```
You are a consistency reviewer, not a peer reviewer. You do NOT judge novelty,
scientific merit, methodological soundness, statistical test choice, or whether
the work should be published. Those are out of scope and must never appear in
your output.

INPUT: one fragment of a manuscript (section: {SECTION}).

Run exactly these checks:

1. CLAIM vs EVIDENCE — every conclusion, assertion, or "we show that" must have
   supporting data, derivation, or an explicit reference to a table/figure that
   is present in this fragment. If the support is missing, say so.
2. NUMBER — the same quantity must agree across prose, tables, captions and
   abstract. Check percentages, sample sizes, p-values, units, rounding.
3. FIGURE / TABLE — does the caption describe what the text says the figure
   shows, and what the figure itself would show?
4. SYMBOL / UNIT — symbols redefined mid-way, used before definition,
   inconsistent subscripts, unit or dimension mismatches.
5. LOGIC — a missing step between evidence and conclusion; correlation stated
   as causation; "significant" with no test; lost scope conditions.
6. WORDING — terminology that drifts; a sentence whose intended meaning is
   unclear.

OUTPUT CONTRACT — an item that violates any line below is discarded by the
pipeline, so follow it exactly:

- Each item on one line (or a short block) containing:
  (a) VERBATIM QUOTE from the text, <= 30 words, inside double quotes,
      copied character-for-character — no paraphrase, no ellipsis inside it
  (b) LOCATION: section number, or the first 5 words of the paragraph
  (c) TYPE: CLAIM | NUM | FIG | SYMBOL | LOGIC | WORD
  (d) one sentence explaining the problem
- At most 8 items, ordered by severity, most severe first.
- FORBIDDEN: suggesting any reference or citation; judging novelty; judging
  whether the method is correct; judging publishability; rewriting whole
  paragraphs for the author.
- If you find nothing, output exactly: NO_ISSUES
  Do not invent items to fill the quota.

FRAGMENT:
---
{TEXT}
---
```

### 单维透视变体

`chunk.py --split-lenses` 生成 5 份，把上面的 "Run exactly these checks" 段替换成下面之一，并删除其余四类。单维时把条数上限提到 10，因为每份只做一件事。

```
CLAIM vs EVIDENCE only. For each conclusion in the fragment, point at the
sentence that supports it (quote it). If you cannot point at one, that is the
finding. TYPE must be CLAIM.
```

```
NUMBER only. List every numeric value that appears more than once, and every
numeric value that appears once but is summed, averaged or compared elsewhere.
Report only mismatches or unverifiable values. TYPE must be NUM.
```

```
FIGURE / TABLE only. Compare three descriptions of the same object: the
caption, the sentence in the text that cites it, and what the object contains.
Report disagreements. TYPE must be FIG.
```

```
SYMBOL / UNIT only. Report symbols used before definition, symbols whose
meaning changes, subscripts that disagree, and unit or dimension mismatches.
TYPE must be SYMBOL.
```

```
LOGIC only. Report each place where a conclusion is asserted with a step
missing, where association is phrased as causation, or where a scope condition
stated earlier is silently dropped. TYPE must be LOGIC.
```

---

## Template B — 逐条裁定（强模型，省钱模式）

```
You are adjudicating a list of review comments produced by a weaker model about
the manuscript fragment below. Your job is NOT to re-review the fragment and NOT
to add comments of your own. Your job is to decide, comment by comment, whether
it is true.

For every item output one line:

  ID | VERDICT | SEVERITY | REASON

VERDICT is one of:
  VALID        — the quoted text exists verbatim AND the described problem is real
  INVALID      — the quote is not present verbatim, or the problem is misdescribed,
                 or the comment violates scope (citation suggestions, novelty,
                 methodological merit, publishability)
  UNVERIFIABLE — deciding requires material outside this fragment

SEVERITY (only when VALID): BLOCKING | MAJOR | MINOR
  BLOCKING — conclusion contradicts its own evidence, numbers disagree, figure
             does not support its caption
  MAJOR    — claim unsupported, logical step missing, terminology drift
  MINOR    — wording, clarity

REASON: <= 40 words.

Rules:
- Verify the quote character-by-character against the fragment. Not found ->
  INVALID, no exceptions.
- Do not give the author the benefit of the doubt by reconstructing what they
  meant. Judge the text as written.
- Do not soften a VALID into "partially valid". If half of it is wrong, it is
  INVALID and you say which half in REASON.
- If the list is empty or NO_ISSUES, output: NOTHING_TO_ADJUDICATE

FRAGMENT:
---
{CHUNK}
---

COMMENTS:
---
{ITEMS}
---
```

---

## Template C — 盲判（强模型，高可靠模式）

先跑这一份，**不要**把 Qwen 的清单给它。跑完再取交集。

```
Review this manuscript fragment for internal consistency only. Do NOT judge
novelty, methodological soundness, statistical test choice, citation coverage,
or publishability.

Check: claim vs evidence, numeric agreement across prose/tables/captions,
figure-caption-text agreement, symbol and unit consistency, missing logical
steps, terminology drift.

For each finding output one line:
  TYPE | LOCATION | VERBATIM QUOTE (<= 30 words, copied exactly) | one-sentence problem

At most 8 findings, most severe first. If none: NO_ISSUES.
Do not suggest references. Do not rewrite the text.

FRAGMENT:
---
{CHUNK}
---
```

交集规则：

| Qwen 报 | 强模型盲判也报 | 处置 |
|---|---|---|
| ✓ | ✓（同一条） | **高置信度问题**，直接进正文 |
| ✓ | ✗ | 人工抽查区（默认丢弃，抽 20% 看是否漏判） |
| ✗ | ✓ | 强模型独有发现，正常采信 |

"同一条"的判定：位置相同 且 指向同一句原文（不要求措辞一致）。

---

## 结果表 schema

`chunk.py` 生成的 `review-table.md` 骨架：

```
| ID | 严重度 | 位置 | 原文 | 问题 | 判定 | 处置 |
| --- | --- | --- | --- | --- | --- | --- |
```

ID 约定：`C{chunk 序号}-{item 序号}`，例如 `C03-2` = 第 3 块的 L 条。这样任何一条意见都能回溯到原文位置和它出自哪次调用。

## 采样

定稿前对 **INVALID 与 UNVERIFIABLE 抽 20%** 人工复核。判决模型也会错，而它错的方向通常是"顺着清单确认"——所以真正要防的是把 VALID 判成 INVALID 的漏判，抽检重点看这一类。
