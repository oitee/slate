"""
agents/report_agent.py — Report Agent Node
===========================================

This is the final node in the graph. It runs ONCE after all parallel
analyze_unit nodes have completed and their results have been merged
back into the global state.

It receives the complete list of JudgmentResults and:
  1. Sorts them back into document order (by sequence number)
  2. Computes statistics: GREEN / YELLOW / RED counts and a reliability score
  3. Asks the LLM to write a professional executive summary
  4. Formats the full Markdown report
  5. Prints the report to the terminal
  6. Saves the report as a .analysis.md file next to the input PDF

RELIABILITY SCORE formula:
  (green × 1.0 + yellow × 0.5 + red × 0.0) / total × 10
  Rounded to one decimal place. Out of 10.
"""

from datetime import datetime
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage

from config import get_llm
from state import JudgmentResult, PetitionState

GRADE_ICONS = {"RED": "🔴", "YELLOW": "🟡", "GREEN": "🟢", "UNGRADED": "⚪"}


# ── Prompt loader ─────────────────────────────────────────────────────────────

def _load_prompt() -> str:
    path = Path(__file__).parent.parent / "prompts" / "report_agent.md"
    return path.read_text(encoding="utf-8")


# ── Score calculator ──────────────────────────────────────────────────────────

def _compute_stats(results: list[JudgmentResult]) -> dict:
    total = len(results)
    green  = sum(1 for r in results if r["grade"] == "GREEN")
    yellow = sum(1 for r in results if r["grade"] == "YELLOW")
    red    = sum(1 for r in results if r["grade"] == "RED")
    total_graded = green + yellow + red
    score  = round((green * 1.0 + yellow * 0.5) / total_graded * 10, 1) if total_graded else 0.0
    return {
        "total": total,
        "green": green,
        "yellow": yellow,
        "red": red,
        "score": score,
        "total_graded": total_graded
    }


# ── Executive summary generator ───────────────────────────────────────────────

def _generate_exec_summary(
    results: list[JudgmentResult],
    stats: dict,
) -> str:
    """Ask the LLM to write a short executive summary paragraph."""
    llm = get_llm("report")
    prompt = _load_prompt()

    red_issues = [
        f"- [{r['unit_id']}] {r['short_summary']}: {r['rationale']}"
        for r in results if r["grade"] == "RED"
    ]
    yellow_issues = [
        f"- [{r['unit_id']}] {r['short_summary']}: {r['rationale']}"
        for r in results if r["grade"] == "YELLOW"
    ]

    context = (
        f"Total units analysed: {stats['total']}\n"
        f"GREEN (legally sound): {stats['green']}\n"
        f"YELLOW (unverified/unclear): {stats['yellow']}\n"
        f"RED (incorrect/unsupported): {stats['red']}\n"
        f"Reliability Score: {stats['score']}/10\n\n"
    )
    if red_issues:
        context += "RED ISSUES:\n" + "\n".join(red_issues) + "\n\n"
    if yellow_issues:
        context += "YELLOW ISSUES:\n" + "\n".join(yellow_issues[:5]) + "\n\n"  # cap at 5

    try:
        response = llm.invoke([
            SystemMessage(content=prompt),
            HumanMessage(content=context),
        ])
        return response.content.strip()
    except Exception as e:
        return (
            f"Executive summary could not be generated ({e}). "
            f"The petition contains {stats['green']} sound, "
            f"{stats['yellow']} unverified, and {stats['red']} incorrect arguments."
        )


# ── Report formatter ──────────────────────────────────────────────────────────

