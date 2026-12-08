#!/usr/bin/env python3
"""
VCPD 1984 one-click installer for GTA Vice City (Vita data on your PC).

Double-click INSTALL.bat. The first time, it asks for:
  - your gtavc folder on the PC
  - (optional) the same folder on your Vita, if it's connected by USB in
    VitaShell, so the changed files are copied over for you
It finds Sanny Builder by itself (or asks once).

What it does, in order:
  1. checks the gtavc folder
  2. backs up everything it will change (zip in vc_backups)
  3. adds the mod's text to text/american.gxt
  4. installs the dispatch voice lines into the audio folder
  5. decompiles your ORIGINAL main.scm with Sanny Builder, adds VCPD 1984,
     compiles it and installs it
  6. copies the changed files to your Vita (if you gave the Vita folder)

UNINSTALL.bat puts the originals back.
"""
import array
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import vc_modkit as mk  # noqa: E402

CONFIG = HERE / "install_config.txt"
ORIGINALS = HERE / "vcpd_originals"          # untouched main.scm kept here
# decompile/compile happens in the Windows temp folder, outside Dropbox/OneDrive
# (cloud sync can lock files and cause "Access is denied")
WORK = Path(os.environ.get("VCPD_BUILD") or Path(tempfile.gettempdir()) / "vcpd_build")
VOICE_DIR = HERE / "voice"
SCRIPT = HERE / "vcpd1984_vc.txt"
TEXT = HERE / "vcpd_text.txt"

# The 15 voice lines, in the order the script numbers them ($VP_VOICE 1-15)
VOICE_LINES = ["dp_stolen", "dp_reckless", "dp_robbery", "dp_shots", "dp_dui", "dp_domestic",
               "dp_crew", "dp_108", "dp_backup", "dp_ems", "dp_clear", "dp_pursuit",
               "dp_spike", "dp_custody", "dp_1042"]
# Used only if the game has fewer than 15 unused audio names: these get replaced.
FALLBACK_GROUP = "bust_"


def say(msg=""):
    print(msg, flush=True)


def fail(msg):
    say("")
    say("  [FAIL] " + msg)
    say("")
    say("Nothing else was changed after this step. Your backup is in the vc_backups folder.")
    raise SystemExit(1)


# ---------------------------------------------------------------- config

def load_config():
    cfg = {}
    if CONFIG.exists():
        for line in CONFIG.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    return cfg


def save_config(cfg):
    lines = ["# VCPD 1984 installer settings. Delete this file to be asked again."]
    lines += [f"{k} = {v}" for k, v in cfg.items()]
    CONFIG.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ask_path(prompt, must_exist=True, optional=False):
    while True:
        say(prompt)
        raw = input("  > ").strip().strip('"')
        if not raw and optional:
            return ""
        p = Path(raw).expanduser()
        if not must_exist or p.exists():
            return str(p)
        say(f"  Can't find '{raw}'. Try again (you can drag the folder into this window).")


def find_sanny():
    """Look for sanny.exe in the usual places."""
    home = Path.home()
    roots = [home / "Desktop", home / "Downloads", home / "Documents",
             Path("C:/Program Files"), Path("C:/Program Files (x86)"), Path("C:/")]
    for root in roots:
        if not root.is_dir():
            continue
        base_depth = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            if len(Path(dirpath).parts) - base_depth >= 3:
                dirnames[:] = []
            if "sanny.exe" in (f.lower() for f in filenames):
                return str(Path(dirpath) / next(f for f in filenames if f.lower() == "sanny.exe"))
    return ""


# ---------------------------------------------------------------- script injection

def inject(decompiled):
    """Add the start line and the include to a decompiled main.scm text."""
    if "VCPD_START" in decompiled:
        raise ValueError("this main.scm already contains VCPD 1984")
    lines = decompiled.splitlines()
    starter = next((i for i, l in enumerate(lines)
                    if l.strip().lower().startswith(("start_new_script @", "004f:", "create_thread @"))), None)
    if starter is None:
        raise ValueError("couldn't find where the game starts its scripts (start_new_script)")
    mission0 = next((i for i, l in enumerate(lines)
                     if l.strip().startswith("//") and "mission 0" in l.lower()), None)
    if mission0 is None:
        raise ValueError("couldn't find the 'Mission 0' line")
    if mission0 < starter:
        raise ValueError("unexpected layout: 'Mission 0' comes before the script starts")
    out = lines[:starter + 1] + ["start_new_script @VCPD_START"] + lines[starter + 1:mission0]
    out += ["", "{$INCLUDE vcpd1984_vc.txt}", ""] + lines[mission0:]
    return "\n".join(out) + "\n"


