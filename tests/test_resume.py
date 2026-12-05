"""Checkpoints contain saved work, survive interruption, and never duplicate live apps."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("resume_test", str(ROOT / "linux/libexec/monet-resume"))
r = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(r)


@unittest.skipUnless(shutil.which('kwin_wayland') and all(importlib.util.find_spec(p) for p in
                     ('PySide6', 'dbus')), 'requires native KWin and Qt')
class NativeWindowScripts(unittest.TestCase):
    def test_helpers_survive_script_id_reuse(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, str(ROOT / 'tests/fixtures/kwin-script-reuse.py'), folder],
                                    capture_output=True, text=True, timeout=70)
            log = Path(folder) / 'kwin.log'
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr +
                             (log.read_text()[-8000:] if log.exists() else ''))
            receipt = json.loads((Path(folder) / 'result.json').read_text())
            self.assertTrue(receipt['ok'])
            self.assertEqual(len(receipt['checks']), 3)


class WorkCheckpoint(unittest.TestCase):
    def test_unavailable_compositor_is_not_an_empty_desktop(self):
        for reader, empty in ((r.window_snapshot, []), (r.desktop_snapshot, {"windows": []})):
            with patch.object(r, "kwin_script", return_value=empty):
                self.assertEqual(reader(), empty)
            for response in (None, "broken"):
                with patch.object(r, "kwin_script", return_value=response), self.assertRaises(OSError):
                    reader()
            with patch.object(r, "kwin_script", side_effect=RuntimeError("KWin checkpoint timed out")), self.assertRaises(OSError):
                reader()

    def test_only_saved_local_editor_documents_not_recent_or_private_urls(self):
        self.assertEqual(r.documents("""[Open Documents]
