from datetime import date, datetime, timedelta, timezone
import unittest
from xml.etree import ElementTree as ET


IST = timezone(timedelta(hours=5, minutes=30))
SVG = '{http://www.w3.org/2000/svg}'


def scene(hour, *, world=None, weather=None, username='trailkeeper', minute=0, day=31, bio=''):
    from solar.village import render_village

    now = datetime(2026, 12, day, hour, minute, tzinfo=IST)
    return ET.fromstring(render_village(world or {}, weather, now, username, bio))


def element(root, name):
    return root.find(f'.//*[@id="{name}"]')


class VillageTest(unittest.TestCase):
    def test_player_sleeps_inside_the_house_before_six(self):
        for hour, minute in [(2, 0), (5, 59)]:
            with self.subTest(hour=hour, minute=minute):
                root = scene(hour, minute=minute)
                self.assertIsNotNone(element(element(root, 'bedroom'), 'player-sleep'))
                self.assertIsNone(element(root, 'player-awake'))
        for hour in [6, 23]:
            with self.subTest(hour=hour):
                root = scene(hour)
                self.assertIsNone(element(root, 'player-sleep'))
                self.assertIsNotNone(element(root, 'player-awake'))

    def test_random_daily_schedule_is_stable_bounded_and_private_seed_varies_it(self):
        from solar.village_routine import daily_routine

        first = date(2026, 12, 28)
        weekdays = [first + timedelta(days=n) for n in range(1500) if n % 7 < 5]
        routines = [daily_routine(day) for day in weekdays]
        self.assertEqual(routines, [daily_routine(day) for day in weekdays])
        self.assertNotEqual(routines, [daily_routine(day, 'private') for day in weekdays])
        self.assertEqual({r.departure for r in routines}, set(range(435, 451)))
        self.assertEqual({r.returning for r in routines}, set(range(990, 1081)))
        self.assertEqual({r.bedtime for r in routines}, set(range(121)))

    def test_ist_render_selects_away_and_both_ten_minute_commute_windows(self):
        from solar.village import render_village
        from solar.village_routine import daily_routine

        local_day = date(2026, 12, 31)
        midnight = datetime(2026, 12, 31, tzinfo=IST)
        world = {'routine_seed': 'private'}
        routine = daily_routine(local_day, world['routine_seed'])

        def snapshot(minute):
            utc = (midnight + timedelta(minutes=minute)).astimezone(timezone.utc)
            return ET.fromstring(render_village(world, None, utc, 'trailkeeper'))

        for offset in (0, 9):
            for minute, event in [(routine.departure, 'departure'), (routine.returning, 'return')]:
                with self.subTest(offset=offset, event=event):
                    root = snapshot(minute + offset)
                    self.assertIsNotNone(element(root, f'commute-{event}'))
                    bus = element(root, 'traffic-college-bus')
                    self.assertIsNotNone(bus.find(f'.//{SVG}animateTransform'))
                    self.assertIsNone(element(root, 'player-awake'))
                    label = element(root, 'college-activity')
                    if event == 'departure':
                        self.assertEqual(''.join(label.itertext()).strip(), 'Went to College')
                    else:
                        self.assertIsNone(label)
        for minute in (routine.departure + 10, routine.returning - 1):
            root = snapshot(minute)
            self.assertIsNone(element(root, 'player-awake'))
            self.assertIsNone(element(root, 'traffic-college-bus'))
            self.assertEqual(''.join(element(root, 'college-activity').itertext()).strip(), 'Went to College')
        for minute in (routine.departure - 1, routine.returning + 10):
            root = snapshot(minute)
            self.assertIsNotNone(element(root, 'player-awake'))
            self.assertIsNone(element(root, 'traffic-college-bus'))
        self.assertIsNone(element(snapshot(routine.bedtime - 1), 'player-sleep'))
        self.assertIsNotNone(element(snapshot(routine.bedtime), 'player-sleep'))

    def test_weekend_days_show_different_activities_instead_of_commuting(self):
        saturday, sunday = scene(11, day=26), scene(11, day=27)
        self.assertNotEqual(ET.tostring(element(saturday, 'player-awake')),
                            ET.tostring(element(sunday, 'player-awake')))
        for root in (saturday, sunday, scene(7, minute=30, day=26), scene(17, day=27)):
            self.assertIsNotNone(element(root, 'player-awake'))
            self.assertIsNone(element(root, 'traffic-college-bus'))

    def test_chimney_smoke_appears_only_during_meal_hours(self):
        for hour in range(24):
            with self.subTest(hour=hour):
                root = scene(hour, minute=15, day=26)
                smoke = element(root, 'chimney-smoke')
                self.assertEqual(smoke is not None, hour in {7, 13, 20})
                if smoke is not None:
                    self.assertIsNotNone(smoke.find(f'.//{SVG}animateTransform'))
                    self.assertIsNotNone(element(root, 'player-eating'))
        self.assertIsNotNone(element(scene(9, day=26, world={'meal_hours': [9]}), 'chimney-smoke'))
        self.assertIsNone(element(scene(7, day=26, world={'meal_hours': []}), 'chimney-smoke'))
        self.assertIsNone(element(scene(13), 'chimney-smoke'))

    def test_activities_change_the_player_pose_and_location(self):
        poses = set()
        for hour in (6, 7, 9, 11, 14, 16, 18, 21, 22):
            player = element(scene(hour, minute=15, day=26), 'player-awake')
            for activity in ('reading', 'eating', 'walking', 'electronics', 'coding', 'gaming', 'studying', 'homework', 'tv'):
                prop = element(player, f'player-{activity}')
                if prop is not None:
                    poses.add((activity, tuple(path.get('d') for path in prop.iter(f'{SVG}path'))))
        self.assertEqual(len(poses), 9)
        self.assertEqual(len({paths for _, paths in poses}), 9)

    def test_unscheduled_activity_varies_between_dates_but_not_between_refreshes(self):
        from solar.village_routine import activity_at

        first = datetime(2026, 12, 5, 16, 15, tzinfo=IST)
        saturdays = [first + timedelta(weeks=n) for n in range(16)]
        activities = [activity_at(day, 'sample', False) for day in saturdays]
        self.assertGreater(len(set(activities)), 2)
        self.assertEqual(activities, [activity_at(day + timedelta(minutes=5), 'sample', False) for day in saturdays])

    def test_svg_is_standalone_original_scenery_with_safe_labels(self):
        username = 'Eve <&> "O’Hara" \x00'
        root = scene(12, username=username, world={'location': 'Palms & Pines <East>'})
        self.assertEqual(root.tag, f'{SVG}svg')
        self.assertEqual(root.get('viewBox'), '0 48 960 308')
        ids = [node.get('id') for node in root.iter() if node.get('id')]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({'mountains', 'meadow-details', 'pond', 'groves', 'road', 'footpaths',
                         'house-roof', 'house-windows', 'username-sign', 'bus-stop'}.issubset(ids))
        self.assertNotIn('fields', ids)
        self.assertIn('Eve <&> "O’Hara"', ''.join(element(root, 'username-sign').itertext()))
        self.assertNotIn('Palms & Pines <East>', ''.join(root.itertext()))
        self.assertFalse(any(node.tag in {f'{SVG}script', f'{SVG}image'} for node in root.iter()))
        for node in root.iter():
            for key, value in node.attrib.items():
                if key.endswith('href'):
                    self.assertTrue(value.startswith('#'))
                    self.assertIn(value[1:], ids)

    def test_bus_stop_has_a_roadside_platform_and_separate_waiting_area(self):
        root = scene(12)
        stop = element(root, 'bus-stop')
        self.assertIsNotNone(element(stop, 'bus-platform'))
        self.assertIsNotNone(element(root, 'bus-layby'))
        self.assertIsNotNone(element(root, 'bus-passengers'))
        self.assertNotIn('bus-stop', {node.get('id') for node in element(root, 'username-sign').iter()})

    def test_profile_board_wraps_and_escapes_bio(self):
        short = '<builder> & artist'
        board = element(scene(12, bio=short + '\x00'), 'username-sign')
        self.assertEqual([node.text for node in board.iter(f'{SVG}text')], ['trailkeeper', short])
        board = element(scene(12, bio='nonstop' * 100), 'username-sign')
        lines = [node.text for node in board.iter(f'{SVG}text')][1:]
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[-1].endswith('…'))
        self.assertTrue(all(len(line) <= 27 for line in lines))

    def test_svg_has_street_features_without_publishing_private_inputs(self):
        world = {'location': 'Private place', 'activities': {'10': 'Private activity'},
                 'routine_seed': 'private-variation'}
        weather = {'code': 63, 'time': '2026-12-31T17:49', 'temperature': 28.3}
        root = scene(17, minute=49, world=world, weather=weather)
        public_svg = ET.tostring(root, encoding='unicode')
        for value in ('Private place', 'Private activity', 'private-variation',
                      '2026-12-31', '17:49', '28.3', 'Open-Meteo', 'data-'):
            self.assertNotIn(value, public_svg)
        for name in ('balcony', 'bedroom', 'bus-stop', 'pavement', 'lane-markings',
                     'username-sign', 'traffic-red-bus', 'traffic-car', 'traffic-bike', 'rain'):
            self.assertIsNotNone(element(root, name), name)
        lamps = [node for node in root.iter() if node.get('id', '').startswith('streetlight-')]
        self.assertIn(len(lamps), (3, 4))
        for name in ('traffic-red-bus', 'traffic-car', 'traffic-bike'):
            vehicle = element(root, name)
            self.assertIsNotNone(vehicle.find(f'.//{SVG}animateTransform'))
            self.assertIsNotNone(vehicle.find('.//*[@class="still"]'))

    def test_scenery_seed_changes_dressing_not_layout(self):
        first, repeated, changed = (scene(12, world={'seed': seed}) for seed in [8, 8, 9])
        self.assertEqual(ET.tostring(first), ET.tostring(repeated))
        self.assertNotEqual(ET.tostring(element(first, 'meadow-details')),
                            ET.tostring(element(changed, 'meadow-details')))
        self.assertEqual(ET.tostring(element(first, 'road')), ET.tostring(element(changed, 'road')))

    def test_day_phase_changes_the_landscape_palette(self):
        palettes = set()
        for hour, phase in [(5, 'dawn'), (7, 'day'), (17, 'dusk'), (19, 'night')]:
            with self.subTest(phase=phase):
                root = scene(hour)
                palettes.add(element(root, 'sky').get('fill'))
        self.assertEqual(len(palettes), 4)
        world = {'phase_hours': {'dawn': 4, 'day': 8, 'dusk': 18, 'night': 21}}
        self.assertEqual(element(scene(20, world=world), 'sky').get('fill'),
                         element(scene(17), 'sky').get('fill'))

    def test_npcs_walk_independently_on_looping_paths(self):
        root = scene(12)
        walks = [node for node in root.iter(f'{SVG}animateMotion')
                 if node.get('id', '').startswith('npc-walk-')]
        self.assertGreaterEqual(len(walks), 3)
        self.assertEqual(len({walk.get('path') for walk in walks}), len(walks))
        self.assertEqual(len({walk.get('dur') for walk in walks}), len(walks))
        self.assertTrue(all(walk.get('repeatCount') == 'indefinite' for walk in walks))
        self.assertIn('prefers-reduced-motion: reduce', root.find(f'{SVG}style').text)

    def test_tree_canopy_sways_and_has_a_reduced_motion_pose(self):
        tree = element(scene(12), 'orchard-tree')
        moving, still = (tree.find(f'.//*[@class="{style}"]') for style in ('moving', 'still'))
        sway = moving.find(f'.//{SVG}animateTransform') if moving is not None else None
        self.assertIsNotNone(sway)
        self.assertEqual(sway.get('repeatCount'), 'indefinite')
        self.assertIsNotNone(still)

    def test_wmo_codes_select_distinct_weather_layers(self):
        cases = [(0, set()), (2, {'clouds'}), (45, {'fog'}),
                 (53, {'clouds', 'rain'}), (63, {'clouds', 'rain'}),
                 (75, {'clouds', 'snow'}), (97, {'clouds', 'rain', 'storm'})]
        for code, expected in cases:
            with self.subTest(code=code):
                root = scene(9, weather={'code': code})
                visible = {name for name in ('clouds', 'fog', 'rain', 'snow', 'storm')
                           if element(root, name) is not None}
                self.assertEqual(visible, expected)
        storm_scene = scene(9, weather={'code': 95})
        self.assertTrue(any(node.tag == f'{SVG}animateTransform'
                            for node in element(storm_scene, 'rain').iter()))
        self.assertFalse(any(node.tag.startswith(f'{SVG}animate')
                             for node in element(storm_scene, 'storm').iter()))

    def test_missing_weather_does_not_imply_clear_or_invent_values(self):
        for weather in (None, {}, {'code': 255, 'temperature': float('nan'), 'wind': -1}):
            with self.subTest(weather=weather):
                root = scene(15, weather=weather)
                for name in ('weather-hud', 'clouds', 'fog', 'rain', 'snow', 'storm'):
                    self.assertIsNone(element(root, name))
