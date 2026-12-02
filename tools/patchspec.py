#!/usr/bin/env python3
"""Data-driven FT-710 patch pipeline: {stock .SFL} + {patch spec} -> verified custom .SFL.

Usage:
  python3 -I tools/patchspec.py SPEC.json STOCK.SFL OUT.SFL [--report report.json]

This is the general applier/orchestrator that replaces the two hard-coded edits in
upstream/tools/t16_patches.py with a reusable JSON spec, a general applier and one
command that also runs every offline verification gate. It never talks to a radio and
never writes firmware anywhere but the OUT path you give it (docs/pipeline.md).

What it does, in order (exits non-zero on the first failure, and always writes the JSON
report when --report is given, including on failure):

  a. read SPEC.json (schema below) and compute the SHA-256 of STOCK.SFL;
     assert it equals the spec's base_sha256;
  b. decode STOCK.SFL with `sfl_decode.py --raw` (this also verifies the stock CRC);
  c. apply each run to the decoded bytes: the current bytes at `offset` must equal
     `expect` (hex); `new` (hex) must be the same length as `expect`; runs may not
     overlap; replace the bytes with `new`;
  d. re-encode with `sfl_encode.py --header-from STOCK.SFL --tag <TAG>` to OUT.SFL;
  e. gates: round-trip (decode OUT.SFL again, must equal the patched bytes),
     `sfl_encode.py --check OUT.SFL` (the DISPLAY update loader's acceptance rules),
     and -- if a protected-regions baseline exists for the image --
     `protected_check.py` on the stock vs patched decoded images.

Spec schema (JSON):
  {
    "image": "DISPLAY",             # one of DISPLAY, MAIN, IFDSP, SDR (informational;
                                    #   also used to find the protected-regions baseline)
    "tag":   "PC",                  # SFL tag passed to sfl_encode: PC/MC/ID/SR
    "base_sha256": "<sha256 of the stock .SFL>",
    "description": "...",           # free text
    "runs": [
      {"offset": 3309781, "expect": "563031...", "new": "543136..."}
    ],
    "baseline": "optional/path.json"   # optional explicit protected-regions baseline;
                                       #   if absent, derived from image + stock version
  }

Documented but NOT implemented here -- the future C-recompile build path. A spec may
carry an optional "build" slot that a later tool would consume to compile C sources into
the bytes a run installs (out of scope for this pipeline, which only applies byte runs):
  "build": { "c_sources": ["patches/foo/foo.c"], "targets": ["0x3280D5"] }
If a spec contains "build", this tool ignores it and notes it in the report.

MAIN (tag MC) images decode to S-record ASCII text, not raw bytes; a byte run there must
be followed by S-record line-checksum fix-up runs that the upstream Python tools generate.
That is out of scope for this tool (see docs/pipeline.md); the shipped example uses
DISPLAY (tag PC), whose decoded payload is raw bytes.

Prefer the upstream CLIs: this tool shells out to upstream/tools/*.py rather than
importing them, so the verified mechanics stay in one place.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UP_TOOLS = os.path.join(ROOT, "upstream", "tools")
BASELINE_DIR = os.path.join(ROOT, "upstream", "docs", "baselines")
SFL_DECODE = os.path.join(UP_TOOLS, "sfl_decode.py")
SFL_ENCODE = os.path.join(UP_TOOLS, "sfl_encode.py")
PROTECTED_CHECK = os.path.join(UP_TOOLS, "protected_check.py")


class PipelineError(Exception):
    """A failure that should be recorded in the report and exit the tool non-zero."""


def run_tool(script, args):
    """Run `python3 -I <script> <args>` and return the CompletedProcess (never raises)."""
    return subprocess.run([sys.executable, "-I", script, *args],
                          capture_output=True, text=True)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def load_spec(path):
    with open(path, encoding="utf-8") as fh:
        spec = json.load(fh)
    for key in ("image", "tag", "base_sha256", "runs"):
        if key not in spec:
            raise PipelineError(f"spec is missing required key {key!r}")
    if not isinstance(spec["runs"], list) or not spec["runs"]:
        raise PipelineError("spec 'runs' must be a non-empty list")
    return spec


def compact_version(text):
    """FIRM VERSION 'V01-08' -> 'V0108' (keep letters and digits only)."""
    return re.sub(r"[^0-9A-Za-z]", "", text or "")


def decode_sfl(sfl_path, out_bin):
    """Shell out to sfl_decode.py --raw; returns (tag, version) parsed from its stdout.

    sfl_decode exits non-zero when the stored CRC does not match the payload, so a clean
    return proves the stock CRC was verified."""
    cp = run_tool(SFL_DECODE, ["--raw", sfl_path, out_bin])
    if cp.returncode != 0:
        raise PipelineError(f"sfl_decode failed for {sfl_path}:\n{cp.stdout}{cp.stderr}")
    tag = version = None
    m = re.search(r"tag=(\S+)", cp.stdout)
    if m:
        tag = m.group(1)
    m = re.search(r"version=(\S+)", cp.stdout)
    if m:
        version = m.group(1)
    return tag, version


def apply_runs(image, runs):
    """Apply the spec's runs to a bytearray image in order, with full checking."""
    touched = []
    applied = []
    for i, run in enumerate(runs):
        for key in ("offset", "expect", "new"):
            if key not in run:
                raise PipelineError(f"run {i} is missing {key!r}")
        off = run["offset"]
        if not isinstance(off, int) or off < 0:
            raise PipelineError(f"run {i}: offset must be a non-negative integer")
        try:
            expect = bytes.fromhex(run["expect"])
            new = bytes.fromhex(run["new"])
        except ValueError as e:
            raise PipelineError(f"run {i}: bad hex ({e})")
        if len(new) != len(expect):
            raise PipelineError(
                f"run {i}: new is {len(new)} bytes but expect is {len(expect)} "
                "(same-length edits only)")
        end = off + len(expect)
        if end > len(image):
            raise PipelineError(f"run {i}: offset 0x{off:X}..0x{end:X} is past the image "
                                f"({len(image)} bytes)")
        for a, b in touched:
            if off < b and a < end:
                raise PipelineError(f"run {i}: offset 0x{off:X}..0x{end:X} overlaps an "
                                    f"earlier run 0x{a:X}..0x{b:X}")
        have = bytes(image[off:end])
        if have != expect:
            raise PipelineError(f"run {i}: bytes at 0x{off:X} are {have.hex()}, "
                                f"spec expected {expect.hex()}")
        image[off:end] = new
        touched.append((off, end))
        applied.append({"offset": off, "expect": expect.hex(), "new": new.hex(),
                        "length": len(new)})
    return applied


