# Rotating a credential

Stage 118 item 45. Every credential the unattended runs depend on is listed in `.github/credentials.json`, with
its expiry date. Every Monday the nightly dependency audit opens an issue 30 days before one expires
("A credential expires within 30 days"). This page is what to do then, step by step, and what to do at once if a
credential leaks. `tests/test_token_rotation.py` fails if a credential is listed there and not here.

GitHub's own `GITHUB_TOKEN` is not on the list: GitHub makes a new one for every run, and it expires when the run
ends.

## CLAUDE_CODE_OAUTH_TOKEN

Used by Booth, Spotter and Line Judge. Without it, no pull request can be audited, so none meets the merge rule.

**Routine renewal**, any time in the 30 days before it expires:

1. On your PC, open a terminal (PowerShell) and run `claude setup-token`. Sign in when the browser asks.
2. The terminal prints a long token. Copy all of it. Do not paste it anywhere but step 5.
3. Go to https://github.com/lifeisgreat07/NFL-Model-2/settings/secrets/actions (signed in).
4. Under **Repository secrets**, find **CLAUDE_CODE_OAUTH_TOKEN** and click the pencil (Update) next to it.
5. Paste the token into **Value** and click **Update secret**.
6. In `.github/credentials.json`, set this entry's `expires` to one year from today and `expires_basis` to
   "Renewed on <today's date> with claude setup-token; one year". Commit it on a branch and merge it as usual.

**Check it worked:** go to https://github.com/lifeisgreat07/NFL-Model-2/actions/workflows/booth-regression.yml,
click **Run workflow**, then **Run workflow** again. The run should get past its "Run Booth" step. A failure there
that mentions authentication means the secret was not pasted whole: repeat steps 4 and 5.

**If it leaks** (pasted into a chat, a commit, an issue, a screenshot): do steps 1 to 5 at once. The old token
stops being the one GitHub uses the moment the secret is updated. If it was committed, tell Claude in the next
session so the commit can be handled, and do not rely on deleting the commit: assume the token was copied.

## cron-job.org GitHub token

Used by every cron-job.org job to start its workflow on time (`docs/decisions/0005-cron-job-org.md`). Without it,
the scheduled runs start only from GitHub's own cron, hours late, and each slot cron-job.org covers opens a
"cron-job.org did not start a scheduled run" issue.

**Routine renewal**, any time in the 30 days before it expires:

1. Go to https://github.com/settings/personal-access-tokens (signed in) and click **Generate new token**.
2. **Token name:** `cron-job.org dispatch <year>`. **Expiration:** 1 year (366 days).
3. **Repository access:** choose **Only select repositories**, then pick **lifeisgreat07/NFL-Model-2**.
4. Under **Permissions**, **Repository permissions**, set **Actions** to **Read and write**. Leave everything else
   at **No access**.
5. Click **Generate token** and copy it (it is shown once).
6. Go to https://console.cron-job.org/jobs (signed in). For **each** job: click it, open **Advanced**, find the
   `Authorization` header, replace the part after `Bearer ` with the new token, and click **Save**. Every job must be
   done; one left with the old token fails the day the old token expires.
7. Back on https://github.com/settings/personal-access-tokens, open the old cron-job.org token and click
   **Delete** (after step 6, not before).
8. In `.github/credentials.json`, set this entry's `expires` to the new token's date (GitHub shows it on the
   token's page) and `expires_basis` to "Made on <today's date>, one year". Commit it on a branch and merge it.

**Check it worked:** in cron-job.org, open any one job and click **Test run**. On
https://github.com/lifeisgreat07/NFL-Model-2/actions a new run of that job's workflow should appear within a
minute, started by `workflow_dispatch`.

**If it leaks:** delete it at once at https://github.com/settings/personal-access-tokens (step 7 first), then do
steps 1 to 6. Until step 6 is done the runs start late from GitHub's own cron, which is the designed fallback:
nothing is lost but time.

## ODDS_API_KEY

Used by the NFL Weekly update's "Read the consensus line" step (`src/sports/nfl/consensus.py`). Without it the step
says it has no key and does nothing: every pick and grade is the same, and Season Accuracy goes without the
several-book check. **The secret is not set yet**; the same steps add it the first time.

**Routine renewal**, at the review date, or the first time the key is added:

1. Go to https://the-odds-api.com and sign in to the account page, or ask for a free key with **Get API Key** (it
   arrives by email). Copy the key.
2. Go to https://github.com/lifeisgreat07/NFL-Model-2/settings/secrets/actions (signed in).
3. Under **Repository secrets**, click the pencil next to **ODDS_API_KEY**. The first time, click **New repository
   secret** instead and type `ODDS_API_KEY` as the **Name**.
4. Paste the key into **Secret** and save it.
5. In `.github/credentials.json`, set this entry's `expires` to one year from today (free keys carry no expiry date;
   it is a date to look again) and say so in `expires_basis`. Commit it on a branch and merge it as usual.

**Check it worked:** open the next NFL weekly update run on
https://github.com/lifeisgreat07/NFL-Model-2/actions and read its "Read the consensus line" step: it should say how
many games The Odds API priced.

**If it leaks:** ask for a new key and do steps 1 to 4 at once. The key can only read odds and spend the free
plan's monthly credits, so nothing in this repository is at risk.
