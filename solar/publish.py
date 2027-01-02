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
from .configuration import load_configs, normalize_appearance
from .data import APIError, DataClient, GITHUB, LOGIN, atomic_write, collect, feeds, load_jsonc, save_state, weather_location
from .orbits import is_project, project_excluded, render_orbits
from .panels import PANEL_WIDTH, render_button, render_identity, render_panel
from .village import _is_meal, render_village
from .village_routine import activity_at


IST = timezone(timedelta(hours=5, minutes=30), 'IST')
ROOT = Path(__file__).resolve().parents[1]
STATE = 'data/solar-state.json'
PRIVATE_CACHE = 'data/solar-weather.local.json'
PRIVATE_CONFIG = 'config/world.private.jsonc'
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
        raise ValueError('no valid GitHub account; authenticate with gh or set username in config/profile.jsonc')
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


def _unique_lines(values, exclude=()):
    seen = {text.casefold() for text in exclude}
    result = []
    for value in values:
        text = _text(value)
        if text and text.casefold() not in seen:
            result.append(text)
            seen.add(text.casefold())
    return result


def _profile_activity(config, world, now):
    if label := _text(config.get('current_activity')):
        return label
    if not world.get('activities', True):
        return ''
    local_time = now.astimezone(IST)
    state = activity_at(local_time, world.get('routine_seed'), _is_meal(world, local_time.hour))
    label = {'sleep': 'Resting', 'departure': 'Went to College', 'away': 'Went to College',
             'return': 'Heading home', 'tv': 'Watching TV'}.get(state, state.capitalize())
    return f'Illustrated activity: {label}'


def _scale_motion(root, speed):
    for node in root.iter():
        if node.tag.rsplit('}', 1)[-1] not in ('animate', 'animateMotion', 'animateTransform', 'set'):
            continue
        for key in ('dur', 'begin', 'end'):
            value = node.get(key, '')
            if re.fullmatch(r'-?(?:\d+\.?\d*|\.\d+)s', value):
                node.set(key, f'{float(value[:-1]) / speed:.5g}s')


