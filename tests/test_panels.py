"""Tests for offline manga profile panels."""

from base64 import b64decode
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from solar import panels
from solar.cards import load_logos
from solar.panels import render_panel

SVG = "{http://www.w3.org/2000/svg}"
PALETTE = {"panel": "#171526", "ink": "#fff2dc", "accent": "#f09c6e",
           "muted": "#a69ab4", "edge": "#544666"}
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="


class PanelTests(unittest.TestCase):
    def test_panel_wraps_text_and_grows_without_losing_content(self):
        text = "Café & <work> " * 8 + "測試" * 32
        short = ET.fromstring(render_panel("BIO", ["One line"], PALETTE))
        tall = ET.fromstring(render_panel("BIO", [text], PALETTE))
        self.assertGreater(int(tall.get("height")), int(short.get("height")))
        self.assertEqual(tall.get("width"), "510")
        visible = "".join(node.text for node in tall.iter(SVG + "text"))
        self.assertEqual("".join(visible.split()).removeprefix("BIO"), "".join(text.split()))
        self.assertIsNone(tall.find(".//" + SVG + "work"))

    def test_each_panel_has_distinct_line_art(self):
        motifs = set()
        for label in ("BIO", "ABOUT ME", "INTERESTS", "STATUS"):
            root = ET.fromstring(render_panel(label, ["Body"], PALETTE))
            self.assertEqual(root.findtext(SVG + "title"), label)
            motifs.add(tuple(node.get("d") for node in root.iter(SVG + "path")))
        self.assertEqual(len(motifs), 4)

    def test_panel_rejects_paint_server_urls(self):
        with self.assertRaises(ValueError):
            render_panel("BIO", ["Hello"], {**PALETTE, "ink": "url(https://example.invalid/a)"})

    def test_identity_embeds_original_photo_and_only_shows_username(self):
        root = ET.fromstring(panels.render_identity("alice", PNG, PALETTE))
        self.assertEqual([node.text for node in root.iter(SVG + "text")], ["@alice"])
        self.assertEqual(root.find(".//" + SVG + "image").get("href"), PNG)

    def test_identity_omits_external_or_invalid_avatar(self):
        for avatar in ("https://example.invalid/photo.png", 'data:image/png;base64,AAAA', ""):
            with self.subTest(avatar=avatar):
                root = ET.fromstring(panels.render_identity("alice", avatar, PALETTE))
                self.assertIsNone(root.find(".//" + SVG + "image"))
                self.assertEqual(root.findtext(SVG + "title"), "@alice")

    def test_button_embeds_the_original_instagram_svg_without_links(self):
        directory = Path(__file__).resolve().parents[1] / "assets" / "solar-logos"
        logo = load_logos(directory, {"Instagram": "instagram.svg"})["Instagram"]
        label = "@user_with_a_long_instagram_name"
        social = ET.fromstring(panels.render_button(label, PALETTE, logo))
        year = ET.fromstring(panels.render_button("← 2025", PALETTE))
        image = social.find(".//" + SVG + "image")
        self.assertEqual(b64decode(image.get("href").split(",", 1)[1]), (directory / "instagram.svg").read_bytes())
        self.assertEqual(social.findtext(SVG + "title"), label)
        self.assertGreater(int(social.get("width")), int(year.get("width")))
        self.assertIsNone(social.find(".//" + SVG + "a"))
        self.assertIsNone(year.find(".//" + SVG + "image"))

    def test_button_rejects_active_svg_even_in_a_data_uri(self):
        script = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPjxzY3JpcHQvPjwvc3ZnPg=="
        with self.assertRaises(ValueError):
            panels.render_button("@alice", PALETTE, script)
