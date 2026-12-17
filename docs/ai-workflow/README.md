# Per-feature AI workflow

This is the disciplined way to build one FT-710 custom-firmware feature, so that any agent or
person produces the same kind of work and anyone can pick it up from the repository alone. It adapts
the feature-building method proven on the sister FTX-1 project (technique only; none of their text is
copied) to the rules of this repository.

Read first: [AGENTS.md](../../AGENTS.md) (the overall workflow and the hard rules),
[docs/documentation-standard.md](../documentation-standard.md) (what "documented" means),
[docs/safety.md](../safety.md) (radios, delivery, the way back to stock) and the platform plan
[docs/projects/custom-firmware-platform.md](../projects/custom-firmware-platform.md).

This page is about **how one feature is built**. It does not replace the project page in
`docs/projects/`, which stays the source of truth for the design and the plan. The per-feature
documents here are the working notes that feed that page.

## One directory per feature

Each feature gets its own directory, `docs/ai-workflow/<feature>/`, holding six files, one per stage.
Copy the skeleton in [`_template/`](_template/) to start:

```
cp -r docs/ai-workflow/_template docs/ai-workflow/<feature>
```

The six files build on each other. A later file refers back to the earlier ones; it does not repeat
them.

| Stage | File | One line |
|---|---|---|
| 1 | `1-brainstorm.md` | goals, scope, what stock code is reusable, byte budget, what can be proved offline |
| 2 | `2-spec.md` | the problem, where new code lives, the chosen approach, the interface, the test seams |
| 3 | `3-plan.md` | vertical slices, each with a completion test, in dependency order, with a risk gate |
| 4 | `4-verify-report.md` | a dual-axis review with dispositions, a Blocker list, and the real test output |
| 5 | `5-release-plan.md` | the real-radio gating steps, referencing [safety.md](../safety.md) D1–D8 |
| 6 | `6-handoff.md` | pointers to the artifacts, known gaps, key addresses, recurring lessons |

## The six stages

```mermaid
flowchart LR
  B["1 brainstorm"] --> S["2 spec"]
  S --> P["3 plan"]
  P --> V["4 verify"]
  V -->|blockers| P
  V -->|clean| R["5 release plan"]
  R --> H["6 handoff"]
```

### 1. Brainstorm (`1-brainstorm.md`)

Set the goals. State the scope as two explicit lists: **In** and **Out**. Write a **code-survey
facts** list: which stock functions, strings or addresses already exist and can be reused, each cited
to upstream (a file in `upstream/` or an address with a `decomp/` file) and tagged **[fact]**,
**[inference]** or **[guess]**, naming the pinned upstream commit. Write a **byte budget** per code
region (bytes used and bytes free for each region the feature touches). Keep a **decision log** and a
list of **open questions**. Up front, split work into **what can be proved offline** and **what is a
real-radio unknown**.

### 2. Spec (`2-spec.md`)

State the problem. Draw an **architecture sketch** (Mermaid) that shows where the new code lives and
which stock hooks it reaches. State the **chosen approach** and the **rejected alternatives**, with
the reason each was rejected. Record any **ABI or interface change**. Give a **test seams** table:
for each layer, the entry point you call and the assertion you make there.

### 3. Plan (`3-plan.md`)

Break the work into **vertical slices**. Each slice has one verifiable result and a named completion
test. Give the **dependency order** of the slices. State the **risk gate**: if a slice blows a code
region's byte budget or breaks an interface, stop and go back to the spec.

### 4. Verify report (`4-verify-report.md`)