def build_outputs(config, learning, world, data, logos, now, appearance=None):
    appearance = normalize_appearance(appearance)
    palette, enabled = appearance['colors'], appearance['features']
    username = config['username']
    if not isinstance(username, str) or not LOGIN.fullmatch(username):
        raise ValueError('invalid GitHub username')
    profile, repos = data.get('profile', {}), data.get('repos', [])
    stats_status = data.get('status', {})
    repos = sorted(repos, key=lambda r: r['name'].casefold())
    bio = _text(config.get('bio')) or _text(profile.get('bio'))
    headline = _text(config.get('headline'))
    display_name = _text(profile.get('name'))
    descriptions = config.get('descriptions') or []
    interests = [item for value in config.get('interests') or [] if (item := _text(value))]
    links = {}
    instagram = _text(config.get('instagram')).lstrip('@')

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

    lead = ([], [])
    sections = {name: ([], []) for name in ('profile', 'repos', 'city', 'study')}
    md, html = lead

    def append_links(items):
        if items:
            md.extend(('', ' · '.join(f'[{_markdown(label)}]({url})' for label, url in items.items())))
            html.append('<p class="links">' + ' · '.join(f'<a href="{escape(url)}">{escape(label)}</a>' for label, url in items.items()) + '</p>')

    def heading(level, title):
        md.extend(('', '#' * level + ' ' + _markdown(title)))
        html.append(f'<h{level}>{escape(title)}</h{level}>')

    outputs = {}

    def store_image(name, svg, *, animated=False):
        root = ElementTree.fromstring(svg)
        if animated and appearance['animation_speed'] != 1:
            _scale_motion(root, appearance['animation_speed'])
            svg = ElementTree.tostring(root, encoding='unicode')
        path = f'{IMAGE_DIR}/{name}.svg'
        # Optional SVG layers can leave whitespace-only template lines.
        outputs[path] = '\n'.join(line for line in svg.splitlines() if line.strip()) + '\n'
        return path

    def image(name, alt, svg, *, animated=False, visible=True):
        path = store_image(name, svg, animated=animated)
        if not visible:
            return
        md.extend(('', f'![{_markdown(alt)}]({path})') if md else (f'![{_markdown(alt)}]({path})',))
        html.append(f'<img src="{path}" alt="{escape(alt)}">')

    image('village', 'Animated pixel-art countryside with a hillside house and roadside bus stop',
          render_village(world, data.get('weather'), now.astimezone(IST), username, bio),
          animated=True, visible=enabled['banner'])
    if enabled['identity']:
        image('identity', '@' + username, render_identity(username, data.get('avatar', ''), palette))

    md, html = sections['profile']
    about = [f'{key}: {value}' for key, item in (config.get('personal_info') or {}).items() if (value := _text(item))]
    status = [_profile_activity(config, world, now), *(f'{label}: {n:,}' for label, n in figures.items()), *notes]
    manga = []
    for feature, label, values in (
        ('about', 'ABOUT ME', _unique_lines((display_name, headline, *about), (username, bio))),
        ('bio', 'BIO', _unique_lines((bio, *descriptions))),
        ('interests', 'INTERESTS', _unique_lines(interests)),
        ('status', 'STATUS', _unique_lines(status)),
    ):
        if enabled[feature] and values:
            path = store_image('panel-' + feature, render_panel(label, values, palette))
            manga.append((path, f'{label}: ' + ' · '.join(values)))
    if manga:
        for path, alt in manga:
            md.extend(('', f'<p><img src="{path}" width="{PANEL_WIDTH}" alt="{escape(alt)}"></p>'))
        html.append('<section class="manga-stack" aria-label="Profile panels">' + ''.join(
            f'<img src="{path}" alt="{escape(alt)}">' for path, alt in manga) + '</section>')
    if enabled['instagram'] and re.fullmatch(r'[A-Za-z0-9_.]{1,30}', instagram):
        label = 'Instagram @' + instagram
        path = store_image('instagram-button', render_button('@' + instagram, palette, logos.get('Instagram', '')))
        href = 'https://www.instagram.com/' + instagram + '/'
        button = f'<a href="{href}"><img src="{path}" alt="{escape(label)}"></a>'
        md.extend(('', button))
        html.append(f'<div class="social-button">{button}</div>')
    append_links(links)

    md, html = sections['repos']
    if enabled['repos']:
        heading(2, 'REPO SYSTEM')
    image('orbits', 'Animated repository planets, language satellites, streak stars and an occasional activity comet',
          render_orbits(config, repos, profile, data.get('activity', {}), data.get('avatar', ''), logos),
          animated=True, visible=enabled['repos'])
    if enabled['repos']:
        append_links(repo_links)
    md, html = sections['city']
    history = data.get('contribution_years') or {}
    if history and enabled['city']:
        today = now.astimezone(timezone.utc).date()
        try:
            created = date.fromisoformat(profile['created_at'][:10])
        except (KeyError, TypeError, ValueError):
            created = date(min(map(int, history)), 1, 1)
        years = sorted({today.year, *(year for year in range(created.year, today.year) if history.get(str(year)))})

        def nav(year, *, local=False, in_profile=False):
            def button(label, target):
                kind = 'previous' if target < year else 'next'
                path = store_image(f'year-{kind}-{target}', render_button(label, palette))
                if local:
                    href = _city_preview_name(target)
                elif in_profile:
                    href = f'{IMAGE_DIR}/city-{target}.md'
                else:
                    href = f'city-{target}.md'
                    path = Path(path).name
                return f'<a href="{href}"><img src="{path}" width="185" alt="{escape(label)}"></a>'

            return _city_nav(years, year, button, local=local)

        heading(2, 'Contribution City')
        image(f'city-{today.year}', _city_alt(today.year), render_city(today.year, history.get(str(today.year), {}), created, today))
        md.extend(('', nav(today.year, in_profile=True)))
        html.append(nav(today.year, local=True))
        for year in years:
            name = f'city-{year}'
            alt = _city_alt(year)
            if year != today.year:
                store_image(name, render_city(year, history.get(str(year), {}), created, date(year, 12, 31)))
            outputs[f'{IMAGE_DIR}/{name}.md'] = (f'# Contribution City · {year}\n\n[Back to profile](../../README.md)'
                                                 f'\n\n![{alt}]({name}.svg)\n\n{nav(year)}\n')
            outputs[_city_preview_name(year)] = (_preview_head(appearance) + f'<h1>Contribution City · {year}</h1>'
                                                  '<p><a href="preview.html">Back to profile</a></p>'
                                                  f'<img src="{IMAGE_DIR}/{name}.svg" alt="{alt}">'
                                                  + nav(year, local=True) + '\n</main></body></html>\n')
    md, html = sections['study']
    cards = [card for card in (learning.get('cards') or []) if isinstance(card, dict) and _text(card.get('title'))]
    if cards and enabled['study']:
        heading(2, 'STUDY')
        html.append('<section class="study-grid" aria-label="Study cards">')
        for i, card in enumerate(cards, 1):
            title = _text(card['title'])
            # Links inside an SVG used as an image are inert. Keep the real links
            # inside the card by continuing the artwork's open bottom edge in HTML.
            links = ' · '.join(f'<a href="{escape(url)}">{escape(label)}</a>'
                               for label, url in _study_links(card, config).items())
            svg = render_card(card, logos.get(_text(card.get('language')), ''),
                              learning.get('badge_thresholds', BADGE_THRESHOLDS), has_links=bool(links), colors=palette)
            path = store_image(f'learning-{i:02}', svg)
            card_image = f'<img src="{path}" alt="Study card: {escape(title)}">'
            md_links = f'<br>{links}' if links else ''
            html_links = f'<div class="study-links">{links}</div>' if links else ''
            md.extend(('', f'<table><tr><td>{card_image}{md_links}</td></tr></table>'))
            html.append(f'<article class="study-card">{card_image}{html_links}</article>')
        html.append('</section>')
    md, html = lead
    for section in appearance['section_order']:
        part_md, part_html = sections[section]
        md.extend(part_md)
        html.extend(part_html)
    credits = {'Open-Meteo': 'https://open-meteo.com/', 'GitHub': 'https://github.com/' + username}
    if enabled['credits']:
        md.extend(('', 'Credits: ' + ' · '.join(f'[{name}]({url})' for name, url in credits.items()) +
                   ' · [Asset credits](assets/solar-logos/PROVENANCE.md)'))
        html.append('<footer>Credits: <a href="https://open-meteo.com/">Open-Meteo</a> · GitHub · '
                    '<a href="assets/solar-logos/PROVENANCE.md">Asset credits</a></footer>')
    outputs['README.md'] = '\n'.join(md).strip() + '\n'
    outputs['preview.html'] = _preview_head(appearance) + '\n'.join(html) + '\n</main></body></html>\n'
    return outputs



