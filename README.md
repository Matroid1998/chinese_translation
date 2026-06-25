# Chinese Patent Translation

Translate English chemistry-patent text (title + abstract) into simplified
Chinese with an LLM. The model can run through **OpenAI** or **OpenRouter**.

This little package is meant for **working on the translation prompt**. The
prompt is isolated in one file so you can iterate on it without touching the
plumbing.

## Files

| File              | What it is                                                            |
|-------------------|-----------------------------------------------------------------------|
| `prompt.py`       | **The prompt. This is the file you edit.**                            |
| `translate.py`    | Runs the prompt over the documents and writes the translations out.   |
| `documents.csv`   | 50 English patent documents to translate — `publication_number`, `context`. |
| `requirements.txt`| Python dependencies.                                                   |
| `.env.example`    | Template for your API keys.                                           |
| `translations.csv`| The output (created when you run `translate.py`).                      |

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env        # then paste your API key(s) into .env
```

You only need a key for the provider you plan to use.

## Run

```bash
# OpenAI (default provider)
python translate.py --provider openai --model gpt-5.5

# OpenRouter
python translate.py --provider openrouter --model qwen/qwen3.7-max

# While editing the prompt, just try the first few documents:
python translate.py --limit 3
```

See all options with `python translate.py --help`. The useful ones:

- `--provider {openai,openrouter}` — which API to use.
- `--model NAME` — model name/slug (defaults to a reasonable model per provider).
- `--reasoning-effort {low,medium,high}` — how much the model "thinks".
- `--limit N` — only translate the first N documents (fast prompt iteration).
- `--input` / `--output` — change the input/output CSV paths.

## Working on the prompt

1. Open `prompt.py` and edit `SYSTEM_PROMPT`.
2. Run `python translate.py --limit 5` to translate a handful of documents.
3. Open `translations.csv` and compare the `context` vs `zh_context` columns.
4. Repeat.

**One rule:** the model's reply is taken verbatim as the translation, so the
prompt must keep telling it to output *only* the translated text — no JSON, no
quotes, no commentary (instruction #6).

## Input / output format

Each document is translated as a single block of text (its `context`, which
looks like `Title: ...\n\nAbstract: ...`).

`documents.csv` columns: `publication_number`, `context`.

`translations.csv` columns: `publication_number`, `context`, `zh_context`,
`status`, `error`, `latency_s` — the input context and its Chinese translation
sit side by side.
