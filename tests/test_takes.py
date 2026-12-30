import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.claude/skills/talking-video'))
import takes  # noqa: E402

SCRIPT = """# A video
length: long
--- say
Bread is a good thing to make at home. | A loaf
== Part 1
It costs 20% less than the shop does. | 20%
[YOUR TAKE: do you like it?] | Just you
Now go and put the oven on for me. | An oven
--- facts
5 | Nobody says this line out loud | https://example.org
"""


class Takes(unittest.TestCase):
    def test_only_what_is_said_is_looked_for(self):
        self.assertEqual([p for p, _ in takes.lines(SCRIPT)], ['', 'Part 1', 'Part 1', 'Part 1'])
        self.assertEqual(takes.lines(SCRIPT)[0][1], 'Bread is a good thing to make at home.')

    def test_every_take_is_found_and_other_talk_is_not(self):
        heard = takes.plain('right bread is a good thing stop it cat bread is a good thing to make at home and what was next')
        found = takes.takes('Bread is a good thing to make at home.', heard)
        self.assertEqual([(share, heard[a], heard[b]) for share, a, b in found], [(.56, 'bread', 'thing'), (1, 'bread', 'home')])
        self.assertEqual(takes.takes('Now go and put the oven on for me.', heard), [])

    def test_the_report_names_what_is_missing(self):
        with tempfile.TemporaryDirectory() as d:
            words = 'Bread is a good thing to make at home. It costs 20 % less than the shop does.'.split()
            script, heard = Path(d) / 's.txt', Path(d) / 'one.wav.heard.json'
            script.write_text(SCRIPT, encoding='utf-8')
            heard.write_text(json.dumps({m: [[i, i + .5, w] for i, w in enumerate(words)] for m in ('a', 'b')}), encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()) as out:
                takes.report(script, [heard])
        said = out.getvalue()
        self.assertIn('OK       It costs 20% less', said)
        self.assertIn('GAP      [YOUR TAKE', said)
        self.assertEqual(said.count('one  0.0-8.5  100%'), 1)      # two models heard the same take
        self.assertIn('No good take of 1:\n    0%  [Part 1] Now go and put the oven on for me.', said)


if __name__ == '__main__':
    unittest.main()
