from __future__ import annotations

import tiktoken

TOKENIZER_ID = "cl100k_base"

_encoder: tiktoken.Encoding | None = None


def count_tokens(text: str) -> int:
    global _encoder
    if _encoder is None:
        _encoder = tiktoken.get_encoding(TOKENIZER_ID)
    return len(_encoder.encode(text))