Count=6
[Document 0]
URL=file:///home/j/Hello%20world.txt
[Document 1]
URL=
[Document 2]
URL=https://example.test/private
[Document 3]
URL=file:///home/j/Hello%20world.txt
[Recent Files]
URL=file:///home/j/closed.txt
[Document 4]
URL=file://another-host/share.txt
[Document 5]
URL=file:///home/j/bad%00name.txt
[Document 6]
URL=file:///home/j/already-closed.txt
"""), ["/home/j/Hello world.txt"])
        self.assertEqual(r.documents("broken = ["), [])

    def test_atomic_checkpoint_is_private_and_bad_input_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "monet/trip-apps.json"
            r.atomic_write(path, {"apps": ["a.desktop"]})
            self.assertEqual(r.read_state(path)["apps"], ["a.desktop"])
            if os.name != "nt":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with patch.object(r.os, "replace", side_effect=OSError("disk failure")):
                with self.assertRaises(OSError):
                    r.atomic_write(path, {"apps": []})
            self.assertEqual(r.read_state(path)["apps"], ["a.desktop"])
            self.assertFalse(list(path.parent.glob(".trip-*")))
            path.write_text("not json")
            self.assertEqual(r.read_state(path), {})

    def test_only_next_boot_and_recent_checkpoint_is_eligible(self):
        state = {"version": 2, "time": 100, "boot": "old", "apps": []}
        self.assertTrue(r.usable(state, 110, "new", 50))
        for now, boot in ((110, "old"), (151, "new"), (99, "new")):
            self.assertFalse(r.usable(state, now, boot, 50))
        for stamp in ("100", None, float("nan"), float("inf")):
            self.assertFalse(r.usable(dict(state, time=stamp), 110, "new", 50))

    def test_oversized_checkpoint_preserves_the_previous_readable_copy(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(r, "LIMIT", 100):
            path = Path(tmp) / "trip.json"
            original = {"apps": ["a.desktop"]}
            r.atomic_write(path, original)
            with self.assertRaises(OSError):
                r.atomic_write(path, {"metadata": "x" * 100})
            self.assertEqual(r.read_state(path), original)
            self.assertFalse(list(path.parent.glob(".trip-*")))

    def test_unplugged_or_scaled_display_keeps_window_reachable(self):
        saved = {"area": {"x": 1920, "y": 0, "width": 1920, "height": 1080},
                 "rect": {"x": 2800, "y": 700, "width": 1000, "height": 800}}
        area = {"x": 0, "y": 36, "width": 1280, "height": 684}
        self.assertEqual(r.placed_rect(saved, area), {"x": 280, "y": 36, "width": 1000, "height": 684})
        saved["rect"]["x"] = float("nan")
        self.assertIsNone(r.placed_rect(saved, area))

    def test_browser_frames_match_by_identity_not_creation_order(self):
        a, b = "a" * 64, "b" * 64
        old = [{"id": "old-a", "browserIdentity": a, "rect": {"x": 1}},
               {"id": "old-b", "browserIdentity": b, "rect": {"x": 2}}]
        new = [{"id": "new-b", "browserIdentity": b}, {"id": "new-a", "browserIdentity": a}]
        self.assertEqual(r.browser_window_matches(old, new, 2), {"old-a": "new-a", "old-b": "new-b"})
        self.assertEqual(r.browser_window_matches(old, new[:1], 1), {})
        self.assertEqual(r.browser_window_matches(old, new, 1), {})  # A private window was also open.
        self.assertEqual(r.browser_window_matches(old, [new[0], dict(new[1], browserIdentity=b)], 2), {})

    def test_browser_snapshot_does_not_persist_tab_titles(self):
        result = r.resolve_window_classes([{"app": r.BROWSER, "browserTitle": "An active tab — Zen"}])[0]
        self.assertNotIn("browserTitle", result)
        self.assertRegex(result["browserIdentity"], r"^[0-9a-f]{64}$")

    def test_geometry_never_applies_to_preexisting_windows(self):
        old = {"app": "a.desktop", "role": "", "rect": {}}
        current = [{"app": "a.desktop", "role": "", "id": "already-open"}]
        with patch.object(r, "kwin_script") as script:
            r.place_windows([old], current, {"already-open"})
            script.assert_not_called()

    def test_checkpoint_retains_preferred_bounds_only_for_the_exact_fitted_window(self):
        try:
            from PySide6.QtCore import QSettings
        except ImportError:
            self.skipTest("requires PySide6")
        frame = {"app": "example.desktop", "id": "window-id", "screen": "display",
                 "rect": {"x": 0, "y": 0, "width": 853, "height": 533}}
        preference = {"x": 120, "y": 80, "width": 900, "height": 610,
                      "screen": {"name": "display", "maker": "", "model": "", "serial": ""},
                      "fitted": {"id": frame["id"], "screen": frame["screen"], "rect": frame["rect"]}}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, XDG_CONFIG_HOME=tmp):
            history = QSettings(str(Path(tmp)/"monet/window-placements.conf"), QSettings.IniFormat)
            history.setValue("apps/example", json.dumps(preference))
            history.sync()
            result = r.with_preferred_placements([dict(frame)])[0]
            self.assertEqual(result["rect"], frame["rect"])
            self.assertEqual(result["preferredPlacement"]["rect"],
                             {"x": 120, "y": 80, "width": 900, "height": 610})
            for changes in ({"id": "another-window"}, {"screen": "another-display"},
                            {"rect": dict(frame["rect"], width=800)}, {"fullscreen": True}, {"maximizeMode": 3}):
                with self.subTest(changes=changes):
                    result = r.with_preferred_placements([{**frame, **changes}])[0]
                    self.assertNotIn("preferredPlacement", result)
            self.assertTrue(all("preferredPlacement" not in f for f in
                                r.with_preferred_placements([dict(frame), dict(frame, id="sibling")])))
            for broken in ("{", "null", json.dumps({**preference, "width": float("nan")})):
                history.setValue("apps/example", broken)
                history.sync()
                self.assertNotIn("preferredPlacement", r.with_preferred_placements([dict(frame)])[0])

    def test_invalid_preferred_checkpoint_falls_back_to_observed_geometry(self):
        area = {"x": 0, "y": 0, "width": 1280, "height": 800}
        frame = {"app": "example.desktop", "id": "old", "area": area,
                 "rect": {"x": 10, "y": 20, "width": 400, "height": 300},
                 "preferredPlacement": {"rect": {"width": "invalid"}}}
        with patch.object(r, "kwin_script", return_value=["new"]) as script:
            self.assertTrue(r.place_windows([frame], [dict(frame, id="new")], set()))
            places = json.loads(script.call_args.args[0].split("const places = ", 1)[1].split(";", 1)[0])
            self.assertEqual(places[0]["rect"], frame["rect"])

    def test_checkpoint_follows_the_new_work_area_on_each_maximized_axis(self):
        old = {"x": 1920, "y": 30, "width": 1000, "height": 700}
        area = {"x": 0, "y": 16, "width": 1400, "height": 900}
        frame = {"x": 2020, "y": 110, "width": 580, "height": 450}
        for state, expected in [
            ({"maximizeMode": 1}, (100, 16, 580, 900)),
            ({"maximizeMode": 2}, (0, 96, 1400, 450)),
            ({"maximized": True}, (0, 16, 1400, 900)),
            ({"maximized": False}, (100, 96, 580, 450)),
        ]:
            with self.subTest(state=state):
                result = r.placed_rect(dict(state, area=old, rect=frame), area)
                self.assertEqual(result, dict(zip(("x", "y", "width", "height"), expected)))

    def test_documents_are_arguments_not_a_shell_and_missing_files_are_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "some notes; do not execute.txt"
            doc.write_text("saved work")
            app = "org.kde.kate.desktop"
            saved = {"documents": {app: [str(doc), str(doc) + "-missing", "--eval=bad"]}}
            # Linux paths only; Windows still exercises parser/state tests above.
            with patch.object(r.Path, "is_file", return_value=True), patch.object(r.subprocess, "Popen") as start:
                r.start_app(app, {"documents": {app: ["/tmp/some notes; do not execute.txt", "--eval=bad"]}}, lambda _: None)
                self.assertEqual(start.call_args.args[0], ["kate", "--new", "--startanon", "--", "/tmp/some notes; do not execute.txt"])
                r.start_app("org.kde.kwrite.desktop", {"documents": {"org.kde.kwrite.desktop": ["/home/j/notes.txt"]}}, lambda _: None)
                self.assertEqual(start.call_args.args[0], ["kwrite", "--", "/home/j/notes.txt"])
            with patch.object(r.subprocess, "Popen") as start:
                launched = []
                r.start_app(app, {"documents": {app: ["/definitely-missing-monet-document"]}}, launched.append)
                start.assert_not_called()
                self.assertEqual(launched, [app])


@unittest.skipIf(os.name == "nt", "Linux advisory lock")
class RestoreReceipt(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "trip.json"
        self.off = self.path.with_name("off")
        self.state = {"version": 2, "time": 100, "boot": "old", "apps": ["a.desktop", "b.desktop"], "windows": [], "done": []}
        r.atomic_write(self.path, self.state)
        for target, value in (("boot_id", "new"), ("window_snapshot", [])):
            p = patch.object(r, target, return_value=value)
            p.start()
            self.addCleanup(p.stop)
        for target, value in (("time", 110), ("sleep", None)):
            p = patch.object(r.time, target, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def restore(self, launch, running=()):
        return r.restore(self.path, self.off, lambda: running, lambda _: True, launch)

    def test_failed_launch_keeps_snapshot_and_success_receipt_is_not_replayed(self):
        r.window_snapshot.side_effect = [[], [{"app": "a.desktop", "id": "new"}]] + [[]] * 20
        started = []
        self.assertEqual(self.restore(started.append), ["a.desktop"])
        self.assertEqual(r.read_state(self.path)["done"], ["a.desktop"])
        r.window_snapshot.side_effect = [[], [{"app": "b.desktop", "id": "new-b"}]]
        self.assertEqual(self.restore(started.append), ["b.desktop"])
        self.assertEqual(started, ["a.desktop", "b.desktop", "b.desktop"])
        self.assertFalse(self.path.exists())

    def test_only_automatic_restore_marks_direct_launches(self):
        from unittest.mock import Mock
        for manual in (False, True):
            r.atomic_write(self.path, self.state)
            start = Mock()
            def launch(app):
                r.session_start(start, app)
            r.window_snapshot.side_effect = [[], [{"app": "a.desktop", "id": "a"}], [{"app": "b.desktop", "id": "b"}]]
            r.restore(self.path, self.off, lambda: [], lambda _: True, launch,
                      selected="a.desktop" if manual else None, restore_launcher="/mark")
            self.assertEqual(start.call_args_list[0].args, ("a.desktop",))
            self.assertEqual(start.call_args_list[0].kwargs, {} if manual else {"prefix": ("/mark", "--exec")})
            self.assertEqual(r._RESTORE_PREFIX.get(), ())

    def test_already_running_apps_are_not_reopened(self):
        started = []
        self.assertEqual(self.restore(started.append, ("a.desktop", "b.desktop")), [])
        self.assertEqual(started, [])
        self.assertFalse(self.path.exists())

    def test_running_background_process_does_not_replace_a_saved_window(self):
        frame = {"app": "a.desktop", "id": "old"}
        r.atomic_write(self.path, dict(self.state, windows=[frame]))
        r.window_snapshot.side_effect = [[], [dict(frame, id="new")]]
        started = []
        self.assertEqual(self.restore(started.append, ("a.desktop", "b.desktop")), ["a.desktop"])
        self.assertEqual(started, ["a.desktop"])

    def test_failed_initial_snapshot_preserves_work_and_retry_reuses_live_apps(self):
        r.window_snapshot.side_effect = OSError("compositor unavailable")
        started = []
        self.assertEqual(self.restore(started.append), [])
        self.assertEqual(started, [])
        self.assertEqual(r.read_state(self.path)["done"], [])
        self.assertTrue(all(item["status"] == "unconfirmed" for item in r.read_return(self.path)["items"].values()))
        r.window_snapshot.side_effect = None
        r.window_snapshot.return_value = [{"id": app, "app": app} for app in self.state["apps"]]
        self.assertEqual(self.restore(started.append), [])
        self.assertEqual(started, [])
        self.assertFalse(self.path.exists())

    def test_off_switch_clears_checkpoint_without_launching(self):
        self.off.touch()
        started = []
        self.assertEqual(self.restore(started.append), [])
        self.assertFalse(self.path.exists())
        self.assertEqual(started, [])

    def test_same_boot_keeps_checkpoint_and_does_not_launch(self):
        r.boot_id.return_value = "old"
        started = []
        self.assertEqual(self.restore(started.append), [])
        self.assertTrue(self.path.exists())
        self.assertEqual(started, [])

    def test_concurrent_restore_does_not_start_duplicates(self):
        import fcntl
        with self.path.with_suffix(".lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            started = []
            self.assertEqual(self.restore(started.append), [])
            self.assertEqual(started, [])


if __name__ == "__main__":
    unittest.main()
