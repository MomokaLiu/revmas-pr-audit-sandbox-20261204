import json
import unittest
from pathlib import Path
from string import Formatter


class GreetingTests(unittest.TestCase):
    def test_display_names_are_preserved(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "greeting.json"
        template = json.loads(path.read_text())["template"]
        fields = [name for _, name, _, _ in Formatter().parse(template) if name is not None]
        self.assertEqual(fields, ["name"])
        for name in ("Ada", "李明"):
            with self.subTest(name=name):
                self.assertIn(name, template.format(name=name))
