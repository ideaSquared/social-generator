"""Does the rest of a caption ever come? In TEXT, what comes after a | only gets its place, so the same caption has to follow without the |."""


def never_shown(text, gap=.3):
    """The captions whose words after the | nobody sees. text: (start, end, style, small line, big line), as in parody.py."""
    def shown(big): return len(big.split('|')[0])
    return [big for _, end, _, _, big in text if any(c.isalnum() for c in big.partition('|')[2]) and not any(
        abs(start - end) <= gap and later.replace('|', '') == big.replace('|', '') and shown(later) > shown(big) for start, _, _, _, later in text)]
