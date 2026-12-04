import sys, unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import week


def fake_run(bad):
    return lambda cmd: SimpleNamespace(returncode=int(Path(cmd[1]).name in bad))


class WeekTests(unittest.TestCase):
    todo = week.steps(Path('posts.csv'), Path('out'), motion=True, walkthroughs='creatrgrid')

    def test_every_script_exists(self):
        for _, _, (script, *_) in self.todo:
            self.assertTrue((week.HERE / script).is_file(), script)

    def test_required_failure_stops(self):
        seen = []
        def run(cmd):
            seen.append(Path(cmd[1]).name)
            return fake_run({'render.py'})(cmd)
        self.assertEqual(week.run_all(self.todo, run), ('Rendering new rows', []))
        self.assertEqual(seen, ['claims_check.py', 'render.py'])

    def test_extra_failure_carries_on(self):
        self.assertEqual(week.run_all(self.todo, fake_run({'product_shots.py'})), (None, ['Product shots']))


if __name__ == '__main__':
    unittest.main()
