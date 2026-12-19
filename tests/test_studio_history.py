"""In-memory fixtures for trial strokes; no project files or render needed."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import np
from ink import dab, rasterize
from strokes import Replay, timing
from studio_history import History, make_trial


class TrialTests(unittest.TestCase):
    def test_seeded_bow_follows_uneven_samples(self):
        # The arc midpoint is NOT the middle array index.
        x = np.r_[np.arange(10, 30, .25), np.arange(30, 111, 2)]
        path = np.column_stack((x, np.full_like(x, 40), x / 70)).astype(np.float32)
        original = path.copy()
        q = make_trial(path, (960, 1440), 37)
        np.testing.assert_array_equal(path, original)
        np.testing.assert_array_equal(q, make_trial(path, (960, 1440), 37))
        self.assertFalse(np.array_equal(q, make_trial(path, (960, 1440), 38)))
        self.assertEqual(q.dtype, path.dtype)
        np.testing.assert_array_equal(q[[0, -1]], path[[0, -1]])
        np.testing.assert_array_equal(q[:, [0, 2]], path[:, [0, 2]])
        dy = q[:, 1] - 40
        self.assertTrue(np.all(dy >= 0) or np.all(dy <= 0))
        self.assertTrue(2 <= abs(dy[x == 60][0]) <= np.max(abs(dy)) <= 6)
        self.assertLess(max(abs(dy[1]), abs(dy[-2])), .1)

    def test_sparse_and_edge_paths(self):
        for y in (0, 35):
            q = make_trial(np.array([[0, y, 1], [79, y, 2]]), (36, 80), 2)
            self.assertGreater(np.max(abs(q[:, 1] - y)), 1.9)
            self.assertTrue(((q[:, :2] >= 0) & (q[:, :2] <= (79, 35))).all())
            self.assertTrue(np.all(np.diff(q[:, 0]) > 0))
        dot = np.array([[0., 0., .3]])
        np.testing.assert_array_equal(make_trial(dot, (1, 1), 3), dot)


class HistoryTests(unittest.TestCase):
    def test_trial_then_original_replay_for_pencil_and_ink(self):
        shape = (96, 180)
        old = np.array([[80, 15, 2], [80, 81, 3]], np.float32)
        for stage, radius in ((1, .4), (2, 1.65)):
            x = np.linspace(4, 170, 82)
            line = np.column_stack((x, 48 + 21 * np.sin(x / 28), x * 0 + radius))
            schedule = timing([("ink", 0, old, 1), ("ink", 0, line, 3)])
            r = Replay(stage, schedule, np.zeros(shape, np.uint8))
            r.advance(schedule[0][0, 1])
            before = r.mask.copy()
            h = History(r.mask)
            q = make_trial(line, shape, 27)
            h.begin(q)
            self.assertEqual(h.draw(0), tuple(q[0]))
            self.assertEqual(h.changed, 0)
            previous = before
            for t in (.23, .39, .53, .78, 1.):
                tip = h.draw(t)
                self.assertEqual(tip, h.draw(t))
                self.assertTrue(np.all(r.mask >= previous))
                self.assertTrue(np.any(r.mask != previous))
                self.assertEqual(h.changed, np.count_nonzero(r.mask != before))
                previous = r.mask.copy()
            self.assertEqual(tip, tuple(q[-1]))
            np.testing.assert_array_equal(r.mask, np.maximum(before, rasterize([q], shape)))
            n = h.changed
            self.assertGreater(n, 0)
            self.assertEqual(h.undo(), n)
            self.assertEqual(h.changed, 0)
            np.testing.assert_array_equal(r.mask, before)
            self.assertEqual(h.redo(), n)
            self.assertEqual(h.changed, n)
            np.testing.assert_array_equal(r.mask, previous)
            self.assertEqual(h.undo(), n)
            np.testing.assert_array_equal(r.mask, before)
            h.discard()
            self.assertEqual(h.redo(), 0)
            r.advance(1.)
            fresh = Replay(stage, schedule, np.zeros(shape, np.uint8))
            fresh.advance(1.)
            np.testing.assert_array_equal(r.mask, fresh.mask)

    def test_partial_redo_and_discard(self):
        mask = np.zeros((28, 160), np.uint8)
        h = History(mask)
        line = np.array([[4., 14., .6], [154., 14., 1.4]])
        h.begin(line)
        np.testing.assert_allclose(h.draw(.5), (79., 14., 1.))
        self.assertTrue(mask[14, 79] and not mask[:, 82:].any())
        partial = mask.copy()
        self.assertGreater(h.undo(), 0)
        self.assertEqual(h.undo(), 0)
        h.redo()
        self.assertEqual(h.redo(), 0)
        np.testing.assert_array_equal(mask, partial)
        h.draw(1.)
        np.testing.assert_array_equal(mask, rasterize([line], mask.shape))
        h.discard()
        self.assertFalse(mask.any())
        self.assertEqual(h.changed, 0)

    def test_local_snapshot_and_clipping(self):
        canvas = np.full((675, 1050), 101, np.uint8)
        mask = canvas[1:-1, 1:-1]
        h = History(mask)
        q = make_trial([[-2, -3, 2], [1052, 679, 3]], mask.shape, 99)
        h.begin(q)
        self.assertLess(sum(saved.nbytes for _, saved in h._blocks), mask.nbytes // 4)
        for t in np.linspace(0, 1, 21):
            x, y, _ = h.draw(t)
            self.assertTrue(0 <= x < mask.shape[1] and 0 <= y < mask.shape[0])
        self.assertTrue(np.all(canvas[[0, -1], :] == 101))
        self.assertTrue(np.all(canvas[:, [0, -1]] == 101))
        self.assertEqual(h.changed, np.count_nonzero(canvas != 101))
        h.undo()
        self.assertTrue(np.all(canvas == 101))

    def test_variable_pressure_and_overlaps(self):
        rng = np.random.default_rng(372)
        for n in range(1, 15):
            with self.subTest(samples=n):
                base = rng.integers(0, 256, size=(57, 81), dtype=np.uint8)
                path = rng.uniform((0, 0, .2), (80, 56, 5), (n, 3))
                path[0, :2] = path[-1, :2]
                q = make_trial(path, base.shape, n)
                expected = base.copy()
                dab(expected, q[0], q[0])
                for a, b in zip(q, q[1:]):
                    dab(expected, a, b)
                mask = base.copy()
                h = History(mask)
                h.begin(q)
                for t in np.linspace(0, 1, 17):
                    h.draw(t)
                np.testing.assert_array_equal(mask, expected)
                self.assertEqual(h.undo(), np.count_nonzero(expected != base))
                np.testing.assert_array_equal(mask, base)
                h.redo()
                np.testing.assert_array_equal(mask, expected)
                h.undo()
                np.testing.assert_array_equal(mask, base)

    def test_saturated_or_invalid(self):
        mask = np.full((8, 8), 255, np.uint8)
        h = History(mask)
        for invalid in ([], [[0, 1]], [[0, np.inf, 1]], [[4, 1, -1]]):
            with self.assertRaises(ValueError):
                h.begin(invalid)
        h.begin([[2, 2, 1], [5, 5, 2]])
        h.draw(.6)
        for invalid in (.5, 1.1, np.nan):
            with self.assertRaises(ValueError):
                h.draw(invalid)
        self.assertEqual(h.changed, 0)
        self.assertEqual(h.undo(), 0)
        self.assertEqual(h.redo(), 0)
        self.assertTrue(np.all(mask == 255))


if __name__ == "__main__":
    unittest.main()
