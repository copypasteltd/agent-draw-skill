"""Camera geometry and rendering on synthetic pages, without project I/O."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from core import Image, cv, np
from studio_view import transform, view_matrix


class StudioViewTests(unittest.TestCase):
    def test_overview_matches_pillow_even_with_an_edge_focus(self):
        rng = np.random.default_rng(78)
        for h, w, out in [(181, 321, (158, 88)), (321, 181, (324, 574)), (125, 125, (125, 125))]:
            page = rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)
            expected = np.array(Image.fromarray(page).resize(out, Image.Resampling.BICUBIC))
            mat = view_matrix((h, w), out, 1, .9, .15, 0, (0, h - 1))
            self.assertEqual(mat.shape, (2, 3))
            self.assertEqual(mat.dtype, np.float64)
            np.testing.assert_allclose(mat @ [-.5, -.5, 1], (-.5, -.5), atol=1e-10)
            np.testing.assert_allclose(mat @ [w - .5, h - .5, 1], np.array(out) - .5)
            actual = transform(page, out, mat)
            np.testing.assert_array_equal(actual, expected)
            self.assertTrue(actual.flags.writeable)
            self.assertFalse(np.shares_memory(actual, page))

    def test_pan_limits_and_subpixel_centres(self):
        shape, out = (160, 240), (360, 240)
        for cx, cy in [(0, 1), (.21, .15), (.49231, .713), (1, 0)]:
            zoom = 2.3
            mat = view_matrix(shape, out, zoom, cx, cy, 0)
            left, top = np.clip(np.array([cx, cy]) * zoom - .5, 0, zoom - 1) * out
            np.testing.assert_allclose(mat @ [-.5, -.5, 1], (-left - .5, -top - .5))
            page = np.full((*shape, 3), [19, 205, 131], np.uint8)
            frame = transform(page, out, mat)
            self.assertTrue((frame == [19, 205, 131]).all())

    def test_clockwise_and_no_motion_for_an_already_safe_focus(self):
        for angle in (-21., 0., 14.):
            mat = view_matrix((181, 321), (321, 181), 1.8, .5, .5, angle)
            np.testing.assert_allclose(mat @ [160, 90, 1], (160, 90))
            delta = mat @ [187, 90, 1] - (160, 90)
            self.assertAlmostEqual(np.linalg.norm(delta), 27 * 1.8)
            self.assertAlmostEqual(np.degrees(np.arctan2(delta[1], delta[0])), angle)
            safe = view_matrix((181, 321), (321, 181), 1.8, .5, .5, angle, (187, 90))
            np.testing.assert_array_equal(safe, mat)

    def test_rotated_focus_stays_visible_even_across_the_page(self):
        for h, w in [(144, 256), (256, 144), (80, 480), (480, 80)]:
            out = (w // 2, h // 2)
            for angle in (-17., 0., 12.):
                for zoom in (1., 1.02, 1.85, 3.):
                    for x, y in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w / 2, 1)]:
                        mat = view_matrix((h, w), out, zoom, 1 - x / w, 1 - y / h, angle, (x, y))
                        p = mat @ [x, y, 1]
                        self.assertTrue((p > -.5).all() and (p < np.array(out) - .5).all(), p)
                        mid = (np.array(out) - 1) / 2
                        centre = cv.invertAffineTransform(mat) @ [*mid, 1]
                        self.assertTrue((centre >= 0).all() and (centre < (w, h)).all(), centre)

    def test_interpolated_motion_is_continuous_at_full_page(self):
        shape = (600, 270)
        out = (216, 480)
        for a in (-.00001, .00001):
            mat = view_matrix(shape, out, 1.0000001, 0., .8, a, (269, 599))
            full = view_matrix(shape, out, 1., .5, .5, 0)
            for p in ([0, 0, 1], [269, 599, 1]):
                np.testing.assert_allclose(mat @ p, full @ p, atol=.001)

    def test_shrinking_a_rotated_page_does_not_alias_single_pixel_patterns(self):
        checks = (np.indices((256, 400)).sum(0) % 2).astype(np.uint8) * 255
        page = np.repeat(checks[:, :, None], 3, axis=2)
        out = (100, 64)
        mat = view_matrix(checks.shape, out, 1.05, .5, .5, -16.)
        frame = transform(page, out, mat)
        np.testing.assert_allclose(frame[16:-16, 25:-25], 127.5, atol=2)

    def test_rendered_ink_and_cursor_use_identical_coordinates(self):
        for h, w in [(301, 183), (183, 301)]:
            page = np.full((h, w, 3), 255, np.uint8)
            x, y = w // 3, h // 4
            cv.circle(page, (x, y), 2, (239, 31, 19), -1, cv.LINE_AA)
            out = (w + 61, h + 99)
            for angle in (-19., 0., 15.):
                mat = view_matrix((h, w), out, 2.4, .72, .77, angle, (x, y))
                frame = transform(page, out, mat)
                self.assertEqual(frame.shape, (out[1], out[0], 3))
                self.assertEqual(frame.dtype, np.uint8)
                mass = cv.moments(cv.subtract(frame[:, :, 0], frame[:, :, 1]))
                centre = [mass['m10'] / mass['m00'], mass['m01'] / mass['m00']]
                np.testing.assert_allclose(centre, mat @ [x, y, 1], atol=.2)

    def test_real_paper_edge_and_soft_shadow_not_extruded_pixels(self):
        h, w = 130, 192
        page = np.full((h, w, 3), [240, 248, 255], np.uint8)
        page[:, :4] = page[:, -4:] = page[:4] = page[-4:] = [225, 16, 33]
        out = (3 * w, 3 * h)
        for angle in (-16., 16.):
            mat = view_matrix((h, w), out, 1, .5, .5, angle)
            frame = transform(page, out, mat)
            self.assertTrue((frame[180, 275] == page[50, 60]).all())
            # Probe perpendicular to the same physical paper edge at three depths.
            row = h // 4 if angle > 0 else 3 * h // 4
            def sample(signed_distance):
                x, y = np.rint(mat @ [-.5 + signed_distance / 3, row, 1]).astype(int)
                self.assertTrue(0 <= x < out[0] and 0 <= y < out[1])
                return frame[y, x]
            ink, near, far = sample(6), sample(-2), sample(-12)
            np.testing.assert_array_equal(ink, [225, 16, 33])
            self.assertEqual(np.ptp(far), 0)
            self.assertEqual(np.ptp(near), 0)
            self.assertTrue(110 < near[0] < far[0] < 240)


if __name__ == '__main__':
    unittest.main()
