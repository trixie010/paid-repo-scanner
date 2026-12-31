# paid-repo-scanner

Sends Telegram alerts for two things, both run by GitHub Actions:

1. **Watchlist** (every ~10 minutes): new open issues in repos you choose. Issues that are already taken are hidden, so an alert means there is still something you can grab.
2. **Discovery** (daily, around 08:07 UTC): issues and repo files elsewhere on
   GitHub that suggest paid work, ranked by how direct the evidence is.

## Watchlist

Edit `watchlist.json`:

| Key | Meaning |
|---|---|
| `repos` | `owner/repo` list to watch |
| `orgs` | Watch every active repo in these orgs |
| `org_repo_limit` | Max repos per org, most recently pushed first (default 30) |
| `lookback_days` | Only issues created in this window (default 2) |
| `max_comments` | Skip threads with more comments than this (default 25) |
| `skip_labels` | Skip issues with these labels |
| `hide_states` | Hide these: `assigned`, `has-pr`. Set to `[]` to see everything |

Every alert is checked for signs it is taken:

| Icon | Meaning | Shown? |
|---|---|---|
| 🟢 | Untouched: no assignee, no open PR, no claim comment | yes |
| 🟡 | Someone commented that they are on it | yes |
| 🟠 | Assigned | hidden |
| 🔴 | An open PR already references it | hidden |

