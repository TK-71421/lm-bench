"""Fixed benchmark prompts, cut from config/reference_text.txt so every model gets identical text.

- short: the first two paragraphs (~60 tokens)
- long:  the whole excerpt (~450-500 tokens, depending on the tokenizer)

The exact token count per model is recorded in each sample (`prompt_tokens`).
"""

from __future__ import annotations

from functools import cache

from .. import config


@cache
def prompts() -> dict[str, str]:
    text = config.REFERENCE_TEXT.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    paragraphs = text.split("\n\n")
    return {"short": "\n\n".join(paragraphs[:2]), "long": text}
