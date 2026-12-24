"""Signal detection: how strongly does some text suggest contributors get paid?

Tiers, strongest first:
  A  a direct claim, or money/points attached to an issue
  B  a named payout platform, or sponsor wording next to contributor wording
  C  a funding file only (donations, not payouts)

Everything here is pattern matching, so it is a hint and never proof. Each match
returns the snippet (and, for files, the 1-based line number) that triggered it
so the alert can show and link to the source text.
"""

import re

# ---------------------------------------------------------------- platforms
# name -> (regex, needs_kyc). KYC flag is only set where I have seen it stated.
PLATFORMS = {
    "GitHub Sponsors": (re.compile(r"github\.com/sponsors|github sponsors", re.I), False),
    "Drips": (re.compile(r"drips\.network|drips wave|\bdrips-wave\b|stellar wave", re.I), True),
    "Algora": (re.compile(r"algora\.io|\balgora\b", re.I), False),
    "Opire": (re.compile(r"opire\.dev|\bopire\b", re.I), False),
    "Polar": (re.compile(r"polar\.sh", re.I), False),
    "Gitcoin": (re.compile(r"gitcoin", re.I), False),
    "Bountysource": (re.compile(r"bountysource", re.I), False),
    "Open Collective": (re.compile(r"opencollective\.com|\bopen\s+collective\b", re.I), False),
    "IssueHunt": (re.compile(r"issuehunt", re.I), False),
}

# These platforms are specifically for attaching money to issues/work. A bare
# link to one of them is a reasonable lead; sponsorship/donation platforms
# (GitHub Sponsors, Open Collective, Gitcoin, Polar) need explicit payment-for-
# work wording, otherwise every "donate/support us" page becomes a false hit.
WORK_PLATFORMS = {"Drips", "Algora", "Opire", "Bountysource", "IssueHunt"}

# ------------------------------------------------------------ text patterns
# Words that mean "someone did work on the project"
CONTRIB = (
    r"(?:merged?|contribut\w*|pull requests?|\bPRs?\b|patch(?:es)?|fix(?:es|ed)?|"
    r"issues?|bugs?|commits?)"
)

CONTRIB_WORK = (
    r"(?:contribut\w*|pull\s+requests?|\bPRs?\b|patch(?:es)?|fix(?:es|ed)?|"
    r"bugs?|issues?|tasks?|work|documentation|docs|features?|code)"
)

# Wording that describes payment for work. A bare amount or platform mention is
# not enough on its own: "the run cost 3 dollars" and "donate via GitHub
# Sponsors" must not look like a bounty.
PAY_CONTEXT = re.compile(
    r"\b(?:bount(?:y|ies)|rewards?|rewarded|paid|pay|pays|payouts?|payments?|"
    r"compensat\w*|remunerat\w*|stipends?|grants?|prizes?|awards?|earn(?:s|ed|ing)?|"
    r"per\s+(?:fix|bug|issue|task|pr|pull\s+request))\b",
    re.I,
)
WORK_CONTEXT = re.compile(
    r"\b(?:contribut\w*|pull\s+requests?|\bPRs?\b|issues?|tasks?|patches?|bugs?|"
    r"fix(?:es)?|merge[ds]?|bount(?:y|ies)|code)\b",
    re.I,
)
# Stricter payment context for a dollar amount in an ISSUE. "award", "grant",
# "prize" and "earn" are common in unrelated news text, so they do not raise
# an issue amount to tier A on their own.
ISSUE_PAY_CONTEXT = re.compile(
    r"\b(?:bount(?:y|ies)|rewards?|rewarded|paid|pay|pays|payouts?|payments?|"
    r"compensat\w*|remunerat\w*|stipends?|"
    r"per\s+(?:fix|bug|issue|task|pr|pull\s+request))\b",
    re.I,
)
ISSUE_TITLE_PAY = re.compile(
    r"\b(?:bount(?:y|ies)|rewards?|paid\s+(?:issue|task|work|fix|bug)|payouts?|"
    r"compensat\w*|remunerat\w*|stipends?)\b",
    re.I,
)
# A work-linked amount without a payment word ("Fix bug for $50") is only a
# weak lead. Require the work word and amount to be joined by for/per/each,
# not merely appear in the same sentence.
MONEY_WORK_LINK = re.compile(
    r"(?:\b(?:fix(?:es|ed)?|bug(?:s)?|issue(?:s)?|tasks?|patches?|\bPRs?\b|pull\s+requests?)\b"
    r"\s+(?:for|per)\s+\$?\d|"
    r"\$\s?\d[\d,]*\s+(?:for|per|each)\s+(?:\w+\s+){0,2}?"
    r"(?:fix(?:es|ed)?|bug(?:s)?|issue(?:s)?|tasks?|patches?|\bPRs?\b|pull\s+requests?)\b)",
    re.I,
)

