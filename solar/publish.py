"""Generate the GitHub profile and a local image-mode preview."""
from argparse import ArgumentParser
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree

from .cards import BADGE_THRESHOLDS, load_logos, render_card
from .city import render_city
from .data import APIError, DataClient, GITHUB, LOGIN, atomic_write, collect, feeds, load_jsonc, save_state, weather_location
from .orbits import is_project, project_excluded, render_orbits
from .village import render_village


IST = timezone(timedelta(hours=5, minutes=30), 'IST')
ROOT = Path(__file__).resolve().parents[1]
STATE = 'data/solar-state.json'
PRIVATE_CACHE = 'data/solar-weather.local.json'
PRIVATE_CONFIG = 'world.private.jsonc'
IMAGE_DIR = 'assets/solar'
CARD_FILE = re.compile(r'learning-\d{2,}\.svg\Z')
REPO_LINK = re.compile(r'([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)\Z')


def load_world(public, local, secret):
    keys = ('latitude', 'longitude', 'routine_seed')
    try:
        private = load_jsonc(local) if local.is_file() else {}
        env = json.loads(secret) if secret else {}
        if any(not isinstance(source, dict) or set(source) - set(keys) for source in (private, env)):
            raise ValueError
        merged = {**private, **env}
        if bool('latitude' in merged) != bool('longitude' in merged):
            raise ValueError
        for key, limit in (('latitude', 90), ('longitude', 180)):
            if key in merged and (type(merged[key]) not in (int, float) or not -limit <= merged[key] <= limit):
                raise ValueError
        if 'routine_seed' in merged and type(merged['routine_seed']) not in (int, str):
            raise ValueError
    except (OSError, TypeError, ValueError):
        raise ValueError('invalid private world configuration') from None
    return {**{key: value for key, value in public.items() if key not in (*keys, 'location')}, **merged}


def public_snapshot(state):
    result = {key: value for key, value in state.items() if key not in ('weather', 'weather_location')}
    if 'status' in result:
        result['status'] = {key: value for key, value in result['status'].items() if key != 'weather'}
    return result


def _text(value):
    return ' '.join(value.split()) if isinstance(value, str) else ''


def resolve_username(config, old, client, offline):
    name = config.get('username') or os.environ.get('SOLAR_GITHUB_USERNAME')
    if not name and not offline and client.token:
        try:
            identity, _ = client.request(GITHUB + '/user')
            name = identity.get('login') if isinstance(identity, dict) else None
        except APIError:
            pass
    if not name and not offline:
        try:
            result = subprocess.run(['gh', 'api', '--hostname', 'github.com', 'user', '--jq', '.login'],
                                    capture_output=True, text=True, timeout=12, check=True)
            name = result.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    name = name or old.get('username')
    if not isinstance(name, str) or not LOGIN.fullmatch(name):
        raise ValueError('no valid GitHub account; authenticate with gh or set username in config.jsonc')
    return name


def _markdown(text):
    return re.sub(r"[\\`*_{}\[\]()!|#~]", lambda m: f'&#{ord(m[0])};', escape(text, quote=False))


def _https(url):
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 for c in url):
        return ''
    try:
        parts = urlsplit(url)
        if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password or '\\' in url:
            return ''
    except ValueError:
        return ''
    return quote(url, safe=':/?#[]@!$&*+,;=%-._~')


def _study_links(card, config):
    result = {}
    for name in card.get('repositories') or []:
        name = _text(name)
        match = REPO_LINK.fullmatch(name)
        if match and all(piece not in ('.', '..') for piece in match.groups()) and not project_excluded(config, name):
            result[name] = 'https://github.com/' + name
    for item in card.get('resources') or []:
        if isinstance(item, dict) and (label := _text(item.get('label'))) and (url := _https(item.get('url'))):
            github_repo = urlsplit(url).path.strip('/') if urlsplit(url).hostname == 'github.com' else ''
            if not REPO_LINK.fullmatch(github_repo) or not project_excluded(config, github_repo):
                result[label] = url
    return result


