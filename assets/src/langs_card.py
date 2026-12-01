#!/usr/bin/env python3
"""Draw the languages card shown on the profile page.

The card copies the compact layout of github-readme-stats' top-languages
card, but it counts every repository the signed-in user owns, private ones
included. GitHub's own per-repository language sizes are summed, so the
numbers match what GitHub shows on each repository's language bar.

Usage (needs the GitHub CLI, signed in):

    python3 assets/src/langs_card.py --exclude-repo NAME --hide TeX --hide "BibTeX Style"

It writes assets/langs-light.svg and assets/langs-dark.svg.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

QUERY = """query { viewer { repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
  nodes { id name languages(first: 30, orderBy: {field: SIZE, direction: DESC}) {
    edges { size node { name color } } } } } } }"""

CARD_WIDTH = 300
PADDING = 25
BAR_WIDTH = CARD_WIDTH - 2 * PADDING
BAR_HEIGHT = 8
ROW_HEIGHT = 25
BASE_HEIGHT = 60  # bar, padding and spacing; matches the card being copied
COLUMN_WIDTH = 150
FALLBACK_COLOR = "#858585"
TEXT_COLORS = {"light": "#6b7280", "dark": "#9198a1"}


class Language(NamedTuple):
    name: str
    percent: float
    color: str


def fetch_language_sizes(excluded_repos: set[str], hidden_languages: set[str]) -> dict[str, tuple[int, str]]:
    """Return {language: (bytes, color)} summed over the owner's repositories."""
    result = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={QUERY}"],
        check=True, capture_output=True, text=True,
    )
    repos = json.loads(result.stdout)["data"]["viewer"]["repositories"]["nodes"]
    totals: dict[str, tuple[int, str]] = {}
    for repo in repos:
        if repo["name"] in excluded_repos or repo["id"] in excluded_repos:
            continue
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in hidden_languages:
                continue
            size_so_far = totals.get(name, (0, ""))[0]
            totals[name] = (size_so_far + edge["size"], edge["node"]["color"] or FALLBACK_COLOR)
    return totals


def top_languages(totals: dict[str, tuple[int, str]], count: int) -> list[Language]:
    """Return the largest languages, with percentages that sum to 100."""
    ranked = sorted(totals.items(), key=lambda item: -item[1][0])[:count]
    shown_total = sum(size for _, (size, _) in ranked)
    if shown_total == 0:
        raise SystemExit("No language data found; nothing to draw.")
    return [Language(name, 100 * size / shown_total, color) for name, (size, color) in ranked]


def render(languages: list[Language], text_color: str) -> str:
    """Return the card as an SVG document."""
    rows = (len(languages) + 1) // 2
    height = BASE_HEIGHT + rows * ROW_HEIGHT
    summary = ", ".join(f"{language.name} {language.percent:.1f}%" for language in languages)

    bar_parts: list[str] = []
    offset = 0.0
    for language in languages:
        width = BAR_WIDTH * language.percent / 100
        bar_parts.append(
            f'<rect mask="url(#bar)" x="{offset:.2f}" y="0" width="{width:.2f}" '
            f'height="{BAR_HEIGHT}" fill="{language.color}"/>'
        )
        offset += width

    legend_parts: list[str] = []
    for index, language in enumerate(languages):
        column, row = divmod(index, rows)
        legend_parts.append(
            f'<g transform="translate({column * COLUMN_WIDTH}, {row * ROW_HEIGHT})">'
            f'<circle cx="5" cy="6" r="5" fill="{language.color}"/>'
            f'<text x="15" y="10.5" class="name">{language.name} {language.percent:.2f}%</text></g>'
        )

    bar = "\n    ".join(bar_parts)
    legend = "\n      ".join(legend_parts)
    return f"""<svg width="{CARD_WIDTH}" height="{height}" viewBox="0 0 {CARD_WIDTH} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title">
  <title id="title">Languages across my repositories: {summary}</title>
  <style>.name {{ font: 400 12.5px "Segoe UI", Ubuntu, Sans-Serif; fill: {text_color}; }}</style>
  <g transform="translate({PADDING}, {PADDING})">
    <mask id="bar"><rect x="0" y="0" width="{BAR_WIDTH}" height="{BAR_HEIGHT}" fill="white" rx="5"/></mask>
    {bar}
    <g transform="translate(0, {ROW_HEIGHT})">
      {legend}
    </g>
  </g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Draw the languages card shown on the profile page.")
    parser.add_argument(
        "--exclude-repo", action="append", default=[],
        help="repository to leave out, by name or by GraphQL node ID (repeatable); "
        "the ID keeps a private repository's name out of public files and logs",
    )
    parser.add_argument("--hide", action="append", default=[], help="language to leave out (repeatable)")
    parser.add_argument("--count", type=int, default=7, help="how many languages to show")
    args = parser.parse_args()

    totals = fetch_language_sizes(set(args.exclude_repo), set(args.hide))
    languages = top_languages(totals, args.count)
    assets_dir = Path(__file__).resolve().parent.parent
    for theme, text_color in TEXT_COLORS.items():
        (assets_dir / f"langs-{theme}.svg").write_text(render(languages, text_color), encoding="utf-8")
    for language in languages:
        sys.stdout.write(f"{language.name:12s} {language.percent:6.2f}%\n")


if __name__ == "__main__":
    main()