# The PROJECT must be the payer. These patterns describe the project paying
# contributors, and they are checked one SENTENCE at a time.
PROJECT_PAYS = [
    # "we pay contributors", "we compensate accepted fixes"
    re.compile(
        r"\bwe\s+(?:(?:will|also|do|currently|actively|regularly|happily)\s+)*"
        r"(?:pay|compensate|remunerate|reimburse)\b[^.\n]{0,80}?\b" + CONTRIB_WORK + r"\b",
        re.I,
    ),
    # "we reward every merged PR with a monthly payout"
    re.compile(
        r"\bwe\s+(?:(?:will|also|do|currently|regularly)\s+)*"
        r"(?:reward|award)\b[^.\n]{0,80}?\b"
        r"(?:contribut\w*|pull\s+requests?|\bPRs?\b|patches?|fix(?:es)?|bugs?|issues?|tasks?|work|"
        r"bount(?:y|ies)|money|cash|payments?|payouts?|stipends?)\b",
        re.I,
    ),
    # "we offer cash rewards", "we run a bounty program", "we fund open-source work"
    re.compile(
        r"\b(?:we|this project|the project|our team|maintainers?)\s+"
        r"(?:(?:will|also|do|currently)\s+)*"
        r"(?:offer|offers|provide|provides|give|gives|have|has|run|runs|operate|operates|host|hosts|maintain|maintains|fund|funds)\b"
        r"[^.\n]{0,60}?\b(?:(?:cash|monetary|financial|paid)\s+(?:bount(?:y|ies)|rewards?|payouts?|compensation|stipends?|work|tasks?)"
        r"|(?:bount(?:y|ies)|rewards?|payouts?|stipends?|grants?|payments?|compensation)"
        r"|to\s+(?:pay|reward|compensate|remunerate)\b"
        r"|(?:open[- ]source\s+work|contributions?)\b)",
        re.I,
    ),
    # "contributors are/get paid|rewarded|compensated", "merged PRs are eligible for payment"
    re.compile(
        r"\b(?:contributors?|contributions?|merged (?:pull requests?|PRs?)|"
        r"pull requests?|\bPRs?\b|maintainers?)\s+(?:\w+\s+){0,3}?"
        r"(?:are|is|get|gets|will be|can be|may be|receive[sd]?)\s+"
        r"(?:\w+\s+){0,2}?(?:paid|rewarded|compensated|remunerated|eligible for (?:payment|compensation|a reward|rewards?))\b",
        re.I,
    ),
    # "paid contributors", "paid bounties", "our bounty program/board"
    re.compile(
        r"\bpaid\s+(?:contributors?|bount(?:y|ies)|bounty\s+(?:program|programme|board))\b"
        r"|\bbount(?:y|ies)\s+(?:are|is|will be|get|gets|may be)\s+"
        r"(?:paid|awarded|available|offered|posted)\b"
        r"|\bour\s+(?:bug\s+)?bounty\s+(?:program|programme|board|pool)\b"
        r"|\b(?:this|the)\s+(?:project|repo|repository|team|maintainers?)\s+"
        r"(?:runs?|offers?|has|maintains?|operates?|hosts?)\b[^.\n]{0,40}?\bbount(?:y|ies)\b",
        re.I,
    ),
    # "bounties/rewards/payouts are paid via/through GitHub Sponsors|Algora|..."
    # Bare "payments via PayPal" is not a claim that the project pays for work.
    re.compile(
        r"\b(?:bount(?:y|ies)|rewards?|payouts?)\s+"
        r"(?:(?:are|is|will be)\s+)?(?:(?:paid|made|sent|issued|given|go|goes)\s+)?"
        r"(?:via|through|using|from|by)\s+(?:github sponsors|opencollective|open collective|"
        r"algora|opire|polar|drips|gitcoin|paypal|stripe|usdc|crypto)\b",
        re.I,
    ),
    # "merged PRs earn a share of the pool", "contributors earn money"
    re.compile(
        r"\b(?:contributors?|contributions?|merged (?:pull requests?|PRs?)|pull requests?|\bPRs?\b)\s+"
        r"(?:\w+\s+){0,2}?earns?\s+(?:a\s+)?(?:share|money|cash|payment|rewards?)\b",
        re.I,
    ),
    # "bug fixes / patches / docs are compensated|paid|rewarded"
    re.compile(
        r"\b(?:bug\s*fix(?:es)?|fix(?:es)?|patch(?:es)?|features?|documentation|docs)\s+"
        r"(?:\w+\s+){0,2}?(?:are|is|get|will be)\s+(?:\w+\s+){0,2}?"
        r"(?:paid|rewarded|compensated|remunerated)\b",
        re.I,
    ),
    # "payments/payouts are made to contributors"
    re.compile(
        r"\b(?:payments?|payouts?|rewards?)\s+(?:are\s+|is\s+|will be\s+)?(?:made|sent|issued|given)\s+to\s+"
        r"(?:contributors?|authors?|developers?|maintainers?)\b",
        re.I,
    ),
    # "monetary rewards", "cash rewards", "monthly payout"
    re.compile(
        r"\b(?:monetary|cash|financial)\s+(?:rewards?|compensation|payouts?|incentives?)\b"
        r"|\b(?:monthly|weekly)\s+payouts?\b|\bpaid\s+(?:automatically|monthly|weekly|on\s+merge)\b",
        re.I,
    ),
]

