# Slate - A legal Petition Analyser

## What This System Does

This tool is aimed at working on legal petitions - specifically, Supreme Court and High Court petitions. It analyses every legal argument made in the petition, and produces a graded report. Each argument gets one of three grades:

| Grade | Meaning |
|-------|---------|
| 🟢 **Green** | Point of law is accurate. Case law cited appears genuine and supports the stated proposition. No contrary precedent found. |
| 🟡 **Yellow** | No strong backing found, law is unsettled, claim is plausible but unverified, or search results were inconclusive. |
| 🔴 **Red** | Point of law is incorrect, cited case contradicts the petition's claim, precedent is contrary to the argument, or citation may be fabricated. |

---
## Setup

For setup instructions, check the [setup documentation](SETUP.md).

---
## Architecture Overview

```
PDF File
   │
   ▼
┌─────────────────────────────────────────────────────────┐
│                     LangGraph Workflow                   │
│                                                         │
│  [pdf_parser] → [chunking_agent] → ┌─[analyze_unit]─┐  │
│                                    ├─[analyze_unit]─┤  │
│                                    ├─[analyze_unit]─┤  │
│                                    └─[analyze_unit]─┘  │
│                                           │             │
│                                     [report_agent]      │
└─────────────────────────────────────────────────────────┘
                                           │
                                    Analysis Report
                              (terminal + .analysis.md file)
```

### The Five Nodes

#### 1. `pdf_parser` (no LLM)
**File:** `workflow.py` → `pdf_parser_node()`
**Tool used:** `tools/pdf_parser.py` → `pdfplumber`

Extracts raw text from the PDF page by page. No intelligence here — just reading. Only works on digitally-typed PDFs (not scanned images).

---

#### 2. `chunking_agent` (LLM: `CHUNKING_MODEL`)
**File:** `agents/chunking_agent.py`
**Prompt:** `prompts/chunking_agent.md`

Does two things in one LLM call:
- **Strips metadata**: removes case number, party names, counsel names, court header, page numbers, table of contents.
- **Segments**: divides the cleaned text into "Logical Units" — self-contained blocks of legal argument. Quoted passages are always kept with the argument that introduces them. Falls back to paragraph-level splitting if the LLM produces invalid output.

---

#### 3. `analyze_unit` (LLM: `RESEARCH_MODEL` + `JUDGING_MODEL` + Web search)
**File:** `agents/analyze_unit.py`
**Prompts:** `prompts/extraction.md`, `prompts/judgment.md`

This is the core analytical node. It runs **in parallel** for every logical unit. Each run does:

**Step A — Extraction** (`RESEARCH_MODEL`)
Identifies the legal claims being made, any case citations, and generates up to 3 targeted search queries.

**Step B — Web search Search**
Runs the generated queries against Indian legal databases (Indian Kanoon, LiveLaw, Bar & Bench, SCC Online). Retrieves snippets and source URLs. Up to 3 queries × 5 results = up to 15 sources per unit.

**Step C — Judgment** (`JUDGING_MODEL`)
Given the unit text + all search results, applies the Red/Yellow/Green rubric and writes a rationale.

---

#### 4. `report_agent` (LLM: `REPORT_MODEL`)
**File:** `agents/report_agent.py`
**Prompt:** `prompts/report_agent.md`

Runs once after all analysis is complete. Computes statistics (count per grade, reliability score), asks the LLM for an executive summary paragraph, then assembles and saves the full Markdown report.

---

## Configuration Guide

All configuration lives in two files: `.env` and `config.py`.

### Changing LLM Models

**Quickest way:** edit `.env`:
```
JUDGING_MODEL=gpt-4o
```

**Available OpenAI models:**
| Model | Speed | Cost | Best for |
|-------|-------|------|----------|
| `gpt-4o-mini` | Fast | Low | Chunking, extraction, report formatting |
| `gpt-4o` | Medium | Medium | Judging (recommended upgrade) |
| `gpt-4-turbo` | Medium | High | Alternative to gpt-4o |

**Using Claude (Anthropic) models:**
1. `pip install langchain-anthropic`
2. Add `ANTHROPIC_API_KEY=your_key` to `.env`
3. Uncomment the Anthropic section in `config.py`
4. Set `JUDGING_MODEL=claude-sonnet-4-6`

## Understanding the Report Output

The report is saved as `[petition-name].analysis.md` in the same folder as the input PDF.

**Reliability Score formula:**
```
Score = (Green × 1.0 + Yellow × 0.5 + Red × 0.0) / Total × 10
```
A petition where every argument is Green scores 10/10. A petition where every argument is Red scores 0/10. Yellow contributes half a point.

**Important caveats:**
- A **Yellow** does not mean the argument is wrong — it means our tool could not find enough to confirm or deny it. The absence of Tavily results is not evidence of incorrectness.
- A **Red** requires positive contrary evidence found during search. The tool is designed to err toward Yellow rather than Red.
- This tool is **not a substitute for legal research** by a qualified professional.

---

## Known Limitations (MVP)

1. **No Citation Verification:** We do not currently verify whether cited cases exist in the AWS SC/HC judgment databases. This is the next major feature — see `docs/NEXT_PHASE.md`.
2. **Scanned PDFs not supported:** Only digitally-typed PDFs with selectable text work. OCR support is planned.
3. **English only:** The tool is not tested on petitions with substantial non-English language content.
5. **GPT-4o-mini reasoning limits:** The default model is fast but shallow. Upgrading `JUDGING_MODEL=gpt-4o` significantly improves Red/Yellow/Green accuracy.