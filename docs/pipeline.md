# The patch pipeline

One command turns a user's **stock `.SFL`** plus a **patch spec** into a **verified custom `.SFL`**, offline, with a
machine-readable pass/fail. It is the general, data-driven replacement for the two edits that
[`upstream/tools/t16_patches.py`](../upstream/tools/t16_patches.py) hard-codes in a Python dict: the mechanics are the
same, but what to change now lives in a JSON spec, a general applier reads it, and one orchestrator runs every offline
check.

**It never writes to a radio.** It only reads the stock file you give it and writes the one output `.SFL` you name. No
firmware is ever committed (AGENTS.md rule 3): specs carry only addresses, the old and new bytes, and the SHA-256 of the
stock file — never the firmware itself.

## The tool

[`tools/patchspec.py`](../tools/patchspec.py):

```
python3 -I tools/patchspec.py SPEC.json STOCK.SFL OUT.SFL [--report report.json]
```

It exits non-zero on the first failure and, with `--report`, always writes the JSON report (including on failure). In
order it:

1. **reads the spec** (JSON, below) and computes the SHA-256 of `STOCK.SFL`; it must equal the spec's `base_sha256`;
2. **decodes** `STOCK.SFL` with [`sfl_decode.py --raw`](../upstream/tools/sfl_decode.py), which also verifies the stock
   file's stored CRC;
3. **applies each run** to the decoded bytes: the current bytes at `offset` must equal `expect`; `new` must be the same
   length as `expect` (same-length edits only); runs may not overlap; the bytes are then replaced with `new`;
4. **re-encodes** with [`sfl_encode.py --header-from STOCK.SFL --tag <TAG>`](../upstream/tools/sfl_encode.py) to
   `OUT.SFL`. The comment box (including the stock build date) is copied verbatim, so the output is reproducible;
5. runs the **gates** below.

`patchspec.py` shells out to the upstream CLIs rather than importing them, so the verified mechanics stay in one place.

`OUT.SFL` must be named to match the DISPLAY update loader's file-name rule, `FT-710_<IMAGE>_V????.SFL` (for example
`FT-710_DISPLAY_V0108.SFL`); otherwise the acceptance gate rejects it, exactly as the radio would.

## The spec format

