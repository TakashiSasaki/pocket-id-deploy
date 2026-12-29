"""Offline checks for the appearance files in a Pocket ID release."""
import json
import shlex
import struct
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "branding"
CURRENT = Path("/usr/local/lib/pocket-id/current")
ENV = dict(
    shlex.split(line)[0].split("=", 1)
    for line in (ROOT / "pocket-id.env").read_text().splitlines()
    if line and not line.startswith("#")
)
ICONS = {"static-logo-512.png", "static-logo-rounded-512.png", "static-logo.svg"}


class BrandingTests(unittest.TestCase):
    def test_display_and_origin(self):
        self.assertEqual(ENV["APP_URL"], "https://auth.moukaeritai.work")
        self.assertEqual(ENV["APP_NAME"], "moukaeritai.work Auth")
        self.assertRegex(json.loads(ENV["APPEARANCE"])["primary"], r"^#[0-9a-fA-F]{6}$")
        for key in ("LOGO_LIGHT_PATH", "LOGO_DARK_PATH", "FAVICON_PATH"):
            self.assertEqual(Path(ENV[key]), CURRENT / "branding/auth.svg")
        self.assertEqual(
            Path(ENV["EMAIL_LOGO_PATH"]), CURRENT / "branding/img/static-logo-rounded-512.png"
        )

    def test_standalone_svg(self):
        for file in (BRAND / "auth.svg", BRAND / "img/static-logo.svg"):
            with self.subTest(file=file):
                svg = ET.parse(file).getroot()
                self.assertEqual(svg.attrib["viewBox"], "0 0 128 128")
                self.assertTrue(svg.findall(".//{http://www.w3.org/2000/svg}path"))
                for element in svg.iter():
                    self.assertIn(element.tag.split("}")[-1], {"svg", "title", "rect", "g", "path"})
                    for attribute, value in element.attrib.items():
                        self.assertFalse(attribute.lower().startswith("on"))
                        self.assertFalse(attribute.endswith("href"))
                        self.assertNotIn("url(", value.lower())

    def test_fixed_manifest_icons(self):
        caddy = (ROOT / "auth.caddy").read_text()
        matcher, = [line for line in caddy.splitlines() if line.strip().startswith("@brandIcons ")]
        self.assertEqual(matcher.split()[:2], ["@brandIcons", "path"])
        self.assertEqual(set(matcher.split()[2:]), {"/img/" + name for name in ICONS})
        self.assertIn("root * " + str(CURRENT / "branding"), caddy)
        self.assertEqual({p.name for p in (BRAND / "img").iterdir()}, ICONS)
        for icon in (BRAND / "img").glob("*.png"):
            with self.subTest(icon=icon):
                header = icon.read_bytes()[:26]
                self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", header[16:24]), (512, 512))
                # Truecolor with an alpha channel for the rounded icon only.
                self.assertEqual(header[25], 6 if "rounded" in icon.name else 2)