# Sentences where a payment word appears but the project is NOT paying.
FALSE_POSITIVE = re.compile(
    r"(paid work|paid to (?:make|contribute|work)|being paid|are paid to|if you(?:'re| are) paid|"
    r"on behalf of|your employer|employer|your company|paying customers?|customers? (?:who )?pay|"
    r"pay(?:ing)? attention|pay it forward|pay respect|pay (?:close|special|particular) |"
    r"\b(?:unpaid|non[- ]?paid|non[- ]?paying)\b|"
    r"paid (?:plan|tier|version|feature|subscription|license)|"
    r"\b(?:not|never|no longer)\b[^.\n]{0,50}\b(?:paid|pay|payment|payouts?|bount\w*|reward\w*|compensat\w*|remunerat\w*|stipend\w*|eligible)\b|"
    r"\bno\s+(?:payment|pay|payouts?|bount\w*|reward\w*|compensat\w*|remunerat\w*|stipend\w*)\b|"
    r"\b(?:don'?t|doesn'?t|won'?t|can'?t|cannot|isn'?t|aren'?t)\b[^.\n]{0,60}\b(?:pay|paid|payment|payout|bount\w*|reward\w*|compensat\w*|remunerat\w*)\b|"
    r"\bwithout\s+(?:payment|pay|compensation)\b|"
    r"legal (?:issues|liabilit|responsib)|not (?:automatically|guaranteed)|"
    r"paid adoption|\brewards?\.md\b|\bpaid contribution schemes?\b(?!\s*[\w]+\s+are)|"
    r"\b(?:reward|pay|compensat)\w*\b[^.\n]{0,60}\bwith\s+(?:points?|credits?|badges?|xp|levels?)\b|"
    r"\b(?:bount\w*|rewards?|compensat\w*|payouts?)\b[^.\n]{0,60}\b(?:is|are)\s+(?:not|never)\b|"
    r"\b(?:paid|compensated|remunerated|rewarded|funded)\b[^.\n]{0,30}\b"
    r"(?:by|through|via|from)\s+(?:a\s+|an\s+|the\s+|our\s+|their\s+)?"
    r"(?:employer|client|customer|user|reporter|donor|third[- ]part(?:y|ies)|external(?:\s+\w+)?)\b)",
    re.I,
)

