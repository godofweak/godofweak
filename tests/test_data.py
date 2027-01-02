import io
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError

from solar.data import (APIError, DataClient, _public_streak, calendar_streak, collect, feeds,
                        load_jsonc, public_events, safe_next, save_state)


class DataTests(unittest.TestCase):
    def test_jsonc_comments_do_not_touch_quoted_urls(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.jsonc'
            path.write_text('/*note*/ {\n  "url":"https://x.test/abc/*abc*/", // tail\n  "value": true,\n}', encoding='utf-8')
            self.assertEqual(load_jsonc(path), {'url': 'https://x.test/abc/*abc*/', 'value': True})

    def test_pagination_accepts_only_next_for_the_same_https_endpoint(self):
        url = 'https://api.github.com/users/name/repos?per_page=100&page=1'
        next_page = url.replace('&page=1', '&page=2')
        self.assertEqual(safe_next(url, f'<{next_page}>; rel="next"'), next_page)
        for bad in (next_page.replace('api.github.com', 'api.github.com.attacker.test'),
                    next_page.replace('https:', 'http:'), next_page.replace('/repos', '/events'),
                    next_page.replace('api.github.com', 'name@api.github.com'),
                    next_page.replace('api.github.com', 'api.github.com:8443')):
            with self.subTest(bad=bad), self.assertRaises(APIError):
                safe_next(url, f'<{bad}>; rel="next"')

    def test_pagination_limit_fails_closed_not_partial(self):
        client = DataClient('test-only')
        client.request = Mock(return_value=([{'id': 1}], {'Link': '<https://api.github.com/users/name/repos?page=2>; rel="next"'}))
        with self.assertRaises(APIError):
            client.pages('/users/name/repos', max_pages=1)

    def test_github_rate_limit_is_not_retried_without_wait(self):
        client = DataClient('test-only')
        client.opener.open = Mock(side_effect=HTTPError('https://api.github.com/users/name', 403, '', {}, io.BytesIO()))
        with self.assertRaisesRegex(APIError, '403'):
            client.request('https://api.github.com/users/name')
        client.opener.open.assert_called_once()

    def test_streak_is_consecutive_and_today_or_yesterday(self):
        today = date(2026, 12, 31)
        days = ['2026-12-30', '2026-12-29', '2026-12-27', '2026-12-30', '2027-01-01']
        self.assertEqual(calendar_streak(days, today), 2)
        self.assertEqual(calendar_streak(days[:2], date(2027, 1, 1)), 0)
        self.assertEqual(calendar_streak(days + ['2026-12-31'], today), 3)

    def test_live_calendar_streak_requests_each_year_separately(self):
        from datetime import timedelta
        from urllib.parse import parse_qs, urlsplit

        active = {'2026-12-30', '2026-12-31'}

        def calendar(url, *, binary):
            query = parse_qs(urlsplit(url).query)
            start, end = (date.fromisoformat(query[key][0]) for key in ('from', 'to'))
            self.assertEqual(start.year, end.year)
            days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
            return ''.join(f'<td class="ContributionCalendar-day" data-date="{day}" data-level="{int(day in active)}"></td>'
                           for day in days).encode(), {}

        client = Mock()
        client.request.side_effect = calendar
        created = date(2026, 4, 1)
        self.assertEqual(_public_streak(client, 'name', date(2027, 1, 1), created), 2)
        self.assertEqual(client.request.call_count, 2)
        self.assertEqual(_public_streak(client, 'name', date(2027, 1, 2), created), 0)
        self.assertEqual(client.request.call_count, 3)

    def test_only_real_public_completion_events_are_counted(self):
        def event(kind, identifier, public=True, payload=None):
            return {'id': identifier, 'public': public, 'type': kind, 'repo': {'name': 'name/repo'}, 'created_at': '2026-12-30T12:00:00Z', 'payload': payload or {}}
        rows = [event('PushEvent', '1'), event('PushEvent', '1'), event('WatchEvent', '2'),
                event('IssuesEvent', '3', False, {'action': 'opened'}),
                event('PullRequestEvent', '4', True, {'action': 'closed'}),
                event('PullRequestEvent', '5', True, {'action': 'opened'})]
        self.assertEqual([x['type'] for x in public_events(rows, date(2026, 12, 31))], ['PushEvent', 'PullRequestEvent'])

    def test_last_good_data_survives_independent_feed_failures(self):
        old = {'profile': {'login': 'name', 'bio': 'real'}, 'repos': [], 'avatar': '',
               'activity': {'streak': 4, 'events': [], 'source': 'GitHub contribution calendar'},
               'weather': {'code': 61, 'temperature': 25, 'wind': 0, 'time': '2026-12-30T12:00'}}
        client = Mock(); client.request.side_effect = APIError('unavailable'); client.pages.side_effect = APIError('unavailable')
        client.token = ''
        result, warnings = collect(client, {'username': 'name'}, {}, old, datetime(2026, 12, 31, tzinfo=timezone.utc))
        data = feeds(result, datetime(2026, 12, 31, tzinfo=timezone.utc))
        self.assertEqual(data['profile']['bio'], 'real')
        self.assertEqual(data['activity']['streak'], 4)
        self.assertTrue(data['weather']['stale'])
        self.assertTrue(warnings)
        self.assertNotIn('stale', old['weather'])

    def test_atomic_state_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'sample.json'
            save_state(path, {'label': '☀'})
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'label': '☀'})
            self.assertEqual(list(Path(folder).iterdir()), [path])


if __name__ == '__main__':
    unittest.main()
