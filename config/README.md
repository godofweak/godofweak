# Configure SOLAR PROFILE

## Quick start

1. Edit [`profile.jsonc`](profile.jsonc) to change the public headline, bio, interests or links. Leave `username` as `null` to detect your account. `personal_info` takes public label–value pairs, such as `"Focus": "Embedded systems"`; set `current_activity` to `""` to hide that line.
2. Use [`repos.jsonc`](repos.jsonc) to prioritize or exclude repository planets, [`study.jsonc`](study.jsonc) to set study progress manually, and [`world.jsonc`](world.jsonc) to adjust the fictional village.
3. Use [`appearance.jsonc`](appearance.jsonc) to switch themes, tune colors or animation, reorder sections, or turn off features. Keep all four names in `section_order`; use `features` to hide a section.
4. From the project root, run `python -B -m solar.publish --offline`. This rebuilds the local preview and other generated files using the saved snapshot, without fetching or publishing. Open `preview.html` and review your changes.

The JSONC files contain examples beside each setting. Keep keys and strings in double quotes. Comments and trailing commas are allowed in these files.

Run `python -B -m solar.publish --check-config` if you only want to validate settings and logos without building anything.

## Keep private data out of public files

Everything in the five public configurations can be tracked by Git or shown in generated output. Don't add tokens, exact locations, or real itineraries to them. Village schedules are fictional.

For optional weather coordinates or a routine seed, create `config/world.private.jsonc` locally. It's ignored by Git; don't force-add it. For CI, use the `SOLAR_WORLD_PRIVATE` Actions secret and supply a strict JSON object (no comments or trailing commas). Both accept only `latitude` and `longitude` as a numeric pair (latitude −90 to 90, longitude −180 to 180) and an optional integer or string `routine_seed`. You can supply the seed alone or leave all overrides unset. Don't put credentials in the file or secret.

## Add a custom logo

Use an SVG or PNG you have permission to include. From the project root in PowerShell:

```powershell
.\install.ps1 -ImportLogo 'C:\path\logo.svg' -Language 'My Language'
```

The importer validates the image and copies it to `assets/solar-logos/custom/` without overwriting files. Paste the printed entry into `logos` in [`study.jsonc`](study.jsonc):

```jsonc
"logos": {
  "My Language": "custom/logo.svg"
}
```

Use the same name as a study card's `language` or the language GitHub reports for a repository. Paths are relative to `assets/solar-logos/`; remote URLs, unsafe SVG content and paths outside that directory are rejected. Keep attribution with the art; see [logo provenance](../assets/solar-logos/PROVENANCE.md).