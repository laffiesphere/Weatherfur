# ADR 0001: How Claude and the maintainer build Weatherfur

- Status: proposed (accepted when the maintainer merges it)
- Date: 2026-12-29
- Decided by: the maintainer

## Problem

Claude writes most of the code, in many sessions. Until now, releases went to
`main` without pull requests, and some were too large to review. Decisions stayed
in chats, so a new session had to guess.

## Decision

The rules are in `CLAUDE.md`. Each session loads that file at its start.

```mermaid
flowchart TB
    subgraph Before
        direction LR
        a1[Chat] --> a2[One large change] --> a3[main] --> a4[Live site]
    end
    subgraph Now
        direction LR
        b1[Spec or ADR] --> b2[Small stacked<br/>pull requests] --> b3[Fast CI] --> b4{Maintainer<br/>reviews} --> b5[main] --> b6{Maintainer<br/>ships} --> b7[Live site]
    end
    Before ~~~ Now
```

1. Each parallel agent has its own worktree.
2. Specs and ADRs hold the decisions. We do not guess.
3. Pull requests are small and stacked. The limit is 500 changed lines.
4. CI is fast.
5. The maintainer reviews each pull request. Merge and deploy each need a yes.
6. We write Simple English (the ideas of ASD-STE100) and draw what changes.

## Options

| Option | Good | Bad |
|---|---|---|
| **Rules in the repository** | Every session and every contributor sees them. Changes to them are reviewed. | The file must stay short, or it is not followed. |
| Rules in Claude's memory only | No work in the repository | Other machines and contributors do not see them |

## Results

- The maintainer can review a change in minutes.
- A large feature needs more pull requests, and the maintainer must review them. Work waits
  if the maintainer is away.
- `docs/ARCHITECTURE.md` keeps the older decisions. New ones are ADRs.
- To go back, revert the pull request that added these files.
