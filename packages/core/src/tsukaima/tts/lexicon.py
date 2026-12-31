"""Pronunciation replacements applied only to the text sent to TTS."""

import json
import re
from pathlib import Path

from tsukaima.base import ContractError, read_json
from tsukaima.timeline import Word

_TOKEN = re.compile(r"\S+")


def load_lexicon(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    if not path.is_file():
        raise ContractError(f"lexicon not found: {path}")
    data = read_json(path)
    if isinstance(data, dict) and "entries" in data:
        data = data["entries"]
    if not isinstance(data, dict) or not all(
        isinstance(k, str) and isinstance(v, str) and k and v for k, v in data.items()
    ):
        raise ContractError(f"lexicon must map words to pronunciations: {path}")
    return dict(data)


def apply_lexicon(text: str, lexicon: dict[str, str]) -> str:
    """Replace lexicon keys in `text`. Longer keys win."""
    if not lexicon:
        return text
    keys = sorted(lexicon, key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(key) for key in keys))
    return pattern.sub(lambda match: lexicon[match.group(0)], text)


def original_tokens(text: str) -> list[str]:
    return _TOKEN.findall(text)


def map_words(original: str, spoken: str, words: list[Word], lexicon: dict[str, str]) -> list[Word]:
    """Map timestamps from the spoken (possibly rewritten) text back to original tokens."""
    targets = original_tokens(original)
    if not targets:
        return []
    if original == spoken or not lexicon:
        return _assign(targets, words)

    spoken_tokens = original_tokens(spoken)
    groups: list[list[int]] = []
    spoken_index = 0
    for token in targets:
        replacement = lexicon.get(_bare(token), None)
        expected = original_tokens(replacement) if replacement else [token]
        count = max(len(expected), 1)
        groups.append(list(range(spoken_index, min(spoken_index + count, len(spoken_tokens)))))
        spoken_index += count

    mapped: list[Word] = []
    word_index = 0
    for token, group in zip(targets, groups, strict=True):
        taken: list[Word] = []
        while word_index < len(words) and len(taken) < max(len(group), 1):
            taken.append(words[word_index])
            word_index += 1
        if not taken and mapped:
            start = mapped[-1].end_ms
            mapped.append(Word(text=token, start_ms=start, end_ms=start))
            continue
        if not taken:
            mapped.append(Word(text=token, start_ms=0, end_ms=0))
            continue
        mapped.append(Word(text=token, start_ms=taken[0].start_ms, end_ms=taken[-1].end_ms))
    return mapped


def _bare(token: str) -> str:
    return token.strip(".,!?;:\"'()[]")


def _assign(tokens: list[str], words: list[Word]) -> list[Word]:
    if not words:
        return [Word(text=token, start_ms=0, end_ms=0) for token in tokens]
    mapped = []
    for index, token in enumerate(tokens):
        source = words[min(index, len(words) - 1)]
        mapped.append(Word(text=token, start_ms=source.start_ms, end_ms=source.end_ms))
    if len(words) > len(tokens) and mapped:
        mapped[-1] = mapped[-1].model_copy(update={"end_ms": words[-1].end_ms})
    return mapped


def dump_lexicon(path: Path, entries: dict[str, str]) -> None:
    path.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
