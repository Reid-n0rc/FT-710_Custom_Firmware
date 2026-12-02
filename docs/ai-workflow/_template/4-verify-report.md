# 4. Verify report — <feature>

<!-- (copy this directory to docs/ai-workflow/<feature>/) -->
<!-- Stage 4 of the per-feature workflow. See ../README.md. Builds on 3-plan.md. -->

## Dual-axis review

### Quality axis

<!-- Is the code correct, clear and safe? One finding per row, each with a disposition
     (fixed / won't-fix + reason / deferred to handoff). -->

| # | Finding | Severity | Disposition |
|---|---|---|---|
| | | | |

### Spec-conformance axis

<!-- Does it do what 2-spec.md said, and only that? One finding per row, each with a disposition. -->

| # | Finding | Spec reference | Disposition |
|---|---|---|---|
| | | | |

## Blockers

<!-- Every open blocker. The offline "done" gate requires this list to be empty. -->

- [ ] none

## Fresh test output

<!-- Paste the ACTUAL output of a fresh run of each named completion test from 3-plan.md. Not
     remembered, not summarised. Include the command used. -->

```
<paste fresh test output here>
```

## Artifacts

<!-- Every artifact produced, with its size and SHA-256. -->

| Artifact | Size (bytes) | SHA-256 |
|---|---|---|
| | | |

## Offline "done" gate

<!-- Tick only what is true. All five, or not done. See ../README.md. -->

- [ ] every named test green
- [ ] code fits the written byte budget
- [ ] `upstream/tools/protected_check.py` against the baseline passes (safety.md D3)
- [ ] feature-level self-encode/self-decode (or self-TX/self-RX) loopback passes
- [ ] Blocker list empty
