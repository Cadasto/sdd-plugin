# `/sdd-triage --backlog` — after merges

Carry the leftovers of merged pull requests to `docs/backlog.md`, then consolidate it. Runs alone, on the default branch, pulled, or a branch fresh from it. [review.md § The backlog](../../../references/review.md#the-backlog) owns what a line looks like, what `harvest` carries and how the file is consolidated.

1. `sdd-pr harvest --dry-run`. No `harvested_through` yet: ask the maintainer once for the start, a date or a pull request (default: the one just merged), and pass it as `--since` to both runs.
2. `sdd-pr harvest`; then consolidate the file exactly as § The backlog says, keeping it at about 40 lines. A line the maintainer wants tracked elsewhere becomes "tracked in <link>": ask, never file it. Ask no carry-or-drop question: the diff is the review.
3. Commit `docs/backlog.md` by path, the message saying what was added, merged and dropped, each dropped line named.
