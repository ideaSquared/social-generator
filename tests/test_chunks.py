import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".claude/skills/talking-video"))
import chunks


def pieces(lengths, free=lambda name: True):
    out, at = [], 0
    for name, n in lengths:
        out.append((at, n, name, free(name)))
        at += n
    return out


class Sections(unittest.TestCase):
    video = [(f"piece {i}", 40 + i * 7 % 50) for i in range(120)]

    def test_covers_every_frame_once(self):
        parts = chunks.sections(pieces(self.video))
        self.assertEqual(parts[0][0], 0)
        self.assertEqual(parts[-1][1], sum(n for _, n in self.video))
        for a, b in zip(parts, parts[1:]):
            self.assertEqual(a[1], b[0])

    def test_never_starts_where_it_may_not(self):
        shown = pieces(self.video, lambda name: not name.endswith("5"))
        barred = {p[0] for p in shown if not p[3]}
        self.assertFalse(barred & {a for a, _ in chunks.sections(shown)[1:]})

    def test_an_early_cut_leaves_the_later_chunks_alone(self):
        def names(video):
            shown = pieces(video)
            return [tuple(p[2] for p in shown if a <= p[0] < b) for a, b in chunks.sections(shown)]

        before, after = names(self.video), names(self.video[:3] + self.video[4:])
        self.assertLessEqual(len(set(after) - set(before)), 3)


class Turns(unittest.TestCase):
    def test_keeps_a_turn_short_and_loses_nothing(self):
        todo = [(i * 300, i * 300 + 300, str(i)) for i in range(30)]
        shared = chunks.turns(todo, size=1000)
        self.assertEqual([c for t in shared for c in t], todo)
        self.assertTrue(all(sum(b - a for a, b, _ in t) <= 1000 for t in shared))

    def test_a_long_chunk_gets_its_own_turn(self):
        self.assertEqual(len(chunks.turns([(0, 5000, "a"), (5000, 5100, "b")], size=1000)), 2)


class Safe(unittest.TestCase):
    a, b = "a" * 20, "b" * 20

    def test_refuses_a_list_with_a_gap_or_a_strange_key(self):
        chunks.check_list([(0, 5, self.a), (5, 9, self.b)])
        for wrong in ([], [(0, 5, self.a), (6, 9, self.b)], [(0, 5, "../film")], [(0, 0, self.a)]):
            with self.assertRaises(SystemExit):
                chunks.check_list(wrong)

    def test_only_one_build_at_a_time(self):
        with tempfile.TemporaryDirectory() as d:
            with chunks.alone(Path(d)):
                with self.assertRaises(SystemExit):
                    with chunks.alone(Path(d)):
                        pass
            with chunks.alone(Path(d)):
                pass

    def test_tidy_touches_only_old_chunks(self):
        with tempfile.TemporaryDirectory() as d:
            for name in (f"{self.a}.mp4", f"{self.b}.mp4", "my film.mp4", "list.txt"):
                (Path(d) / name).touch()
            self.assertEqual([f.name for f in chunks.unused(Path(d), [(0, 5, self.a)])], [f"{self.b}.mp4"])


if __name__ == "__main__":
    unittest.main()
