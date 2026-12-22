"""No Blender, game data or DXC required."""
from io import BytesIO
from types import SimpleNamespace as NS
import importlib
from pathlib import Path
import struct
import sys
import tempfile
import types
import unittest

import numpy as np

pkg = types.ModuleType("hybrid_tests")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules[pkg.__name__] = pkg
base = pkg.__name__ + ".modules.mesh."
codec = importlib.import_module(base + "re4_hybrid")
writer = importlib.import_module(base + "file_re_mesh")
parser = importlib.import_module(base + "re_mesh_parse")
materials = importlib.import_module(base + "re4_materials")


class HybridTests(unittest.TestCase):
    def test_four_slot_overflow_and_marker(self):
        ids = np.array([[0, 255, 1023, 0, 0, 0, 0, 0],
                        [0, 1, 2, 191, 0, 0, 0, 0]])
        active = np.array([[True]*3 + [False]*5, [True]*4 + [False]*4])
        self.assertIsNone(codec.check_four(ids, active))
        ids[1, 3] = 192
        self.assertIn("冲突", codec.check_four(ids, active))
        active[0, 3] = True
        self.assertIn("最多", codec.check_four(ids, active))

    def test_four_slot_shader_operands(self):
        compiler = importlib.import_module(base + "hybrid_mmtr.compiler")
        def wave(i):
            return f"  %x{i} = call i32 @dx.op.waveReadLaneFirst.i32(i32 118, i32 %{i})"
        ir = "\n".join([f"  %{i} = arg" for i in range(4)] +
                       [wave(i) for i in (0, 1, 2, 3, 0)])
        code = compiler.patch(ir, False, four=True)
        self.assertIn("%wide = icmp uge i32 %3, 192", code)
        self.assertEqual(code.count("select i1 %wide"), 4)
        with self.assertRaises(ValueError):
            compiler.patch(ir, False)
        with self.assertRaises(ValueError):
            compiler.patch(ir + "\n" + wave(2), False, four=True)

    def test_delayed_four_slot_vertex_input(self):
        compiler = importlib.import_module(base + "hybrid_mmtr.compiler")
        def load(i, channel):
            return (f"  %{i} = call i32 @dx.op.loadInput.i32(i32 4, i32 4, "
                    f"i32 0, i8 {channel}, i32 undef)")
        rows = ["; INDEX 0 xyzw 4", load(1, 0), load(2, 2), load(3, 3),
                "  %4 = add i32 %1, %2", "  br label %5", "; <label>:5",
                load(6, 1), "  %7 = add i32 %6, %3"]
        code = compiler.patch("\n".join(rows), True, four=True)
        self.assertLess(code.index("%wide ="), code.index("  br label"))
        self.assertIn("%4 = add i32 %decoded0, %decoded2", code)
        self.assertIn("%7 = add i32 %decoded1, %decoded3", code)
        self.assertIn(load(6, 1), code)
        with self.assertRaisesRegex(ValueError, "Missing"):
            compiler.patch("\n".join(rows[:7]), True, four=True)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            compiler.patch("\n".join(rows + [load(8, 0)]), True, four=True)

    def test_four_slot_registry(self):
        verified = importlib.import_module(base + "hybrid_mmtr.verified")
        for source, packed in verified.FOUR_TEMPLATES.items():
            self.assertIn(source, verified.FOUR_DIGESTS)
            self.assertNotIn(source, verified.KNOWN)
            self.assertIn(packed, verified.FOUR_DIGESTS)
            self.assertIn(packed, verified.KNOWN)

    def test_mixed_stream(self):
        ids = np.array([[0, 255, 2, 3, 4, 5, 6, 7],
                        [256, 511, 512, 1023, 0, 255, 0, 0]], dtype="<u2")
        weights = np.array([[31] * 7 + [38], [40] * 5 + [55, 0, 0]])
        stream = BytesIO()
        writer.WriteToWeightBuffer(stream, weights / 255, ids, hybrid=True)
        data = stream.getvalue()
        self.assertEqual(data[:8], bytes(ids[0].tolist()))
        self.assertEqual(struct.unpack_from("<II", data, 16),
                         (0xc0000000 | 256 | 511 << 10 | 512 << 20,
                          0xc0000000 | 1023 | 255 << 20))
        actual, w = parser.ReadWeightBuffer(data, {"RE4Hybrid"})
        np.testing.assert_array_equal(actual, ids)
        np.testing.assert_allclose(np.array(w) * 255, weights)

    def test_legacy_collision(self):
        ids = np.array([[1, 2, 3, 200, 4, 5, 6, 255]])
        w = np.array([[10, 20, 30, 40, 50, 60, 35, 10]], dtype="u1")
        packed, out = codec.encode(ids, w)
        self.assertFalse(codec.marked(packed).any())
        self.assertCountEqual(zip(ids[0], w[0]), zip(packed[0], out[0]))

    def test_all_slots(self):
        ids = np.random.default_rng(21).integers(0, 1024, (1024, 8))
        ids[:, 0] = np.arange(1024)
        ids[:, 6:] = 0
        weights = np.tile([5, 10, 15, 20, 30, 175, 0, 0], (1024, 1))
        packed, w = codec.encode(ids, weights)
        np.testing.assert_array_equal(codec.decode(packed, w), ids)
        np.testing.assert_array_equal(weights, w)

    def test_overflow(self):
        for index, count in [(1024, 1), (256, 7)]:
            with self.assertRaises(ValueError):
                codec.encode(np.array([[index] + [1] * 7]),
                             np.array([[1] * count + [0] * (8 - count)]))

    def test_palette(self):
        names = [str(i) for i in range(300)]
        ids = np.array([[299, 1, 2, 3, 4, 5, 6, 7], [298] + [0] * 7])
        part = NS(weightIndicesList=ids, weightList=ids > 0, materialIndex=0)
        mesh = NS(skeleton=NS(weightedBones=names.copy()), materialNameList=["cloth"],
                  mainMeshLODList=[NS(visconGroupList=[NS(subMeshList=[part])])])
        self.assertEqual(codec.prepare(mesh, names), {"cloth"})
        self.assertTrue((part.weightIndicesList[0] < 256).all())
        np.testing.assert_array_equal(np.array(mesh.skeleton.weightedBones)[part.weightIndicesList],
                                      np.array(names)[ids])

    def test_bad_material_cannot_replace_mesh(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "natives/STM"
            root.mkdir(parents=True)
            dest = root / "test.mesh.221108797"
            dest.write_bytes(b"good")
            (root / "test.mdf2.32").write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                materials.export_bundle(dest, None, {"cloth"}, self.fail)
            self.assertEqual(dest.read_bytes(), b"good")

    def test_resource_escape(self):
        with self.assertRaises(ValueError):
            materials.resource(Path.cwd(), "../escape.mmtr")


if __name__ == "__main__":
    unittest.main()
