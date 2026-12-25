#!/usr/bin/env python3
"""Render public GitHub profile data to self-contained monochrome SVG files.

No dependencies beyond Python's standard library. The API token is read only
from the environment, never written to a file or printed.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import textwrap
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USER = "gabrielfonseca24"
GQL_URL = "https://api.github.com/graphql"
FONT = "'DejaVu Sans Mono','Liberation Mono',Consolas,monospace"
START = "<!-- PROFILE-PROJECTS:START -->"
END = "<!-- PROFILE-PROJECTS:END -->"
COLORS = ("#222222", "#444444", "#777777", "#B0B0B0", "#F0F0F0")

ACTIVITY_QUERY = """
query Activity($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount } }
        months { name firstDay }
      }
    }
  }
}
"""

REPOS_QUERY = """
query Repos($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 100, after: $after, privacy: PUBLIC,
                 ownerAffiliations: [OWNER],
                 orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        name description stargazerCount isFork isArchived pushedAt
        primaryLanguage { name }
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
        repositoryTopics(first: 4) { nodes { topic { name } } }
      }
    }
  }
}
"""


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def clean(value: object) -> str:
    return " ".join(str(value or "").split())


def compact(value: object, length: int) -> str:
    text = clean(value)
    return text if len(text) <= length else text[:length-1].rstrip() + "…"


def starfield() -> str:
    """Sparse, fixed stars keep the daily SVG output deterministic."""
    return (
        '<defs><pattern id="stars" patternUnits="userSpaceOnUse" width="311" height="137">'
        '<path stroke="#888" stroke-linecap="round" stroke-width="1.6" '
        'd="M14 38h.1M54 112h.1M88 24h.1M137 70h.1M221 118h.1M270 44h.1M297 100h.1"/>'
        '<path stroke="#555" stroke-linecap="round" '
        'd="M37 81h.1M65 52h.1M108 126h.1M175 31h.1M211 85h.1M245 8h.1M283 72h.1"/>'
        '<circle cx="190" cy="103" r="1.3" fill="#ccc"/>'
        '</pattern></defs>'
    )


def svg_open(w: int, h: int, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">'
        f'<title>{esc(title)}</title>'
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="12" '
        'fill="#0D0D0D" stroke="#555555" stroke-width="2"/>'
        f'{starfield()}'
        f'<rect x="3" y="3" width="{w-6}" height="{h-6}" rx="10" fill="url(#stars)" opacity=".45"/>'
        f'<g font-family="{FONT}">'
    )


def txt(x: int, y: int, value: object, size: int = 20,
        color: str = "#F5F5F5", weight: str = "normal",
        anchor: str = "start") -> str:
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{esc(value)}</text>')


def api(token: str, query: str, variables: dict) -> dict:
    request = urllib.request.Request(
        GQL_URL,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {token}",
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json",
                 "User-Agent": "gabrielfonseca24-profile-visuals"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"GitHub API returned HTTP {error.code}. Check token access and workflow settings.") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("Could not reach GitHub API. Retry the workflow later.") from None
    if result.get("errors"):
        # Do not print raw API responses, credentials, or private data.
        raise RuntimeError("GitHub GraphQL query failed. Check token access and the API schema.")
    if not result.get("data") or result["data"].get("user") is None:
        raise RuntimeError("GitHub did not return this user.")
    return result["data"]["user"]


def fetch(token: str) -> dict:
    activity = api(token, ACTIVITY_QUERY, {"login": USER})
    repos = []
    cursor = None
    for _ in range(100):
        page = api(token, REPOS_QUERY, {"login": USER, "after": cursor})["repositories"]
        repos.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        new_cursor = page["pageInfo"]["endCursor"]
        if not new_cursor or new_cursor == cursor:
            raise RuntimeError("GitHub repository pagination did not advance.")
        cursor = new_cursor
    else:
        raise RuntimeError("Repository pagination exceeded safety limit.")
    return {"activity": activity, "repos": repos}


def normalise(data: dict) -> tuple[dict, list, list]:
    activity = data["activity"]
    collection = activity["contributionsCollection"]
    calendar = collection["contributionCalendar"]
    repos = data["repos"]
    weeks = calendar["weeks"]
    if len(weeks) > 54 or any(len(w["contributionDays"]) > 7 for w in weeks):
        raise ValueError("Unexpected GitHub calendar dimensions.")
    days = [
        (col, int(day["weekday"]), int(day["contributionCount"]), day["date"])
        for col, week in enumerate(weeks)
        for day in week["contributionDays"]
    ]
    for col, row, count, date in days:
        if not 0 <= row <= 6 or count < 0:
            raise ValueError("Invalid calendar data.")
        dt.date.fromisoformat(date)
    metrics = {
        "Contributions": int(calendar["totalContributions"]),
        "Commit contributions": int(collection["totalCommitContributions"]),
        "Public repositories": len(repos),
        "Stars on public repos": sum(int(r["stargazerCount"]) for r in repos),
        "Followers": int(activity["followers"]["totalCount"]),
    }
    if any(v < 0 for v in metrics.values()):
        raise ValueError("Invalid negative statistics.")
    projects = [
        r for r in repos
        if r["name"].lower() != USER.lower()
        and not r["isFork"] and not r["isArchived"]
    ][:4]
    return metrics, days, projects


def stats_svg(metrics: dict | None, demo: bool = False) -> str:
    labels = ("Contributions", "Commit contributions", "Public repositories",
              "Stars on public repos", "Followers")
    parts = [svg_open(1200, 214, "GitHub profile statistics"),
             txt(28, 35, "$ git activity --summary", 20, "#D4D4D4"),
             txt(1172, 35, "DEMO DATA" if demo else ("AWAITING FIRST SYNC" if metrics is None else "GITHUB API"), 15, "#A1A1A1", anchor="end"),
             '<path d="M1 51H1199" stroke="#3F3F3F"/>']
    for i, label in enumerate(labels):
        x = 17 + i * 236
        parts.append(f'<rect x="{x}" y="67" width="222" height="109" rx="7" fill="#171717" stroke="#404040"/>')
        value = "—" if metrics is None else f"{metrics[label]:,}"
        parts.extend([txt(x + 111, 116, value, 37, weight="700", anchor="middle"),
                      txt(x + 111, 149, label, 15, "#B3B3B3", anchor="middle")])
    parts.append(txt(28, 200, "Activity: most recent available year · Repositories, stars and followers: current public totals", 14, "#A1A1A1"))
    return "".join(parts) + "</g></svg>\n"


def color_for(count: int, maximum: int) -> str:
    if count <= 0:
        return COLORS[0]
    if maximum <= 1:
        return COLORS[-1]
    level = min(4, max(1, (count * 4 + maximum - 1) // maximum))
    return COLORS[level]


def calendar_svg(days: list | None, snake: bool = False, demo: bool = False) -> str:
    h = 255
    title = "Contribution snake" if snake else "Contribution calendar"
    parts = [svg_open(1200, h, title),
             txt(29, 35, "$ " + ("snake --contributions" if snake else "git log --calendar"), 20, "#D4D4D4"),
             txt(1172, 35, "DEMO DATA" if demo else ("AWAITING FIRST SYNC" if days is None else "DAILY ACTIVITY"), 15, "#A1A1A1", anchor="end"),
             '<path d="M1 51H1199" stroke="#3F3F3F"/>']
    # Use the actual Sunday-based calendar coordinates returned by GitHub.
    spacing, size = 20, 15
    cols = max((d[0] for d in days), default=52) + 1 if days is not None else 53
    left, top = (1200 - (cols - 1) * spacing - size) // 2, 84
    if days is None:
        coordinates = [(c, r, 0, "") for c in range(cols) for r in range(7)]
    else:
        coordinates = days
    maximum = max((d[2] for d in coordinates), default=0)
    seen_months = set()
    month_positions = []
    # The animated snake moves along a uniformly-spaced serpentine path.
    # Each positive cell fades after the head reaches it, then restores at
    # the beginning of the next loop. The static calendar never changes.
    visit_order = {
        (col, row): row * cols + (col if row % 2 == 0 else cols-1-col)
        for row in range(7) for col in range(cols)
    }
    for col, row, count, date in coordinates:
        x, y = left + col*spacing, top + row*spacing
        base = color_for(count, maximum)
        anim = ""
        if snake and days and count > 0:
            fraction = visit_order[(col, row)] / max(1, cols * 7 - 1)
            # Avoid duplicate key times at the first/last cell.
            start = min(.998, max(.0001, fraction))
            stop = min(.9999, start + .001)
            anim = (f'<animate attributeName="fill" values="{base};{base};#222222;#222222" '
                    f'keyTimes="0;{start:.6f};{stop:.6f};1" dur="24s" repeatCount="indefinite"/>')
        parts.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="3" fill="{base}" stroke="#3B3B3B" stroke-width=".5"><title>{esc(date + ": " + str(count) + " contributions" if date else "Awaiting data")}</title>{anim}</rect>')
        if date and row == 0:
            date_obj = dt.date.fromisoformat(date)
            month_key = (date_obj.year, date_obj.month)
            if month_key not in seen_months:
                seen_months.add(month_key)
                month_positions.append((x, date_obj.strftime("%b")))
    for index, (x, month) in enumerate(month_positions):
        if index + 1 < len(month_positions) and month_positions[index + 1][0] - x < 42:
            continue  # avoid overlapping labels for short edge months
        parts.append(txt(x, 73, month, 13, "#A1A1A1"))
    for row, label in ((1, "M"), (3, "W"), (5, "F")):
        parts.append(txt(left-10, top+row*spacing+12, label, 12, "#A1A1A1", anchor="end"))
    if snake and days:
        parts.append('<style>@media(prefers-reduced-motion:reduce){.snake{display:none}}</style><g class="snake">')
        # A serpentine, original animation travels the calendar.
        # Contributions are briefly dimmed, then restored for the next loop.
        # Base image remains complete and readable without animation.
        positions = []
        for row in range(7):
            order = range(cols) if row % 2 == 0 else range(cols-1, -1, -1)
            positions.extend((left+c*spacing+size/2, top+row*spacing+size/2, c, row) for c in order)
        if positions:
            path = "M" + " L".join(f"{x:g},{y:g}" for x, y, _, _ in positions)
            duration = 24.0
            parts.append(f'<path d="{path}" fill="none" stroke="none"/>')
            # Six follower circles create a short snake trail.
            for i in range(6, -1, -1):
                radius = 7 - i * .7
                fill = "#" + f"{255 - 25*i:02x}" * 3
                halo = 'stroke="#fff" stroke-opacity=".16" stroke-width="7"' if i < 3 else ""
                parts.append(f'<circle cx="0" cy="0" r="{radius}" fill="{fill}" {halo} visibility="hidden"><set attributeName="visibility" to="visible" begin="{i*.08:.2f}s" dur="indefinite"/><animateMotion path="{path}" dur="{duration}s" begin="{i*.08:.2f}s" repeatCount="indefinite" rotate="0"/></circle>')
        parts.append("</g>")
    if days is None:
        parts.append(txt(600, 229, "First GitHub Actions run will replace this placeholder with real activity.", 16, "#B3B3B3", anchor="middle"))
    else:
        parts.append(txt(29, 236, "Less", 13, "#A1A1A1"))
        for i, color in enumerate(COLORS):
            parts.append(f'<rect x="{75+i*18}" y="224" width="13" height="13" rx="2" fill="{color}" stroke="#444"/>')
        parts.append(txt(171, 236, "More", 13, "#A1A1A1"))
        collected = [d[3] for d in days]
        parts.append(txt(1172, 236, f"{min(collected)} — {max(collected)}" if collected else "No days returned", 14, "#B3B3B3", anchor="end"))
    return "".join(parts) + "</g></svg>\n"


def recent_activity(days, repos):
    """Use the calendar's last date as the end of the 30-day window."""
    counts = {dt.date.fromisoformat(date): n for _, _, n, date in days}
    end = max(counts, default=dt.date.today())
    history = [counts.get(end - dt.timedelta(days=i), 0) for i in range(29, -1, -1)]
    streak = 0
    while counts.get(end - dt.timedelta(days=streak), 0):
        streak += 1
    sizes = {}
    for repo in repos:
        if repo["isFork"] or repo["name"].lower() == USER.lower():
            continue
        for edge in repo.get("languages", {}).get("edges", []):
            lang = edge["node"]["name"]
            sizes[lang] = sizes.get(lang, 0) + edge["size"]
    parts = [svg_open(1200, 246, "Last 30 days and project languages"),
             txt(30, 38, "LAST 30 DAYS", 19, "#bbb"),
             txt(710, 38, end.isoformat(), 17, "#aaa", anchor="end"),
             txt(30, 83, f"{sum(history)} contributions", 28, weight="700"),
             txt(710, 83, f"Streak: {streak} day" + ("" if streak == 1 else "s"), 21, anchor="end"),
             '<path stroke="#444" d="M745 24V222M30 195H710"/>',
             txt(775, 38, "PROJECT LANGUAGES", 19, "#bbb"),
             txt(30, 224, (end-dt.timedelta(days=29)).strftime("%d %b"), 16, "#bbb"),
             txt(710, 224, end.strftime("%d %b"), 16, "#bbb", anchor="end")]
    peak = max(history) or 1
    for i, value in enumerate(history):
        height = max(4, round(86 * value / peak))
        fill = "#ddd" if value else "#555"
        parts.append(f'<rect x="{32+i*23}" y="{195-height}" width="11" height="{height}" rx="3" fill="{fill}"><title>{value} contributions</title></rect>')
    total = sum(sizes.values())
    if not total:
        parts.append(txt(775, 95, "No language data yet", 18))
    for i, (lang, size) in enumerate(sorted(sizes.items(), key=lambda item: -item[1])[:3]):
        if not total:
            break
        y = 83 + i*56
        parts.extend([txt(775, y, compact(lang, 22), 20),
                      txt(1168, y, f"{size/total:.1%}", 19, anchor="end"),
                      f'<path d="M775 {y+14}h393" stroke="#333" stroke-width="5"/>',
                      f'<path d="M775 {y+14}h{393*size/total:.1f}" stroke="#ddd" stroke-width="5"/>'])
    return "".join(parts) + "</g></svg>\n"


