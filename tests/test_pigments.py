import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import cv, np
from pigments import build


def part(name, material="skin", subject="A", role="body", **colors):
    return dict(name=name, subject=subject, material=material, role=role, after=[], **colors)


class PigmentTests(unittest.TestCase):
    def check_layers(self, z, ink, layers, palette):
        self.assertEqual(set(palette), set(np.unique(z)))
        json.dumps(palette, allow_nan=False)
        self.assertEqual(set(layers), {"base", "shadow", "deep", "light"})
        for k, swatches in palette.items():
            self.assertIs(type(k), int)
            self.assertEqual(set(swatches), set(layers))
            for color in swatches.values():
                self.assertIs(type(color), list)
                self.assertEqual(len(color), 3)
                self.assertTrue(all(type(x) is int and 0 <= x <= 255 for x in color))
        for key, mask in layers.items():
            self.assertEqual(mask.shape, z.shape)
            self.assertEqual(mask.dtype, np.bool_)
            if key != "base":
                self.assertFalse(mask[ink >= 32].any())
        self.assertTrue(layers["base"].all())
        self.assertFalse((layers["deep"] & ~layers["shadow"]).any())
        self.assertFalse((layers["shadow"] & layers["light"]).any())

    def test_real_tints_nested_shapes_and_no_ink(self):
        # Reflected purple in the shadows and a warm glint, not gray overlays.
        base, shadow, deep, light = [219, 162, 133], [141, 94, 143], [71, 54, 99], [255, 239, 203]
        z = np.zeros((128, 160), np.uint8)
        ink = np.zeros_like(z)
        rgb = np.full((*z.shape, 3), base, np.uint8)
        rgb[45:113, 24:144] = shadow
        rgb[62:92, 58:112] = deep
        rgb[8:28, 60:119] = light
        ink[:, 17:20] = 255
        rgb[:, 16:21] = 0  # thin fringe is outside the nominal ink
        for style in ("clean", "soft", "paper"):
            layers, palette = build(rgb, z, {0: part("face")}, ink, {"style": style})
            self.check_layers(z, ink, layers, palette)
            self.assertEqual(palette[0], dict(base=base, shadow=shadow, deep=deep, light=light))
            self.assertTrue(layers["shadow"][48:109, 28:140].all())
            self.assertTrue(layers["deep"][66:88, 62:109].all())
            self.assertTrue(layers["light"][11:25, 64:116].all())
            self.assertFalse(layers["shadow"][:, :22].any())
            self.assertFalse(layers["light"][34:].any())

    def test_small_lit_part_unifies_cast_shadow_not_background_or_other_subject(self):
        z = np.repeat(np.array([[1, 2, 2, 2, 3, 0]], np.uint8), 24, 1).repeat(80, 0)
        ink = np.zeros_like(z)
        colors = np.array([[71, 130, 161], [231, 174, 149], [128, 85, 84], [90, 50, 40]], np.uint8)
        parts = {1: part("hand"), 2: part("arm", role="contact"), 3: part("face", subject="B"),
                 0: part("wall", material="plaster", role="background")}
        layers, palette = build(colors[z], z, parts, ink, {})
        self.check_layers(z, ink, layers, palette)
        self.assertEqual(palette[1]["base"], colors[1].tolist())
        self.assertEqual(palette[1]["base"], palette[2]["base"])
        self.assertEqual(palette[2]["shadow"], colors[2].tolist())
        for key in (0, 3):
            self.assertEqual(palette[key]["base"], colors[key].tolist())
        np.testing.assert_array_equal(layers["shadow"], z == 2)
        self.assertFalse(layers["deep"].any())
        self.assertFalse(layers["light"].any())

    def test_manual_pigments_base_shared_local_tints_and_conflict(self):
        z = np.zeros((64, 72), np.uint8)
        z[:, 36:] = 255
        rgb = np.full((*z.shape, 3), 160, np.uint8)
        rgb[40:] = 90
        ink = np.zeros_like(z)
        parts = {255: part("hand", base="#a0A0a0", shadow="#734851", deep="#4e223e", light="#ffc489"),
                 0: part("arm")}
        layers, palette = build(rgb, z, parts, ink, {})
        self.check_layers(z, ink, layers, palette)
        self.assertEqual(palette[255], dict(base=[160]*3, shadow=[115, 72, 81],
                                            deep=[78, 34, 62], light=[255, 196, 137]))
        self.assertEqual(palette[0]["base"], palette[255]["base"])
        self.assertEqual(palette[0]["shadow"], [90]*3)
        self.assertTrue(layers["shadow"][43:].all())
        parts[0]["base"] = "#aaaaaa"
        with self.assertRaisesRegex(ValueError, "conflicting"):
            build(rgb, z, parts, ink, {})

    def test_paper_grain_no_dots_and_joined_gaps(self):
        z = np.zeros((180, 210), np.uint8)
        ink = np.zeros_like(z)
        noise = np.random.default_rng(19).integers(-8, 9, size=(*z.shape, 3))
        rgb = (noise + 146).astype(np.uint8)
        rgb[2::11, 2::13] = 0
        rgb[7::11, 7::13] = 255
        rgb[18:62, 30:180] = 212
        rgb[19:61, 88] = 146
        rgb[105:157, 30:180] = 88
        rgb[105:157, 106] = 146
        layers, palette = build(rgb, z, {0: part("cloth")}, ink, {"style": "paper"})
        self.check_layers(z, ink, layers, palette)
        for key in ("shadow", "light"):
            n, _ = cv.connectedComponents(layers[key].astype(np.uint8))
            self.assertEqual(n, 2)
        self.assertTrue(layers["light"][30:57, 88].all())
        self.assertTrue(layers["shadow"][110:150, 106].all())
        self.assertFalse(layers["deep"].any())

    def test_flat_cast_shadow_has_no_blurred_second_band(self):
        z = np.zeros((96, 96), np.uint8)
        rgb = np.full((*z.shape, 3), 220, np.uint8)
        rgb[8:22, 8:22] = 20
        layers, palette = build(rgb, z, {0: part("panel")}, z, {"style": "paper"})
        self.assertEqual(palette[0]["shadow"], [20]*3)
        self.assertEqual(int(layers["shadow"].sum()), 14**2)
        self.assertFalse(layers["deep"].any())

    def test_ink_only_and_tiny_materials_do_not_invent_lighting(self):
        z = np.array([[0, 99, 42]], np.uint8)
        ink = np.array([[255, 0, 128]], np.uint8)
        rgb = np.array([[[0, 0, 0], [81, 154, 77], [71, 55, 34]]], np.uint8)
        parts = {0: part("line", "ink"), 99: part("leaf", "leaf"),
                 42: part("line2", "wood", base="#694244")}
        layers, palette = build(rgb, z, parts, ink, {})
        self.check_layers(z, ink, layers, palette)
        self.assertEqual(palette[99]["base"], [81, 154, 77])
        self.assertEqual(palette[42]["base"], [105, 66, 68])
        for key in ("shadow", "deep", "light"):
            self.assertFalse(layers[key].any())
