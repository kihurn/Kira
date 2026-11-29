"""Is an overlap just a listener noise ("yeah", "mm-hm"), or a real interruption?"""

import re

BACKCHANNEL_WORDS: frozenset[str] = frozenset({
    "yeah", "yep", "yes", "ya", "mhm", "mm", "mmhm", "hmm", "uh", "huh", "uhhuh",
    "right", "okay", "ok", "sure", "cool", "nice", "ah", "oh", "aha",
})


def normalize(text: str) -> list[str]:
    joined = re.sub(r"(?<=\w)-(?=\w)", "", text.lower())
    return re.sub(r"[^\w\s]", " ", joined).split()


def is_backchannel(text: str, max_words: int = 3) -> bool:
    words = normalize(text)
    return 0 < len(words) <= max_words and all(w in BACKCHANNEL_WORDS for w in words)