def sync_training(root):
    """Keep the last successful public count if the service is unavailable."""
    path = root / "training.json"
    records = json.loads(path.read_text())
    record = records["TryHackMe"]
    handle = record["handle"]
    url = "https://tryhackme.com/api/v2/public-profile?" + urllib.parse.urlencode({"username": handle})
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            profile = json.load(response)["data"]
        count = profile["completedRoomsNumber"]
        if (profile["username"].casefold() != handle.casefold() or profile.get("isPrivateProfile")
                or type(count) is not int or count < 0):
            raise ValueError("Invalid profile data")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("TryHackMe unavailable. Keeping saved training data.")
        return
    record["completed"] = count
    path.write_text(json.dumps(records, indent=2) + "\n")
    print("TryHackMe public room count updated.")


def training_svg(records):
    parts = [svg_open(1200, 156, "Study log by platform")]
    for i, (name, record) in enumerate(records.items()):
        x = 150 + i*300
        n = record["completed"]
        if n is not None and (type(n) is not int or n < 0):
            raise ValueError("Expected a non-negative training count or null")
        if i:
            parts.append(f'<path d="M{x-150} 28v100" stroke="#444"/>')
        parts.extend([txt(x, 40, name, 22, weight="700", anchor="middle"),
                      txt(x, 90, record.get("handle", record["focus"]) if n is None else str(n), 20 if n is None else 34, anchor="middle"),
                      txt(x, 126, ("Public profile" if record.get("handle") else "Study plan") if n is None else record["unit"] + " completed", 17, "#bbb", anchor="middle")])
    return "".join(parts) + "</g></svg>\n"


