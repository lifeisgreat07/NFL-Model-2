# Notes from building Sportalytics

Short write-ups of the hard problems in this project, each told from the repository's own record:
the commits, the issues and the decision records it links to. Stage 123 item 84.

- [When the scheduler runs six hours late](01-when-the-scheduler-runs-late.md): starting scheduled
  runs on time from outside GitHub, and the slot guard that made a second copy of each run harmless.
- [A safety net for the one run that cannot be late](02-a-safety-net-for-the-lock.md): re-running a
  failed or unstarted Thursday lock once, in time, and only once.
- [Writing the question down before the answer exists](03-registering-before-results.md): why every
  model change here is registered before its result is seen, and what that has cost and saved.
