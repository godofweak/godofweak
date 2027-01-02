import unittest
import xml.etree.ElementTree as ET

from solar.orbits import render_orbits


SVG = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}"
PNG = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABAQAAAAA3bvkkAAAACk"
       "lEQVQI12NoAAAAggCB3UNq9AAAAABJRU5ErkJggg==")


def draw(*, streak=None, **kwargs):
    inputs = dict(config={}, repos=[], profile={}, activity={"streak": streak}, avatar_data="", logos={})
    inputs.update(kwargs)
    return ET.fromstring(render_orbits(**inputs))


def repository(name, **attrs):
    return dict({"name": name, "languages": {}, "stargazers_count": 0, "forks_count": 0,
                 "size": 1, "fork": False, "archived": False}, **attrs)


class StreakTests(unittest.TestCase):
    def test_each_day_fills_or_upgrades_one_ordered_position(self):
        cases = {
            0: [(100, "empty")],
            1: [(1, "white"), (99, "empty")],
            100: [(100, "white")],
            101: [(1, "blue"), (99, "white")],
            201: [(1, "green"), (99, "blue")],
            401: [(1, "red"), (99, "gold")],
            501: [(100, "red")],
        }
        for streak, runs in cases.items():
            with self.subTest(streak=streak):
                root = draw(streak=streak)
                dots = root.findall(f".//{SVG}g[@id='streak-dots']/{SVG}circle")
                self.assertEqual([int(dot.get("data-position")) for dot in dots], list(range(1, 101)))
                self.assertEqual([dot.get("data-tier") for dot in dots], [tier for n, tier in runs for _ in range(n)])
                self.assertEqual(len({(dot.get('cx'), dot.get('cy')) for dot in dots}), 100)
                overflow = root.find(f".//{SVG}text[@id='streak-overflow']")
                if streak > 500:
                    self.assertIsNotNone(overflow)
                    self.assertIn(f"+{streak - 500}", overflow.text)
                else:
                    self.assertIsNone(overflow)

    def test_unavailable_streak_is_not_reported_as_zero(self):
        root = draw(activity={"streak": None, "events": [{"repo": "user/repo", "type": "PushEvent", "date": "2026-12-30"}]})
        self.assertIn("unavailable", root.find(f"{SVG}desc").text.lower())
        self.assertIsNone(root.find(f".//*[@id='streak-status']"))
        dots = root.findall(f".//{SVG}g[@id='streak-dots']/{SVG}circle")
        self.assertEqual([dot.get("data-tier") for dot in dots], ["empty"] * 100)