def project_svg(name: str, description: str, language: str, stars: int | None,
                pending: bool = False, pushed=None, topics=()) -> str:
    if name == "network-inventory-lab":
        topics = ["ARP", "IEEE OUI"]
        description = "A Python lab for studying ARP and keeping an inventory of local network devices."
    status = "PUBLIC REPO"
    if pushed:
        date = dt.date.fromisoformat(pushed[:10])
        status = "RECENT PUSH" if (dt.datetime.now(dt.timezone.utc).date() - date).days <= 30 else "NO PUSH IN 30 DAYS"
    parts = [svg_open(580, 221, f"Project: {name}"),
             txt(24, 31, "$ ls ~/projects", 15, "#A1A1A1"),
             txt(556, 31, "FIRST SYNC PENDING" if pending else status, 13, "#A1A1A1", anchor="end"),
             '<path d="M1 43H579" stroke="#3F3F3F"/>',
             '<style>@media (prefers-reduced-motion:reduce){.pulse{display:none}}</style>',
             '<path class="pulse" d="M1 43H579" stroke="#eee" stroke-width="2" stroke-dasharray="64 644" stroke-dashoffset="64">'
             '<animate attributeName="stroke-dashoffset" values="64;-580;-580" keyTimes="0;.6;1" dur="6s" repeatCount="indefinite"/></path>',
             txt(24, 78, compact(name, 35), 25, weight="700")]
    lines = textwrap.wrap(clean(description) or "Public repository — open to explore the project.", width=47)
    if len(lines) > 2:
        lines = [lines[0], compact(lines[1] + "…", 46)]
    for i, line in enumerate(lines[:2]):
        parts.append(txt(24, 108+i*21, line, 17, "#D4D4D4"))
    stack = " · ".join([language, *topics])
    parts.append(txt(24, 165, compact(stack, 54), 15, "#ddd"))
    if pushed:
        parts.append(txt(24, 199, f"Last push {date}", 15, "#bbb"))
    parts.append(txt(556, 199, f"STARS {stars}" if stars else ("OPEN REPOSITORY ↗" if stars == 0 else "VIEW REPOSITORIES"), 15, "#B3B3B3", anchor="end"))
    return "".join(parts) + "</g></svg>\n"


