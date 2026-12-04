import json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from PIL import Image
import walkthrough as w
from render import CHROME

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'walkthrough')


def wt(**kw):
    d = dict(name='demo', brand='AdoptDontShop', base_url='http://localhost:3000', title='Find a pet',
             steps=[{'caption': 'Browse'}, {'tap': 'text=Search'}])
    d.update(kw)
    return d


def problems(**kw):
    try:
        w.validate_config([wt(**kw)])
    except w.ConfigError as e:
        return ' | '.join(e.problems)
    return ''


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        c = w.validate_config([wt(base_url='http://localhost:3000/')])[0]
        self.assertEqual((c['device'], c['end'], c['footnote'], c['music'], c['setup'], c['serve']),
                         ('phone', '', '', True, [], {}))
        self.assertEqual(c['base_url'], 'http://localhost:3000')

    def test_wrapped_key_and_serve_is_relative_to_the_config(self):
        c = w.validate_config({'walkthroughs': [wt(serve={'/uploads/demo/': 'photos'})]}, folder='/cfg')[0]
        self.assertEqual(c['serve'], {'/uploads/demo/': os.path.normpath('/cfg/photos')})

    def test_collects_every_problem(self):
        with self.assertRaises(w.ConfigError) as cm:
            w.validate_config([wt(brand='Nope', device='watch'), wt(name='demo'), {'name': 'x'}])
        text = ' | '.join(cm.exception.problems)
        for want in ('brand must be', 'device must be', 'duplicate name', 'missing'):
            self.assertIn(want, text)

    def test_unknown_keys_are_refused(self):
        self.assertIn('unknown keys', problems(colour='red'))
        self.assertIn('unknown keys', problems(steps=[{'tap': 'text=A', 'speed': 2}]))

    def test_a_step_needs_exactly_one_verb(self):
        self.assertIn('exactly one', problems(steps=[{'tap': 'a', 'wait': 5}]))
        self.assertIn('exactly one', problems(steps=[{'hover': 'a'}]))

    def test_step_values_are_checked(self):
        self.assertIn('whole number', problems(steps=[{'wait': '1s'}]))
        self.assertIn('0 to', problems(steps=[{'wait': 999999}]))
        self.assertIn('needs "on"', problems(steps=[{'swipe': 'right'}]))
        self.assertIn('must be one of', problems(steps=[{'swipe': 'sideways', 'on': 'a'}]))
        self.assertIn('needs "text"', problems(steps=[{'type': 'input'}]))
        self.assertIn('at most', problems(steps=[{'caption': 'x' * 200}]))

    def test_the_recording_shows_only_real_actions(self):
        self.assertIn('only allowed in "setup"', problems(steps=[{'js': 'localStorage.clear()'}]))
        self.assertEqual(problems(setup=[{'js': 'localStorage.clear()'}]), '')
        self.assertIn('captions belong in "steps"', problems(setup=[{'caption': 'hello'}]))

    def test_serve_must_be_a_path_to_a_folder(self):
        self.assertIn('serve must map', problems(serve={'uploads': 'photos'}))

    def test_the_shipped_configs_match_where_each_product_is(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'walkthroughs')
        # AdoptDontShop is not out yet, so its videos are teasers. CreatrGrid is live, so its videos must not say otherwise.
        for file, brand, count, teaser in (('adoptdontshop.json', 'AdoptDontShop', 7, True), ('creatrgrid.json', 'CreatrGrid', 7, False)):
            items = w.load_config(os.path.join(root, file))
            self.assertEqual(len(items), count)
            for c in items:
                self.assertEqual(c['brand'], brand)
                self.assertEqual('coming soon' in c['end'].lower(), teaser)
                self.assertIn('demo', c['footnote'].lower())
                self.assertTrue(any('caption' in s for s in c['steps']))

    def test_load_config_reports_a_missing_file(self):
        with self.assertRaises(w.ConfigError):
            w.load_config('/nowhere/at/all.json')


class TimelineTests(unittest.TestCase):
    def test_cuts_move_later_times_earlier(self):
        self.assertEqual(w.apply_cuts([0, 1, 3, 5, 9], [(2, 4), (6, 8)]), [0, 1, 2, 3, 5])

    def test_no_cuts_changes_nothing(self):
        self.assertEqual(w.apply_cuts([0.5, 2], []), [0.5, 2])

    def test_each_frame_lasts_until_the_next(self):
        self.assertEqual(w.frame_durations([0, 1, 1.5], 4), [1, 0.5, 2.5])

    def test_captions_cover_the_whole_recording(self):
        segs = w.caption_segments([(1.0, 'One'), (4.0, 'Two')], 10.0)
        self.assertEqual(segs, [('', 1.0), ('One', 3.0), ('Two', 6.0)])

    def test_a_caption_at_the_start_leaves_no_blank(self):
        self.assertEqual(w.caption_segments([(0.05, 'One')], 5.0), [('One', 5.0)])

    def test_no_captions_is_one_blank_stretch(self):
        self.assertEqual(w.caption_segments([], 3.0), [('', 3.0)])


