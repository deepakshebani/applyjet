"""The check of the agent files (tools/check_agents.py): it needs only Python, finds what is wrong, and repairs only the quotes of a description.
    python tests/test_agents.py"""
import contextlib
import io
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_agents as ca


class Agents(unittest.TestCase):
    def look(self, name, text):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, name)
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            old, ca.D, out = ca.D, t, io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    code = ca.main()
            finally:
                ca.D = old
            with open(p, encoding="utf-8", newline="") as f:
                return code, out.getvalue(), f.read()

    def test_ours(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ca.main(), 0, out.getvalue())

    def test_only_python(self):
        with open(ca.__file__, encoding="utf-8") as f:
            names = re.findall(r"^(?:import|from) (.+)", f.read(), re.M)
        self.assertEqual(names, ["glob, os, re, sys"])

    def test_quotes(self):
        for end in ("\n", "\r\n"):
            code, out, text = self.look("scout.md", end.join(["---", "name: scout", 'description: Finds jobs: "fresh" ones', "tools: Read, Write", "---", "Text", ""]))
            self.assertEqual((code, text), (0, end.join(["---", "name: scout", "description: \"Finds jobs: 'fresh' ones\"", "tools: Read, Write", "---", "Text", ""])), out)
            self.assertIn("tools: 2", out)

    def test_wrong(self):
        good = "---\nname: scout\ndescription: \"Finds jobs\"\n---\nText\n"
        self.assertEqual(self.look("scout.md", good)[0], 0)
        for text, why in ((good.replace("scout", "scour"), "its name is scour"), (good.replace("name: scout\n", ""), "no name"), (good.replace("\n---\nText", "\nText"), "a second --- line"),
                          ("\n" + good, "must start with ---"), (good.replace("name:", "name"), "not \"name: value\""), (good.replace("\n---\nText", "\ntools: *\n---\nText"), "tools needs quotes"),
                          (good.replace("\n---\nText", "\nname: scout\n---\nText"), "name is there twice"), (good.replace("name: scout", "name: \"scout"), "do not close"), (good.replace('"Finds jobs"', '""'), "no description")):
            code, out, after = self.look("scout.md", text)
            self.assertEqual(code, 1, text)
            self.assertIn(why, out)
            self.assertEqual(after, text, "a file that is not right stays as it is")

    def test_no_files(self):
        old, ca.D = ca.D, os.path.join(ROOT, "tests", "no such folder")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ca.main(), 1)
        finally:
            ca.D = old


if __name__ == "__main__":
    unittest.main()
