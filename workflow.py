"""
workflow.py — LangGraph Graph Definition
=========================================

This file assembles all nodes and edges into a compiled LangGraph application.

THE GRAPH SHAPE:

  [START]
     │
     ▼
  pdf_parser          ← extracts text from the PDF (no LLM)
     │
     ▼
  chunking_agent      ← strips metadata, produces LogicalUnits[]
     │
     │ (conditional edge — fans out via Send())
     ├──► analyze_unit  (for unit_1)  ─┐
     ├──► analyze_unit  (for unit_2)   │  all run in PARALLEL
     ├──► analyze_unit  (for unit_3)   │
     └──► analyze_unit  (for unit_N) ──┘
                                       │
                                       │ (all N branches complete)
                                       ▼
                                  report_agent   ← aggregates into final report
                                       │
                                     [END]

KEY CONCEPTS:
  - `Send()` is what triggers the fan-out. Each Send() call runs analyze_unit
    with a different `current_unit` value in its state.
  - The `operator.add` reducers in PetitionState.research_results and
    PetitionState.judgment_results merge all parallel branch results together.
  - report_agent runs exactly ONCE after ALL parallel branches complete.

See docs/LANGGRAPH_EXPLAINER.md for a beginner-friendly walkthrough.
"""

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from agents.analyze_unit import analyze_unit_node
from agents.chunking_agent import chunking_agent_node
from agents.report_agent import report_agent_node
from state import PetitionState
from tools.pdf_parser import extract_pdf_text


# ── Node: PDF Parser ──────────────────────────────────────────────────────────

def pdf_parser_node(state: PetitionState) -> dict:
    """
    Node 1: Extracts raw text from the PDF.
    No LLM involved — just pdfplumber reading the file.
    """
    print(f"\n📄 Parsing PDF: {state['pdf_path']}")
    raw_text = extract_pdf_text(state["pdf_path"])
    print(f"   Extracted {len(raw_text):,} characters across all pages.")
    return {"raw_text": raw_text}


# ── Routing function: fan-out after chunking ──────────────────────────────────

def _dispatch_to_analyze(state: PetitionState) -> list[Send]:
    """
    Conditional edge function. Called after chunking_agent completes.
    Only sends legal arguments for analysis. Bypasses facts and prayers.

    Returns a list of Send() objects — one per logical unit.
    LangGraph runs all of these in parallel.

    Each Send() passes the full graph state PLUS a `current_unit` field
    that tells analyze_unit which specific unit to process.
    """
    units = state["logical_units"]
    sends = []
    analyze_types = {"argument", "citation_block", "mixed"}
    for unit in units:
        if unit["unit_type"] in analyze_types:
            sends.append(Send("analyze_unit", {"current_unit": unit}))
        else:
            print(f"   Skipping unit {unit['sequence']} Type: {unit['unit_type']} - No legal analysis needed.")
    print(f"\n🔀 Fanning out to {len(sends)} parallel analysis branches...")
    return sends


# ── Graph assembly ────────────────────────────────────────────────────────────

def build_workflow():
    """
    Constructs and compiles the LangGraph StateGraph.

    Returns a compiled app that can be invoked with:
        app.invoke(initial_state)
    """
    graph = StateGraph(PetitionState)

    # Register nodes
    graph.add_node("pdf_parser",      pdf_parser_node)
    graph.add_node("chunking_agent",  chunking_agent_node)
    graph.add_node("analyze_unit",    analyze_unit_node)
    graph.add_node("report_agent",    report_agent_node)

    # Wire the edges
    graph.add_edge(START, "pdf_parser")
    graph.add_edge("pdf_parser", "chunking_agent")

    # Conditional edge: after chunking, fan out to N parallel analyze_unit nodes
    graph.add_conditional_edges(
        "chunking_agent",
        _dispatch_to_analyze,
        ["analyze_unit"],   # the possible target node(s) for Send()
    )

    # After ALL analyze_unit branches complete → report_agent runs once
    graph.add_edge("analyze_unit", "report_agent")
    graph.add_edge("report_agent", END)

    return graph.compile()


# ── Compiled application (imported by main.py) ────────────────────────────────
app = build_workflow()
