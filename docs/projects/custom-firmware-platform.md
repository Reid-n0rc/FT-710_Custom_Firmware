# Custom-firmware platform

## Summary

Let **anyone — a person or an AI agent — turn their own stock FT-710 firmware into a custom image**, and publish a GitHub Pages site that does for the FT-710 what the sq9pd page does for the FTX-1: you upload your *own* stock `.SFL`, it patches it entirely in your browser, and hands back the modified file. No Yaesu-copyrighted firmware is ever hosted; nothing is flashed without the owner's per-action approval ([safety.md](../safety.md)).

This page is the source of truth for the plan. Epic: [#10](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/10). Credits: [credits.md](../credits.md). **Status: planning — this page and its issues are under owner review; no code or page has been built yet.**

**For any agent or person picking this up:** read [AGENTS.md](../../AGENTS.md) (the workflow), then this page top to bottom, then the one issue for your step below. Each step says what exists already, what to build, and how it is proved offline. Facts about the stock firmware are pinned to upstream commit `12a9988` (the `upstream/` submodule); external projects are pinned by the commits named in [Background](#background). You do not need anything from the session that wrote this page — everything needed is in the repo and the cited commits.

## Status

| # | Step | Issue | State |
|---|---|---|---|
| 1 | Native build pipeline: patch-spec format + general applier + one orchestrator | [#11](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/11) | todo |
| 2 | Symbol → offset resolver for specs | [#12](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/12) | todo |
| 3 | Browser patcher + GitHub Pages site (sq9pd analogue) with credits | [#13](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/13) | todo |
| 4 | Protected-region baselines for MAIN / IFDSP / SDR + safety-class tags | [#14](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/14) | todo |
| 5 | AI feature workflow scaffold (brainstorm → spec → plan → verify → handoff) | [#15](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/15) | todo |
| 6 | Provision the pinned toolchain + emulation environment (needs owner) | [#16](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/16) | blocked (owner decision) |
| 7 | First licence-safe example mod, end to end, nothing flashed | [#17](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/17) | todo |
| 0 | This plan page + credits | this PR | in review |

## Background

All stock-firmware facts are from upstream [FT-710_Firmware](https://github.com/Reid-n0rc/FT-710_Firmware) at the pinned submodule commit `12a9988`. The approach follows three public projects (see [credits.md](../credits.md) for authors and licences), pinned here:

- **ft710-internals** (`Nikolay-Kha/ft710-internals`, commit `c7b12bd`) — the SFL tool for the FT-710.
- **Yaesu-FTX-1-mod** (`sq9pd/Yaesu-FTX-1-mod`) — the browser-patcher page we model ours on (credited, not copied — it has no licence).
- **ftx1_rev** (`SernRounder/ftx1_rev`) — the feature-building method on the FTX-1, a sister radio (same DISPLAY family, same Renesas RX MAIN).

**What upstream already provides (verified by running it on macOS, pure stdlib Python) [fact, upstream@12a9988]:**

- `tools/sfl_decode.py` / `sfl_encode.py` / `sfl_header.py` — byte-exact decode and re-encode of all four images, the subtractive 43-byte key, and the **salted CRC-32** (salt `A6 EC 9E 13`, from the DISPLAY loader at VMA `0x20114A64`; `docs/sfl-format.md`).
- `tools/sfl_encode.py --check` — the DISPLAY updater's 10 acceptance rules (tag line, salted CRC, size/vector/erase limits, `#UP0` guard, file-name pattern).
- `tools/test_sfl_roundtrip.py` — decode∘encode is byte-identical for all four stock files.
- `tools/protected_check.py` + `docs/baselines/DISPLAY_V0108_protected.json` — boot / bank / updater / flash-driver regions byte-identical to stock.
- `tools/display_link.py`, `src/display/` (`display.ld`, `Makefile`), `tools/display_boot_emu.py`, and the `equiv_*` harnesses — the FTX-1-style "compile new C and link it into the stock image in free space (in-place / gap `0x2042BC10` / RAM2 `0x20920000`), branch-patch the stock entry keeping the calling convention, resolve calls to stock functions via weak absolute symbols, then prove it by per-function differential emulation and a whole-image boot emulation" pipeline. This is **already our local equivalent of the FTX-1 core trick.**

**The missing mile [fact]:** a patch-spec format + general applier (today `tools/t16_patches.py` hardcodes two edits), one orchestrator with a machine-readable pass/fail, a browser front-end, baselines for the other three images, and the structured feature workflow. The hard firmware work is done; this project is glue, a front-end, and process.

## Design

Two patch classes share one verification spine:

```mermaid
flowchart LR
  SPEC["patch spec<br/>(raw bytes, or C+targets)"] --> AP["applier"]
  STOCK["user's stock .SFL"] --> DEC["decode + stock-CRC check"]
  DEC --> AP
  AP -->|raw| PB["patched image"]
  AP -->|C path| LINK["display_link.py<br/>compile + hook into image"]
  LINK --> PB
  PB --> ENC["re-encode (salted CRC)"]
  ENC --> G["gates: round-trip · --check · protected_check · (boot-emu)"]
  G -->|all pass| OUT["verified custom .SFL + JSON report"]
  G -->|any fail| STOP["non-zero exit, no file"]
```

- **Native flow (steps 1, 2):** the raw-byte path runs today in pure Python; the applier chains decode → apply same-length runs (old bytes asserted) → re-encode → round-trip → `--check` → `protected_check`, and emits one JSON report. The resolver lets a spec name a symbol or string instead of an offset.
- **Browser flow (step 3):** a static page, our own code, reimplementing the upstream Python algorithm in ~50 lines of JS (header parse, decode, encode, salted CRC with salt `A6 EC 9E 13`). Mods are pure data with four SHA-256 pins generated once by the Python tools; the browser checks each pin and blocks the download on any mismatch. Strict CSP (`connect-src 'none'`) so the user's firmware cannot leave the tab. Heavy S-record validation and pin generation stay in Python.
- **Feature flow (steps 4–7):** for real new features, the FTX-1 method via `display_link.py`, gated by the workflow in step 5 and the baselines in step 4, needing the toolchain in step 6.

**Scope — In:** the pipeline, the resolver, the browser page, the baselines, the workflow, one licence-safe example. **Out (for now):** a versioned runtime ABI table and an SD-card loadable-plugin loader (FXP-style) — recorded under [Open questions](#open-questions) as a later project; any TX-limit, band or power change.

## Delivery and the way back

Every custom image is an ordinary `.SFL` installed through the radio's own SD-card update, and a factory `.SFL` always overwrites it — the hard rule in [AGENTS.md](../../AGENTS.md) and [safety.md](../safety.md) §3 (requirements D1–D8). The pipeline enforces the offline half of this: `protected_check` proves the update path, bank switching and flash driver are byte-identical to stock (D3), and `sfl_encode.py --check` proves the file still installs and stays within size limits (D1, D4). The browser page produces only a standard-named `.SFL`; its "how to install and how to go back to stock" text is part of step 3. No step here writes to a radio. The first radio test of any image, if ever wanted, is a separate owner-approved action that ends by reinstalling stock (D7).

## Risks

| Risk | Likelihood | Impact | Mitigation / path back |
|---|---|---|---|
| A patch silently breaks the update path or a bank flag | low | high (hard brick) | `protected_check` against the baseline gates every build; baselines for all four images (step 4); DISPLAY keeps a second bank; factory `.SFL` restores stock |
| "Simulation passed, real radio froze" (the FTX-1 DATA ABORT lesson) | medium | high | emulators don't raise bus/alignment aborts: validate every length/count before use, keep DMA-completion and ISR paths byte-identical; treat offline pass as necessary-not-sufficient; real-radio checklist never closed offline |
| Browser page mis-ports the CRC salt or byte handling | medium | medium | page output is byte-compared to the Python tools before publishing; four SHA-256 pins block a wrong download; ship `SHA256SUMS.txt` for the page |
| Copying sq9pd's unlicensed code | low | medium (licence) | reimplement from our own upstream Python tools; credit only ([credits.md](../credits.md)) |
| Toolchain install done without approval | low | medium | step 6 is `needs-owner`; the raw-byte pipeline needs no toolchain, so work proceeds without it |

## Plan

Each step is one issue, one pull request, with an offline completion criterion. Steps 1–2 and 5 need no toolchain and no radio; 3 is the page; 4 may need upstream Ghidra (use the owner's tower server if local Ghidra is unavailable); 6 is an owner decision; 7 depends on 1–3.

1. **Native pipeline** ([#11](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/11)). Patch-spec format + general applier + orchestrator. Done when re-deriving `t16_patches.py`'s edits through the spec produces byte-identical SFLs, all gates pass, and a wrong `expect_bytes` or a protected-region hit exits non-zero.
2. **Resolver** ([#12](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/12)). Symbol/string → offset from the committed tables. Done when known DISPLAY symbols/strings resolve to the offsets a decode confirms.
3. **Browser page** ([#13](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/13)). Done when the page's output for a licence-safe mod is byte-identical to the Python tools', a wrong file is rejected, and no network request is possible.
4. **Baselines** ([#14](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/14)) for MAIN, IFDSP, SDR + safety-class tags. Done when `protected_check` runs against each.
5. **Workflow scaffold** ([#15](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/15)). The six-stage template + the offline-done gate + the standing real-radio checklist. Done when `docs-check` passes.
6. **Toolchain** ([#16](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/16), needs owner). Pinned arm-none-eabi-gcc 10.2.1 + binutils + `unicorn`/`capstone`/`pyelftools`. Blocked until the owner approves the install.
7. **Example mod** ([#17](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/17)). One licence-safe UI/label mod, end to end, nothing flashed.

## Test log

| Date | What | Result |
|---|---|---|
| 2026-12-02 | Offline check (upstream@12a9988, macOS, stdlib Python): decode, `--check` (10/10 rules), round-trip and `protected_check` all pass on the stock DISPLAY file; the raw-byte patch → verified SFL path runs end to end today. | pass (research, no radio) |

No radio has been involved in this project.

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-02 | Reimplement the browser patcher from our own upstream Python tools; credit sq9pd and 891flash, copy neither | sq9pd has no licence; 891flash is MIT; our tools are the trusted source of the algorithm |
| 2026-12-02 | Keep examples licence-safe (UI/label); no TX-limit, band or power changes in this project | transmit-path changes must stay within the operator's licence ([safety.md](../safety.md) §6) |
| 2026-12-02 | GitHub Pages is hosted from **this repo** (`reid-n0rc.github.io/FT-710_Custom_Firmware`) | owner decision; the mods live here, so the patcher lives with them |
| 2026-12-02 | The pinned compile/emulation toolchain **will be provisioned** (issue #16); exact environment (owner's tower server vs. a local pinned install) is being chosen | owner approved the install in principle; the raw-byte path needs none of it and proceeds meanwhile |

## Open questions

- ~~Which repo hosts GitHub Pages~~ **Decided 2026-12-02: this repo, `reid-n0rc.github.io/FT-710_Custom_Firmware`.** A custom domain can be added later if wanted.
- A versioned runtime ABI table and an SD-card loadable-plugin loader (FXP-style, from ftx1_rev) would let features be swapped without rebuilding the image. Out of scope here; a candidate for a later project once a first feature exists.
- Whether MAIN/IFDSP/SDR baselines (step 4) can be derived from the committed upstream analysis alone or need fresh Ghidra work on the tower server.
