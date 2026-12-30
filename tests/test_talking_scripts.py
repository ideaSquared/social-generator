import csv
import json
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.claude/skills/talking-scripts'))
import script  # noqa: E402
import trends  # noqa: E402

GOOD = """# Is that QR code safe?
category: Staying safe online
length: short
search: qr code
from: Which?, June 2026 | https://example.org/idea
post: any time
checked: 28 December 2026
again: the car park rules

--- say
There's a sticker on the car park sign. | A sticker, peeling off
== Part two
Type the address yourself. | A web address, typed | NCSC, 2026

--- facts
5 | Type it yourself | https://example.org/a | https://example.org/b
4 | Stickers go over real codes | https://example.org/c

--- notes
Only looked at England.
"""


class Read(unittest.TestCase):
    def test_a_whole_script(self):
        got = script.read(GOOD)
        self.assertEqual(got['title'], 'Is that QR code safe?')
        self.assertEqual([row.get('part') for row in got['say']], [None, 'Part two', None])
        self.assertEqual(got['say'][2]['source'], 'NCSC, 2026')
        self.assertEqual(got['facts'][0]['links'], ['https://example.org/a', 'https://example.org/b'])

    def test_the_weakest_fact_decides(self):
        self.assertEqual(script.score(script.read(GOOD)), 4)

    def test_mistakes_are_refused(self):
        for old, new, words in (('4 | Stickers', '2 | Stickers', 'score 2'),
                                (' | https://example.org/c', '', 'no link'),
                                (' | NCSC, 2026', '', 'no source on screen'),
                                (' | A sticker, peeling off', '', 'nothing on screen'),
                                ('length: short', 'length: medium', 'short or long'),
                                ('search: qr code\n', '', 'nothing for search')):
            with self.subTest(words), self.assertRaisesRegex(ValueError, words):
                script.read(GOOD.replace(old, new))

    def test_the_time_comes_from_the_words_said(self):
        got = script.read(GOOD)
        got['say'] = [{'say': 'word ' * 200, 'show': '', 'source': ''}, {'part': 'not said ' * 100}]
        self.assertEqual(script.clock(got), '1:20')


class Main(unittest.TestCase):
    def test_lines_for_the_shorts_are_not_in_the_time_of_the_video(self):
        text = '\n'.join(['# A', 'category: x', 'length: long', 'search: x', 'from: x', 'post: x', 'checked: x', '--- say',
                          '== One', 'word ' * 150 + '| Picture', '== ' + script.SHORTS, 'word ' * 75 + '| SHORT 1, first line'])
        got = script.read(text)
        self.assertEqual(script.clock(got), '1:00')
        self.assertEqual(script.spoken(script.halves(got)[1]), 30)

    def test_a_document_and_a_row_for_each(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'in' / 'safe').mkdir(parents=True)
            (folder / 'in' / 'safe' / 'qr.txt').write_text(GOOD, encoding='utf-8')
            found = {'qr code': {'rating': 'HOT', 'change': 30, 'news': 100}}
            (folder / 'trends.json').write_text(json.dumps(found), encoding='utf-8')
            script.main(folder / 'in', folder / 'out', folder / 'trends.json')

            from docx import Document
            doc = Document(folder / 'out' / 'is-that-qr-code-safe.docx')
            self.assertEqual(len(doc.tables), 2)
            text = '\n'.join(p.text for p in doc.paragraphs)
            self.assertIn('CHECK AGAIN BEFORE FILMING: the car park rules', text)
            self.assertIn('Type it yourself: https://example.org/a and https://example.org/b', text)
            with open(folder / 'out' / 'sheet.csv', encoding='utf-8', newline='') as file:
                head, row = csv.reader(file)
            row = dict(zip(head, row))
            self.assertEqual(row['How trendy'], 'HOT')
            self.assertEqual(row['Searches: last 4 weeks against the year'], '+30%')
            self.assertEqual(row['News stories, 30 days'], '100+')
            self.assertEqual(row['Where the idea is from'], '=HYPERLINK("https://example.org/idea","Which?, June 2026")')


class Trends(unittest.TestCase):
    def test_change_needs_enough_searches(self):
        self.assertEqual(trends.change([10] * 48 + [20] * 4), 86)
        self.assertIsNone(trends.change([0] * 48 + [20] * 4))

    def test_the_rating_follows_the_rule(self):
        for change, news, rating in ((30, 20, 'HOT'), (0, 80, 'HOT'), (-40, 100, 'WARM'), (30, 0, 'WARM'),
                                     (None, 40, 'WARM'), (0, 0, 'STEADY'), (None, 10, 'STEADY'), (-40, 5, 'QUIET'), (None, 0, 'QUIET')):
            with self.subTest(change=change, news=news):
                self.assertEqual(trends.rate(change, news), rating)

    def test_only_the_past_month_counts(self):
        feed = ''.join(f'<item><pubDate>{day} Dec 2026 10:00:00 GMT</pubDate></item>' for day in ('Mon, 28', 'Tue, 01'))
        self.assertEqual(trends.recent(feed, datetime(2027, 1, 5, tzinfo=timezone.utc)), 1)

    def test_too_many_requests_stops_the_asking(self):
        asked = []

        def news(words):
            asked.append(words)
            raise urllib.error.HTTPError('', 429, 'Too Many Requests', {}, None)

        google = mock.Mock(news=news, weeks=lambda *words: ([10] * 52, [10] * 52))
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(trends, 'Google', lambda: google):
            topics, out = Path(folder) / 'topics.txt', Path(folder) / 'trends.json'
            topics.write_text('vpn\n5g\ngps\n', encoding='utf-8')
            self.assertEqual(trends.main(topics, out), 1)
        self.assertEqual(asked, ['vpn'])

    def test_topics_may_have_their_own_news_words(self):
        self.assertEqual(trends.read('5g | 5G masts\n\nvpn\n'), [('5g', '5G masts'), ('vpn', 'vpn')])


if __name__ == '__main__':
    unittest.main()
