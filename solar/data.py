"""Collect public GitHub and Open-Meteo data without publishing credentials."""
from base64 import b64encode
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


GITHUB = 'https://api.github.com'
LIMIT = 2 * 1024 * 1024
LOGIN = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?\Z')
REPO = re.compile(r'[A-Za-z0-9_.-]{1,100}\Z')
HOSTS = {'api.github.com', 'github.com', 'avatars.githubusercontent.com', 'api.open-meteo.com'}
JSONC_TOKENS = re.compile(r'"(?:\\.|[^"\\])*"|/\*.*?\*/|//[^\r\n]*', re.S)
JSONC_COMMAS = re.compile(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])')


class APIError(Exception):
    """A feed could not be safely fetched or validated."""


def load_jsonc(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    stripped = JSONC_TOKENS.sub(lambda m: m[0] if m[0].startswith('"') else ' ', text)
    return json.loads(JSONC_COMMAS.sub(lambda m: '' if m[0] == ',' else m[0], stripped))


def atomic_write(path, contents):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            pending = Path(stream.name)
            stream.write(contents)
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def save_state(path, data):
    atomic_write(path, (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode())


def _endpoint(url):
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.netloc not in HOSTS or parts.fragment:
        raise APIError('unexpected HTTPS endpoint')
    return parts


def safe_next(current, header):
    current = _endpoint(current)
    next_links = re.findall(r'<([^>]+)>\s*;\s*rel="next"', header or '')
    if not next_links:
        return None
    if len(next_links) != 1 or current.netloc != 'api.github.com':
        raise APIError('ambiguous pagination')
    url = next_links[0]
    target = _endpoint(url)
    before, after = parse_qs(current.query), parse_qs(target.query)
    page = after.pop('page', [])
    before.pop('page', None)
    if target.netloc != current.netloc or target.path != current.path or before != after or len(page) != 1 or not re.fullmatch(r'[1-9][0-9]{0,5}', page[0]):
        raise APIError('unexpected pagination target')
    return url


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A redirect must never relay the API's Authorization header.
        return None


class DataClient:
    def __init__(self, token=''):
        self.token = token.strip()
        self.opener = build_opener(_NoRedirect())

    def request(self, url, *, binary=False):
        parts = _endpoint(url)
        headers = {'User-Agent': 'SOLAR-PROFILE/1.0'}
        if parts.netloc == 'api.github.com':
            headers['Accept'] = 'application/vnd.github+json'
            headers['X-GitHub-Api-Version'] = '2022-11-28'
            if self.token:
                headers['Authorization'] = 'Bearer ' + self.token
        elif parts.netloc == 'github.com':
            headers['Accept-Language'] = 'en-US'
        try:
            with self.opener.open(Request(url, headers=headers), timeout=14) as stream:
                body = stream.read(LIMIT + 1)
                if len(body) > LIMIT:
                    raise APIError('response too large')
                return (body if binary else json.loads(body)), stream.headers
        except HTTPError as error:
            error.close()
            raise APIError(f'{parts.netloc} HTTP {error.code}') from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise APIError(f'{parts.netloc} unavailable or invalid response') from None

    def pages(self, path, max_pages=15):
        url = GITHUB + path
        seen, result = set(), []
        while url:
            if url in seen or len(seen) >= max_pages:
                raise APIError('pagination cycle or page limit; discarded partial response')
            seen.add(url)
            page, headers = self.request(url)
            if not isinstance(page, list):
                raise APIError('invalid GitHub page')
            result.extend(page)
            url = safe_next(url, headers.get('Link'))
        return result


def calendar_streak(days, today):
    active = set(days)
    cursor = today if today.isoformat() in active else today - timedelta(days=1)
    count = 0
    while cursor.isoformat() in active:
        count += 1
        cursor -= timedelta(days=1)
    return count


def public_events(rows, today):
    accepted = set()
    result = []
    for row in rows:
        if not isinstance(row, dict) or row.get('public') is not True:
            continue
        actor = row.get('actor')
        if isinstance(actor, dict) and str(actor.get('login', '')).endswith('[bot]'):
            continue
        kind, identifier = row.get('type'), row.get('id')
        payload, repo = row.get('payload') or {}, row.get('repo') or {}
        if not isinstance(payload, dict) or not isinstance(repo, dict):
            continue
        eligible = kind in ('PushEvent', 'PullRequestReviewEvent') or (kind in ('PullRequestEvent', 'IssuesEvent') and payload.get('action') == 'opened')
        if not eligible or not isinstance(identifier, str) or identifier in accepted:
            continue
        name, timestamp = repo.get('name'), row.get('created_at')
        try:
            day = datetime.fromisoformat(timestamp).date()
        except (TypeError, ValueError):
            continue
        if not (today - timedelta(days=30) <= day <= today) or not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', name):
            continue
        accepted.add(identifier)
        result.append({'type': kind, 'repo': name, 'date': timestamp})
    return sorted(result, key=lambda row: row['date'], reverse=True)[:24]


class _PublicCalendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}
        self.ids = {}
        self.tooltips = {}
        self._tooltip = None

    def handle_starttag(self, tag, attrs):
        p = dict(attrs)
        if tag == 'tool-tip':
            self._tooltip = p.get('for')
        if tag == 'td':
            key, level = p.get('data-date', ''), p.get('data-level', '')
            if 'ContributionCalendar-day' in (p.get('class') or '').split() and re.fullmatch(r'\d{4}-\d{2}-\d{2}', key) and level in ('0', '1', '2', '3', '4'):
                self.days[key] = level != '0'
                self.ids[key] = p.get('id')

    def handle_data(self, data):
        if self._tooltip:
            self.tooltips[self._tooltip] = self.tooltips.get(self._tooltip, '') + data

    def handle_endtag(self, tag):
        if tag == 'tool-tip':
            self._tooltip = None

    def counts(self):
        counts = {}
        for day, active in self.days.items():
            if not active:
                counts[day] = 0
                continue
            match = re.match(r'\s*([0-9][0-9,]*)\s+contributions?\b', self.tooltips.get(self.ids[day], ''))
            if match and (value := int(match[1].replace(',', ''))) > 0:
                counts[day] = value
        return counts


def _days_between(start, end):
    return {(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)}


def _calendar_window(client, login, start, end):
    dates = urlencode({'from': start.isoformat(), 'to': end.isoformat()})
    body, _ = client.request(f'https://github.com/users/{login}/contributions?{dates}', binary=True)
    parser = _PublicCalendar()
    try:
        parser.feed(body.decode('utf-8'))
        parser.close()
    except (UnicodeError, ValueError):
        raise APIError('public contribution calendar changed format') from None
    if not _days_between(start, end).issubset(parser.days):
        raise APIError('public contribution calendar missing days')
    return parser


def _public_streak(client, login, today, created, read_window=None):
    active = set()
    oldest = min(created, today)
    end = today
    # Extend into older windows only if the current streak reaches the preceding day.
    while end >= oldest:
        # GitHub's public page returns one calendar year per request.
        start = max(oldest, date(end.year, 1, 1))
        calendar = read_window(start, end) if read_window else _calendar_window(client, login, start, end)
        active.update(key for key in _days_between(start, end) if calendar.days[key])
        anchor = today if today.isoformat() in active else today - timedelta(days=1)
        streak = calendar_streak(active, today)
        if start <= anchor and streak < (anchor - start).days + 1:
            break
        end = start - timedelta(days=1)
    return calendar_streak(active, today)


def _contribution_years(read_window, created, today, previous, warnings):
    years = {}
    for year in range(created.year, today.year + 1):
        key = str(year)
        start, end = max(created, date(year, 1, 1)), min(today, date(year, 12, 31))
        expected = _days_between(start, end)
        old = previous.get(key, {})
        if year < today.year and expected.issubset(old):
            years[key] = old
            continue
        try:
            counts = read_window(start, end).counts()
            if not expected.issubset(counts):
                raise APIError('exact daily contribution counts missing')
            years[key] = {day: counts[day] for day in sorted(expected)}
        except APIError as error:
            warnings.append(f'contribution city {year}: {error}')
            years[key] = old
    return years


def _profile(client, login):
    body, _ = client.request(f'{GITHUB}/users/{login}')
    if not isinstance(body, dict) or str(body.get('login', '')).casefold() != login.casefold():
        raise APIError('GitHub profile identity mismatch')
    keys = ('id', 'login', 'name', 'bio', 'blog', 'avatar_url', 'created_at', 'followers', 'following', 'public_repos')
    return {key: body[key] for key in keys if type(body.get(key)) in (str, int)}


def _repos(client, user_path, login, previous):
    rows = client.pages(f'{user_path}/repos?type=owner&per_page=100&sort=full_name')
    last = {row['name']: row for row in previous}
    repos, warning = [], False
    for row in rows:
        if not isinstance(row, dict) or row.get('private') is not False:
            continue
        name = row.get('name', '')
        if not isinstance(name, str) or name in ('.', '..') or not REPO.fullmatch(name):
            continue
        keys = ('name', 'language', 'stargazers_count', 'forks_count', 'size', 'fork', 'archived', 'pushed_at', 'description')
        item = {key: row[key] for key in keys if type(row.get(key)) in (str, int, bool)}
        item['html_url'] = f'https://github.com/{login}/{name}'
        cached = last.get(name, {})
        if cached.get('pushed_at') == item.get('pushed_at') and 'languages' in cached:
            item['languages'] = cached['languages']
        else:
            try:
                usage, _ = client.request(f'{GITHUB}/repos/{login}/{name}/languages')
                if not isinstance(usage, dict):
                    raise APIError('invalid GitHub language data')
                item['languages'] = {key: value for key, value in usage.items() if type(value) is int and value > 0}
            except APIError:
                warning = True
                if 'languages' in cached:
                    item['languages'] = cached['languages']
                # Never mistake old bytes for a complete result after a push.
                item['pushed_at'] = ''
        repos.append(item)
    return repos, warning


def _avatar(client, url):
    p = _endpoint(url)
    if p.netloc != 'avatars.githubusercontent.com':
        raise APIError('unexpected avatar host')
    query = {key: val for key, val in parse_qs(p.query).items() if key == 'v'}
    query['s'] = [128]
    raw, _ = client.request(f'https://{p.netloc}{p.path}?{urlencode(query, doseq=True)}', binary=True)
    kind = 'png' if raw.startswith(b'\x89PNG\r\n\x1a\n') and raw.endswith(b'IEND\xaeB`\x82') else 'jpeg' if raw.startswith(b'\xff\xd8\xff') and raw.endswith(b'\xff\xd9') else ''
    if not kind or len(raw) > 256 * 1024:
        raise APIError('avatar is not a small PNG/JPEG image')
    return 'data:image/' + kind + ';base64,' + b64encode(raw).decode('ascii')


def weather_location(world):
    # City-center defaults, never the user's address or whereabouts.
    return [world.get('latitude', 8.5241), world.get('longitude', 76.9366)]


def _weather(client, world):
    latitude, longitude = weather_location(world)
    query = urlencode({'latitude': latitude, 'longitude': longitude, 'timezone': 'Asia/Kolkata',
                       'current': 'temperature_2m,weather_code,wind_speed_10m', 'forecast_days': 1})
    body, _ = client.request(f'https://api.open-meteo.com/v1/forecast?{query}')
    try:
        fields = body['current']
        stamp = fields['time']
        datetime.fromisoformat(stamp)
        code, temperature, wind = (fields[key] for key in ('weather_code', 'temperature_2m', 'wind_speed_10m'))
        if type(code) is not int or not 0 <= code <= 99 or type(temperature) not in (float, int) or not -150 <= temperature <= 150 or type(wind) not in (float, int) or not 0 <= wind <= 600:
            raise ValueError
    except (KeyError, ValueError, TypeError):
        raise APIError('invalid Open-Meteo current conditions') from None
    return {'code': code, 'temperature': temperature, 'wind': wind, 'time': stamp}


def collect(client, config, world, old, now):
    login = config['username']
    if not isinstance(login, str) or not LOGIN.fullmatch(login):
        raise ValueError('invalid GitHub username')
    today = now.astimezone(timezone.utc).date()
    state = dict(old) if old.get('username', login).casefold() == login.casefold() else {}
    state['username'] = login
    warnings = []
    status = {}

    def refresh(key, fetch):
        try:
            state[key] = fetch()
            status[key] = 'live'
        except APIError as error:
            status[key] = 'cached' if key in state else 'unavailable'
            warnings.append(f'{key}: {error}')

    refresh('profile', lambda: _profile(client, login))
    # GitHub emits numeric /user/{id} pagination links for these endpoints.
    account_id = state.get('profile', {}).get('id')
    user_path = f'/user/{account_id}' if type(account_id) is int and account_id > 0 else f'/users/{login}'

    def repository_data():
        rows, warning = _repos(client, user_path, login, state.get('repos', []))
        if warning:
            warnings.append('languages: some repositories could not be refreshed')
        return rows
    refresh('repos', repository_data)
    avatar_url = state.get('profile', {}).get('avatar_url')
    if avatar_url and (not state.get('avatar') or state.get('avatar_source') != avatar_url
                       or state.get('avatar_checked') != today.isoformat()):
        refresh('avatar', lambda: _avatar(client, avatar_url))
        if status['avatar'] == 'live':
            state['avatar_source'] = avatar_url
            state['avatar_checked'] = today.isoformat()
    previous = dict(state.get('activity', {}))
    created = state.get('profile', {}).get('created_at')
    creation_day = None
    if created:
        windows = {}

        def read_window(start, end):
            key = (start, end)
            if key not in windows:
                try:
                    windows[key] = _calendar_window(client, login, start, end)
                except APIError as error:
                    windows[key] = error
            result = windows[key]
            if isinstance(result, APIError):
                raise result
            return result

        try:
            creation_day = min(today, date.fromisoformat(created[:10]))
            previous['streak'] = _public_streak(client, login, today, creation_day, read_window)
            previous['source'] = 'GitHub public contribution calendar'
            status['streak'] = 'live'
        except (APIError, ValueError) as error:
            status['streak'] = 'cached' if 'streak' in previous else 'unavailable'
            warnings.append(f'streak: {error}')
        if creation_day is not None:
            state['contribution_years'] = _contribution_years(read_window, creation_day, today,
                                                            state.get('contribution_years', {}), warnings)
    else:
        status['streak'] = 'cached' if 'streak' in previous else 'unavailable'
    try:
        previous['events'] = public_events(client.pages(f'{user_path}/events/public?per_page=100', max_pages=4), today)
        status['events'] = 'live'
    except APIError as error:
        status['events'] = 'cached' if 'events' in previous else 'unavailable'
        warnings.append(f'events: {error}')
    state['activity'] = previous
    location = weather_location(world)
    if state.get('weather_location', location) != location:
        state.pop('weather', None)
    refresh('weather', lambda: _weather(client, world))
    state['weather_location'] = location
    state['status'] = status
    return state, warnings


def feeds(state, now):
    weather = dict(state['weather']) if state.get('weather') else None
    activity = dict(state.get('activity', {}))
    status = state.get('status', {})
    if weather and status.get('weather') != 'live':
        weather['stale'] = True
    if activity.get('source') and status.get('streak') != 'live':
        activity['source'] = activity['source'].removesuffix(' (cached)') + ' (cached)'
    cutoff = (now.astimezone(timezone.utc).date() - timedelta(days=30)).isoformat()
    activity['events'] = [event for event in activity.get('events', []) if event['date'][:10] >= cutoff]
    return {'profile': state.get('profile', {}), 'repos': state.get('repos', []), 'avatar': state.get('avatar', ''),
            'contribution_years': state.get('contribution_years', {}),
            'activity': activity, 'weather': weather, 'status': status}