def find_baseline(spec, version):
    """Return a protected-regions baseline path if one exists, else None."""
    explicit = spec.get("baseline")
    if explicit:
        path = explicit if os.path.isabs(explicit) else os.path.join(ROOT, explicit)
        return path if os.path.exists(path) else None
    ver = compact_version(version)
    if not ver:
        return None
    cand = os.path.join(BASELINE_DIR, f"{spec['image']}_{ver}_protected.json")
    return cand if os.path.exists(cand) else None


def main(argv):
    ap = argparse.ArgumentParser(description="FT-710 data-driven patch pipeline")
    ap.add_argument("spec")
    ap.add_argument("stock")
    ap.add_argument("out")
    ap.add_argument("--report")
    args = ap.parse_args(argv)

    report = {
        "spec": os.path.abspath(args.spec),
        "stock": os.path.abspath(args.stock),
        "out": os.path.abspath(args.out),
        "ok": False,
        "gates": [],
        "error": None,
    }

    def gate(name, ok, detail=""):
        report["gates"].append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            raise PipelineError(f"gate {name} failed: {detail}")

    try:
        spec = load_spec(args.spec)
        report["image"] = spec["image"]
        report["tag"] = spec["tag"]
        report["description"] = spec.get("description", "")
        if "build" in spec:
            report["build_slot_ignored"] = spec["build"]

        # (a) stock SHA-256 == base_sha256
        stock_sha = sha256_file(args.stock)
        report["stock_sha256"] = stock_sha
        report["base_sha256"] = spec["base_sha256"]
        if stock_sha.lower() != str(spec["base_sha256"]).lower():
            raise PipelineError(f"stock SHA-256 {stock_sha} != spec base_sha256 "
                                f"{spec['base_sha256']}")

        with tempfile.TemporaryDirectory(prefix="patchspec-") as tmp:
            stock_bin = os.path.join(tmp, "stock.bin")
            patched_bin = os.path.join(tmp, "patched.bin")
            roundtrip_bin = os.path.join(tmp, "roundtrip.bin")

            # (b) decode + verify stock CRC
            tag, version = decode_sfl(args.stock, stock_bin)
            report["stock_tag"] = tag
            report["stock_version"] = version
            with open(stock_bin, "rb") as fh:
                image = bytearray(fh.read())
            report["decoded_sha256"] = sha256_bytes(bytes(image))

            # (c) apply runs
            report["runs"] = apply_runs(image, spec["runs"])
            with open(patched_bin, "wb") as fh:
                fh.write(image)
            report["patched_sha256"] = sha256_bytes(bytes(image))

            # (d) re-encode
            enc = run_tool(SFL_ENCODE, ["--header-from", args.stock, "--tag",
                                        spec["tag"], patched_bin, args.out])
            if enc.returncode != 0:
                raise PipelineError(f"sfl_encode failed:\n{enc.stdout}{enc.stderr}")
            report["out_sha256"] = sha256_file(args.out)

            # (e) gate: round-trip
            cp = run_tool(SFL_DECODE, ["--raw", args.out, roundtrip_bin])
            rt_ok = cp.returncode == 0
            if rt_ok:
                with open(roundtrip_bin, "rb") as fh:
                    rt_ok = fh.read() == bytes(image)
            gate("round_trip", rt_ok,
                 "decode(OUT.SFL) equals the patched bytes" if rt_ok
                 else f"round-trip mismatch:\n{cp.stdout}{cp.stderr}")

            # (e) gate: acceptance check
            chk = run_tool(SFL_ENCODE, ["--check", args.out])
            gate("sfl_check", chk.returncode == 0,
                 chk.stdout.strip() or chk.stderr.strip())

            # (e) gate: protected regions (only if a baseline exists)
            baseline = find_baseline(spec, version)
            if baseline:
                pc = run_tool(PROTECTED_CHECK, [baseline, stock_bin, patched_bin])
                gate("protected_regions", pc.returncode == 0,
                     pc.stdout.strip() or pc.stderr.strip())
                report["baseline"] = os.path.abspath(baseline)
            else:
                report["gates"].append({"name": "protected_regions", "ok": True,
                                        "detail": "skipped: no baseline for this image",
                                        "skipped": True})
                report["baseline"] = None

        report["ok"] = True

    except PipelineError as e:
        report["error"] = str(e)
    except (OSError, json.JSONDecodeError, ValueError) as e:
        report["error"] = f"{type(e).__name__}: {e}"

    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, sort_keys=True)
            fh.write("\n")

    if report["ok"]:
        print(f"PASS: {args.out}")
        for g in report["gates"]:
            flag = "skip" if g.get("skipped") else "ok"
            print(f"  {flag:>4} {g['name']}")
        return 0
    print(f"FAIL: {report['error']}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
