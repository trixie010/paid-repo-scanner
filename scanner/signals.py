"""Signal detection: how strongly does some text suggest contributors get paid?

Tiers, strongest first:
  A  a strong, direct claim that the project pays for work, or a concrete
     bounty/payment tied to an issue
  B  a weaker lead: a named payout platform, an unconfirmed/proposed amount,
     or a work-linked dollar/points signal without an explicit payer
  C  a funding file only (accepts donations, not proof of payouts)

Everything here is pattern matching, so it is a hint and never proof. Each match
returns the snippet (and, for files, the 1-based line number) that triggered it
so the alert can show and link to the source text.
"""

import re

# ---------------------------------------------------------------- platforms
# name -> (regex, needs_kyc). KYC flag is only set where I have seen it stated.
# Drips is intentionally not recognized or tracked.
PLATFORMS = {
    "GitHub Sponsors": (re.compile(r"github\.com/sponsors|github sponsors", re.I), False),
    "Algora": (re.compile(r"algora\.io|\balgora\b", re.I), False),
    "Opire": (re.compile(r"opire\.dev|\bopire\b", re.I), False),
    "Polar": (re.compile(r"polar\.sh", re.I), False),
    "Gitcoin": (re.compile(r"gitcoin", re.I), False),
    "Bountysource": (re.compile(r"bountysource", re.I), False),
    "Open Collective": (re.compile(r"opencollective\.com|\bopen\s+collective\b", re.I), False),
    "IssueHunt": (re.compile(r"issuehunt", re.I), False),
}

# Drips remains explicitly excluded even if some text still mentions it.
DRIPS_MENTION = re.compile(
    r"drips\.network|\bdrips(?:[\s_-]+wave)?\b|\bstellar[\s_-]+wave\b",
    re.I,
)

# These platforms are specifically for attaching money to issues/work. A bare
# link to one of them is a reasonable lead; sponsorship/donation platforms
# (GitHub Sponsors, Open Collective, Gitcoin, Polar) need explicit payment-for-
# work wording, otherwise every "donate/support us" page becomes a false hit.
WORK_PLATFORMS = {"Algora", "Opire", "Bountysource", "IssueHunt"}

# ------------------------------------------------------------ text patterns
# Words that mean "someone did work on the project"
CONTRIB = (
    r"(?:merged?|contribut\w*|pull requests?|\bPRs?\b|patch(?:es)?|fix(?:es|ed)?|"
    r"issues?|bugs?|commits?)"
)

