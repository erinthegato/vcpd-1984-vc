"""Tests for vc_modkit. Run:  python -m unittest test_vc_modkit -v"""
import struct
import tempfile
import unittest
from pathlib import Path

import vc_modkit as mk


def make_game(root):
    g = Path(root) / "gtavc"
    for d in ("data", "text", "models"):
        (g / d).mkdir(parents=True)
    (g / "data" / "main.scm").write_bytes(b"\x02\x00" + b"\0" * 30)
    mk.gxt_save(g / "text" / "american.gxt", [
        ("MAIN", {"FEM_OK": "OK", "ABC": "Hello"}),
        ("COL1", {"COL1_A": "Mission text"}),
    ])
    # gta3.img with two files: police.txd (1 sector) and cop.dff (2 sectors)
    img = b"P" * mk.SECTOR + b"C" * (2 * mk.SECTOR)
    (g / "models" / "gta3.img").write_bytes(img)
    mk.dir_save(g / "models" / "gta3.dir", [[0, 1, "police.txd"], [1, 2, "cop.dff"]])
    return g


class Tests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = Path(self.t.name)
        self.g = make_game(self.root)
        self.out = self.root / "bk"

    def tearDown(self):
        self.t.cleanup()

    def test_check(self):
        self.assertEqual(mk.main(["check", str(self.g)]), 0)

    def test_gxt_round_trip_and_sorted(self):
        tables = mk.gxt_load(self.g / "text" / "american.gxt")
        self.assertEqual(tables[0][1]["ABC"], "Hello")
        self.assertEqual(tables[1], ("COL1", {"COL1_A": "Mission text"}))
        data = (self.g / "text" / "american.gxt").read_bytes()
        # MAIN TKEY names must be in sorted order (the game binary-searches them)
        main_off = struct.unpack_from("<I", data, 8 + 8)[0]
        n = struct.unpack_from("<I", data, main_off + 4)[0] // 12
        names = [data[main_off + 8 + i * 12 + 4: main_off + 8 + i * 12 + 12].rstrip(b"\0") for i in range(n)]
        self.assertEqual(names, sorted(names))

    def test_gxt_add(self):
        keys = self.root / "keys.txt"
        keys.write_text("# comment\nVP_ON = On duty~n~L + Up: MDT\nABC = Changed\n", encoding="utf-8")
        mk.main(["gxt-add", str(self.g), str(keys), "--out", str(self.out)])
        tables = mk.gxt_load(self.g / "text" / "american.gxt")
        self.assertEqual(tables[0][1]["VP_ON"], "On duty~n~L + Up: MDT")
        self.assertEqual(tables[0][1]["ABC"], "Changed")
        self.assertEqual(tables[1][1]["COL1_A"], "Mission text")   # other tables untouched
        self.assertTrue(list(self.out.glob("*.zip")))

    def test_gxt_rejects_long_key(self):
        keys = self.root / "keys.txt"
        keys.write_text("TOOLONGKEY = x\n")
        with self.assertRaises(SystemExit):
            mk.main(["gxt-add", str(self.g), str(keys), "--out", str(self.out)])

    def test_img_get_and_put_bigger(self):
        mk.main(["img-get", str(self.g), "POLICE.TXD", str(self.root / "x")])
        self.assertEqual((self.root / "x" / "police.txd").read_bytes(), b"P" * mk.SECTOR)
        new = self.root / "police.txd"
        new.write_bytes(b"N" * (mk.SECTOR + 10))          # needs 2 sectors now
        mk.main(["img-put", str(self.g), str(new), "--out", str(self.out)])
        mk.main(["img-get", str(self.g), "police.txd", str(self.root / "y")])
        got = (self.root / "y" / "police.txd").read_bytes()
        self.assertTrue(got.startswith(b"N" * (mk.SECTOR + 10)))
        # cop.dff must be untouched
        mk.main(["img-get", str(self.g), "cop.dff", str(self.root / "z")])
        self.assertEqual((self.root / "z" / "cop.dff").read_bytes(), b"C" * 2 * mk.SECTOR)
        # original gta3.dir kept, and restoring it brings back the original texture
        bak = self.g / "models" / "gta3.dir.bak"
        self.assertTrue(bak.exists())
        mk.main(["img-put", str(self.g), str(new), "--out", str(self.out)])  # second put
        (self.g / "models" / "gta3.dir").write_bytes(bak.read_bytes())
        mk.main(["img-get", str(self.g), "police.txd", str(self.root / "w")])
        self.assertEqual((self.root / "w" / "police.txd").read_bytes(), b"P" * mk.SECTOR)

    def test_img_put_unknown_name(self):
        f = self.root / "nothere.txd"
        f.write_bytes(b"x")
        with self.assertRaises(SystemExit):
            mk.main(["img-put", str(self.g), str(f)])

    def test_install_and_restore(self):
        new = self.root / "mod.scm"
        new.write_bytes(b"\x02\x00MOD")
        mk.main(["install", str(self.g), str(new), "--out", str(self.out)])
        self.assertEqual((self.g / "data" / "main.scm").read_bytes(), b"\x02\x00MOD")
        z = sorted(self.out.glob("*.zip"))[0]
        mk.main(["restore", str(self.g), str(z)])
        self.assertTrue((self.g / "data" / "main.scm").read_bytes().startswith(b"\x02\x00\0"))

    def test_install_rejects_source_text(self):
        txt = self.root / "mod.txt"
        txt.write_text("{$VERSION 3.1}")
        with self.assertRaises(SystemExit):
            mk.main(["install", str(self.g), str(txt)])


