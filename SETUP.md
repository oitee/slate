# One-Time Setup Guide

---

## Prerequisites

- **Python 3.10 or higher** — check by running `python3 --version` in your terminal
- **pip** — Python's package manager (comes bundled with Python)
- An **OpenAI API key** (from platform.openai.com)
- A **Tavily API key** (web search API - free tier avialable at tavily.com)

---

## Step 1 — Create a Virtual Environment

A virtual environment keeps this project's dependencies isolated from other Python projects on the machine.

```bash
# Navigate to the project folder
cd path/to/project

# Create a virtual environment named "venv"
python3 -m venv venv

# Activate it (needs to be ran every tine a new terminal is opened for this project)
source venv/bin/activate
```

---

## Step 2 — Install Dependencies

With the virtual environment active:

```bash
pip install -r requirements.txt
```

This installs LangGraph, LangChain, pdfplumber, Tavily, and all other dependencies.

---

## Step 3 — Add API Keys

Create an `.env` file (in the root of the project) and add the following:

```
OPENAI_API_KEY=your_openai_api_key_here   ← replace this
TAVILY_API_KEY=your_tavily_api_key_here   ← replace this
```

---

## Step 4 — Run the Analyser

With your virtual environment active, run:

```bash
python main.py path/to/your/petition.pdf
```

The workflow will:
1. Parse the PDF
2. Chunk it into logical units
3. Research and judge each unit in parallel
4. Print the final report to your terminal
5. Save the report as `writ_petition_123.analysis.md` alongside the PDF (ie in the same location as the petition file)

---

## Step 5 — Re-activating the Environment (for future sessions)

For every new session, run:

```bash
cd path/to/project
source venv/bin/activate
python main.py path/to/petition.pdf
```

---

## Upgrading the Judging Model (Recommended)

By default all agents use `gpt-4o-mini` which is fast and cheap but limited in legal reasoning depth.
To upgrade only the Judging Agent add the following in the `.env`:

```
#CHUNKING_MODEL=gpt-4o-mini
#RESEARCH_MODEL=gpt-4o-mini
JUDGING_MODEL=gpt-4o
#REPORT_MODEL=gpt-4o-mini
```

Note that this will increase cost marginally per petition but should meaningfully improve Red/Yellow/Green accuracy. Optionally, for all the other steps, the `gpt-4o-mini` or any other supported model can be used for more efficiency (but greater cost).

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `ModuleNotFoundError` |  Run `source venv/bin/activate`. |
| `OPENAI_API_KEY not set` | Check that you edited `.env` and saved it. |
| `No extractable text found` | Your PDF is likely a scanned image. See `docs/NEXT_PHASE.md` for OCR support. |
| `JSONDecodeError` in chunking | The petition may be too short or malformatted. Try a different PDF. |
| Tavily returns no results | Check your `TAVILY_API_KEY` in `.env`. Free tier has rate limits — wait 60 seconds. |
