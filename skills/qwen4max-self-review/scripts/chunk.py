#!/usr/bin/env python3
"""Split a manuscript into reviewable chunks and emit ready-to-paste Qwen4 Max prompts.

Stdlib only. No network calls: this script only prepares prompts.

Usage:
    python3 chunk.py paper.tex --out ./review
    python3 chunk.py paper.md  --out ./review --size 2500 --split-lenses
    python3 chunk.py notes.txt --out ./review --title "Grant proposal"

Outputs:
    <out>/raw/c01.md ... cNN.md     one complete prompt per chunk
    <out>/manifest.txt              chunk index (id, section, chars)
    <out>/review-table.md           empty result table with the agreed schema
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------- templates

TEMPLATE_A = """You are a consistency reviewer, not a peer reviewer. You do NOT judge novelty,
scientific merit, methodological soundness, statistical test choice, or whether
the work should be published. Those are out of scope and must never appear in
your output.

INPUT: one fragment of a manuscript (section: {SECTION}).

Run exactly these checks:

1. CLAIM vs EVIDENCE - every conclusion, assertion, or "we show that" must have
   supporting data, derivation, or an explicit reference to a table/figure that
   is present in this fragment. If the support is missing, say so.
2. NUMBER - the same quantity must agree across prose, tables, captions and
   abstract. Check percentages, sample sizes, p-values, units, rounding.
3. FIGURE / TABLE - does the caption describe what the text says the figure
   shows, and what the figure itself would show?
4. SYMBOL / UNIT - symbols redefined mid-way, used before definition,
   inconsistent subscripts, unit or dimension mismatches.
5. LOGIC - a missing step between evidence and conclusion; correlation stated
   as causation; "significant" with no test; lost scope conditions.
6. WORDING - terminology that drifts; a sentence whose intended meaning is
   unclear.

OUTPUT CONTRACT - an item that violates any line below is discarded by the
pipeline, so follow it exactly:

- Each item on one line (or a short block) containing:
  (a) VERBATIM QUOTE from the text, <= 30 words, inside double quotes,
      copied character-for-character - no paraphrase, no ellipsis inside it
  (b) LOCATION: section number, or the first 5 words of the paragraph
  (c) TYPE: CLAIM | NUM | FIG | SYMBOL | LOGIC | WORD
  (d) one sentence explaining the problem
- At most {MAX_ITEMS} items, ordered by severity, most severe first.
- FORBIDDEN: suggesting any reference or citation; judging novelty; judging
  whether the method is correct; judging publishability; rewriting whole
  paragraphs for the author.
- If you find nothing, output exactly: NO_ISSUES
  Do not invent items to fill the quota.

FRAGMENT:
---
{TEXT}
---
"""

LENSES = {
    "CLAIM": """CLAIM vs EVIDENCE only. For each conclusion in the fragment, point at the
sentence that supports it (quote it). If you cannot point at one, that is the
finding. TYPE must be CLAIM.""",
    "NUM": """NUMBER only. List every numeric value that appears more than once, and every
numeric value that appears once but is summed, averaged or compared elsewhere.
Report only mismatches or unverifiable values. TYPE must be NUM.""",
    "FIG": """FIGURE / TABLE only. Compare three descriptions of the same object: the
caption, the sentence in the text that cites it, and what the object contains.
Report disagreements. TYPE must be FIG.""",
    "SYMBOL": """SYMBOL / UNIT only. Report symbols used before definition, symbols whose
meaning changes, subscripts that disagree, and unit or dimension mismatches.
TYPE must be SYMBOL.""",
    "LOGIC": """LOGIC only. Report each place where a conclusion is asserted with a step
missing, where association is phrased as causation, or where a scope condition
stated earlier is silently dropped. TYPE must be LOGIC.""",
    "WORD": """WORDING only. Report terminology that drifts between sections, one term used
