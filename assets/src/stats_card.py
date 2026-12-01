#!/usr/bin/env python3
"""Draw the GitHub stats card shown on the profile page.

The card copies github-readme-stats' stats card as the profile used it
(show_icons, hide_title, hide_rank, hide=stars, no border, transparent
background), so the page no longer depends on that project's public server,
which its owner pauses from time to time. The numbers (the labels no longer
say "last year", at the owner's request, but Total Commits and Active Repos
still cover the last year, the window GitHub's contribution data uses):

- Total Commits: commit contributions in the last year, plus my
  commits in private repositories over the same window. GitHub reports private
  work only as one "restricted" total that mixes commits with pull requests,
  issues and new repositories, so the private commits are counted separately:
  commits on each private repository's default branch that GitHub links to my
  account. (The original card left private commits out.)
- Total PRs and Total Issues: all time, private repositories included (the
  signed-in CLI sees them).
- Active Repos: repositories that received a commit, issue,
  pull request or repository contribution from me in the same window, my own
  repositories (private ones too) included. (The original card's
  "Contributed to" row counted only repositories owned by others.) The list is built from the window's
  per-repository contribution lists plus the private repositories that got a
  commit. A read-only fine-grained token (the one the daily workflow uses)
  cannot see repositories of organizations that block such tokens, even
  public ones, so the public lists are fetched with STATS_PUBLIC_TOKEN when it
  is set (the workflow passes its built-in token). The script prints how many
  repositories of each kind it counted, without their names, so a token that
  sees less shows up in the workflow log.

Usage (needs the GitHub CLI, signed in):

    python3 assets/src/stats_card.py

It writes assets/stats-light.svg and assets/stats-dark.svg. The icons are
GitHub Octicons, as on the original card.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from html import escape
from pathlib import Path
from typing import NamedTuple

QUERY = """query { viewer {
  id name login
  contributionsCollection { startedAt endedAt totalCommitContributions }
  pullRequests(first: 1) { totalCount }
  openIssues: issues(states: OPEN) { totalCount }
  closedIssues: issues(states: CLOSED) { totalCount }
} }"""

# Asked as `user(login:)`, not `viewer`, so it also works with a token that is
# not mine (the workflow's built-in token), which sees every public repository.
CONTRIBUTION_LISTS_QUERY = """query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) { contributionsCollection(from: $from, to: $to) {
    commitContributionsByRepository(maxRepositories: 100) { repository { ...Repo } }
    issueContributionsByRepository(maxRepositories: 100) { repository { ...Repo } }
    pullRequestContributionsByRepository(maxRepositories: 100) { repository { ...Repo } }
    repositoryContributions(first: 100) { nodes { repository { ...Repo } } }
  } }
}
fragment Repo on Repository { id isPrivate owner { login } }"""

PRIVATE_COMMITS_QUERY = """query($id: ID!, $since: GitTimestamp!, $until: GitTimestamp!) { viewer {
  repositories(first: 100, privacy: PRIVATE, ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]) {
    pageInfo { hasNextPage }
    nodes { id isPrivate owner { login } defaultBranchRef { target { ... on Commit {
      history(since: $since, until: $until, author: {id: $id}) { totalCount } } } } }
  }
} }"""

BY_REPOSITORY_LISTS = (
    "commitContributionsByRepository",
    "issueContributionsByRepository",
    "pullRequestContributionsByRepository",
)

# Layout constants of the original card (src/cards/stats.js, src/common/Card.js).
LINE_HEIGHT = 25
BODY_TOP = 25  # with the title hidden the body starts at the horizontal padding
ROW_LEFT = 25
ICON_SIZE = 16
LABEL_X = 25
VALUE_X = 140 + 79.01
TEXT_Y = 12.5
CARD_MIN_WIDTH = 287
ICON_COLUMN = ICON_SIZE + 1

THEMES = {
    "light": {"text": "#6b7280", "icon": "#ff5a36"},
    "dark": {"text": "#9198a1", "icon": "#ffcf5a"},
}

ICONS = {
    "commits": '<path fill-rule="evenodd" d="M1.643 3.143L.427 1.927A.25.25 0 000 2.104V5.75c0 .138.112.25.25.25h3.646a.25.25 0 00.177-.427L2.715 4.215a6.5 6.5 0 11-1.18 4.458.75.75 0 10-1.493.154 8.001 8.001 0 101.6-5.684zM7.75 4a.75.75 0 01.75.75v2.992l2.028.812a.75.75 0 01-.557 1.392l-2.5-1A.75.75 0 017 8.25v-3.5A.75.75 0 017.75 4z"/>',
    "prs": '<path fill-rule="evenodd" d="M7.177 3.073L9.573.677A.25.25 0 0110 .854v4.792a.25.25 0 01-.427.177L7.177 3.427a.25.25 0 010-.354zM3.75 2.5a.75.75 0 100 1.5.75.75 0 000-1.5zm-2.25.75a2.25 2.25 0 113 2.122v5.256a2.251 2.251 0 11-1.5 0V5.372A2.25 2.25 0 011.5 3.25zM11 2.5h-1V4h1a1 1 0 011 1v5.628a2.251 2.251 0 101.5 0V5A2.5 2.5 0 0011 2.5zm1 10.25a.75.75 0 111.5 0 .75.75 0 01-1.5 0zM3.75 12a.75.75 0 100 1.5.75.75 0 000-1.5z"/>',
    "issues": '<path fill-rule="evenodd" d="M8 1.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM0 8a8 8 0 1116 0A8 8 0 010 8zm9 3a1 1 0 11-2 0 1 1 0 012 0zm-.25-6.25a.75.75 0 00-1.5 0v3.5a.75.75 0 001.5 0v-3.5z"/>',
    "contribs": '<path fill-rule="evenodd" d="M2 2.5A2.5 2.5 0 014.5 0h8.75a.75.75 0 01.75.75v12.5a.75.75 0 01-.75.75h-2.5a.75.75 0 110-1.5h1.75v-2h-8a1 1 0 00-.714 1.7.75.75 0 01-1.072 1.05A2.495 2.495 0 012 11.5v-9zm10.5-1V9h-8c-.356 0-.694.074-1 .208V2.5a1 1 0 011-1h8zM5 12.25v3.25a.25.25 0 00.4.2l1.45-1.087a.25.25 0 01.3 0L8.6 15.7a.25.25 0 00.4-.2v-3.25a.25.25 0 00-.25-.25h-3.5a.25.25 0 00-.25.25z"/>',
}

# Per-character widths (em) the original card uses to size itself from its
# (hidden) title; characters outside the table count as the average.
CHAR_WIDTHS = [0.0] * 32 + [
    0.2796875, 0.2765625, 0.3546875, 0.5546875, 0.5546875, 0.8890625, 0.665625, 0.190625,
    0.3328125, 0.3328125, 0.3890625, 0.5828125, 0.2765625, 0.3328125, 0.2765625, 0.3015625,
    0.5546875, 0.5546875, 0.5546875, 0.5546875, 0.5546875, 0.5546875, 0.5546875, 0.5546875,
    0.5546875, 0.5546875, 0.2765625, 0.2765625, 0.584375, 0.5828125, 0.584375, 0.5546875,
    1.0140625, 0.665625, 0.665625, 0.721875, 0.721875, 0.665625, 0.609375, 0.7765625,
    0.721875, 0.2765625, 0.5, 0.665625, 0.5546875, 0.8328125, 0.721875, 0.7765625,
    0.665625, 0.7765625, 0.721875, 0.665625, 0.609375, 0.721875, 0.665625, 0.94375,
    0.665625, 0.665625, 0.609375, 0.2765625, 0.3546875, 0.2765625, 0.4765625, 0.5546875,
    0.3328125, 0.5546875, 0.5546875, 0.5, 0.5546875, 0.5546875, 0.2765625, 0.5546875,
    0.5546875, 0.221875, 0.240625, 0.5, 0.221875, 0.8328125, 0.5546875, 0.5546875,
    0.5546875, 0.5546875, 0.3328125, 0.5, 0.2765625, 0.5546875, 0.5, 0.721875,
    0.5, 0.5, 0.5, 0.3546875, 0.259375, 0.353125, 0.5890625,
]
AVERAGE_CHAR_WIDTH = 0.5279276315789471


class Stat(NamedTuple):
    key: str
    label: str
    value: int
    unit: str = ""  # written after the number, e.g. "15 repos"

    def shown(self) -> str:
        """The value as printed on the card."""
        return f"{short_number(self.value)} {self.unit}".rstrip()


def measure_text(text: str, font_size: float = 10) -> float:
    """Approximate text width in pixels, the way the original card does."""
    return sum(
        CHAR_WIDTHS[ord(c)] if ord(c) < len(CHAR_WIDTHS) else AVERAGE_CHAR_WIDTH for c in text
    ) * font_size


def short_number(value: int) -> str:
    """Format like the original card: 999 stays, 1234 becomes 1.2k."""
    if abs(value) < 1000:
        return str(value)
    return f"{round(value / 1000, 1):g}k"


def graphql(query: str, token: str | None = None, **variables: str) -> dict:
    """Run a GraphQL query through the GitHub CLI and return its data.

    `token` replaces the CLI's own credentials for this one query.
    """
    args = ["gh", "api", "graphql", "-f", f"query={query}"]
    for name, value in variables.items():
        args += ["-f", f"{name}={value}"]
    env = {**os.environ, "GH_TOKEN": token} if token else None
    result = subprocess.run(args, check=True, capture_output=True, text=True, env=env)
    return json.loads(result.stdout)["data"]


def private_commits(user_id: str, since: str, until: str) -> tuple[int, dict[str, dict]]:
    """Count my commits on private repositories' default branches in the window.

    Returns the total and the repositories (by node ID) that got at least one.
    """
    repos = graphql(PRIVATE_COMMITS_QUERY, id=user_id, since=since, until=until)["viewer"]["repositories"]
    if repos["pageInfo"]["hasNextPage"]:
        raise SystemExit("More than 100 private repositories; add paging before trusting the count.")
    total = 0
    with_commits: dict[str, dict] = {}
    for repo in repos["nodes"]:
        branch = repo["defaultBranchRef"]
        count = branch["target"]["history"]["totalCount"] if branch and "history" in branch["target"] else 0
        total += count
        if count:
            with_commits[repo["id"]] = repo
    return total, with_commits


def contributed_repositories(login: str, since: str, until: str) -> dict[str, dict]:
    """Repositories (by node ID) in the window's per-repository contribution lists.

    Uses STATS_PUBLIC_TOKEN when it is set: a fine-grained token cannot see
    repositories of organizations that block such tokens, even public ones,
    and the workflow's built-in token can.
    """
    window = graphql(
        CONTRIBUTION_LISTS_QUERY, os.environ.get("STATS_PUBLIC_TOKEN"), login=login, **{"from": since, "to": until}
    )["user"]["contributionsCollection"]
    repos: dict[str, dict] = {}
    for key in BY_REPOSITORY_LISTS:
        for entry in window[key]:
            repos[entry["repository"]["id"]] = entry["repository"]
    for node in window["repositoryContributions"]["nodes"]:
        if node["repository"]:  # null when the repository was deleted
            repos[node["repository"]["id"]] = node["repository"]
    return repos


def describe(repos: dict[str, dict], login: str) -> str:
    """How many repositories of each kind, without their names."""
    kinds: dict[str, int] = {}
    for repo in repos.values():
        kind = ("mine" if repo["owner"]["login"] == login else "others'") + (
            " private" if repo["isPrivate"] else " public"
        )
        kinds[kind] = kinds.get(kind, 0) + 1
    return ", ".join(f"{count} {kind}" for kind, count in sorted(kinds.items()))


def fetch_stats() -> tuple[str, list[Stat], str]:
    """Return the display name, the four numbers on the card and a breakdown of the repositories."""
    user = graphql(QUERY)["viewer"]
    window = user["contributionsCollection"]
    private_total, private_repos = private_commits(user["id"], window["startedAt"], window["endedAt"])
    commits = window["totalCommitContributions"] + private_total
    repos = {**contributed_repositories(user["login"], window["startedAt"], window["endedAt"]), **private_repos}
    issues = user["openIssues"]["totalCount"] + user["closedIssues"]["totalCount"]
    stats = [
        Stat("commits", "Total Commits", commits),
        Stat("prs", "Total PRs", user["pullRequests"]["totalCount"]),
        Stat("issues", "Total Issues", issues),
        Stat("contribs", "Active Repos", len(repos)),
    ]
    return user["name"] or user["login"], stats, describe(repos, user["login"])


def card_width(name: str) -> float:
    """Width of the original card with the rank hidden and icons shown."""
    title = f"{name}'{'' if name.endswith('s') else 's'} GitHub Stats"
    return max(CARD_MIN_WIDTH, 50 + measure_text(title) * 2) + ICON_COLUMN


def render(name: str, stats: list[Stat], text_color: str, icon_color: str) -> str:
    """Return the card as an SVG document."""
    width = card_width(name)
    height = 45 + (len(stats) + 1) * LINE_HEIGHT
    summary = ", ".join(f"{stat.label}: {f'{stat.value} {stat.unit}'.rstrip()}" for stat in stats)
    rows = "\n    ".join(
        f'<g transform="translate({ROW_LEFT}, {index * LINE_HEIGHT})">'
        f'<svg class="icon" viewBox="0 0 16 16" width="{ICON_SIZE}" height="{ICON_SIZE}">{ICONS[stat.key]}</svg>'
        f'<text class="stat" x="{LABEL_X}" y="{TEXT_Y}">{escape(stat.label)}:</text>'
        f'<text class="stat" x="{VALUE_X}" y="{TEXT_Y}">{escape(stat.shown())}</text></g>'
        for index, stat in enumerate(stats)
    )
    return f"""<svg width="{width:g}" height="{height}" viewBox="0 0 {width:g} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc">
  <title id="title">{escape(name)}'s GitHub stats</title>
  <desc id="desc">{escape(summary)}</desc>
  <style>
    .stat {{ font: 700 14px 'Segoe UI', Ubuntu, "Helvetica Neue", Sans-Serif; fill: {text_color}; }}
    @supports(-moz-appearance: auto) {{ .stat {{ font-size: 12px; }} }}
    .icon {{ fill: {icon_color}; }}
  </style>
  <g transform="translate(0, {BODY_TOP})">
    {rows}
  </g>
</svg>
"""


def main() -> None:
    name, stats, breakdown = fetch_stats()
    assets_dir = Path(__file__).resolve().parent.parent
    for theme, colors in THEMES.items():
        svg = render(name, stats, colors["text"], colors["icon"])
        (assets_dir / f"stats-{theme}.svg").write_text(svg, encoding="utf-8")
    for stat in stats:
        sys.stdout.write(f"{stat.label:28s} {stat.value}\n")
    sys.stdout.write(f"  repositories counted: {breakdown}\n")


if __name__ == "__main__":
    main()
