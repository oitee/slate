"""
main.py — Entry Point
=====================

Run the legal petition analyser from the command line:

    python main.py path/to/petition.pdf

The script:
  1. Validates the input file
  2. Builds the initial LangGraph state
  3. Invokes the compiled workflow
  4. The report is printed to terminal AND saved as petition.analysis.md

REQUIREMENTS:
  - Python 3.10+
  - Virtual environment activated (source venv/bin/activate)
  - .env file with OPENAI_API_KEY and TAVILY_API_KEY set
  - See SETUP.md for full setup instructions
"""

import sys
from pathlib import Path


def main():
    # ── Argument validation ───────────────────────────────────────────────────
    if len(sys.argv) < 2:
        print("Usage: python main.py <path-to-petition.pdf>")
        print("Example: python main.py ~/Desktop/writ_petition.pdf")
        sys.exit(1)

    pdf_path = Path(sys.argv[1]).expanduser().resolve()

    if not pdf_path.exists():
        print(f"Error: File not found: {pdf_path}")
        sys.exit(1)

    if pdf_path.suffix.lower() != ".pdf":
        print(f"Warning: File does not have a .pdf extension: {pdf_path}")
        print("Proceeding anyway...")

    # ── Import workflow (done here to keep startup fast for --help) ───────────
    from workflow import app

    # ── Build initial state ───────────────────────────────────────────────────
    # Every field in PetitionState must be initialised.
    # Most will be populated by nodes as the graph runs.
    initial_state = {
        "pdf_path":         str(pdf_path),
        "raw_text":         "",
        "logical_units":    [],
        "research_results": [],
        "judgment_results": [],
        "final_report":     "",
        "current_unit":     None,
    }

    print("\n" + "=" * 60)
    print("  Legal Petition Analyser")
    print("=" * 60)
    print(f"  Input: {pdf_path.name}")
    print("=" * 60)

    # ── Run the workflow ──────────────────────────────────────────────────────
    try:
        final_state = app.invoke(initial_state)
        print(f"\n✅ Analysis complete.")
        output_path = pdf_path.with_suffix(".analysis.md")
        print(f"   Report saved to: {output_path}")

    except ValueError as e:
        # Anticipated errors (bad PDF, missing API key, etc.)
        print(f"\n❌ Error: {e}")
        sys.exit(1)

    except KeyboardInterrupt:
        print("\n\nAnalysis interrupted by user.")
        sys.exit(0)

    except Exception as e:
        # Unexpected errors
        print(f"\n❌ Unexpected error: {type(e).__name__}: {e}")
        print("\nIf this is an API error, check:")
        print("  - Your API keys in .env are correct")
        print("  - You have sufficient credits on OpenAI / Tavily")
        print("  - Your internet connection is working")
        raise


if __name__ == "__main__":
    main()
