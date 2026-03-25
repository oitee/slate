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

GRADE_ICONS = {"RED": "🔴", "YELLOW": "🟡", "GREEN": "🟢"}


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
    score  = round((green * 1.0 + yellow * 0.5) / total * 10, 1) if total else 0.0
    return {
        "total": total,
        "green": green,
        "yellow": yellow,
        "red": red,
        "score": score,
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
) -> str:
    """Assemble the full Markdown report string."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    pdf_name = Path(pdf_path).name

    lines = [
        "# Legal Petition Analysis Report",
        "",
        f"**Source file:** `{pdf_name}`  ",
        f"**Analysed on:** {now}  ",
        f"**Total logical units:** {stats['total']}",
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
        f"| 🟢 Green  (Legally Sound)       | {stats['green']}  | {stats['green']/stats['total']*100:.0f}% |",
        f"| 🟡 Yellow (Unverified/Unclear)  | {stats['yellow']} | {stats['yellow']/stats['total']*100:.0f}% |",
        f"| 🔴 Red    (Incorrect/Unsupported)| {stats['red']}   | {stats['red']/stats['total']*100:.0f}% |",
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
            "",
            f"**Rationale:** {r['rationale']}",
            "",
            "---",
            "",
        ]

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
    sorted_results = sorted(state["judgment_results"], key=lambda r: r["sequence"])

    stats = _compute_stats(sorted_results)
    print(f"   Score: {stats['score']}/10  |  "
          f"🟢 {stats['green']}  🟡 {stats['yellow']}  🔴 {stats['red']}")

    exec_summary = _generate_exec_summary(sorted_results, stats)

    report = _build_report(
        pdf_path=state["pdf_path"],
        results=sorted_results,
        stats=stats,
        exec_summary=exec_summary,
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
