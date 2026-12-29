# Daily review and rollback

[Setup](../README.md) · [中文复盘说明](README.md)

## Check what is active

Setup is a preview until you pass `--apply`. From the source checkout, run `python -I -B -X utf8 init.py --lang en` for an empty destination or add `--extend` for a home the kit already manages. An extension preserves existing schedules. Installing the tools does not schedule a review or grant access to chats.

To try a manual review, open a private terminal in the **installed memory directory** and run this command.

```sh
python -I -B -X utf8 review/ledger.py pending
```

The list covers complete days from the configured start date through yesterday in Beijing time. A new installation can return no pending dates. Pick a date from the list. For a notes-only review, use `review/ledger.py inbox YYYY-MM-DD` with that date. The output can include private notes. Keep it off shared screens.

## Enable, pause or resume

1. Start with dated notes only. Check the local scripts and their SHA-256 digests, the start date in `config.json` and the private directory. Chat collection requires separate, explicit permission for the full scope described in the [review guide](README.md). Leave it off for project-only permission.
2. If you want a recurring task, explicitly ask the desktop assistant to schedule it in the intended chat. Specify the time zone, approved sources and verified files. Require it to stop on a digest mismatch and write proposals only. Check the task's next run. You can also keep using the manual workflow.
3. To stop, pause the task in the desktop app and verify its state. Pausing does not revoke an earlier decision or erase notes. Before resuming, check `pending` and confirm whether to cover dates missed during the pause.

## Withdraw a proposal or reverse a change

- **Still pending.** Find the proposal ID in `proposed/YYYY-MM-DD.md`. In the current conversation, say `拒绝` (reject) and the ID. Verify that the record was marked rejected and no formal page changed. The ledger does not automatically accept or reject proposals.
- **Already applied.** Pause any relevant task. Compare the recorded ID, target and date with the pre-change backup or an approved local commit. Review a reversal of that one change. Preserve later edits and stop if the versions conflict. Approve the exact reversal before applying it, verify the diff, then record the outcome with the original ID. Recheck any affected skill separately.
- **Disable automatic context.** Back up the active global instruction file. After review, remove only the block bounded by `codex-memory-kit:start` and `codex-memory-kit:end` if it belongs to this installation. Check a fresh session. Your private files and their names stay intact.
