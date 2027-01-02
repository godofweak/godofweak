from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from solar.publish import build_outputs, load_world, publish, public_snapshot, resolve_username


class PublishTests(unittest.TestCase):
    def test_account_detection_uses_authentication_or_offline_snapshot(self):
        client = Mock(token='present')
        client.request.return_value = ({'login': 'detected'}, {})
        with patch.dict('os.environ', {}, clear=True):
            self.assertEqual(resolve_username({}, {}, client, False), 'detected')
            self.assertEqual(resolve_username({}, {'username': 'offline'}, client, True), 'offline')
        client.request.assert_called_once_with('https://api.github.com/user')

    def test_private_world_overrides_do_not_go_into_the_public_snapshot(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'world.private.jsonc'
            path.write_text('{"latitude": 8.4, "longitude": 76.1, "routine_seed": "do not publish"}')
            world = load_world({'seed': 4}, path, '{"routine_seed":"secret wins"}')
        self.assertEqual(world, {'seed': 4, 'latitude': 8.4, 'longitude': 76.1, 'routine_seed': 'secret wins'})
        old = {'weather': {'temperature': 27}, 'weather_location': [8.4, 76.1],
               'status': {'weather': 'live', 'streak': 'live'}, 'activity': {'streak': 10}}
        self.assertEqual(public_snapshot(old), {'status': {'streak': 'live'}, 'activity': {'streak': 10}})
        self.assertIn('weather', old)

    def test_preview_uses_the_same_standalone_images_as_the_readme(self):
        outputs = build_outputs({'username': 'godofweak'}, {'cards': [{'title': 'Learning C'}]}, {},
                                {'profile': {'bio': 'A < B'}, 'repos': [], 'activity': {}}, {},
                                datetime(2026, 12, 31, tzinfo=timezone.utc))
        readme, preview = outputs['README.md'], outputs['preview.html']
        self.assertNotIn('src=""', preview)
        self.assertIn('A &lt; B', preview)
        for file, contents in outputs.items():
            if file.endswith('.svg'):
                self.assertTrue(ET.fromstring(contents).tag.endswith('}svg'))
                self.assertFalse(any(line and not line.strip() for line in contents.splitlines()), file)
                self.assertIn(file, readme)
                self.assertIn(file, preview)
        self.assertNotIn('](null)', readme)

    def test_banner_identity_and_manga_panels_replace_the_text_title(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        config = {'username': 'godofweak', 'instagram': 'god.of.weak', 'headline': 'Student',
                  'personal_info': {'Focus': 'Electronics', 'Empty': ' '}, 'interests': ['Python', 'Python']}
        profile = {'name': 'Sample Name', 'bio': 'A small bio', 'followers': 3}
        out = build_outputs(config, {}, {}, {'profile': profile}, {}, now)
        readme = out['README.md']
        self.assertTrue(readme.startswith('![Animated pixel-art countryside'))
        self.assertLess(readme.index('/village.svg'), readme.index('/identity.svg'))
        for document in (readme, out['preview.html']):
            positions = [document.index(f'/panel-{feature}.svg') for feature in ('about', 'bio', 'interests', 'status')]
            self.assertEqual(positions, sorted(positions))
        self.assertEqual(readme.count('<p><img src="assets/solar/panel-'), 4)
        self.assertIn('href="https://www.instagram.com/god.of.weak/"', readme)
        self.assertNotIn('## Countryside', readme)
        self.assertNotIn('SOLAR PROFILE ·', readme)
        self.assertNotIn('Empty:', readme)
        self.assertIn('## REPO SYSTEM', readme)

    def test_appearance_orders_sections_hides_features_and_changes_motion_speed(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        args = ({'username': 'godofweak'}, {'cards': [{'title': 'Python'}]}, {}, {'profile': {'bio': 'A bio'}}, {}, now)
        default = build_outputs(*args)
        adjusted = build_outputs(*args, {'animation_speed': 2, 'theme': 'paper', 'features': {'bio': False},
                                         'section_order': ['study', 'profile', 'repos', 'city']})
        readme = adjusted['README.md']
        self.assertNotIn('panel-bio', readme)
        self.assertLess(readme.index('## STUDY'), readme.index('## REPO SYSTEM'))
        self.assertIn('color-scheme:light', adjusted['preview.html'])
        def timing(files):
            root = ET.fromstring(files['assets/solar/orbits.svg'])
            effect = next(node for node in root.iter() if node.tag.endswith('}animate'))
            return float(effect.get('dur')[:-1])
        self.assertAlmostEqual(timing(adjusted), timing(default) / 2, places=3)

    def test_learning_links_are_opt_in_and_unsafe_links_are_omitted(self):
        result = build_outputs({'username': 'godofweak', 'instagram': None},
                               {'cards': [{'title': 'Learning Rust', 'repositories': ['godofweak/rustlings', '', 'javascript:alert(1)']}]},
                               {}, {'profile': {}, 'repos': [], 'activity': {}}, {},
                               datetime(2026, 12, 31, tzinfo=timezone.utc))
        self.assertIn('https://github.com/godofweak/rustlings', result['README.md'])
        self.assertNotIn('javascript:', result['README.md'])
        self.assertNotIn('Instagram', result['README.md'])

    def test_study_links_are_inside_each_card_and_invalid_links_are_hidden(self):
        result = build_outputs({'username': 'godofweak'}, {'cards': [{
            'title': 'Rust', 'progress': 65, 'repositories': ['godofweak/rustlings'],
            'resources': [{'label': 'The Rust Book', 'url': 'https://doc.rust-lang.org/book/'},
                          {'label': 'Invisible', 'url': 'javascript:alert(1)'}],
        }]}, {'location': 'PRIVATE SAMPLE'}, {'profile': {}, 'repos': [], 'activity': {}}, {},
            datetime(2026, 12, 31, tzinfo=timezone.utc))
        for key, wrapper, closing in [('README.md', '<table', '</table>'), ('preview.html', '<article', '</article>')]:
            doc = result[key]
            card = doc[doc.index(wrapper):doc.index(closing)]
            self.assertIn('STUDY', doc)
            self.assertIn('https://doc.rust-lang.org/book/', card)
            self.assertIn('https://github.com/godofweak/rustlings', card)
            self.assertNotIn('PRIVATE SAMPLE', doc)
            self.assertNotIn('Invisible', doc)
        self.assertIn('id="open-link-edge"', result['assets/solar/learning-01.svg'])
        self.assertNotIn('<p class="study-links">', result['README.md'])
        self.assertIn('<div class="study-links">', result['preview.html'])

    def test_excluded_projects_are_not_listed_but_account_statistics_remain(self):
        profile_repo = 'https://github.com/godofweak/godofweak'
        allowed = 'https://github.com/godofweak/rustlings'
        output = build_outputs({'username': 'godofweak', 'exclude_repos': ['godofweak']},
                               {'cards': [{'title': 'Projects', 'repositories': ['godofweak/godofweak', 'godofweak/rustlings']}]},
                               {}, {'profile': {'public_repos': 2}, 'repos': [
                                   {'name': 'godofweak', 'html_url': profile_repo},
                                   {'name': 'rustlings', 'html_url': allowed}]}, {}, datetime(2026, 12, 31, tzinfo=timezone.utc))
        for name in ('README.md', 'preview.html'):
            self.assertNotIn(profile_repo, output[name])
            self.assertIn(allowed, output[name])
            self.assertIn('Public repositories: 2', output[name])

    def test_only_previous_generated_cards_are_removed(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            publish(root, {'assets/solar/learning-01.svg': 'old', 'assets/solar/my-art.svg': 'keep'}, True)
            publish(root, {'README.md': 'new', 'preview.html': 'preview'}, False)
            self.assertFalse((root / 'assets/solar/learning-01.svg').exists())
            self.assertEqual((root / 'assets/solar/my-art.svg').read_text(), 'keep')
            self.assertFalse((root / 'preview.html').exists())

    def test_failed_write_restores_previous_publication(self):
        from solar.data import atomic_write
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'README.md').write_text('last good')

            def fail_second(path, data):
                if path.name == 'preview.html':
                    raise OSError('interrupted write')
                atomic_write(path, data)

            with patch('solar.publish.atomic_write', side_effect=fail_second), self.assertRaises(OSError):
                publish(root, {'README.md': 'replacement', 'preview.html': 'new'})
            self.assertEqual((root / 'README.md').read_text(), 'last good')
            self.assertFalse((root / 'preview.html').exists())
