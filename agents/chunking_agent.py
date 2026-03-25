"""
agents/chunking_agent.py — Chunking Agent Node
================================================

This is Node 2 in the LangGraph graph. It receives the raw extracted text
from the PDF parser and does two things:

  1. Strips petition metadata (case number, parties, court, counsel names,
     page numbers, headers/footers).
  2. Segments the cleaned text into "Logical Units" — self-contained blocks
     of legal argument that can be independently researched and judged.

The prompt that guides this LLM call lives in prompts/chunking_agent.md.
Edit that file to tune the chunking behaviour without touching Python code.

OUTPUT: updates `state["logical_units"]` with a list of LogicalUnit dicts.
"""

import json
import re
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel
from typing import Literal

from config import get_llm
from state import LogicalUnit, PetitionState


# ── Pydantic model for structured LLM output ──────────────────────────────────

class _ChunkUnit(BaseModel):
    """One logical unit as returned by the LLM."""
    content: str
    unit_type: Literal["argument", "citation_block", "mixed", "factual_background", "prayer"]
    sequence: int


class _ChunkingOutput(BaseModel):
    """Wrapper so we can use with_structured_output cleanly."""
    units: list[_ChunkUnit]


# ── Prompt loader ──────────────────────────────────────────────────────────────

def _load_prompt() -> str:
    path = Path(__file__).parent.parent / "prompts" / "chunking_agent.md"
    return path.read_text(encoding="utf-8")


# ── Fallback: paragraph-based chunking ────────────────────────────────────────

def _paragraph_fallback(text: str) -> list[LogicalUnit]:
    """
    If the LLM chunking fails, split on double newlines and treat each
    paragraph as its own unit. Quoted blocks are kept together by joining
    paragraphs that appear to be continuations of a quote (heuristic: lines
    that start with a space or a quotation character).
    """
    raw_paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]

    units: list[LogicalUnit] = []
    buffer = ""
    seq = 1

    for para in raw_paragraphs:
        # Heuristic: if this paragraph looks like a block-quote continuation
        # (starts with spaces, a quote char, or is short and has no full stop)
        # then attach it to the previous buffer.
        is_continuation = (
            para.startswith(("   ", "\t", "'", '"'))
            or (len(para) < 80 and not para.endswith("."))
        )

        if buffer and is_continuation:
            buffer += "\n\n" + para
        else:
            if buffer:
                units.append(LogicalUnit(
                    id=f"unit_{seq}",
                    content=buffer,
                    unit_type="argument",
                    sequence=seq,
                ))
                seq += 1
            buffer = para

    if buffer:
        units.append(LogicalUnit(
            id=f"unit_{seq}",
            content=buffer,
            unit_type="argument",
            sequence=seq,
        ))

    return units


# ── Main node function ─────────────────────────────────────────────────────────

def chunking_agent_node(state: PetitionState) -> dict:
    """
    LangGraph node: strips metadata and chunks the petition into logical units.

    Called once, after pdf_parser_node. Returns a dict that updates
    state["logical_units"].
    """
    raw_text = state["raw_text"]
    print(f"\n✂️  Chunking petition ({len(raw_text):,} characters)...")

    llm = get_llm("chunking")
    prompt = _load_prompt()

    # We ask for structured output so we don't need to parse JSON manually.
    # with_structured_output() tells the LLM to return a _ChunkingOutput object.
    structured_llm = llm.with_structured_output(_ChunkingOutput)

    try:
        result: _ChunkingOutput = structured_llm.invoke([
            SystemMessage(content=prompt),
            HumanMessage(content=(
                "Process the following petition text. "
                "Strip metadata and return the logical units as specified.\n\n"
                f"{raw_text}"
            )),
        ])

        logical_units: list[LogicalUnit] = [
            LogicalUnit(
                id=f"unit_{chunk.sequence}",
                content=chunk.content.strip(),
                unit_type=chunk.unit_type,
                sequence=chunk.sequence,
            )
            for chunk in result.units
            if chunk.content.strip()  # discard empty units
        ]

    except Exception as e:
        print(f"   [WARNING] LLM chunking failed ({e}). Falling back to paragraph chunking.")
        logical_units = _paragraph_fallback(raw_text)

    # Filter out very short units (likely metadata that slipped through)
    logical_units = [u for u in logical_units if len(u["content"]) >= 80]

    print(f"   ✅ Produced {len(logical_units)} logical unit(s).")
    for u in logical_units:
        preview = u["content"][:60].replace("\n", " ")
        print(f"      [{u['id']}] ({u['unit_type']}) {preview}...")

    return {"logical_units": logical_units}