```json
{
  "image": "DISPLAY",
  "tag": "PC",
  "base_sha256": "7decf1c2d594c29d7a70602c309f7e57732110f64c0188137bd2afc85c5990ef",
  "description": "Boot-loader banner version string 'V01-02' -> 'T16-01'.",
  "runs": [
    { "offset": 3309781, "expect": "5630312d3032", "new": "5431362d3031" }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `image` | `DISPLAY`, `MAIN`, `IFDSP` or `SDR`. Informational, and used to find the protected-regions baseline. |
| `tag` | SFL tag passed to `sfl_encode`: `PC` (DISPLAY), `MC` (MAIN), `ID` (IFDSP), `SR` (SDR). |
| `base_sha256` | SHA-256 of the stock `.SFL` this spec was written for. The pipeline refuses any other input. |
| `description` | Free text. |
| `runs` | List of edits, applied in order. Each has an integer `offset` (into the decoded image), `expect` (hex bytes that must already be there) and `new` (hex bytes to write; same length as `expect`). |
| `baseline` | Optional. Explicit path to a protected-regions baseline. If absent, the pipeline derives one from `image` and the stock file's version (see gates). |

A complete, licence-safe example is checked in at
[`tools/tests/specs/banner_display_v0108.json`](../tools/tests/specs/banner_display_v0108.json).

### Future: the C-recompile build slot (documented, not implemented)

A spec may carry an optional `build` slot for a future C-recompile path, so that a run's bytes come from compiling C
sources rather than being written by hand:

```json
"build": { "c_sources": ["patches/foo/foo.c"], "targets": ["0x3280D5"] }
```

`patchspec.py` does **not** implement this. It applies byte runs only; if a spec contains `build` it is ignored and
noted in the report (`build_slot_ignored`). A later tool would compile the sources and emit the `runs` this pipeline
then applies and verifies.

## The gates

After re-encoding, every gate must pass or the run fails:

1. **round-trip** — decode `OUT.SFL` again and assert it equals the patched bytes.
2. **acceptance** — [`sfl_encode.py --check OUT.SFL`](../upstream/tools/sfl_encode.py): the DISPLAY update loader's own
   acceptance rules (tag line, salted CRC-32, file-name pattern, image shape).
3. **protected regions** — if a baseline exists for the image, run
   [`protected_check.py`](../upstream/tools/protected_check.py) on the stock vs patched decoded images. The baseline
   lists the regions (boot, bank selection, the updater, the flash driver) that a patch must leave byte-identical so a
   factory `.SFL` can always restore stock (AGENTS.md rule 4). If no baseline is found the gate is recorded as skipped.
   The baseline path is `upstream/docs/baselines/<IMAGE>_<version>_protected.json`, derived from `image` and the stock
   file's firmware version — for example
   [`upstream/docs/baselines/DISPLAY_V0108_protected.json`](../upstream/docs/baselines/DISPLAY_V0108_protected.json).

The report records every gate with its pass/fail and detail, plus the SHA-256 of the stock file, the decoded image, the
patched image and the output `.SFL`.

## MAIN (tag MC) is out of scope here

The shipped example is DISPLAY (tag `PC`), whose decoded payload is raw bytes, so a byte run is applied directly.
**MAIN (tag MC)** decodes to Motorola S-record **ASCII text**, not raw bytes. A byte edit there changes the text of an
S-record line and so invalidates that line's checksum; a correct MAIN spec needs S-record line-checksum fix-up runs
generated by the upstream Python tools. That is out of scope for this pipeline.

## How to run it

```
python3 -I tools/patchspec.py tools/tests/specs/banner_display_v0108.json \
    /path/to/FT-710_DISPLAY_V0108.SFL  /tmp/FT-710_DISPLAY_V0108.SFL  --report /tmp/report.json
```

The stock `.SFL` is yours and is never committed; keep it and all output outside the repository (the `.gitignore`
already excludes `*.SFL`, `*.bin` and `Firmware/`).

## How to run the tests

[`tools/tests/test_patchspec.py`](../tools/tests/test_patchspec.py) needs a stock DISPLAY image, which is never
committed. Point `FT710_DISPLAY_SFL` at your copy:

```
FT710_DISPLAY_SFL=/path/to/FT-710_DISPLAY_V0108.SFL python3 -I tools/tests/test_patchspec.py
```

With no copy available the tests SKIP (exit 0) and say so. When they run they check three things:

1. **Positive** — read the banner edit from `upstream/tools/t16_patches.py`, express it as a spec, run `patchspec.py`,
   and assert `OUT.SFL` is byte-identical to what `t16_patches.py` produces for that edit (apart from the comment-box
   build-date stamp, which `t16_patches.py` sets to today and `patchspec.py` copies from the stock file), and that every
   gate — including the protected-regions gate — passed.
2. **Negative** — a spec whose `expect` is wrong exits non-zero and writes no output.
3. **Negative** — a spec that edits a byte inside a protected region re-encodes cleanly but fails the protected-regions
   gate, so the run exits non-zero.

## Upstream dependency (pin note)

The protected-regions gate uses `upstream/tools/protected_check.py` and the `upstream/docs/baselines/` baselines, added
upstream in #278. If the `upstream/` submodule is pinned before that commit, the baseline is absent and the
protected-regions gate is recorded as skipped (the pipeline and the other gates still work); the protected-regions test
then cannot demonstrate a rejection. This branch advances the pin to the upstream commit that provides those files; the
four SFL tools (`sfl_decode.py`, `sfl_encode.py`, `sfl_header.py`, `t16_patches.py`) are byte-identical across that span,
so the byte-identical gate is unaffected.