def replace_project_block(readme: str, projects: list[dict]) -> str:
    if readme.count(START) != 1 or readme.count(END) != 1 or readme.index(START) >= readme.index(END):
        raise ValueError("Project block markers missing or ambiguous. No README update made.")
    if not projects:
        block = "No public original project repositories are currently available.\n"
    else:
        rows = []
        width = "580" if len(projects) == 1 else "48%"
        for i, project in enumerate(projects, 1):
            name = project["name"]
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", name):
                raise ValueError("Unexpected GitHub repository name.")
            url = f"https://github.com/{USER}/{urllib.parse.quote(name, safe='')}"
            rows.append(f'<a href="{url}"><img src="assets/projects/card-{i}.svg" width="{width}" alt="{esc(name)} — view repository"></a>')
        block = '<p align="center">\n  ' + '\n  '.join(rows) + '\n</p>\n'
    return readme[:readme.index(START)+len(START)] + "\n" + block + readme[readme.index(END):]


def write_visuals(root: Path, data: dict) -> None:
    metrics, days, projects = normalise(data)
    readme = root / "README.md"
    updated = replace_project_block(readme.read_text(), projects)
    training = root / "training.json"
    visuals = {
        root / "assets/generated/recent.svg": recent_activity(days, data["repos"]),
        root / "assets/generated/stats.svg": stats_svg(metrics),
        root / "assets/generated/contributions.svg": calendar_svg(days),
        root / "assets/generated/snake.svg": calendar_svg(days, snake=True),
    }
    if training.exists():
        visuals[root / "assets/generated/training.svg"] = training_svg(json.loads(training.read_text()))
    for i, r in enumerate(projects, 1):
        lang = (r.get("primaryLanguage") or {}).get("name") or "Language not detected"
        visuals[root / f"assets/projects/card-{i}.svg"] = project_svg(
            r["name"], r.get("description"), lang, r["stargazerCount"],
            pushed=r.get("pushedAt"),
            topics=[t["topic"]["name"] for t in r.get("repositoryTopics", {}).get("nodes", [])])
    # Validate all SVGs and construct the README before writing anything.
    import xml.etree.ElementTree as ET
    for text in visuals.values():
        ET.fromstring(text)
    for path, value in visuals.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
    for path in (root / "assets/projects").glob("card-*.svg"):
        if path not in visuals:
            path.unlink()
    readme.write_text(updated, encoding="utf-8")


def main() -> int:
    token = os.environ.get("PROFILE_READ_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("No token found. Run this via GitHub Actions.", file=sys.stderr)
        return 1
    try:
        data = fetch(token)
        sync_training(ROOT)
        write_visuals(ROOT, data)
        print("Rendered current GitHub data. No token was stored.")
        return 0
    except (RuntimeError, ValueError, KeyError, OSError) as error:
        print(f"Profile refresh failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
