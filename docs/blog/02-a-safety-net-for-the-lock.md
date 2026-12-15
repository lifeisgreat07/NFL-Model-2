# A safety net for the one run that cannot be late

Most of this project's scheduled runs can be late without harm: a weekend refresh that runs an hour
after its slot catches up, and a canary that runs late still reads the same data. The Thursday lock
is different. It saves each week's picks before Thursday night's kickoff, and a run that fails, or
never starts, leaves that game without a pick unless someone notices and starts it by hand the same
day. On 2026-12-03, GitHub's own copy of the slot started twenty hours late.

## Once, in time, and only once

The lock safety net (`.github/workflows/nfl-lock-net.yml`, Stage 109) starts the Weekly update one
more time when its slot is still open, from two directions:

- **When any Weekly update run ends.** A `workflow_run` trigger fires the moment a run finishes, so a
  lock that failed is re-run within minutes, long before kickoff.
- **At 11:45 UTC on Tuesday and Thursday**, from cron-job.org, for a slot whose run never started at
  all. GitHub's own copy of that time stays as the fallback; arriving hours late, it finds the slot
  served and does nothing.

What to do is decided in one small function (`src/sports/nfl/lock_net.py`, `decide`), from three
facts: the slot, the last served slot on `main`, and the runs since. The rule that matters most is
the limit: never more than one re-run per slot. A lock that fails twice for the same reason will fail
a third time, and an automatic loop would only hide that. After one re-run the net raises an alert,
"NFL: the lock safety net could not save the slot", and `docs/operations.md` says what to do: start
the Weekly update by hand that day, then find out why both runs failed.

## The token that starts nothing

One detail is easy to miss. A run started with a workflow's own `GITHUB_TOKEN` does not fire other
workflows' `workflow_run` triggers. The re-run the net starts would therefore lock the week and never
rebuild the page. So the net starts the page build itself after its re-run. The same rule had already
broken the page once, on 2026-09-15, when a commit made with that token never triggered the build;
that case is now a mutation case the test suite must catch.

## What it taught

Retry once, automatically, where the deadline is near and the cause is usually transient; then stop
and tell a person. The useful part of a safety net is the alert it raises when it cannot help.
