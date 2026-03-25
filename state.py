"""
state.py — Shared State for the Legal Petition Analysis Workflow
================================================================

This file defines the data structures (TypedDicts) that flow through every
node in the LangGraph graph. Think of PetitionState as the "shared clipboard"
— every agent reads from it and writes back to it.

Key concept: fields annotated with `Annotated[list, operator.add]` use a
"reducer". When multiple parallel branches each return a list, LangGraph
uses this reducer to APPEND (not overwrite) their results into one list.
This is what allows the fan-out pattern to work correctly.
"""

from __future__ import annotations

import operator
from typing import Annotated, Optional, TypedDict


# ── Sub-structures ─────────────────────────────────────────────────────────────

class LogicalUnit(TypedDict):
    """
    A self-contained block of legal argument extracted from a petition.
    The Chunking Agent produces a list of these.
    """
    id: str           # e.g. "unit_1", "unit_2"
    content: str      # the full text of this logical block
    unit_type: str    # "argument" | "citation_block" | "mixed"
    sequence: int     # position in the original document (1-indexed)


class ResearchResult(TypedDict):
    """
    Web research findings for a single logical unit.
    Produced by the first half of the AnalyzeUnit Agent.
    """
    unit_id: str
    legal_claims: list[str]         # propositions/points of law extracted
    citations_found: list[str]      # case names or statute refs cited
    search_queries_used: list[str]  # queries sent to Tavily
    search_results: list[dict]      # raw Tavily results (truncated)
    research_summary: str           # brief summary of what was found


class JudgmentResult(TypedDict):
    """
    The grading decision for a single logical unit.
    Produced by the second half of the AnalyzeUnit Agent.
    """
    unit_id: str
    sequence: int        # used to sort results back into document order
    grade: str           # "RED" | "YELLOW" | "GREEN"
    rationale: str       # explanation supporting the grade
    short_summary: str   # one-line description of what this unit argues
    content_preview: str # first 150 chars of the unit (for the report)


# ── Main State ─────────────────────────────────────────────────────────────────

class PetitionState(TypedDict):
    """
    The global state object that travels through every node of the graph.

    Fields with `Annotated[list, operator.add]` are safe to write to from
    parallel branches — LangGraph will merge all the lists together.
    """

    # Set at the start
    pdf_path: str

    # Set by pdf_parser node
    raw_text: str

    # Set by chunking_agent node
    logical_units: list[LogicalUnit]

    # Populated in parallel by analyze_unit nodes
    # operator.add means each branch APPENDS its result rather than overwriting
    research_results: Annotated[list[ResearchResult], operator.add]
    judgment_results: Annotated[list[JudgmentResult], operator.add]

    # Set by report_agent node
    final_report: str

    # ── Internal fan-out field ─────────────────────────────────────────────
    # When LangGraph fans out to analyze_unit, it sets this to the specific
    # unit that branch should process. Not meaningful in the global state.
    current_unit: Optional[dict]
