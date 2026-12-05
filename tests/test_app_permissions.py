"""Permission changes require a current review and verified effective access."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("app_permissions", ROOT / "linux/share/monet/monet_runtime/app_permissions.py")
permissions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(permissions)


class Permissions(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.allowed = True
        self.metadata = "[Context]\nshared=ipc;{network}\nsockets=pulseaudio;wayland;\nfilesystems=xdg-music:ro;\n[Environment]\nKEEP=yes\n"
        self.fail_write = False
        self.ignore_write = False
        self.folders = ["xdg-music:ro"]
        self.audio = True

    def invoke(self, *args):
        self.calls.append(args)
        if args[1] == "list":
            return "org.monet.Fixture\tFixture\tsystem\n--bad\tBad\tsystem\n"
        if args[1] == "info":
            return (self.metadata.format(network="network;" if self.allowed else "")
                    .replace("filesystems=xdg-music:ro;", "filesystems=" + ";".join(self.folders) + ";")
                    .replace("sockets=pulseaudio;wayland;", "sockets=" + ("pulseaudio;" if self.audio else "") + "wayland;"))
        if args[1] == "override":
            if self.fail_write:
                return None
            if not self.ignore_write:
                option = args[3]
                if option in ("--share=network", "--unshare=network"):
                    self.allowed = option == "--share=network"
                elif option in ("--socket=pulseaudio", "--nosocket=pulseaudio"):
                    self.audio = option == "--socket=pulseaudio"
                else:
                    value = option.split("=", 1)[1]
                    path = value.split(":", 1)[0]
                    self.folders = [entry for entry in self.folders if entry.lstrip("!").split(":", 1)[0] != path]
                    self.folders.append("!" + value if option.startswith("--nofilesystem=") else value)
            return ""
        raise AssertionError(args)

    def review(self):
        return permissions.review(self.invoke, "org.monet.Fixture", "system")

    def test_effective_access_is_reviewed_without_environment_values(self):
        data = self.review()
        self.assertTrue(data["network"] and data["audio"])
        self.assertEqual(data["filesystems"], ["xdg-music:ro"])
        self.assertNotIn("KEEP", str(data))
        self.assertEqual(len(permissions.inventory(self.invoke)["apps"]), 1)

    def test_deny_and_allow_use_only_the_selected_account_permission(self):
        before = self.review()
        after = permissions.set_network(self.invoke, before["id"], "system", before["token"], False)
        self.assertTrue(after["ok"] and after["restartRequired"])
        self.assertFalse(after["network"])
        self.assertEqual(after["filesystems"], before["filesystems"])
        self.assertTrue(permissions.set_network(self.invoke, before["id"], "system", after["token"], True)["network"])
        self.assertEqual([call for call in self.calls if call[1] == "override"], [
            ("flatpak", "override", "--user", "--unshare=network", "org.monet.Fixture"),
            ("flatpak", "override", "--user", "--share=network", "org.monet.Fixture")])

    def test_stale_review_and_uninstalled_identity_never_write(self):
        before = self.review()
        self.metadata += "CHANGED=yes\n"
        result = permissions.set_network(self.invoke, before["id"], "system", before["token"], False)
        self.assertEqual(result["problem"], "changed")
        self.assertEqual(permissions.review(self.invoke, "org.monet.Other", "system")["problem"], "missing")
        self.assertFalse(any(call[1] == "override" for call in self.calls))

    def test_installations_are_reviewed_separately_but_share_account_override(self):
        def installed(*args):
            if args[1] == "list":
                return "".join("org.monet.Fixture\tFixture\t" + scope + "\n"
                               for scope in ("user", "system", "work"))
            return self.invoke(*args)

        rows = permissions.inventory(installed)["apps"]
        self.assertEqual({row["installation"] for row in rows}, {"user", "system", "work"})
        reviews = {scope: permissions.review(installed, "org.monet.Fixture", scope)
                   for scope in ("user", "system", "work")}
        self.assertEqual(len({review["token"] for review in reviews.values()}), 3)
        for scope in ("--user", "--system", "--installation=work"):
            self.assertIn(("flatpak", "info", scope, "--show-permissions", "org.monet.Fixture"), self.calls)
        # A system-installation review cannot authorize an edit against another
        # installation, even though their effective permission text is identical.
        wrong = permissions.set_network(installed, "org.monet.Fixture", "user", reviews["system"]["token"], False)
        self.assertEqual(wrong["problem"], "changed")
        self.assertFalse(any(call[1] == "override" for call in self.calls))
        changed = permissions.set_network(installed, "org.monet.Fixture", "work", reviews["work"]["token"], False)
        self.assertTrue(changed["ok"])
        self.assertIn(("flatpak", "override", "--user", "--unshare=network", "org.monet.Fixture"), self.calls)
        for scope in reviews:
            self.assertFalse(permissions.review(installed, "org.monet.Fixture", scope)["network"])

    def test_errors_and_failed_readback_do_not_claim_saved(self):
        before = self.review()
        self.fail_write = True
        self.assertEqual(permissions.set_network(self.invoke, before["id"], "system", before["token"], False)["problem"], "write")
        self.fail_write = False
        self.ignore_write = True
        self.assertEqual(permissions.set_network(self.invoke, before["id"], "system", before["token"], False)["problem"], "unconfirmed")
        self.metadata = "[broken"
        self.assertFalse(self.review()["ok"])
        self.assertFalse(permissions.inventory(lambda *args: None)["ok"])

    def test_invalid_requests_cannot_reach_override(self):
        for args in (["network", "--global", "system", "a" * 64, "off"],
                     ["network", "org.monet.Fixture", "../escape", "a" * 64, "off"],
                     ["network", "org.monet.Fixture", "system", "a" * 64, "maybe"],
                     ["reset", "org.monet.Fixture"]):
            self.assertFalse(permissions.dispatch(self.invoke, args)["ok"])
        self.assertFalse(any(call[1] == "override" for call in self.calls))

    def test_folder_grants_read_write_revoke_and_preserve_unrelated_access(self):
        path = "/home/test/Shared folder"
        for mode in ("ro", "rw", "off"):
            before = self.review()
            after = permissions.dispatch(self.invoke, ["folder", before["id"], "system", before["token"], path.encode().hex(), mode])
            self.assertTrue(after["ok"] and after["restartRequired"], after)
            self.assertIn({"path": path, "mode": mode}, after["folderGrants"])
            self.assertIn("xdg-music:ro", after["filesystems"])
            self.assertTrue(after["network"] and after["audio"])
        self.assertIn(("flatpak", "override", "--user", "--filesystem=" + path + ":ro", "org.monet.Fixture"), self.calls)

    def test_folder_stale_write_and_readback_failures_never_claim_saved(self):
        before = self.review()
        def change(token):
            return permissions.set_folder(self.invoke, before["id"], "system", token, "xdg-music", "rw")
        self.assertEqual(change("b" * 64)["problem"], "changed")
        self.fail_write = True
        self.assertEqual(change(before["token"])["problem"], "write")
        self.fail_write = False
        self.ignore_write = True
        self.assertEqual(change(before["token"])["problem"], "unconfirmed")

    def test_invalid_folder_and_broad_new_grants_cannot_write(self):
        token = self.review()["token"]
        for path in ("--reset", "relative", "/", "/foo/../secret", "/foo:rw", "/foo;home", "/foo\n", "/foo\x00", "host"):
            self.assertFalse(permissions.set_folder(self.invoke, "org.monet.Fixture", "system", token, path, "ro")["ok"], path)
        self.assertFalse(permissions.dispatch(self.invoke, ["folder", "org.monet.Fixture", "system", token, "ff", "ro"])["ok"])
        self.assertFalse(any(call[1] == "override" for call in self.calls))

    def test_audio_is_one_combined_socket_and_preserves_network_and_folders(self):
        before = self.review()
        after = permissions.dispatch(self.invoke, ["audio", before["id"], "system", before["token"], "off"])
        self.assertTrue(after["ok"] and after["network"])
        self.assertFalse(after["audio"])
        self.assertEqual(after["filesystems"], before["filesystems"])
        self.assertIn(("flatpak", "override", "--user", "--nosocket=pulseaudio", before["id"]), self.calls)
