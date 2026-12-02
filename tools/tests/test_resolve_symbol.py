#!/usr/bin/env python3
"""Tests for tools/resolve_symbol.py.

Run directly (stdlib only, no radio, no firmware needed):

    python3 -I tools/tests/test_resolve_symbol.py

What it checks:
1. Known DISPLAY function names resolve to file_offset == (entry - 0x20100000), with the
   expected entry/size read straight from upstream/decomp/display/functions.tsv. If the
   pinned table ever changes the numbers, the test reads them again and still holds.
2. A known ASCII string is found in a decoded image: a synthetic image built in a temp
   file (licence-safe, deterministic, CI-friendly), and — when the environment variable
   RESOLVE_DISPLAY_BIN points to a real decoded DISPLAY image — the label "FT-710" too.
3. A bogus symbol name and an absent string each exit non-zero.

Exit status: 0 if every check passes, 1 otherwise.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

import resolve_symbol as rs  # noqa: E402

LOAD_BASE = 0x20100000
FUNCTIONS_TSV = os.path.join(REPO_ROOT, "upstream", "decomp", "display", "functions.tsv")

# Known DISPLAY functions to resolve. These names are stable in functions.tsv at the
# pinned upstream commit; the expected entry/size are not hardcoded here but read from
# the table, so the test proves the arithmetic, not a frozen number.
KNOWN_FUNCS = ["reset_in_ram", "wdt_system_reset", "fb_clear_all"]

_failures = []


def check(cond, msg):
    if cond:
        print(f"  ok: {msg}")
    else:
        print(f"  FAIL: {msg}")
        _failures.append(msg)


def table_entry(name):
    """Return (entry_addr, size) for name, read directly from functions.tsv."""
    for addr, sym, size in rs._iter_rows(FUNCTIONS_TSV):
        if sym == name:
            return addr, size
    raise AssertionError(f"{name} missing from {FUNCTIONS_TSV}")


def test_known_functions():
    print("test_known_functions:")
    for name in KNOWN_FUNCS:
        entry, size = table_entry(name)
        result = rs.resolve_name(name)
        expected_offset = entry - LOAD_BASE
        check(result["offset"] == expected_offset,
              f"{name}: offset {result['offset_hex']} == (entry {entry:#x} - base) = {expected_offset:#x}")
        check(result["runtime_address"] == f"{entry:#010x}",
              f"{name}: runtime_address {result['runtime_address']} matches table entry")
        check(result["size"] == size, f"{name}: size {result['size']} matches table size {size}")


def test_string_synthetic():
    print("test_string_synthetic:")
    label = "FT-710 CUSTOM"  # licence-safe UI/label text
    blob = b"\x00" * 16 + label.encode("ascii") + b"\xff" * 8 + label.encode("ascii")
    fd, path = tempfile.mkstemp(suffix=".bin")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(blob)
        with open(path, "rb") as fh:
            result = rs.resolve_string(label, fh.read())
        check(result["length"] == len(label), f"length {result['length']} == {len(label)}")
        check(result["count"] == 2, f"found {result['count']} occurrences (expected 2)")
        check(result["offsets"][0]["dec"] == 16, f"first offset {result['offsets'][0]['hex']} == 0x10")
        expected_second = 16 + len(label) + 8
        check(result["offsets"][1]["dec"] == expected_second,
              f"second offset {result['offsets'][1]['hex']} == {expected_second:#x}")
    finally:
        os.remove(path)


def test_string_real_image():
    path = os.environ.get("RESOLVE_DISPLAY_BIN")
    if not path or not os.path.exists(path):
        print("test_string_real_image: skipped (set RESOLVE_DISPLAY_BIN to a decoded image)")
        return
    print("test_string_real_image:")
    with open(path, "rb") as fh:
        result = rs.resolve_string("FT-710", fh.read())
    check(result["count"] >= 1, f"'FT-710' found {result['count']} time(s) in {os.path.basename(path)}")
    check(result["length"] == 6, "length == 6")


def test_errors():
    print("test_errors:")
    try:
        rs.resolve_name("this_symbol_does_not_exist_xyz")
        check(False, "bogus name should raise ResolveError")
    except rs.ResolveError:
        check(True, "bogus name raises ResolveError")
    # The CLI must exit non-zero on a bogus name.
    rc = rs.main([os.devnull, "this_symbol_does_not_exist_xyz"])
    check(rc != 0, f"CLI exits non-zero on bogus name (rc={rc})")
    # And on an absent string.
    fd, path = tempfile.mkstemp(suffix=".bin")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(b"nothing to see here")
        rc = rs.main([path, "--string", "ABSENT_STRING_ZZZ"])
        check(rc != 0, f"CLI exits non-zero on absent string (rc={rc})")
    finally:
        os.remove(path)


def main():
    test_known_functions()
    test_string_synthetic()
    test_string_real_image()
    test_errors()
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s) failed")
        return 1
    print("PASSED: all checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
