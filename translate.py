"""
Translate English chemistry-patent documents into simplified Chinese.

Reads documents from a CSV (default: documents.csv), translates each document's
`context` (its full text) with the prompt defined in prompt.py, and writes the
results to an output CSV (default: translations.csv).

Each document is translated as a single block of text: the model is sent the
`context` and its reply is taken verbatim as the Chinese translation. The output
has one column for the input context and one for the translation, side by side.

The model can be served either by OpenAI or by OpenRouter — pick with
`--provider`. The two differ only in which client and API key are used; the
prompt and everything else are identical.

Quick start
-----------
    # OpenAI (default)
    python translate.py --provider openai --model gpt-5.5

    # OpenRouter
    python translate.py --provider openrouter --model qwen/qwen3.7-max

    # Just try the first 3 documents while iterating on the prompt
    python translate.py --limit 3

API keys (put them in a .env file next to this script, see .env.example):
    OPENAI_API_KEY=...        # needed for --provider openai
    OPENROUTER_API_KEY=...    # needed for --provider openrouter
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from openai import OpenAI
from tqdm import tqdm

from prompt import SYSTEM_PROMPT

# Patent contexts can be long; raise the CSV field limit so nothing is truncated.
csv.field_size_limit(sys.maxsize)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# The column in the input CSV that holds the text to translate.
SOURCE_FIELD = "context"

# Columns written to the output CSV: the input context and its translation,
# side by side, keyed by publication number.
OUTPUT_FIELDS = [
    "publication_number",
    "context",
    "zh_context",
    "status",
    "error",
    "latency_s",
]

# Sensible default model per provider, used when --model is not given.
DEFAULT_MODELS = {
    "openai": "gpt-5.5",
    "openrouter": "qwen/qwen3.7-max",
}


# --------------------------------------------------------------------------- #
# Clients
# --------------------------------------------------------------------------- #
def build_client(provider: str) -> OpenAI:
    """Return an OpenAI-SDK client pointed at the chosen provider.

    Both providers speak the OpenAI chat-completions API; OpenRouter just needs
    a different base URL and API key.
    """
    if provider == "openai":
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("Set OPENAI_API_KEY in your .env to use --provider openai.")
        return OpenAI(api_key=api_key)

    if provider == "openrouter":
        api_key = os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError("Set OPENROUTER_API_KEY in your .env to use --provider openrouter.")
        return OpenAI(api_key=api_key, base_url=OPENROUTER_BASE_URL)

    raise ValueError(f"Unknown provider: {provider!r} (expected 'openai' or 'openrouter').")


# --------------------------------------------------------------------------- #
# Model call
# --------------------------------------------------------------------------- #
def call_model(
    client: OpenAI,
    provider: str,
    model: str,
    messages: List[Dict[str, str]],
    *,
    reasoning_effort: str,
    max_tokens: int,
) -> Any:
    """Send one chat-completion request to the chosen provider.

    OpenAI takes `reasoning_effort` as a top-level parameter. OpenRouter takes a
    `reasoning` block inside extra_body.
    """
    if provider == "openai":
        return client.chat.completions.create(
            model=model,
            messages=messages,
            reasoning_effort=reasoning_effort,
        )

    # provider == "openrouter"
    return client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=max_tokens,
        extra_body={"reasoning": {"effort": reasoning_effort}},
    )


def translate_document(
    client: OpenAI,
    provider: str,
    model: str,
    source: Dict[str, str],
    *,
    reasoning_effort: str,
    max_tokens: int,
) -> Dict[str, Any]:
    """Translate one document's context; return an output-row dict."""
    context = source.get(SOURCE_FIELD, "") or ""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": context},
    ]

    record: Dict[str, Any] = {
        "publication_number": source.get("publication_number", ""),
        "context": context,
        "zh_context": "",
        "status": "error",
        "error": "",
        "latency_s": "",
    }

    start = time.perf_counter()
    try:
        response = call_model(
            client, provider, model, messages,
            reasoning_effort=reasoning_effort, max_tokens=max_tokens,
        )
        # The reply is taken verbatim as the translation.
        record["zh_context"] = (response.choices[0].message.content or "").strip()
        record["status"] = "ok"
    except Exception as exc:  # network / API error
        record["error"] = f"api_error: {exc}"
    record["latency_s"] = round(time.perf_counter() - start, 3)
    return record


# --------------------------------------------------------------------------- #
# I/O
# --------------------------------------------------------------------------- #
def load_documents(path: Path, limit: Optional[int]) -> List[Dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return rows[:limit] if limit else rows


def run(
    *,
    input_path: Path,
    output_path: Path,
    provider: str,
    model: str,
    reasoning_effort: str,
    max_tokens: int,
    limit: Optional[int],
) -> None:
    docs = load_documents(input_path, limit)
    print(f"Translating {len(docs)} documents from {input_path} using {provider}:{model}")

    client = build_client(provider)

    # Write incrementally so partial results survive an interruption.
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        f.flush()
        n_ok = 0
        for source in tqdm(docs, desc=f"{model} -> zh", unit="doc"):
            record = translate_document(
                client, provider, model, source,
                reasoning_effort=reasoning_effort, max_tokens=max_tokens,
            )
            writer.writerow(record)
            f.flush()
            if record["status"] == "ok":
                n_ok += 1
            else:
                tqdm.write(f"  {record['publication_number']}: {record['error']}")

    print(f"\n{n_ok}/{len(docs)} translated successfully -> {output_path}")


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Translate English patent documents to simplified Chinese via OpenAI or OpenRouter.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--provider",
        choices=["openai", "openrouter"],
        default="openai",
        help="Which API to call the model through.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Model name/slug. Defaults to a sensible model for the chosen provider "
             f"({DEFAULT_MODELS}).",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("documents.csv"),
        help="Input CSV with columns: publication_number, context.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("translations.csv"),
        help="Where to write the translations.",
    )
    parser.add_argument(
        "--reasoning-effort",
        choices=["low", "medium", "high"],
        default="low",
        help="Reasoning effort (OpenAI: top-level param; OpenRouter: reasoning.effort).",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=16000,
        help="max_tokens for OpenRouter calls (room for thinking + the answer). "
             "Ignored for OpenAI.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only translate the first N documents (handy while editing the prompt).",
    )
    args = parser.parse_args()

    model = args.model or DEFAULT_MODELS[args.provider]

    run(
        input_path=args.input,
        output_path=args.output,
        provider=args.provider,
        model=model,
        reasoning_effort=args.reasoning_effort,
        max_tokens=args.max_tokens,
        limit=args.limit,
    )


if __name__ == "__main__":
    main()
