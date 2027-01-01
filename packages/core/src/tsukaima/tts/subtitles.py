"""Split word timestamps into at most two subtitle lines per screen."""

from tsukaima.timeline import MS_PER_SEC, Scene, Subtitle, Word

MAX_LINE_CHARS = 42
MAX_LINES = 2
MS_PER_MINUTE = 60_000
MS_PER_HOUR = 3_600_000


def fill_subtitles(scene: Scene) -> list[Subtitle]:
    """Return scene subtitles, computing them from `words` when needed."""
    if scene.subtitles:
        return scene.subtitles
    if not scene.words:
        return []
    return split_subtitles(scene.words, scene.duration_ms)


def split_subtitles(words: list[Word], duration_ms: int | None = None) -> list[Subtitle]:
    screens: list[Subtitle] = []
    current: list[Word] = []
    for word in words:
        trial = [*current, word]
        if current and _overflow(trial):
            screens.append(_screen(current))
            current = [word]
        else:
            current = trial
    if current:
        screens.append(_screen(current))
    if duration_ms is not None:
        screens = [
            screen.model_copy(update={"end_ms": min(screen.end_ms, duration_ms)})
            for screen in screens
            if screen.start_ms < duration_ms
        ]
    return screens


def _overflow(words: list[Word]) -> bool:
    lines = _wrap(words)
    return len(lines) > MAX_LINES


def _wrap(words: list[Word]) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in words:
        piece = word.text
        candidate = piece if not current else f"{current} {piece}"
        if current and len(candidate) > MAX_LINE_CHARS:
            lines.append(current)
            current = piece
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _screen(words: list[Word]) -> Subtitle:
    text = "\n".join(_wrap(words))
    return Subtitle(text=text, start_ms=words[0].start_ms, end_ms=words[-1].end_ms)


def episode_srt(scenes: list[Scene]) -> str:
    """Return an SRT file covering every scene, using absolute episode times."""
    blocks: list[str] = []
    offset = 0
    index = 1
    for scene in scenes:
        captions = fill_subtitles(scene)
        if not captions and scene.narration and scene.duration_ms:
            captions = [Subtitle(text=scene.narration, start_ms=0, end_ms=scene.duration_ms)]
        for caption in captions:
            start = offset + caption.start_ms
            end = offset + caption.end_ms
            blocks.append(f"{index}\n{_stamp(start)} --> {_stamp(end)}\n{caption.text}\n")
            index += 1
        offset += scene.duration_ms or 0
    return "\n".join(blocks)


def _stamp(ms: int) -> str:
    hours, rem = divmod(ms, MS_PER_HOUR)
    minutes, rem = divmod(rem, MS_PER_MINUTE)
    seconds, millis = divmod(rem, MS_PER_SEC)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"
