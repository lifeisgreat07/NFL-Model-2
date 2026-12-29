# Where everything is

A map, not a description. Answers "which file do I open for X" so a session
does not have to grep the repository to find out what it already built.

Updated when the structure changes, not every session.

---

## The four documents, and which job each has

Splitting these was the point: one file was doing all four jobs and going stale
in the parts that changed fastest.

| File | Holds | Rewritten |
|---|---|---|
| `docs/context.md` | What is true TODAY: open branches, the next action | Every session |
| `docs/index.md` | This map | When structure changes |
| `CLAUDE.md` | What stays true for months: methodology, findings, environment, the PR loop | When a rule changes |
| `docs/traps.md` | Every trap that has actually bitten, and the durable shape of each | When something surprises a session |
| `docs/stage-history.md` | The index of the stage history: which era file holds which stages | When a new era file starts |
| `docs/history/` | Every stage, finished or planned, under its frozen number, one file per era (split out of `docs/stage-history.md` by Stage 49 item 24) | When a stage is planned or finished: in the newest era's file |
| `memory/` | One file per session: what happened and why | Appended, never edited |

**Every command in one place:** `python tasks.py` lists the tasks (test,
lint, build, browser checks, the mutation slice, the wrap-up), each held
to the workflow it copies by `tests/test_tasks.py`.

**Session start:** `python -m src.agents.session_start` — it computes the state rather
than restating it, and cross-checks what `docs/context.md` claims against git.
Then read `docs/context.md`, then CLAUDE.md, then `docs/traps.md` before a
PR, a measurement or a mutation run. Reach for `memory/` only to answer
"why did we decide that".

**Session end:** `python -m src.agents.session_wrapup`, then rewrite `docs/context.md`
and add a `memory/` entry.

Neither script fetches pull-request state — there is no `gh` CLI on this
machine, and a guessed PR status would be exactly the unverified claim this
project is built to avoid. Check open PRs on GitHub yourself.

## The model