Do a **dual-axis review**: a **quality axis** (is the code correct, clear, safe) and a
**spec-conformance axis** (does it do what stage 2 said, and only that). Give every finding a
**disposition** (fixed, won't-fix with reason, deferred to handoff). Keep a **Blocker list**. Paste
in the **actual fresh test output**, with the artifact sizes and SHA-256 of what was built. Old or
remembered output does not count; run the tests again and paste what they print.

### 5. Release plan (`5-release-plan.md`)

Write the **real-radio gating steps**: the owner's explicit approval for the specific action, the
backup, a dummy load for any transmit, and the round-trip-to-stock test. Reference
[safety.md](../safety.md) requirements **D1–D8**. Nothing here is done by an agent alone; every step
needs the owner.

### 6. Handoff (`6-handoff.md`)

**Reference** the prior artifacts; do not duplicate them. List the **known gaps by priority**. Give a
**key-addresses quick reference** (the addresses and symbols the feature relies on). Add a **recurring
lessons** section, so the next feature starts ahead of this one.

## The offline "done" gate

A feature is **done offline** only when **all** of these hold. Fewer than all means not done.

1. **Every named test is green** — each completion test from the stage-3 plan passes.
2. **Code fits the written byte budget** — every code region the feature touches is within the
   bytes-free figure recorded in stage 1.
3. **The protected-region check passes** — `upstream/tools/protected_check.py` against the committed
   baseline for the image reports no change to the update path, bank switching or flash driver
   (safety.md D3). See the platform plan's step 4 for the baselines.
4. **A feature-level loopback passes** — the feature's own self-encode/self-decode (or self-TX/self-RX)
   round trip produces what it started from. This is the feature proving itself end to end, not just
   its parts passing.
5. **The dual-axis review Blocker list is empty** — no open blocker on either axis in stage 4.

Passing this gate means the offline work is finished. It does **not** mean the feature works on a
radio. That is the next list, and offline work can never close it.

## The standing real-radio checklist (never closed offline)

These can only be checked on hardware, with the owner's approval, under [safety.md](../safety.md). No
amount of offline work closes any of them; a feature carries this list open until a real radio, with
owner approval, settles it.

- **Flashing** — the image actually installs through the standard SD-card update and boots.
- **RF** — any transmit behaves as intended, into a dummy load first, within licence limits.
- **Audio routing** — audio in and out is correct on the real codec and paths.
- **SD on hardware** — real SD-card reads and writes behave as the emulator assumed.
- **Timing and scheduler** — interrupt timing, DMA completion and task scheduling behave on real
  silicon as they did in simulation.

The stage-5 release plan is how any of these is ever approached, one owner-approved action at a time.

## Offline verification: three tiers and their blind spots

There are three offline tiers, from cheapest and least faithful to most faithful. Each is necessary;
none is sufficient on its own. The tools are the upstream ones named in the platform plan.

| Tier | What it does | Tool (upstream) | Main blind spot |
|---|---|---|---|
| 1. Host / algorithm sim | runs the logic on the host, no target CPU | host Python for the SFL and patch algorithm (`upstream/tools/sfl_encode.py`, `sfl_decode.py`) | not target code at all; proves the algorithm, not the firmware |
| 2. Per-function differential emulation | runs one function on an emulated CPU and compares against stock | `upstream/tools/equiv_display_emu.py` and its siblings | one function in isolation; misses interactions, real memory map, real peripherals |
| 3. Whole-image boot emulation | boots the whole patched image in an emulator | `upstream/tools/display_boot_emu.py` | emulated peripherals and memory; timing is not real; **no bus or alignment aborts (see below)** |

### The DATA ABORT lesson

Treat "the simulator passed" as **necessary, not sufficient.**

Emulators do **not** raise bus faults or alignment aborts. A build that is green in every tier above
can still **hard-freeze the radio** the first time it dereferences a bad pointer, reads past the end
of a buffer, or touches memory the real bus rejects. The emulator sails past exactly the fault the
silicon traps on. This bit the FTX-1 project; it will bite here the same way.

Two defences, both required:

- **Validate every length and count before you dereference.** Check bounds before the read, not after.
  A length field from a file or a frame is untrusted until checked.
- **Keep the DMA-completion and ISR paths byte-identical to stock.** These paths run on real timing
  that no emulator reproduces; the stock code is the only version proven on silicon, so do not change
  it.

A clean run in all three tiers earns a feature its place in the offline "done" gate. It does not earn
it a place on a radio. Only the standing real-radio checklist, worked through the stage-5 release
plan with the owner, does that.
