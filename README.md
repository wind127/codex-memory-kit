# Codex Memory Kit

**English** · [简体中文](README.zh-CN.md) · [One-click setup](#one-click-setup-prompt) · [Manual setup](#manual-setup) · [Brain 2.0](#brain-20) · [Existing installations](RECALL.md)

**Ask Codex “When do submissions close?” in two projects. Get the right deadline in each.**

If you switch between repositories, keep shared preferences like “start with the answer” in one local Markdown file and each project’s deadlines in its own notes. You approve each proposed edit.

[![One question, two exhibitions. Alpha closes at noon on April 2. Beta closes on the evening of May 9. Each result points to its own project note.](docs/images/project-recall-en.svg)](evals/recall/cases.json)

**Alpha · April 2 at noon. Beta · May 9 in the evening.** In this [synthetic test](evals/recall/cases.json), `recall.py` cites a different file and line for each answer. The illustration translates the test cases and shortens the project keys. [See the evaluation](evals/recall/RESULTS.md).

## Quick start

### One-click setup prompt

Paste into Codex with local shell access. Requires Git and Python 3.10+. No extra API key needed.

```text
Follow “Connect this project” at https://github.com/wind127/codex-memory-kit to preview the setup, preserve my existing rules, connect the memory directory after confirmation and report the active instructions file and project key.
```

**Check the boundary.** Start a fresh chat in each of two repositories. Each should load the same shared preferences and only its own project page. The two project keys should differ.

### Connect this project

1. Identify the active memory directory and global instructions. Follow the [pinned setup guide](DEPLOY.md#english) and preview changes first. For a new installation, back up existing rules and merge the marked block from `GLOBAL.md` once. Extend an existing installation with missing helpers only; ask before resolving conflicts.
2. From the target project, run `context.py --key` and `recall.py --audit`. Confirm the active instructions, report the directory and project key, and verify in a new Codex session that the project key matches.
3. Save preferences only after explicit approval of wording and scope. Text loaded into Codex may reach its model provider. Skip chat scans, uploads, extra skills and scheduled jobs during setup.

<a id="快速开始"></a>

### Manual setup

Use the [one-click setup prompt](#one-click-setup-prompt) above or follow the manual steps below with Git and Python 3.10+ (standard library only). Substitute `python3` if needed.

**Preview the files** for the private directory at `~/brain`:

```sh
git clone https://github.com/wind127/codex-memory-kit.git
cd codex-memory-kit
python -I -B -X utf8 init.py
```

For English setup messages, append `--lang en` to any `init.py` command, including `--extend`. This changes the preview and result messages only. File names and templates stay the same. See [daily review and rollback](review/controls.en.md) before enabling a schedule.

**Verify the path, then create it.** For an existing directory, follow the [upgrade guide](RECALL.md). To pick another empty folder outside Git, add `--home "<absolute path>"` to both commands.

```sh
python -I -B -X utf8 init.py --apply
```

### Connect Codex

1. Add a dated preference to `voice.md` (template headings are in Chinese; write notes in any language).
2. Locate your [global Codex instructions](https://developers.openai.com/codex/guides/agents-md). Start in `CODEX_HOME` if set, otherwise `~/.codex`. If that directory contains a nonempty `AGENTS.override.md`, use it. Otherwise use `AGENTS.md` in the same directory. Back up the active file, inspect the generated `GLOBAL.md` and merge its marked block once, keeping existing rules.
3. Open a new Codex session in a project and ask for your preference and project key. Save a project-only rule to `projects/<key>.md`, then open another repository to verify it is not loaded there.

To check manually, run the command from `GLOBAL.md` in the target project. Append `--key` to print just the project key. A Git repository shares one key across its subdirectories and worktrees. Outside Git, the current path determines the key. Check it again after moving a repository.

| File in private folder | Purpose |
| --- | --- |
| `me.md`, `voice.md`, `facts.md` | Shared working habits, style preferences and confirmed facts loaded every session |
| `projects/<key>.md` | Loaded only when inside the matching project (Git worktrees share a key) |
| `taste.md`, `decisions.md` | Quality bars and architectural decisions loaded on demand |
| `inbox.md`, `proposed/` | Personal scratch notes and pending review proposals (never committed) |

## Brain 2.0

Run `recall.py` inside a project to retrieve task-scoped facts, preferences and references with source files and line numbers. Conflicts, expired dates or missing matches can intentionally return empty results.

```powershell
'Prepare a training deck' | python -I -B -X utf8 "$HOME/brain/recall.py" --stdin
```

New installs include Brain 2.0 automatically. On existing folders, preview with `python -I -B -X utf8 init.py --extend`, then add `--apply` to add missing helpers while preserving your startup script and rules.

| Task | Entry point |
| --- | --- |
| Query task-scoped project memory with conflict and expiry checks | [Task recall & cards](RECALL.md) |
| Extract reviewable candidates from a chosen day | [Offline candidate preview](review/DISTILL.md) |
| Review daily, weekly and monthly progress (UTC+8) | [Period reports & Obsidian](review/PERIODS.md) |
| Compare no-memory, full-page load and task-scoped recall | [Benchmark & results](evals/recall/RESULTS.md) |

## Optional workflows

- **Obsidian vault and profile drafts** ([guide](obsidian/README.md) · [eval](evals/profile/RESULTS.md)) — Preview with `python -I -B -X utf8 obsidian/setup.py`, then `--apply`. Open only `~/brain/local/知识库` as a vault (`00-首页.md`). No plugins or models required.
- **Daily review** ([guide](review/README.md) · [eval](evals/QUALITY.md)) — Works with dated notes alone or, with explicit permission, unarchived local Codex chats via desktop tools. Every proposal gets an ID you explicitly accept or reject.
- **English-to-Chinese long-form translation skill** ([SKILL.md](skills/translate-longform-zh/SKILL.md) · [9 synthetic tests](evals/translate-longform-zh/README.md)) — Copy to `~/.agents/skills/translate-longform-zh/` and invoke `$translate-longform-zh` to produce verified offline HTML and Markdown.

## Privacy, upgrades and uninstall

- Memory files are plaintext; project keys organize context and are not access controls. Never store secrets or push the private folder to GitHub ([SECURITY.md](SECURITY.md)).
- For local version history, run `git init` inside the private folder with no remote and commit only reviewed files.
- Updating this repository never overwrites your private copy—back up and diff scripts before upgrading.
- To disable, pause any scheduled review, remove the `codex-memory-kit:start`..`codex-memory-kit:end` block from your global instructions, and move out optional skills. Your notes remain intact.

## Tests

Requires Python, Git and Node.js 22. All tests run offline without models or personal data.

```sh
python -I -B -X utf8 -m unittest discover -s tests -v
python -I -B -X utf8 -m unittest discover -s review/tests -v
node --test review/tests/collect.test.cjs
python -I -B -X utf8 evals/quality.py
python -I -B -X utf8 evals/recall/benchmark.py
python -I -B -X utf8 evals/recall/benchmark.py --cases evals/recall/holdout.json
python -I -B -X utf8 evals/profile/benchmark.py
python -I -B -X utf8 evals/profile/benchmark.py --cases evals/profile/holdout.json
python -I -B -X utf8 evals/profile/benchmark.py --cases evals/profile/validation.json
python -I -B -X utf8 evals/profile/benchmark.py --cases evals/profile/paired.json
```

[MIT license](LICENSE) · [Privacy](SECURITY.md). Independently maintained; not affiliated with OpenAI.

---

[![Local-first](https://img.shields.io/badge/privacy-local--first-007f72?style=flat-square)](#privacy-upgrades-and-uninstall) [![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3265bc?style=flat-square)](#quick-start) [![MIT](https://img.shields.io/badge/license-MIT-536579?style=flat-square)](LICENSE) [![Tests](https://github.com/wind127/codex-memory-kit/actions/workflows/test.yml/badge.svg)](https://github.com/wind127/codex-memory-kit/actions/workflows/test.yml)
