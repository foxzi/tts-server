"""Text splitting utilities for long text TTS synthesis.

Splits text into chunks that fit within Silero's per-call character limit,
preserving sentence boundaries and paragraph structure.
"""

import re

# Safe limit for Silero (actual ~770 chars for Russian, use conservative value).
DEFAULT_MAX_CHUNK_CHARS = 700

# Paragraph separator pattern (one or more blank lines).
_PARAGRAPH_RE = re.compile(r"\n\s*\n")

# Sentence boundary pattern: split after .!? followed by space or end.
_SENTENCE_RE = re.compile(r"(?<=[.!?;])\s+")


def split_into_paragraphs(text: str) -> list[str]:
    """Split text into paragraphs by blank lines."""
    parts = _PARAGRAPH_RE.split(text.strip())
    return [p.strip() for p in parts if p.strip()]


def split_into_sentences(text: str) -> list[str]:
    """Split text into sentences."""
    parts = _SENTENCE_RE.split(text.strip())
    return [s.strip() for s in parts if s.strip()]


def split_text(text: str, max_chars: int = DEFAULT_MAX_CHUNK_CHARS) -> list[dict]:
    """Split text into chunks for TTS synthesis.

    Each chunk is a dict with:
      - "text": the text content
      - "paragraph_break": True if this chunk starts a new paragraph

    Preserves sentence boundaries where possible.
    Falls back to hard split at max_chars if a single sentence is too long.
    """
    paragraphs = split_into_paragraphs(text)
    chunks: list[dict] = []

    for p_idx, paragraph in enumerate(paragraphs):
        is_new_paragraph = p_idx > 0
        sentences = split_into_sentences(paragraph)

        current = ""
        for sentence in sentences:
            # Single sentence longer than limit: hard split
            if len(sentence) > max_chars:
                if current:
                    chunks.append({
                        "text": current.strip(),
                        "paragraph_break": is_new_paragraph,
                    })
                    is_new_paragraph = False
                    current = ""

                # Split long sentence by max_chars at word boundaries
                for part in _hard_split(sentence, max_chars):
                    chunks.append({
                        "text": part,
                        "paragraph_break": is_new_paragraph,
                    })
                    is_new_paragraph = False
                continue

            # Would adding this sentence exceed the limit?
            candidate = f"{current} {sentence}".strip() if current else sentence
            if len(candidate) > max_chars:
                # Flush current chunk
                chunks.append({
                    "text": current.strip(),
                    "paragraph_break": is_new_paragraph,
                })
                is_new_paragraph = False
                current = sentence
            else:
                current = candidate

        if current:
            chunks.append({
                "text": current.strip(),
                "paragraph_break": is_new_paragraph,
            })

    return chunks


def _hard_split(text: str, max_chars: int) -> list[str]:
    """Split text at word boundaries to fit within max_chars."""
    words = text.split()
    parts: list[str] = []
    current = ""

    for word in words:
        candidate = f"{current} {word}".strip() if current else word
        if len(candidate) > max_chars:
            if current:
                parts.append(current)
            current = word
        else:
            current = candidate

    if current:
        parts.append(current)

    return parts
