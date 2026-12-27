"""One of the `lines` of a play beat: "Sam: Where are you?", or "Sam @12.5-14: Where are you?" when the words were said between those seconds of the recording."""
import re

def line(l):
    """(who, words, (from, until) or None)"""
    who, words = l.split(': ', 1); m = re.fullmatch(r'(.+) @([\d.]+)-([\d.]+)', who)
    return (m[1], words, (float(m[2]), float(m[3]))) if m else (who, words, None)
