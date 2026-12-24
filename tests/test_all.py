import json, os, sys, tempfile
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
os.environ.update(TELEGRAM_BOT_TOKEN="x", TELEGRAM_CHAT_ID="1", GH_SCAN_TOKEN="x",
                  WATCHLIST_PATH=os.path.join(TMP, "w.json"), STATE_PATH=os.path.join(TMP, "seen.json"))
json.dump({"repos": ["o/r"], "orgs": [], "lookback_days": 2, "max_comments": 25,
           "skip_labels": ["wontfix"], "hide_states": ["assigned", "has-pr"]},
          open(os.environ["WATCHLIST_PATH"], "w"))

from scanner import discovery, notify, state as state_mod, watchlist, github
import scan

now = datetime.now(timezone.utc)
iso = lambda d: (now - timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
passed = []
def ok(name): passed.append(name); print("  ok:", name)

# ------------------------------------------------------------------ state
p = os.path.join(TMP, "s.json")
s = state_mod.State(p)
s.mark("watchlist", "b/x#2"); s.mark("watchlist", "a/x#1"); s.data["discovery"]["old"] = "2020-01-01"
s.save()
raw = open(p).read()
d = json.loads(raw)
assert "old" not in d["discovery"], "old entries must be pruned"
assert raw.index("a/x#1") < raw.index("b/x#2"), "keys must be sorted for clean diffs"
assert State_ok if (State_ok := state_mod.State(p).seen("watchlist", "a/x#1")) else False
ok("state: sorted keys, pruning, reload")

open(p, "w").write("{not json")
assert state_mod.State(p).data == {"watchlist": {}, "discovery": {}}
ok("state: corrupt file starts empty instead of crashing")

# -------------------------------------------------------------- watchlist
def issue(n, title, days=0.5, **kw):
    d = dict(number=n, title=title, html_url=f"https://github.com/o/r/issues/{n}",
             created_at=iso(days), labels=[], assignees=[], comments=0); d.update(kw); return d
ISSUES = [issue(1, "Untouched"), issue(2, "Assigned", assignees=[{"login": "b"}]),
          issue(3, "Has PR"), issue(4, "Claimed", comments=1), issue(5, "Crowded", comments=40),
          issue(6, "PR row", pull_request={"url": "x"}), issue(7, "Old", days=30),
          issue(8, "Has <script>", labels=[{"name": "bug"}]),
          issue(9, "Wontfix", labels=[{"name": "wontfix"}])]
def fake_get(url, params=None, headers=None):
    if url.endswith("/repos/o/r/issues"): return ISSUES
    if url.endswith("/issues/3/timeline"):
        return [{"event": "cross-referenced", "source": {"issue": {"number": 9, "state": "open", "pull_request": {}}}},
                {"event": "cross-referenced", "source": {"issue": {"number": 8, "state": "closed", "pull_request": {}}}}]
    if "/timeline" in url: return []
    if url.endswith("/issues/4/comments"): return [{"body": "Yes I'm working on it", "user": {"login": "z"}}]
    if "/orgs/big/repos" in url:
        return [{"full_name": "big/a", "archived": False, "fork": False},
                {"full_name": "big/old", "archived": True, "fork": False},
                {"full_name": "big/fork", "archived": False, "fork": True}]
    return []
github.get = fake_get
watchlist.time.sleep = lambda s: None

st = state_mod.State(os.path.join(TMP, "w_state.json"))
alerts, keys = watchlist.collect(st)
assert {a["number"] for a in alerts} == {1, 4, 8}, {a["number"] for a in alerts}
assert {a["state"] for a in alerts} == {"open", "claimed"}
ok("watchlist: hides assigned / has-PR / crowded / PR rows / old / skip-label")
assert not st.seen("watchlist", "o/r#1"), "shown items must NOT be recorded before sending"
assert st.seen("watchlist", "o/r#2") and st.seen("watchlist", "o/r#5"), "hidden items are recorded"
ok("watchlist: shown items not recorded until send succeeds")
msg = watchlist.format_message(alerts)
assert "&lt;script&gt;" in msg and "<script>" not in msg
assert msg.index("o/r#1") < msg.index("o/r#4")
ok("watchlist: HTML escaped, open listed before claimed")

cfg = {"repos": ["o/r", "o/r"], "orgs": ["big"], "org_repo_limit": 30}
assert watchlist.expand_repos(cfg) == ["o/r", "big/a"], watchlist.expand_repos(cfg)
ok("watchlist: org expansion skips archived/forks and dedupes")

# --------------------------------------------------------------- signals
from scanner import signals
POS = [
  "Contributors whose pull requests are merged are paid automatically via GitHub Sponsors.",
  "We reward every merged PR with a monthly payout.",
  "Merged pull requests earn a share of our sponsorship pool.",
  "Bug fixes are compensated based on complexity.",
  "We pay contributors for accepted fixes.",
  "We offer monetary rewards for accepted patches.",
  "Contributors are remunerated for significant merged work.",
  "Payments are made to contributors through GitHub Sponsors.",
  "Every merged PR is eligible for payment from our monthly budget.",
]
NEG = [
  "Buy me a coffee if you like this project.",
  "Please donate to support the project. Become a sponsor today!",
  "This project is licensed under MIT.",
  "Sponsor me on GitHub to support my work.",
  "Fixes issue #123 by earning the trust of the cache layer.",
  "The bug was funded by an upstream change in the parser.",
  "See the issues tab for bugs. Sponsored by Acme Corp.",
  "Users earn points in the game by completing levels.",
  "Contribute to this project by sending a pull request; rewards.md is generated.",
  "All contributions are welcome and appreciated.",
]
for t in POS:
    r = signals.classify_text(t)
    assert r and r["tier"] == "A", f"should be tier A: {t}"
for t in NEG:
    r = signals.classify_text(t)
    assert not (r and r["tier"] == "A"), f"should NOT be tier A: {t}"
ok(f"signals: {len(POS)} payment phrasings -> A, {len(NEG)} non-payment phrasings -> not A")

r = signals.classify_text("Earn $50 for each fixed issue.")
assert r["tier"] == "B", "dollar-only README text must be weaker than an explicit claim"
ok("signals: dollar-only README text is tier B, not A")

r = signals.classify_text("Payments go through https://github.com/sponsors/acme for merged work")
assert ("GitHub Sponsors", False) in r["platforms"]
r = signals.classify_text("Join the Stellar Wave on drips.network")
assert ("Drips", True) in r["platforms"]
assert "KYC" in signals.channel_line(r["platforms"]) and "channel: unknown" == signals.channel_line([])
ok("signals: platforms detected, KYC flagged for Drips, unknown channel handled")

assert signals.classify_funding_file("github: [alice]\n")["tier"] == "C"
assert signals.classify_funding_file("") is None
ok("signals: FUNDING.yml is tier C only")

def mk_issue(labels=(), title="t", body=""):
    return {"title": title, "body": body, "labels": [{"name": l} for l in labels]}
assert signals.classify_issue(mk_issue(["200 points", "Stellar Wave"]))["tier"] == "A"
assert signals.classify_issue(mk_issue(["bounty"]))["tier"] == "A"
assert signals.classify_issue(mk_issue(["paid"], "Button field")) is None, "bare 'paid' label is a product tier"
assert signals.classify_issue(mk_issue(["reward"], "It pays coins")) is None, "bare 'reward' label is in-game"
assert signals.classify_issue(mk_issue(["paid"], body="Reward: $150"))["tier"] == "A"
assert signals.classify_issue(mk_issue(body="Reward: $150"))["tier"] == "A"
assert signals.classify_issue(mk_issue(body="see https://algora.io/x"))["tier"] == "B"
assert signals.classify_issue(mk_issue(labels=["bug"], body="it crashes")) is None
ok("signals: issue labels/points/amount -> A, platform link -> B, plain bug -> none")

# ---- regression: real false positives seen in a live Telegram alert
REAL_FP = [
  "If you are contributing as part of paid work, a written agreement from your employer may be needed.",
  "Anything that makes your paid work easier, please contribute to the project.",
  "If you are being paid to make a contribution on behalf of your employer, please say so.",
  "Bug reports from paying customers are prioritised.",
  "Pay attention to your issues and follow up on them.",
  "Please don't contribute if you are not using the product and are just here for bounties, thank you.",
  "A merged documentation PR is not automatically paid adoption.",
  "You are responsible for any legal issues regarding the bounties.",
]
for t in REAL_FP:
    r = signals.classify_text(t)
    assert not (r and r["tier"] == "A"), f"REGRESSION, live false positive: {t}"
ok(f"regression: {len(REAL_FP)} live false positives stay rejected")

MORE_TP = [
  "Merged pull requests earn a share of our sponsorship pool.",
  "Bug fixes are compensated based on complexity.",
  "Payments are made to contributors through GitHub Sponsors.",
  "We run a bounty program for security fixes.",
  "Bounties are paid via Algora when the pull request is merged.",
  "We offer cash rewards for accepted bug fixes.",
]
for t in MORE_TP:
    r = signals.classify_text(t)
    assert r and r["tier"] == "A", f"true positive lost: {t}"
ok(f"regression: {len(MORE_TP)} real payment claims still detected")

snip = signals.classify_text("We pay contributors for every accepted fix that lands in the main branch of the repository.")["snippet"]
assert not snip.startswith(("f you", "akes")) and (snip.endswith("...") or snip.endswith("repository."))
long = signals.snippet("word " * 100, width=50)
assert long.endswith("...") and not long[:-3].endswith("wor"), "snippets must cut on word boundaries"
ok("regression: snippets cut on word boundaries")

# ------------------------------------------------------------- discovery
def disc(n, title, repo="acme/app", body="", labels=(), comments=0, **kw):
    d = dict(html_url=f"https://github.com/{repo}/issues/{n}", title=title, body=body,
             repository_url=f"https://api.github.com/repos/{repo}", comments=comments,
             labels=[{"name": l} for l in labels], assignees=[], created_at=iso(0.2)); d.update(kw); return d
ISS = {
  "points":   disc(1, "Fix parser", labels=["200 points", "Stellar Wave"]),
  "money":    disc(2, "Fix crash", body="Reward: $150 on merge"),
  "platform": disc(3, "Add cache", body="Funded via https://algora.io/acme"),
  "plain":    disc(4, "Typo in docs"),
  "pr":       disc(5, "x", labels=["bounty"], pull_request={}),
  "assigned": disc(6, "x", labels=["bounty"], assignees=[{"login": "a"}]),
  "crowded":  disc(7, "x", labels=["bounty"], comments=30),
  "meta":     disc(8, "x", repo="me/bounty-watch", labels=["bounty"]),
  "casino":   disc(9, "casino airdrop $500", labels=["bounty"]),
  "coins":    disc(10, "pays coins in game", labels=["reward"]),
  "product":  disc(11, "Button field", labels=["paid"]),
}
def fake_search(url, params=None, headers=None):
    if url.endswith("/search/issues"): return {"items": list(ISS.values())}
    return {"items": []}
github.get = fake_search
discovery.time.sleep = lambda s: None
os.environ["SKIP_FILE_SEARCH"] = "1"
st2 = state_mod.State(os.path.join(TMP, "d_state.json"))
items = discovery.collect(st2)
got = {i["url"].rsplit("/", 1)[1]: i["tier"] for i in items}
assert got == {"1": "A", "2": "A", "3": "B"}, got
ok("discovery: labels/points/amount kept, plain/PR/assigned/crowded/meta/blocklisted dropped")
assert items[-1]["tier"] == "B", "tier A must be listed before B"
ok("discovery: strongest tier listed first")

st2.mark("discovery", ISS["points"]["html_url"])
assert "1" not in {i["url"].rsplit("/", 1)[1] for i in discovery.collect(st2)}
ok("discovery: seen issues are not repeated, dedupe is by issue URL")

entries, shown_keys, hidden = discovery.group(items)
msg = discovery.format_message(entries, hidden)
assert "why:" in msg and "channel:" in msg and "Hints, not proof" in msg
assert "KYC" in msg, "Drips/Stellar Wave issue should carry the KYC note"
ok("discovery: alert shows reason, payout channel and KYC note")


# ---- grouping: one repo cannot flood the alert, and unseen overflow is kept
many = [dict(key=f"https://github.com/flood/repo/issues/{n}", kind="issue", tier="A", repo="flood/repo",
             url=f"https://github.com/flood/repo/issues/{n}", title=f"Task {n}", comments=0,
             created_at=iso(1), reason="label: bounty", snippet="", platforms=[]) for n in range(50)]
others = [dict(key=f"https://github.com/r{n}/x/issues/1", kind="issue", tier="B", repo=f"r{n}/x",
               url=f"https://github.com/r{n}/x/issues/1", title="t", comments=0, created_at=iso(1),
               reason="names payout platform: Algora", snippet="", platforms=[]) for n in range(20)]
entries, shown_keys, hidden = discovery.group(many + others)
assert len(entries) == discovery.MAX_RESULTS, len(entries)
flood = next(e for e in entries if e["repo"] == "flood/repo")
assert flood["count"] == 50 and len(flood["keys"]) == 50
msg = discovery.format_message(entries, hidden)
assert "+49 more issues in this repo" in msg
assert msg.count(">flood/repo</a>") == 1, "one link entry per repo, not one per issue"
ok("grouping: 50 issues from one repo collapse into a single entry")
overflow_keys = {o["key"] for o in others[discovery.MAX_RESULTS - 1:]}
assert hidden == 21 - discovery.MAX_RESULTS and not (overflow_keys & set(shown_keys))
ok("grouping: repos beyond the message cap are NOT marked shown, so they arrive next run")

# ---- file source
import base64
README = "Contributors whose pull requests are merged are paid automatically via GitHub Sponsors."
def fake_files(url, params=None, headers=None):
    if url.endswith("/search/code"):
        return {"items": [{"repository": {"full_name": "new/proj"}, "path": "CONTRIBUTING.md"},
                          {"repository": {"full_name": "old/dead"}, "path": "README.md"},
                          {"repository": {"full_name": "me/bounty-farm"}, "path": "README.md"},
                          {"repository": {"full_name": "tiny/none"}, "path": "README.md"}]}
    if url.endswith("/repos/new/proj"):
        return dict(archived=False, fork=False, stargazers_count=12, html_url="https://github.com/new/proj",
                    pushed_at=iso(1), created_at=iso(20), description="A project")
    if url.endswith("/repos/old/dead"):
        return dict(archived=False, fork=False, stargazers_count=90, html_url="x", pushed_at=iso(400),
                    created_at=iso(800), description="")
    if url.endswith("/repos/tiny/none"):
        return dict(archived=False, fork=False, stargazers_count=50, html_url="https://github.com/tiny/none",
                    pushed_at=iso(1), created_at=iso(200), description="")
    if url.endswith("/contents/CONTRIBUTING.md"):
        return {"content": base64.b64encode(README.encode()).decode()}
    if url.endswith("/contents/README.md"):
        return {"content": base64.b64encode(b"Just a normal readme about building software.").decode()}
    return None
github.get = fake_files
st3 = state_mod.State(os.path.join(TMP, "f_state.json"))
files = discovery.file_candidates(st3)
assert [f["repo"] for f in files] == ["new/proj"], [f["repo"] for f in files]
f = files[0]
assert f["tier"] == "A" and ("GitHub Sponsors", False) in f["platforms"] and f["age_days"] == 20
ok("discovery: file search keeps a real claim, drops idle/meta/no-claim repos")
m = discovery.format_message(discovery.group(files)[0])
assert "🆕" in m and "GitHub Sponsors" in m and "CONTRIBUTING.md" in m
ok("discovery: new repos are flagged 🆕 and show the source file")

# ---------------------------------------------------------------- notify
parts = notify.split_message("\n\n".join(["x" * 900] * 10))
assert all(len(p) <= notify.TG_LIMIT for p in parts) and len(parts) > 1
ok("notify: long messages split under Telegram's limit")

# -------------------------------------------- end to end: retry on failure
def run_with(delivered):
    github.get = fake_get
    st = state_mod.State(os.path.join(TMP, f"e2e_{delivered}.json"))
    sent = []
    notify.notify = lambda text, title="": (sent.append(text), delivered)[1]
    scan.notify = notify
    scan.run_watchlist(st)
    return st, sent
st_ok, sent = run_with(True)
assert len(sent) == 1 and st_ok.seen("watchlist", "o/r#1")
ok("e2e: successful send records shown issues as seen")
st_bad, sent = run_with(False)
assert len(sent) == 1 and not st_bad.seen("watchlist", "o/r#1"), "failed send must not mark seen"
ok("e2e: FAILED send leaves issues unseen so the next run retries")

# ------------------------------------------------------- github auth fallback
import contextlib
import importlib
import io

# Earlier test groups monkeypatched github.get with fake data; reload restores
# the real implementation before exercising the auth logic directly.
github = importlib.reload(github)

_orig_req_get = github.requests.get
_orig_sleep = github.time.sleep
_saved_tokens = {k: os.environ.get(k) for k in ("GH_SCAN_TOKEN", "GITHUB_TOKEN")}

class _Resp:
    def __init__(self, code, data=None):
        self.status_code = code
        self.headers = {}
        self.text = ""
        self._data = data
    def json(self):
        return self._data

try:
    github.time.sleep = lambda s: None
    github._invalid_tokens.clear()
    os.environ["GH_SCAN_TOKEN"] = "bad-token"
    os.environ["GITHUB_TOKEN"] = "good-token"
    seen_auth = []
    def _fake_fallback(url, headers=None, params=None, timeout=None):
        seen_auth.append(headers.get("Authorization"))
        if headers.get("Authorization") == "Bearer bad-token":
            return _Resp(401)
        return _Resp(200, {"ok": True})
    github.requests.get = _fake_fallback
    assert github.get("https://api.github.com/x") == {"ok": True}
    assert seen_auth == ["Bearer bad-token", "Bearer good-token"], seen_auth
    ok("github: 401 on GH_SCAN_TOKEN falls back to GITHUB_TOKEN")

    seen_auth.clear()
    assert github.get("https://api.github.com/x") == {"ok": True}
    assert seen_auth == ["Bearer good-token"], "rejected token must be remembered"
    ok("github: rejected token is remembered for the rest of the process")

    os.environ["GITHUB_TOKEN"] = "also-bad"
    github._invalid_tokens.clear()
    seen_auth.clear()
    def _fake_all_401(url, headers=None, params=None, timeout=None):
        seen_auth.append(headers.get("Authorization"))
        return _Resp(401)
    github.requests.get = _fake_all_401
    try:
        github.get("https://api.github.com/x")
        raise AssertionError("expected GitHubAuthError")
    except github.GitHubAuthError:
        pass
    assert seen_auth == ["Bearer bad-token", "Bearer also-bad"], seen_auth
    ok("github: all rejected tokens raise GitHubAuthError (not silent None)")

    seen_auth.clear()
    try:
        github.get("https://api.github.com/x")
        raise AssertionError("expected GitHubAuthError on later call")
    except github.GitHubAuthError:
        pass
    assert seen_auth == [], "should raise before making network calls"
    ok("github: no working credential raises immediately without network calls")
finally:
    github.requests.get = _orig_req_get
    github.time.sleep = _orig_sleep
    github._invalid_tokens.clear()
    for _k, _v in _saved_tokens.items():
        if _v is None:
            os.environ.pop(_k, None)
        else:
            os.environ[_k] = _v

# ---------------------------------------------------- fatal auth exits the run
_orig_github_get = github.get
_orig_state_path = scan.STATE_PATH
try:
    def _auth_boom(*a, **k):
        raise github.GitHubAuthError("all tokens rejected")
    github.get = _auth_boom
    scan.STATE_PATH = os.path.join(TMP, "fatal_auth_state.json")
    _buf = io.StringIO()
    _code = None
    with contextlib.redirect_stdout(_buf):
        try:
            scan.main()
        except SystemExit as e:
            _code = e.code
    assert _code == 1, f"expected exit code 1, got {_code}"
    assert "[fatal]" in _buf.getvalue(), _buf.getvalue()
    ok("scan: GitHubAuthError is fatal (exit 1) instead of looking like an empty scan")
finally:
    github.get = _orig_github_get
    scan.STATE_PATH = _orig_state_path

print(f"\nALL {len(passed)} CHECK GROUPS PASSED")
