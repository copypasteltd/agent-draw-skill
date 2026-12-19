"""Synthetic invariants for subject passes, visible seams, and pressure replay."""
import json
import sys
import unittest
from itertools import groupby
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import np
from ink import rasterize
from pen_order import arrange
from strokes import Replay, timing


def part(subject, role="body", *deps):
    return dict(subject=subject, role=role, material="ink", after=list(deps), name=subject)


def line(x, y, end):
    return np.array([[x, y, .8], [end, y, .8]], dtype=np.float32)


class PenOrderTests(unittest.TestCase):
    def test_passes_override_distance_and_occlusion(self):
        z = np.zeros((160, 320), np.uint8)
        z[:, :170], z[:, 170:210], z[:, 210:260], z[:, 260:290] = 1, 2, 3, 4
        parts = {0: part("sky", "background"), 3: part("A", "ornament"),
                 4: part("B", "prop"), 1: part("A"), 2: part("A", "contact")}
        paths = [line(3, 3, 9), line(220, 20, 250), line(300, 90, 315),
                 line(265, 90, 282), line(180, 42, 200), line(70, 20, 97),
                 line(150, 140, 12)]
        actions, meta = arrange(paths, z, list(parts), parts)
        self.assertEqual([a[1] for a in actions], [1, 2, 1, 1, 3, 4, 0])
        self.assertEqual([m["tier"] for m in meta[:5]],
                         ["contour", "contact", "structure", "detail", "ornament"])
        self.assertEqual([m["tier_rank"] for m in meta[:5]], list(range(5)))
        self.assertEqual([m["round"] for m in meta[:5]], list(range(1, 6)))
        self.assertEqual([m["source_index"] for m in meta], [6, 4, 5, 0, 1, 3, 2])
        self.assertEqual(actions[0][2][0, 0], 12)
        self.assertEqual(len(json.loads(json.dumps(meta, allow_nan=False))), len(actions))
        for (kind, key, q, weight), m in zip(actions, meta):
            self.assertEqual((kind, m["subject"]), ("ink", parts[key]["subject"]))
            self.assertIs(type(weight), float)
            self.assertTrue(np.isfinite(weight) and weight > 0)
            self.assertEqual(q.dtype, np.float32)

    def test_tightly_masked_interior_does_not_outrank_silhouette(self):
        z = np.zeros((420, 420), np.uint8)
        z[20:40, 20:55] = 1
        tiny = line(25, 30, 50)
        outline = line(40, 380, 340)
        actions, meta = arrange([tiny, outline], z, [1, 0], {1: part("A"), 0: part("A")})
        self.assertEqual([a[1] for a in actions], [0, 1])
        self.assertEqual([m["tier"] for m in meta], ["contour", "structure"])

    def test_turns_and_pressure_affect_duration_not_geometry(self):
        z = np.zeros((120, 120), np.uint8)
        straight = line(10, 8, 90)
        loaded = line(10, 14, 90)
        loaded[:, 2] = 2
        bent = np.array([[10, 30, .8], [50, 30, .8], [50, 70, .8]], np.float32)
        paths = [straight, loaded, bent]
        actions, meta = arrange(paths, z, [0], {0: part("A")})
        weights = {m["source_index"]: a[3] for m, a in zip(meta, actions)}
        self.assertGreater(min(weights[1], weights[2]), weights[0])
        for m, (_, _, q, _) in zip(meta, actions):
            p = paths[m["source_index"]]
            self.assertTrue(np.array_equal(p, q) or np.array_equal(p, q[::-1]))

    def test_dependencies_constrain_entire_subject_and_all_passes(self):
        z = np.repeat(np.arange(4, dtype=np.uint8), 60)[None].repeat(120, axis=0)
        parts = {3: part("prop", "prop", 1), 2: part("prop", "prop", 3),
                 1: part("hand", "contact", 0), 0: part("hand")}
        paths = [line(60*i+6, 30, 60*i+47) for i in range(4)] + [line(5, 60, 8)]
        actions, meta = arrange(paths, z, [2, 3, 1, 0], parts)
        self.assertEqual([a[1] for a in actions], [0, 0, 1, 3, 2])
        self.assertEqual([m["round"] for m in meta[:3]], [1, 2, 3])
        self.assertEqual([m["subject"] for m in meta], ["hand"]*3 + ["prop"]*2)

    def test_invalid_dependencies_even_with_no_ink(self):
        z = np.zeros((32, 32), np.uint8)
        for parts in ({0: part("A", "body", 9)},
                      {0: part("A", "body", 1), 1: part("A", "prop", 0)},
                      {0: part("A", "body", 2), 1: part("A"),
                       2: part("B"), 3: part("B", "body", 1)}):
            with self.subTest(parts=parts), self.assertRaises(ValueError):
                arrange([], z, list(parts), parts)
        self.assertEqual(arrange([], z, [0], {0: part("A")}), ([], []))

    def test_shared_seam_only_once_even_if_reversed(self):
        z = np.zeros((100, 100), np.uint8)
        z[:, 50:] = 1
        parts = {0: part("back", "background"), 1: part("front")}
        seam = np.array([[49 + (i//7) % 2, i, .9] for i in range(5, 94)], np.float32)
        actions, _ = arrange([seam, seam[::-1], seam[5:23]], z, [0, 1], parts)
        self.assertEqual([a[1] for a in actions], [1])
        np.testing.assert_array_equal(actions[0][2], seam)

    def test_repeated_crossing_with_sparse_input(self):
        z = np.zeros((50, 180), np.uint8)
        z[:, 38:123] = 1
        paths = [line(5, 20, 165)]
        actions, _ = arrange(paths, z, [1, 0], {0: part("A"), 1: part("B")})
        self.assertEqual([a[1] for a in actions], [0, 0, 1])
        x = np.sort(actions[-1][2][:, 0])
        np.testing.assert_allclose(x, [37.5, 122.5], atol=1)
        self.assertAlmostEqual(sum(float(np.ptp(a[2][:, 0])) for a in actions), 160, places=4)

    def test_long_stroke_not_chopped_for_mask_speckle(self):
        z = np.zeros((40, 900), np.uint8)
        z[:, 50::95] = 1
        q = np.array([[i, 15, 1] for i in range(850)], np.float32)
        actions, _ = arrange([q], z, [1, 0], {0: part("A"), 1: part("B")})
        self.assertEqual(len(actions), 1)
        np.testing.assert_array_equal(actions[0][2], q)

    def test_pressure_and_geometry_survive_replay(self):
        rng = np.random.default_rng(89)
        z = np.repeat(np.arange(6, dtype=np.uint8), 24)[None].repeat(96, axis=0)
        parts = {i: part(str(i % 3)) for i in range(6)}
        x = np.arange(3, 140, dtype=np.float32)
        for _ in range(12):
            paths = [np.column_stack((x, y + 3*np.sin(.1*x), rng.uniform(.2, 2., len(x))))
                     .astype(np.float32) for y in (10, 29, 53, 78)]
            for q in paths:
                q.flags.writeable = False
            order = rng.permutation(6).tolist()
            actions, meta = arrange(paths, z, order, parts)
            self.assertEqual([s for s, _ in groupby(m["subject"] for m in meta)], ["0", "1", "2"])
            self.assertEqual(len(actions), len(paths)*6)
            self.assertEqual(sum(len(a[2])-1 for a in actions), sum(len(q)-1 for q in paths))
            spans, points, times = timing(actions)
            self.assertTrue(np.all(np.diff(times) > 0))
            replay = Replay(2, (spans, points, times), z)
            for t in np.linspace(0, 1, 53):
                replay.advance(t)
            np.testing.assert_array_equal(replay.mask, rasterize(paths, z.shape))


if __name__ == "__main__":
    unittest.main()
