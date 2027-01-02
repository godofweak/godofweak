# Install and maintain SOLAR PROFILE

Python 3.11+ and Git are sufficient; there are no Python packages to install. Preview the included `preview.html` offline. To rebuild from PowerShell:

```powershell
.\install.ps1 -Refresh -OpenPreview
# Alternative: use the package's existing snapshot (no network).
.\install.ps1 -Offline -OpenPreview
```

To prepare a clean clone of `godofweak/godofweak`, run `./install.ps1 -RepositoryPath <clone> -WhatIf` first, then repeat without `-WhatIf`. The installer verifies `origin`, refuses conflicting existing files, checks the README backup stored in the clone's Git directory, and copies files locally. It does not stage, commit, push, change repository settings, or install dependencies. The delivered archive also contains the original README in `backup/`. Review `git status --short` and the local diff before any approved publication.

## Customize

- `config.jsonc`: bio override, technical interests, links, major and minor repositories, planet cap and custom logo mapping. `exclude_repos` accepts case-insensitive names or `owner/name`; excluded projects don't get planets, satellites, or listing links. This does not change account statistics or the contribution streak.
- `learn_config.jsonc`: manually set `progress` (0–100), `description`, `topics`, `repositories`, HTTPS `resources` and `badge_thresholds`. Defaults are `[0, 20, 40, 60, 80]`, in order from Copper to Platinum. Zero is not an assessment. Empty items aren't shown; `null` hides the progress bar and badge. Links are part of the containing card, not inside the inert SVG image.
- `world_config.jsonc`: public decorative settings. Trivandrum city-center weather is the default. If you need to override it, put `latitude` and `longitude` (together) or a `routine_seed` in the ignored `world.private.jsonc`. For Actions, use strict JSON in the `SOLAR_WORLD_PRIVATE` secret. Never add exact location or real itinerary data to the repo; the village is fictional.
- For custom logos, run `./install.ps1 -ImportLogo 'C:\path\logo.svg' -Language 'My Language'`. Add the printed mapping under `logos` in `config.jsonc`; the command won't rewrite comments or overwrite existing art. SVG scripts, external references, styles, unsafe markup and paths outside the logo directory are refused. Preserve upstream permissions.

## Commands and behavior

```powershell
python -B -m unittest discover -s tests
python -B -m solar.publish
python -B -m solar.publish --offline
```

When `username` is unset, local online builds resolve the authenticated GitHub account and use the last matching snapshot as a fallback. Actions uses the repository owner; offline builds use the packaged account. The renderer writes `README.md`, `assets/solar/`, local `preview.html`, the public `data/solar-state.json` snapshot and an ignored local weather cache. SVGs embed the avatar and logos. The README uses relative images; no JavaScript, GitHub Pages or CDN is required.

Repository and language statistics come from paginated public GitHub REST responses. The streak counts consecutive nonempty days visible on the public contribution calendar, using GitHub calendar dates and a one-day grace period if today is incomplete. It does not use event counts, goals, private repository data, or invented contributions. If the public calendar markup changes, the renderer labels the last known streak as cached instead of guessing. Comets come from recent public events only. Open-Meteo data drives scene effects without exposing measurements or timestamps. Its local last-good cache is omitted from the ZIP and never committed; a new runner with a weather outage won't invent an effect. Personal tokens are unnecessary; use a process-only `SOLAR_GITHUB_TOKEN` if higher REST limits are needed.

After approval and publication to the default branch, the workflow runs hourly, more often around fictional transitions, or on manual dispatch. The daily routine uses IST at generation time; passive README images cannot consult a viewer clock, and GitHub may delay jobs or cache images. The token can publish only the staged README, generated SVGs, and public snapshot. Branch rules may prevent bot commits; verify a manual run after publication. Do not weaken branch protections for this project.

Contribution City defaults to the current year. Previous/next links open companion Markdown pages on GitHub and offline HTML pages in the preview. It reads the same public calendar as the streak, using exact daily counts where available. Completed years stay in the public snapshot; the current year refreshes each run. Missing data is not shown as zero. Floors scale one-for-one through eight contributions, then use a compressed scale.

Original code and artwork are MIT; bundled marks have separate terms in `assets/solar-logos/PROVENANCE.md`.
