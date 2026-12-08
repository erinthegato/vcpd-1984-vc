"""Tests for the one-click installer, using a fake Sanny Builder.
Run:  python -m unittest test_install -v
"""
import importlib.util
import os
import shutil
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE_FILES = ["install.py", "vc_modkit.py", "vcpd1984_vc.txt", "vcpd_shift.txt", "vcpd_setup.txt",
                 "vcpd_spares.txt", "vcpd_text.txt",
                 "vcpd_voice.txt", "sfx_mission_names.txt"]

# What Sanny Builder 4 writes when it decompiles Vice City's main.scm
# (same layout, much shorter: the real one has 204 objects and 97 missions)
DECOMPILED = """DEFINE OBJECTS 3
DEFINE OBJECT (noname)
DEFINE OBJECT DTN_STADDOORA            // Object number -1
DEFINE OBJECT BRIBE                    // Object number -2

DEFINE MISSIONS 3
DEFINE MISSION 0 AT @INITIAL           // Initial
DEFINE MISSION 1 AT @INTRO             // Intro
DEFINE MISSION 2 AT @COKERUN           // Checkpoint Charlie


//-------------MAIN---------------
script_name 'MAIN'
declare_mission_flag $onmission
start_new_script @OTHER
start_new_script @OTHER2
load_and_launch_mission_internal 0 // Initial
:MAIN_LOOP
wait 250
jump @MAIN_LOOP
:OTHER
terminate_this_script
:OTHER2
terminate_this_script

//-------------Mission 0---------------
// Originally: Initial

:INITIAL
script_name 'INITIAL'
mission_has_finished
terminate_this_script

//-------------Mission 1---------------
// Originally: Intro

:INTRO
mission_has_finished
terminate_this_script

//-------------Mission 2---------------
// Originally: Checkpoint Charlie

:COKERUN
gosub @COKERUN_36
terminate_this_script
:COKERUN_36
$onmission = 0
mission_has_finished
return
"""

FAKE_SANNY = r'''#!/usr/bin/env python3
# Stand-in for sanny.exe: --decompile writes a small VC-style source,
# --compile checks the injected lines and includes, then writes a .scm
import sys
from pathlib import Path
args = sys.argv[1:]
mode = Path(__file__).with_name("fake_mode.txt")
fail = mode.exists() and mode.read_text().strip() == "fail"
if "--decompile" in args:
    out = Path(args[args.index("--decompile") + 2])
    out.write_text(Path(__file__).with_name("decompiled.txt").read_text())
if "--compile" in args:
    src = Path(args[args.index("--compile") + 1])
    out = Path(args[args.index("--compile") + 2])
    text = src.read_text()
    ok = ("start_new_script @VCPD_START 3 4 5 6" in text and "{$INCLUDE vcpd1984_vc.txt}" in text
          and "DEFINE MISSIONS 7" in text and "DEFINE MISSION 3 AT @VP_MISSION" in text
          and "DEFINE MISSION 4 AT @VP_SETUP" in text and "DEFINE MISSION 6 AT @VP_SPARE2" in text
          and text.rstrip().endswith("{$INCLUDE vcpd_spares.txt}")
          and all((src.parent / f).exists() for f in ("vcpd1984_vc.txt", "vcpd_shift.txt", "vcpd_setup.txt",
                                                       "vcpd_spares.txt", "vcpd_voice.txt")))
    if fail or not ok:
        (src.parent / "compile.log").write_text("Error 0033: unknown label @VP_SAY (line 812)")
    else:
        out.write_bytes(b"\x02\x00COMPILED" + text.encode()[:50])
'''


