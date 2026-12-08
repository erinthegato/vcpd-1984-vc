#!/usr/bin/env python3
"""
VC Modkit - mod helper for GTA Vice City data on the PS Vita (ux0:data/rt/gtavc).

Work on a COPY of your gtavc folder on the PC, then copy changed files back
to the Vita with VitaShell. No UMDGen needed: the files are plain folders.

Commands (python vc_modkit.py -h):

  check      <gtavc>                       Check the main mod files are there
  backup     <gtavc>                       Zip main.scm, american.gxt, gta3.dir/img
  install    <gtavc> <main.scm>            Back up, then install your compiled main.scm
  gxt-add    <gtavc> <keys.txt>            Add/replace text keys in text/american.gxt
  img-list   <gtavc> [filter]              List files inside models/gta3.img
  img-get    <gtavc> <name> <out_folder>   Copy a file out of gta3.img (e.g. police.txd)
  img-put    <gtavc> <file>                Put an edited file back into gta3.img
  restore    <gtavc> <backup.zip>          Put a backup back
  audio-list <gtavc> [filter]              List audio files and their format (for voice lines)
  audio-scan <gtavc> <out.txt>             Save every audio file name + format (for the private build)
  scm-sizes  <main.scm>                    MAIN and mission sizes vs. the game's limits
  save-compat <old.scm> <new.scm>          Will saves made with old.scm still load with new.scm?

Standard library only - no pip install needed.
"""

import argparse
import shutil
import struct
import sys
import zipfile
from datetime import datetime
from pathlib import Path

SCM = "data/main.scm"
GXT = "text/american.gxt"
IMG = "models/gta3.img"
DIR = "models/gta3.dir"
SECTOR = 2048            # IMG files are stored in 2048-byte blocks
BACKUP_FILES = (SCM, GXT, DIR)   # gta3.img is big, so it's only backed up on img-put


# ---------- helpers ----------

def find(game, rel):
    """Find a file ignoring upper/lower case (DATA/MAIN.SCM vs data/main.scm)."""
    cur = game
    for part in rel.split("/"):
        if not cur.is_dir():
            return game / rel
        match = next((p for p in cur.iterdir() if p.name.lower() == part.lower()), None)
        if match is None:
            return game / rel
        cur = match
    return cur


def game_folder(text):
    game = Path(text).expanduser().resolve()
    if not game.is_dir():
        sys.exit(f"Error: '{game}' is not a folder. Point me at your gtavc folder.")
    return game


def backup(game, extra=(), out=None):
    """Zip the mod-related files so any change can be undone."""
    out = Path(out) if out else game.parent / "vc_backups"
    out.mkdir(parents=True, exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
    zip_path = out / f"gtavc_backup_{stamp}.zip"
    n = 2
    while zip_path.exists():                     # never overwrite an earlier backup
        zip_path = out / f"gtavc_backup_{stamp}_{n:02d}.zip"
        n += 1
    files = [find(game, r) for r in (*BACKUP_FILES, *extra)]
    files = [f for f in files if f.is_file()]
    if not files:
        sys.exit("Error: nothing to back up.")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.relative_to(game).as_posix())
    print(f"Backup saved: {zip_path}")
    return zip_path


# ---------- GXT (Vice City format) ----------
# File layout:
#   "TABL" size, then 12-byte entries: table name (8 bytes) + file offset
#   MAIN table:  "TKEY" size, 12-byte entries (TDAT offset + key name 8 bytes),
#                "TDAT" size, UTF-16LE text, each string ends with 0x0000
#   Other tables: 8-byte name, then TKEY/TDAT like MAIN

def _read_block(data, pos, tag):
    if data[pos:pos + 4] != tag:
        raise ValueError(f"expected {tag!r} at {pos}")
    size = struct.unpack_from("<I", data, pos + 4)[0]
    return pos + 8, size