def _city_alt(year):
    return f'{year} Contribution City: isometric pixel-art GitHub activity calendar'


def _city_preview_name(year):
    return f'preview-city-{year}.html'


def _city_nav(years, year, button, *, local=False):
    position = years.index(year)
    buttons = []
    if position:
        target = years[position - 1]
        buttons.append(button(f'Previous Year · {target}', target))
    if position + 1 < len(years):
        target = years[position + 1]
        buttons.append(button(f'Next Year · {target}', target))
    if not buttons:
        return ''
    if not local:
        return '<p>' + ' '.join(buttons) + '</p>'
    return '<nav aria-label="Contribution years" class="city-nav">' + ''.join(buttons) + '</nav>'


PREVIEW_HEAD = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SOLAR PROFILE — Local preview</title><style>
:root{__PREVIEW_THEME__}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 system-ui,sans-serif}
main{max-width:1010px;margin:auto;padding:var(--space) 20px 45px}img[src$="/village.svg"]{width:100%}img[src$="/identity.svg"]{margin:var(--gap) 0}
h1,h2{font-family:ui-monospace,Consolas,monospace;line-height:1.2}h1{font-size:clamp(22px,5vw,40px)}
h2{padding-top:14px;border-top:2px solid var(--edge);color:var(--text);margin:var(--space) 0 var(--gap)}img{display:block;max-width:100%;height:auto}a,.study-card{overflow-wrap:anywhere}a{color:var(--accent)}.links,footer{color:var(--muted)}footer{margin-top:var(--space);font-size:13px}
.manga-stack,.study-grid{display:grid;gap:var(--gap);align-items:start}.manga-stack{grid-template-columns:minmax(0,1fr)}.study-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.manga-stack img,.study-card img{width:100%}.study-card{min-width:0}.study-links{margin:-1px .714% 0;padding:1px 3.6% 10px;background:var(--panel);border:solid var(--edge);border-width:0 3px 3px;border-radius:0 0 4px 4px}
.city-nav,.social-button{display:flex;flex-wrap:wrap;gap:var(--gap);margin:var(--gap) 0}.city-nav a{max-width:100%}.social-button a{max-width:100%}
@media(max-width:660px){main{padding:var(--gap) 10px 26px}.study-grid{grid-template-columns:minmax(0,1fr)}}
</style></head><body><main>
'''


def _preview_head(appearance):
    palette = appearance['colors']
    spacing, gap = {'compact': (19, 8), 'comfortable': (28, 14), 'airy': (40, 21)}[appearance['spacing']]
    paper = appearance['theme'] == 'paper'
    bg, scheme = ('#f0e8d7', 'light') if paper else ('#101324', 'dark')
    theme = (f'color-scheme:{scheme};--bg:{bg};--panel:{palette["panel"]};--edge:{palette["edge"]};--text:{palette["ink"]};'
             f'--accent:{palette["accent"]};--muted:{palette["muted"]};--space:{spacing}px;--gap:{gap}px')
    return PREVIEW_HEAD.replace('__PREVIEW_THEME__', theme)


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
    parser.add_argument('--check-config', action='store_true', help='validate configuration and logo imports without building')
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    try:
        config, learning, world, appearance = load_configs(ROOT)
        local_private = ROOT / PRIVATE_CONFIG
        if not local_private.is_file():
            local_private = ROOT / 'world.private.jsonc'  # Continue to honor an unmoved private override.
        world = load_world(world, local_private, os.environ.get('SOLAR_WORLD_PRIVATE', ''))
        logos = load_logos(ROOT / 'assets/solar-logos', {**(learning.get('logos') or {}), 'Instagram': 'instagram.svg'})
        if args.check_config:
            print('Five JSONC configuration files and logo imports validated.')
            return 0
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
        data = feeds(state, now)
        outputs = build_outputs(config, learning, world, data, logos, now, appearance)
        village_path = f'{IMAGE_DIR}/village.svg'
        if (not args.offline and world.get('weather', True) and not data['weather'] and (ROOT / village_path).is_file()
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