def build_outputs(config, learning, world, data, logos, now):
    username = config['username']
    if not isinstance(username, str) or not LOGIN.fullmatch(username):
        raise ValueError('invalid GitHub username')
    profile, repos = data.get('profile', {}), data.get('repos', [])
    stats_status = data.get('status', {})
    repos = sorted(repos, key=lambda r: r['name'].casefold())
    bio = _text(config.get('bio')) or _text(profile.get('bio'))
    headline = _text(config.get('headline'))
    display_name = _text(profile.get('name'))
    descriptions = [_text(item) for item in config.get('descriptions') or []]
    interests = [item for value in config.get('interests') or [] if (item := _text(value))]
    links = {}
    instagram = _text(config.get('instagram')).lstrip('@')
    if re.fullmatch(r'[A-Za-z0-9_.]{1,30}', instagram):
        links['Instagram @' + instagram] = 'https://www.instagram.com/' + instagram + '/'
    blog = _https(_text(profile.get('blog')))
    if blog:
        links['Website'] = blog
    for entry in config.get('links') or []:
        if isinstance(entry, dict) and (label := _text(entry.get('label'))) and (url := _https(entry.get('url'))):
            links[label] = url
    figures = {}
    for key, label in (('public_repos', 'Public repositories'), ('followers', 'Followers'), ('following', 'Following')):
        if type(profile.get(key)) is int:
            figures[label] = profile[key]
    if stats_status.get('repos') in ('live', 'cached') or repos:
        figures['Stars across public repositories'] = sum(r.get('stargazers_count', 0) for r in repos)
        figures['Forks across public repositories'] = sum(r.get('forks_count', 0) for r in repos)

    repo_links = {r['name']: url for r in repos
                  if is_project(config, r) and (url := _https(r.get('html_url')))}
    notes = []
    for title, key in (('Profile stats', 'profile'), ('Repository list', 'repos'), ('Activity comets', 'events')):
        if stats_status.get(key) in ('cached', 'unavailable'):
            notes.append(f'{title}: {stats_status[key]}')

    md = ['# SOLAR PROFILE · @' + username]
    html = [f'<header><p class="kicker">POCKET WORLD · ORBITAL ATLAS</p><h1>SOLAR PROFILE <span>@{username}</span></h1>']
    for text in (display_name if display_name.casefold() != username.casefold() else '', headline, bio, *descriptions):
        if text:
            md.extend(('', _markdown(text)))
            html.append('<p>' + escape(text) + '</p>')
    html.append('</header>')
    if interests:
        md.extend(('', 'Technical interests: ' + ' · '.join(map(_markdown, interests))))
        html.append('<p class="details"><strong>Technical interests</strong> · ' + ' · '.join(map(escape, interests)) + '</p>')

    def append_links(items):
        if items:
            md.extend(('', ' · '.join(f'[{_markdown(label)}]({url})' for label, url in items.items())))
            html.append('<p class="links">' + ' · '.join(f'<a href="{escape(url)}">{escape(label)}</a>' for label, url in items.items()) + '</p>')

    def heading(level, title):
        md.extend(('', '#' * level + ' ' + _markdown(title)))
        html.append(f'<h{level}>{escape(title)}</h{level}>')

    outputs = {}

    def store_image(name, svg):
        ElementTree.fromstring(svg)
        path = f'{IMAGE_DIR}/{name}.svg'
        # Optional SVG layers can leave whitespace-only template lines.
        outputs[path] = '\n'.join(line for line in svg.splitlines() if line.strip()) + '\n'
        return path

    def image(name, alt, svg):
        path = store_image(name, svg)
        md.extend(('', f'![{_markdown(alt)}]({path})'))
        html.append(f'<img src="{path}" alt="{escape(alt)}">')

    append_links(links)
    heading(2, 'Countryside')
    image('village', 'Animated pixel-art countryside with a hillside house and roadside bus stop',
          render_village(world, data.get('weather'), now.astimezone(IST), username, bio))
    heading(2, 'Solar system')
    image('orbits', 'Animated repository planets, language satellites, streak stars and an occasional activity comet',
          render_orbits(config, repos, profile, data.get('activity', {}), data.get('avatar', ''), logos))
    append_links(repo_links)
    if figures:
        heading(2, 'GitHub stats')
        stats = ' · '.join(f'{label}: {value:,}' for label, value in figures.items())
        md.extend(('', stats))
        html.append('<p class="details">' + escape(stats) + '</p>')
    if notes:
        md.extend(('', 'Data status · ' + ' · '.join(notes)))
        html.append('<p class="details">Data status · ' + escape(' · '.join(notes)) + '</p>')
    history = data.get('contribution_years') or {}
    if history:
        today = now.astimezone(timezone.utc).date()
        try:
            created = date.fromisoformat(profile['created_at'][:10])
        except (KeyError, TypeError, ValueError):
            created = date(min(map(int, history)), 1, 1)
        years = list(range(min(created.year, today.year), today.year + 1))
        heading(2, 'Contribution City')
        image(f'city-{today.year}', _city_alt(today.year), render_city(today.year, history.get(str(today.year), {}), created, today))
        md.extend(('', CITY_DESCRIPTION, '', _city_nav(years, today.year, lambda year: f'{IMAGE_DIR}/city-{year}.md')))
        html.extend((f'<p class="details">{CITY_DESCRIPTION}</p>', _city_nav(years, today.year, _city_preview_name, html=True)))
        for year in years:
            name = f'city-{year}'
            alt = _city_alt(year)
            if year != today.year:
                store_image(name, render_city(year, history.get(str(year), {}), created, date(year, 12, 31)))
            nav_md = _city_nav(years, year, lambda other: f'city-{other}.md')
            outputs[f'{IMAGE_DIR}/{name}.md'] = (f'# Contribution City · {year}\n\n[Back to profile](../../README.md) · {nav_md}'
                                                 f'\n\n![{alt}]({name}.svg)\n\n{CITY_DESCRIPTION}\n')
            nav_html = _city_nav(years, year, _city_preview_name, html=True)
            outputs[_city_preview_name(year)] = (PREVIEW_HEAD + f'<h1>Contribution City · {year}</h1>'
                                                  '<p><a href="preview.html">Back to profile</a></p>' + nav_html
                                                  + f'<img src="{IMAGE_DIR}/{name}.svg" alt="{alt}">'
                                                  f'<p class="details">{CITY_DESCRIPTION}</p>\n</main></body></html>\n')
    cards = [card for card in (learning.get('cards') or []) if isinstance(card, dict) and _text(card.get('title'))]
    if cards:
        heading(2, 'STUDY')
        html.append('<section class="study-grid" aria-label="Study cards">')
        for i, card in enumerate(cards, 1):
            title = _text(card['title'])
            # Links inside an SVG used as an image are inert. Keep the real links
            # inside the card by continuing the artwork's open bottom edge in HTML.
            links = ' · '.join(f'<a href="{escape(url)}">{escape(label)}</a>'
                               for label, url in _study_links(card, config).items())
            svg = render_card(card, logos.get(_text(card.get('language')), ''),
                              learning.get('badge_thresholds', BADGE_THRESHOLDS), has_links=bool(links))
            path = store_image(f'learning-{i:02}', svg)
            card_image = f'<img src="{path}" alt="Study card: {escape(title)}">'
            md_links = f'<br>{links}' if links else ''
            html_links = f'<div class="study-links">{links}</div>' if links else ''
            md.extend(('', f'<table><tr><td><strong>{escape(title)}</strong><br>{card_image}{md_links}</td></tr></table>'))
            html.append(f'<article class="study-card"><h3>{escape(title)}</h3>{card_image}{html_links}</article>')
        html.append('</section>')
    credits = {'Open-Meteo': 'https://open-meteo.com/', 'GitHub': 'https://github.com/' + username}
    md.extend(('', 'Credits: ' + ' · '.join(f'[{name}]({url})' for name, url in credits.items()) +
               ' · [Asset credits](assets/solar-logos/PROVENANCE.md)'))
    html.append('<footer>Credits: <a href="https://open-meteo.com/">Open-Meteo</a> · GitHub · '
                '<a href="assets/solar-logos/PROVENANCE.md">Asset credits</a></footer>')
    outputs['README.md'] = '\n'.join(md) + '\n'
    outputs['preview.html'] = PREVIEW_HEAD + '\n'.join(html) + '\n</main></body></html>\n'
    return outputs