class LayoutTests(unittest.TestCase):
    def test_the_device_stays_inside_the_safe_area(self):
        for device in w.DEVICES:
            p = w.plan_layout(device)
            self.assertGreaterEqual(p['x'], 0)
            self.assertLessEqual(p['x'] + p['ow'], w.W)
            self.assertGreaterEqual(p['text'][1], 170)
            self.assertLessEqual(p['y'] + p['oh'], w.H - 220)

    def test_the_phone_recording_is_never_enlarged(self):
        p, dev = w.plan_layout('phone'), w.DEVICES['phone']
        self.assertLessEqual(p['sw'], dev['w'] * dev['scale'])


class ServeTests(unittest.TestCase):
    def test_serves_a_file_under_the_prefix(self):
        self.assertEqual(w.local_file({'/demo-photos/': FIXTURE}, 'http://x/demo-photos/dot.png')[:4], b'\x89PNG')

    def test_other_paths_and_missing_files_are_left_alone(self):
        serve = {'/demo-photos/': FIXTURE}
        self.assertIsNone(w.local_file(serve, 'http://x/other/dot.png'))
        self.assertIsNone(w.local_file(serve, 'http://x/demo-photos/none.png'))

    def test_never_climbs_out_of_the_folder(self):
        serve = {'/demo-photos/': FIXTURE}
        for name in ('../test_walkthrough.py', 'a/b.png', '.hidden', '%2e%2e/x'):
            self.assertIsNone(w.local_file(serve, 'http://x/demo-photos/' + name))


class ComposeTests(unittest.TestCase):
    def command(self, **kw):
        args = dict(title_png='t.png', stills=[('a.png', 4.0), ('b.png', 6.0)], end_png='e.png', frame_list='f.txt',
                    mask_png='m.png', out_path='o.mp4', plan=w.plan_layout('phone'), accent='#dc1a45', total=10.0)
        args.update(kw)
        return w.build_command(**args)

    def test_length_is_title_plus_recording_plus_end(self):
        cmd = self.command()
        self.assertEqual(cmd[cmd.index('-t', cmd.index('-filter_complex')) + 1], f'{w.TITLE_S + 10 + w.END_S + w.FADE:.3f}')
        self.assertIn('-an', cmd)

    def test_no_end_card(self):
        cmd = self.command(end_png=None)
        self.assertNotIn('e.png', cmd)

    def test_stills_must_match_the_recording(self):
        with self.assertRaises(ValueError):
            self.command(total=12.0)

    def test_frame_list_holds_each_frame_for_its_time(self):
        d = tempfile.mkdtemp()
        try:
            path = os.path.join(d, 'frames.txt')
            w.write_frame_list(path, [(0.0, 'a.jpg'), (1.0, 'b.jpg')], 3.0)
            with open(path) as f:
                text = f.read()
            self.assertIn('duration 1.0000', text)
            self.assertIn('duration 2.0000', text)
            self.assertEqual(text.count('b.jpg'), 2)
        finally:
            shutil.rmtree(d)

    def test_a_blank_recording_is_refused(self):
        d = tempfile.mkdtemp()
        try:
            path = os.path.join(d, 'f.jpg')
            Image.new('RGB', (40, 80), 'white').save(path)
            with self.assertRaises(w.StepError):
                w.check_frames([(0.0, path)])
        finally:
            shutil.rmtree(d)


@unittest.skipUnless(os.path.exists(CHROME), 'needs Chrome')
class RecordTests(unittest.TestCase):
    def record(self, steps, setup=()):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        c = w.validate_config([wt(base_url='file://' + FIXTURE, serve={'/demo-photos/': FIXTURE},
                                  setup=[{'goto': '/index.html'}, {'wait_for': 'text=Demo shop'}] + list(setup), steps=steps)])[0]
        return w.record(c, self.dir, CHROME)

    def test_records_real_taps_at_full_sharpness(self):
        frames, captions, total = self.record([
            {'caption': 'Save the ones you like'}, {'tap': '#go'}, {'wait_for': 'text=Saved for later'},
            {'type': '#name', 'text': 'Sam'}, {'scroll': 600}, {'wait': 300}])
        self.assertGreater(len(frames), 5)
        self.assertEqual([text for _, text in captions], ['Save the ones you like'])
        self.assertGreater(total, 2)
        self.assertLessEqual(frames[-1][0], total)
        dev = w.DEVICES['phone']
        with Image.open(frames[-1][1]) as im:
            size = im.size
        self.assertEqual(size, (dev['w'] * dev['scale'], dev['h'] * dev['scale']))
        w.check_frames(frames)

    def test_a_tap_can_name_the_kind_of_element(self):
        # the fixture has a "Save" badge before the "Save" button; only the button saves
        self.record([{'tap': 'button:text=Save'}, {'wait_for': 'text=Saved for later', 'timeout': 3000}])

    def test_check_plays_the_steps_and_makes_no_video(self):
        out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, out, True)
        c = w.validate_config([wt(base_url='file://' + FIXTURE, end='Coming soon.',
                                  setup=[{'goto': '/index.html'}, {'wait_for': 'text=Demo shop'}],
                                  steps=[{'tap': 'button:text=Save'}, {'wait': 300}])])[0]
        line = w.make(c, out, CHROME, check=True)
        self.assertTrue(line.startswith('demo: ok, '))
        self.assertEqual(os.listdir(out), [])

    def test_a_missing_element_names_the_step(self):
        with self.assertRaises(w.StepError) as cm:
            self.record([{'wait_for': 'text=Not there', 'timeout': 500}])
        self.assertIn('step 1', str(cm.exception))


if __name__ == '__main__':
    unittest.main()