CONTRIB_WORK = (
    r"(?:contribut\w*|pull\s+requests?|\bPRs?\b|patch(?:es)?|fix(?:es|ed)?|"
    r"bugs?|issues?|tasks?|work|documentation|docs|features?|code|"
    r"bount(?:y|ies)|rewards?|payouts?|security\s+researchers?|researchers?|findings?)"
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
        r"algora|opire|polar|gitcoin|paypal|stripe|usdc|crypto)\b",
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
    # "the protocol/project pays security researchers", "we reward valid findings"
    re.compile(
        r"\b(?:this\s+(?:project|protocol|repo|repository|program)|"
        r"the\s+(?:project|protocol|repo|repository|program|team|company)|"
        r"our\s+(?:project|protocol|team|program))\s+"
        r"(?:(?:will|also|currently|regularly)\s+)?"
        r"(?:pay|pays|reward|rewards|compensate|compensates|offer|offers|provide|provides)\b"
        r"[^.\n]{0,80}?\b(?:contributors?|developers?|researchers?|hackers?|whitehats?|"
        r"bug\s+(?:reports?|bount(?:y|ies)|hunters?)|vulnerabilit(?:y|ies)|findings?|"
        r"bount(?:y|ies)|rewards?|payouts?|issues?|pull\s+requests?|\bPRs?\b)\b",
        re.I,
    ),
    # "rewards are paid in USDC/ETH/EUR/GBP", "bounties paid via ACH or wire"
    re.compile(
        r"\b(?:bount(?:y|ies)|rewards?|payouts?|compensation|prizes?)\s+"
        r"(?:(?:are|is|will\s+be|get|gets|may\s+be)\s+)?"
        r"(?:(?:paid|made|sent|issued|given|distributed|disbursed|denominated|payable)\s+)?"
        r"(?:in|using|via|through|with|by)\s+"
        r"(?:ach(?:\s+transfer)?|wire(?:\s+transfer)?|bank\s+transfer|sepa(?:\s+transfer)?|"
        r"usd|usdc|usdt|dai|eur|gbp|euros?|pounds?|sterling|eth|weth|sol|bnb|matic|"
        r"btc|wbtc|avax|arb|op|crypto|tokens?|paypal|stripe)\b",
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
    r"\b(?:zero|no|non)[- ]?bount(?:y|ies)\b|"
    r"legal (?:issues|liabilit|responsib)|not (?:automatically|guaranteed)|"
    r"paid adoption|\brewards?\.md\b|\bpaid contribution schemes?\b(?!\s*[\w]+\s+are)|"
    r"\b(?:reward|pay|compensat)\w*\b[^.\n]{0,60}\bwith\s+(?:points?|credits?|badges?|xp|levels?)\b|"
    r"\b(?:bount\w*|rewards?|compensat\w*|payouts?)\b[^.\n]{0,60}\b(?:is|are)\s+(?:not|never)\b|"
    r"\b(?:paid|compensated|remunerated|rewarded|funded)\b[^.\n]{0,30}\b"
    r"(?:by|through|via|from)\s+(?:a\s+|an\s+|the\s+|our\s+|their\s+)?"
    r"(?:employer|client|customer|user|reporter|donor|third[- ]part(?:y|ies)|external(?:\s+\w+)?)\b)",
    re.I,
)

# Amounts in fiat or crypto. Includes USD via ACH/wire, EUR/GBP and common
# web3 payout tokens.
MONEY_TOKEN = (
    r"(?:\$\s?\d[\d,]*(?:\.\d+)?[kKmM]?|"
    r"[€£]\s?\d[\d,]*(?:\.\d+)?[kKmM]?|"
    r"\b(?:usd|usdc|usdt|dai|eur|gbp|eth|weth|sol|bnb|matic|btc|wbtc|avax|arb|op)"
    r"\s?\d[\d,]*(?:\.\d+)?[kKmM]?\b|"
    r"\b\d[\d,]*(?:\.\d+)?[kKmM]?\s?"
    r"(?:usd|usdc|usdt|dai|dollars?|eur|gbp|euros?|pounds?|sterling|"
    r"eth|weth|sol|bnb|matic|btc|wbtc|avax|arb|op)\b)"
)

# "Earn $50", "$200 per merged PR": an amount near contribution words
MONEY_NEAR = re.compile(
    rf"(?:{CONTRIB}[^.\n]{{0,60}}?{MONEY_TOKEN}"
    rf"|{MONEY_TOKEN}[^.\n]{{0,60}}?{CONTRIB}"
    rf"|earn(?:s|ed)?\s+{MONEY_TOKEN})",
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
# rewards in many repos. Proposed/requested variants are checked separately
# and stay weak.
STRONG_LABEL = re.compile(r"bount(?:y|ies)|💎|💰|\bfunded\b|\bcash\b", re.I)
WEAK_LABEL = re.compile(r"^(?:paid|reward|rewards?)$", re.I)
MONEY = re.compile(MONEY_TOKEN, re.I)
ZERO_BOUNTY = re.compile(r"\b(?:zero|no|non)[- ]?bount(?:y|ies)\b", re.I)
ZERO_MONEY = re.compile(r"(?:[€£$]\s?0|(?:\b0)\s*(?:usd|usdc|dollars|eur|gbp))(?:\.0+)?(?![\d.])", re.I)

# Third-party submission platforms the user does not want discovery to surface.
EXCLUDED_SUBMISSION = re.compile(
    r"\b(?:cantina|immunefi|hackenproof|intigriti|yeswehack|yes\s+we\s+hack)\b",
    re.I,
)
THIRD_PARTY_HOSTS = re.compile(
    r"(?:cantina\.(?:xyz|sh)|immunefi\.com|hackenproof\.com|intigriti\.(?:com|me)|"
    r"yeswehack\.com|hackerone\.com|bugcrowd\.com|openbugbounty\.org|huntr\.(?:dev|com))",
    re.I,
)
REWARD_CONTEXT = re.compile(
    r"\b(?:bount(?:y|ies)|rewards?|payouts?|prizes?|severity|"
    r"vulnerabilit(?:y|ies)|findings?|impacts?|up\s+to|tier|compensation)\b|"
    r"\b(?:critical|high|medium|low)\b\s*(?::|\||[-–—])",
    re.I,
)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
URL_RE = re.compile(r"https?://[^\s<>()\[\]\"']+", re.I)
IGNORE_EMAIL = re.compile(r"(?:@(?:example\.(?:com|org|net)|github\.com)\b|^noreply@)", re.I)
GITHUB_ADVISORY_RE = re.compile(
    r"github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/security(?:/advisories(?:/new)?)?\b|"
    r"github\s+security\s+advisor(?:y|ies)|security\s+advisor(?:y|ies)|"
    r"private\s+vulnerability\s+reporting|report\s+a\s+vulnerability",
    re.I,
)
GITHUB_SECURITY_POLICY_RE = re.compile(
    r"github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:blob|tree)/[^/\s]+/SECURITY\.md\b",
    re.I,
)
SELF_HOSTED_PHRASE = re.compile(
    r"\bself[- ]hosted\b|"
    r"\bour\s+own\s+(?:bug\s+bounty|security|disclosure|vulnerability|submission)\s+"
    r"(?:program|programme|portal|page|form|site|website)\b|"
    r"\b(?:submit|report|send)\s+(?:reports?|findings?|vulnerabilit(?:y|ies)|bugs?)?\s*"
    r"(?:through|via|on|at|to)?\s*(?:our|this)\s+"
    r"(?:website|site|portal|form|page|program|programme|repo|repository)\b",
    re.I,
)

# Wording that makes a bounty/payment claim tentative rather than strong.
UNCONFIRMED_CLAIM = re.compile(
    r"(?:\b(?:proposal|proposed|draft|tentative|unfunded|tbd|"
    r"(?:bounty|reward|payout|payment)\s+request|"
    r"request(?:ing|ed)?\s+(?:a\s+)?(?:bounty|reward|payout|payment)|"
    r"seeking\s+(?:a\s+)?(?:bounty|funding)|"
    r"pending\s+(?:approval|funding|confirmation)|"
    r"not\s+(?:yet\s+)?(?:funded|approved)|"
    r"is\s+there\s+(?:a|any)\s+(?:bounty|reward|payout|payment)|"
    r"any\s+(?:bounty|reward|payout|payment)|"
    r"(?:would|could)\s+you\s+(?:consider|offer|accept|fund|sponsor|pay|be\s+(?:open|willing)\s+to)\b"
    r"[^.\n]{0,80}\b(?:bounty|reward|payout|payment|funding)\b|"
    r"(?:do|does)\s+(?:you|the\s+(?:project|team|maintainers?))\s+"
    r"(?:offer|have|pay|fund|sponsor)\b[^.\n]{0,60}\b(?:bounty|reward|payout|payment))\b"
    r"|\$\s?0(?:\.0+)?(?![\d.])|\b0\s*(?:usd|usdc|dollars)\b)",
    re.I,
)
# Qualifiers inside a bounty/payment/points label, e.g. "bounty:proposed".
UNCONFIRMED_LABEL = re.compile(
    r"\b(?:proposal|proposed|request|requested|draft|pending|tentative|"
    r"unfunded|idea|discussion)\b",
    re.I,
)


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
    if not text or DRIPS_MENTION.search(text):
        return None
    platforms = detect_platforms(text)
    weak_claim = None

    for sent, line_no in iter_sentences(text):
        if FALSE_POSITIVE.search(sent) or DONATION_ONLY.search(sent):
            continue
        if any(rx.search(sent) for rx in PROJECT_PAYS):
            if UNCONFIRMED_CLAIM.search(sent):
                if weak_claim is None:
                    weak_claim = (sent, line_no)
                continue
            return {"tier": "A", "reason": "project says it pays contributors",
                    "snippet": snippet(sent), "platforms": platforms, "line": line_no}

    # A bare dollar amount near contribution words is weaker: it also matches
    # pricing pages, so it is ranked B and never A.
    for sent, line_no in iter_sentences(text):
        if FALSE_POSITIVE.search(sent) or DONATION_ONLY.search(sent) or AMOUNT_FALSE.search(sent):
            continue
        if MONEY_NEAR.search(sent):
            why = ("unconfirmed/proposed dollar amount near contribution wording"
                   if UNCONFIRMED_CLAIM.search(sent)
                   else "dollar amount near contribution wording")
            return {"tier": "B", "reason": why,
                    "snippet": snippet(sent), "platforms": platforms, "line": line_no}

    evidence = _platform_evidence(text, platforms)
    if evidence:
        snip, line_no = evidence
        names = ", ".join(n for n, _ in platforms)
        return {"tier": "B", "reason": f"names payout platform: {names}",
                "snippet": snip, "platforms": platforms, "line": line_no}

    if weak_claim:
        sent, line_no = weak_claim
        return {"tier": "B", "reason": "proposed/unconfirmed payment wording",
                "snippet": snippet(sent), "platforms": platforms, "line": line_no}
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


def _label_is_unconfirmed(label):
    """True for a bounty/payment/points label qualified as tentative."""
    return bool(
        (STRONG_LABEL.search(label) or POINTS_LABEL.search(label)
         or WEAK_LABEL.match(label.strip()))
        and UNCONFIRMED_LABEL.search(label)
    )


def classify_issue(item):
    """Classify a GitHub issue dict from the search API.

    Returns dict(tier, reason, snippet, platforms) or None.
    A bare "paid" or "reward" label is not enough on its own: those labels mean
    paid-plan features or in-game rewards in many repos. Proposed/draft bounties
    are weaker leads (B), not strong payment claims (A).
    """
    labels = [l["name"] for l in item.get("labels", [])]
    title = item.get("title", "")
    body = item.get("body", "") or ""
    text = f"{title}\n{body}"
    label_blob = " | ".join(labels)
    combined = f"{text}\n{label_blob}"
    if (DRIPS_MENTION.search(combined) or ZERO_BOUNTY.search(combined)
            or EXCLUDED_SUBMISSION.search(combined)):
        return None
    if ZERO_MONEY.search(title):
        return None
    platforms = detect_platforms(combined)

    uncertain_labels = [l for l in labels if _label_is_unconfirmed(l)]
    uncertain = bool(uncertain_labels or UNCONFIRMED_CLAIM.search(text))
    strong = next((l for l in labels if STRONG_LABEL.search(l)), None)
    if strong and not uncertain:
        return {"tier": "A", "reason": f"label: {strong}", "snippet": "", "platforms": platforms}

    money = _find_issue_money(title, body)
    platform_ev = _platform_evidence(text, platforms)

    weak = next((l for l in labels if WEAK_LABEL.match(l.strip())), None)
    if money:
        m, sent, _line, pay_context = money
        if pay_context and not uncertain:
            reason = f"amount: {m.group(0)}"
            if weak:
                reason = f"label: {weak} + {reason}"
            return {"tier": "A", "reason": reason,
                    "snippet": snippet(sent), "platforms": platforms}
        reason = (f"unconfirmed/proposed amount: {m.group(0)}"
                  if uncertain else f"amount: {m.group(0)} (no explicit payer)")
        return {"tier": "B", "reason": reason,
                "snippet": snippet(sent), "platforms": platforms}

    if platform_ev:
        snip, _line = platform_ev
        names = ", ".join(n for n, _ in platforms)
        return {"tier": "B", "reason": f"names payout platform: {names}",
                "snippet": snip, "platforms": platforms}

    points = next((l for l in labels if POINTS_LABEL.search(l)), None)
    if uncertain_labels and strong:
        return {"tier": "B", "reason": f"proposed/unconfirmed label: {uncertain_labels[0]}",
                "snippet": "", "platforms": platforms}
    if points:
        why = "proposed/unconfirmed points label" if uncertain else "points label"
        return {"tier": "B", "reason": f"{why}: {points}",
                "snippet": "", "platforms": platforms}

    if weak:
        return None
    if strong and uncertain:
        return {"tier": "B", "reason": "proposed/unconfirmed payment wording",
                "snippet": "", "platforms": platforms}
    return None


def classify_funding_file(text):
    """A FUNDING.yml only proves donations are accepted."""
    if not text or DRIPS_MENTION.search(text):
        return None
    line_no = next(
        (i for i, line in enumerate(text.splitlines(), 1)
         if re.match(r"^\s*\w+\s*:", line)),
        None,
    )
    if line_no is None:
        return None
    platforms = detect_platforms(text)
    names = {n for n, _ in platforms}
    for key, name in (("github", "GitHub Sponsors"),
                      ("open_collective", "Open Collective"),
                      ("issuehunt", "IssueHunt")):
        if (re.search(rf"^\s*{key}\s*:", text, re.M | re.I)
                and name not in names):
            platforms.append((name, False))
            names.add(name)
    return {"tier": "C", "reason": "FUNDING.yml (accepts donations, not proof of payouts)",
            "snippet": "", "platforms": platforms, "line": line_no}


def extract_submission(text):
    """Return the acceptable submission route stated by a bounty document."""
    text = text or ""
    if GITHUB_ADVISORY_RE.search(text):
        return "GitHub Security Advisory"

    for line in text.splitlines():
        if not EMAIL_RE.search(line):
            continue
        if not re.search(r"security|report|submit|vulnerab|disclosure|contact|email", line, re.I):
            continue
        for email in EMAIL_RE.findall(line):
            if not IGNORE_EMAIL.search(email):
                return f"email: {email}"
    for email in EMAIL_RE.findall(text):
        if not IGNORE_EMAIL.search(email):
            return f"email: {email}"

    for line in text.splitlines():
        urls = URL_RE.findall(line)
        if not urls:
            continue
        if not re.search(r"\b(?:submit|report|send|disclose|contact|bounty|security|vulnerab)\b",
                         line, re.I):
            continue
        for url in urls:
            url = url.rstrip(".,;:)]}")
            if THIRD_PARTY_HOSTS.search(url):
                continue
            if GITHUB_SECURITY_POLICY_RE.search(url):
                return f"security policy: {url}"
            if re.search(r"github\.com/", url, re.I) and not re.search(r"/security\b", url, re.I):
                continue
            if (re.search(r"\b(?:submit|report|send)\b", line, re.I)
                    or re.search(r"(?:^|/)(?:bounty|bounties|security|vulnerab\w*|"
                                 r"report\w*|submit\w*|disclosure|contact)(?:[/?#.]|$)", url, re.I)):
                return f"self-hosted: {url}"
    for url in URL_RE.findall(text):
        url = url.rstrip(".,;:)]}")
        if THIRD_PARTY_HOSTS.search(url):
            continue
        if GITHUB_SECURITY_POLICY_RE.search(url):
            return f"security policy: {url}"
        if re.search(r"github\.com/", url, re.I):
            continue
        if re.search(r"(?:^|/)(?:bounty|bounties|security|vulnerab\w*|"
                     r"submit\w*|report\w*|disclosure)(?:[/?#.]|$)", url, re.I):
            return f"self-hosted: {url}"
    if SELF_HOSTED_PHRASE.search(text):
        return "self-hosted program"
    return None


def classify_bounty_file(text):
    """Classify BOUNTY.md-style docs, including crypto/fiat reward tables.

    Requires an acceptable submission route (GitHub Security Advisory, email or
    a self-hosted program). Third-party bounty platforms the user does not want
    are rejected.
    """
    if not text or DRIPS_MENTION.search(text) or EXCLUDED_SUBMISSION.search(text):
        return None
    submit = extract_submission(text)
    if not submit:
        return None
    platforms = detect_platforms(text)

    weak_claim = None
    for sent, line_no in iter_sentences(text, min_len=1, max_len=500):
        if (FALSE_POSITIVE.search(sent) or DONATION_ONLY.search(sent)
                or AMOUNT_FALSE.search(sent) or not REWARD_CONTEXT.search(sent)):
            continue
        m = MONEY.search(sent)
        if not m:
            continue
        if UNCONFIRMED_CLAIM.search(sent):
            if weak_claim is None:
                weak_claim = (sent, line_no)
            continue
        return {"tier": "A", "reason": f"bug bounty reward amount: {m.group(0)}",
                "snippet": snippet(sent), "platforms": platforms,
                "line": line_no, "submit": submit}

    sig = classify_text(text)
    if sig:
        sig = dict(sig)
        sig["submit"] = submit
        if sig["tier"] == "A":
            return sig
    if weak_claim:
        sent, line_no = weak_claim
        return {"tier": "B", "reason": "unconfirmed/proposed bug bounty reward",
                "snippet": snippet(sent), "platforms": platforms,
                "line": line_no, "submit": submit}
    return sig


def channel_line(platforms):
    """Human-readable payout channel for the alert."""
    if not platforms:
        return "channel: unknown"
    parts = [f"{n} (ID/KYC likely needed)" if kyc else n for n, kyc in platforms]
    return "channel: " + ", ".join(parts)