def voice_script(names):
    """The VP_SAY routine: plays voice line $VP_VOICE (1-15) through mission audio slot 1."""
    out = [":VP_SAY",
           "if",
           "  $VP_VOICEON == 1",
           "jf @VP_RET",
           "clear_mission_audio 1"]
    for i, name in enumerate(names, 1):
        out += ["if", f"  $VP_VOICE == {i}", f"jf @VP_SAY_{i + 1}",
                f"load_mission_audio 1 '{name}'", "jump @VP_SAY_LOAD", f":VP_SAY_{i + 1}"]
    out += ["return",
            ":VP_SAY_LOAD",
            "$VP_SAYN = 0",
            ":VP_SAY_WAIT",
            "wait 0",
            "$VP_SAYN += 1",
            "if",
            "  $VP_SAYN > 120",
            "jf @VP_SAY_CHECK",
            "return            // not loaded after ~2 s: skip this line",
            ":VP_SAY_CHECK",
            "if",
            "  has_mission_audio_loaded 1",
            "jf @VP_SAY_WAIT",
            "play_mission_audio 1",
            "return"]
    return "\n".join(out) + "\n"


def run_sanny(sanny, *args):
    cmd = [sanny, "--no-splash", "--game", "vc", "-o", "Editor::ShowReport", "0", *map(str, args)]
    if Path(sanny).is_dir():
        fail(f"{sanny} is a folder, not sanny.exe. Delete install_config.txt and run again.")
    try:
        subprocess.run(cmd, timeout=300, cwd=str(WORK))
    except FileNotFoundError:
        fail(f"Sanny Builder wasn't found at {sanny}. Delete install_config.txt and run again.")
    except PermissionError:
        fail(f"Windows wouldn't start Sanny Builder ({sanny}).\n"
             "  Fixes, try in order:\n"
             "  1. If it's in Dropbox/OneDrive: right-click the Sanny Builder folder > 'Make available offline'\n"
             "     (or move the whole folder to C:\\SannyBuilder4).\n"
             "  2. Right-click sanny.exe > Properties > tick 'Unblock' (if shown) > OK.\n"
             "  3. Start sanny.exe once by double-clicking it, then close it.\n"
             "  If you moved it, delete install_config.txt so I look for it again.")
    except subprocess.TimeoutExpired:
        fail("Sanny Builder didn't finish within 5 minutes.")


def compile_errors(sanny):
    for folder in (WORK, Path(sanny).parent):
        log = folder / "compile.log"
        if log.exists() and log.stat().st_size:
            return log.read_text(errors="replace").strip()
    return ""


# ---------------------------------------------------------------- audio