# "Earn $50", "$200 per merged PR": a dollar amount near contribution words
MONEY_NEAR = re.compile(
    rf"(?:{CONTRIB}[^.\n]{{0,60}}?\$\s?\d|\$\s?\d[\d,]*[^.\n]{{0,60}}?{CONTRIB}"
    rf"|earn(?:s|ed)?\s+\$\s?\d)",
    re.I,
)

# Sentences that clearly ask for donations rather than pay contributors
DONATION_ONLY = re.compile(
    r"(support (?:this|the|our) (?:project|work|maintainers?)|support (?:us|me)\b|"
    r"buy me a coffee|ko-fi|donat\w*|"
    r"become a (?:sponsor|backer)|sponsor (?:me|us|this)|"
    r"welcome sponsorships?|leave a tip|voluntary support|cover the cost|add (?:some )?funds|"
    r"sponsorships?\s+(?:through|via)\s+(?:github sponsors|open collective)|"
    r"support (?:the )?maintainers?\s+(?:through|via))",
    re.I,
)

# A dollar amount in an issue is only interesting when it is attached to work.
# These shapes are costs/news/pricing, not payouts.
AMOUNT_FALSE = re.compile(
    r"\b(?:settlements?|settles?|fines?|penalt(?:y|ies)|lawsuits?|litigation|costs?|pricing|price[sd]?|"
    r"fees?|bills?|invoices?|discounts?|coupons?|"
    r"contracts?\s+(?:award|worth|valued|win|wins|won)|"
    r"subscriptions?|licen[cs]es?|salar(?:y|ies)|wages?|tuition|rent|mortgages?|valuations?|"
    r"invest(?:ment|ments|or|ors|ed|ing)\b|"
    r"funding\s+(?:rounds?|packages?|bills?|announcements?)|rais(?:e|es|ed|ing)|acqui(?:re|res|red|sition)|"
    r"donat\w*|tips?|sponsorships?|revenue|sales|profits?|dividends?|"
    r"interest\s+(?:rates?|payments?|charges?)|"
    r"valued\s+at|profit[- ]sharing|"
    r"(?:payout|payment|reward|bounty)\s+(?:floors?|tiers?|rates?|schedules?|thresholds?|caps?|limits?))\b",
    re.I,
)

# "N points" style labels, and program labels
POINTS_LABEL = re.compile(r"\b\d+\s*[- ]?points?\b", re.I)
# Only labels that unambiguously mean "money is attached". Bare "paid" and
# "reward" are deliberately excluded: they mean paid-plan features and in-game
# rewards in many repos.
STRONG_LABEL = re.compile(r"bount(?:y|ies)|drips-?wave|stellar wave|💎|💰|\bfunded\b|\bcash\b", re.I)
WEAK_LABEL = re.compile(r"^(?:paid|reward|rewards?)$", re.I)
MONEY = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s?(?:usd|usdc|dollars)\b", re.I)


def detect_platforms(text):
    """Return [(name, needs_kyc)] for every payout platform named in text."""
    return [(name, kyc) for name, (rx, kyc) in PLATFORMS.items() if rx.search(text or "")]


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\s*[*\u2022]\s+|\s*#+\s+")


