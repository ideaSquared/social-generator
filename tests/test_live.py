"""The live drawing pages: numbers have a source, nothing is left over, and the page builds. No Chrome needed."""
import array, json, math, os, pathlib, re, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import live, voiceover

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
            self.assertEqual(set(re.findall(r"(?:pen\(|\{key: )'([^']+)'", code)), set(notes))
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
            self.assertIn('"says"', page)
            for left in ('/*NAME*/', '/*KIT*/', '/*DATA*/', '/*SCRIPTS*/', 'url(fonts/'):
                self.assertNotIn(left, page)
            for p in live.pictures(show):
                self.assertIn(f'VISUALS["{p.stem}"]', page)


OPEN = '# A session\n## A picture\n'


class Sessions(unittest.TestCase):
    def test_a_line_is_drawn_and_said_one_step_at_a_time(self):
        about, (b,) = live.parse_session('# Why\nfoot: small words\n\n## It goes round\nloop\n- Act = press | You press.\n- See\n* again! | Round again.\n')
        self.assertEqual((about['name'], about['foot'], b['id'], b['kind']), ('Why', 'small words', '01-it-goes-round', 'loop'))
        self.assertEqual(b['parts'], [{'name': 'Act', 'more': 'press', 'step': 1}, {'name': 'See', 'more': '', 'step': 2}])
        self.assertEqual(b['notes'], [{'words': 'again!', 'step': 3}])
        self.assertEqual(b['says'], ['You press.', 'See', 'Round again.'])

    def test_tags_give_a_line_its_colour_and_icon_and_handwriting_points(self):
        _, (b,) = live.parse_session(OPEN + 'loop\n- Read = Every change @eye @good | Read it.\n- me@home\n* look -> Read | Look.\n')
        self.assertEqual(b['parts'], [{'name': 'Read', 'more': 'Every change', 'step': 1, 'icon': 'eye', 'tone': 'good'}, {'name': 'me@home', 'more': '', 'step': 2}])
        self.assertEqual(b['notes'], [{'words': 'look', 'step': 3, 'to': 0}])

    def test_code_keeps_its_spaces_and_signs_and_can_be_crossed_out(self):
        _, (b,) = live.parse_session(OPEN + 'code\n- @app.get("/")\n'.replace('\n- ', '\n- ', 1).rstrip() + ' | A page.\n-     x = a | b | Said.\n-     return x @bad\nx return | That goes.\n')
        self.assertEqual([p['name'] for p in b['parts']], ['@app.get("/")', '    x = a | b', '    return x'])
        self.assertEqual(b['says'], ['A page.', 'Said.', None, 'That goes.'])
        self.assertEqual(b['strikes'], [{'to': 2, 'step': 4}])
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / 'c.md'
            p.write_text(OPEN + 'code\n- a | Said.\n- b\nx a\n- c | More.\n', encoding='utf-8')
            self.assertEqual([s[1:] for s in live.load(str(p))['groups'][0]['says']], [[1, 3, 'Said.'], [4, 4, 'More.']])

    def test_a_line_is_drawn_on_its_word(self):
        self.assertEqual(live.cue('Tests', 'Then you test it.'), ('Then you test it.', ['test', 0]))
        self.assertEqual(live.cue('Read', 'Read it.')[1], None)
        self.assertEqual(live.cue('Nope', 'Not that one, ^that one.'), ('Not that one, that one.', ['that', 1]))
        self.assertEqual(live.when([[0, 1, 'Not'], [1, 2, 'that'], [5, 6, 'that']], ['that', 1]), 5)
        self.assertEqual(live.when([[0, 1, 'Not'], [1, 2, 'that']], ['that', 1]), 1)
        self.assertIsNone(live.when([[0, 1, 'Not']], ['that', 0]))
        says = [['a', 1, 1, LINES[0]], ['a', 2, 2, LINES[1]]]
        words, _ = voiceover.match([s[3] for s in says], spoken(' '.join(LINES[:2])))
        (pic,), _ = live.timed(says, words, 8, {('a', 2): ['live', 0]})
        self.assertEqual(pic['cues'][0], 0)
        self.assertAlmostEqual(pic['times'][1][0] + pic['cues'][1] * (pic['times'][1][1] - pic['times'][1][0]), next(w[0] for w in words if w[2] == 'live') - voiceover.LEAD, 2)

    def test_the_words_to_paste(self):
        d = {'brand': 'ideaSquared', 'post': 'Long words.', 'tags': 'one, two', 'hashtags': '#a #b #c #d #e #f', 'end': 'Well?', 'posts': {'x': 'Short words.'}}
        g = {'title': 'Whole', 'titles': {'x': 'First', 'y': 'Second', 'z': 'Third'}}
        pics = [{'name': n, 'at': i * 600, 'frames': 600} for i, n in enumerate('xyz')]
        long, short = live.post_words(d, g, pics, pathlib.Path('v-long.mp4'), False), live.post_words(d, g, pics[:1], pathlib.Path('v-short-1.mp4'), True)
        self.assertIn('0:00 First\n0:20 Second\n0:40 Third', long)
        self.assertNotIn('TIKTOK', long)
        self.assertIn('=== TIKTOK: CAPTION ===\nShort words.\n\n#a #b #c #d\n', short)
        self.assertIn('Short words.\n\n#Shorts #a #b\n', short)
        for text_ in (long, short):
            self.assertIn('Not made for kids', text_)
        self.assertIn('Second\n\nWell?', live.post_words({**d, 'posts': {}}, g, pics[1:2], pathlib.Path('v.mp4'), True))

    def test_only_what_changed_is_filmed_again(self):
        def keys(text_, at=0):
            with tempfile.TemporaryDirectory() as tmp:
                p = pathlib.Path(tmp) / 'k.md'
                p.write_text(text_, encoding='utf-8')
                d = live.load(str(p))
            return [live.film_key(d, {**s, 'at': at}, 'wide') for s in live.scenes(d['groups'][0]['says'])]
        two = '# K\n## One\nlist\n- a | Say a.\n* note\n## Two\nlist\n- b | Say b.\n* other\n'
        one, other = keys(two)
        self.assertEqual(keys(two, 90), [one, other])
        for a, b in (('Say b', 'Say bb'), ('- b', '- c'), ('other', 'others'), ('## Two', '## Three')):
            changed = keys(two.replace(a, b))
            self.assertEqual(changed[0], one, a)
            self.assertNotEqual(changed[1], other, a)
        self.assertEqual(keys(two.replace('## One', '## New\nlist\n- n\n## One'))[1:], [one, other])
        self.assertNotIn(one, keys(two.replace('# K\n', '# K\nfoot: new\n')))
        self.assertNotIn(one, keys(two.replace('# K\n', '# K\nbrand: CreatrGrid\n')))

    def test_music_is_the_brands_own_and_can_be_off(self):
        self.assertIsNone(live.tune({'id': 'a'}))
        self.assertIsNone(live.tune({'id': 'a', 'brand': 'ideaSquared', 'music': 'none'}))
        with self.assertRaisesRegex(ValueError, 'no music'):
            live.tune({'id': 'a', 'brand': 'ideaSquared', 'music': 'polka'})

    def test_a_brand_and_an_end_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / 'us.md'
            for brand in live.brands():
                p.write_text(f'# Us\nbrand: {brand}\nend: See you in 2031\n## A\nlist\n- b\n', encoding='utf-8')
                page, d = live.live_page(str(p)), live.load(str(p))
                self.assertIn('VISUALS["end"]', page)
                self.assertNotIn('.woff2)', page)
                self.assertIn('2031', live.everything(d, d['groups'][0]))
                self.assertEqual(len(live.end_card(d)), 1)
        self.assertEqual(live.end_card(live.load('the-train')), [])

    def test_your_turn_is_a_gap_with_nothing_drawn_and_nothing_to_say(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / 'talk.md'
            p.write_text(OPEN + 'list\n- One | Say one.\n? What do you think?\n- Two | Say two.\n', encoding='utf-8')
            says = live.load(str(p))['groups'][0]['says']
        self.assertEqual([s[1:] for s in says], [[1, 1, 'Say one.'], [2, 1, 'What do you think?', 'turn'], [2, 2, 'Say two.']])
        whole = live.groups('the-train')[-1]['says']
        self.assertGreater(sum(len(s) == 5 for s in whole), 10)

    def test_a_mistake_names_its_line(self):
        for text, line in ((OPEN + 'circle\n', 3), (OPEN + '- a\n', 3), (OPEN + 'list\n? why\n', 4), (OPEN + 'loop\n- a\n', 2), (OPEN, 2), (OPEN + 'graph\n', 3), (OPEN + 'loop: a > b\n', 3),
                           (OPEN + 'graph: a > b\n- x = sideways\n', 4), (OPEN + 'bars\n- x = lots\n', 4), (OPEN + 'loop\nsteps\n', 4), (OPEN + 'loop\n- | said\n', 4),
                           ('- a\n', 1), ('# a\nbrand: Nobody\n', 2), (OPEN + 'list\n- a @nothing\n', 4), (OPEN + 'venn\n- a @eye\n', 4), (OPEN + 'list\n- a\n* here -> b\n', 5), (OPEN + 'list\n- a\nx b\n', 5), (OPEN + 'code\n- a = 1\n', 4), (OPEN + 'photo\n', 3), (OPEN + 'photo: a.png\n- b = left\n', 4), ('## a\nlist\n- a\n', 1)):
            with self.subTest(text), self.assertRaisesRegex(ValueError, f'line {line}:'):
                live.parse_session(text)

    def test_every_session_loads_and_the_example_uses_every_diagram(self):
        for name in live.sessions():
            self.assertTrue(live.live_page(name))
        text_ = text(live.KIT / 'sessions' / 'example.md')
        self.assertEqual({b['kind'] for b in live.parse_session(text_)[1]}, set(live.KINDS))

    def test_every_diagram_and_curve_can_be_drawn(self):
        code = live.read('boards.js')
        for kind in live.KINDS:
            self.assertIn(f'LAYOUTS.{kind} = ', code)
        for curve in live.CURVES:
            self.assertRegex(code, rf"[ {{]'?{curve}'?: ")

    def test_words_cannot_break_out_of_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / 'odd.md'
            p.write_text('# </script><b>\n## </script>\nlist\n- </script> | `${1}`\n', encoding='utf-8')
            self.assertEqual(live.live_page(str(p)).count('</script>'), 2)

    def test_a_video_covers_every_step_once(self):
        for show in live.shows() + live.sessions():
            d = live.load(show)
            for i in range(1, len(d['groups']) + 1):
                for s in live.scenes(live.group(d, str(i))[0]['says']):
                    steps = [n for a, b, *_ in s['rows'] for n in range(a, b + 1)]
                    self.assertEqual(steps, list(range(1, len(steps) + 1)), f'{show} {i} {s["name"]}')

    def test_which_video_must_be_said_when_there_are_several(self):
        with self.assertRaisesRegex(ValueError, 'say which one'):
            live.group(live.load('the-train'), None)


LINES = ['You never drive the train.', 'You live on it.', 'It has not stopped in forty years.', 'And nobody knows why.']


def spoken(text, start=1.0):
    """Someone saying this at an even pace: half a second a word, and a breath after each sentence."""
    out = []
    for w in text.split():
        out.append([start, start + .4, w])
        start += 1.0 if w[-1] in '.!?' else .5
    return out


class Voice(unittest.TestCase):
    def match(self, text):
        heard = spoken(text)
        words, gone = voiceover.match(LINES, heard)
        return ' '.join(w[2] for w in words), [k for *_, k in words], [' '.join(w[2] for w in heard[a:b]) for a, b in gone]

    def test_a_straight_reading_is_all_kept(self):
        text_, lines, gone = self.match(' '.join(LINES))
        self.assertEqual((text_, gone), (' '.join(LINES), []))
        self.assertEqual([lines.count(k) for k in range(4)], [5, 4, 7, 4])

    def test_a_first_try_goes_and_the_last_one_stays(self):
        for first in ('You never drive the.', 'You never drive the train. You live.', 'You never drive the train. You live on it.'):
            text_, _, gone = self.match(first + ' ' + ' '.join(LINES))
            self.assertEqual(text_, ' '.join(LINES), first)
            self.assertEqual(' '.join(gone), first)

    def test_words_that_were_added_or_changed_are_kept(self):
        text_, lines, gone = self.match('You never drive the train. Which I love, honestly. You live on it. It has not stopped in forty years. Good question, that one.')
        self.assertEqual(gone, [])
        self.assertIn('Which I love, honestly.', text_)
        self.assertTrue(text_.endswith('Good question, that one.'))
        self.assertEqual(lines[-1], 3)                          # said in place of the last line

    def test_the_script_spells_what_was_misheard(self):
        self.assertEqual(self.match('You never drive the trained. You live on it. It has not stopped in 40 years. And nobody knows why.')[0], ' '.join(LINES))

    def test_silence_and_first_tries_are_cut_and_the_rest_moves_up(self):
        heard = [[2, 2.4, 'So'], [2.5, 3, 'one.'], [4, 5, 'One.'], [9, 9.5, 'Two.']]
        keep = voiceover.cuts(heard, [(0, 2)], [(0, 2), (5, 9), (9.5, 12)], 12)
        self.assertAlmostEqual(voiceover.moved(4, keep), .5, 1)
        self.assertAlmostEqual(voiceover.moved(9, keep) - voiceover.moved(5, keep), voiceover.KEEP)
        samples = array.array('h', [1000]) * (12 * 100)
        self.assertAlmostEqual(len(voiceover.splice(samples, keep, 100)) / 100, sum(b - a for a, b in keep), 1)

    def test_subtitles_are_short_in_order_and_whole(self):
        long = 'This is one very long sentence, with a comma in it, that could never fit on the screen in one go.'
        for wide, most in ((True, 58), (False, 40)):
            subs = voiceover.subtitles(spoken(long + ' Then a short one.'), wide)
            self.assertEqual(' '.join(s[2] for s in subs), long[:-1] + ' Then a short one')     # no full stops, ever
            self.assertEqual(subs[-1][2], 'Then a short one')
            self.assertTrue(all(len(s[2]) <= most for s in subs))
            self.assertTrue(all(a[1] <= b[0] and a[0] < a[1] for a, b in zip(subs, subs[1:])))
        self.assertEqual(voiceover.srt([[1, 3661.5, 'Hello']]), '1\n00:00:01,000 --> 01:01:01,500\nHello\n\n')

    def test_no_full_stops_but_dots_and_numbers_stay(self):
        for said, shown in (("It's mud.", "It's mud"), ('Welcome... to 0.7.', 'Welcome... to 0.7'), ('Wait...', 'Wait...'), ('"Yes." He left.', '"Yes" He left'), ('Why? No!', 'Why? No!')):
            self.assertEqual(voiceover.no_stops(said), shown)

    def test_every_step_is_drawn_when_a_line_is_never_said(self):
        says = [['a', 1, 1, LINES[0]], ['a', 2, 2, LINES[1]], ['b', 1, 1, LINES[2]], ['b', 2, 3, LINES[3]], ['c', 1, 1, 'Never this.']]
        words, _ = voiceover.match([s[3] for s in says], spoken(f'{LINES[0]} {LINES[3]}'))
        pics, unsaid = live.timed(says, words, 8)
        self.assertEqual(unsaid, [LINES[1], LINES[2], 'Never this.'])
        self.assertEqual([[r[:2] for r in p['rows']] for p in pics], [[[1, 2]], [[1, 3]]])
        self.assertEqual(sum(p['frames'] for p in pics), 8 * live.FPS)
        self.assertEqual(pics[1]['at'], pics[0]['frames'])

    def test_numbers_are_found_in_figures_and_in_words(self):
        self.assertEqual(live.numbers('Thirty-five to fifty hours, 1,200 people, eight cases, 6 to 10, twenty one, and one or two more'), {35, 50, 1200, 8, 6, 10, 21})

    def test_the_words_shown_are_checked_as_well_as_the_words_said(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / 'odd.md'
            p.write_text(OPEN + 'list\n- Shown = Small print | Said.\n* scribble\n? Asked?\n', encoding='utf-8')
            d = live.load(str(p))
        text_ = live.everything(d, d['groups'][0])
        for w in ('A session', 'A picture', 'Shown', 'Small print', 'Said.', 'scribble', 'Asked?'):
            self.assertIn(w, text_)

    def test_shorts(self):
        pics = [{'frames': n * live.FPS} for n in (20, 5, 12, 30, 4)]
        self.assertEqual(live.shorts(pics, None), [[0], [1, 2], [3, 4]])
        self.assertEqual(live.shorts(pics, '1, 3-5'), [[0], [2, 3, 4]])
        for wrong in ('0', '6', '3-2', 'a', '1,'):
            with self.subTest(wrong), self.assertRaisesRegex(ValueError, 'shorts'):
                live.shorts(pics, wrong)

    @unittest.skipUnless(shutil.which('ffmpeg'), 'needs ffmpeg')
    def test_a_recording_is_made_loud_enough_and_its_silence_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp, rate = pathlib.Path(tmp), 16000
            tone = array.array('h', (int(900 * math.sin(i / 8)) if i < 2 * rate or i > 4 * rate else 0 for i in range(6 * rate)))
            (tmp / 'in.raw').write_bytes(tone.tobytes())
            live.run(['-f', 's16le', '-ar', rate, '-ac', 1, '-i', tmp / 'in.raw', tmp / 'in.wav'])
            samples, quiet = live.clean(tmp / 'in.wav', tmp)
            self.assertAlmostEqual(len(samples) / voiceover.RATE, 6, 1)
            self.assertGreater(max(samples), 4000)
            self.assertEqual([(round(a), round(b)) for a, b in quiet], [(2, 4)])
            live.run(['-f', 'lavfi', '-i', 'anullsrc=d=2', tmp / 'none.wav'])
            with self.assertRaisesRegex(ValueError, 'no sound'):
                live.clean(tmp / 'none.wav', tmp)


if __name__ == '__main__':
    unittest.main()
