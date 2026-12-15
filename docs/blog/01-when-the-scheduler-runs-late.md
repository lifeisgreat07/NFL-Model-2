# When the scheduler runs six hours late

The NFL picks are locked by a scheduled run on Thursday morning, before that night's kickoff. A pick
saved after a game starts is not a forecast, so the lock has to run on time. For the first weeks it
did. Then, from 2026-09-22, GitHub's `schedule:` trigger began starting runs here 3.5 to 6.5 hours
late, while runs started by hand through `workflow_dispatch` still began within seconds. The delay
was GitHub's queue, not the runners, so a faster job would not have helped: the trigger had to change.

## Starting runs from outside

Decision record [0005](../decisions/0005-cron-job-org.md) moved the starting gun to cron-job.org, a
web service that sends a `workflow_dispatch` request at each scheduled time. It holds one
fine-grained token for this repository with Actions read and write: it can start a workflow, and it
cannot push. On its first day the requested runs started within a minute of their times, and
GitHub's own late copies of the same slots arrived between two and nearly nine hours after them.

GitHub's cron stayed in every workflow as the fallback. That choice is the interesting part, because
it means every slot now runs twice.

## Making a second run harmless

For a job that only reads, a second run costs nothing. For a job that commits, it can do damage. A
late copy of Thursday's lock would find the week already locked, move on to the next week, and save
a preview of it in the middle of the week, a commit nobody asked for, written under the wrong week.

So the Weekly update stayed on GitHub's cron until the slot guard existed (Stage 42). The guard is
the workflow's first job: it works out which slot the run belongs to and reads the last served slot
from `data/nfl/run_slots/weekly-update.json` on `main`. A slot already served is skipped, and runs
queue in one concurrency group so two copies never race. If the guard itself fails, the week runs
anyway and the guard raises its own alert: failing closed would trade a duplicate run for a missed
lock, which is the worse failure. `tests/test_slot_guard.py` holds all of this.

## Seeing a run that never started

Moving the trigger outside GitHub added a new way to fail: a cron-job.org job that never fires. Two
did, for four days, before anyone noticed by reading the Actions history. Now GitHub's late copy of
each slot asks the Actions API whether a dispatched run started near it, and opens or comments on an
issue when none did (`src/core/missed_dispatch.py`). The fallback that was kept as insurance became
the check on the thing that replaced it.

## What it taught

Two triggers for one job is only safe when the job can tell it has already run, and the check for
"already run" has to fail in the direction that keeps the forecast on time.
