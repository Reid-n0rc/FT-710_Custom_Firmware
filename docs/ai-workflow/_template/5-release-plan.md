# 5. Release plan — <feature>

<!-- (copy this directory to docs/ai-workflow/<feature>/) -->
<!-- Stage 5 of the per-feature workflow. See ../README.md. -->
<!-- Nothing here is done by an agent alone. Every step needs the owner. -->

## Real-radio gating steps

<!-- These reference ../../safety.md requirements D1-D8. No step runs without the owner. -->

1. **Owner approval** — the owner's explicit approval for this specific action, recorded with date
   and exact action (safety.md §1).
2. **Backup** — a current backup exists before any write: SD-card backup, CAT EEPROM backup and the
   factory `.SFL` of the base version (safety.md §2). Record the backup folder `SHA256SUMS` hash.
3. **Dummy load for any TX** — any transmit test goes into a dummy load first, within licence limits
   (safety.md §6, D-table).
4. **Round trip to stock** — the test ends by installing the factory `.SFL` of the base version and
   checking `VE0;`..`VE3;` and normal operation (safety.md D7).

## safety.md D1–D8 checklist

<!-- Fill each, or write "not applicable" with the reason. -->

| # | Requirement | Status |
|---|---|---|
| D1 | valid `.SFL`, passes every updater check, built by a committed script | |
| D2 | installs only through the standard SD-card update | |
| D3 | update path byte-identical to stock (`protected_check.py`) | |
| D4 | image size within stock limits | |
| D5 | version characters sort below the factory version | |
| D6 | only one file per image in `I:\FT-710\` | |
| D7 | round trip to stock at the end of the first radio test | |
| D8 | offline checks all pass before any radio test | |

## If something goes wrong

<!-- The feature's own version of the safety.md §3.3 path-back table, filled before the first radio
     test. -->

| Situation | Path back |
|---|---|
| image works but is unwanted | install the factory `.SFL` (D7) |
| | |
