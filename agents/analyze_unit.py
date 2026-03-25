"""
agents/analyze_unit.py — Analyze Unit Node (Research + Judgment)
=================================================================

This is the core analytical node. It runs ONCE PER LOGICAL UNIT, in
parallel with all other units, via LangGraph's Send() fan-out mechanism.

Internally it performs two sequential LLM operations:

  STEP 1 — EXTRACTION (research LLM)
    Reads the unit text and extracts:
      - The legal claims/propositions being made
      - Any case citations or statute references
      - Up to 3 focused search queries to verify the claims

  STEP 2 — TAVILY SEARCH
    Runs the generated queries against Indian legal databases.
    This is a direct API call, not an LLM call.

  STEP 3 — JUDGMENT (judging LLM)
    Given the unit content + the search results, assigns:
      - A grade: RED / YELLOW / GREEN
      - A rationale explaining the grade
      - A one-line summary of the argument

The two LLM roles ("research" and "judging") can use different models.
Upgrade JUDGING_MODEL in .env for better Red/Yellow/Green accuracy.

OUTPUT: appends one ResearchResult and one JudgmentResult to the global
        state lists via LangGraph's operator.add reducers.
"""

from pathlib import Path
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from config import get_llm
from state import JudgmentResult, ResearchResult
from tools.web_search import web_search


# ── Pydantic models for structured LLM outputs ───────────────────────────────

class _ExtractionOutput(BaseModel):
    """Output of Step 1: what claims and queries did we find?"""
    legal_claims: list[str] = Field(
        description="Legal propositions or points of law stated in the unit"
    )
    citations_found: list[str] = Field(
        description="Case names and statute references cited"
    )
    search_queries: list[str] = Field(
        description="Up to 3 search queries to verify the claims"
    )


class _JudgmentOutput(BaseModel):
    """Output of Step 3: what is the grade and why?"""
    rationale: str = Field(
        description="Explanation for the grade (2–4 sentences for RED/YELLOW)"
    )
    short_summary: str = Field(
        description="One sentence describing what legal point this unit makes"
    )
    grade: Literal["RED", "YELLOW", "GREEN"] = Field(
        description="The final evaluation based strictly on the rationale provided above."
    )


# ── Prompt loaders ────────────────────────────────────────────────────────────

def _load_extraction_prompt() -> str:
    path = Path(__file__).parent.parent / "prompts" / "extraction.md"
    return path.read_text(encoding="utf-8")


def _load_judgment_prompt() -> str:
    path = Path(__file__).parent.parent / "prompts" / "judgment.md"
    return path.read_text(encoding="utf-8")


# ── Search result formatter ───────────────────────────────────────────────────

def _format_search_results(all_results: list[dict]) -> str:
    """
    Convert raw Tavily results into a compact text block for the judging LLM.
    We truncate snippets to keep the context window manageable.
    """
    if not all_results:
        return "No search results were returned for any query."

    lines = []
    for item in all_results:
        query = item.get("query", "")
        results = item.get("results", [])
        lines.append(f"\n--- Query: {query} ---")
        if not results:
            lines.append("  (no results)")
            continue
        for r in results[:3]:  # top 3 per query
            title = r.get("title", "Untitled")
            url = r.get("url", "")
            snippet = r.get("content", "")[:250].replace("\n", " ")
            lines.append(f"  • {title}")
            lines.append(f"    Source: {url}")
            lines.append(f"    {snippet}")

    return "\n".join(lines)


# ── Main node function ────────────────────────────────────────────────────────

def analyze_unit_node(state: dict) -> dict:
    """
    LangGraph node: researches and judges a single logical unit.

    This node is called in PARALLEL for each unit via Send().
    `state["current_unit"]` holds the specific unit this branch processes.

    Returns a dict with one-element lists that LangGraph appends to the
    global research_results and judgment_results via operator.add reducers.
    """
    unit = state["current_unit"]
    unit_id: str = unit["id"]
    unit_content: str = unit["content"]
    unit_sequence: int = unit["sequence"]

    grade_icons = {"RED": "🔴", "YELLOW": "🟡", "GREEN": "🟢"}

    print(f"\n  [{unit_id}] Analysing ({unit['unit_type']})...")

    # ── STEP 1: Extract claims and generate search queries ────────────────────
    research_llm = get_llm("research").with_structured_output(_ExtractionOutput)
    extraction_prompt = _load_extraction_prompt()

    try:
        extraction: _ExtractionOutput = research_llm.invoke([
            SystemMessage(content=extraction_prompt),
            HumanMessage(content=f"Analyse this legal unit:\n\n{unit_content}"),
        ])
    except Exception as e:
        print(f"  [{unit_id}] Extraction failed: {e}. Using empty extraction.")
        extraction = _ExtractionOutput(
            legal_claims=[], citations_found=[], search_queries=[]
        )

    # Cap at 3 queries to control cost
    search_queries = extraction.search_queries[:3]
    print(f"  [{unit_id}] {len(extraction.legal_claims)} claim(s) found. "
          f"Running {len(search_queries)} search(es)...")

    # ── STEP 2: Run Tavily searches ───────────────────────────────────────────
    all_search_results: list[dict] = []
    for query in search_queries:
        results = web_search(query)
        all_search_results.append({"query": query, "results": results})

    # ── STEP 3: Judge the unit ────────────────────────────────────────────────
    judging_llm = get_llm("judging").with_structured_output(_JudgmentOutput)
    judgment_prompt = _load_judgment_prompt()
    search_context = _format_search_results(all_search_results)

    # Build the human message with all context
    human_msg = (
        f"LOGICAL UNIT CONTENT:\n{unit_content}\n\n"
        f"EXTRACTED LEGAL CLAIMS:\n"
        + ("\n".join(f"- {c}" for c in extraction.legal_claims) or "(none identified)")
        + f"\n\nCITED CASES / STATUTES:\n"
        + ("\n".join(f"- {c}" for c in extraction.citations_found) or "(none identified)")
        + f"\n\nWEB RESEARCH RESULTS:\n{search_context}"
    )

    try:
        judgment: _JudgmentOutput = judging_llm.invoke([
            SystemMessage(content=judgment_prompt),
            HumanMessage(content=human_msg),
        ])
    except Exception as e:
        print(f"  [{unit_id}] Judgment LLM failed: {e}. Defaulting to YELLOW.")
        judgment = _JudgmentOutput(
            grade="YELLOW",
            rationale=f"Judgment could not be completed due to an error: {e}",
            short_summary="Unable to assess this unit.",
        )

    icon = grade_icons.get(judgment.grade, "❓")
    print(f"  [{unit_id}] → {icon} {judgment.grade}")

    # ── Build result objects ──────────────────────────────────────────────────
    research_result: ResearchResult = {
        "unit_id": unit_id,
        "legal_claims": extraction.legal_claims,
        "citations_found": extraction.citations_found,
        "search_queries_used": search_queries,
        "search_results": all_search_results,
        # Truncated for state efficiency — full results are in memory during the run
        "research_summary": search_context[:600],
    }

    judgment_result: JudgmentResult = {
        "unit_id": unit_id,
        "sequence": unit_sequence,
        "grade": judgment.grade,
        "rationale": judgment.rationale,
        "short_summary": judgment.short_summary,
        "content_preview": unit_content[:150].replace("\n", " "),
    }

    # These lists are APPENDED to the global state via operator.add reducers.
    # Do not return the full state — just the new items.
    return {
        "research_results": [research_result],
        "judgment_results": [judgment_result],
    }
