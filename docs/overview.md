# Sportalytics in one page

A case study of the whole project: the problem, how it is built, and what it shows. The figures that change
every week live on the site and in the [README](../README.md); this page holds only what stays true.

## The problem

Sports forecasts are easy to publish and hard to trust. A forecaster can quietly change a pick after the
game, quote its best season, tune its model on the games it is then judged on, or compare itself with a
straw man. The question this project set out to answer is narrower than "can a model beat Vegas?": can a
forecasting system be built so that a sceptical reader does not have to take its word for anything?

## The approach

- **Every pick is saved before its game starts, once, and never rewritten.** The git history is the proof:
  each pick's commit time is checked against the game's start ([decision 0003](decisions/0003-kickoff-lock.md)).
- **Every model is set against the betting market and against a plain baseline**, on the same games, with
  log loss as the score, and the pages say where the models lose ([decision 0002](decisions/0002-two-models.md)).
- **Every change to a model is registered before it is tested**: the question, the metric, the decision
  rule and the seasons are written down first, under `experiments/`, and a rejected change stays on the
  record.
- **No rating sees the future.** A game's inputs come only from games before it, and a test fails the build
  if a later observation reaches an earlier prediction.
- **One core, one module per sport**: the NFL, the NHL and the NBA run live, and MLB and the March Madness
  bracket are built to start on their own seasons ([decision 0006](decisions/0006-multi-sport.md)).

## How it is built

Python for the models, the scheduled runs and the static site; GitHub Actions for everything unattended:
the scheduled picks and grading, nightly canaries that read every data source on their own, safety nets that
re-run a failed locking run, and a site build that keeps a sport's last good page when its build fails.
Every alert opens an issue, comments while the trouble lasts, and closes itself when a run recovers.

The development itself is AI-assisted, with checks a person can audit. One agent writes the code; a second,
Booth, starts cold on every pull request, cannot push, and re-runs each claim in its description before it
reports ([decision 0004](decisions/0004-booth-read-only.md)); a third, Spotter, reviews rendered pages; a
fourth, Line Judge, reads the scheduled runs' logs. Merging stays a human decision.

The tests are tested too: a committed mutation corpus breaks the code in known ways, one case at a time,
and fails if the suite does not notice; a pull request runs every case whose code it touches.

## What it shows

- The models do not beat the betting market, and the record says so, game by game, on Season Accuracy.
- A claim that cannot be checked is not made: the [case studies](case-studies/README.md) are the times this
  project caught itself out, how, and what it cost.
- An unattended system can say when it is wrong: the Operations page lists every alert of the last 90 days,
  open and closed.

Live: [the site](https://lifeisgreat07.github.io/NFL-Model-2/) ·
[Season Accuracy (NFL)](https://lifeisgreat07.github.io/NFL-Model-2/nfl/#accuracy) ·
[Checking the AI's work](https://lifeisgreat07.github.io/NFL-Model-2/nfl/#reliability) ·
[Operations](https://lifeisgreat07.github.io/NFL-Model-2/ops/)
