# Source of the profile header

`hero-light.html` and `hero-dark.html` are the pages the two header images are rendered from. Each one is self-contained: the dotted map is inline SVG, and the text uses macOS system typefaces (Helvetica Neue, Avenir Next).

To change the header, edit both HTML files, then render each one to `assets/hero-light.png` and `assets/hero-dark.png` at 800 x 370 CSS pixels, 2x scale:

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars \
  --force-device-scale-factor=2 --default-background-color=00000000 \
  --window-size=800,370 --screenshot=assets/hero-light.png "file://$PWD/assets/src/hero-light.html"
```

Run the same command with `hero-dark` for the dark-mode image.

The land outline comes from Natural Earth (public domain), through the `world-atlas` package.

# Source of the languages card

`langs_card.py` draws `assets/langs-light.svg` and `assets/langs-dark.svg`, the card next to the activity numbers. It copies the compact layout of the github-readme-stats top-languages card, but it adds up GitHub's language sizes over every repository I own, private ones included. The public card service can only see public repositories.

To refresh the card, run this with the GitHub CLI signed in, then add 1 to the `?v=N` on the two card URLs in the profile README:

```bash
python3 assets/src/langs_card.py --exclude-repo NAME --hide TeX --hide "BibTeX Style"
```

`--exclude-repo` leaves out a repository whose files are mostly not my own code, such as a mirror of other websites. It takes the repository's name or its GraphQL node ID (`gh api repos/OWNER/NAME --jq .node_id`); public files such as the workflow use the ID, so a private repository's name never appears here. `--hide` leaves out a language; TeX and BibTeX style files are hidden because they come from papers, not programs.

# Source of the stats card

`stats_card.py` draws `assets/stats-light.svg` and `assets/stats-dark.svg`, the activity numbers on the left. The profile used to load this card from the public github-readme-stats server, which its owner pauses from time to time (it answers `503 DEPLOYMENT_PAUSED`, and the profile then shows a broken image). The script first copied that card's layout and icons; since 2026-12-01 it draws its own design instead, matching the header image: the four numbers are spelled in dots (lit dots in the header's ink colour, near-black in light mode and near-white in dark mode, unlit dots faint like the dotted map) in a 2 x 2 grid with a small label under each, on a transparent background. The counting still follows the original card, so the page no longer depends on the server. Two differences: the last row, Active Repos (the original card's "Contributed to"), also counts my own repositories, private ones included (the original card counted only other people's repositories), and Total Commits also counts my commits in private repositories, which the original card left out. Total PRs and Total Issues include private repositories as well. GitHub reports private work only as one total that mixes commits with pull requests, issues and new repositories, so the script counts the private commits itself, on each private repository's default branch, over the same one-year window. The card's labels do not say "last year", but Total Commits and Active Repos still count only the last year; Total PRs and Total Issues are all time.

To refresh the card by hand, run this with the GitHub CLI signed in, then add 1 to the `?v=N` on the two card URLs in the profile README:

```bash
python3 assets/src/stats_card.py
```

# Daily refresh

`.github/workflows/refresh-cards.yml` runs both scripts every day at 09:17 UTC (and on demand from the Actions tab) and commits the four SVG files when a number changed. The commits come from `github-actions[bot]`, so they do not add to my own commit count. The `?v=N` on the card URLs does not need to change for these: raw.githubusercontent.com lets browsers keep a file for 5 minutes, so the new numbers show up within minutes. Pull before editing locally, because the bot pushes to `main`.

The job needs one repository secret, `CARDS_TOKEN`, because the built-in Actions token cannot see private repositories or my contribution counts. It is a fine-grained personal access token with:

- Resource owner: my account. Repository access: All repositories.
- Repository permissions, all read-only: Metadata, Contents, Issues, Pull requests. No account permissions.
- The longest expiration offered. When it expires the job fails, GitHub emails me, and the cards keep their last numbers until a new token is saved.

A fine-grained token cannot see the repositories of an organization that blocks such tokens, even public ones, so with it alone the repository count came out at 12 instead of 15. The workflow therefore also passes its built-in token as `STATS_PUBLIC_TOKEN`, and `stats_card.py` uses that one for the public contribution lists. Each run prints how many repositories of each kind it counted (no names), so the log shows if a token starts seeing less.

Create it at GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens, then store it with `gh secret set CARDS_TOKEN --repo kevinhan923/kevinhan923` (it asks for the value; paste it there) or under the repository's Settings → Secrets and variables → Actions.
