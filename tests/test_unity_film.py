import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / '.claude/skills/unity-film'


def load(name):
    spec = importlib.util.spec_from_file_location('unity_film_' + name, SKILL / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


motion = load('motion')
try:
    import numpy as np
except ImportError:
    np = None


class MotionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.here = Path(tmp.name)
        self.field = self.here / 'clips/field'
        self.field.mkdir(parents=True)
        for take in ('team', 'crane', 'spare'):
            (self.field / f'{take}-tall.mp4').write_bytes(b'')
        (self.here / 'build.py').write_text("CUTS = [(G + 'team', 0, 3), ('out/x/clips/field/crane', 0, 2)]", encoding='utf8')
        self.note('team  fine: 5 moving things watched', 'crane  fine: 1 moving things watched')

    def note(self, *lines):
        (self.field / 'motion.txt').write_text('\n'.join(lines), encoding='utf8')

    def faults(self, jump=lambda clip: ''):
        return motion.faults(self.here, jump)

    def test_good_footage(self):
        self.assertEqual(self.faults(), [])

    def test_a_vehicle_that_drives_sideways_stops_the_build(self):
        self.note('team  SIDEWAYS: Tractor 1 moves up to 80 degrees away', 'crane  fine: 1 moving things watched')
        self.assertEqual(self.faults(), ['team  SIDEWAYS: Tractor 1 moves up to 80 degrees away'])

    def test_a_clip_nobody_watched(self):
        self.note('team  fine: 5 moving things watched')
        self.assertEqual(len(self.faults()), 1)
        self.assertIn('crane  NOT CHECKED', self.faults()[0])

    def test_a_clip_filmed_again_since(self):
        later = (self.field / 'motion.txt').stat().st_mtime + 60
        os.utime(self.field / 'team-tall.mp4', (later, later))
        self.assertIn('team  NOT CHECKED', self.faults()[0])

    def test_a_jump(self):
        self.assertEqual(self.faults(lambda clip: 'JUMP at 1.00 s' if 'crane' in clip.name else ''), ['crane  JUMP at 1.00 s'])

    def test_meant_needs_a_reason(self):
        self.note('team  SIDEWAYS: x', 'crane  SIDEWAYS: y')
        (self.here / 'field.cs').write_text('// motion ok: team a drone drifts\n// motion ok: crane\nvar x = 1;\n', encoding='utf8')
        self.assertEqual(self.faults(), ['crane  SIDEWAYS: y'])

    def test_no_game_footage(self):
        self.assertEqual(motion.faults(self.here / 'clips'), [])


@unittest.skipUnless(np, 'needs numpy')
class CutsTests(unittest.TestCase):
    def test_one_frame_that_changes_everything(self):
        cuts = load('cuts')
        x = np.zeros((60, 4, 4), np.uint8)
        x[30:] = 90
        self.assertEqual(cuts.jumps(x), [30])
        self.assertEqual(cuts.jumps(np.zeros((60, 4, 4), np.uint8)), [])
        self.assertEqual(cuts.judge([.5], [.5], 1), [])
        self.assertEqual(len(cuts.judge([.5], [], 1)), 1)