class PlanetTests(unittest.TestCase):
    def test_forks_and_empty_repositories_are_not_promoted_by_manual_size(self):
        root = draw(config={'major_repos': ['fork', 'empty']}, repos=[
            repository('fork', fork=True), repository('empty', size=0), repository('main')])
        self.assertEqual([node.get('data-repo') for node in root.findall(f'.//{SVG}g[@data-repo]')], ['main'])

    def test_exclusions_win_over_rank_and_manual_overrides_without_changing_streak(self):
        profile = repository('godofweak', size=10**8, stargazers_count=1000, languages={'Python': 100})
        kept = repository('rustlings')
        config = {'username': 'godofweak', 'major_repos': ['godofweak'], 'exclude_repos': ['GodOfWeak/GodOfWeak']}
        root = draw(config=config, repos=[profile, kept], streak=101, logos={'Python': PNG})
        control = draw(config=config, repos=[kept], streak=101, logos={'Python': PNG})
        self.assertEqual(ET.tostring(root), ET.tostring(control))
        self.assertIn('101 days', root.find(f'{SVG}desc').text)

    def test_configured_major_and_minor_repositories_get_priority_within_cap(self):
        root = draw(config={"major_repos": ["one"], "minor_repos": ["two"], "max_planets": 2}, repos=[
            repository("popular", stargazers_count=90), repository("two"), repository("one"),
        ])
        planets = root.findall(f".//{SVG}g[@data-repo]")
        self.assertEqual([planet.get("data-repo") for planet in planets], ["one", "two"])
        self.assertGreater(float(planets[0].get("data-diameter")), float(planets[1].get("data-diameter")))
        for planet in planets:
            name = planet.get("data-repo")
            label = root.find(f".//{SVG}g[@data-repo-label='{name}']")
            self.assertIsNotNone(label)
            self.assertIn(name, [text.text for text in label.iter(f"{SVG}text")])
        self.assertFalse(draw(config={"max_planets": 0}, repos=[repository("one")]).findall(f".//{SVG}g[@data-repo]"))

    def test_tracks_and_planets_fit_viewbox_at_geometry_cap(self):
        roots = [draw(config={"seed": 9, "max_planets": 1000},
                      repos=[repository(f"project-{index}", size=index) for index in direction])
                 for direction in (range(100), reversed(range(100)))]
        self.assertEqual(ET.tostring(roots[0]), ET.tostring(roots[1]))
        root = roots[0]
        self.assertEqual(root.get("role"), "img")
        self.assertTrue(root.get("aria-labelledby"))
        _, _, width, height = map(float, root.get("viewBox").split())
        self.assertEqual(width, 960)
        tracks = {track.get("id"): track for track in root.findall(f".//{SVG}ellipse[@data-orbit]")}
        planets = root.findall(f".//{SVG}g[@data-repo]")
        self.assertEqual(len(planets), 12)
        self.assertGreaterEqual(len({planet.get("data-track") for planet in planets}), 4)
        self.assertGreaterEqual(len({planet.get("data-diameter") for planet in planets}), 4)
        for planet in planets:
            with self.subTest(repo=planet.get("data-repo")):
                track = tracks[planet.get("data-track")]
                cx, cy, rx, ry = (float(track.get(key)) for key in ("cx", "cy", "rx", "ry"))
                radius = float(planet.get("data-diameter")) / 2
                self.assertGreater(cx - rx - radius, 0)
                self.assertLess(cx + rx + radius, width)
                satellite_clearance = radius * 4 / 3 + 5 + .76 * (radius * 2 / 3) + .5
                self.assertGreater(cy - ry - satellite_clearance, 77)  # Below the header.
                self.assertLess(cy + ry + radius + 25, height - 58)  # Above the footer.
                position = planet.find(f"{SVG}g[@transform]")
                self.assertIsNotNone(position)
                x, y = map(float, position.get("transform").removeprefix("translate(").removesuffix(")").split())
                self.assertAlmostEqual(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2, 1, places=3)
                motion = position.find(f".//{SVG}animateMotion")
                self.assertIsNotNone(motion)
                self.assertTrue(motion.get("path").startswith("M0 0 A"))
                self.assertEqual(motion.get("repeatCount"), "indefinite")
                art = planet.find(f".//{SVG}g[@shape-rendering='crispEdges']")
                self.assertIsNotNone(art)
                self.assertGreaterEqual(len(art.findall(f"{SVG}path")), 4)

    def test_labels_follow_the_planets_in_a_separate_overlay(self):
        root = draw(repos=[repository("one"), repository("two")])
        planets = root.find(f"{SVG}g[@id='repository-planets']")
        labels = root.find(f"{SVG}g[@id='planet-labels']")
        self.assertIsNotNone(planets)
        self.assertIsNotNone(labels)
        self.assertGreater(list(root).index(labels), list(root).index(planets))
        for planet, label in zip(planets, labels, strict=True):
            self.assertEqual(planet.get("data-repo"), label.get("data-repo-label"))
            self.assertEqual(planet.find(f"{SVG}g").get("transform"), label.find(f"{SVG}g").get("transform"))
            self.assertEqual(planet.find(f".//{SVG}animateMotion").attrib, label.find(f".//{SVG}animateMotion").attrib)

    def test_avatar_is_embedded_and_labels_are_safely_escaped(self):
        name = 'A&<"solar">'
        root = draw(config={"username": "user"}, repos=[repository(name, html_url="https://invalid.example/")],
                    profile={"name": name + "\x01"}, avatar_data=PNG)
        self.assertIn(name, root.find(f"{SVG}title").text)
        avatar = root.find(f".//{SVG}image[@id='sun-avatar']")
        self.assertIsNotNone(avatar)
        self.assertEqual(avatar.get(XLINK + "href"), PNG)
        self.assertTrue(avatar.get("clip-path").startswith("url(#"))
        self.assertIsNone(draw(avatar_data="https://invalid.example/").find(f".//{SVG}image"))
        self.assertNotIn("https://invalid.example/", ET.tostring(root).decode())
        self.assertIsNone(root.find(f".//{SVG}script"))

    def test_satellites_use_per_repo_language_bytes_and_only_bundled_images(self):
        root = draw(repos=[repository("main", language="Python", languages={
            "Python": 300, "Ruby": 150, "No logo": 100, "Remote": 50, "Empty": 0,
        }), repository("secondary", language="Python", languages={"Ruby": 80, "Python": 20})],
            logos={"Python": PNG, "Ruby": PNG, "Remote": "https://invalid.example/logo.svg", "Empty": PNG})
        planets = {planet.get("data-repo"): planet for planet in root.findall(f".//{SVG}g[@data-repo]")}
        for repo, ratios in (("main", {"Python": 1, "Ruby": .5}), ("secondary", {"Python": .25, "Ruby": 1})):
            planet = planets[repo]
            satellite_group = planet.find(f'.//{SVG}g[@class="language-satellites"]')
            self.assertEqual(len(satellite_group.findall(f'.//{SVG}animateMotion')), len(ratios))
            satellites = {image.get("data-language"): image for image in planet.findall(f".//{SVG}image")}
            self.assertEqual(set(satellites), set(ratios))
            diameter = float(planet.get("data-diameter"))
            for language, ratio in ratios.items():
                satellite = satellites[language]
                for axis in ("height", "width"):
                    self.assertLessEqual(float(satellite.get(axis)), diameter / 3)
                    self.assertAlmostEqual(float(satellite.get(axis)), diameter / 3 * ratio, places=2)
                self.assertEqual(satellite.get(XLINK + "href"), PNG)
                self.assertEqual(satellite.get("image-rendering"), "auto")
        languages = planets["main"].find(f"{SVG}desc")
        self.assertIsNotNone(languages)
        self.assertIn("No logo: 100 bytes", languages.text)
        self.assertIn("Remote: 50 bytes", languages.text)

    def test_language_without_byte_counts_does_not_create_a_satellite(self):
        root = draw(repos=[repository("main", language="Python")], logos={"Python": PNG})
        self.assertFalse(root.findall(f".//{SVG}image"))


