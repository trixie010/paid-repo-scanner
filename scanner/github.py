"""Small GitHub API helpers with auth fallback and rate-limit awareness."""

import os
import time

import requests

BASE_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "paid-repo-scanner",
}
# Kept for backwards compatibility; requests are built dynamically per call so
# env changes (and tests) are picked up without reloading the module.
TOKEN = os.environ.get("GH_SCAN_TOKEN") or os.environ.get("GITHUB_TOKEN")
HEADERS = {**BASE_HEADERS, **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})}

_invalid_tokens = set()


class GitHubAuthError(RuntimeError):
    """Raised when every configured GitHub credential is rejected."""


def _configured_tokens():
    """Return [(env_name, value)] in priority order, de-duplicated."""
    out = []
    for env_name in ("GH_SCAN_TOKEN", "GITHUB_TOKEN"):
        value = os.environ.get(env_name)
        if value and all(value != v for _, v in out):
            out.append((env_name, value))
    return out


def _rate_limit_wait(r):
    remaining = r.headers.get("X-RateLimit-Remaining")
    reset = r.headers.get("X-RateLimit-Reset")
    if remaining == "0" and reset and reset.isdigit():
        return max(1, min(int(reset) - int(time.time()), 90))
    return 60


def get(url, params=None, headers=None):
    """GET parsed JSON, or None on a non-auth failure.

    Tokens are tried in order: GH_SCAN_TOKEN, then GITHUB_TOKEN. A rejected
    token is remembered for the rest of the process and the next one is used.
    If every configured token is rejected, GitHubAuthError is raised instead
    of silently returning None, so a dead credential cannot make the scan look
    like an empty result set.
    """
    configured = _configured_tokens()
    candidates = [(n, v) for n, v in configured if (n, v) not in _invalid_tokens]
    if not candidates:
        if configured:
            raise GitHubAuthError(
                "GitHub API authentication failed: all configured tokens were rejected. "
                "Replace GH_SCAN_TOKEN (or rely on the workflow GITHUB_TOKEN fallback)."
            )
        candidates = [("anonymous", None)]

    last_auth_error = None
    for idx, (name, token) in enumerate(candidates):
        req_headers = {**BASE_HEADERS, **(headers or {})}
        if token:
            req_headers["Authorization"] = f"Bearer {token}"

        for attempt in range(2):
            try:
                r = requests.get(url, headers=req_headers, params=params, timeout=30)
            except requests.RequestException as e:
                print(f"[warn] request failed {url}: {e}")
                if attempt == 0:
                    time.sleep(1)
                    continue
                return None

            if r.status_code == 401:
                if token:
                    _invalid_tokens.add((name, token))
                    more = "trying next credential" if idx + 1 < len(candidates) else "no working credential left"
                    print(f"[warn] 401 Unauthorized on {url} using {name} (token invalid/expired); {more}")
                else:
                    print(f"[warn] 401 Unauthorized on {url} (unauthenticated request)")
                last_auth_error = f"401 on {url}"
                break  # try next token, if any

            if r.status_code in (403, 429):
                remaining = r.headers.get("X-RateLimit-Remaining")
                if r.status_code == 429 or remaining == "0":
                    wait = _rate_limit_wait(r)
                    print(f"[warn] rate limited on {url}, waiting {wait}s")
                    if attempt == 0:
                        time.sleep(wait)
                        continue
                    return None
                print(f"[error] {r.status_code} on {url}: {r.text[:160]}")
                return None

            if r.status_code >= 500:
                print(f"[warn] {r.status_code} on {url}")
                if attempt == 0:
                    time.sleep(2)
                    continue
                return None

            if r.status_code != 200:
                print(f"[warn] {r.status_code} on {url}")
                return None

            try:
                return r.json()
            except ValueError:
                print(f"[warn] invalid JSON response from {url}")
                return None

    if last_auth_error:
        raise GitHubAuthError(
            f"GitHub API authentication failed ({last_auth_error}): "
            "all configured tokens were rejected. Replace GH_SCAN_TOKEN or provide GITHUB_TOKEN."
        )
    return None