for two different things, a sentence whose intended meaning is unclear, or a
qualifier that is stated once and then dropped. TYPE must be WORD.""",
}

LENS_ITEM_CAP = 10

HEADING_MD = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
HEADING_TEX = re.compile(
    r"^\\(chapter|section|subsection|subsubsection|paragraph)\*?\{([^}]*)\}"
)
TEX_LEVEL = {
    "chapter": 1,
    "section": 2,
    "subsection": 3,
    "subsubsection": 4,
    "paragraph": 5,
}
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z$\\\"'(])")


# ---------------------------------------------------------------- parsing


def strip_tex_comments(text: str) -> str:
    out = []
    for line in text.splitlines():
        idx = -1
        for i, ch in enumerate(line):
            if ch == "%" and (i == 0 or line[i - 1] != "\\"):
                idx = i
                break
        out.append(line if idx < 0 else line[:idx])
    return "\n".join(out)


def split_blocks(text: str):
    """Yield (level, heading, body) blocks, where heading may be None."""
    for raw in re.split(r"\n\s*\n", text):
        block = raw.strip("\n")
        if not block.strip():
            continue
        first = block.strip().splitlines()[0].strip()
        m = HEADING_MD.match(first)
        if m:
            yield len(m.group(1)), m.group(2), ""
            rest = "\n".join(block.splitlines()[1:]).strip()
            if rest:
                yield None, None, rest
            continue
        m = HEADING_TEX.match(first)
        if m:
            yield TEX_LEVEL[m.group(1)], m.group(2).strip(), ""
            rest = "\n".join(block.splitlines()[1:]).strip()
            if rest:
                yield None, None, rest
            continue
        yield None, None, block.strip()


class Chunker:
    def __init__(self, size: int):
        self.size = size
        self.stack: list[tuple[int, str]] = []
        self.chunks: list[dict] = []
        self._buf: list[str] = []
        self._len = 0
        self._section = ""
        self._source = ""

    # -- helpers
    def _label(self) -> str:
        if not self.stack:
            return "(untitled)"
        return " > ".join(t for _, t in self.stack)

    def _flush(self) -> None:
        if not self._buf:
            return
        body = "\n\n".join(self._buf).strip()
        if body:
            self.chunks.append(
                {
                    "source": self._source,
                    "section": self._section or self._label(),
                    "text": body,
                }
            )
        self._buf = []
        self._len = 0

    def _push(self, body: str) -> None:
        if self._len and self._len + len(body) + 2 > self.size:
            self._flush()
        self._buf.append(body)
        self._len += len(body) + 2

    def begin_source(self, name: str) -> None:
        self._flush()
        self.stack = []
        self._section = ""
        self._source = name

    def add(self, level, heading, body) -> None:
        if heading is not None:
            self._flush()
            while self.stack and self.stack[-1][0] >= level:
                self.stack.pop()
            self.stack.append((level, heading))
            self._section = self._label()
            return
        if len(body) > self.size:
            # oversized block: split on sentences, flush at size
            parts, cur = [], ""
            for sent in SENTENCE_SPLIT.split(body):
                if cur and len(cur) + len(sent) + 1 > self.size:
                    parts.append(cur)
                    cur = sent
                else:
                    cur = f"{cur} {sent}".strip() if cur else sent
            if cur:
                parts.append(cur)
            for part in parts:
                self._push(part)
            return
        self._push(body)


# ---------------------------------------------------------------- output


def prompt_for(section: str, text: str, lens: str | None) -> str:
    if lens is None:
        return TEMPLATE_A.replace("{SECTION}", section).replace("{TEXT}", text).replace(
            "{MAX_ITEMS}", "8"
        )
    return (
        "You are a consistency reviewer, not a peer reviewer. You do NOT judge "
        "novelty, scientific merit, methodological soundness, statistical test "
        "choice, or publishability.\n\n"
        f"INPUT: one fragment of a manuscript (section: {section}).\n\n"
        f"{LENSES[lens]}\n\n"
        "OUTPUT CONTRACT - an item that violates any line below is discarded:\n"
        "- Each item contains: (a) VERBATIM QUOTE <= 30 words inside double "
        "quotes, copied character-for-character; (b) LOCATION: section number "
        "or first 5 words of the paragraph; (c) TYPE; (d) one sentence.\n"
        f"- At most {LENS_ITEM_CAP} items, most severe first.\n"
        "- FORBIDDEN: suggesting references; judging novelty or method; "
        "judging publishability.\n"
        "- If you find nothing, output exactly: NO_ISSUES\n\n"
        f"FRAGMENT:\n---\n{text}\n---\n"
    )


TABLE_HEADER = """# Review results

