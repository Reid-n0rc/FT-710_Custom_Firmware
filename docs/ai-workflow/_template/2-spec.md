# 2. Spec — <feature>

<!-- (copy this directory to docs/ai-workflow/<feature>/) -->
<!-- Stage 2 of the per-feature workflow. See ../README.md. Builds on 1-brainstorm.md. -->

## Problem

<!-- The precise problem this feature solves, stated so a test could check it. -->

## Architecture sketch

<!-- A Mermaid diagram (about 25 nodes or fewer): where the new code lives and which stock hooks
     it reaches. Show new code and stock code distinctly. -->

```mermaid
flowchart LR
  NEW["new code"] --> HOOK["stock hook"]
```

## Chosen approach

<!-- The approach, and why it fits the byte budget and the hard rules. -->

## Rejected alternatives

<!-- Each alternative considered and the reason it was rejected. -->

| Alternative | Why rejected |
|---|---|
| | |

## ABI / interface change

<!-- Any change to an interface, calling convention or data layout. "none" if there is none. -->

## Test seams

<!-- Per layer: the entry point you call and the assertion you make there. These become the named
     completion tests in 3-plan.md. -->

| Layer | Entry point | Assertion |
|---|---|---|
| | | |
