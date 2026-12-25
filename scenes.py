"""The "Scenes:" lines of an explainer draft (see docs/explainer.md). Standard library only: the claims check uses it too.

Each line is   - <type>: <what is shown> | <what is said>
A line that starts with + instead of - is only in the longer TikTok cut.
"""
import re

TYPES = {                       # type: (fewest parts, most parts) in "what is shown", split at ' > '
    'stock': (1, 1), 'file': (1, 1), 'ink': (1, 1), 'art': (1, 1), 'count': (1, 1),
    'myth': (2, 2), 'compare': (2, 2), 'steps': (2, 4), 'takeaway': (3, 5),
    'send': (3, 4), 'loop': (3, 4), 'timeline': (3, 5), 'stack': (2, 4),
}
ICONS = ('phone', 'laptop', 'server', 'person', 'key', 'lock', 'unlock', 'eye', 'file')       # for send: 'phone = You'
SAFE_ART = re.compile(r'^[a-z0-9][a-z0-9-]*$')
COUNT = re.compile(r'^([^\d\s]*)(\d[\d,]*(?:\.\d+)?)(\S*)\s+(.+)$')       # £ 1,200 % of something


def parse_line(line):
    """-> dict(type, parts, say, long). Raises ValueError with a reason the writer can act on."""
    line = line.strip()
    long = line.startswith('+')
    line = re.sub(r'^[-•+]\s*', '', line)
    shown, bar, say = line.partition(' | ')
    kind, colon, what = shown.partition(':')
    kind, say = kind.strip().lower(), say.strip()
    if not colon or kind not in TYPES:
        raise ValueError(f'unknown scene type (use one of {", ".join(TYPES)}): {line}')
    if not bar or not say:
        raise ValueError(f'nothing is said (write "type: shown | said"): {line}')
    parts = [p.strip() for p in what.split(' > ') if p.strip()]
    low, high = TYPES[kind]
    if not low <= len(parts) <= high:
        need = low if low == high else f'{low} to {high}'
        raise ValueError(f'"{kind}" needs {need} part(s) split by " > ", got {len(parts)}: {line}')
    if kind == 'art' and not SAFE_ART.match(parts[0]):
        raise ValueError(f'an art name is lower-case letters, digits and dashes: {line}')
    if kind == 'count' and not COUNT.match(parts[0]):
        raise ValueError(f'"count" starts with a number, then what it counts: {line}')
    if kind == 'send':
        for p in parts:
            if ' = ' in p and p.partition(' = ')[0].strip() not in ICONS:
                raise ValueError(f'"send" has no icon for "{p}" (use one of {", ".join(ICONS)}): {line}')
    return dict(type=kind, parts=parts, say=say, long=long)
