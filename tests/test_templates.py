import unittest
from pathlib import Path
from jinja2 import Environment
class Templates(unittest.TestCase):
    def test_parse(self):
        for p in Path('templates').glob('*.html'):
            with self.subTest(p=p): Environment().parse(p.read_text())
