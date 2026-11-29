"""Error rates that ignore casing and punctuation."""

import re

import jiwer


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower().replace("'", "").replace("’", ""))


def _count(needle: list[str], haystack: list[str]) -> int:
    return sum(haystack[i : i + len(needle)] == needle for i in range(len(haystack)))


def name_count(name: str, text: str) -> int:
    """How often the scorer finds the name in the text. A possessive "'s" still counts."""
    without_possessive = re.sub(r"['’]s\b", "", text)
    return _count(tokens(name), tokens(without_possessive))


def name_error_rate(refs: list[str], hyps: list[str], names: list[str]) -> float:
    """Share of the names spoken (found in the references) that the transcripts lost."""
    total = missed = 0
    for ref, hyp in zip(refs, hyps, strict=True):
        for name in names:
            spoken = name_count(name, ref)
            total += spoken
            missed += max(0, spoken - name_count(name, hyp))
    if total == 0:
        raise ValueError("no name from the list appears in the references")
    return missed / total


def word_error_rate(refs: list[str], hyps: list[str]) -> float:
    def clean(texts: list[str]) -> list[str]:
        return [" ".join(tokens(text)) for text in texts]

    return jiwer.wer(clean(refs), clean(hyps))
