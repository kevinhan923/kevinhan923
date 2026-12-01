#!/usr/bin/env python3
"""Draw the GitHub stats card shown on the profile page.

The profile first loaded this card from github-readme-stats' public server,
which its owner pauses from time to time, so the card is drawn here instead.
Since 2026-12-01 it is a "big numbers" card in the header image's style: a
2 x 2 grid of large bold numbers (the commit count in the header's accent
colour, the others in its ink colour), each with a small accent dot and label
under it, on a transparent background. The numbers (the labels no longer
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

It writes assets/stats-light.svg and assets/stats-dark.svg.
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

# Layout: a 2 x 2 grid of big numbers, each with a dot and a label below.
CARD_WIDTH = 420
CELL_WIDTH = 205
CELL_HEIGHT = 85
LEFT = 25
NUMBER_BASELINE = 50  # measured from the top of the cell
LABEL_BASELINE = 71
NUMBER_FONT = "'Helvetica Neue', Helvetica, 'Segoe UI', Arial, sans-serif"
LABEL_FONT = "'Avenir Next', 'Helvetica Neue', 'Segoe UI', Ubuntu, sans-serif"

# Same colours as the header image (assets/src/hero-*.html).
THEMES = {
    "light": {"ink": "#0f172a", "label": "#6b7280", "accent": "#ff5a36"},
    "dark": {"ink": "#e8edf7", "label": "#8c9ab3", "accent": "#ffcf5a"},
}


class Stat(NamedTuple):
    key: str
    label: str
    value: int


def short_number(value: int) -> str:
    """999 stays, 1234 becomes 1.2k (as on the original card)."""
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


def render(name: str, stats: list[Stat], colors: dict[str, str]) -> str:
    """Return the card as an SVG document (transparent background)."""
    rows = (len(stats) + 1) // 2
    height = rows * CELL_HEIGHT
    summary = ", ".join(f"{stat.label}: {stat.value}" for stat in stats)
    cells: list[str] = []
    for index, stat in enumerate(stats):
        x = LEFT + (index % 2) * CELL_WIDTH
        y = (index // 2) * CELL_HEIGHT
        number_color = colors["accent"] if index == 0 else colors["ink"]
        cells.append(
            f'<text x="{x}" y="{y + NUMBER_BASELINE}" font-family="{NUMBER_FONT}" font-weight="700" '
            f'font-size="42" letter-spacing="-1.2" fill="{number_color}">{short_number(stat.value)}</text>'
        )
        cells.append(f'<circle cx="{x + 3}" cy="{y + LABEL_BASELINE - 4}" r="3" fill="{colors["accent"]}"/>')
        cells.append(
            f'<text x="{x + 12}" y="{y + LABEL_BASELINE}" font-family="{LABEL_FONT}" font-weight="600" '
            f'font-size="12" letter-spacing="0.6" fill="{colors["label"]}">{escape(stat.label)}</text>'
        )
    body = "\n  ".join(cells)
    return f"""<svg width="{CARD_WIDTH}" height="{height}" viewBox="0 0 {CARD_WIDTH} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc">
  <title id="title">{escape(name)}'s GitHub stats</title>
  <desc id="desc">{escape(summary)}</desc>
  {body}
</svg>
"""


def main() -> None:
    name, stats, breakdown = fetch_stats()
    assets_dir = Path(__file__).resolve().parent.parent
    for theme, colors in THEMES.items():
        (assets_dir / f"stats-{theme}.svg").write_text(render(name, stats, colors), encoding="utf-8")
    for stat in stats:
        sys.stdout.write(f"{stat.label:28s} {stat.value}\n")
    sys.stdout.write(f"  repositories counted: {breakdown}\n")


if __name__ == "__main__":
    main()