def _clean_lines(text):
    """Strip code blocks/inline code/markdown links while preserving line numbers."""
    out = []
    in_code = False
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            out.append("")
            continue
        if in_code:
            out.append("")
            continue
        cleaned = re.sub(r"`[^`]*`", " ", line)
        cleaned = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cleaned)
        cleaned = re.sub(r"\[([^\]]*)\]\[[^\]]*\]", r"\1", cleaned)
        cleaned = re.sub(r"<[^>]+>", " ", cleaned)
        out.append(cleaned)
    return out


def iter_sentences(text, min_len=15, max_len=400):
    """Yield (sentence, 1-based line number), split on line and sentence bounds."""
    clean_lines = _clean_lines(text)
    for line_no, line in enumerate(clean_lines, start=1):
        # Keep a raw line only for its number; platform detection uses raw_lines.
        for part in _SENT_SPLIT.split(line):
            part = " ".join(part.split())
            if min_len <= len(part) <= max_len:
                yield part, line_no


def sentences(text):
    """Split markdown-ish text into clean sentences (no links, no code)."""
    return [sent for sent, _line in iter_sentences(text)]


def snippet(text, match=None, width=200):
    """Return readable text cut on word boundaries."""
    t = " ".join((text or "").split())
    if len(t) <= width:
        return t
    cut = t[:width].rsplit(" ", 1)[0]
    return cut + "..."


def _split_line_sentences(line):
    return [" ".join(p.split()) for p in _SENT_SPLIT.split(line or "") if p.strip()]


def _platform_evidence(text, platforms):
    """Find a non-donation line with real payment/work context for a platform."""
    if not platforms:
        return None
    names = {n for n, _ in platforms}
    raw_lines = (text or "").splitlines()
    clean_lines = _clean_lines(text)
    for idx, raw_line in enumerate(raw_lines):
        if not any(PLATFORMS[n][0].search(raw_line) for n in names):
            continue
        line_no = idx + 1
        clean_line = clean_lines[idx] if idx < len(clean_lines) else ""
        for part in _split_line_sentences(clean_line) or [""]:
            if not part:
                continue
            if not any(PLATFORMS[n][0].search(part) for n in names):
                continue
            if FALSE_POSITIVE.search(part) or DONATION_ONLY.search(part):
                continue
            # Bounty-specific platforms are meaningful even as a bare link.
            if names & WORK_PLATFORMS:
                return snippet(part), line_no
            # Sponsorship/donation platforms only count with explicit pay-for-work
            # wording in the same sentence ("payments go through ... for merged work").
            if PAY_CONTEXT.search(part) and WORK_CONTEXT.search(part):
                return snippet(part), line_no
    return None


def classify_text(text):
    """Classify README/CONTRIBUTING-style text, one sentence at a time.

    A sentence counts only if it matches a "project pays" pattern and is not a
    known false-positive shape (employer pays, customers pay, negations, idioms,
    donation/sponsorship requests). Returns dict(tier, reason, snippet,
    platforms[, line]) or None.
    """
    if not text:
        return None
    platforms = detect_platforms(text)

    for sent, line_no in iter_sentences(text):
        if FALSE_POSITIVE.search(sent) or DONATION_ONLY.search(sent):
            continue
        if any(rx.search(sent) for rx in PROJECT_PAYS):
            return {"tier": "A", "reason": "project says it pays contributors",
                    "snippet": snippet(sent), "platforms": platforms, "line": line_no}

    # A bare dollar amount near contribution words is weaker: it also matches
    # pricing pages, so it is ranked B and never A.
    for sent, line_no in iter_sentences(text):
        if FALSE_POSITIVE.search(sent) or DONATION_ONLY.search(sent) or AMOUNT_FALSE.search(sent):
            continue
        if MONEY_NEAR.search(sent):
            return {"tier": "B", "reason": "dollar amount near contribution wording",
                    "snippet": snippet(sent), "platforms": platforms, "line": line_no}

    evidence = _platform_evidence(text, platforms)
    if evidence:
        snip, line_no = evidence
        names = ", ".join(n for n, _ in platforms)
        return {"tier": "B", "reason": f"names payout platform: {names}",
                "snippet": snip, "platforms": platforms, "line": line_no}
    return None


