# AI Research Copilot (Streamlit)

This project is a Streamlit app that acts as an AI research copilot. Dependencies are listed in `requirements.txt`. Environment variables for third-party APIs live in `.env`, which is ignored by Git so secrets are not committed.

## Prerequisites

- Python 3.10 or newer is recommended (any recent 3.x that Streamlit supports should work).
- Accounts and API keys from OpenAI and Tavily, pasted into `.env` after you copy or edit the file locally.

## Install dependencies

Create a virtual environment (optional but recommended), then install packages:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows, activate the venv with `.venv\Scripts\activate` instead of `source .venv/bin/activate`.

## Configure environment variables

Copy `.env` if you use a template workflow, or edit `.env` in the project root. Set real values (no quotes needed unless your key contains spaces):

- `OPENAI_API_KEY` — from the OpenAI dashboard.
- `TAVILY_API_KEY` — from the Tavily dashboard.

Because `.env` is in `.gitignore`, it stays on your machine only.

## Run the app

From the project directory, with the virtual environment activated:

```bash
streamlit run app.py
```

Replace `app.py` with whatever Python file defines your Streamlit `main` entrypoint if you use a different filename.