| Path | What it does |
|---|---|
| `src/sports/nfl/config.py` | Constants and `VERSION_HISTORY`. The changelog page renders from this object, so the page cannot drift from the constant. |
| `src/sports/nfl/ratings_engine.py` | Opponent-adjusted ridge ratings and QB ratings. |
| `src/sports/nfl/weekly_update.py` | The weekly routine: predictions, grading, playoff odds. |
| `src/sports/nfl/research/calibration.py` | Backtest calibration. Run deliberately, not per build; takes minutes. |
| `src/sports/nfl/research/compare_data_sources.py` | Run by hand before flipping `USE_NFLREADPY` in `src/sports/nfl/data_loader.py`: checks the two loaders agree on values (the loader's own `__main__` checks the columns). Not dead, though the 2026-09-29 re-audit read it so. |
| `src/sports/nfl/research/backfill_game_dates.py` | Run by hand: adds the schedule's `gameday`, `gametime_et` and `weekday` to prediction files saved before those fields existed, never changing an existing key; `--check` writes nothing. `tests/test_game_datetime_fields.py` names it as the repair when a file lacks them. |

## Stage 5: model experiments

| Path | What it does |
|---|---|
| `experiments/nfl/stage5/registry.json` | Every question Stage 5 asks, the rule that decides it, and the confirmatory budget. Committed before any answer. |
| `experiments/nfl/stage5/results/` | One file per answered question, with the numbers the label rests on. |
| `src/sports/nfl/research/stage5_run.py` | `build` makes the feature table (and proves it matches production); `run <id>` answers one registered question. |
| `src/sports/nfl/research/stage5_eval.py` | Walk-forward, paired bootstrap, the screen, the budget, and the forward-holdout refusal. |
| `src/sports/nfl/research/stage5_data.py` | The game table: incumbent features plus every registered variant, including the three quarterback specs. |
| `src/sports/nfl/research/kalman_ratings.py` | State-space team ratings (H7). |
| `src/sports/nfl/research/stage5_residuals.py` | Descriptive only: where the live Model A loses log loss, by pre-chosen slice. Writes `experiments/nfl/stage5/residuals.json`. |
| `tests/test_stage5_published_numbers.py` | Every figure in `experiments/nfl/stage5/README.md` against the file it came from. |
| `tests/test_stage5_registry.py` | Registration before answer, labels recomputed, budget held, and the harness's own rules. |

## Stage 6: new data sources

| Path | What it does |
|---|---|
| `experiments/nfl/stage6/registry.json` | Every question Stage 6 asks (Next Gen Stats first), the order they may be asked in, and one confirmatory budget for the stage. Committed before any Next Gen Stats data was loaded. |
| `experiments/nfl/stage6/README.md` | The questions in plain words, and why the budget is five. |
| `tests/test_stage6_registry.py` | Registration before answer, labels recomputed, preconditions held, budget fixed and not overspent. |
| `src/sports/nfl/research/stage6_run.py` | `build` loads play-by-play and Next Gen Stats and makes the inputs (and proves the game table matches production); `run <id>` answers one registered question. |
| `src/sports/nfl/research/stage6_data.py` | Trailing values in the production QB rating's shape, qb_games, the N1 feature sets, weighted least squares, the cluster bootstrap and the screen rule. |
| `tests/test_stage6_data.py` | Trailing values against the production QB rating, no week reaching its own inputs, and the screen's arithmetic. |

## The dashboard

| Path | What it does |
|---|---|
| `src/dashboard/` | The whole site, as a template in parts: `src/dashboard/page.html` includes `src/dashboard/styles.css`, `src/dashboard/body.html` and the script's six parts, `src/dashboard/app_controls.js` to `src/dashboard/app_pages.js` (Stage 87 item 4). Placeholders like `__TEAMS_JSON__` are swapped at build time. |
| `src/core/template_parts.py` | Joins the parts into the one template the generator fills; `read_template()` is how tests read it. |
| `src/sports/nfl/generate_dashboard.py` | Reads `data/`, fills the placeholders, writes `index.html`. |
| `conftest.py` | Repository root. Builds the page once per test session, because roughly a dozen tests read it and seven of them *skip* rather than fail when it is absent. |

`index.html` and `dist/` are build outputs and are **not tracked**. Pages
publishes them from a CI build; run `src/sports/nfl/generate_dashboard.py` to see them
locally. They were committed until Stage 8c phase 2, which is why several
notes elsewhere still describe them as files you can open in the repository.

## The agents

| Path | What it does |
|---|---|
| `src/agents/scout_preflight.py` | Checks a PR description against reality before it opens. |
| `src/agents/booth_verdict.py` | Parses the machine-readable verdict block out of a Booth report. |
| `src/agents/booth_fixture_runner.py` | Runs deliberately-bad PRs that Booth must catch. |
| `src/agents/spotter_fixtures.py` | Spotter's two fixtures (`tests/spotter_fixtures/`): a planted visual defect it must name and a clean change it must not. Appends a fixture's stylesheet change to a branch, records the comment Spotter posted, and re-checks the recorded reading for free. |
| `src/agents/collect_agent_log.py` | Turns Booth's audit comments into the data the reliability page renders. |
| `src/agents/session_start.py` | Orientation: branch state, branch list, what `docs/context.md` claims vs what git knows, suite count vs the documented one, and (unless `--offline`) the unattended jobs' last 36 hours, the QB routine's latest PR, open PRs and open issues from GitHub's public API. Never gates. |
| `src/agents/session_wrapup.py` | End-of-session checks. Mechanical ones plus a by-hand list. This one gates. |

## Case studies (Stage 7)

| Path | What it does |
|---|---|
| `docs/case-studies/` | One write-up per real problem, for a technical reader. `README.md` there is the index. |
| `docs/blog/` | Short posts on the hard problems for a general technical reader: the late scheduler and the slot guard, the lock safety net, registering before results (Stage 123 item 84). `README.md` there is the index. |
| `src/sports/nfl/research/measure_qb_leak.py` | Measures what the QB rating leak did to the backtest, on today's code. Writes `data/nfl/qb_leak_effect.json`. |
| `docs/pandas-2-plan.md` | The plan for moving off pandas 1.5.3: the decisions to make first, the steps, and every published figure to regenerate as part of it (Stage 88 item 7). Not started. |
| `docs/architecture.md` | The whole system on one diagram, with the file behind each box. |
| `docs/decisions/README.md` | The decision records (Stage 49 item 22): one page per decision the rest rests on, with why, the cost and what would reopen it. |
| `docs/lessons-learned.md` | The lessons across all of it, each pointing at where it came from. Linked from "Checking the AI's work". |
| `tests/test_lessons_learned.py` | Every link, path and trap the lessons cite still exists, in the document each citation names. |
| `tests/test_case_studies.py` | Cards on "Checking the AI's work" against the files; every cited commit and quoted figure against its commit; measured figures against their data file. |

## The tests worth knowing about

| Path | What it guards |
|---|---|
| `tests/mutation/` | The mutation corpus. `python tests/mutation/runner.py` — a case must name the test it expects to catch it. |
| `tests/test_stage_history_split.py` | The history index lists every era file under `docs/history/` and no missing one; each file stays under its size limit; no section appears twice; the split lost no line of the old history. |
| `tests/test_claude_md_freshness.py` | Every path and test CLAUDE.md, `docs/traps.md` and `docs/stage-history.md` name exists; stage headings are ordered and unique across the era files; CLAUDE.md holds no stage section, points at both files and stays under 450 lines. |
| `tests/test_plain_language.py` | Statistics vocabulary stays off the reader-facing pages. Reads the JavaScript, not just the markup. |
| `tests/test_workflow_docs.py` | These four documents stay honest — see it for what "honest" means here. |
| `tests/test_readme_accuracy.py` | README.md may not name a path that is not there, and its stated counts are compared against what they count. |
| `tests/test_wrapup_date_slack.py` | The wrap-up gate's date tolerance is one-directional — tomorrow passes, yesterday does not — and both directions are asserted. |
| `tests/test_generated_data_reaches_the_page.py` | A workflow that writes data the dashboard reads must also cause a rebuild. The collector wrote 44 audits to main and the page never changed. |

## Workflows

| Path | When it runs |
|---|---|
| `.github/workflows/booth-pr-audit.yml` | Every PR open, push and description edit. Two jobs: **audit** runs Booth with read-only grants and keeps the report it writes; **post**, the only job that can write and with no model, checks out the base, posts the report and runs `src/agents/booth_report_posted.py`. |
| `.github/workflows/booth-alert.yml` | After every Booth audit run. A failed or timed-out audit becomes an issue (`src/agents/booth_alert.py`, `src/core/alerts.py`); cancelled and successful runs raise nothing. |
| `.github/workflows/nfl-nightly-canary.yml` | 06:00 UTC every night, and by hand. Runs the weekly data path without writing anything (`src/sports/nfl/canary.py`): the loads, the data-quality checks, nflverse's columns against `data/nfl/nflverse_schema.json` (`src/sports/nfl/schema_check.py`), and the shape of next week's nfl.com schedule page, the TV-channel source. A failure opens or comments on the issue "NFL: Nightly canary failing". |
| `.github/workflows/nightly-mutation.yml` | 06:30 UTC every night, and by hand. Runs 90 cases of the mutation corpus chosen by a seed that is the UTC date, plus that night's share of the src/core and src/sports rotation (`tests/mutation/runner.py --sample 90 --rotate --seed YYYYMMDD`), split across three jobs side by side (`--shard 0/3` to `2/3`; Stage 117), and writes each job's counts by status to the run's summary. One report job after them raises or closes the alert. Anything not caught by the test it names fails the run. Writes nothing to the repository. |
| `.github/workflows/nightly-dependency-audit.yml` | 07:45 UTC every night, and by hand. pip-audit (pinned, installed in this job only) over `requirements.txt`, report-only (Stage 45 item 3): a finding opens or comments on "Dependency audit found known vulnerabilities", an audit that could not run on "Dependency audit could not run". Changes no pin. Writes nothing. |
| `.github/workflows/nightly-random-order.yml` | 07:15 UTC every night, and by hand. The whole suite in a random order across all files, seeded by the UTC date (`--random-order-bucket=global --random-order-seed=YYYYMMDD`), so a test that depends on what ran before it fails. pytest-random-order is installed in this job only. A failure opens or comments on the issue "Nightly shuffled suite failing" with the replay command. Writes nothing. |
| `.github/workflows/nfl-weekly-update.yml` | The weekly routine. After grading it runs the drift check (`src/sports/nfl/drift_alert.py`), which opens the issue "Model drift detected" on a flag and never fails the run. Writes a summary to the run's page (`src/sports/nfl/weekly_summary.py`), then reads TV channels and team news in steps that cannot fail the run, and a failed run opens the issue "NFL: Weekly update failed". Commits predictions, results and data, after rebasing onto main so a merge during the run cannot make the push fail — **not** the dashboard, which the Pages deploy below rebuilds from that push. |
| `.github/workflows/nfl-lock-net.yml` | The lock safety net (Stage 109): when a Weekly update run ends, and at 11:45 UTC on Tuesday and Thursday, `src/sports/nfl/lock_net.py` re-runs a slot still open with no run going, once, then starts the page build; a second failure opens "NFL: the lock safety net could not save the slot". |
| `.github/workflows/day-net.yml` | The daily-run safety net (Stage 115): when an NHL or NBA daily run ends without success, `src/core/day_net.py` starts that slot once more and then the page build; a second failure opens "Day sports: the daily-run safety net could not save the slot". |
| `.github/workflows/nfl-weekly-recap.yml` | Tuesday 15:23 UTC, and by hand (Stage 122 item 71). `src/sports/nfl/recap.py facts` gathers the latest graded week; an agent with a read-only token writes a short recap from that file alone; `recap publish`, code and not a model, refuses any number the facts do not hold, betting language, links or @ mentions, and commits a passing recap to `results/nfl/recaps/`, which Season Accuracy shows. A refusal opens the issue "NFL: weekly recap not published". |
| `.github/workflows/nfl-weekend-refresh.yml` | Friday 05:17, Sunday 21:47 and Monday 05:37 UTC, and by hand. Runs `src/sports/nfl/weekend_refresh.py`, which writes game status, final scores and the latest line for each locked, not yet fully graded week to `data/nfl/game_status/`, appends the same weeks' spreads to `data/nfl/line_history/` (Stage 33 item 23, so the archive reaches the closing line), and commits those two directories only -- never a pick or a grade. It then reads TV channels (`src/sports/nfl/tv_channels.py --pending`) and team news (`src/sports/nfl/team_news.py --pending`) and commits their week files too, each in a step that cannot fail the run. It rebases onto main just before committing, so a merge during the run cannot lose its snapshot. A failure opens the issue "NFL: Weekend refresh failed". |
| `.github/workflows/nfl-override-check.yml` | A pull request that opens, updates or reopens touching `data/nfl/qb_overrides/`. Runs `src/sports/nfl/override_check.py` from the base commit on the pull request's override files: fails when a player is not a quarterback on the team's current roster or a source is not a team site or listed outlet (Stage 88 item 4). |
| `.github/workflows/nfl-override-watch.yml` | A pull request that opens, reopens or closes touching `data/nfl/qb_overrides/`. Runs `src/sports/nfl/override_watch.py` from the base commit: opens "NFL: <season> week <N> QB override waiting to merge" naming the usual lock (Thursday 11:00 UTC, Tuesday for a week that opens on Wednesday or Thanksgiving), and closes it with a comment when the pull request is merged or closed (Stage 81 item 1). A merge by the auto-merge workflow starts no workflow, so the Weekly update's before-lock step closes those (Stage 106 item 5). |
| `.github/workflows/nfl-override-check-alert.yml` | The QB override check finishing with a failure (`workflow_run`, from the copy on the default branch). Runs `src/sports/nfl/override_watch.py --check-event`: comments on the week's waiting issue that the pull request will not merge itself (Stage 106 item 2). |
| `.github/workflows/nfl-override-automerge.yml` | A pull request that opens, updates or reopens touching `data/nfl/qb_overrides/`, and only when the repository variable `AUTO_MERGE_OVERRIDES` is `true` (unset: the job does not run). Runs the base commit's `src/sports/nfl/override_check.py` and `src/sports/nfl/override_automerge.py` on the pull request's files: merges it when every changed file is a week's override file, added or modified, the pull request is from this repository, and the check passed; otherwise leaves it for a person and says why (Stage 90 item 4). |
| `.github/workflows/booth-regression.yml` | Manual dispatch only. |
| `.github/workflows/run-tests.yml` | The suite, on push and PR. |
| `.github/workflows/browser-checks.yml` | PRs touching the page's inputs, and pushes to main. Builds the page and runs `tests/browser/check_page.py` over every page at six widths in Chromium, after `--self-test` proves each rule can fail. Playwright and axe-core are installed in the runner, pinned, and never committed. |
| `.github/workflows/nhl-daily.yml` | 14:00 and 21:00 UTC, and by hand. The NHL's daily run (`src/sports/nhl/daily.py`): saves each game's pick before it starts, grades final games, runs the drift check, and commits only the NHL's own folders. Alerts "NHL: daily run failed" and "NHL: drift check flagged" (Stage 58). |
| `.github/workflows/nhl-canary.yml` | 06:40 UTC, and by hand. Every read the NHL's daily run makes (`src/sports/nhl/canary.py`); writes nothing. Alerts "NHL: nightly canary failing" (Stage 58). |
| `.github/workflows/ncaam-collect.yml` | 13:23 UTC, and by hand. Men's college results for the March Madness bracket (`src/sports/ncaam/collector.py`, Stage 103): the last three days' finals, each stored once with when it was read. |
| `.github/workflows/mlb-canary.yml` | 07:10 UTC, and by hand. Each source MLB's daily run reads, on its own (`src/sports/mlb/canary.py`); writes nothing. One issue per failing source, "MLB: <source> failing in the nightly canary" (Stage 101). |
| `.github/workflows/mlb-spring-probables.yml` | Every 30 minutes in February and March, and by hand. When MLB names its probable pitchers in spring training (`src/sports/mlb/probables_timing.py`, Stage 101 item 2), measured to set MLB's daily run times by the registered rule; reads nothing after 2027-03-21. |
| `.github/workflows/nba-daily.yml` | 16:00 and 21:30 UTC, and by hand. The NBA's daily run (`src/sports/nba/daily.py`): saves each game's pick before it starts, priced by ESPN, then Kalshi, else "no price"; grades final games, runs the drift check, and commits only the NBA's own folders. Alerts "NBA: daily run failed" and "NBA: drift check flagged" (Stage 65). |
| `.github/workflows/nba-canary.yml` | 06:50 UTC, and by hand. Each source the NBA's daily run reads, on its own (`src/sports/nba/canary.py`); writes nothing. One issue per failing source, "NBA: <source> failing in the nightly canary" (Stage 65). |
| `.github/workflows/line-judge-diagnose.yml` | Called by the `diagnose` job of the four judged workflows (the NFL's Weekly update and Weekend refresh, the NHL's and the NBA's daily runs), only when their `line-judge` job found something. One job runs an agent with read-only access (`LINE_JUDGE_PROTOCOL.md`) to read the finding against the run's logs (fetched by `src/core/job_logs.py`); a second, which runs no model, comments its diagnosis on the same alert issue (Stage 44). |
| `.github/workflows/scorecard.yml` | A push to main touching `.github/` or the pins, a change of branch rules, and by hand (Stage 118 item 42). The OpenSSF Scorecard's score, published at api.securityscorecards.dev, and its findings in the Security tab. |
| `.github/workflows/runner-trial.yml` | By hand only (Stage 118 item 30). The suite and a full site build on the runner image named (`ubuntu-26.04` by default), writing nothing, before every job moves off `ubuntu-24.04` (tests/test_runner_image.py). |
| `.github/workflows/fault-drill.yml` | The 1st of each month at 09:17 UTC, and by hand (Stage 116 item 27). `src/core/fault_drill.py` raises a real alert titled as a drill, checks it is open, resolves it as a recovered run would and checks it is closed; anything that does not happen fails the run, which shows on the Operations page and is mailed by GitHub. |
| `.github/workflows/line-judge-digest.yml` | Monday 08:23 UTC, and by hand. Counts how last week's runs of the four judged workflows were judged -- right, with findings, not judged, and the Weekly update's late copies the slot guard skipped (Stage 110) -- from the Actions API (`src/core/line_judge_digest.py`, plain code) and comments the count on the standing issue "Line Judge weekly digest". Writes nothing (Stage 44). |
| `.github/workflows/nhl-data-probe.yml` | PRs touching it, and by hand. Runs `src/sports/nhl/data_probe.py`: can GitHub's runners read every source the NHL's go/no-go relies on (the league's schedule, play-by-play, box score and live odds, ESPN's past odds, the SportsDataverse fallback, Daily Faceoff's goalies), each in the shape a later stage needs? Writes nothing (Stage 51; `docs/nhl-data.md`). |
| `.github/workflows/mlb-data-probe.yml` | PRs touching it, and by hand. Runs `src/sports/mlb/data_probe.py`: can GitHub's runners read the MLB Stats API in the shape MLB's later stages need (a day's schedule with probable pitchers, a doubleheader, the season ahead, a box score, the 30 clubs)? It also reports, without failing, Retrosheet's game log, ESPN's scoreboard and a past moneyline, and DraftKings, Kalshi and Polymarket. Writes nothing (Stage 97 item 1). |
| `.github/workflows/nba-data-probe.yml` | PRs touching it, and by hand. Runs `src/sports/nba/data_probe.py`: can GitHub's runners read what the NBA's live run needs (SportsDataverse's hoopR schedule, team box and player box files)? It also reports, without failing, whether ESPN and the league's `cdn.nba.com` answer a runner. Writes nothing (Stage 61; `docs/nba-data.md`). |
| `.github/workflows/nfl-schedule-probe.yml` | PRs touching it, and by hand. Runs `src/sports/nfl/nfl_schedule_probe.py`: can GitHub's runners read nfl.com's by-week schedule, and is every game complete and from the week asked for? Writes nothing. |
| `.github/workflows/collect-agent-log.yml` | Manual dispatch, and each pull request merged into main, to record what the agents actually did. |
| `.github/workflows/nfl-run-backtest.yml` | The backtest, deliberately not on every push. |
| `.github/workflows/nhl-run-backtest.yml` | The NHL's backtest re-run against its committed results, by hand. |
| `.github/workflows/nba-run-backtest.yml` | The NBA's backtest re-run against its committed results, by hand. |
| `.github/workflows/releases.yml` | A GitHub Release for each tagged model version, by hand (Stage 41) or when a `v*` tag is pushed (Stage 49). |
| `.github/workflows/scout-preflight.yml` | Every PR open, push and description edit. Runs `src/agents/scout_preflight.py` against the PR description so a wrong count is caught before Booth spends an audit on it. It existed as a manual tool from PR #26 and nothing ran it; the defect it was built to catch then shipped four more times. Also re-checks on `synchronize`, because a rebase can falsify a number nobody retyped. |
| `.github/workflows/spotter.yml` | A pull request that touches a page's files, `src/site/build.py` or Spotter itself (forks are refused). Four jobs, one writer and one model. **render** builds the pull request's pages and the base's and takes pictures of the pages the change can alter at 390x844 and 1440x900 in both themes (`src/agents/spotter_pages.py` picks the pages, `tests/browser/spotter_render.py` takes the pictures); `contents: read`, no model. **vet** checks out the base and holds the pictures to what the renderer writes -- its file names, real PNGs as wide as their viewport, manifests that name every picture (`src/agents/spotter_renders_check.py`, Stage 82 item 6); no write, no model. **publish** is the only job with `contents: write`, and publishes only what vet passed: it moves the pictures to the orphan branch `spotter-renders` and prunes the folders of closed pull requests, running none of the pull request's code. **read** holds the model with `contents: read` and `pull-requests: write`; the model can read the pictures and write one reading file (`SPOTTER_PROTOCOL.md`, from the base) and cannot post, and a checker copied aside first (`src/agents/spotter_comment.py`) lists every picture, refuses a reading with a verdict word or a link, and posts or updates the one comment. Advisory (ADR 0007). |
| `.github/workflows/deploy-pages.yml` | Push to main touching `src/`, `data/`, `predictions/`, `results/`, `assets/` (the self-hosted font, inlined at build) — **and** after `.github/workflows/collect-agent-log.yml` finishes, because a commit pushed by another workflow's GITHUB_TOKEN cannot trigger a workflow on its own — plus manual dispatch. The **only** builder of the published site. Since Stage 53 it runs `src/site/build.py`, which builds each sport's page on its own (the NFL's at `nfl/`, the NHL's at `nhl/`, the NBA's at `nba/`, and the home page at the root, `src/site/home.py`), keeps a failed sport's live page and opens an issue for that sport (`src/site/alert_failed.py`, with `issues: write`). It refuses to publish an NFL page whose data is missing or empty (`src/sports/nfl/check_build.py`), and is also started when the NHL daily run commits. `index.html` and `dist/` are untracked, so there is no committed copy to serve; it does not commit anything, and `contents: read` means it cannot. Before building it reads the scheduled jobs' last 30 runs from GitHub's Actions API (`src/sports/nfl/recent_runs.py`, with `actions: read`) into a gitignored file the page shows on Checking the AI's work. A third job, `attest`, signs the published artifact's build provenance (Stage 118 item 44; `id-token` and `attestations: write`, no other job holds the latter); docs/operations.md says how to check it. |
