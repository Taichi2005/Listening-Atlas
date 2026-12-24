"""Offline synthetic association checks. No handler, registry writes, music or URLs opened."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import spotify_links as sl


class Key:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *args): pass


class Registry:
    HKEY_CLASSES_ROOT = "merged"
    HKEY_CURRENT_USER = "user"
    REG_SZ, REG_EXPAND_SZ, KEY_READ = 1, 2, 0x20019

    def __init__(self): self.rows = {}
    def OpenKey(self, root, key, reserved, access):
        assert access == self.KEY_READ and reserved == 0
        row = self.rows.get((root, key))
        if row is None: raise FileNotFoundError
        if isinstance(row, Exception): raise row
        return Key(row)

    def QueryValueEx(self, opened, name):
        if name not in opened.data: raise FileNotFoundError
        return opened.data[name]

    def add(self, key, val="", name=None, kind=1, root="merged"):
        self.rows.setdefault((root, key), {})[name] = (val, kind)


class AssociationTests(unittest.TestCase):
    def setUp(self):
        self.reg = Registry()
        self.env = {"APPDATA": r"C:\Example\Roaming", "ProgramFiles": r"C:\Program Files"}
        self.exe = self.env["APPDATA"] + r"\Spotify\Spotify.exe"
        self.cmd = '"' + self.exe + '" --uri="%1"'
        self.props = {}
        self.present = Mock(return_value=True)
        self.isfile = Mock(return_value=True)
        self.appx = "AppX1111222233334444"
        self.ck = r"spotify\shell\open\command"

    def status(self):
        return sl._check(self.reg, lambda k: self.props.get(k, sl._MISSING),
                         self.present, self.isfile, self.env)

    def classic(self):
        self.reg.add("spotify", "", "URL Protocol")
        self.reg.add(self.ck, self.cmd)
        self.props.update({1: self.cmd, 20: "spotify"})

    def packaged(self):
        self.props[20] = self.appx
        self.reg.add(self.appx + r"\Application", sl._AUMID, "AppUserModelID")
        self.reg.add(self.appx + r"\shell\open\command",
                     "{4ED3A719-CEA8-4BD9-910D-E252F997AFC2}", "DelegateExecute")

    def test_classic_user_or_machine_merged_class(self):
        self.classic()
        self.assertEqual(self.status(), "registered")
        self.isfile.assert_called_once_with(self.exe)
        self.reg.add(sl._CHOICE, "Spotify", "ProgId", root="user")
        self.assertEqual(self.status(), "registered")
        self.present.assert_not_called()

    def test_known_expansion_and_spacing(self):
        self.classic()
        self.reg.add(self.ck, r'"%APPDATA%\Spotify\Spotify.exe" /uri "%1"', kind=2)
        self.assertEqual(self.status(), "registered")
        file = r"C:\Program Files\Spotify\Spotify.exe"
        for cmd in ('"'+file+'" "%1"', '"'+file+'" --uri %1', '"'+file+'" --uri="%1"'):
            self.assertEqual(sl._expected_exe(cmd, self.env), file)

    def test_mixed_separator_environment_root_rejected(self):
        self.classic()
        self.env["APPDATA"]=r"C:\Example/Alternate\Roaming"
        cmd='"'+self.env["APPDATA"]+r'\Spotify\Spotify.exe" "%1"'
        self.reg.add(self.ck,cmd)
        self.props[1]=cmd
        self.assertEqual(self.status(),"unknown")
        self.isfile.assert_not_called()

    def test_no_registration_and_no_probes(self):
        self.assertEqual(self.status(), "unregistered")
        self.isfile.assert_not_called()
        self.present.assert_not_called()

    def test_stale_file_missing_url_marker_and_incomplete_class(self):
        self.classic()
        self.isfile.return_value = False
        self.assertEqual(self.status(), "unknown")
        self.isfile.reset_mock()
        self.reg.rows[("merged", "spotify")] = {}
        self.assertEqual(self.status(), "unknown")
        self.reg.add("spotify", "", "URL Protocol")
        del self.reg.rows[("merged", self.ck)]
        self.assertEqual(self.status(), "unknown")
        self.isfile.assert_not_called()

    def test_malformed_and_nonlocal_commands_never_probed(self):
        self.classic()
        for cmd in (r'"C:\Temp\Spotify.exe" "%1"', r'"C:\Windows\cmd.exe" /c "%1"',
                    self.cmd + " extra", r'"\\example.invalid\x\Spotify.exe" "%1"',
                    r'"\\?\C:\Example\Roaming\Spotify\Spotify.exe" "%1"',
                    r'"%CUSTOM%\Spotify\Spotify.exe" "%1"', self.cmd.replace("%1", "https://example.invalid"),
                    self.cmd.replace("Spotify\\Spotify.exe", "X\\..\\Spotify\\Spotify.exe"),
                    self.cmd.replace(" --uri", "\n --uri"), self.cmd.replace("%1", "%*"),
                    "spotify:track:example", "file:///example", "javascript:example"):
            with self.subTest(cmd=cmd):
                self.reg.add(self.ck, cmd)
                self.assertEqual(self.status(), "unknown")
        self.isfile.assert_not_called()

    def test_effective_command_disagrees_or_is_not_available(self):
        self.classic()
        for value in (sl._MISSING, r'"C:\Program Files\Spotify\Spotify.exe" "%1"', ""):
            self.props[1] = value
            self.assertEqual(self.status(), "unknown")
        self.isfile.assert_not_called()

    def test_default_overrides_and_redirects_logically_blocked(self):
        for target, value, name in ((r"spotify\shell", "other", None),
                (self.ck, "example", "DelegateExecute"),
                (r"spotify\shell\open\ddeexec", "", None),
                (r"spotify\shell\open\DropTarget", "", None),
                (r"spotify\shell\open", "example", "ExplorerCommandHandler")):
            with self.subTest(target=target):
                self.reg = Registry()
                self.classic()
                self.reg.add(target, value, name)
                self.assertEqual(self.status(), "unknown")
        self.isfile.assert_not_called()

    def test_unknown_or_conflicting_effective_choice(self):
        self.classic()
        self.reg.add(sl._CHOICE, "other", "ProgId", root="user")
        for prog in (sl._MISSING, "spotify", "other", r"..\other", "javascript:"):
            self.props[20] = prog
            self.assertEqual(self.status(), "unknown")
        self.isfile.assert_not_called()

    def test_store_and_missing_package(self):
        self.packaged()
        self.assertEqual(self.status(), "registered")
        self.present.return_value = False
        self.assertEqual(self.status(), "unknown")
        self.isfile.assert_not_called()

    def test_store_similar_or_missing_app_id(self):
        self.packaged()
        app = self.appx + r"\Application"
        self.reg.add(app, sl._AUMID + "x", "AppUserModelID")
        self.assertEqual(self.status(), "unknown")
        del self.reg.rows[("merged", app)]
        self.assertEqual(self.status(), "unknown")
        self.props[21] = sl._AUMID
        self.assertEqual(self.status(), "registered")

    def test_store_nonstandard_command_rejected(self):
        self.packaged()
        key = self.appx + r"\shell\open\command"
        self.reg.add(key, "something else", "DelegateExecute")
        self.assertEqual(self.status(), "unknown")
        self.packaged()
        self.reg.add(key, "unknown.exe")
        self.assertEqual(self.status(), "unknown")
        self.present.assert_not_called()

    def test_access_errors_are_private_and_nonwindows_does_not_probe(self):
        self.reg.rows[("user", sl._CHOICE)] = PermissionError("anonymous-example")
        unknown = {"registered": None, "status": "unknown"}
        with patch.object(sl.sys, "platform", "win32"), patch.dict(sys.modules, winreg=self.reg):
            self.assertEqual(sl.detect(), unknown)
        with patch.object(sl.sys, "platform", "other"), patch.object(sl, "_check") as check:
            self.assertEqual(sl.detect(), unknown)
            check.assert_not_called()

    def test_malformed_registry_type_and_unavailable_shell(self):
        self.reg.add(sl._CHOICE, 15, "ProgId", 4, "user")
        with patch.object(sl.sys, "platform", "win32"), patch.dict(sys.modules, winreg=self.reg):
            self.assertEqual(sl.detect(), {"registered": None, "status": "unknown"})
            self.reg.rows.clear()
            with patch.object(sl, "_association", side_effect=OSError("anonymous-example")):
                self.assertEqual(sl.detect(), {"registered": None, "status": "unknown"})

    def test_return_only_status_and_tristate(self):
        for value, state in ((True, "registered"), (False, "unregistered"), (None, "unknown")):
            with patch.object(sl.sys, "platform", "win32"), patch.dict(sys.modules, winreg=self.reg), \
                    patch.object(sl, "_check", return_value=state):
                self.assertEqual(sl.detect(), {"registered": value, "status": state})


if __name__ == "__main__":
    unittest.main()
