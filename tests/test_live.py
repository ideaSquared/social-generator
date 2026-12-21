"""The live drawing pages: numbers have a source, nothing is left over, and the page builds. No Chrome needed."""
import json, os, re, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import live

WORDS = {'1': 'one', '2': 'two', '3': 'three', '4': 'four', '5': 'five', '6': 'six'}


def text(p):
    return p.read_text(encoding='utf-8')


class Shows(unittest.TestCase):
    def each(self):
        self.assertTrue(live.shows())
        for show in live.shows():
            with self.subTest(show):
                folder = live.KIT / show
                yield show, sorted((folder / 'devlogs').glob('[0-9][0-9]-*.md')), json.loads(text(folder / 'facts.json')), json.loads(text(folder / 'notes.json'))

    def test_every_number_is_in_the_line_it_came_from(self):
        for _, _, facts, _ in self.each():
            for key, f in facts.items():
                for n in re.findall(r'\d+', f['value']):
                    self.assertRegex(f['quote'].lower(), rf'\b({n}|{WORDS.get(n, n)})\b', key)

    def test_facts_and_notes_are_all_real_and_all_used(self):
        for show, _, facts, notes in self.each():
            code = '\n'.join(text(p) for p in live.pictures(show))
            self.assertEqual(set(re.findall(r"pen\('([^']+)'", code)), set(notes))
            used = set(re.findall(r"(?:fact|top_)\('([^']+)'\)", code))
            # A picture may loop over names and add _before and _after itself.
            used |= {k for k in facts if k.endswith(('_before', '_after')) and f"'{k.rsplit('_', 1)[0]}'" in code}
            self.assertEqual(used, set(facts))

    def test_every_picture_is_in_a_devlog_and_every_step_named_is_real(self):
        for show, logs, _, _ in self.each():
            groups = live.groups(show)
            self.assertEqual({v for g in groups for v in g['visuals']}, {p.stem for p in live.pictures(show)})
            for p, g in zip(logs, groups):
                rows = re.findall(r'^\| (.+), steps? \d', text(p), re.M)
                self.assertTrue(rows, p.name)
                self.assertLessEqual(set(rows), set(g['titles'].values()), p.name)

    def test_devlogs_have_every_part_and_few_hashtags(self):
        for show, logs, _, _ in self.each():
            index = text(live.KIT / show / 'devlogs' / 'README.md')
            for p in logs:
                for part in ('**In one line:**', '## Script', '## Your bit', '## Post', '## Behind it'):
                    self.assertIn(part, text(p), p.name)
                self.assertLessEqual(len(re.findall(r'(?<!\S)#[a-z]\w+', text(p))), 6, p.name)
                self.assertIn(p.name, index)

    def test_the_page_is_one_file_with_everything_in_it(self):
        for show, _, _, _ in self.each():
            page = live.live_page(show)
            for left in ('/*NAME*/', '/*KIT*/', '/*DATA*/', '/*SCRIPTS*/', 'url(fonts/'):
                self.assertNotIn(left, page)
            for p in live.pictures(show):
                self.assertIn(f'VISUALS["{p.stem}"]', page)


if __name__ == '__main__':
    unittest.main()
