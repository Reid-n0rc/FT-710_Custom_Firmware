#!/usr/bin/env python3
"""Tests for tools/patchspec.py (docs/pipeline.md, "How to run the tests").

Run:  FT710_DISPLAY_SFL=/path/to/FT-710_DISPLAY_V0108.SFL python3 -I tools/tests/test_patchspec.py

The stock DISPLAY .SFL is never committed (AGENTS.md rule 3). Point FT710_DISPLAY_SFL at
your own copy. With no copy available the tests SKIP (exit 0) and say so.

Three cases:
  1. Positive: read the banner edit from upstream/tools/t16_patches.py, express it as a
     spec, run patchspec, and assert OUT.SFL is byte-identical to what t16_patches.py
     produces for that edit (apart from the build-date stamp in the comment box) and that
     every gate -- including the protected-regions gate -- passed.
  2. Negative: a spec whose `expect` is wrong exits non-zero before any file is written.
  3. Negative: a spec that edits a byte inside a protected region re-encodes fine but
     fails the protected_check gate, so patchspec exits non-zero.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
UP_TOOLS = os.path.join(ROOT, "upstream", "tools")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, UP_TOOLS)

import patchspec            # noqa: E402  (tools/patchspec.py)
import sfl_decode           # noqa: E402  (upstream)
import sfl_header           # noqa: E402  (upstream)
import t16_patches          # noqa: E402  (upstream)

OUT_NAME = "FT-710_DISPLAY_V0108.SFL"   # must match the loader's fwname pattern
DATE_LINE = slice(5 * 64, 6 * 64)       # comment-box line that carries the build DATE


def find_stock():
    env = os.environ.get("FT710_DISPLAY_SFL")
    if env and os.path.exists(env):
        return env
    return None


def run_patchspec(spec_obj, stock, out, report, tmp):
    spec_path = os.path.join(tmp, "spec.json")
    with open(spec_path, "w", encoding="utf-8") as fh:
        json.dump(spec_obj, fh)
    with redirect_stdout(io.StringIO()):
        rc = patchspec.main([spec_path, stock, out] + (["--report", report] if report else []))
    return rc


def decoded_stock_bytes(stock):
    data = open(stock, "rb").read()
    h = sfl_header.parse(data)
    return bytearray(sfl_decode.decode(data[h["payload_offset"]:]))


def t16_reference(stock, tmp):
    """Drive t16_patches.build("banner") to produce the reference SFL it would build."""
    t16_patches.SRC = stock
    t16_patches.OUT = os.path.join(tmp, "t16out")
    with redirect_stdout(io.StringIO()):
        ok = t16_patches.build("banner")
    assert ok, "t16_patches.build('banner') reported failure"
    return os.path.join(tmp, "t16out", "banner", os.path.basename(stock))


def subdir(tmp, name):
    d = os.path.join(tmp, name)
    os.makedirs(d, exist_ok=True)
    return d


def test_positive(stock, tmp):
    tmp = subdir(tmp, "positive")
    # (1) read the licence-safe banner edit from t16_patches.
    off, old, new = t16_patches.PATCHES["banner"][0]
    spec = {
        "image": "DISPLAY", "tag": "PC",
        "base_sha256": patchspec.sha256_file(stock),
        "description": "banner version string V01-02 -> T16-01 (from t16_patches.py)",
        "runs": [{"offset": off, "expect": old.hex(), "new": new.hex()}],
    }
    out = os.path.join(tmp, OUT_NAME)
    report = os.path.join(tmp, "report.json")
    rc = run_patchspec(spec, stock, out, report, tmp)
    assert rc == 0, "patchspec should succeed on the banner spec"
    rep = json.load(open(report))
    assert rep["ok"] is True
    gates = {g["name"]: g for g in rep["gates"]}
    for name in ("round_trip", "sfl_check", "protected_regions"):
        assert gates[name]["ok"], f"gate {name} should pass"
    assert not gates["protected_regions"].get("skipped"), \
        "protected-regions gate should actually run (baseline must be present)"

    # byte-identical to t16_patches, apart from the comment-box build-date line.
    ref = t16_reference(stock, tmp)
    a = open(out, "rb").read()
    b = open(ref, "rb").read()
    assert a[sfl_header.PAYLOAD_OFF:] == b[sfl_header.PAYLOAD_OFF:], \
        "encoded payload must be byte-identical to t16_patches output"
    diff = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
    assert len(a) == len(b) and all(DATE_LINE.start <= i < DATE_LINE.stop for i in diff), \
        f"only the DATE line may differ, got diffs at {[hex(i) for i in diff]}"
    norm = bytearray(b)
    norm[DATE_LINE] = a[DATE_LINE]             # neutralise the build-date stamp
    assert bytes(norm) == a, "byte-identical to t16_patches once the build date is matched"
    print(f"  positive: OUT.SFL == t16_patches banner output (modulo DATE line); "
          f"{len(diff)} date byte(s) differ; all gates passed")


def test_wrong_expect(stock, tmp):
    tmp = subdir(tmp, "wrong_expect")
    off = t16_patches.PATCHES["banner"][0][0]
    # same length as the real edit (3 bytes) but the wrong expected bytes: "000000"
    # will not match the stock bytes ("V01" = 0x563031), so the applier refuses.
    spec = {
        "image": "DISPLAY", "tag": "PC",
        "base_sha256": patchspec.sha256_file(stock),
        "description": "wrong expect",
        "runs": [{"offset": off, "expect": "000000", "new": "313233"}],
    }
    out = os.path.join(tmp, OUT_NAME)
    report = os.path.join(tmp, "report_bad.json")
    rc = run_patchspec(spec, stock, out, report, tmp)
    assert rc != 0, "patchspec must exit non-zero when expect is wrong"
    rep = json.load(open(report))
    assert rep["ok"] is False and "expected" in (rep["error"] or ""), rep["error"]
    assert not os.path.exists(out), "no OUT.SFL should be written when a run's expect is wrong"
    print(f"  negative (wrong expect): exit {rc}, error = {rep['error']!r}")


def test_protected_region(stock, tmp):
    tmp = subdir(tmp, "protected_region")
    # pick an offset inside the boot_select_bank region (0x20100ABC..0x20100BA8) of
    # upstream/docs/baselines/DISPLAY_V0108_protected.json. file offset = addr - 0x20100000.
    off = 0xABC
    img = decoded_stock_bytes(stock)
    cur = img[off]
    spec = {
        "image": "DISPLAY", "tag": "PC",
        "base_sha256": patchspec.sha256_file(stock),
        "description": "edit inside the boot_select_bank protected region (must be rejected)",
        "runs": [{"offset": off, "expect": f"{cur:02x}", "new": f"{cur ^ 0xFF:02x}"}],
    }
    out = os.path.join(tmp, OUT_NAME)
    report = os.path.join(tmp, "report_prot.json")
    rc = run_patchspec(spec, stock, out, report, tmp)
    assert rc != 0, "patchspec must exit non-zero when a protected region is touched"
    rep = json.load(open(report))
    gates = {g["name"]: g for g in rep["gates"]}
    assert gates["round_trip"]["ok"] and gates["sfl_check"]["ok"], \
        "the edit is a valid image; only the protected gate should fail"
    assert gates["protected_regions"]["ok"] is False, \
        "protected-regions gate must fail for an edit inside a protected region"
    print(f"  negative (protected region @0x{off:X}): exit {rc}, "
          f"failing gate = protected_regions")


def main():
    stock = find_stock()
    if not stock:
        print("SKIP: set FT710_DISPLAY_SFL to a stock FT-710_DISPLAY_V0108.SFL to run these tests")
        return 0
    print(f"stock: {stock}")
    with tempfile.TemporaryDirectory(prefix="patchspec-test-") as tmp:
        test_positive(stock, tmp)
        test_wrong_expect(stock, tmp)
        test_protected_region(stock, tmp)
    print("ALL TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
