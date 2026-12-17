# Codex Memory Kit

**Keep “start with the answer” across Codex sessions. Keep each deadline in its own project.**

[简体中文](README.zh-CN.md) · [One-click setup](#one-click-setup-prompt) · [Manual setup](#quick-start) · [Existing installations](RECALL.md)

If you switch between projects, save shared preferences once and keep project notes in separate Markdown files on your machine. On startup, Codex reads three shared files and the page for the current project. You choose which proposed edits to keep.

[![One question, two exhibitions. Alpha closes at noon on April 2. Beta closes on the evening of May 9. Each result points to its own project note.](docs/images/project-recall-en.svg)](evals/recall/cases.json)

In this [synthetic test](evals/recall/cases.json), `recall.py` finds a different deadline in each directory and cites the exact line. The diagram translates the Chinese examples and uses short names for project keys. [See the evaluation](evals/recall/RESULTS.md).

## One-click setup prompt

Paste into Codex with local shell access. You need Git and Python 3.10+. No extra API key is required.

```text
Follow “Connect this project” in https://github.com/wind127/codex-memory-kit README.md. Ask only for missing inputs and verify setup.
```

### Connect this project

1. Identify the active memory directory and global instructions. Follow the [pinned setup guide](DEPLOY.md#english) and preview the changes. For a new installation, back up the rules and merge the marked block from `GLOBAL.md` once. Extend an existing installation with missing helpers only. Ask before resolving conflicts or restoring missing rules.
2. From the original project, run the installed `context.py --key` and `recall.py --audit`. Check the active instructions, report the directory and project key, and explain how to resume. Ask for the project key in a new Codex session there to confirm it matches.
3. Save preferences only after approval of their wording and scope. Text loaded into Codex may reach its model provider. Skip chat scans, uploads of the memory folder, extra skills and scheduled jobs.

<a name="快速开始"></a>

## Quick start

Manual setup needs Git and Python 3.10+. No extra Python packages are required. Substitute `python3` if needed.

**Preview the files** for the private directory at `~/brain`.

```sh
git clone https://github.com/wind127/codex-memory-kit.git
cd codex-memory-kit
python -I -B -X utf8 init.py
```

**Check the path, then create the directory.** For an existing installation, follow the [upgrade instructions](RECALL.md). To use another empty folder outside Git, add `--home "<absolute path>"` to both installer commands.

```sh
python -I -B -X utf8 init.py --apply
```

### Connect Codex

1. Add a dated preference to the private `voice.md`. Template headings and prompts are in Chinese. Write your notes in any language.
2. Review the generated `GLOBAL.md` and merge its marked section into your active [global Codex instructions](https://developers.openai.com/codex/guides/agents-md). Keep any existing rules.
3. Open a new Codex session in a project. Ask it to recall your preference and show the project key. Store project-only guidance in the private `projects/<key>.md`. Verify from another repository that the page is no longer loaded.

Run the command in `GLOBAL.md` with `--key` to print just the key. Git worktrees share a key. Outside Git, each directory has its own key.

## Optional workflows

- [Brain 2.0 task recall](RECALL.md) returns dated, scoped snippets with source lines. New installs include it. For existing homes, preview with `python -I -B -X utf8 init.py --extend` and add `--apply` to create the missing helpers. This preserves your existing startup script. Older scripts may print every line of a formal page, so keep structured reference cards in `local/recall` until you have reviewed the upgrade. [Compare the three approaches](evals/recall/RESULTS.md).
- [Daily candidate preview](review/DISTILL.md) and [weekly or monthly reports](review/PERIODS.md) support local review without automatic approval or scheduling.
- [Obsidian vault and profile drafts](obsidian/README.md). After base setup, preview with `python -I -B -X utf8 obsidian/setup.py` from a checkout containing the extension. Add `--apply` to install it. Open only `~/brain/local/知识库` as a vault. Start with `00-首页.md`. The helper scripts search local Markdown, capture notes, and summarize a selected conversation export. The profile tool prints counts by default. Run the installed `profile_report.py --help` for formats and the optional save flag. [Synthetic evaluation results](evals/profile/RESULTS.md).
- [Daily review](review/README.md) supports dated notes alone or, with explicit permission, all unarchived local Codex chats via desktop tools. Dates use UTC+8. The ledger records proposals and gaps. Approval and scheduling are separate assistant workflows.
- [English-to-Chinese translation](skills/translate-longform-zh/SKILL.md) can be installed independently. Copy the skill folder to `~/.agents/skills/translate-longform-zh/` if it does not exist. Invoke `$translate-longform-zh` with an article. Codex translates and the renderer produces offline HTML and Markdown. [Nine synthetic test cases](evals/translate-longform-zh/README.md) are included.

The installer does not alter Codex settings, read chats, install skills or schedule jobs. Memory is plaintext and project selection is not an access control. Text passed to Codex may reach your model provider. Never push your private directory to GitHub. To disable the integration, pause any scheduled review, remove the marked section from your global instructions and move the optional skill out of the skills folder.

## Tests

[MIT](LICENSE) · [Privacy](SECURITY.md)

Use Python, Git and Node.js 22. These tests run without a model or personal data.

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
