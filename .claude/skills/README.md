# Skills from other projects

Claude loads these in each session in this repository. Do not edit them here.

| Skill | What it does | Source | Licence |
|---|---|---|---|
| `deslop` | Removes needless code from a diff before the review | [cursor/plugins](https://github.com/cursor/plugins/tree/21a2ea88a5d73022a8f8079f6a710399e343113b/cursor-team-kit/skills/deslop) at `21a2ea8` | MIT |
| `impeccable` | Designs and reviews pages; its checks (hooks) look at each edit of a page or a style sheet | [impeccable.style](https://impeccable.style), npm `impeccable@4.13.22`, with the five `impeccable-*` files in `.claude/agents/` | Apache 2.0 (`impeccable-LICENSE`) |

## Impeccable on your machine

- The checks run a program. The launcher downloads it one time from the project's
  GitHub releases into `~/.impeccable` and compares its checksum before it runs.
- `.claude/settings.json` turns the checks on for each session and turns the usage
  data off.
- The checks only give hints. To stop them on your machine, set
  `IMPECCABLE_HOOK_DISABLED=1`.
- To update, run `npx impeccable@VERSION install --providers=claude --scope=project --yes --force`.
  Then delete `.claude/settings.local.json`, or each check runs two times. The
  installer can also add a link to your browser
  (`NativeMessagingHosts/style.impeccable.browser.json`). We do not use it: delete it.
