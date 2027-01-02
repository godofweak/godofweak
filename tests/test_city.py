from datetime import date, datetime, timedelta, timezone
import unittest
from xml.etree import ElementTree as ET

from solar.city import render_city
from solar.data import APIError, _PublicCalendar, _contribution_years
from solar.publish import build_outputs

SVG = '{http://www.w3.org/2000/svg}'


class CityTests(unittest.TestCase):
    def test_buildings_encode_counts_zero_and_unknown_render_as_different_plots(self):
        counts = dict(zip(['2024-02-03', '2024-02-04', '2024-02-05', '2024-02-06'], [0, 1, 5, 10_000]))
        root = ET.fromstring(render_city(2024, counts, date(2024, 2, 2), date(2024, 2, 29)))
        plots = {plot.get('data-day'): plot for plot in root.findall(f'.//{SVG}g[@data-day]')}
        self.assertEqual(len(plots), 366)
        self.assertEqual(plots['2024-02-01'].get('data-state'), 'outside')
        self.assertEqual(plots['2024-02-02'].get('data-state'), 'unavailable')
        empty = plots['2024-02-03']
        self.assertEqual(empty.get('data-state'), 'empty')
        self.assertEqual(empty.get('data-contributions'), '0')
        self.assertIsNone(empty.find(f'{SVG}g[@class="building"]'))
        heights, brightness = [], []
        for day, floors in [('2024-02-04', 1), ('2024-02-05', 5), ('2024-02-06', 16)]:
            plot = plots[day]
            tower = plot.find(f'{SVG}g[@class="building"]')
            windows = tower.findall(f'{SVG}polygon[@class="window"]')
            self.assertEqual(len(windows), floors)
            heights.append(int(tower.get('data-height')))
            brightness.append(float(windows[0].get('opacity')))
        self.assertEqual(heights, sorted(set(heights)))
        self.assertEqual(brightness, sorted(set(brightness)))
        self.assertEqual(len(ET.fromstring(render_city(2025, {}, date(2025, 1, 1), date(2025, 1, 2))).findall(f'.//{SVG}g[@data-day]')), 365)

    def test_isometric_board_has_weekly_columns_and_tracks_leap_day(self):
        for year in (2025, 2027, 2028):
            first, last = date(year, 1, 1), date(year, 12, 31)
            root = ET.fromstring(render_city(year, {}, first, last))
            grid = root.find(f'{SVG}g[@id="city-plots"]')
            self.assertIn(int(grid.get('data-columns')), (52, 53))
            self.assertEqual(grid.get('data-rows'), '7')
            plots = {date.fromisoformat(node.get('data-day')): node for node in grid.findall(f'{SVG}g[@data-day]')}
            self.assertEqual(len(plots), (last - first).days + 1)
            self.assertEqual(plots[last].get('data-weekday'), str(last.weekday()))
            later = first + timedelta(days=7)
            self.assertEqual(int(plots[later].get('data-week')), int(plots[first].get('data-week')) + 1)
            self.assertEqual(plots[later].get('data-row'), plots[first].get('data-row'))

    def test_exact_counts_are_joined_by_cell_id_not_guessed_from_color(self):
        parser = _PublicCalendar()
        parser.feed('''<td class="ContributionCalendar-day" data-date="2027-01-01" data-level="0"></td>
<td id="high" class="ContributionCalendar-day" data-date="2027-01-02" data-level="4"></td>
<td id="low" class="ContributionCalendar-day" data-date="2027-01-03" data-level="1"></td>
<td id="unknown" class="ContributionCalendar-day" data-date="2027-01-04" data-level="1"></td>
<tool-tip for="low">1 contribution on January 3rd.</tool-tip>
<tool-tip for="high"><strong>1,271</strong> contributions on January 2nd.</tool-tip>''')
        self.assertEqual(parser.counts(), {'2027-01-01': 0, '2027-01-02': 1271, '2027-01-03': 1})
        self.assertTrue(parser.days['2027-01-04'])

    def test_completed_year_is_cached_and_failed_current_year_keeps_last_values(self):
        old = {'2026': {'2026-12-31': 2}, '2027': {'2027-01-01': 4}}
        calls, warnings = [], []

        def fetch(start, end):
            calls.append((start, end))
            raise APIError('unavailable')

        self.assertEqual(_contribution_years(fetch, date(2026, 12, 31), date(2027, 1, 2), old, warnings), old)
        self.assertEqual(calls, [(date(2027, 1, 1), date(2027, 1, 2))])
        self.assertEqual(len(warnings), 1)
        self.assertEqual(_contribution_years(fetch, date(2026, 12, 31), date(2028, 1, 1), old, [])['2028'], {})

    def test_current_year_is_default_and_history_has_two_way_relative_links(self):
        outputs = build_outputs({'username': 'name'}, {}, {}, {
            'profile': {'created_at': '2024-12-31T01:00:00Z'}, 'activity': {'streak': 3},
            'contribution_years': {'2024': {'2024-12-31': 2}, '2025': {'2025-01-01': 0}, '2026': {'2026-01-01': 4}},
        }, {}, datetime(2026, 1, 2, tzinfo=timezone.utc))
        readme = outputs['README.md']
        self.assertIn('](assets/solar/city-2026.svg)', readme)
        self.assertIn('href="assets/solar/city-2025.md"', readme)
        self.assertIn('alt="Previous Year · 2025"', readme)
        self.assertNotIn('Next Year', readme)
        self.assertNotIn('One plot per day', readme)
        self.assertNotIn('Contribution streak (days)', readme)
        middle = outputs['assets/solar/city-2025.md']
        self.assertIn('href="city-2024.md"', middle)
        self.assertIn('href="city-2026.md"', middle)
        self.assertIn('](city-2025.svg)', middle)
        self.assertIn('href="preview-city-2025.html"', outputs['preview.html'])
        self.assertIn('href="preview-city-2026.html"', outputs['preview-city-2025.html'])

    def test_unavailable_year_has_no_button(self):
        outputs = build_outputs({'username': 'name'}, {}, {}, {
            'profile': {'created_at': '2024-12-31'},
            'contribution_years': {'2024': {'2024-12-31': 1}, '2025': {}, '2026': {}},
        }, {}, datetime(2026, 1, 2, tzinfo=timezone.utc))
        self.assertIn('Previous Year · 2024', outputs['README.md'])
        self.assertNotIn('assets/solar/city-2025.md', outputs)
