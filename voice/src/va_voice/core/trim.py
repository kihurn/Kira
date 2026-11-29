"""Cut an assistant turn in context down to what the user actually heard (spec 6.6)."""


def trim_assistant_turn(
    phrases: list[str], fully_played: int, partial_played: bool
) -> tuple[str, bool]:
    heard = phrases[:fully_played]
    if partial_played and fully_played < len(phrases):
        heard.append(f"{phrases[fully_played]} [interrupted]")
    return " ".join(heard), fully_played < len(phrases)
