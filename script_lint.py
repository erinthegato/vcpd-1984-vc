#!/usr/bin/env python3
"""
Quick checks for a Sanny Builder script before you compile it.
  python script_lint.py vcpd1984_vc.txt vcpd_text.txt

Checks:
  - every @label that's jumped to exists, and no label is defined twice
  - every GXT key the script shows exists in the text file (and is <= 7 chars)
  - "if and" / "if or" blocks have 1-8 conditions (the game's limit)
  - lines that start a condition block are followed by "jf" / "else_jump"
"""
import re
import sys
from pathlib import Path


def lint(script_path, text_path):
    lines = Path(script_path).read_text(encoding="utf-8").splitlines()
    keys = {}
    for line in Path(text_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k = line.split("=", 1)[0].strip()
            keys[k] = keys.get(k, 0) + 1

    problems = []
    defined, used, gxt_used = {}, set(), set()
    code = []                                    # (line number, text without comments)
    for n, raw in enumerate(lines, 1):
        text = raw.split("//", 1)[0].strip()
        if not text:
            continue
        code.append((n, text))
        if text.startswith(":"):
            name = text[1:]
            if name in defined:
                problems.append(f"line {n}: label {name} defined twice (first on line {defined[name]})")
            defined[name] = n
        used.update(re.findall(r"@(\w+)", text))
        gxt_used.update(re.findall(r"(?:GXT|text_box|print_now|print_help|print_with_number_now)\s+'(\w+)'", text))

    for label in sorted(used - set(defined)):
        problems.append(f"jump to missing label @{label}")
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

    unused = sorted(set(defined) - used)
    return problems, len(defined), len(gxt_used), unused


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    problems, nlabels, nkeys, unused = lint(argv[1], argv[2])
    print(f"{nlabels} labels, {nkeys} text keys used")
    if unused:
        print("Labels never jumped to (fine if they're fall-through):", ", ".join(unused))
    for p in problems:
        print("  [FAIL]", p)
    print("No problems found." if not problems else f"{len(problems)} problem(s).")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
