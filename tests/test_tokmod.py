import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tokmod import Error, agent, history, paths, profiles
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


class History(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve() / "home"
        self.etc = self.home.parent / "etc"
        self.config = self.home / ".config"
        (self.config / "foot").mkdir(parents=True)
        self.etc.mkdir()
        for target, name, value in (
            (history, "HOME", self.home), (history, "ETC", self.etc), (history, "FOLDER", self.home / "state/history"),
            (paths, "CONFIG", self.config / "tokmod"), (paths, "DATA", self.home / ".local/share"),
            (agent, "CONFIG", self.config / "tokmod/config.toml"),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.rc = self.config / "kwinrc"
        self.rc.write_text("".join(f"line{n}=0\n" for n in range(30)))
        history.save()

    def change(self, old, new, message=None):
        self.rc.write_text(self.rc.read_text().replace(old, new))
        return history.save(message)

    def test_undo_keeps_later_changes_and_permissions(self):
        self.rc.chmod(0o640)
        first = self.change("line2=0", "line2=1", "why")
        self.change("line25=0", "line25=1")
        self.assertEqual(history.undo(first), [str(self.rc)])
        text = self.rc.read_text()
        self.assertIn("line2=0\n", text)
        self.assertIn("line25=1\n", text)
        self.assertEqual(self.rc.stat().st_mode & 0o777, 0o640)
        self.assertIn("Undo", history.log(str(self.rc), 1))

    def test_undo_of_overwritten_lines_changes_nothing(self):
        first = self.change("line2=0", "line2=1")
        self.change("line2=1", "line2=2")
        before = self.rc.read_text()
        with self.assertRaises(Error):
            history.undo(first)
        self.assertEqual(self.rc.read_text(), before)
        history.restore(f"{first}^", [str(self.rc)])
        self.assertIn("line2=0\n", self.rc.read_text())

    def test_unsaved_changes_survive_an_undo(self):
        first = self.change("line2=0", "line2=1")
        self.rc.write_text(self.rc.read_text().replace("line25=0", "line25=unsaved"))
        history.undo(first)
        self.assertIn("line25=unsaved", self.rc.read_text())

    def test_new_deleted_binary_and_linked_files(self):
        binary, link, odd = self.config / "foot/b", self.config / "foot/l", self.config / "foot/ä [x]\n"
        created = b"\0\r\n\xff"
        binary.write_bytes(created)
        link.symlink_to("/nowhere")
        odd.write_text("1")
        added = history.save()
        for file in (binary, link, odd):
            file.unlink()
        removed = history.save()
        history.undo(removed)
        self.assertEqual(binary.read_bytes(), created)
        self.assertEqual(os.readlink(link), "/nowhere")
        self.assertEqual(odd.read_text(), "1")
        self.assertEqual(binary.stat().st_mode & 0o777, 0o600)
        history.undo(added)
        self.assertFalse(binary.exists() or link.is_symlink() or odd.exists())

    def test_secrets_profiles_and_large_files_stay_out(self):
        (self.config / "chromium").mkdir()
        for name in ("chromium/Cookies", "api-token", "kglobalshortcutsrc"):
            (self.config / name).write_text("x")
        (self.config / "bigrc").write_bytes(b"x" * (history.LIMIT + 1))
        self.assertIsNone(history.save())

    def test_file_that_grows_too_large_is_not_recorded_as_deleted(self):
        self.rc.write_bytes(b"x" * (history.LIMIT + 1))
        self.assertIsNone(history.save())

    def test_extra_folders_and_linked_config(self):
        real = self.home / "dotfiles"
        real.mkdir()
        (real / "init.lua").write_text("1")
        (self.config / "nvim").symlink_to(real)
        (self.config / "tokmod").mkdir()
        (self.config / "tokmod/config.toml").write_text(f'[history]\nextra = ["{self.config}/nvim"]')
        history.save()
        self.assertTrue(history.log(str(self.config / "nvim/init.lua"), 1))

    def test_etc_goes_through_root_and_cancelling_leaves_home_alone(self):
        conf = self.etc / "x.conf"
        conf.write_text("1")
        history.save()
        conf.write_text("2")
        first = self.change("line2=0", "line2=1")
        with mock.patch.object(history, "_root", side_effect=Error("cancelled")), self.assertRaises(Error):
            history.undo(first)
        self.assertIn("line2=1", self.rc.read_text())
        with mock.patch.object(history, "_root", side_effect=lambda *command: subprocess.run(command, check=True)):
            history.undo(first)
        self.assertEqual(conf.read_text(), "1")
        self.assertIn("line2=0", self.rc.read_text())

    def test_wrong_versions_and_files(self):
        for call in (lambda: history.undo("HEAD"), lambda: history.undo("--all"), lambda: history.show("nope"),
                     lambda: history.restore("HEAD", ["/nowhere"]), lambda: history.log("/nowhere", 1)):
            with self.assertRaises(Error):
                call()


if __name__ == "__main__":
    unittest.main()
