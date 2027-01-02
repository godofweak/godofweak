import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from solar.configuration import load_configs, normalize_appearance


class AppearanceTests(unittest.TestCase):
    def test_defaults_are_complete_and_independent(self):
        appearance = normalize_appearance()
        self.assertEqual(appearance['theme'], 'midnight')
        self.assertEqual(appearance['spacing'], 'comfortable')
        self.assertEqual(appearance['section_order'], ['profile', 'repos', 'city', 'study'])
        self.assertEqual(appearance['animation_speed'], 1)
        self.assertEqual(set(appearance['colors']), {'panel', 'ink', 'accent', 'muted', 'edge'})
        self.assertEqual(appearance['features'], dict.fromkeys((
            'banner', 'identity', 'bio', 'about', 'interests', 'status', 'instagram',
            'repos', 'city', 'study', 'credits',
        ), True))
        appearance['section_order'].clear()
        appearance['colors'].clear()
        appearance['features'].clear()
        self.assertEqual(normalize_appearance({}), normalize_appearance())
        self.assertEqual(len(normalize_appearance()['section_order']), 4)
        self.assertEqual(len(normalize_appearance()['colors']), 5)
        self.assertEqual(len(normalize_appearance()['features']), 11)

    def test_partial_overrides_inherit_the_selected_theme(self):
        paper = normalize_appearance({'theme': 'paper'})
        appearance = normalize_appearance({
            'theme': 'paper', 'spacing': 'airy', 'animation_speed': .5,
            'section_order': ['study', 'profile', 'city', 'repos'],
            'colors': {'accent': '#7543ac'}, 'features': {'city': False},
        })
        self.assertNotEqual(paper['colors']['panel'], normalize_appearance()['colors']['panel'])
        self.assertEqual(appearance['colors'], {**paper['colors'], 'accent': '#7543ac'})
        self.assertEqual(appearance['features'], {**paper['features'], 'city': False})
        self.assertEqual(appearance['section_order'], ['study', 'profile', 'city', 'repos'])
        self.assertEqual(appearance['spacing'], 'airy')
        self.assertEqual(appearance['animation_speed'], .5)

    def test_invalid_appearance_settings_are_rejected(self):
        for raw, field in (
            ([], 'appearance'), ({'theme': []}, 'theme'), ({'theme': 'neon'}, 'theme'),
            ({'spacing': False}, 'spacing'), ({'animation_speed': True}, 'animation_speed'),
            ({'animation_speed': .49}, 'animation_speed'), ({'animation_speed': 2.01}, 'animation_speed'),
            ({'animation_speed': float('nan')}, 'animation_speed'),
            ({'section_order': ['study', 'city']}, 'section_order'),
            ({'section_order': ['profile', 'repos', 'city', 'city']}, 'section_order'),
            ({'section_order': ['profile', 'repos', 'city', {}]}, 'section_order'),
            ({'colors': []}, 'colors'), ({'colors': {'background': '#fff'}}, 'colors'),
            ({'colors': {'ink': '#fff;display:none'}}, 'colors.ink'),
            ({'features': {'status': 1}}, 'features.status'),
            ({'features': {'activity': False}}, 'features'),
        ):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                normalize_appearance(raw)


class PublicConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        (self.root / 'config').mkdir()
        for name in ('profile', 'repos', 'study', 'world', 'appearance'):
            self.write_config(name, {})

    def write_config(self, name, settings):
        (self.root / 'config' / f'{name}.jsonc').write_text(json.dumps(settings), encoding='utf-8')

    def test_load_fills_the_new_defaults(self):
        profile, study, world, appearance = load_configs(self.root)
        self.assertIsNone(profile['username'])
        self.assertEqual(profile['personal_info'], {})
        self.assertEqual(profile['current_activity'], '')
        self.assertEqual({key: profile[key] for key in ('satellites', 'streak_stars', 'comets', 'growth_scale')},
                         {'satellites': True, 'streak_stars': True, 'comets': True, 'growth_scale': 1})
        self.assertEqual(study['logos'], {})
        self.assertEqual({key: world[key] for key in ('house', 'traffic', 'activities', 'weather')},
                         dict.fromkeys(('house', 'traffic', 'activities', 'weather'), True))
        self.assertEqual(appearance, normalize_appearance())

    def test_repositories_are_flattened_and_world_switches_use_boolean_values(self):
        self.write_config('profile', {'personal_info': {'Focus': 'Embedded systems'}, 'current_activity': 'Reading'})
        self.write_config('repos', {'growth_scale': .25, 'satellites': False, 'major_repos': ['example/repo']})
        self.write_config('world', {'house': False, 'weather': False, 'phase_hours': {'dawn': 6}})
        profile, _, world, _ = load_configs(self.root)
        self.assertEqual(profile['major_repos'], ['example/repo'])
        self.assertEqual(profile['growth_scale'], .25)
        self.assertIs(profile['satellites'], False)
        self.assertEqual(profile['personal_info'], {'Focus': 'Embedded systems'})
        self.assertEqual(profile['current_activity'], 'Reading')
        self.assertIs(world['house'], False)
        self.assertIs(world['weather'], False)

    def test_public_loader_does_not_read_local_private_file(self):
        self.write_config('world.private', {'routine_seed': 'private marker'})
        _, _, world, _ = load_configs(self.root)
        self.assertNotIn('routine_seed', world)

    def test_public_config_errors_do_not_echo_rejected_values_or_unknown_keys(self):
        for name, settings, field in (
            ('profile', None, 'profile.jsonc'),
            ('profile', {'personal_info': {'Private marker': ['Private marker']}}, 'personal_info'),
            ('profile', {'current_activity': None}, 'current_activity'),
            ('profile', {'username': 5}, 'username'),
            ('profile', {'links': ['Private marker']}, 'links'),
            ('repos', {'exclude_repos': 'Private marker'}, 'exclude_repos'),
            ('repos', {'growth_scale': True}, 'growth_scale'),
            ('repos', {'growth_scale': 3.01}, 'growth_scale'),
            ('repos', {'max_planets': 13}, 'max_planets'),
            ('repos', {'comets': 0}, 'comets'),
            ('study', {'logos': []}, 'logos'),
            ('study', {'cards': [{'title': 'Rust', 'progress': True}]}, 'progress'),
            ('study', {'badge_thresholds': [0, 20, 20, 60, 80]}, 'badge_thresholds'),
            ('world', {'phase_hours': {'dawn': 24}}, 'phase_hours'),
            ('world', {'meal_hours': [False]}, 'meal_hours'),
            ('world', {'traffic': 'false'}, 'traffic'),
            ('world', {'latitude': 'Private marker'}, 'world.jsonc'),
            ('world', {'longitude': 'Private marker'}, 'world.jsonc'),
            ('world', {'routine_seed': 'Private marker'}, 'world.jsonc'),
            ('world', {'location': 'Private marker'}, 'world.jsonc'),
            ('world', {'Private marker': True}, 'world.jsonc'),
            ('appearance', None, 'appearance.jsonc'),
        ):
            with self.subTest(name=name, field=field):
                self.write_config(name, settings)
                with self.assertRaisesRegex(ValueError, field) as caught:
                    load_configs(self.root)
                self.assertNotIn('Private marker', str(caught.exception))
                self.write_config(name, {})

    def test_invalid_jsonc_reports_filename_without_contents(self):
        path = self.root / 'config' / 'world.jsonc'
        path.write_bytes(b'{"routine_seed":"Private marker",?}')
        with self.assertRaisesRegex(ValueError, 'world.jsonc') as caught:
            load_configs(self.root)
        self.assertNotIn('Private marker', str(caught.exception))
        self.assertTrue(caught.exception.__suppress_context__)

    def test_split_configs_preserve_legacy_settings(self):
        # Use a fixture so edits to the shipped config never break the test or CI.
        legacy_profile = {
            'username': None, 'instagram': 'example', 'bio': '', 'headline': 'Linux Explorer',
            'descriptions': ['I learn by building.'], 'interests': ['Open source'],
            'links': [{'label': 'Website', 'url': 'https://example.com'}],
            'major_repos': ['lab'], 'minor_repos': ['notes'], 'exclude_repos': ['example/example'],
            'max_planets': 8, 'seed': 217414244, 'logos': {'Rust': 'custom/rust.svg'},
        }
        legacy_study = {'badge_thresholds': [0, 20, 40, 60, 80], 'cards': [
            {'title': 'Rust', 'language': 'Rust', 'progress': 0,
             'repositories': ['example/rustlings'], 'resources': [
                 {'label': 'The Rust Book', 'url': 'https://doc.rust-lang.org/book/'},
             ]},
        ]}
        legacy_world = {'seed': 27, 'meal_hours': [7, 13, 20],
                        'phase_hours': {'dawn': 6, 'day': 8, 'dusk': 17, 'night': 19}}
        repo_keys = {'major_repos', 'minor_repos', 'exclude_repos', 'max_planets', 'seed'}
        self.write_config('profile', {key: value for key, value in legacy_profile.items()
                                      if key not in repo_keys | {'logos'}})
        self.write_config('repos', {key: legacy_profile[key] for key in repo_keys})
        self.write_config('study', {**legacy_study, 'logos': legacy_profile['logos']})
        self.write_config('world', legacy_world)

        profile, study, world, _ = load_configs(self.root)
        self.assertEqual({**{key: profile[key] for key in legacy_profile if key != 'logos'},
                          'logos': study['logos']}, legacy_profile)
        self.assertNotIn('logos', profile)
        self.assertEqual({key: study[key] for key in legacy_study}, legacy_study)
        self.assertEqual({key: world[key] for key in legacy_world}, legacy_world)
