"""Tests for self-contained learning cards and their local logos."""

import base64
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from solar import cards
from solar.cards import render_card

SVG = "{http://www.w3.org/2000/svg}"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=")


class StudyBadgeTests(unittest.TestCase):
    def test_language_is_spelled_once_in_card_art(self):
        svg = render_card({'title': 'Rust', 'language': 'Rust'}, '')
        root = ET.fromstring(svg)
        self.assertEqual([node.text for node in root.findall(f'.//{SVG}text')], ['Rust'])

    def test_progress_uses_the_five_badge_tiers(self):
        for progress, tier in [(0, 'Copper'), (19, 'Copper'), (20, 'Bronze'),
                               (40, 'Silver'), (60, 'Gold'), (80, 'Platinum'), (100, 'Platinum')]:
            with self.subTest(progress=progress):
                svg = render_card({'title': 'Physics', 'progress': progress}, '')
                self.assertIn(f'>{tier}</text>', svg)
                self.assertIn('id="study-badge"', svg)
        self.assertNotIn('study-badge', render_card({'title': 'Physics'}, ''))

    def test_custom_badge_thresholds_are_validated_and_used(self):
        card = {'title': 'Physics', 'progress': 35}
        self.assertIn('>Gold</text>', render_card(card, '', [0, 10, 20, 30, 40]))
        for bad in ([1, 10, 20, 30, 40], [0, 10, 20, 20, 40], [0, 80, 85, 90, 101], [0, 25, 50]):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'badge_thresholds'):
                render_card(card, '', bad)


