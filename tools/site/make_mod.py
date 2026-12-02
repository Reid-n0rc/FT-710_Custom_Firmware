#!/usr/bin/env python3
"""Fill in the four SHA-256 safety pins of a browser-patcher mod file.

Usage:
  python3 -I tools/site/make_mod.py --stock STOCK.SFL --mod site/mods/NAME.json [--write]

The mod file (site/mods/*.json) describes a cosmetic, same-length, byte-for-byte
patch to the DECODED firmware image of one specific stock .SFL (see docs/site.md).
It carries the human name/description, which image+version it targets, the edit
list, and four SHA-256 "safety pins". This tool recomputes those pins from the
real stock file so the browser page (and anyone re-checking) can refuse to produce
a download unless every stage matches.

It does the exact same decode -> apply -> re-encode the browser engine (site/sfl.js)
does, using THIS repository's own Python tools (upstream/tools/sfl_*.py), so the
pins are authoritative. It never writes firmware bytes to disk; it only reads the
stock file the operator already owns and prints/writes JSON of hashes and edits.

The four pins (docs/site.md, "Four-hash safety model"):
  input_sfl     SHA-256 of the stock .SFL the user supplies
  input_image   SHA-256 of the decoded image (payload) of that stock .SFL
  output_image  SHA-256 of the decoded image after the edits are applied
  output_sfl    SHA-256 of the re-encoded .SFL (corrected salted CRC-32)

Mod JSON shape (pins may be absent or placeholder; this tool fills them):
  {
    "name": "...", "description": "...",
    "target": {"tag": "PC", "version": "V01-08", "image": "DISPLAY",
               "input_sfl_name": "FT-710_DISPLAY_V0108.SFL"},
    "edits": [ {"offset": 205581, "old": "<hex>", "new": "<hex>", "note": "..."} ],
    "pins": {"input_sfl": "", "input_image": "", "output_image": "", "output_sfl": ""}
  }

Only raw-payload images (tag PC = DISPLAY, ID = IFDSP) are supported here and by the
browser engine: for those the decoded image is exactly the decoded payload. MAIN (MC,
S-records) and SDR (SR, ASCII hex) are out of scope for the browser patcher.
"""
import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "upstream", "tools"))
import sfl_decode  # noqa: E402  (our own upstream tool)
import sfl_encode  # noqa: E402
import sfl_header  # noqa: E402

RAW_TAGS = {"PC", "ID"}


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def apply_edits(image, edits):
    """Return a new bytes with the edits applied. Verifies old bytes and lengths."""
    out = bytearray(image)
    seen = []
    for i, e in enumerate(edits):
        off = e["offset"]
        old = bytes.fromhex(e["old"])
        new = bytes.fromhex(e["new"])
        if len(old) != len(new):
            raise ValueError(f"edit {i}: old/new length differ ({len(old)} != {len(new)}); edits must be same-length")
        if off < 0 or off + len(old) > len(out):
            raise ValueError(f"edit {i}: offset 0x{off:X}+{len(old)} outside image ({len(out)} bytes)")
        for s0, s1 in seen:
            if off < s1 and off + len(old) > s0:
                raise ValueError(f"edit {i}: overlaps an earlier edit")
        seen.append((off, off + len(old)))
        if bytes(out[off:off + len(old)]) != old:
            raise ValueError(f"edit {i}: expected old bytes {old!r} at 0x{off:X}, "
                             f"found {bytes(out[off:off + len(old)])!r}")
        out[off:off + len(old)] = new
    return bytes(out)


def rebuild_sfl(stock_bytes, header, new_image):
    """Re-encode new_image into a .SFL: original comment box + fresh tag line + encoded payload.

    Matches site/sfl.js encodeSfl() byte for byte, and reproduces the stock file exactly when
    new_image equals the decoded payload (verified in tools/site tests / cross-validation).
    """
    enc = sfl_encode.encode(new_image)
    crc = sfl_decode.sfl_crc(enc)
    total = sfl_header.PAYLOAD_OFF + len(enc)
    tagline = sfl_encode.make_tagline(header["tag"], total, crc)
    return stock_bytes[:sfl_header.COMMENT_LEN] + tagline + enc


def compute_pins(stock_path, mod):
    with open(stock_path, "rb") as fh:
        stock = fh.read()
    header = sfl_header.parse(stock)
    tag = header["tag"]
    if tag not in RAW_TAGS:
        raise SystemExit(f"tag {tag} is not a raw-payload image (only PC/ID supported)")
    want_tag = mod.get("target", {}).get("tag")
    if want_tag and want_tag != tag:
        raise SystemExit(f"stock tag {tag} != mod target tag {want_tag}")
    payload = stock[header["payload_offset"]:]
    crc = sfl_decode.sfl_crc(payload)
    if crc != header["checksum"]:
        raise SystemExit(f"stock {stock_path}: CRC mismatch (computed {crc:08X}, header {header['checksum']:08X})")
    image = sfl_decode.decode(payload)          # decoded image == decoded payload for PC/ID
    new_image = apply_edits(image, mod["edits"])
    out_sfl = rebuild_sfl(stock, header, new_image)
    # Round-trip sanity: our re-encode must decode back to the patched image.
    assert sfl_decode.decode(out_sfl[header["payload_offset"]:]) == new_image
    return {
        "input_sfl": sha256(stock),
        "input_image": sha256(image),
        "output_image": sha256(new_image),
        "output_sfl": sha256(out_sfl),
    }


def main(argv):
    ap = argparse.ArgumentParser(description="Fill the four SHA-256 pins of a browser-patcher mod file.")
    ap.add_argument("--stock", required=True, help="path to the stock .SFL the mod targets (not committed)")
    ap.add_argument("--mod", required=True, help="path to the mod JSON (site/mods/*.json)")
    ap.add_argument("--write", action="store_true", help="write the pins back into the mod file (default: print JSON)")
    args = ap.parse_args(argv)

    with open(args.mod, encoding="utf-8") as fh:
        mod = json.load(fh)
    pins = compute_pins(args.stock, mod)
    mod["pins"] = pins
    text = json.dumps(mod, indent=2, ensure_ascii=False) + "\n"
    if args.write:
        with open(args.mod, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"wrote pins to {args.mod}:")
        for k, v in pins.items():
            print(f"  {k} = {v}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
