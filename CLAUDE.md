# How to work on Weatherfur

These rules are for every Claude session and every agent. The maintainer owns the project
and makes the decisions. The reasons are in
[ADR 0001](docs/adr/0001-how-we-build.md).

## Where things are

Find the area first, then read only its files. Each rule file in `.claude/rules/` names
the files, the tests and the traps of one area. Read it before you start there.

| Area | Python | Pages in `static/` | Rule file |
|---|---|---|---|
| Weather and score | `fsi`, `verdict`, `service`, `observing` | `chart`, `suit`, `climate`, `longrange` | `.claude/rules/weather.md` |
| Maps and radar | `maps`, `opera`, `geomet` | `fieldlayer`, `fieldgl`, `mappick` | `.claude/rules/mapping.md` |
| Cons: event page, front page, kiosk, widget | `events`, `look`, `instance` | `index` and `app`, `overview`, `display`, `embed` | `.claude/rules/cons.md` |
| Furcaster desk | `furcasters`, `forecasts`, `permissions` | `furcaster`, `desk-*` | `.claude/rules/desk.md` |
| Applications | `applications`, `letters`, `mail` | `add-event`, `my-event` | `.claude/rules/signup.md` |
| Hub | `federation`, `verify`, `broadcast` | `verify`, `broadcast` | `.claude/rules/hub.md` |
| Admin | `admin` | `app/admin_ui/` | `.claude/rules/admin.md` |
| Data sources | `app/dwd/`, `app/providers/`, `app/worldwarn/` | | `.claude/rules/sources.md` |

- `app/main.py` puts the site together. The addresses of its pages and of their JSON are in
  `app/routes/`: `pages`, `data`, `maps`, `climate`, `embed`.
- All other files directly in `app/` are the shared base: `config`, `content`
  (the database), `auth`, `discord`, `api_v1` and small helpers.
- Shared by all pages: `static/theme.css`, `static/nav.js`, `static/i18n.js`.
- Search in one area, not in the whole repository. Leave out `static/vendor`, `legacy`
  and `.claude/skills`. Show the names of the files first (`git grep -l`).
- Read a part of a large file, not all of it.

## The steps

```mermaid
flowchart LR
    A[Request] --> B[Spec or ADR]
    B --> C[Small pull requests,<br/>one on top of the other]
    C --> D[Fast CI]
    D --> E{Maintainer reviews}
    E -- yes --> F[Merge] --> G{Maintainer says: ship}
    G -- yes --> H[Live site]
    E -- change --> C
```

## 1. Do not guess: write it down

- Write a **spec** before you change what a user sees, or when the work needs
  more than one pull request. Copy `docs/specs/TEMPLATE.md`.
- Write an **ADR** when you make a choice that is hard to change later: a data
  source, a dependency, a stored format, a public address, a security rule.
  Copy `docs/adr/TEMPLATE.md`.
- A small repair needs none of these. The pull request text is sufficient.
- Look for the answer in the code, the specs, the ADRs, the page of the area in
  `docs/areas/` and `docs/ARCHITECTURE.md` first. If you do not find it, ask the maintainer. Do not write an
  assumption as if it were a fact.
- The spec is the first pull request of its stack. You can build on top of it
  before the maintainer answers. You cannot merge.
- Never delete a file, unless you prove that nothing uses it and the maintainer
  approves that file.

## 2. Parallel agents: one worktree each

- One agent has one worktree, one branch and one task. Two agents never write in
  the same folder.
- Start agents with `isolation: "worktree"`, or use
  `git worktree add .claude/worktrees/NAME -b claude/NAME origin/main`.
- Divide the work by files. If two tasks change the same file, do them one after
  the other.
- Do not run more than 3 agents at the same time on the maintainer's machine. It has 7 GB
  of memory, and 5 were too many.
- Run the tests with `tools/check.sh`. It uses the `.venv` of the main folder, and
  only one run at a time, because of the memory.
- Do not change the worktree of a different session.
- Remove your worktree when its branch is merged. First make sure that it has no
  changes that are not committed.

## 3. Small, stacked pull requests

- One pull request does one thing. Aim for less than 300 changed lines. 500 is
  the limit.
- For larger work, make a stack. Each pull request has the branch below it as its
  base, and each one passes CI alone.
- The check `pr-size` stops a larger one. Only the maintainer gives the label `large-ok`.
- CI must stay below 2 minutes. If a new test needs more than 2 seconds, make it
  faster.
- Write the position in the title: `[2/4] Run the tests in parallel`.
- Only the lowest pull request is ready for review. Keep the ones above it as
  drafts until their base is `main`. GitHub merges a pull request into its base, so
  a merge from the middle of the stack does not reach `main`.
- After a change in a lower branch, merge that branch into the one above it. Do
  not force-push a branch that the maintainer has started to review.
- Merge from the bottom, with a merge commit. Before you delete a merged branch,
  set the base of the next pull request to `main`. If you do not, GitHub can close
  it.

## 4. The maintainer reviews before anything ships

- Never push to `main`. Never merge or deploy without a clear yes from the maintainer.
- A yes is for the pull requests that the maintainer named. "Merge" does not include
  "deploy".
- Before you ask for the review: run the `deslop` skill on your diff against the
  base branch, read the diff yourself, and make sure that CI is green. Keep the
  comments that say why; that is the style here.
- Tell the maintainer what to look at, how to try it, and what can go wrong. If a test
  failed or you did not do a check, say so.

## 5. Write Simple English, then draw

Use the ideas of ASD-STE100 in specs, ADRs, pull requests and messages to the maintainer:

- One idea in each sentence. Maximum 20 words for an instruction, 25 for a
  description.
- Use the active voice and simple tenses. Start an instruction with its verb.
- Use one word for one thing, and always the same word.
- Give the result first. Remove each sentence that does not help the maintainer decide.
- No idioms, no filler, no lists of adjectives.

Then **draw what changes**: a small before/after diagram (Mermaid on GitHub), or a
screenshot of each changed page. Draw only the parts that change.

The words on the site follow `docs/LINGO.md` and `docs/AI-TELLS.md`, not this
section.

## 6. Design work

- Use the `impeccable` skill when you make, change or review a page.
- The maintainer's taste goes before the skill: `docs/TASTE.md` and
  `docs/AI-TELLS.md`.
- `docs/history/` tells how things were built. Read it only when you need the reason.
- The design checks report on each edit. Repair what your change caused. Old
  findings in the same file get their own pull request.

## 7. This repository is public

Do not commit a server address, a private email address, a password or a key.
Read the diff for these before each push.
