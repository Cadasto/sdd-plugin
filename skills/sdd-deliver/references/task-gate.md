# The per-task gate — `/sdd-deliver` step 5

Read this only when `agents.task_review` turns the gate on: `on`, or `lane` on the full lane and on the informative profile. With the default, `off`, the first review pass is the gate, and nothing here applies.

## Dispatch

- **Who:** `agents.reviewers`; in map form, those whose patterns match the task's `Files`.
- **What:** [templates/task-review.md](../../../references/templates/task-review.md), filled for the task.
- **Model:** a small, mechanical task's review may take a cheaper one.

With the gate on, no reviewer configured, or none matching, is unconfigured, not clean: say so and ask the maintainer before continuing.

## The verdict

- **Critical and important findings** go to a new `sdd-implementer` dispatch for the task, in its brief's `Finding` field. Never send them back to the finished worker by message (a resumed worker re-reads its whole context every turn), and never write them to the findings file.
- **A suggestion-only verdict** opens no dispatch.