def read_wav(path):
    with wave.open(str(path), "rb") as w:
        assert w.getsampwidth() == 2, "voice source must be 16-bit"
        rate, ch = w.getframerate(), w.getnchannels()
        data = array.array("h", w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        data.byteswap()
    if ch == 2:
        data = array.array("h", ((data[i] + data[i + 1]) // 2 for i in range(0, len(data), 2)))
    return rate, data


def convert_wav(src, dst, rate, channels, bits):
    """Write src (16-bit mono) as a PCM WAV with the given rate, channels and bits."""
    src_rate, s = read_wav(src)
    n = max(1, int(len(s) * rate / src_rate))
    step = src_rate / rate
    res = array.array("h", [0]) * n
    last = len(s) - 1
    for i in range(n):
        pos = i * step
        j = int(pos)
        f = pos - j
        a = s[min(j, last)]
        b = s[min(j + 1, last)]
        res[i] = int(a + (b - a) * f)
    if channels == 2:
        st = array.array("h", [0]) * (2 * n)
        st[0::2] = res
        st[1::2] = res
        res = st
    if bits == 8:
        raw = bytes(((v >> 8) + 128) & 0xFF for v in res)
    else:
        if sys.byteorder == "big":
            res.byteswap()
        raw = res.tobytes()
    with wave.open(str(dst), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(bits // 8)
        w.setframerate(rate)
        w.writeframes(raw)


def wav_format(path):
    """(rate, channels, bits) of a PCM WAV, or None if it isn't plain PCM."""
    info = mk.audio_info(path)
    if not info.startswith("wav PCM"):
        return None
    parts = info.split()
    return int(parts[2]), int(parts[4]), int(parts[6].split("-")[0])


def plan_voice_slots(audio_dir):
    """Pick 15 mission audio names: unused ones first, then the fallback group.
    audio_dir is the game's audio folder, or a list of the file names in it.
    Returns (names, replaced, ext)."""
    valid = [l.strip() for l in (HERE / "sfx_mission_names.txt").read_text().splitlines()
             if l.strip() and not l.startswith("#")]
    files = ([Path(n) for n in audio_dir] if isinstance(audio_dir, (list, tuple))
             else [f for f in audio_dir.iterdir() if f.is_file()])
    present = {}
    for f in files:
        present[f.stem.lower()] = f
    exts = {}
    for name in valid:
        f = present.get(name.lower())
        if f:
            exts[f.suffix.lower()] = exts.get(f.suffix.lower(), 0) + 1
    if not exts:
        raise ValueError("no mission audio files found in the audio folder")
    ext = max(exts, key=exts.get)
    free = [n for n in valid if n.lower() not in present and len(n) <= 7]
    names = free[:15]
    replaced = []
    if len(names) < 15:
        group = [n for n in valid if n.lower().startswith(FALLBACK_GROUP) and n.lower() in present]
        need = 15 - len(names)
        if len(group) < need:
            raise ValueError("not enough audio names to place the voice lines")
        names += group[:need]
        replaced = group[:need]
    return names, replaced, ext


def install_voice(game, names, ext):
    """Write the 15 voice lines into the audio folder under the chosen names."""
    audio_dir = mk.find(game, "audio")
    # reference format: an existing mission audio file with the same extension
    ref = next((f for f in audio_dir.iterdir() if f.suffix.lower() == ext and f.is_file()), None)
    written = []
    for line, name in zip(VOICE_LINES, names):
        existing = next((f for f in audio_dir.iterdir() if f.stem.lower() == name.lower()), None)
        target = existing if existing else audio_dir / f"{name}{ext}"
        if ext == ".wav":
            fmt = wav_format(existing or ref) if (existing or ref) else (22050, 1, 16)
            if fmt is None:
                fmt = (22050, 1, 16)
                say(f"  [WARN] {(existing or ref).name} isn't plain PCM; writing PCM 22050 Hz mono instead")
            convert_wav(VOICE_DIR / f"{line}.wav", target, *fmt)
        elif ext == ".mp3":
            shutil.copyfile(VOICE_DIR / f"{line}.mp3", target)
        else:
            raise ValueError(f"the game's mission audio uses {ext} files, which this installer can't write")
        written.append(target)
    return written


# ---------------------------------------------------------------- main

def main():
    say("=" * 60)
    say("  VCPD 1984 for GTA Vice City - installer")
    say("=" * 60)
    cfg = load_config()
    if not cfg.get("GAME_FOLDER"):
        cfg["GAME_FOLDER"] = ask_path("\nWhere is your gtavc folder on this PC? "
                                      "(drag the folder into this window, then press Enter)")
    if not cfg.get("SANNY") or not Path(cfg["SANNY"]).exists():
        say("\nLooking for Sanny Builder 4...")
        cfg["SANNY"] = find_sanny() or ask_path("Couldn't find it. Where is sanny.exe? (drag it here)")
        say(f"  Using {cfg['SANNY']}")
    if "VITA_FOLDER" not in cfg:
        cfg["VITA_FOLDER"] = ask_path(
            "\nOptional: connect your Vita by USB in VitaShell and drag the Vita's gtavc folder here\n"
            "(e.g. E:\\reData\\gtavc) so I copy the files over. Or just press Enter to skip.",
            optional=True)
    save_config(cfg)

    game = Path(cfg["GAME_FOLDER"])
    sanny = cfg["SANNY"]

    say("\n[1/6] Checking the game folder")
    if mk.main(["check", str(game)]) != 0:
        # text/script checks may warn on an already-modded folder; files must exist though
        for rel in (mk.SCM, mk.GXT):
            if not mk.find(game, rel).is_file():
                fail(f"{rel} is missing. Is {game} the right folder?")

    audio_dir = mk.find(game, "audio")
    voice_on = audio_dir.is_dir() and VOICE_DIR.is_dir()
    names, replaced, ext = [], [], ".wav"
    if voice_on and cfg.get("VOICE_NAMES"):
        # reinstall/update: use the same audio names as last time
        names = cfg["VOICE_NAMES"].split(",")
        ext = cfg.get("VOICE_EXT", ".wav")
    elif voice_on:
        try:
            names, replaced, ext = plan_voice_slots(audio_dir)
        except ValueError as e:
            say(f"  [WARN] Voice lines skipped: {e}")
            voice_on = False
    if voice_on and replaced:
        say(f"\nThe voice lines need {len(replaced)} existing game audio file(s): "
            + ", ".join(replaced))
        say("Those lines will be replaced by dispatch radio in the mission that uses them.")
        if input("Type Y and press Enter to continue, or just Enter to install without voice: ").strip().lower() != "y":
            voice_on = False

    say("\n[2/6] Backing up")
    ORIGINALS.mkdir(exist_ok=True)
    scm = mk.find(game, mk.SCM)
    original_scm = ORIGINALS / "main.scm"
    if not original_scm.exists():
        shutil.copyfile(scm, original_scm)
        say(f"  Saved your original main.scm to {original_scm}")
    original_gxt = ORIGINALS / "american.gxt"
    if not original_gxt.exists():
        shutil.copyfile(mk.find(game, mk.GXT), original_gxt)
    extra = []
    if voice_on:
        extra = [f"audio/{p.name}" for p in audio_dir.iterdir() if p.stem.lower() in {n.lower() for n in names}]
    mk.backup(game, extra=extra)

    say("\n[3/6] Adding the mod's text")
    mk.main(["gxt-add", str(game), str(TEXT), "--out", str(game.parent / "vc_backups")])

    say("\n[4/6] Dispatch voice")
    if voice_on:
        before = {f.name.lower() for f in audio_dir.iterdir()}
        written = install_voice(game, names, ext)
        new_files = [f"audio/{w.name}" for w in written if w.name.lower() not in before]
        manifest = HERE / "vcpd_new_files.txt"
        old = set(manifest.read_text().split()) if manifest.exists() else set()
        manifest.write_text("\n".join(sorted(old | set(new_files))) + "\n")
        cfg["VOICE_NAMES"] = ",".join(names)
        cfg["VOICE_EXT"] = ext
        save_config(cfg)
        say(f"  {len(written)} voice lines installed in {audio_dir.name} as: {', '.join(names)}")
    else:
        say("  Skipped - the mod will show dispatch as text only.")
    (WORK).mkdir(exist_ok=True)
    if voice_on:
        (WORK / "vcpd_voice.txt").write_text(voice_script(names), encoding="utf-8")
    else:
        (WORK / "vcpd_voice.txt").write_text(
            ":VP_SAY\nreturn   // voice not installed\n", encoding="utf-8")

    say("\n[5/6] Building the script with Sanny Builder (this can take a minute)")
    say(f"  Working folder: {WORK}")
    WORK.mkdir(parents=True, exist_ok=True)
    for f in ("main.txt", "main.scm", "compile.log", "decompiled.txt"):
        try:
            (WORK / f).unlink(missing_ok=True)
        except PermissionError:
            fail(f"Windows won't let me replace {WORK / f}. Close Sanny Builder if it's open, then run again.")
    shutil.copyfile(original_scm, WORK / "original.scm")
    shutil.copyfile(SCRIPT, WORK / "vcpd1984_vc.txt")
    run_sanny(sanny, "--decompile", WORK / "original.scm", WORK / "decompiled.txt")
    if not (WORK / "decompiled.txt").exists():
        fail("Sanny Builder couldn't decompile main.scm. Open Sanny once, set the mode to GTA Vice City, close it, and try again.")
    text = (WORK / "decompiled.txt").read_text(encoding="utf-8", errors="replace")
    try:
        (WORK / "main.txt").write_text(inject(text), encoding="utf-8")
    except ValueError as e:
        fail(f"Couldn't add the mod to main.scm: {e}")
    run_sanny(sanny, "--compile", WORK / "main.txt", WORK / "main.scm")
    built = WORK / "main.scm"
    if not built.exists() or not mk.looks_like_scm(built):
        errors = compile_errors(sanny)
        fail("Sanny Builder couldn't compile the mod.\n\n" + (errors or "(no compile.log was written)")
             + "\n\nSend this message (or a screenshot) to get it fixed.")
    shutil.copyfile(built, scm)
    say("  Compiled and installed data/main.scm")

    say("\n[6/6] Copying to the Vita")
    vita = cfg.get("VITA_FOLDER", "")
    changed = [mk.SCM, mk.GXT] + [f"audio/{Path(p).name}" for p in (written if voice_on else [])]
    if vita and Path(vita).is_dir():
        for rel in changed:
            src = mk.find(game, rel)
            dst = Path(vita) / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        say(f"  Copied {len(changed)} file(s) to {vita}")
    else:
        say("  Vita not connected (or no Vita folder set). Copy these files from your gtavc folder")
        say("  into the same places on the Vita:")
        for rel in changed:
            say(f"    {rel}")

    say("\n" + "=" * 60)
    say("  Done! Start a NEW game, stand on foot and press L + Up to clock in.")
    say("=" * 60)


def uninstall():
    import zipfile
    cfg = load_config()
    if not cfg.get("GAME_FOLDER"):
        fail("No install found (install_config.txt is missing).")
    game = Path(cfg["GAME_FOLDER"])
    backups = sorted((game.parent / "vc_backups").glob("gtavc_backup_*.zip"))
    if not backups:
        fail("No backup found in vc_backups.")
    # for each file, the OLDEST backed-up copy is the one from before VCPD
    restored = {}
    for zp in backups:
        with zipfile.ZipFile(zp) as z:
            for rel in z.namelist():
                if rel.lower() not in restored:
                    target = mk.find(game, rel)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(rel) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    restored[rel.lower()] = rel
    for name, rel in (("main.scm", mk.SCM), ("american.gxt", mk.GXT)):
        if (ORIGINALS / name).exists():
            shutil.copyfile(ORIGINALS / name, mk.find(game, rel))
            restored[rel.lower()] = rel
    removed = []
    manifest = HERE / "vcpd_new_files.txt"
    if manifest.exists():
        for rel in manifest.read_text().split():
            f = mk.find(game, rel)
            if f.is_file():
                f.unlink()
                removed.append(rel)
    say(f"Restored {len(restored)} file(s), removed {len(removed)} added voice file(s).")
    vita = cfg.get("VITA_FOLDER", "")
    if vita and Path(vita).is_dir():
        for rel in restored.values():
            dst = Path(vita) / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(mk.find(game, rel), dst)
        for rel in removed:
            (Path(vita) / rel).unlink(missing_ok=True)
        say(f"Did the same on the Vita ({vita}).")
    for key in ("VOICE_NAMES", "VOICE_EXT"):
        cfg.pop(key, None)
    save_config(cfg)
    manifest.unlink(missing_ok=True)
    say("VCPD 1984 removed. Your original files are back.")


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "--uninstall":
            uninstall()
        else:
            main()
    except SystemExit as e:
        code = e.code
    except Exception as e:  # show any surprise error instead of closing the window
        import traceback
        tb = traceback.extract_tb(e.__traceback__)[-1]
        say(f"\n  [ERROR] {type(e).__name__}: {e}")
        say(f"  (in install.py line {tb.lineno}: {tb.line})")
        say("  Send a screenshot of this window to get it fixed.")
        code = 1
    else:
        code = 0
    if os.environ.get("VCPD_NO_PAUSE") != "1":
        input("\nPress Enter to close this window.")
    sys.exit(code)