class AudioTests(unittest.TestCase):
    def test_audio_info_and_list(self):
        import io, contextlib
        with tempfile.TemporaryDirectory() as d:
            g = make_game(d)
            (g / "audio").mkdir()
            fmt = struct.pack("<HHIIHH", 1, 1, 22050, 44100, 2, 16)
            wav = b"RIFF" + struct.pack("<I", 36) + b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", 0)
            (g / "audio" / "bust_01.wav").write_bytes(wav)
            (g / "audio" / "mob_01a.mp3").write_bytes(b"ID3" + b"\0" * 20)
            self.assertEqual(mk.audio_info(g / "audio" / "bust_01.wav"), "wav PCM 22050 Hz 1 ch 16-bit")
            self.assertEqual(mk.audio_info(g / "audio" / "mob_01a.mp3"), "mp3")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(mk.main(["audio-list", str(g)]), 0)
            self.assertIn("2 file(s)", out.getvalue())



class ScmSizeTests(unittest.TestCase):
    def test_scm_sizes(self):
        import struct
        # variables segment, models segment, mission segment with 2 missions
        seg1 = b"\x02\x00\x01" + struct.pack("<i", 16) + b"\0" * 9
        seg2 = b"\x02\x00\x01" + struct.pack("<i", 32) + b"\0" * 9
        main_size = 32 + 28 + 100
        seg3 = (b"\x02\x00\x01" + struct.pack("<i", 32 + 28) + b"\0"
                + struct.pack("<iihh", main_size, 300, 2, 0) + struct.pack("<ii", main_size, main_size + 300))
        data = seg1 + seg2 + seg3 + b"\0" * 100 + b"\0" * 300 + b"\0" * 250 + b"FOOTER" * 20
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "main.scm"
            p.write_bytes(data)
            info = mk.scm_layout(p)
            # the footer after the last mission makes its size an estimate (at most "largest")
            self.assertEqual((info["main_size"], info["largest"], info["count"], info["sizes"]),
                             (main_size, 300, 2, [300, 300]))
            self.assertTrue(info["last_is_estimate"])
            self.assertEqual(mk.main(["scm-sizes", str(p)]), 0)


def fake_scm(var_bytes=16, main_code=b"MAINCODE", missions=(b"M1" * 10, b"M2" * 5)):
    import struct
    seg1 = b"\x02\x00\x01" + struct.pack("<i", 7 + var_bytes) + b"\0" * var_bytes
    seg2_at = len(seg1)
    seg2 = b"\x02\x00\x01" + struct.pack("<i", seg2_at + 16) + b"\0" * 9
    seg3_at = seg2_at + len(seg2)
    n = len(missions)
    code_at = seg3_at + 20 + 4 * n
    main_size = code_at + len(main_code)
    offs, pos = [], main_size
    for m in missions:
        offs.append(pos)
        pos += len(m)
    seg3 = (b"\x02\x00\x01" + struct.pack("<i", code_at) + b"\0"
            + struct.pack("<iihh", main_size, max(map(len, missions)), n, 0)
            + b"".join(struct.pack("<i", o) for o in offs))
    return seg1 + seg2 + seg3 + main_code + b"".join(missions)


class SaveCompatTests(unittest.TestCase):
    def check(self, old, new):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.scm", Path(d) / "b.scm"
            a.write_bytes(old)
            b.write_bytes(new)
            return mk.save_compat(a, b)

    def test_mission_changes_keep_saves(self):
        self.assertEqual(self.check(fake_scm(), fake_scm(missions=(b"X" * 99, b"Y" * 3))), [])

    def test_main_or_variables_or_count_break_saves(self):
        self.assertTrue(self.check(fake_scm(), fake_scm(main_code=b"MAINCODF")))
        self.assertTrue(self.check(fake_scm(), fake_scm(var_bytes=20)))
        self.assertTrue(self.check(fake_scm(), fake_scm(missions=(b"A", b"B", b"C"))))

if __name__ == "__main__":
    unittest.main()
