# Build & verification environment ("the gates")

This is the environment the **compile** and **emulation** verification tiers
need. The raw-byte patch pipeline (`patchspec`) and the browser patcher need
none of it — they run on a plain Python 3 stdlib. You only need this to build
and prove *new code* (the feature path), not to apply data-only patches.

Nothing here touches a radio, and none of it needs one.

## One command

On any Linux **x86_64** host with `git`, `python3`, `curl` and `tar`:

```sh
tools/setup/provision_gates.sh [GATES_DIR] [UPSTREAM_REF]
# defaults: GATES_DIR=./ft710-gates  UPSTREAM_REF=main
```

It installs nothing system-wide. Everything lands under `GATES_DIR`; delete that
directory to remove it. Re-running is idempotent. It provisions:

| Piece | What | Why |
|---|---|---|
| upstream clone | `FT-710_Firmware` at `UPSTREAM_REF` | the analysis + emulation + link tools |
| Python venv | `unicorn`, `capstone`, `pyelftools` | the offline emulators |
| toolchain | xPack `arm-none-eabi-gcc` **10.2.1-1.1** (pinned, sha256-checked) | upstream's equivalence verdicts are tied to the code this exact compiler emits — it is not interchangeable with another GCC |

Host must be x86_64: the pinned toolchain tarball is `linux-x64`, and matching
verdicts depend on matching compiler output. An Apple-silicon or other arm64 host
should run this under x86_64 emulation, or use a remote x86_64 host.

### Stock images are not provided

The stock FT-710 firmware images are Yaesu's and are in no repository. The gates
read them from a directory you point at:

```sh
export FT710_BUILD=/path/to/a/dir/holding/FT-710_DISPLAY_V0108.bin   # etc.
```

Never commit a stock image, a decoded image, or an `.SFL` to any repo here.

## The three verification tiers

Each tier catches more than the last; none of them is the radio (see below).

1. **Raw-byte pipeline** — `patchspec` applies a data-only spec and runs its
   gates (stock SHA-256, round-trip, `sfl_encode --check`, protected-regions).
   No toolchain, no venv. See `pipeline.md`.
2. **Per-function equivalence** — `equiv_*_emu.py` compile a recreated C
   function and compare its behaviour to the stock bytes under Unicorn. Needs
   the venv **and** the toolchain.
3. **Whole-image boot** — `display_boot_emu.py` boots a full image from its
   reset vector under Unicorn and watches memory. Needs the venv; reads a stock
   image via `FT710_BUILD`.

Smoke test of tier 3 once provisioned:

```sh
source <GATES_DIR>/FT-710_Firmware/.venv/bin/activate
FT710_BUILD=/path/to/build \
  python3 <GATES_DIR>/FT-710_Firmware/tools/display_boot_emu.py --insns 30000000
```

A healthy stock DISPLAY boot reaches `gui_main_loop` and `task_root`, services
SVCs and injected IRQs, and reports its watched-range accesses.

## Simulation is not the radio

A green emulator is **necessary, not sufficient**. Unicorn does not raise bus or
alignment faults, model DMA-completion timing, or run the real peripherals, so a
build that is byte-wrong in a length check or an ISR path can pass every tier and
still hard-freeze the radio (the **DATA ABORT** lesson). Treat the tiers as a gate
that can only *reject*, never *approve*: passing them is the price of asking a
human to flash a radio, not a substitute for the standing real-radio checklist
in `ai-workflow/README.md`.
