#!/usr/bin/env python3
"""Generate profile graphics: activity growth rings (one ring per week) and recent languages."""
import collections
import datetime
import html
import json
import math
import os
import re
import sys
import urllib.request

USER = os.environ.get("GITHUB_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "martinszuc"
TOKEN = os.environ.get("GITHUB_TOKEN")
OUT = os.environ.get("OUT_DIR", "assets")
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"

THEMES = {
    "light": {"ink": "#1f2328", "accent": "#0969da"},
    "dark": {"ink": "#d1d7e0", "accent": "#4493f8"},
}

LANG_COLORS = {
    "Python": "#3572A5", "Go": "#00ADD8", "Shell": "#89e051", "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a", "Java": "#b07219", "C++": "#f34b7d", "C": "#7d7d7d",
    "Kotlin": "#A97BFF", "Jupyter Notebook": "#DA5B0B", "MATLAB": "#e16737",
    "TeX": "#3D6117", "Dart": "#00B4AB", "Assembly": "#6E4C13", "HTML": "#e34c26",
    "CSS": "#663399", "Dockerfile": "#384d54", "CMake": "#DA3434", "Makefile": "#427819",
    "Rust": "#dea584", "Swift": "#F05138", "Starlark": "#76d275", "Smarty": "#d9ab6d",
}

RING_WEEKS = 13  # about three months

EVENT_KINDS = {
    "PushEvent", "PullRequestEvent", "PullRequestReviewEvent",
    "PullRequestReviewCommentEvent", "IssueCommentEvent",
}


def get(url, api=False):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-graphics"})
    if api:
        req.add_header("Accept", "application/vnd.github+json")
        if TOKEN:
            req.add_header("Authorization", "Bearer " + TOKEN)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def calendar():
    """Read the public contribution calendar: ({element id: date}, {date: count})."""
    page = get(f"https://github.com/users/{USER}/contributions")
    cells = {}
    for tag in re.findall(r"<td\b[^>]*>", page):
        date = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        ident = re.search(r'\sid="(contribution-day-component-[\d-]+)"', tag)
        if date and ident:
            cells[ident.group(1)] = date.group(1)
    counts = {}
    for target, text in re.findall(r'<tool-tip\b[^>]*\sfor="([^"]+)"[^>]*>([^<]*)</tool-tip>', page):
        if target in cells:
            m = re.match(r"\s*(\d[\d,]*)\s+contribution", text)
            counts[cells[target]] = int(m.group(1).replace(",", "")) if m else 0
    if len(cells) < 300 or len(counts) < 300:
        raise RuntimeError(f"contribution calendar parse failed ({len(cells)} cells, {len(counts)} counts)")
    return cells, counts


def weekly_counts():
    _, counts = calendar()
    days = sorted(counts)
    start = datetime.date.fromisoformat(days[0])
    weeks = {}
    for d in days:
        k = (datetime.date.fromisoformat(d) - start).days // 7
        weeks[k] = weeks.get(k, 0) + counts[d]
    return [(start + datetime.timedelta(weeks=k), weeks[k]) for k in sorted(weeks)]


def rings_svg(weeks, theme):
    """One circle per week, oldest in the centre: line thickness shows how busy the week was."""
    ink, accent = THEMES[theme]["ink"], THEMES[theme]["accent"]
    size, cx, cy = 520, 260, 252
    r_in, r_out = 50.0, 214.0
    n = len(weeks)
    cap = max(max(c for _, c in weeks), 10)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}" '
        f'role="img" aria-label="Activity growth rings: one ring per week over the last three months, oldest in the centre; thicker means busier">'
    ]
    for i, (_, count) in enumerate(weeks):
        frac = i / (n - 1) if n > 1 else 1.0
        radius = r_in + (r_out - r_in) * frac
        latest = i == n - 1
        color = accent if latest else ink
        opacity = 1.0 if latest else 0.4 + 0.5 * frac
        stroke = 1.0 + 8.5 * (count / cap) ** 0.7
        parts.append(
            f'<circle cx="{cx}" cy="{cy}" r="{radius:.1f}" fill="none" stroke="{color}" '
            f'stroke-opacity="{opacity:.2f}" stroke-width="{stroke:.2f}"/>'
        )
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="2" fill="{accent}"/>')
    parts.append(
        f'<text x="{size / 2}" y="{size - 10}" text-anchor="middle" font-family="{FONT}" '
        f'font-size="11" letter-spacing="0.6" fill="{ink}" fill-opacity="0.55">'
        f'ACTIVITY GROWTH RINGS, LAST 3 MONTHS</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def recent_languages():
    active = set()
    for page in (1, 2, 3):
        events = json.loads(get(
            f"https://api.github.com/users/{USER}/events/public?per_page=100&page={page}", api=True))
        if not events:
            break
        for e in events:
            if e["type"] in EVENT_KINDS:
                active.add((e["repo"]["name"], e["created_at"][:10]))
    per_repo = collections.Counter(repo for repo, _ in active)
    langs = collections.Counter()
    for repo, days in per_repo.items():
        try:
            info = json.loads(get(f"https://api.github.com/repos/{repo}", api=True))
        except Exception as exc:  # repo deleted, renamed or private
            print(f"skip {repo}: {exc}", file=sys.stderr)
            continue
        lang = info.get("language")
        if not lang and info.get("fork"):  # forks often report no language: use the upstream's
            upstream = info.get("source") or info.get("parent") or {}
            lang = upstream.get("language")
        if lang:
            langs[lang] += days
    total = sum(langs.values())
    if total == 0:
        raise RuntimeError("no recent language data")
    ranked = sorted(langs.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return [(name, w / total) for name, w in ranked]


def tech_svg(items, theme):
    ink = THEMES[theme]["ink"]
    width, height = 720, 92
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-label="Languages used in recent work">',
        f'<text x="0" y="13" font-family="{FONT}" font-size="11" letter-spacing="0.6" '
        f'fill="{ink}" fill-opacity="0.55">RECENTLY WORKING IN</text>',
    ]
    gap, x = 3, 0.0
    usable = width - gap * (len(items) - 1)
    for name, share in items:
        seg = usable * share
        color = LANG_COLORS.get(name, "#8b949e")
        parts.append(f'<rect x="{x:.1f}" y="26" width="{max(seg, 2):.1f}" height="8" rx="4" fill="{color}"/>')
        x += seg + gap
    col = width / len(items)
    for k, (name, share) in enumerate(items):
        lx = k * col
        color = LANG_COLORS.get(name, "#8b949e")
        parts.append(f'<circle cx="{lx + 5:.1f}" cy="64" r="4" fill="{color}"/>')
        parts.append(
            f'<text x="{lx + 16:.1f}" y="68" font-family="{FONT}" font-size="13" fill="{ink}">'
            f'{html.escape(name)} <tspan fill-opacity="0.55" font-size="12">{round(share * 100)}%</tspan></text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def write(name, content):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(content + "\n")
    print("wrote", name)


def main():
    failed = False
    try:
        weeks = weekly_counts()[-RING_WEEKS:]
        for theme in THEMES:
            write(f"rings-{theme}.svg", rings_svg(weeks, theme))
    except Exception as exc:
        failed = True
        print("rings failed:", exc, file=sys.stderr)
    try:
        items = recent_languages()
        for theme in THEMES:
            write(f"tech-{theme}.svg", tech_svg(items, theme))
        print("languages:", [(n, round(s, 2)) for n, s in items])
    except Exception as exc:
        failed = True
        print("languages failed:", exc, file=sys.stderr)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
