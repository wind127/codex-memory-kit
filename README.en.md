# Codex Memory Kit

[简体中文](README.md) · [License](LICENSE)

Keep shared preferences and project-specific notes in Markdown outside your code repositories. Codex reads one project page at a time. An optional review workflow proposes changes for you to accept or reject individually.

## One-click setup prompt

Copy this block into a Codex chat with local shell access. Codex will initialize private memory and back up and update your global instructions. It will check existing installations and ask before resolving conflicts.

```text
Set up Codex Memory Kit locally so new sessions load shared preferences and
the current project's notes.
Repository https://github.com/wind127/codex-memory-kit.git
Version v0.1.0, commit dfe0f832c899addafcf9136920f9d4127311a6ff

1. Check for Git and Python 3.10+. Clone the specified version into a new
   temporary directory, verify the commit and inspect the installer and rule
   template before running anything. Stop and explain if a dependency is
   missing or the commit differs.
2. Default to ~/brain. Check existing global instructions and the memory
   directory first. If this version is already active, verify only. Ask
   before proceeding with a nonempty directory or conflicting paths or rules.
   Never overwrite existing data.
3. From the checkout, preview with python -I -B -X utf8 init.py. Verify the
   destination is outside Git worktrees, then rerun with --apply. Use python3
   if needed. Pass the same --home to both commands for a custom directory.
4. In CODEX_HOME (default ~/.codex), use AGENTS.override.md if nonempty,
   otherwise AGENTS.md. Make a separate backup of any existing file. Append
   only the marked section from the generated GLOBAL.md and preserve the
   existing text.
5. Return to the original project. Run the generated read-only command with
   --key. Verify the project key and that the global rules appear exactly
   once. Report the install path, checks, how to try a new session and how to
   undo setup.

Do not modify project files, read chats, upload data or schedule tasks.
Install the translation skill only if I request it separately.
```

## Quick start

Follow these steps for manual setup.

Use Python 3.10+ and Git. No Python packages are required. Substitute `python3` if needed.

```sh
git clone https://github.com/wind127/codex-memory-kit.git
cd codex-memory-kit
python -I -B -X utf8 init.py
```

This only previews the files. Run the same command with `--apply` to initialize `~/brain`. To choose another empty directory outside Git, add `--home "<absolute path>"` to both commands.

1. Add a dated preference to the private `voice.md`. Template headings and prompts are in Chinese. Write your notes in any language.
2. Review the generated `GLOBAL.md` and merge its marked section into your active [global Codex instructions](https://developers.openai.com/codex/guides/agents-md). Keep any existing rules.
3. Open a new Codex session in a project. Ask it to recall your preference and show the project key. Store project-only guidance in the private `projects/<key>.md`. Verify from another repository that the page is no longer loaded.

The command in `GLOBAL.md` reads three shared files and the current project's page. Run it with `--key` to print just the key. Git worktrees share a key. Outside Git, each directory has its own key.

## Optional workflows

- [Daily review](review/README.md) supports dated notes alone or, with explicit permission, all unarchived local Codex chats via desktop tools. Dates use UTC+8. The ledger records proposals and gaps. Approval and scheduling are separate assistant workflows.
- [English-to-Chinese translation](skills/translate-longform-zh/SKILL.md) can be installed independently. Copy the skill folder to `~/.agents/skills/translate-longform-zh/` if it does not exist. Invoke `$translate-longform-zh` with an article. Codex translates and the renderer produces offline HTML and Markdown. [Nine synthetic test cases](evals/translate-longform-zh/README.md) are included.

The installer does not alter Codex settings, read chats, install skills or schedule jobs. Memory is plaintext and project selection is not an access control. Text passed to Codex may reach your model provider. Never push your private directory to GitHub. To disable the integration, pause any scheduled review, remove the marked section from your global instructions and move the optional skill out of the skills folder.

## Tests

Use Python, Git and Node.js 22. These tests run without a model or personal data.

```sh
python -I -B -X utf8 -m unittest discover -s tests -v
python -I -B -X utf8 -m unittest discover -s review/tests -v
node --test review/tests/collect.test.cjs
```
