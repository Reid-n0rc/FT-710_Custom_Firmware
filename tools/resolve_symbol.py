#!/usr/bin/env python3
"""resolve_symbol.py — turn a DISPLAY symbol name or literal string into a file offset.

A patch spec should be able to name a DISPLAY function, symbol or literal ASCII string
instead of carrying a raw file offset. This standalone resolver does that lookup and
nothing else: it is read-only, it never touches a radio, and it has no dependency on the
patch-spec / pipeline code (issue #11) — a separate pull request wires it in (issue #12).

Usage:
    python3 -I tools/resolve_symbol.py DECODED.bin NAME
    python3 -I tools/resolve_symbol.py DECODED.bin --string "text"

NAME path:
    Looks NAME up in the committed DISPLAY symbol tables (see TABLES below). The tables
    give a runtime address and, for functions, a size. The DISPLAY image loads at
    0x20100000 (on-chip RAM) with file offset 0 == 0x20100000
    [fact, upstream@12a9988 upstream/docs/memory-maps.md "Load base: 0x20100000"], so:

        file_offset = runtime_address - 0x20100000

    Prints a small JSON object with the runtime address, the file offset (hex and
    decimal) and the size.

--string path:
    Finds every byte offset of the ASCII TEXT in DECODED.bin and its length. Prints a
    small JSON object with the length, the match count and every offset (hex and decimal).

A name that is not in any table, or a string that is not in the image, is an error:
a message goes to stderr and the exit status is non-zero.

DECODED.bin is a decoded DISPLAY image (for example produced by
`python3 -I upstream/tools/sfl_decode.py --raw <...>_DISPLAY_*.SFL out.bin`). It is never
committed (AGENTS.md hard rule 3). The .bin argument is only read for --string; a NAME
lookup does not read it, but the argument is still required so the CLI shape is uniform.
"""
import argparse
import json
import os
import sys

# DISPLAY load base: file offset 0 maps to runtime address 0x20100000.
# [fact, upstream@12a9988] upstream/docs/memory-maps.md, "DISPLAY (PC image ...)":
#   "Load base: 0x20100000 (on-chip RAM). File offset 0 = 0x20100000".
LOAD_BASE = 0x20100000

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Symbol tables, searched in this order. The first is always present at the pinned
# upstream commit; the other two are optional (they may not exist at every pin) and are
# skipped silently when absent. All are read-only.
TABLES = [
    os.path.join(REPO_ROOT, "upstream", "decomp", "display", "functions.tsv"),
    os.path.join(REPO_ROOT, "upstream", "src", "display", "aliases.tsv"),
    os.path.join(REPO_ROOT, "upstream", "src", "display", "data_symbols.tsv"),
]

# Accepted column spellings, so the reader works across the tables.
ADDR_KEYS = ("entry", "address", "addr", "vma")
NAME_KEYS = ("name", "symbol", "alias")
SIZE_KEYS = ("size", "length", "len")


class ResolveError(Exception):
    """A lookup that could not be satisfied (bad name, bad string, bad address)."""


def _split(line):
    return line.rstrip("\n").split("\t")


def _iter_rows(path):
    """Yield (address:int, name:str, size:int|None) for each data row of a TSV table.

    Comment lines (starting with '#') and blank lines are skipped. If the first data row
    looks like a header (its address cell is not hex), it is used to locate the address,
    name and size columns; otherwise columns default to 0=address, 1=name, 2=size.
    """
    with open(path, encoding="utf-8") as fh:
        lines = [ln for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        return
    addr_col, name_col, size_col = 0, 1, 2
    first = _split(lines[0])
    lower = [c.strip().lower() for c in first]
    is_header = not _is_hex(first[addr_col]) if first else False
    if is_header:
        def find(keys, default):
            for i, c in enumerate(lower):
                if c in keys:
                    return i
            return default
        addr_col = find(ADDR_KEYS, 0)
        name_col = find(NAME_KEYS, 1)
        size_col = find(SIZE_KEYS, 2)
        lines = lines[1:]
    for raw in lines:
        cols = _split(raw)
        if len(cols) <= max(addr_col, name_col):
            continue
        addr_s = cols[addr_col].strip()
        name = cols[name_col].strip()
        if not addr_s or not name or not _is_hex(addr_s):
            continue
        size = None
        if size_col is not None and len(cols) > size_col:
            size_s = cols[size_col].strip()
            if size_s:
                try:
                    size = int(size_s, 16) if size_s.lower().startswith("0x") else int(size_s)
                except ValueError:
                    size = None
        yield int(addr_s, 16), name, size


def _is_hex(s):
    s = s.strip()
    if not s:
        return False
    s = s[2:] if s.lower().startswith("0x") else s
    try:
        int(s, 16)
        return True
    except ValueError:
        return False


def resolve_name(name):
    """Resolve a symbol name to its runtime address, file offset and size.

    Returns a dict. Raises ResolveError if the name is in no table, or if its runtime
    address lies below the DISPLAY load base (not inside the DISPLAY image).
    """
    for path in TABLES:
        if not os.path.exists(path):
            continue
        for addr, sym, size in _iter_rows(path):
            if sym == name:
                if addr < LOAD_BASE:
                    raise ResolveError(
                        f"{name!r} resolves to {addr:#010x}, below the DISPLAY load base "
                        f"{LOAD_BASE:#010x}; it is not inside the DISPLAY image")
                offset = addr - LOAD_BASE
                return {
                    "query": name,
                    "kind": "symbol",
                    "runtime_address": f"{addr:#010x}",
                    "offset": offset,
                    "offset_hex": f"{offset:#x}",
                    "size": size,
                    "source": os.path.relpath(path, REPO_ROOT),
                }
    searched = [os.path.relpath(p, REPO_ROOT) for p in TABLES if os.path.exists(p)]
    raise ResolveError(f"symbol {name!r} not found in: {', '.join(searched)}")


def resolve_string(text, blob):
    """Find every offset of ASCII TEXT in BLOB. Raises ResolveError if absent."""
    try:
        needle = text.encode("ascii")
    except UnicodeEncodeError:
        raise ResolveError(f"--string value {text!r} is not ASCII")
    if not needle:
        raise ResolveError("--string value is empty")
    offsets = []
    start = 0
    while True:
        i = blob.find(needle, start)
        if i < 0:
            break
        offsets.append(i)
        start = i + 1
    if not offsets:
        raise ResolveError(f"string {text!r} not found in the decoded image")
    return {
        "query": text,
        "kind": "string",
        "length": len(needle),
        "count": len(offsets),
        "offsets": [{"dec": o, "hex": f"{o:#x}"} for o in offsets],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="resolve_symbol.py",
        description="Resolve a DISPLAY symbol name or literal string to a file offset (read-only).")
    ap.add_argument("binary", help="decoded DISPLAY image (read only for --string)")
    ap.add_argument("name", nargs="?", help="symbol / function name to resolve")
    ap.add_argument("--string", dest="string", metavar="TEXT",
                    help="resolve the byte offset(s) of this ASCII string in the image")
    args = ap.parse_args(argv)

    if (args.name is None) == (args.string is None):
        ap.error("give exactly one of NAME or --string TEXT")

    try:
        if args.string is not None:
            with open(args.binary, "rb") as fh:
                blob = fh.read()
            result = resolve_string(args.string, blob)
        else:
            result = resolve_name(args.name)
    except ResolveError as exc:
        print(f"resolve_symbol: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"resolve_symbol: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
