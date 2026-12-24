# Close a run

Read this file when every ticket is done or parked with a reason (`SKILL.md` section 9 points here). Follow the steps in order.

1. Every ticket `done` or parked with a reason. Stop every box ticket that still runs (`remote.py stop --machine box`, `BOX-BUILDERS.md`), until its `status` shows `box=none`.
2. Cross-ticket review on the final tip: after the last merge, call the Skill tool with `mattpocock-skills:code-review` on the integration branch, and name the run's worktree and the range `<run.start_commit>...<integration branch>`. Ask it to look for what only shows across tickets. One builder fixes what it finds (the 2 fix-round limit holds).
3. Set `phases.current` to `Walk`. Run the batch walk (`SKILL.md` section 6) on the integration branch, after any fixes from step 2. Rebuild and republish before and after the walk. If gate `G2` is not `passed`, the merge holds: do not go to step 4 until it passes or Dom rules.
4. Close each ticket the way its tracker closes work. Open a draft PR only where the tracker closes work through PRs, or when Dom asks.
5. Clear the worktrees merged into the integration branch:
   - Get the protected worktrees from the project's machine file. These hold code that must stay, for example a live site's code. If there is no file or no list, remove nothing. Add `Name the protected worktrees, so I can clear merged ones` to `needs_you`, and go on with the close. When Dom answers, put the list in the machine file and do this step again.
   - Add every worktree of any other live run: a run in the project's `runs/` folder that has not reached `Merged`. A branch with no commits of its own counts as merged, so a new worktree in that run shows as `remove`.
   - Copy any media that the Tower still needs out of the worktrees and into `media/` in the run folder, so the final republish finds it. Git counts ignored files as clean, so they go with the worktree. A tracked file marked assume-unchanged and then edited also counts as clean, in this command and in git's own check, so that edit goes with the worktree too.
   - Run `python $C/run.py worktrees --repo <code repo> --into <integration branch> --protect <full path>`, with one `--protect` per worktree in this repo. If the file says there are none, pass the main checkout. This command changes nothing. It prints `remove` or `keep` for each worktree, with the reason.
   - If the command refuses a `--protect` path, correct the path. Never drop a path to get past the refusal: a wrong path leaves the real worktree open to removal.
   - Read the list. If a `remove` line may belong to a live run, add its path as a `--protect`. Then run the same command with `--remove`. It prints `removed` for each worktree that it clears, and it does not use git's force option.
   - A `failed` line means that the folder may be partly deleted, and the command exits with an error. Look at that folder by hand. Its commits are safe, because its branch was merged.
   - Add one line to `limits` for each of this run's tickets whose worktree shows `uncommitted work`, `branch not merged`, `could not check` or `failed`. Add one more line with the count of other worktrees that show those words.
6. Fill `limits` (what "done" leaves out) and `progress`. Add one `limits` line per model the run used: `<model>: <n> tickets finished, <n> fix rounds, <n> moved up`. Add one more line with the coordinator's `total=` and `fresh=` per merged ticket (from the `Coordinator session ended` lines and a last size command), so later runs can compare. `run.py numbers --state run-state.json` prints each ticket's peak size, handovers, tokens, fix rounds and superseded reports.
7. Make the run sheet, and get it checked (`RUN-SHEET.md`). If Dom asked for a video, make that too. Otherwise make none.
8. Set `phases.current` to `Merged`, and set the gates.
9. Write the handoff (`SKILL.md` section 10). Its `Coordinator session ended` line goes on the page, so this comes before the last republish.
10. Rebuild and republish the final page, with the full `files` map.

Never push or merge to a shared branch unless Dom said go.