def pcm_wav(path, rate=22050, ch=1, bits=16, frames=100):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(bits // 8)
        w.setframerate(rate)
        w.writeframes(b"\0" * frames * ch * (bits // 8))


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        # a copy of the mod package
        self.pkg = root / "vcpd_vc"
        self.pkg.mkdir()
        for f in PACKAGE_FILES:
            shutil.copyfile(HERE / f, self.pkg / f)
        shutil.copytree(HERE / "voice", self.pkg / "voice")
        # a fake game folder
        self.game = root / "gtavc"
        for d in ("data", "text", "models", "audio"):
            (self.game / d).mkdir(parents=True)
        self.orig_scm = b"\x02\x00ORIGINAL-GAME-SCRIPT"
        (self.game / "data" / "main.scm").write_bytes(self.orig_scm)
        # load the copied modules
        sys.path.insert(0, str(self.pkg))
        self.mk = self._load("vc_modkit")
        self.mk.gxt_save(self.game / "text" / "american.gxt", [("MAIN", {"FEM_OK": "OK"})])
        self.orig_gxt = (self.game / "text" / "american.gxt").read_bytes()
        (self.game / "models" / "gta3.img").write_bytes(b"\0" * 2048)
        self.mk.dir_save(self.game / "models" / "gta3.dir", [[0, 1, "police.txd"]])
        for i in range(1, 29):
            pcm_wav(self.game / "audio" / f"bust_{i:02d}.wav")
        pcm_wav(self.game / "audio" / "mob_01a.wav")
        # fake sanny
        self.sanny = root / "sanny" / "sanny.py"
        self.sanny.parent.mkdir()
        self.sanny.write_text(FAKE_SANNY)
        (self.sanny.parent / "decompiled.txt").write_text(DECOMPILED)
        self.sanny.chmod(0o755)
        os.environ["VCPD_BUILD"] = str(root / "build")
        self.inst = self._load("install")
        self.inst.CONFIG.write_text(
            f"GAME_FOLDER = {self.game}\nSANNY = {self.sanny}\nVITA_FOLDER = \n")
        os.environ["VCPD_NO_PAUSE"] = "1"
        self.inputs = []
        self.inst.input = lambda prompt="": self.inputs.pop(0) if self.inputs else ""

    def tearDown(self):
        sys.path.remove(str(self.pkg))
        for m in ("vc_modkit", "install"):
            sys.modules.pop(m, None)
        self.tmp.cleanup()

    def _load(self, name):
        sys.modules.pop(name, None)
        spec = importlib.util.spec_from_file_location(name, self.pkg / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    def test_full_install_reinstall_uninstall(self):
        self.inst.main()
        scm = (self.game / "data" / "main.scm").read_bytes()
        self.assertTrue(scm.startswith(b"\x02\x00COMPILED"))
        keys = self.mk.gxt_load(self.game / "text" / "american.gxt")[0][1]
        self.assertIn("VP_ON", keys)
        cfg = self.inst.load_config()
        names = cfg["VOICE_NAMES"].split(",")
        self.assertEqual(len(names), 18)
        # unused names were used, so nothing of the game's was replaced
        self.assertFalse(any(n.startswith("bust_") for n in names))
        for n in names:
            f = self.game / "audio" / f"{n}.wav"
            self.assertTrue(f.exists(), n)
            self.assertEqual(self.mk.audio_info(f), "wav PCM 22050 Hz 1 ch 16-bit")
        voice = (self.inst.WORK / "vcpd_voice.txt").read_text()
        self.assertIn(f"load_mission_audio 1 '{names[0]}'", voice)
        self.assertIn("$VP_VOICE == 18", voice)
        self.assertTrue((self.pkg / "vcpd_originals" / "main.scm").read_bytes() == self.orig_scm)

        # reinstall uses the same names and still builds from the ORIGINAL script
        files_before = sorted(p.name for p in (self.game / "audio").iterdir())
        self.inst.main()
        self.assertEqual(self.inst.load_config()["VOICE_NAMES"], ",".join(names))
        self.assertEqual(sorted(p.name for p in (self.game / "audio").iterdir()), files_before)
        built = (self.inst.WORK / "main.txt").read_text()
        self.assertEqual(built.count("start_new_script @VCPD_START"), 1)

        # uninstall puts everything back
        self.inst.uninstall()
        self.assertEqual((self.game / "data" / "main.scm").read_bytes(), self.orig_scm)
        self.assertEqual((self.game / "text" / "american.gxt").read_bytes(), self.orig_gxt)
        for n in names:
            self.assertFalse((self.game / "audio" / f"{n}.wav").exists())
        self.assertEqual(len(list((self.game / "audio").iterdir())), 29)

    def test_copies_to_vita(self):
        vita = Path(self.tmp.name) / "vita_gtavc"
        vita.mkdir()
        self.inst.CONFIG.write_text(
            f"GAME_FOLDER = {self.game}\nSANNY = {self.sanny}\nVITA_FOLDER = {vita}\n")
        self.inst.main()
        self.assertTrue((vita / "data" / "main.scm").read_bytes().startswith(b"\x02\x00COMPILED"))
        self.assertTrue((vita / "text" / "american.gxt").exists())
        self.assertEqual(len(list((vita / "audio").iterdir())), 18)

    def test_missing_voice_files_are_skipped(self):
        # lines 16-18 not recorded yet: the other 15 still install, VP_SAY has no 16-18
        for n in ("dp_shoplift", "dp_officer", "dp_roadblock"):
            (self.pkg / "voice" / f"{n}.wav").unlink()
        self.inst.main()
        names = self.inst.load_config()["VOICE_NAMES"].split(",")
        self.assertEqual(len(names), 15)
        voice = (self.inst.WORK / "vcpd_voice.txt").read_text()
        self.assertIn("$VP_VOICE == 15", voice)
        self.assertNotIn("$VP_VOICE == 16", voice)
        # recorded later: a reinstall keeps the 15 names and adds 3 more
        shutil.copyfile(HERE / "voice" / "dp_officer.wav", self.pkg / "voice" / "dp_officer.wav")
        self.inst.main()
        again = self.inst.load_config()["VOICE_NAMES"].split(",")
        self.assertEqual(again[:15], names)
        self.assertEqual((again[15], again[16] != "", again[17] if len(again) > 17 else ""), ("", True, ""))
        voice = (self.inst.WORK / "vcpd_voice.txt").read_text()
        self.assertIn("$VP_VOICE == 17", voice)
        self.assertNotIn("$VP_VOICE == 16", voice)
        self.assertTrue((self.game / "audio" / f"{again[16]}.wav").exists())

    def test_compile_error_leaves_script_alone(self):
        (self.sanny.parent / "fake_mode.txt").write_text("fail")
        with self.assertRaises(SystemExit):
            self.inst.main()
        self.assertEqual((self.game / "data" / "main.scm").read_bytes(), self.orig_scm)

    def test_fallback_group_asks_first(self):
        # make every name "taken" except none: fill the audio folder with all valid names
        names = [l.strip() for l in (self.pkg / "sfx_mission_names.txt").read_text().splitlines()
                 if l.strip() and not l.startswith("#")]
        for n in names:
            f = self.game / "audio" / f"{n}.wav"
            if not f.exists():
                f.write_bytes((self.game / "audio" / "mob_01a.wav").read_bytes())
        self.inputs = [""]                     # say no to replacing game audio
        self.inst.main()
        self.assertNotIn("VOICE_NAMES", self.inst.load_config())
        voice = (self.inst.WORK / "vcpd_voice.txt").read_text()
        self.assertIn("voice not installed", voice)
        self.assertTrue((self.game / "data" / "main.scm").read_bytes().startswith(b"\x02\x00COMPILED"))


class PieceTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(HERE))
        os.environ["VCPD_NO_PAUSE"] = "1"
        import install
        self.inst = install

    def test_inject(self):
        out = self.inst.inject(DECOMPILED)
        lines = out.splitlines()
        # header: four more missions, defined right after the last one
        self.assertIn("DEFINE MISSIONS 7", lines)
        i = next(n for n, l in enumerate(lines) if l.startswith("DEFINE MISSION 2 AT"))
        self.assertEqual([l.split()[4] for l in lines[i + 1:i + 5]],
                         ["@VP_MISSION", "@VP_SETUP", "@VP_SPARE1", "@VP_SPARE2"])
        # MAIN: start line right under the first start_new_script, with the 4 mission numbers
        j = lines.index("start_new_script @OTHER")
        self.assertEqual(lines[j + 1], "start_new_script @VCPD_START 3 4 5 6")
        self.assertLess(out.index("{$INCLUDE vcpd1984_vc.txt}"), out.index("Mission 0"))
        # the missions go at the very end, after the last game mission, in order
        self.assertLess(out.index("//-------------Mission 2"), out.index("//-------------Mission 3"))
        self.assertLess(out.index("{$INCLUDE vcpd_shift.txt}"), out.index("{$INCLUDE vcpd_setup.txt}"))
        self.assertEqual(lines[-1], "{$INCLUDE vcpd_spares.txt}")
        self.assertEqual(out.count("{$INCLUDE"), 4)
        with self.assertRaises(ValueError):
            self.inst.inject(out)                          # already installed
        with self.assertRaises(ValueError):
            self.inst.inject(DECOMPILED.replace("//-------------Mission 0", "//---"))   # no Mission 0
        with self.assertRaises(ValueError):
            self.inst.inject(DECOMPILED.replace("DEFINE MISSIONS 3", ""))           # no header
        with self.assertRaises(ValueError):
            self.inst.inject(DECOMPILED.replace("DEFINE MISSIONS 3", "DEFINE MISSIONS 5"))  # count wrong

    def test_voice_script_skips_missing_lines(self):
        text = self.inst.voice_script([(1, "a"), (2, "b"), (17, "q")])
        self.assertIn("$VP_VOICE == 17", text)
        self.assertNotIn("$VP_VOICE == 3", text)
        self.assertEqual(self.inst.voice_script(["a", "b"]), self.inst.voice_script([(1, "a"), (2, "b")]))

    def test_mission_files_are_separate(self):
        # the mission must not jump into MAIN code and MAIN must not jump into it
        sys.path.insert(0, str(HERE))
        import script_lint
        full = Path(tempfile.mkdtemp()) / "full.txt"
        full.write_text((HERE / "vcpd1984_vc.txt").read_text() + (HERE / "vcpd_shift.txt").read_text()
                        + self.inst.voice_script([f"v{i}" for i in range(1, 19)])
                        + (HERE / "vcpd_setup.txt").read_text() + (HERE / "vcpd_spares.txt").read_text())
        problems, *_ = script_lint.lint(str(full), str(HERE / "vcpd_text.txt"))
        self.assertEqual(problems, [])
        bad = Path(full.parent) / "bad.txt"
        bad.write_text(full.read_text() + "\n//-------------Mission X---------------\n:VP_X\njump @VP_IDLE\n")
        problems, *_ = script_lint.lint(str(bad), str(HERE / "vcpd_text.txt"))
        self.assertTrue(any("another part" in p for p in problems))

    def test_convert_wav(self):
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d) / "x.wav"
            self.inst.convert_wav(HERE / "voice" / "dp_108.wav", dst, 22050, 2, 8)
            with wave.open(str(dst)) as w:
                self.assertEqual((w.getframerate(), w.getnchannels(), w.getsampwidth()), (22050, 2, 1))
                with wave.open(str(HERE / "voice" / "dp_108.wav")) as s:
                    self.assertAlmostEqual(w.getnframes() / 22050, s.getnframes() / s.getframerate(), places=2)


if __name__ == "__main__":
    unittest.main()