The claim-comment check is a text match ("I'll take this", "I'm working on
it"), so it can miss unusual wording. Read the issue before you start.

No keyword filter is applied to the watchlist. Everything in your watched
repos is shown.

**Watching a whole org:** some orgs have 200+ repos. Adding `"orgs": ["acme"]`
covers the 30 most recently pushed. Each repo costs API calls every run, so
with 10-minute runs, stay under about 30 repos. Authenticated requests get
5,000 per hour, and each run uses roughly (repos + a few) calls.

The shipped `watchlist.json` has an empty `repos` list, so it does not watch
any repositories (including tscircuit) until you add your own.

## Discovery

Runs daily around 08:07 UTC. If the daily run is delayed or skipped by GitHub,
the next ordinary watchlist run catches up automatically once discovery is more
than ~24.5 hours overdue. Looks for paid work **anywhere on GitHub**, using two
sources merged into one ranked list.

**Issues** created in the last few days with a bounty label, a points label
(like `200 points`), a money amount, or a named payout platform. A bare `paid`
or `reward` label is **not** enough on its own: those mean paid-plan features and
in-game rewards in many repos. They only count when backed by a payment-context
amount or a payout platform. Proposed or draft bounties are kept as weaker leads
(tier B), not strong claims.

Payment amounts can be fiat or crypto: `$`/USD (including ACH/wire wording),
EUR/GBP (`€`/`£`), and common web3 tokens such as USDC, USDT, DAI, ETH, SOL,
BTC, MATIC and AVAX. Issue money amounts need payment context: a
bounty/reward/payout amount tied to work. Unrelated numbers in news or
daily-digest issues are rejected, as are
costs, settlements, pricing, funding rounds, profit-sharing text and rate tables.
Payout-platform mentions follow the same rule: work platforms can be a lead,
while donation/sponsorship platforms (`GitHub Sponsors`, `Open Collective`, etc.)
need explicit payment-for-work wording and are ignored in "support us", "donate"
or "add funds" template footers.

**Files**: `CONTRIBUTING.md` and `README.md` wording where **the project** says it
pays contributors, for example "we pay contributors", "contributors are paid",
"contributors are paid via GitHub Sponsors" or "we run a bounty program", plus
`FUNDING.yml` donation-only signals (tier C). Both `CONTRIBUTING.md` and
`README.md` are searched directly for those payment phrases. The
text is read **one sentence at a time**, and a sentence
is thrown out if the payer is not the project or the wording is about
donations/support. Rejected shapes include:

- "if you are contributing as part of paid work" (your employer pays)
- "compensated by their employer / a third party" (not the project)
- "bug reports from paying customers" (customers pay)
- "pay attention to your issues" (the verb, not money)
- "not automatically paid", "not compensated", "no payout" (negations)
- "legal issues regarding the bounties" (about liability, not payment)
- "support the project through GitHub Sponsors", "donate via Open Collective",
  "leave a tip", "add funds to the Open Collective Bounties Project" (donations,
  sponsorship footers or issue-template boilerplate)
- "we have funding to work on them", "payments via PayPal" (costs/support, not a
  claim that contributors are paid)

**`BOUNTY.md`** files are checked for web3 bug bounties and reward tables,
including crypto rewards and USD/EUR/GBP payouts (ACH, wire, SEPA). The alert
includes the `submit:` destination: GitHub Security Advisory, an email address,
or the project's own self-hosted program/page. Findings whose submission goes
through Cantina, Immunefi, Hackenproof, Intigriti or YesWeHack are skipped, as
are bounty files that do not state an acceptable submission route.

Every alert links to the source that actually matched: issues link to the exact
issue URL, and file findings link to the file on its default branch with a
`#L<line>` anchor for the matching sentence.

Each result shows a tier, why it matched, the matching sentence, the submission
route when found (`BOUNTY.md`), and the payout channel:

| Tier | Meaning |
|---|---|
| A | Strong claim: the project says it pays contributors, or a confirmed bounty/payment context has a concrete amount or bounty label tied to the issue |
| B | Named payout platform/context, or a weaker lead such as an unconfirmed/proposed amount or amount near work wording |
| C | A `FUNDING.yml` only. Accepts donations, not proof of payouts |

Payout platforms recognised: GitHub Sponsors, Algora, Opire, Polar, Gitcoin,
Bountysource, Open Collective, IssueHunt. Check any platform's identity or
withdrawal requirements before spending time on a program.

**One entry per repo.** If a repo has 50 matching issues you get one entry saying
"+49 more issues", not 50 lines. At most `MAX_RESULTS` repos (default 12) are
shown per message, and the rest are **held for the next run, not lost**.

**Skipped:** pull requests, assigned issues, crowded threads, repos named like
bounty trackers/brokers/boards/feeds, archived/forked/idle repos, and a short
off-topic blocklist (casino, airdrop, referral, article writing). Edit
`BLOCKLIST` in `scanner/discovery.py`. It is a plain substring match, so remove
a word if it blocks something real.

**What it cannot do:** a repo saying it pays contributors is a claim, not proof. Some hits will
be crypto or token projects, and the scanner cannot tell whether a bounty there is real money.
Ask whether anyone has actually been paid. The wording patterns are fuzzy: they
will miss unusual phrasing and occasionally match a sentence that means
something else. Tell me what slips through and the patterns can be tuned.

**Code search is strict.** GitHub's code search is limited to about 10
requests a minute, only indexes some files, and needs authentication. The scan
waits between queries and checks at most 25 repos per run, so results are
partial. Set `SKIP_FILE_SEARCH=1` to run the issue source only.

## If you already ran an older version

Older versions marked results as seen even when they were never shown, and had
noisier matching. Replace `data/seen.json` with:

```json
{"discovery": {}, "watchlist": {}}
```

(this zip already ships that), commit it, and the next run starts fresh.

## Setup

### 1. Telegram bot
1. Message **@BotFather**, send `/newbot`, save the token.
2. Send any message to your bot.
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy the number at
   `"chat":{"id": ...}`. That is your chat ID.

### 2. GitHub token
Settings, Developer settings, Personal access tokens, **Fine-grained tokens**,
Generate new token. Set **Public repositories (read-only)** and leave every
permission unset. Copy it immediately, it is shown once.

### 3. Repo secrets
Settings, Secrets and variables, Actions, New repository secret:

| Name | Value |
|---|---|
| `GH_SCAN_TOKEN` | your GitHub token |
| `TELEGRAM_BOT_TOKEN` | token from BotFather |
| `TELEGRAM_CHAT_ID` | your chat ID |

The workflow also passes the built-in `GITHUB_TOKEN` as an automatic fallback.
If `GH_SCAN_TOKEN` is missing, expired or revoked (401), the scanner switches to
`GITHUB_TOKEN` and remembers the rejected token for the rest of the run. If
every configured token is rejected, the run exits with an error instead of
silently looking like an empty scan — check the Actions log, then replace
`GH_SCAN_TOKEN`.

**This repo is public. Never put a token in any file.** Secrets live only in
the Actions settings. If one leaks, revoke it (`/revoke` in BotFather, or delete
the GitHub token).

### 4. Workflow permissions
Settings, Actions, General, Workflow permissions: **Read and write**. Without
this the job cannot save `data/seen.json` and you would get repeat alerts.

### 5. Run it
Actions tab, **scan**, **Run workflow**, choose `watchlist`, `discovery` or
`all`. After that it runs on its own.

## About the 10-minute schedule

The cron runs at minutes 3, 13, 23, 33, 43 and 53. **GitHub does not guarantee
scheduled runs on time.** Delays of several minutes are normal, and under load
runs can be skipped or arrive much later, so expect "about every 10 to 30
minutes", not exact 10. Off-minutes help because `:00` is the busiest.

If you need tighter timing, use a free external scheduler (for example
cron-job.org) to call the `workflow_dispatch` API. That needs a token allowed
to trigger workflows.

## Public repo notes

- Actions minutes are free and unlimited for public repos.
- `data/seen.json` is public. It lists which issue keys you have been alerted
  about, nothing more.
- GitHub **disables scheduled workflows after 60 days with no repo activity**.
  State commits usually keep it alive, but after a quiet stretch check the
  Actions tab and re-enable it if needed.
- Leave the optional backup channel off (see below), or your alerts become
  public issues.

## Optional backup channel

Set a repo **variable** (not a secret) `NOTIFY_GH_ISSUE` to `1` and each alert
also opens an issue in this repo. On a public repo those are visible to
everyone, so this is off by default.

## Local testing

```bash
pip install -r requirements.txt
export GH_SCAN_TOKEN=github_pat_...
DRY_RUN=1 MODE=watchlist python scan.py    # prints, sends nothing, records nothing
python tests/test_all.py                   # offline tests with mocked GitHub
```

## Limits

- Search returns at most 1,000 results per query and only what GitHub indexes.
- Discovery finds candidates, not confirmed payers. Many programs also need ID verification that not every contributor can pass.
- It cannot tell whether a bounty is still funded or whether payouts happen.
- Monthly-stipend programs and sponsorships are rarely tagged, so the
  watchlist is how you follow them, not discovery.

## State file

`data/seen.json` holds seen keys with dates. Keys are sorted so commits show
only real additions, and entries older than 60 days are pruned.
