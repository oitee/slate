"""
config.py — LLM Configuration
==============================

This is the single place to control which AI model each agent uses.

HOW TO CHANGE A MODEL:
  Option A (recommended): Edit the .env file and set e.g. JUDGING_MODEL=gpt-4o
  Option B: Edit the LLM_CONFIG defaults directly below.

SUPPORTED PROVIDERS:
  - OpenAI (default): gpt-4o-mini, gpt-4o, gpt-4-turbo, o1-mini
  - Anthropic (requires `pip install langchain-anthropic`):
      uncomment the anthropic section in get_llm() and set
      JUDGING_MODEL=claude-sonnet-4-6 in .env

WHY PER-AGENT CONFIGURATION?
  Different steps have very different reasoning demands:
    - Chunking / Extraction: mechanical — gpt-4o-mini is fine
    - Judging: nuanced legal reasoning — gpt-4o or Claude Sonnet recommended
    - Report: structured writing — gpt-4o-mini is fine
"""

import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()  # reads values from .env into environment

# ── Per-agent model defaults (overridable via .env) ────────────────────────────
LLM_CONFIG: dict[str, str] = {
    "chunking":  os.getenv("CHUNKING_MODEL",  "gpt-4o-mini"),
    "research":  os.getenv("RESEARCH_MODEL",  "gpt-4o-mini"),
    "judging":   os.getenv("JUDGING_MODEL",   "gpt-4o-mini"),
    "report":    os.getenv("REPORT_MODEL",    "gpt-4o-mini"),
}


def get_llm(role: str) -> ChatOpenAI:
    """
    Return a configured LLM instance for the given agent role.

    Args:
        role: One of "chunking", "research", "judging", "report"

    Returns:
        A LangChain ChatOpenAI instance ready to use.

    Usage:
        llm = get_llm("judging")
        response = llm.invoke([...messages...])
    """
    model_name = LLM_CONFIG.get(role, "gpt-4o-mini")
    api_key = os.getenv("OPENAI_API_KEY")

    if not api_key:
        raise ValueError(
            "OPENAI_API_KEY is not set. "
            "Please add it to your .env file and run again."
        )

    return ChatOpenAI(
        model=model_name,
        temperature=0,  # 0 = deterministic, important for consistent legal analysis
        api_key=api_key,
    )


# ── To switch to Anthropic Claude for a specific role ─────────────────────────
# Uncomment and modify get_llm() to use this:
#
# from langchain_anthropic import ChatAnthropic
#
# def get_llm(role: str):
#     if role == "judging":
#         return ChatAnthropic(
#             model=os.getenv("JUDGING_MODEL", "claude-sonnet-4-6"),
#             temperature=0,
#             api_key=os.getenv("ANTHROPIC_API_KEY"),
#         )
#     # fall back to OpenAI for other roles
#     ...