class LogoTests(unittest.TestCase):
    def test_import_logo_keeps_bytes_and_refuses_overwrites(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            logo = root / 'sample.png'
            logo.write_bytes(PNG)
            target = root / 'logos'
            self.assertEqual(cards.import_logo(target, logo), 'custom/sample.png')
            self.assertEqual((target / 'custom/sample.png').read_bytes(), PNG)
            with self.assertRaises(FileExistsError):
                cards.import_logo(target, logo)
            bad = root / 'bad.svg'
            bad.write_text('<svg/>')
            with self.assertRaises(ValueError):
                cards.import_logo(target, bad)
            self.assertFalse((target / 'custom/bad.svg').exists())

    def test_all_builtin_logos_are_loadable_original_vectors(self):
        directory = Path(__file__).resolve().parents[1] / "assets" / "solar-logos"
        expected = {"Python", "Rust", "JavaScript", "TypeScript", "HTML", "CSS", "C", "C++",
                    "Shell", "Go", "Java", "PowerShell", "C#", "Lua", "Batchfile",
                    "Ruby", "PHP", "Kotlin", "Swift", "Dart", "R", "Scala", "Perl", "Elixir", "Zig",
                    "Julia", "PostgreSQL", "SQLite", "Dockerfile", "Arduino", "Just"}
        logos = cards.load_logos(directory, {})
        self.assertEqual(set(logos), expected)
        self.assertEqual(set(cards.BUILTIN_LOGO_FILES), expected)
        for language, logo in logos.items():
            with self.subTest(language=language):
                mime, _, contents = logo.partition(',')
                self.assertEqual(mime, "data:image/svg+xml;base64")
                self.assertEqual(base64.b64decode(contents),
                                 (directory / cards.BUILTIN_LOGO_FILES[language]).read_bytes())
                self.assertIn(logo, render_card({"title": f"Learning {language}"}, logo))

    def test_accepts_png_raster_data_but_rejects_markup_renamed_png(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            path = directory / "icon.png"
            path.write_bytes(PNG)
            logos = cards.load_logos(directory, {"Test": path.name})
            self.assertEqual(base64.b64decode(logos["Test"].removeprefix("data:image/png;base64,")), PNG)
            path.write_bytes(b"<svg/>")
            with self.assertRaises(ValueError):
                cards.load_logos(directory, {"Test": path.name})

    def test_rejects_png_with_no_image_data_or_damaged_chunks(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            path = directory / "icon.png"
            for contents in (PNG[:33] + PNG[-12:], PNG[:42] + b"\0" + PNG[43:]):
                path.write_bytes(contents)
                with self.assertRaises(ValueError):
                    cards.load_logos(directory, {"Test": path.name})

    def test_rejects_absolute_parent_and_unsafe_svg_overrides(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "icon.svg").write_text(f'<svg xmlns="{SVG[1:-1]}"><script/></svg>',
                                               encoding="utf-8")
            for filename in (str(directory / "icon.svg"), "../icon.svg", "..\\icon.svg",
                             r"C:icon.svg", "icon.svg"):
                with self.subTest(filename=filename), self.assertRaises(ValueError):
                    cards.load_logos(directory, {"Unsafe": filename})

    def test_rejects_symlink_escape(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            directory = root / "logos"
            directory.mkdir()
            outside = root / "outside.svg"
            outside.write_text(f'<svg xmlns="{SVG[1:-1]}"/>', encoding="utf-8")
            try:
                (directory / "escape.svg").symlink_to(outside)
            except (OSError, NotImplementedError):
                if os.name != "nt":
                    self.skipTest("filesystem does not allow creating symlinks")
                # Junctions exercise the same resolved-root check on Windows without admin privileges.
                outside_dir = root / "external"
                outside_dir.mkdir()
                outside.rename(outside_dir / outside.name)
                junction = directory / "junction"
                result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(junction),
                                         str(outside_dir)], capture_output=True, check=False)
                if result.returncode:
                    self.skipTest("filesystem does not allow creating a junction")
                escape_path = "junction/outside.svg"
            else:
                escape_path = "escape.svg"
            with self.assertRaisesRegex(ValueError, "escapes the logo directory"):
                cards.load_logos(directory, {"Unsafe": escape_path})

    def test_rejects_svg_external_resources_and_active_content(self):
        attacks = (
            '<path d="M0 0h1" fill="uRL(https://example.invalid/p.svg#x)"/>',
            '<path onload="alert(1)"/>',
            '<path style="fill:url(https://example.invalid/p.svg)"/>',
            '<style>@import "https://example.invalid/p.css";</style>',
            '<image href="https://example.invalid/logo.svg"/>',
            '<foreignObject/>',
        )
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            target = directory / "icon.svg"
            documents = [f'<svg xmlns="{SVG[1:-1]}">{attack}</svg>' for attack in attacks]
            documents += [f'{prefix}<svg xmlns="{SVG[1:-1]}"/>' for prefix in (
                '<?xml-stylesheet href="https://example.invalid/p.css"?>',
                '<!DOCTYPE svg [<!ENTITY external SYSTEM "file:///private">]>',
            )]
            for document in documents:
                with self.subTest(document=document), self.assertRaises(ValueError):
                    target.write_text(document, encoding="utf-8")
                    cards.load_logos(directory, {"Unsafe": "icon.svg"})

    def test_loads_original_svg_bytes_from_relative_override(self):
        original = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0h1v1Z"/></svg>'
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "custom").mkdir()
            (directory / "custom/icon.svg").write_bytes(original)
            logos = cards.load_logos(directory, {"Test": "custom/icon.svg"})
        self.assertEqual(logos, {"Test": "data:image/svg+xml;base64," +
                                 base64.b64encode(original).decode("ascii")})


class CardTests(unittest.TestCase):
    def test_progress_renders_explicit_zero_and_one_hundred_but_not_missing(self):
        for progress in (0, 37, 100):
            with self.subTest(progress=progress):
                root = ET.fromstring(render_card({"title": "Drills", "progress": progress}, ""))
                self.assertIn(f"{progress}%", " ".join(root.itertext()))
                self.assertIsNotNone(root.find(f'.//{SVG}g[@id="progress"]'))
        empty = ET.fromstring(render_card({"title": "Drills"}, ""))
        self.assertIsNone(empty.find(f'.//{SVG}g[@id="progress"]'))

    def test_preserves_logo_data_in_an_unfiltered_image(self):
        logo = 'data:image/svg+xml;base64,' + base64.b64encode(
            f'<svg xmlns="{SVG[1:-1]}"><path d="M0 0h1v1Z"/></svg>'.encode()).decode('ascii')
        root = ET.fromstring(render_card({"title": "Python practice"}, logo))
        image = root.find(f".//{SVG}image")
        self.assertIsNotNone(image)
        self.assertEqual(image.get("href"), logo)
        self.assertNotIn("image-rendering", image.attrib)

    def test_rejects_nonlocal_or_unsafe_logo_data_supplied_directly(self):
        script = base64.b64encode(f'<svg xmlns="{SVG[1:-1]}"><script/></svg>'.encode()).decode('ascii')
        for logo in ("https://example.invalid/logo.svg", 'data:image/svg+xml;base64,' + script):
            with self.subTest(logo=logo), self.assertRaises(ValueError):
                render_card({"title": "Drills"}, logo)

    def test_wrapped_content_expands_frame_without_truncating_text(self):
        description = "Learn to write useful functions, handle common mistakes, and test the result. " * 3
        long_title = "Learn Software Engineering and Mentoring Texas Instrumentation"
        root = ET.fromstring(render_card({"title": long_title, "description": description,
                                         "topics": ["Async", "Memory and ownership"]}, ""))
        text_lines = [node.text for node in root.iterfind(f".//{SVG}text")]
        self.assertIn(long_title, " ".join(text_lines))
        self.assertIn(description.strip(), " ".join(text_lines))
        height = int(root.attrib["height"])
        self.assertGreater(height, int(ET.fromstring(render_card({"title": "Short"}, "")).attrib["height"]))
        self.assertTrue(all(int(node.attrib["y"]) < height - 12 for node in root.iterfind(f".//{SVG}text")))

    def test_card_escapes_text_and_omits_repository_links(self):
        svg = render_card({"title": "C < C++ & Rust", "language": "C++",
                           "description": "One > two & three", "topics": ["a & b"],
                           "repositories": ["https://example.com/hidden"]}, "")
        root = ET.fromstring(svg)
        self.assertEqual(root.tag, SVG + "svg")
        for text in ("C < C++ & Rust", "C++", "One > two & three", "a & b"):
            self.assertIn(text, " ".join(root.itertext()))
        self.assertNotIn("example.com", svg)
        self.assertIsNone(root.find(f".//{SVG}a"))
        self.assertNotIn("%", "".join(root.itertext()))
