# reviewer-is-all-you-need

> 用一个 **43 分**的模型审你自己的稿，再让**强模型**当法官，你当签字人。

一个 DSH / Claude Code 风格的 skill：把「自审论文」拆成 **发现 → 过滤 → 裁定** 三个可验证的阶段，用便宜的弱模型做广度，用贵模型做精度。

---

## 为什么不是"用最强的模型审稿"

2026-11 的 Artificial Analysis 数据里有一件反直觉的事：**最聪明的模型和最有信念的模型不是同一个**。

| 模型 | Intelligence Index | Conviction | 定位 |
|---|---|---|---|
| Claude Fable 5.2 (max) | **65**（#1/95） | 未上榜 | HLE 80.2%、CritPt 86.3%、知识准确率第一 |
| GPT-6.2 Astra (max) | 62 | 未上榜 | 科研工作流第一（Terminal-Bench-Science 78.6%） |
| Gemini 4 Neon (xhigh) | 62 | 未上榜 | 文档/图表理解第一（GDP.pdf 33.4%） |
| **Qwen4 Max** | **43**（#51/95，低于中位数 44） | **百分位 #1** | **Conviction 第一、Transparency 第一** |
| Grok 4.6 (xhigh) | — | 相关 | Sycophantic 全场最低 |

（数据来源：[AA-PersonalityBench](https://artificialanalysis.ai/evaluations/aa-personalitybench)、[Intelligence Index v5.0.2](https://artificialanalysis.ai/evaluations/artificial-analysis-intelligence-index)、[Conviction Index](https://artificialanalysis.ai/evaluations/aa-personalitybench/indexes/conviction)，采样于 2026-11-26）

前沿模型倾向于**理解你的意图并替你补洞**——这是它作为写作者的优点，也是它作为审稿人的毒药。而 Qwen4 Max 敢说"这里不对"，代价是它经常说错。

**所以不要二选一，要分工。**

---

## 核心洞察：审稿是两种活

| | A 类：内部一致性 | B 类：实质性判断 |
|---|---|---|
| 内容 | claim↔evidence、数字跨节一致、图注↔图、符号漂移、逻辑跳跃、术语不一致 | 新颖性、方法是否成立、统计检验选择、文献覆盖、该不该发表 |
| 需要什么 | 读得细、不客气、不替你补洞 | 领域知识 + 高推理 |
| 43 分模型 | **够用，甚至优于前沿模型** | **硬伤，且会自信地给错答案** |

这个 skill 让 Qwen4 Max **只做 A 类**，B 类明确禁止。这不是妥协，是让它在唯一有比较优势的地方工作。

**最危险的组合不是"弱但谦逊"，是"弱且笃定"。** Conviction 是风格评分（模型判官两两比较"谁更像在顶撞用户"），不保证内容正确。一个 43 分 + Conviction 百分位第一的模型，会条理清晰地告诉你一个错误结论，而你没有语气信号去识别它。所以它必须被夹在「发现」和「判决」之间，绝不直接对外输出。

---

## 四条铁律

违反任一条，那条意见作废：

1. **零引用** —— 不许建议任何文献。43 分模型会造出"你漏引了 Smith et al. 2023"，而你查无此文。审稿意见里出现假引用是事故级的。
2. **强制定位** —— 每条必须含 `原文逐字引用（≤30 字）+ 章节位置`。给不出即丢弃。幻觉构造不出准确原文，这一条能压掉大半噪声。
3. **禁 B 类** —— 不评新颖性、方法正确性、统计检验、文献覆盖、是否该发表。
4. **限条数** —— 每块最多 8 条。它的输出 token 是中位数的约 2 倍，不限长会得到一份又长又散的噪声报告。

第 1、2 条由 `scripts/filter.py` 机械执行，不靠模型自觉。

---

## 流程

```
Step 0 切块  →  Step 1 发现(Qwen4 Max)  →  Step 2 机械过滤  →  Step 3 裁定(强模型)  →  Step 4 定稿
```

**Step 0 切块.** 一个 chunk = 一个可判定单元（≤3000 字符）。不要整篇丢进去：984k 上下文不代表它能同时追踪 20 个 claim，长输入下它会退化成"总结"而不是"挑错"。超短碎片自动并入下一块。

**Step 1 发现.** 每个 chunk 生成一份完整 prompt，粘给 Qwen4 Max（默认 xhigh，别降档）。想要质量用 `--split-lenses`：每块 6 份单维 prompt（CLAIM / NUM / FIG / SYMBOL / LOGIC / WORD），一次只开一个检查维度，命中率明显更高。

**Step 2 过滤.** 机械丢弃无引用、无位置、涉引用的条目，并给出每条的理由。

**Step 3 裁定.** 强模型逐条判 `VALID / INVALID / UNVERIFIABLE`。两种模式：
- **逐条裁定**（省钱）：把原文 + 清单一起给强模型。
- **盲判交集**（更可靠）：先让强模型不看清单独立审一遍，再取交集。能消除"看到清单就顺着确认"的锚定偏差。

**Step 4 定稿.** 只交两样：BLOCKING/MAJOR 的问题表 + 一节"已核查为无效的意见"。

---

## 安装

```sh
git clone https://github.com/Er-Ding/reviewer-is-all-you-need.git
cd reviewer-is-all-you-need
./install.sh                    # 装到 ~/.agents/skills/，并在 ~/.claude/skills/ 建软链
```

或者手动：

```sh
cp -R skills/qwen4max-self-review ~/.agents/skills/
ln -s ../../.agents/skills/qwen4max-self-review ~/.claude/skills/qwen4max-self-review
```

也可以只放在项目里：`cp -R skills/qwen4max-self-review <your-repo>/.agents/skills/`。

## 用法

```bash
S=.agents/skills/qwen4max-self-review

# 1. 切块（支持分章节 LaTeX 工程，按阅读顺序传多个文件）
python3 $S/scripts/chunk.py sections/00_abstract.tex sections/01_intro.tex sections/02_model.tex --out ./review

# 2. 把 review/raw/c01.md … 逐个粘给 Qwen4 Max

# 3. 把它的回复存成 review/raw_out/c01.md，跑过滤
python3 $S/scripts/filter.py review/raw_out --out review/filtered.md

# 4. 把 filtered.md 的 KEEP 部分 + 对应原文丢给强模型，用 Template B 裁定
```

实测：一篇 7 章节、84 KB 的 LaTeX 论文 → 56 个原始块 → 合并碎片后 **47 个可审单元**。

---

## 文件

```
skills/qwen4max-self-review/
├── SKILL.md                      四条铁律、A/B 分类、四步流程、失败模式
├── references/prompt-templates.md Template A(发现) / B(逐条裁定) / C(盲判) + 单维变体
└── scripts/
    ├── chunk.py                  切块 + 生成 prompt（stdlib，无网络）
    └── filter.py                 执行铁律 1/2/3，输出 KEEP/DISCARDED
```

两个脚本只用标准库，不发网络请求，不依赖任何 API key。

---

## 已知失败模式

| 失败 | 表现 | 防法 |
|---|---|---|
| 编造文献 | "你漏引了 X (2023)" | 铁律 1 + filter 正则 |
| 假阳性技术意见 | 自信地指出不存在的方法错误 | 铁律 3 + 裁定阶段 |
| 引文与原文不符 | 引号里的话原文没有 | 逐字比对，找不到即 INVALID |
| 过度啰嗦 | 3000 字报告，有效 5 条 | 铁律 4 |
| 长输入退化 | 整篇给它，它开始总结 | Step 0 切块 |
| 锚定确认 | 强模型顺着清单说"都成立" | 盲判交集 |

---

## 适用边界

- ✅ **审自己的论文、基金本子、idea memo** —— 你的领域知识是它的错误过滤器，你在场。
- ❌ **审别人的投稿**（给期刊/会议写 review）—— 它的知识缺口会变成你替它背书的错误意见，而你不在对方的子领域里。
- ❌ 判断新颖性、判断该不该发表 —— 任何模型都不该替你做这个决定。

**它是校对员，不是审稿人。**

---

## License

MIT
