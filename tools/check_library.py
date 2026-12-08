"""Check every command line of a Sanny Builder 4 (command syntax) script against
Sanny's VC library: command exists, input/output counts match, 'not' only on
conditions. Also reports the deepest gosub chain."""
import json
import re
import sys
from pathlib import Path

# usage: python check_library.py <script.txt> <path to sannybuilder/library>/vc/vc.json
LIB = json.load(open(sys.argv[2] if len(sys.argv) > 2 else "library/vc/vc.json"))
# Only the game's own commands ("default"): CLEO and other extensions need
# extra plugins the Vita build doesn't have (Sanny refuses them without {$USE})
BY_NAME = {c["name"].lower(): c for e in LIB["extensions"] if e["name"] == "default" for c in e["commands"]}
OTHER = {c["name"].lower(): e["name"] for e in LIB["extensions"] if e["name"] != "default" for c in e["commands"]}
VALUE = re.compile(r"'[^']*'|\$\w+|\d+@|#\w+|-?\d+\.\d+|-?\d+|@\w+")
KEYWORDS = {"if", "jf", "jump", "gosub", "return", "else_jump", "int", "float"}

lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
errors, used = [], set()
for n, raw in enumerate(lines, 1):
    t = raw.split("//", 1)[0].strip()
    if not t or t.startswith(":") or t.startswith("{$") or t.split()[0] in KEYWORDS:
        continue
    neg = t.startswith("not ")
    if neg:
        t = t[4:].strip()
    left, right = ([x.strip() for x in t.split("=", 1)] if re.match(r"^[\$\w@, ]+=[^=]", t) and not re.match(r"^\S+\s*[-+*/]?=\s*\$?\w+\s*$", t) else ("", t))
    words = right.split()
    name = words[0] if words else ""
    if name not in BY_NAME:
        # plain maths/assignment like "$A = 1", "$A += 2.0", "$A = $B", or a comparison
        if re.fullmatch(r"[\$\w@]+\s*([-+*/]?=|==|<=|>=|<|>)\s*[\$\w@.#-]+", t):
            continue
        if name in OTHER:
            errors.append(f"line {n}: {name} is a {OTHER[name]} command, not a plain Vice City one: {raw.strip()}")
            continue
        errors.append(f"line {n}: unknown command or statement: {raw.strip()}")
        continue
    c = BY_NAME[name]
    ins = VALUE.findall(" ".join(words[1:]))
    outs = VALUE.findall(left) if left else []
    inputs = c.get("input", [])
    variadic = any(p.get("type") == "arguments" for p in inputs)
    want_in = len([p for p in inputs if not (p.get("type") == "arguments")])
    want_out = len(c.get("output", []))
    if c.get("attrs", {}).get("is_unsupported"):
        errors.append(f"line {n}: {name} is marked unsupported in VC")
    if (len(ins) != want_in and not (variadic and len(ins) > want_in)) or len(outs) != want_out:
        errors.append(f"line {n}: {name} has {len(ins)} in / {len(outs)} out, needs {want_in} / {want_out}: {raw.strip()}")
    if neg and not c.get("attrs", {}).get("is_condition"):
        errors.append(f"line {n}: 'not' on {name}, which isn't a condition")
    used.add(name)

# deepest gosub chain (VC allows 6 levels)
labels, cur = {}, None
for raw in lines:
    t = raw.split("//", 1)[0].strip()
    if t.startswith(":"):
        cur = t[1:]
        labels.setdefault(cur, [])
    elif cur and t.startswith("gosub @"):
        labels[cur].append(t[7:])
order = [l for l in labels]
def block_calls(start):
    # a subroutine runs from its label through following labels until 'return'/jump; approximate by
    # following fall-through labels up to the next "return" line
    calls, i, seen = [], order.index(start), set()
    text = "\n".join(lines)
    seg = text[text.index(f"\n:{start}\n") + 1:]
    end = re.search(r"\n:(?:VP_\w+)\n(?:// .*\n)*:?", seg)  # not used; keep simple
    return calls
def subcalls(label):
    text = "\n".join(lines)
    start = text.index(f"\n:{label}\n") + 1
    out, depth_text = [], text[start:]
    # collect gosubs until a line that is exactly 'return' or 'jump @...'
    for ln in depth_text.splitlines()[1:]:
        s = ln.split("//", 1)[0].strip()
        if s.startswith("gosub @"):
            out.append(s[7:])
        if s == "return" and not out_has_more(depth_text, ln):
            pass
    return out
def out_has_more(*_):
    return True
memo = {}
def depth(label, stack=()):
    if label in stack:
        return 0
    if label in memo:
        return memo[label]
    text = "\n".join(lines)
    start = text.index(f"\n:{label}\n") + 1
    body = text[start:].splitlines()[1:]
    calls, tails = set(), set()
    for ln in body:
        if re.match(r"\s*//-+Mission", ln):      # a mission ends where the next one starts
            break
        s = ln.split("//", 1)[0].strip()
        if s.startswith("gosub @"):
            calls.add(s[7:])
        # "jump @ROUTINE" is a tail call: that routine returns for this one,
        # so it runs at this routine's level (not one deeper)
        if s.startswith("jump @") and s[6:] in ROUTINES and s[6:] != label:
            tails.add(s[6:])
        # stop at the next top-level routine banner
        if s.startswith(":") and s[1:] in ROUTINES and s[1:] != label:
            break
    d = max([1 + depth(c, stack + (label,)) for c in calls]
            + [depth(c, stack + (label,)) for c in tails] + [1])
    memo[label] = d
    return d
ROUTINES = set()
for raw in lines:
    t = raw.split("//", 1)[0].strip()
    if t.startswith("gosub @"):
        ROUTINES.add(t[7:])
deepest = max((depth(r) for r in ROUTINES), default=0)

print(f"{len(used)} different commands checked")
print(f"deepest gosub chain: {deepest} (VC limit 6)")
for e in errors:
    print("  [FAIL]", e)
print("No problems found." if not errors and deepest <= 6 else f"{len(errors)} problem(s).")
sys.exit(1 if errors or deepest > 6 else 0)
