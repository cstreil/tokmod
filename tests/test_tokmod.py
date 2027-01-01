import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tokmod import Error, agent, paths, profiles
from tokmod.keys import parse, show
from tokmod.shortcuts import plan, quote

CLOSE, OVERVIEW, LOCK = ("kwin", "Window Close"), ("kwin", "Overview"), ("ksmserver", "Lock Session")


def seq(*names):
    return [parse(name) for name in names]


class Keys(unittest.TestCase):
    def test_codes_are_those_of_qt(self):
        self.assertEqual(parse("Meta+b")[0], 268435522)  # from the KDE forum, used with setForeignShortcutKeys
        self.assertEqual(parse("Meta")[0], 0x01000022)
        self.assertEqual(parse("Ctrl+Alt+Delete")[0], 0x0D000007)

    def test_show_reverses_parse(self):
        for name in ("Meta+Ctrl+Alt+Shift+F12", "Meta+,", "Print", "Meta+Space", "Meta", "Ctrl+<"):
            self.assertEqual(show([parse(name)]), name)

    def test_typos_are_refused(self):
        for name in ("Super+W", "Meta+Foo", "", "Meta+", "Meta++"):
            with self.subTest(name), self.assertRaises(Error):
                parse(name)


class Plan(unittest.TestCase):
    live = {CLOSE: seq("Alt+F4"), OVERVIEW: seq("Meta+W", "Meta+F8"), LOCK: seq("Meta+L")}

    def test_key_is_taken_from_its_owner_only(self):
        changes = plan(self.live, {}, {CLOSE: seq("Meta+W")})
        self.assertEqual(changes, {CLOSE: seq("Meta+W"), OVERVIEW: seq("Meta+F8")})

    def test_next_profile_starts_from_the_original_keys(self):
        now = {CLOSE: seq("Meta+W"), OVERVIEW: seq("Meta+F8"), LOCK: seq("Meta+L")}
        original = {CLOSE: self.live[CLOSE], OVERVIEW: self.live[OVERVIEW]}
        changes = plan(now, original, {LOCK: seq("Meta+F8")})
        self.assertEqual(changes, {CLOSE: seq("Alt+F4"), OVERVIEW: seq("Meta+W"), LOCK: seq("Meta+F8")})

    def test_multi_chord_key_starting_with_a_taken_key_is_dropped(self):
        chord = (parse("Meta+W")[0], parse("X")[0], 0, 0)
        self.assertEqual(plan({OVERVIEW: [chord], CLOSE: []}, {}, {CLOSE: seq("Meta+W")})[OVERVIEW], [])


class Profiles(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "profiles"
        self.folder.mkdir()
        patch = mock.patch.object(paths, "CONFIG", Path(folder.name))
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, name, text):
        (self.folder / f"{name}.toml").write_text(text)

    def test_shipped_profiles_are_valid(self):
        for name in ("omarchy", "macos"):
            self.assertTrue(profiles.load(name).wanted())

    def test_extends_changes_only_what_it_names(self):
        self.write("mine", 'extends = "omarchy"\n[shortcuts.kwin]\n"Window Close" = ["Meta+X"]\n[launchers.terminal]\ncommand = ["kitty"]')
        base, mine = profiles.load("omarchy").wanted(), profiles.load("mine")
        self.assertEqual(mine.wanted(), base | {CLOSE: seq("Meta+X")})
        self.assertEqual(mine.launchers["terminal"].command, ["kitty"])
        self.assertEqual(mine.remap, profiles.load("omarchy").remap)

    def test_mistakes_are_reported(self):
        cases = {
            "twice": '[shortcuts.kwin]\nA = ["Meta+W"]\nB = ["Meta+W"]',
            "circle": 'extends = "circle"',
            "setting": "shortcut = 1",
            "text": '[shortcuts.kwin]\nA = "Meta+W"',
            "launcher": '[launchers.x]\nname = "X"\nkeys = []',
            "syntax": "[",
        }
        for name, text in cases.items():
            self.write(name, text)
            with self.subTest(name), self.assertRaises(Error):
                profiles.load(name).wanted()


class Files(unittest.TestCase):
    def test_exec_line_quoting(self):
        self.assertEqual(quote("/a b/$x%"), '"/a b/\\\\$x%%"')

    def test_backup_keeps_paths_and_earlier_backups(self):
        with tempfile.TemporaryDirectory() as name, mock.patch.object(paths, "STATE", Path(name) / "state"):
            file = Path(name) / "rc"
            file.write_text("1")
            first = agent.backup([str(file)])
            file.write_text("2")
            second = agent.backup([str(file)])
            self.assertEqual((first / file.relative_to("/")).read_text(), "1")
            self.assertEqual((second / file.relative_to("/")).read_text(), "2")
            with self.assertRaises(Error):
                agent.backup([os.path.join(name, "missing")])


if __name__ == "__main__":
    unittest.main()