def _find_issue_money(title, body):
    """Find a payment-context amount in an issue, rejecting costs/news/pricing."""
    title = title or ""
    title_has_pay = bool(ISSUE_TITLE_PAY.search(title)) and not (
        FALSE_POSITIVE.search(title) or DONATION_ONLY.search(title) or AMOUNT_FALSE.search(title)
    )
    text = f"{title}\n{body or ''}"
    for sent, line_no in iter_sentences(text, min_len=1, max_len=1000):
        if FALSE_POSITIVE.search(sent) or DONATION_ONLY.search(sent) or AMOUNT_FALSE.search(sent):
            continue
        m = MONEY.search(sent)
        if not m:
            continue
        if ISSUE_PAY_CONTEXT.search(sent) or title_has_pay:
            return m, sent, line_no, True
        if MONEY_NEAR.search(sent) and MONEY_WORK_LINK.search(sent):
            return m, sent, line_no, False
    return None


def classify_issue(item):
    """Classify a GitHub issue dict from the search API.

    Returns dict(tier, reason, snippet, platforms) or None.
    A bare "paid" or "reward" label is not enough on its own: those labels mean
    paid-plan features or in-game rewards in many repos. They only count when
    backed by a payment-context dollar amount or a valid payout platform.
    """
    labels = [l["name"] for l in item.get("labels", [])]
    title = item.get("title", "")
    body = item.get("body", "") or ""
    text = f"{title}\n{body}"
    label_blob = " | ".join(labels)
    platforms = detect_platforms(f"{text}\n{label_blob}")

    strong = next((l for l in labels if POINTS_LABEL.search(l) or STRONG_LABEL.search(l)), None)
    if strong:
        return {"tier": "A", "reason": f"label: {strong}", "snippet": "", "platforms": platforms}

    money = _find_issue_money(title, body)
    platform_ev = _platform_evidence(text, platforms)

    weak = next((l for l in labels if WEAK_LABEL.match(l.strip())), None)
    if weak and (money or platform_ev):
        if money:
            why = f"amount: {money[0].group(0)}"
        else:
            why = "named payout platform"
        return {"tier": "A", "reason": f"label: {weak} + {why}",
                "snippet": "", "platforms": platforms}

    if money:
        m, sent, _line, pay_context = money
        return {"tier": "A" if pay_context else "B",
                "reason": f"amount: {m.group(0)}",
                "snippet": snippet(sent), "platforms": platforms}

    if platform_ev:
        snip, _line = platform_ev
        names = ", ".join(n for n, _ in platforms)
        return {"tier": "B", "reason": f"names payout platform: {names}",
                "snippet": snip, "platforms": platforms}
    return None


def classify_funding_file(text):
    """A FUNDING.yml only proves donations are accepted."""
    if not text or not re.search(r"^\s*\w+\s*:", text, re.M):
        return None
    platforms = detect_platforms(text)
    if re.search(r"^\s*github\s*:", text, re.M | re.I) and not platforms:
        platforms = [("GitHub Sponsors", False)]
    return {"tier": "C", "reason": "FUNDING.yml (accepts donations, not proof of payouts)",
            "snippet": "", "platforms": platforms}


def channel_line(platforms):
    """Human-readable payout channel for the alert."""
    if not platforms:
        return "channel: unknown"
    parts = [f"{n} (ID/KYC likely needed)" if kyc else n for n, kyc in platforms]
    return "channel: " + ", ".join(parts)