def _read_table(data, pos):
    """Return ({key: text}, end_position) for a TKEY+TDAT pair starting at pos."""
    kpos, ksize = _read_block(data, pos, b"TKEY")
    dpos, dsize = _read_block(data, kpos + ksize, b"TDAT")
    entries = {}
    for i in range(ksize // 12):
        off, raw = struct.unpack_from("<I8s", data, kpos + i * 12)
        name = raw.split(b"\0")[0].decode("ascii")
        start = dpos + off
        end = start
        while data[end:end + 2] != b"\0\0":
            end += 2
        entries[name] = data[start:end].decode("utf-16-le")
    return entries, dpos + dsize


def _build_table(entries):
    """Build TKEY+TDAT bytes. Keys are sorted because the game binary-searches them."""
    keys, tdat = [], bytearray()
    for name in sorted(entries, key=lambda k: k.encode("ascii")):
        keys.append(struct.pack("<I8s", len(tdat), name.encode("ascii")))
        tdat += entries[name].encode("utf-16-le") + b"\0\0"
    tkey = b"".join(keys)
    return b"TKEY" + struct.pack("<I", len(tkey)) + tkey + b"TDAT" + struct.pack("<I", len(tdat)) + tdat


def gxt_load(path):
    data = Path(path).read_bytes()
    pos, size = _read_block(data, 0, b"TABL")
    tables = []
    for i in range(size // 12):
        raw, off = struct.unpack_from("<8sI", data, pos + i * 12)
        name = raw.split(b"\0")[0].decode("ascii")
        if name == "MAIN":
            entries, _ = _read_table(data, off)
        else:
            entries, _ = _read_table(data, off + 8)   # skip the 8-byte name
        tables.append((name, entries))
    return tables


def gxt_save(path, tables):
    header_size = 8 + 12 * len(tables)
    body, index = bytearray(), []
    for name, entries in tables:
        index.append(struct.pack("<8sI", name.encode("ascii"), header_size + len(body)))
        if name != "MAIN":
            body += name.encode("ascii").ljust(8, b"\0")
        body += _build_table(entries)
        while len(body) % 4:        # keep tables 4-byte aligned
            body += b"\0"
    tabl = b"".join(index)
    Path(path).write_bytes(b"TABL" + struct.pack("<I", len(tabl)) + tabl + body)


def read_keys_file(path):
    """keys.txt lines look like:  VP_ON = On duty. Press ~h~L + Up~w~ for the MDT."""
    keys = {}
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            sys.exit(f"Error: line {n} has no '=': {line}")
        name, text = (s.strip() for s in line.split("=", 1))
        if not (1 <= len(name) <= 7) or not name.isascii() or " " in name:
            sys.exit(f"Error: line {n}: key '{name}' must be 1-7 letters/digits/_ with no spaces")
        keys[name.upper()] = text
    return keys


def cmd_gxt_add(a):
    game = game_folder(a.folder)
    gxt = find(game, GXT)
    if not gxt.is_file():
        sys.exit(f"Error: {GXT} not found.")
    new = read_keys_file(a.keys)
    backup(game, out=a.out)
    tables = gxt_load(gxt)
    main = dict(tables[0][1]) if tables[0][0] == "MAIN" else None
    if main is None:
        sys.exit("Error: first GXT table isn't MAIN - unexpected file.")
    replaced = sum(1 for k in new if k in main)
    main.update(new)
    tables[0] = ("MAIN", main)
    gxt_save(gxt, tables)
    # read it back to be sure the file is valid
    check = gxt_load(gxt)[0][1]
    assert all(check[k] == v for k, v in new.items())
    print(f"GXT updated: {len(new) - replaced} new key(s), {replaced} replaced. Verified.")
    return 0


# ---------- IMG (gta3.dir + gta3.img, VC "version 1") ----------
# gta3.dir = 32-byte entries: offset (sectors), size (sectors), name (24 bytes)

def dir_load(path):
    data = Path(path).read_bytes()
    out = []
    for i in range(len(data) // 32):
        off, size, raw = struct.unpack_from("<II24s", data, i * 32)
        out.append([off, size, raw.split(b"\0")[0].decode("ascii", "replace")])
    return out


def dir_save(path, entries):
    Path(path).write_bytes(b"".join(
        struct.pack("<II24s", off, size, name.encode("ascii")) for off, size, name in entries))


def img_paths(game):
    d, i = find(game, DIR), find(game, IMG)
    if not d.is_file() or not i.is_file():
        sys.exit("Error: models/gta3.dir and gta3.img not found.")
    return d, i


def cmd_img_list(a):
    d, _ = img_paths(game_folder(a.folder))
    f = (a.filter or "").lower()
    rows = [e for e in dir_load(d) if f in e[2].lower()]
    for off, size, name in rows:
        print(f"{name:24} {size * SECTOR:>10,} bytes")
    print(f"{len(rows)} file(s)")
    return 0


def cmd_img_get(a):
    d, i = img_paths(game_folder(a.folder))
    for off, size, name in dir_load(d):
        if name.lower() == a.name.lower():
            out = Path(a.out_folder)
            out.mkdir(parents=True, exist_ok=True)
            with open(i, "rb") as f:
                f.seek(off * SECTOR)
                (out / name).write_bytes(f.read(size * SECTOR))
            print(f"Saved {out / name}")
            return 0
    sys.exit(f"Error: '{a.name}' isn't in gta3.img (try img-list).")


def cmd_img_put(a):
    game = game_folder(a.folder)
    d, i = img_paths(game)
    new = Path(a.file)
    if not new.is_file():
        sys.exit(f"Error: '{new}' not found.")
    if len(new.name) > 23:
        sys.exit("Error: file names in gta3.img can be at most 23 characters.")
    entries = dir_load(d)
    match = next((e for e in entries if e[2].lower() == new.name.lower()), None)
    if match is None:
        sys.exit(f"Error: '{new.name}' isn't in gta3.img. This tool only replaces existing files.")
    backup(game, extra=(), out=a.out)
    original = d.with_name(d.name + ".bak")
    if not original.exists():                       # keep the very first, unmodded copy
        shutil.copyfile(d, original)
    data = new.read_bytes()
    sectors = -(-len(data) // SECTOR)               # round up
    padded = data + b"\0" * (sectors * SECTOR - len(data))
    # Always add the new file at the END of gta3.img and point gta3.dir at it.
    # The original stays untouched, so restoring gta3.dir.bak undoes the change.
    with open(i, "r+b") as f:
        f.seek(0, 2)
        end = f.tell()
        if end % SECTOR:
            f.write(b"\0" * (SECTOR - end % SECTOR))
        match[0] = f.tell() // SECTOR
        f.write(padded)
    match[1] = sectors
    dir_save(d, entries)
    print(f"Replaced {match[2]} ({len(data):,} bytes). To undo ALL img-put changes, copy gta3.dir.bak over gta3.dir.")
    return 0


# ---------- audio (for dispatch voice lines) ----------

def audio_info(path):
    """Describe an audio file's format from its header: type, sample rate, channels, bits."""
    with open(path, "rb") as f:
        head = f.read(64)
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        with open(path, "rb") as f:
            f.seek(12)
            while True:
                hdr = f.read(8)
                if len(hdr) < 8:
                    return "wav (no fmt chunk)"
                cid, size = hdr[:4], struct.unpack("<I", hdr[4:])[0]
                if cid == b"fmt ":
                    tag, ch, rate, _, _, bits = struct.unpack("<HHIIHH", f.read(16))
                    codec = {1: "PCM", 2: "MS-ADPCM", 17: "IMA-ADPCM", 85: "MP3"}.get(tag, f"codec {tag}")
                    return f"wav {codec} {rate} Hz {ch} ch {bits}-bit"
                f.seek(size + (size & 1), 1)
    if head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    if head[:4] == b"OggS":
        return "ogg"
    return "unknown"


def cmd_audio_list(a):
    game = game_folder(a.folder)
    folder = find(game, "audio")
    if not folder.is_dir():
        sys.exit("Error: no audio folder found in the gtavc folder.")
    f = (a.filter or "").lower()
    files = sorted(x for x in folder.iterdir() if x.is_file() and f in x.name.lower())
    kinds = {}
    for x in files:
        kinds.setdefault(audio_info(x), []).append(x.name)
    for info, names in sorted(kinds.items(), key=lambda kv: -len(kv[1])):
        print(f"{len(names):5} file(s)  {info}   e.g. {', '.join(names[:3])}")
    print(f"{len(files)} file(s) in {folder.relative_to(game)}")
    return 0


def cmd_audio_scan(a):
    game = game_folder(a.folder)
    folder = find(game, "audio")
    if not folder.is_dir():
        sys.exit("Error: no audio folder found in the gtavc folder.")
    files = sorted(x for x in folder.iterdir() if x.is_file())
    lines = [f"{x.name}\t{audio_info(x)}" for x in files]
    Path(a.out_file).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved {len(files)} audio file names to {a.out_file}")
    return 0


# ---------- other commands ----------

def looks_like_scm(path):
    """A compiled main.scm starts with a jump (opcode 0002 = bytes 02 00)."""
    with open(path, "rb") as f:
        return f.read(2) == b"\x02\x00"


MAIN_LIMIT = 225512      # bytes of MAIN the game loads (reVC SIZE_MAIN_SCRIPT)
MISSION_LIMIT = 35000    # bytes of mission space (reVC SIZE_MISSION_SCRIPT)


def scm_layout(path):
    """Read a compiled VC main.scm's header: dict with main_size, largest
    (biggest mission, as the header says), count and the size of each mission."""
    b = Path(path).read_bytes()
    pos = 0
    for _ in range(2):                       # skip the variables and models segments
        if b[pos:pos + 3] != b"\x02\x00\x01":
            raise ValueError("not a compiled Vice City main.scm (segment jump missing)")
        pos = struct.unpack("<i", b[pos + 3:pos + 7])[0]
    if b[pos:pos + 3] != b"\x02\x00\x01":
        raise ValueError("not a compiled Vice City main.scm (mission segment missing)")
    main_size, largest = struct.unpack("<ii", b[pos + 8:pos + 16])
    count = struct.unpack("<h", b[pos + 16:pos + 18])[0]
    offs = list(struct.unpack(f"<{count}i", b[pos + 20:pos + 20 + 4 * count]))
    sizes = [(offs[i + 1] if i + 1 < count else len(b)) - offs[i] for i in range(count)]
    capped = bool(sizes) and sizes[-1] > largest
    if capped:
        # Sanny Builder adds extra info after the last mission, so the end of the
        # file isn't the end of the mission. The header's "largest mission" is
        # what the compiler measured, so the last one is at most that.
        sizes[-1] = largest
    return {"main_size": main_size, "largest": largest, "count": count, "sizes": sizes,
            "last_is_estimate": capped}


def cmd_scm_sizes(a):
    info = scm_layout(a.scm)
    ok = True
    left = MAIN_LIMIT - info["main_size"]
    print(f"MAIN: {info['main_size']:,} bytes of {MAIN_LIMIT:,} ({left:,} left)")
    if left < 0:
        print("  [FAIL] MAIN is too big: the game would cut off its end and crash.")
        ok = False
    if info["count"]:
        print(f"Missions: {info['count']}, largest {info['largest']:,} bytes of {MISSION_LIMIT:,}")
        if info["count"] >= 4:
            s = info["sizes"][-4:]
            print(f"VCPD missions (the last 4): shift {s[0]:,}, setup {s[1]:,}, spare 1 {s[2]:,}, "
                  f"spare 2 {'at most ' if info['last_is_estimate'] else 'about '}{s[3]:,} bytes "
                  "(the last one includes Sanny's extra info)")
        if info["largest"] > MISSION_LIMIT or max(info["sizes"]) > MISSION_LIMIT:
            print("  [FAIL] a mission is bigger than the game's mission space.")
            ok = False
    return 0 if ok else 1


def save_compat(old, new):
    """Compare two compiled main.scm files. Returns a list of reasons why saved
    games from `old` won't work with `new` (empty list = they will).
    A VC save stores the variable space and where each running script is in
    MAIN, so those must stay byte-for-byte the same. Missions can change."""
    a, b = Path(old).read_bytes(), Path(new).read_bytes()

    def parts(d):
        var_end = struct.unpack("<i", d[3:7])[0]
        seg3 = struct.unpack("<i", d[var_end + 3:var_end + 7])[0]
        main_size = struct.unpack("<i", d[seg3 + 8:seg3 + 12])[0]
        count = struct.unpack("<h", d[seg3 + 16:seg3 + 18])[0]
        code = seg3 + 20 + 4 * count
        # model list: skip the segment's own jump (its target moves with the variables)
        return var_end, d[var_end + 8:seg3], count, main_size, d[code:main_size]

    va, ma, ca, sa, ka = parts(a)
    vb, mb, cb, sb, kb = parts(b)
    why = []
    if va != vb:
        why.append(f"the variable space changed ({va} -> {vb} bytes): a variable was added or removed")
    if ma != mb:
        why.append("the list of object models used by the script changed")
    if ca != cb:
        why.append(f"the number of missions changed ({ca} -> {cb})")
    if sa != sb:
        why.append(f"MAIN changed size ({sa} -> {sb} bytes)")
    elif ka != kb:
        first = next(i for i in range(len(ka)) if ka[i] != kb[i])
        why.append(f"MAIN code changed (first difference {first} bytes into the code)")
    return why


def cmd_save_compat(a):
    why = save_compat(a.old, a.new)
    if why:
        print("Old saves: start a NEW GAME (" + "; ".join(why) + ")")
        return 1
    print("Old saves: keep working (variables, MAIN and the mission count are unchanged)")
    return 0


def cmd_check(a):
    game = game_folder(a.folder)
    print(f"Checking {game}")
    bad = 0
    for rel in (SCM, GXT, DIR, IMG):
        p = find(game, rel)
        if p.is_file():
            print(f"  [OK]   {rel}")
        else:
            print(f"  [FAIL] {rel} missing")
            bad += 1
    scm = find(game, SCM)
    if scm.is_file() and not looks_like_scm(scm):
        print("  [WARN] main.scm doesn't start like a compiled script")
        bad += 1
    gxt = find(game, GXT)
    if gxt.is_file():
        try:
            main = gxt_load(gxt)[0][1]
            mod = sum(1 for k in main if k.startswith("VP_"))
            print(f"  [OK]   american.gxt reads fine ({len(main)} keys, {mod} VCPD keys)")
        except Exception as e:
            print(f"  [FAIL] american.gxt can't be read: {e}")
            bad += 1
    print("All good!" if not bad else f"{bad} problem(s).")
    return 0 if not bad else 1


def cmd_backup(a):
    backup(game_folder(a.folder), out=a.out)
    return 0


def cmd_install(a):
    game = game_folder(a.folder)
    new = Path(a.scm)
    if not new.is_file():
        sys.exit(f"Error: '{new}' not found.")
    if not looks_like_scm(new) and not a.force:
        sys.exit("Error: that file doesn't look compiled. Compile it in Sanny Builder (F6) first.")
    backup(game, out=a.out)
    target = find(game, SCM)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(new, target)
    print(f"Installed {target.relative_to(game)}. Start a NEW game - old saves won't load.")
    return 0


def cmd_restore(a):
    game = game_folder(a.folder)
    allowed = {r.lower() for r in (*BACKUP_FILES, IMG)}
    with zipfile.ZipFile(a.backup) as z:
        for name in z.namelist():
            is_audio = name.lower().startswith("audio/") and name.count("/") == 1 and ".." not in name
            if name.lower() not in allowed and not is_audio:
                sys.exit(f"Error: '{name}' isn't a file this tool backs up. Stopping.")
        for name in z.namelist():
            target = find(game, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            print(f"  restored {name}")
    return 0


def build_parser():
    p = argparse.ArgumentParser(description="VC Modkit - GTA Vice City Vita mod helper")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name, func, *args, out=False):
        s = sub.add_parser(name)
        for arg in args:
            if arg.endswith("?"):
                s.add_argument(arg[:-1], nargs="?")
            else:
                s.add_argument(arg)
        if out:
            s.add_argument("--out", help="backup folder (default: vc_backups next to gtavc)")
        s.set_defaults(func=func)
        return s

    add("check", cmd_check, "folder")
    add("backup", cmd_backup, "folder", out=True)
    add("install", cmd_install, "folder", "scm", out=True).add_argument("--force", action="store_true")
    add("gxt-add", cmd_gxt_add, "folder", "keys", out=True)
    add("img-list", cmd_img_list, "folder", "filter?")
    add("img-get", cmd_img_get, "folder", "name", "out_folder")
    add("img-put", cmd_img_put, "folder", "file", out=True)
    add("restore", cmd_restore, "folder", "backup")
    add("audio-list", cmd_audio_list, "folder", "filter?")
    add("audio-scan", cmd_audio_scan, "folder", "out_file")
    add("scm-sizes", cmd_scm_sizes, "scm")
    add("save-compat", cmd_save_compat, "old", "new")
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