def _build_report(
    pdf_path: str,
    results: list[JudgmentResult],
    stats: dict,
    exec_summary: str,
    research_results: list[dict]
) -> str:
    """Assemble the full Markdown report string."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    pdf_name = Path(pdf_path).name
    tg = stats['total_graded'] if stats['total_graded'] > 0 else 1

    lines = [
        "# Legal Petition Analysis Report",
        "",
        f"**Source file:** `{pdf_name}`  ",
        f"**Analysed on:** {now}  ",
        f"**Total logical units:** {stats['total']} ({stats['total_graded']} evaluated)",
        "",
        "---",
        "",
        "## Executive Summary",
        "",
        exec_summary,
        "",
        "---",
        "",
        "## Overall Score",
        "",
        f"| Grade | Count | Percentage |",
        f"|-------|-------|------------|",
        f"| 🟢 Green  (Legally Sound)       | {stats['green']}  | {stats['green']/tg*100:.0f}% |",
        f"| 🟡 Yellow (Unverified/Unclear)  | {stats['yellow']} | {stats['yellow']/tg*100:.0f}% |",
        f"| 🔴 Red    (Incorrect/Unsupported)| {stats['red']}   | {stats['red']/tg*100:.0f}% |",
        "",
        f"### Reliability Score: **{stats['score']} / 10**",
        "",
        "> *Score = (Green × 1 + Yellow × 0.5) / Total × 10*",
        "",
        "---",
        "",
    ]

    # Key concerns section (RED items only)
    red_results = [r for r in results if r["grade"] == "RED"]
    if red_results:
        lines += [
            "## Key Concerns (RED Issues)",
            "",
        ]
        for r in red_results:
            lines.append(f"- **[{r['unit_id']}]** {r['short_summary']} — {r['rationale']}")
        lines += ["", "---", ""]

    # Unit-by-unit breakdown
    lines += [
        "## Unit-by-Unit Analysis",
        "",
    ]

    for r in results:
        icon = GRADE_ICONS.get(r["grade"], "❓")
        lines += [
            f"### Unit {r['sequence']}: {r['short_summary']}",
            "",
            f"**Grade:** {icon} {r['grade']}",
            "",
            f"**Preview:** *{r['content_preview']}...*",
            ""
        ]
        if r["grade"] != "UNGRADED":
             lines += [f"**Rationale:** {r['rationale']}", ""]
        lines += ["---", ""]
    # Annexure Generation
    lines += [
    "## Annexure: Research & Extraction Log",
    "",
    "> This section details the exact search parameters and citations extracted by the AI to arrive at the conclusions above.",
    ""
    ]
    for res in sorted(research_results, key=lambda x: int(x["unit_id"].split("_")[1])):
        lines += [f"### {res['unit_id']}"]
        lines += ["**Citations Extracted:**"]
        if res.get("citations_found"):
            for cite in res["citations_found"]:
                 lines.append(f"- {cite}")
        else:
            lines.append("- *None identified*")

        lines += ["", "**Search Queries Executed:**"]
        if res.get("search_queries_used"):
            for query in res["search_queries_used"]:
                 lines.append(f"- `{query}`")
        else:
            lines.append("- *No search executed*")
        lines += [""]

    return "\n".join(lines)
def report_agent_node(state: dict) -> dict:
    print("\n📊 All units analysed. Generating final report...")

    # MERGE LOGIC: Combine graded units and bypassed factual units
    judged_map = {r["sequence"]: r for r in state["judgment_results"]}
    merged_results = []

    for unit in state["logical_units"]:
        if unit["sequence"] in judged_map:
            merged_results.append(judged_map[unit["sequence"]])
        else:
            merged_results.append({
                "unit_id": unit["id"],
                "sequence": unit["sequence"],
                "grade": "UNGRADED",
                "rationale": "Bypassed.",
                "short_summary": f"[{unit['unit_type'].upper()}]",
                "content_preview": unit["content"][:150].replace("\n", " "),
            })
    stats = _compute_stats(merged_results)
    exec_summary = _generate_exec_summary(merged_results, stats)

    # Disclaimer
    lines += [
        "## Disclaimer",
        "",
        "> This report is generated by an AI-assisted analysis pipeline and is intended "
        "for informational and research purposes only. It does not constitute legal advice. "
        "The analysis is limited to publicly available secondary sources and web search results. "
        "Always verify findings with primary sources and consult a qualified legal professional.",
    ]

    return "\n".join(lines)


# ── Main node function ────────────────────────────────────────────────────────

def report_agent_node(state: PetitionState) -> dict:
    """
    LangGraph node: aggregates all judgment results into a final report.

    Runs once after ALL analyze_unit parallel branches have completed.
    At this point, state["judgment_results"] contains results for every unit.
    """
    print("\n📊 All units analysed. Generating final report...")

    # Sort back into document order (parallel execution may have shuffled them)
    judged_map = {r["sequence"]: r for r in state["judgment_results"]}
    merged_results = []

    for unit in state["logical_units"]:
        if unit["sequence"] in judged_map:
            merged_results.append(judged_map[unit["sequence"]])
        else:
            merged_results.append({
                "unit_id": unit["id"],
                "sequence": unit["sequence"],
                "grade": "UNGRADED",
                "rationale": "Bypassed.",
                "short_summary": f"[{unit['unit_type'].upper()}]",
                "content_preview": unit["content"][:150].replace("\n", " "),
            })
    stats = _compute_stats(merged_results)
    exec_summary = _generate_exec_summary(merged_results, stats)
    print(f"   Score: {stats['score']}/10  |  "
          f"🟢 {stats['green']}  🟡 {stats['yellow']}  🔴 {stats['red']}")

    report = _build_report(
        pdf_path=state["pdf_path"],
        results=merged_results,
        stats=stats,
        exec_summary=exec_summary,
        research_results=state.get("research_results", [])
    )

    # ── Print to terminal ─────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print(report)
    print("=" * 70)

    # ── Save to file ──────────────────────────────────────────────────────────
    output_path = Path(state["pdf_path"]).with_suffix(".analysis.md")
    output_path.write_text(report, encoding="utf-8")
    print(f"\n✅ Report saved to: {output_path}")

    return {"final_report": report}
