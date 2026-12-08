#!/usr/bin/env python3
"""
Quick checks for a Sanny Builder script before you compile it.
  python script_lint.py vcpd1984_vc.txt vcpd_text.txt

Checks:
  - every @label that's jumped to exists, and no label is defined twice
  - every GXT key the script shows exists in the text file (and is <= 7 chars)
  - "if and" / "if or" blocks have 1-8 conditions (the game's limit)
  - lines that start a condition block are followed by "jf" / "else_jump"
  - every $VP_ variable is pinned in the frozen MAIN part (vcpd1984_vc.txt,
    PINNED VARIABLES block): a brand-new name would move variables around
    and break saved games - rename a spare instead
  - code in a mission (after a "//-------------Mission" line) only jumps to
    labels in the same mission, and MAIN code never jumps into a mission
    (a mission is loaded into its own space, so those jumps would crash)

Several script files can be given; they're checked as one, in that order:
  python script_lint.py vcpd1984_vc.txt vcpd_shift.txt vcpd_text.txt
"""
import re
import sys
from pathlib import Path


def lint(script_path, text_path):
    paths = script_path if isinstance(script_path, (list, tuple)) else [script_path]
    lines = []
    for p in paths:
        lines += Path(p).read_text(encoding="utf-8").splitlines()
    keys = {}
    for line in Path(text_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k = line.split("=", 1)[0].strip()
            keys[k] = keys.get(k, 0) + 1

    problems = []
    defined, used, gxt_used = {}, set(), set()
    code = []                                    # (line number, text without comments)
    section, label_section, jumps = "MAIN", {}, []
    for n, raw in enumerate(lines, 1):
        if re.match(r"\s*//-+Mission", raw):
            section = raw.strip()
        text = raw.split("//", 1)[0].strip()
        if not text:
            continue
        code.append((n, text))
        if text.startswith(":"):
            name = text[1:]
            if name in defined:
                problems.append(f"line {n}: label {name} defined twice (first on line {defined[name]})")
            defined[name] = n
            label_section[name] = section
        for label in re.findall(r"@(\w+)", text):
            used.add(label)
            jumps.append((n, section, label))
        gxt_used.update(re.findall(r"(?:GXT|text_box|print_\w+|print)\s+'(\w+)'", text))
        gxt_used.update(re.findall(r"^display_text\w*\s+.*?'(\w+)'", text))

    for label in sorted(used - set(defined)):
        problems.append(f"jump to missing label @{label}")
    for n, section, label in jumps:
        if label in label_section and label_section[label] != section:
            problems.append(f"line {n}: jumps to @{label}, which is in another part "
                            f"({label_section[label].strip('/-') or 'MAIN'}) - missions must stay separate")
    for key in sorted(gxt_used):
        if key not in keys:
            problems.append(f"text key '{key}' is used but not in {Path(text_path).name}")
        if len(key) > 7:
            problems.append(f"text key '{key}' is longer than 7 characters")
    for k, count in keys.items():
        if count > 1:
            problems.append(f"text key '{k}' is defined {count} times")
        if len(k) > 7:
            problems.append(f"text key '{k}' is longer than 7 characters")

    # condition blocks
    i = 0
    while i < len(code):
        n, text = code[i]
        if re.fullmatch(r"if( and| or)?", text):
            conds = 0
            j = i + 1
            while j < len(code) and not re.match(r"(jf|else_jump|004D:)\b", code[j][1]):
                conds += 1
                j += 1
            if j == len(code):
                problems.append(f"line {n}: 'if' with no jf after it")
            elif text == "if" and conds != 1:
                problems.append(f"line {n}: plain 'if' must have exactly 1 condition (has {conds}); use 'if and'/'if or'")
            elif not 1 <= conds <= 8:
                problems.append(f"line {n}: '{text}' has {conds} conditions (must be 1-8)")
            i = j
        i += 1

    # pinned variables: MAIN code (loader + PINNED block) must use every $VP_ name first
    if "VP_PINNED" in defined:
        main_vars, all_vars = set(), {}
        section = "MAIN"
        for n, raw in enumerate(lines, 1):
            if re.match(r"\s*//-+Mission", raw):
                section = "M"
            text = raw.split("//", 1)[0]
            if re.match(r"\s*(int|float)\s", text):
                continue                          # declarations don't place variables
            for v in re.findall(r"\$VP_\w+", text):
                all_vars.setdefault(v, n)
                if section == "MAIN":
                    main_vars.add(v)
        for v, n in sorted(all_vars.items(), key=lambda x: x[1]):
            if v not in main_vars:
                problems.append(f"line {n}: {v} isn't pinned in vcpd1984_vc.txt - rename a spare "
                                f"($VP_I.../$VP_F...) instead of adding a new name (saves would break)")

    unused = sorted(set(defined) - used)
    return problems, len(defined), len(gxt_used), unused


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    problems, nlabels, nkeys, unused = lint(argv[1:-1], argv[-1])
    print(f"{nlabels} labels, {nkeys} text keys used")
    if unused:
        print("Labels never jumped to (fine if they're fall-through):", ", ".join(unused))
    for p in problems:
        print("  [FAIL]", p)
    print("No problems found." if not problems else f"{len(problems)} problem(s).")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