CITY_DESCRIPTION = ('One plot per day: seven weekday rows and one column per week. Taller, brighter green towers show more contributions. '
                    'Empty gray plots had zero; dark plots are unavailable or outside the tracked dates. '
                    'Tower heights are compressed on unusually active days.')


def _city_alt(year):
    return f'{year} Contribution City: isometric pixel-art GitHub activity calendar'


def _city_preview_name(year):
    return f'preview-city-{year}.html'


def _city_nav(years, year, path, *, html=False):
    links = []
    if year > years[0]:
        links.append((f'← Previous: {year - 1}', path(year - 1)))
    if year < years[-1]:
        links.append((f'Next: {year + 1} →', path(year + 1)))
    if not html:
        return ' · '.join(f'[{label}]({url})' for label, url in links) or f'{year} is the first year.'
    if not links:
        return ''
    return '<nav aria-label="Contribution years" class="city-nav">' + ''.join(
        f'<a href="{url}">{label}</a>' for label, url in links) + '</nav>'


PREVIEW_HEAD = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SOLAR PROFILE — Local preview</title><style>
:root{color-scheme:dark;--bg:#101324;--card:#191e36;--edge:#373f62;--text:#f4ecd9;--accent:#8fe3d4;--gold:#ffd895}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 system-ui,sans-serif}
main{max-width:1010px;margin:auto;padding:28px 20px 45px}header{background:var(--card);border:1px solid var(--edge);border-left:5px solid var(--accent);padding:18px 22px}
h1,h2,h3,.kicker{font-family:ui-monospace,Consolas,monospace}h1{margin:0;font-size:clamp(22px,5vw,40px);line-height:1.2}h1 span{color:var(--gold);font-size:.53em;white-space:nowrap}.kicker{color:var(--accent);font-size:12px;letter-spacing:.15em;margin:0 0 8px}header p:last-child{margin-bottom:0}
h2{padding-top:14px;border-top:1px solid var(--edge);color:var(--gold);line-height:1.2;margin:30px 0 12px}h3{margin:0 0 7px}img{display:block;max-width:100%;height:auto;border:1px solid var(--edge)}a,header,.study-card{overflow-wrap:anywhere}a{color:var(--accent)}.details,.links,footer{color:#d1d8ec}footer{margin-top:28px;font-size:13px}
.study-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;align-items:start}.study-card{min-width:0;border:2px solid var(--edge);background:var(--card);padding:10px}.study-card img{width:100%;border:0}.study-links{margin:-1px .714% 0;padding:1px 3.6% 10px;background:#10192d;border:solid #3d527a;border-width:0 3px 3px;border-radius:0 0 4px 4px}
.city-nav{display:flex;flex-wrap:wrap;gap:8px 16px;margin:10px 0}
@media(max-width:660px){main{padding:14px 10px 26px}header{padding:12px}h1 span{white-space:normal}.study-grid{grid-template-columns:minmax(0,1fr)}.study-card{padding:7px}}
</style></head><body><main>
'''


def publish(root, outputs, include_preview=True):
    undo = {}
    try:
        for file, contents in outputs.items():
            if file.endswith('.html') and not include_preview:
                continue
            path = root / file
            payload = contents.encode('utf-8')
            old = path.read_bytes() if path.exists() else None
            if old != payload:
                atomic_write(path, payload)
                undo[path] = old
        for path in (root / IMAGE_DIR).glob('learning-*.svg'):
            if CARD_FILE.fullmatch(path.name) and path.relative_to(root).as_posix() not in outputs:
                old = path.read_bytes()
                path.unlink()
                undo[path] = old
    except OSError:
        for path, old in reversed(list(undo.items())):
            if old is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, old)
        raise


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true', help='use the existing snapshot without network access')
    parser.add_argument('--no-preview', action='store_true', help='skip writing the local HTML preview')
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    try:
        config, learning, world = (load_jsonc(ROOT / filename) for filename in ('config.jsonc', 'learn_config.jsonc', 'world_config.jsonc'))
        world = load_world(world, ROOT / PRIVATE_CONFIG, os.environ.get('SOLAR_WORLD_PRIVATE', ''))
        path = ROOT / STATE
        try:
            old = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
            if not isinstance(old, dict):
                raise ValueError('not an object')
        except (OSError, ValueError):
            if args.offline:
                raise ValueError('snapshot unreadable; run an online update') from None
            print('Warning: ignored invalid snapshot', file=sys.stderr)
            old = {}
        token = os.environ.get('SOLAR_GITHUB_TOKEN') or os.environ.get('GH_TOKEN', '')
        client = DataClient(token)
        config['username'] = resolve_username(config, old, client, args.offline)
        original_snapshot = dict(old)
        weather_path = ROOT / PRIVATE_CACHE
        try:
            cached_weather = json.loads(weather_path.read_text(encoding='utf-8')) if weather_path.is_file() else {}
            if isinstance(cached_weather, dict) and all(key in cached_weather for key in ('weather', 'weather_location')):
                old.update({key: cached_weather[key] for key in ('weather', 'weather_location')})
        except (OSError, ValueError):
            print('Warning: ignored invalid local weather cache', file=sys.stderr)
        if 'weather' in old and old.get('weather_location') != weather_location(world):
            old.pop('weather')
        if args.offline:
            if not old.get('profile') or old.get('username', '').casefold() != config['username'].casefold():
                raise ValueError('no matching saved profile; run an online update first')
            state = {**old, 'status': {k: 'cached' if v == 'live' else v for k, v in old.get('status', {}).items()}}
        else:
            state, warnings = collect(client, config, world, old, now)
            for warning in warnings:
                print('Warning: ' + warning, file=sys.stderr)
            if not state.get('profile'):
                raise ValueError('no matching profile could be retrieved or recovered; retained existing publication')
        logos = load_logos(ROOT / 'assets/solar-logos', config.get('logos') or {})
        data = feeds(state, now)
        outputs = build_outputs(config, learning, world, data, logos, now)
        village_path = f'{IMAGE_DIR}/village.svg'
        if (not args.offline and not data['weather'] and (ROOT / village_path).is_file()
                and original_snapshot.get('username', '').casefold() == config['username'].casefold()):
            outputs.pop(village_path)
            print('Warning: retained the last village scene while weather was unavailable', file=sys.stderr)
        publish(ROOT, outputs, not args.no_preview)
        if not args.offline:
            public = public_snapshot(state)
            if public != original_snapshot:
                save_state(path, public)
            if 'weather' in state:
                save_state(weather_path, {key: state[key] for key in ('weather', 'weather_location')})
        print(f'Built {sum(name.endswith(".svg") for name in outputs)} SVGs; {len(logos)} logos; {len(data["repos"])} public repos.')
        print('Feed status: ' + ', '.join(f'{k}={v}' for k, v in data['status'].items()))
    except (APIError, ElementTree.ParseError, KeyError, OSError, TypeError, ValueError) as error:
        print(f'Build failed: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