class ActivityTests(unittest.TestCase):
    def test_only_supplied_events_create_comets(self):
        events = [
            {"repo": "team/a&b", "type": "PushEvent", "date": "2026-12-30"},
            {"repo": "team/c", "type": "IssuesEvent", "date": "2026-12-29"},
        ]
        root = draw(activity={"streak": 2, "events": events, "source": "Actual source"})
        comets = root.findall(f".//{SVG}g[@data-event-type]")
        self.assertEqual([(comet.get("data-event-repo"), comet.get("data-event-type"))
                          for comet in comets], [(events[0]['repo'], events[0]['type'])])
        self.assertNotIn('2026-12-', ET.tostring(root, encoding='unicode'))
        self.assertTrue(all(comet.find(f"{SVG}title") is not None for comet in comets))
        self.assertNotIn("Actual source", [node.text for node in root.iter(f"{SVG}text")])
        self.assertFalse(draw(streak=501).findall(f".//{SVG}g[@data-event-type]"))

    def test_only_the_newest_comet_is_shown_and_most_of_its_cycle_is_hidden(self):
        events = [{"repo": f"team/repo-{day}", "type": "PushEvent", "date": f"2026-12-{day:02}"} for day in range(1, 11)]
        root = draw(activity={"events": events})
        comets = root.findall(f".//{SVG}g[@data-event-type]")
        self.assertEqual([comet.get("data-event-repo") for comet in comets], ['team/repo-10'])
        motion = comets[0].find(f".//{SVG}animate[@attributeName='opacity']")
        self.assertEqual(motion.get('values').split(';')[:2], ['0', '0'])
        self.assertGreater(float(motion.get('keyTimes').split(';')[1]), .65)

    def test_stars_have_varied_reproducible_twinkle_timings(self):
        def timings(seed):
            root = draw(config={"seed": seed})
            stars = root.findall(f".//{SVG}g[@id='starfield']//{SVG}animate[@attributeName='opacity']")
            return [(star.get("dur"), star.get("begin")) for star in stars]

        timing = timings(44)
        self.assertGreaterEqual(len(set(timing)), 8)
        self.assertEqual(timing, timings(44))
        self.assertNotEqual(timing, timings(45))

    def test_all_streak_stars_glow_at_independent_rates(self):
        root = draw(streak=415)
        dots = root.findall(f".//{SVG}g[@id='streak-dots']/{SVG}circle")
        self.assertEqual(len(dots), 100)
        animations = [dot.find(f"{SVG}animate") for dot in dots]
        self.assertTrue(all(animation is not None for animation in animations))
        self.assertGreater(len({animation.get('dur') for animation in animations}), 90)
        self.assertGreater(len({animation.get('values') for animation in animations}), 30)

    def test_sky_positions_stay_stable_when_streak_changes_and_legend_is_compact(self):
        def locations(root):
            return [(int(star.get('cx')), int(star.get('cy'))) for star in root.findall(f'.//{SVG}g[@id="streak-dots"]/{SVG}circle')]
        root = draw(streak=502)
        self.assertEqual(locations(root), locations(draw(streak=0)))
        self.assertNotEqual(locations(root), locations(draw(streak=502, config={'seed': 6})))
        positions = locations(root)
        self.assertEqual(len(set(positions)), 100)
        self.assertTrue(all(40 <= x <= 920 and 78 < y < 431 for x, y in positions))
        legend = root.find(f'.//{SVG}g[@id="star-legend"]')
        self.assertEqual([n.text for n in legend.findall(f'{SVG}text')],
                         ['DAYS PER STAR', 'White 1', 'Blue 2', 'Green 3', 'Gold 4', 'Red 5', '+2 overflow days'])

    def test_project_grows_with_real_repository_metadata(self):
        def diameter(size, stars):
            root = draw(repos=[repository('grow', size=size, stargazers_count=stars)])
            return float(root.find(f".//{SVG}g[@data-repo='grow']").get('data-diameter'))
        self.assertLess(diameter(20, 0), diameter(180, 2))
        self.assertLess(diameter(180, 2), diameter(100_000, 45))