| ID | 严重度 | 位置 | 原文 | 问题 | 判定 | 处置 |
| --- | --- | --- | --- | --- | --- | --- |
"""


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sources", nargs="+", help="manuscript files (.tex .md .txt), in reading order")
    ap.add_argument("--out", default="review", help="output directory (default: review)")
    ap.add_argument("--size", type=int, default=3000, help="max chars per chunk (default 3000)")
    ap.add_argument("--split-lenses", action="store_true", help="emit 5 single-lens prompts per chunk")
    ap.add_argument("--title", default="", help="document title recorded in the manifest")
    args = ap.parse_args(argv)

    srcs = [Path(x) for x in args.sources]
    missing = [str(p) for p in srcs if not p.is_file()]
    if missing:
        print(f"error: not found: {', '.join(missing)}", file=sys.stderr)
        return 2

    chunker = Chunker(max(500, args.size))
    for src in srcs:
        text = src.read_text(encoding="utf-8", errors="replace")
        if src.suffix.lower() == ".tex":
            text = strip_tex_comments(text)
        chunker.begin_source(src.name)
        for level, heading, body in split_blocks(text):
            chunker.add(level, heading, body)
    chunker._flush()

    if not chunker.chunks:
        print("error: no text extracted", file=sys.stderr)
        return 3

    # merge stub chunks (a heading followed by a line or two) into the next chunk,
    # so the reviewer never sees a fragment too small to contain a checkable claim
    min_chars = max(200, args.size // 6)
    merged: list[dict] = []
    for c in chunker.chunks:
        if merged and len(merged[-1]["text"]) < min_chars and c["source"] == merged[-1]["source"]:
            nxt = dict(c)
            nxt["text"] = merged[-1]["text"] + "\n\n" + nxt["text"]
            merged.pop()
            merged.append(nxt)
        else:
            merged.append(dict(c))
    chunker.chunks = merged

    raw = Path(args.out) / "raw"
    raw.mkdir(parents=True, exist_ok=True)

    manifest = [
        f"sources: {', '.join(p.name for p in srcs)}",
        f"title: {args.title or srcs[0].stem}",
        f"chunks: {len(chunker.chunks)}",
        f"mode: {'split-lenses' if args.split_lenses else 'combined'}",
        "",
        "id\tsource\tsection\tchars\tfiles",
    ]
    for i, chunk in enumerate(chunker.chunks, 1):
        cid = f"c{i:02d}"
        files = []
        if args.split_lenses:
            for lens in LENSES:
                p = raw / f"{cid}.{lens}.md"
                p.write_text(prompt_for(chunk["section"], chunk["text"], lens), encoding="utf-8")
                files.append(p.name)
        else:
            p = raw / f"{cid}.md"
            p.write_text(prompt_for(chunk["section"], chunk["text"], None), encoding="utf-8")
            files.append(p.name)
        manifest.append(
            f"{cid}\t{chunk['source']}\t{chunk['section']}\t{len(chunk['text'])}\t{','.join(files)}"
        )

    (Path(args.out) / "manifest.txt").write_text("\n".join(manifest) + "\n", encoding="utf-8")
    (Path(args.out) / "review-table.md").write_text(TABLE_HEADER, encoding="utf-8")

    print(f"{len(chunker.chunks)} chunks -> {raw}/")
    for line in manifest[6:]:
        print("  " + line.replace("\t", "  "))
    print(f"\nmanifest: {Path(args.out) / 'manifest.txt'}")
    print(f"table:    {Path(args.out) / 'review-table.md'}")
    if args.split_lenses:
        print("\nnote: 6 prompts per chunk (5 checks + WORD). Review each separately.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
