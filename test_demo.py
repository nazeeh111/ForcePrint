"""Check the published example against the locked values and geometry."""
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import demo
from forceprint import read


class DemoTest(unittest.TestCase):
    def test_chart(self):
        lock = demo.example()
        source = Path("transfer/example.svg").read_text()
        self.assertEqual(source, demo.figure(lock) + "\n")
        svg = ET.fromstring(source)
        self.assertEqual(svg.findtext("{*}metadata"), "Forecast SHA-256 " + lock["sha256"])

        def unpack(name):
            values = svg.find(".//{*}" + name).get("points")
            return [((float(x) - 674) / 229, (385 - float(y)) / 160)
                    for x, y in (pair.split(",") for pair in values.split())]

        curve = unpack("polyline")
        envelope = unpack("polygon")
        dots = svg.findall(".//{*}circle")[-len(curve):]
        self.assertEqual(len(envelope), 2 * len(curve))
        for i, ((d, request), f, (a, b)) in enumerate(demo.knots(lock)):
            self.assertAlmostEqual((float(dots[i].get("cx")) - 674) / 229, d)
            self.assertAlmostEqual((385 - float(dots[i].get("cy"))) / 160, request)
            for (x, y), expected in [(curve[i], f), (envelope[i], a), (envelope[-i-1], b)]:
                self.assertAlmostEqual(x, d)
                self.assertAlmostEqual(y, expected, delta=.000004)
                self.assertTrue(0 <= x <= 2 and 0 <= y <= 1.6)

        parts = [r for r in svg.findall(".//{*}rect") if r.get("fill") == "#006b66"]
        gs = [*lock["plan"]["coupon"], lock["prediction"]["geometry"]]
        for rect, (length, width, _) in zip(parts, gs, strict=True):
            self.assertEqual(float(rect.get("width")) / 5, length + 2)
            self.assertEqual(float(rect.get("height")) / 5, width)

    def test_changed_reading(self):
        def altered(path):
            data = read(path)
            if path == "transfer/synthetic.json":
                data[0] -= .005
            return data
        with patch.object(demo, "read", altered):
            with self.assertRaisesRegex(ValueError, "commitment"):
                demo.example()
