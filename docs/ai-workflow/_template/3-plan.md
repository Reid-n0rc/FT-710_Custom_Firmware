# 3. Plan — <feature>

<!-- (copy this directory to docs/ai-workflow/<feature>/) -->
<!-- Stage 3 of the per-feature workflow. See ../README.md. Builds on 2-spec.md. -->

## Vertical slices

<!-- Each slice is one verifiable result with one named completion test. A slice should build and be
     checkable on its own. -->

| # | Slice (one verifiable result) | Completion test (named) |
|---|---|---|
| 1 | | |
| 2 | | |

## Dependency order

<!-- The order the slices must be built in, and why. A Mermaid graph is fine. -->

## Risk gate

<!-- The stop rule. If a slice blows a code region's byte budget (from 1-brainstorm.md) or breaks an
     interface (from 2-spec.md), stop and return to the spec. State the exact budgets and interfaces
     being watched. -->

| Watched | Limit / contract | If it breaks |
|---|---|---|
| byte budget: <region> | <bytes free> | stop, revise spec |
| interface: <name> | <contract> | stop, revise spec |
