"""Automatic retries obey the network gate; no real updater is invoked."""
import contextlib
import os
import json
from pathlib import Path
import shlex
import subprocess
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch

from tests.test_look import quick_helper

ROOT = Path(__file__).resolve().parents[1]
UNIT = (ROOT / "linux/systemd/monet-update.service").read_text()
GATE = next(line.split("=", 1)[1] for line in UNIT.splitlines() if line.startswith("ExecCondition=/bin/sh"))


class UpdateFeedback(unittest.TestCase):
    def test_only_a_successful_complete_report_is_accepted(self):
        helper = quick_helper()
        for output, code, ok in (('{"system": false, "apps": 0}', 0, True),
                                 ('Progress\n{"system": true, "apps": 2, "version": "0.9.5"}', 0, True),
                                 ('{"system": false, "apps": 0}', 1, False),
                                 ('{}', 0, False), ('{"system": false, "apps": -1}', 0, False),
                                 ('{"system": false, "apps": true}', 0, False), ('not json', 0, False)):
            with self.subTest(output=output, code=code), patch.object(helper, "run_as_admin", return_value=
                    subprocess.CompletedProcess([], code, output, "App check failed" if code else "")):
                result = helper.update_check()
                self.assertEqual(result["ok"], ok)
                if not ok:
                    self.assertTrue(result["message"])

    def test_timeout_or_unavailable_helper_returns_a_retryable_error(self):
        helper = quick_helper()
        for error in (OSError("fixture: unavailable"), subprocess.TimeoutExpired("fixture", 300)):
            with patch.object(helper.subprocess, "Popen", side_effect=error):
                result = helper.update_check()
                self.assertFalse(result["ok"])
                self.assertTrue(result["message"])

    def test_a_check_running_as_root_times_out_without_waiting_for_it(self):
        """pkexec makes the check root's: killing it fails, and waiting could take forever."""
        helper = quick_helper()

        class Root:
            def __init__(self, *args, **kwargs): pass
            def communicate(self, timeout=None): raise subprocess.TimeoutExpired("monet", timeout)
            def kill(self): raise PermissionError(1, "Operation not permitted")
            def wait(self, timeout=None): raise AssertionError("waited for the root check")

        with patch.object(helper.subprocess, "Popen", Root):
            result = helper.update_check()
        self.assertEqual(result, {"ok": False, "message": "Checking for updates took too long. Try again."})


class Betas(unittest.TestCase):
    """Settings' side of betas: looked for only when asked, installed only by name."""
    BETA = {"version": "0.9.8-7", "number": 2, "tag": "0.9.8-7-beta.2",
            "notes": "https://github.com/JonathanWenell/Monet/releases/tag/v0.9.8-7-beta.2"}

    def setUp(self):
        self.helper = quick_helper()

    def check(self, report, beta):
        with patch.object(self.helper, "run_as_admin",
                          return_value=subprocess.CompletedProcess([], 0, json.dumps(report), "")) as run:
            return self.helper.update_check(beta=beta), run.call_args.args[0]

    def test_the_release_check_is_unchanged_and_a_beta_is_asked_for_only_with_the_switch(self):
        result, command = self.check({"system": False, "apps": 0}, False)
        self.assertEqual(command[1:], ["update", "--check", "--json"])
        self.assertEqual(result, {"system": False, "apps": 0, "ok": True})
        result, command = self.check({"system": True, "apps": 1, "version": "0.9.8-7", "beta": self.BETA,
                                      "betaMessage": None}, True)
        self.assertEqual(command[1:], ["update", "--check", "--json", "--beta"])
        self.assertEqual(result["beta"], self.BETA)
        self.assertTrue(result["ok"] and result["system"])

    def test_only_a_well_formed_beta_of_monets_own_is_offered(self):
        for change in ({"tag": "0.9.8-7-beta.0"}, {"tag": "latest"}, {"number": 3}, {"version": "0.9.8-6"},
                       {"notes": "https://example.invalid/v0.9.8-7-beta.2"}, {"tag": "0.9.8-7-beta.2 --apply"}):
            with self.subTest(change=change):
                result, _ = self.check({"system": False, "apps": 0, "beta": dict(self.BETA, **change)}, True)
                self.assertTrue(result["ok"])
                self.assertIsNone(result["beta"])
                self.assertTrue(result["betaMessage"], "Invalid offers must not look like a successful empty check")
        result, _ = self.check({"system": False, "apps": 0, "beta": None, "betaMessage": "No network"}, True)
        self.assertEqual((result["beta"], result["betaMessage"]), (None, "No network"))
        result, _ = self.check({"system": False, "apps": 0, "beta": "0.9.8-7-beta.2", "betaMessage": 5}, True)
        self.assertIsNone(result["beta"])
        self.assertTrue(result["betaMessage"])

    def test_install_beta_installs_exactly_the_one_named(self):
        with patch.object(self.helper.subprocess, "run",
                          return_value=subprocess.CompletedProcess([], 0, "Done. Restart your PC to use the beta.", "")) as run, \
                patch.object(self.helper, "update_display_awake", contextlib.nullcontext), \
                patch.object(self.helper, "update_waiting", return_value=True):
            for bad in ("", "latest", "0.9.8-7", "0.9.8-7-beta.2;reboot", "--apply", "0.9.8-7-beta.02"):
                self.assertFalse(self.helper.install_beta(bad)["ok"], bad)
            run.assert_not_called()
            reply = self.helper.install_beta("0.9.8-7-beta.2")
        self.assertEqual(run.call_args.args[0][1:], ["update", "--beta", "0.9.8-7-beta.2"])
        self.assertEqual(reply, {"ok": True, "message": "Done. Restart your PC to use the beta.", "staged": True})

    def test_the_running_beta_is_read_from_its_image_tag(self):
        signed = "ostree-image-signed:docker://ghcr.io/jonathanwenell/"
        for deployments, number in (
            ([{"booted": True, "container-image-reference": signed + "monet:0.9.8-7-beta.2"}], 2),
            ([{"booted": True, "container-image-reference": signed + "monet-amd:0.9.9-beta.12"}], 12),
            ([{"booted": True, "container-image-reference": signed + "monet:latest"},
              {"staged": True, "container-image-reference": signed + "monet:0.9.8-7-beta.2"}], 0),
            ([{"booted": False, "container-image-reference": signed + "monet:0.9.8-7-beta.2"}], 0),
            ([{"booted": True, "container-image-reference": "ostree-image-signed:docker://ghcr.io/other/monet:0.9.8-7-beta.2"}], 0),
            ([{"booted": True, "container-image-reference": signed + "monet@sha256:" + "a" * 64}], 0),
            ([{"booted": True}], 0), ("bad", 0), (None, 0),
        ):
            with self.subTest(deployments=deployments):
                self.assertEqual(self.helper.running_beta(deployments), number)
        bus = json.dumps({"type": "aa{sv}", "data": [
            {"booted": {"type": "b", "data": True},
             "container-image-reference": {"type": "s", "data": signed + "monet:0.9.8-7-beta.3"}}]})
        with patch.object(self.helper, "run", side_effect=[None, bus]):
            self.assertEqual(self.helper.installed_beta(), 3)


class AutomaticUpdateChoice(unittest.TestCase):
    def test_choice_requires_success_and_matching_readback(self):
        helper = quick_helper()
        for on in (True, False):
            expected = "on" if on else "off"
            for state in ("on", "off", "unknown", "unavailable"):
                for code in (0, 1):
                    with self.subTest(on=on, state=state, code=code), \
                            patch.object(helper, "run_as_admin", return_value=subprocess.CompletedProcess(
                                [], code, "", "Permission denied" if code else "")) as run, \
                            patch.object(helper, "automatic_updates", return_value=state):
                        reply = helper.set_automatic_updates(on)
                        self.assertEqual(reply["ok"], code == 0 and state == expected)
                        self.assertEqual(reply["state"], state)
                        self.assertEqual(bool(reply["message"]), not reply["ok"])
                        run.assert_called_once_with([f"{helper.BINDIR}/monet", "auto-updates", expected], timeout=120)
                        if code:
                            self.assertEqual(reply["message"], "Permission denied")

    def test_failed_or_timed_out_change_still_reads_actual_state(self):
        helper = quick_helper()
        for failure in (OSError("missing"), subprocess.TimeoutExpired("monet", 120)):
            with self.subTest(failure=failure), patch.object(helper, "run_as_admin", side_effect=failure), \
                    patch.object(helper, "automatic_updates", return_value="off") as read:
                reply = helper.set_automatic_updates(True)
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["state"], "off")
                self.assertTrue(reply["message"])
                read.assert_called_once()

    def test_enabled_flag_does_not_claim_a_stopped_or_missing_timer_is_running(self):
        helper = quick_helper()
        for state, expected in (({"LoadState": "loaded", "ActiveState": "inactive"}, "off"),
                                ({"LoadState": "loaded", "ActiveState": "active"}, "on"),
                                ({"LoadState": "not-found"}, "unavailable"), ({}, "unknown")):
            with patch.object(helper.Path, "stat", side_effect=FileNotFoundError), \
                    patch.object(helper, "service_state", return_value=state):
                self.assertEqual(helper.automatic_updates(), expected)
        with patch.object(helper.Path, "stat", side_effect=PermissionError):
            self.assertEqual(helper.automatic_updates(), "unknown")


class SystemBuilds(unittest.TestCase):
    def setUp(self):
        self.helper = quick_helper()
        self.current = {"booted": True, "version": "0.9.9-1", "checksum": "a" * 64,
                        "container-image-reference": "ostree-image-signed:docker://ghcr.io/jonathanwenell/monet:0.9.9-1-beta.1"}
        self.next = dict(self.current, booted=False, staged=True, checksum="b" * 64)
        self.next["container-image-reference"] = self.next["container-image-reference"].replace("beta.1", "beta.2")

    def test_running_and_next_system_remain_distinct_before_and_after_finalization(self):
        for staged in (True, False):
            with self.subTest(staged=staged), patch.object(self.helper, "run", return_value=json.dumps(
                    {"deployments": [dict(self.next, staged=staged), self.current]})), \
                    patch.object(self.helper, "busjson") as bus:
                result = self.helper.system_builds()
                self.assertTrue(result["ok"] and result["staged"])
                self.assertEqual((result["current"]["beta"], result["next"]["beta"]), (1, 2))
                self.assertEqual((result["current"]["build"], result["next"]["build"]), ("aaaaaaaa", "bbbbbbbb"))
                bus.assert_not_called()

    def test_recovery_and_next_boot_use_the_same_snapshot(self):
        previous = dict(self.current, booted=False, checksum='c'*64, timestamp=1795000000)
        with patch.object(self.helper, 'deployment_status', return_value=dict(deployments=[previous, self.current])) as read:
            result = self.helper.system_builds()
        read.assert_called_once_with()
        self.assertTrue(result['staged'] and result['previous']['pending'])
        self.assertEqual(result['next']['build'], result['previous']['build'])

    def test_saved_rollback_is_not_pending_unless_selected_and_local_paths_are_not_exposed(self):
        previous = dict(self.current, booted=False, checksum="c" * 64)
        previous["container-image-reference"] = "ostree-unverified-image:oci-archive:/private/candidate.tar"
        for pending, deployments in ((False, [self.current, previous]), (True, [previous, self.current])):
            with patch.object(self.helper, "run", return_value=json.dumps({"deployments": deployments})):
                result = self.helper.system_builds()
            self.assertTrue(result["ok"])
            self.assertEqual(result["staged"], pending)
            self.assertEqual(result["next"] is not None, pending)
            if pending:
                self.assertTrue(result["next"]["localBuild"])
            self.assertNotIn("/private", json.dumps(result))

    def test_private_repository_uses_typed_read_only_service_snapshot(self):
        typed = [{k: {"type": "b" if isinstance(v, bool) else "s", "data": v} for k, v in d.items()}
                 for d in (self.next, self.current)]
        with patch.object(self.helper, "run", return_value=None), \
                patch.object(self.helper, "busjson", return_value=typed) as bus:
            result = self.helper.system_builds()
        self.assertTrue(result["ok"])
        self.assertEqual(result["next"]["beta"], 2)
        self.assertIn("--allow-interactive-authorization=no", bus.call_args.args)
        typed[0]["booted"]["type"] = "s"
        with patch.object(self.helper, "run", return_value="{}"), patch.object(self.helper, "busjson", return_value=typed):
            self.assertFalse(self.helper.system_builds()["ok"])

    def test_unknown_or_inconsistent_snapshot_does_not_claim_no_pending_restart(self):
        for deployments in (None, [], [self.next], [self.current, self.current],
                            [dict(self.current, booted="true")], [self.current, self.next],
                            [dict(self.current, staged=True)], [dict(self.current, version=42)]):
            with self.subTest(deployments=deployments), patch.object(self.helper, "run", return_value=json.dumps(
                    {"deployments": deployments})), patch.object(self.helper, "busjson", return_value=None):
                result = self.helper.system_builds()
                self.assertFalse(result["ok"])
                self.assertIsNone(result["staged"])
                self.assertIsNone(result["current"])

    def test_status_command_keeps_deployments_when_history_is_unavailable(self):
        builds = dict(ok=True, current={"version": "0.9.9-1"}, next={"version": "0.9.9-2"}, staged=True)
        with patch.object(self.helper, "system_builds", return_value=builds), \
                patch.object(self.helper, "update_history", return_value=dict(ok=False, items=[], state="unknown")), \
                patch.object(self.helper, "automatic_updates", return_value="off"), patch.object(self.helper, "emit") as emit:
            self.helper.main(["update-history"])
        self.assertEqual(emit.call_args.args[0], dict(ok=False, items=[], state="unknown", builds=builds,
                                                   automatic="off", staged=True))


class SavedBuilds(unittest.TestCase):
    def setUp(self):
        self.helper = quick_helper()

    def deployment(self, beta=0, **changes):
        tag = f"0.9.8-9-beta.{beta}" if beta else "latest"
        return dict(version="0.9.8-9", timestamp=1795517237,
                    **{"container-image-reference": "ostree-image-signed:docker://ghcr.io/jonathanwenell/monet:" + tag},
                    **changes)

    def test_rollback_keeps_the_previous_beta_number_and_skips_the_staged_system(self):
        current = self.deployment(3, booted=True)
        previous = self.deployment(2)
        result = self.helper.previous_monet({"deployments": [self.deployment(4, staged=True), current, previous]})
        self.assertEqual((result["version"], result["beta"], result["sameVersion"], result["pending"]),
                         ("0.9.8-9", 2, False, False))
        self.assertTrue(self.helper.previous_monet({"deployments": [previous, current]})["pending"])

    def test_same_version_local_deployments_are_distinct_saved_builds(self):
        current = self.deployment(booted=True, checksum="a" * 64)
        previous = self.deployment(checksum="b" * 64)
        for entry in (current, previous):
            entry["container-image-reference"] = "ostree-unverified-image:oci:/var/lib/monet-local-boot-test/example"
        result = self.helper.previous_monet({"deployments": [current, previous]})
        self.assertTrue(result["sameVersion"])
        self.assertTrue(result["localBuild"])
        self.assertEqual(result["build"], "bbbbbbbb")
        self.assertEqual(result["beta"], 0)
        with patch.object(self.helper, "run", return_value=json.dumps({"deployments": [current, previous]})):
            self.assertEqual(self.helper.installed_build()["build"], "aaaaaaaa")

    def test_same_beta_and_release_rebuilds_are_not_presented_as_a_version_change(self):
        for beta in (0, 2):
            result = self.helper.previous_monet({"deployments": [self.deployment(beta, booted=True), self.deployment(beta)]})
            self.assertTrue(result["sameVersion"])
        result = self.helper.previous_monet({"deployments": [self.deployment(booted=True), self.deployment(2)]})
        self.assertFalse(result["sameVersion"])

    def test_local_oci_archives_are_labeled_as_local_builds(self):
        entry = self.deployment(booted=True)
        entry["container-image-reference"] = "ostree-unverified-image:oci-archive:/var/tmp/candidate.oci.tar"
        self.assertTrue(self.helper.deployment_identity(entry)["localBuild"])

    def test_foreign_images_do_not_inherit_monets_beta_label(self):
        for reference in ("ostree-image-signed:docker://ghcr.io/jonathanwenell/monet-unrelated:0.9.8-9-beta.4",
                          "ostree-image-signed:docker://example.com/jonathanwenell/monet:0.9.8-9-beta.4"):
            entry = self.deployment(booted=True)
            entry["container-image-reference"] = reference
            self.assertEqual(self.helper.running_beta([entry]), 0)

    def test_missing_or_invalid_deployments_have_no_rollback_offer(self):
        for status in (None, [], {"deployments": None}, {"deployments": [None, self.deployment(booted=True)]},
                       {"deployments": [self.deployment()]},
                       {"deployments": [self.deployment(booted="true"), self.deployment()]},
                       {"deployments": [self.deployment(booted=True), self.deployment(staged="false")]},
                       {"deployments": [self.deployment(booted=True), self.deployment(booted=True), self.deployment()]}):
            self.assertEqual(self.helper.previous_monet(status), {})


class RollbackFeedback(unittest.TestCase):
    def setUp(self):
        self.helper = quick_helper()
        bus = patch.object(self.helper, "busjson", return_value=None)
        bus.start()
        self.addCleanup(bus.stop)

    def test_saved_system_status_distinguishes_empty_from_unavailable_and_uses_service_fallback(self):
        with patch.object(self.helper, "run", return_value=None):
            self.assertEqual(self.helper.previous_system(), dict(ok=False, previous={}))
        with patch.object(self.helper, "run", return_value='{"deployments":[{"booted":true}]}'):
            self.assertEqual(self.helper.previous_system(), dict(ok=True, previous={}))
        saved = dict(booted=False, version="0.9.9-1", timestamp=1795517237, checksum="b" * 64)
        current = dict(booted=True, version="0.9.9-1", checksum="a" * 64)
        typed = [{k: {"type": "b" if type(v) is bool else "t" if type(v) is int else "s", "data": v}
                  for k, v in d.items()} for d in (saved, current)]
        with patch.object(self.helper, "run", return_value=None), \
                patch.object(self.helper, "busjson", return_value=typed) as bus, \
                patch.object(self.helper, "run_as_admin", return_value=subprocess.CompletedProcess([], 0, "", "")):
            result = self.helper.previous_system()
            self.assertTrue(result["ok"] and result["previous"]["pending"])
            self.assertEqual(result["previous"]["build"], "bbbbbbbb")
            self.assertRegex(result["previous"]["date"], r"^2026-11-24$")
            self.assertTrue(self.helper.rollback()["ok"])
            self.assertIn("--allow-interactive-authorization=no", bus.call_args.args)
            typed[0]["timestamp"]["data"] = True
            self.assertFalse(self.helper.previous_system()["ok"])

    def test_command_failure_keeps_the_reason_and_does_not_offer_restart(self):
        for code, stderr, reason in ((1, "progress\nRead-only file system\n", "Read-only file system"),
                                     (126, "", "Couldn't choose")):
            with self.subTest(code=code), patch.object(self.helper, "run_as_admin", return_value=
                    subprocess.CompletedProcess([], code, "", stderr)), patch.object(self.helper, "run") as read:
                result = self.helper.rollback()
            self.assertFalse(result["ok"])
            self.assertIn(reason, result["message"])
            read.assert_not_called()

    def test_unavailable_or_timed_out_command_is_retryable(self):
        for error in (OSError("helper unavailable"), subprocess.TimeoutExpired("rollback", 120)):
            with patch.object(self.helper, "run_as_admin", side_effect=error):
                self.assertFalse(self.helper.rollback()["ok"])

    def test_success_requires_readback_of_the_next_boot(self):
        current = {"booted": True, "version": "0.9.9-1"}
        old = {"booted": False, "version": "0.9.8-9", "timestamp": 1795517237}
        with patch.object(self.helper, "run_as_admin", return_value=
                subprocess.CompletedProcess([], 0, "Done", "")) as command:
            for value in (None, "not json", "{}", json.dumps({"deployments": [current, old]}),
                          json.dumps({"deployments": [dict(old, staged=True), current]})):
                with patch.object(self.helper, "run", return_value=value):
                    self.assertFalse(self.helper.rollback()["ok"], value)
            with patch.object(self.helper, "run", return_value=json.dumps({"deployments": [old, current]})):
                reply = self.helper.rollback()
            self.assertTrue(reply["ok"])
            self.assertTrue(reply["previous"]["pending"])
            self.assertEqual(reply["previous"]["version"], "0.9.8-9")
            self.assertEqual(command.call_args.args[0], [f"{self.helper.BINDIR}/monet", "rollback"])


class UpdateHistory(unittest.TestCase):
    def setUp(self):
        self.helper = quick_helper()

    def entry(self, outcome, invocation=1, seconds=1000):
        return {"MESSAGE_ID": getattr(self.helper, "UPDATE_" + outcome),
                "INVOCATION_ID": f"{invocation:032x}", "__REALTIME_TIMESTAMP": str(seconds * 1000000)}

    def parse(self, *entries):
        return self.helper.recent_update_results("\n".join(json.dumps(entry) for entry in entries))

    def test_recovery_is_newest_and_each_attempt_is_shown_once(self):
        entries = [self.entry("FAILED", 1, 1000), self.entry("FAILED", 1, 1001),
                   self.entry("FINISHED", 2, 1100)]
        self.assertEqual(self.parse(*entries), [{"time": 1100000, "result": "done"},
                                               {"time": 1001000, "result": "failed"}])

    def test_a_successful_job_message_after_a_skip_is_not_an_update(self):
        self.assertEqual(self.parse(self.entry("SKIPPED"), self.entry("FINISHED")),
                         [{"time": 1000000, "result": "skipped"}])
        self.assertEqual(self.parse(self.entry("FINISHED"), self.entry("SKIPPED")),
                         [{"time": 1000000, "result": "skipped"}])

    def test_history_is_bounded_and_ignores_runs_that_never_started(self):
        entries = [self.entry("FINISHED", i, 1000 + i) for i in range(30)]
        items = self.parse(*entries)
        self.assertEqual(len(items), 10)
        self.assertEqual(items[0]["time"], 1029000)
        self.assertEqual(items[-1]["time"], 1020000)
        entry = self.entry("FINISHED")
        del entry["INVOCATION_ID"]
        self.assertEqual(self.parse(entry), [])

    def test_dates_and_malformed_entries_cannot_turn_into_success(self):
        for value in (None, [], "bad", "-1", "0", "9" * 25):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.parse(dict(self.entry("FINISHED"), __REALTIME_TIMESTAMP=value))
        with self.assertRaises(ValueError):
            self.helper.recent_update_results("not json")
        with self.assertRaises(ValueError):
            self.parse([])

    def test_unavailable_history_is_distinct_from_no_saved_history(self):
        for output, code, expected in (("", 0, True), ("", 1, False), ("bad", 0, False)):
            with patch.object(self.helper, "run", return_value="LoadState=loaded\nActiveState=failed\nSubState=failed"), \
                    patch.object(self.helper.subprocess, "run", return_value=subprocess.CompletedProcess([], code, output, "")):
                self.assertEqual(self.helper.update_history(), {"ok": expected, "items": [], "state": "idle"})
        for error in (OSError("missing"), subprocess.TimeoutExpired("journalctl", 5)):
            with patch.object(self.helper, "run", return_value=None), \
                    patch.object(self.helper.subprocess, "run", side_effect=error):
                self.assertEqual(self.helper.update_history(), {"ok": False, "items": [], "state": "unknown"})

    def test_active_and_retry_state_does_not_hide_the_previous_failure(self):
        for active, sub, state in (("activating", "start", "running"),
                                   ("activating", "auto-restart", "retry"),
                                   ("activating", "auto-restart-queued", "retry")):
            with patch.object(self.helper, "run", return_value=f"LoadState=loaded\nActiveState={active}\nSubState={sub}"), \
                    patch.object(self.helper.subprocess, "run", return_value=subprocess.CompletedProcess(
                        [], 0, json.dumps(self.entry("FAILED")), "")) as read:
                result = self.helper.update_history()
                self.assertEqual(result["state"], state)
                self.assertEqual(result["items"][0]["result"], "failed")
                args = read.call_args.args[0]
                self.assertIn("_PID=1", args)
                self.assertIn("UNIT=monet-update.service", args)


class NetworkGate(unittest.TestCase):
    def test_metered_unknown_missing_and_invalid_network_states_skip_automatic_work(self):
        with tempfile.TemporaryDirectory(prefix="monet-network-fixture-") as tmp:
            bus = Path(tmp) / "busctl"
            bus.write_text('#!/bin/sh\nprintf "%s\\n" "$FIXTURE_METERED"\nexit "$FIXTURE_EXIT"\n')
            bus.chmod(0o700)
            for response, code, allowed in (("u 0", "0", False), ("u 1", "0", False), ("u 2", "0", True),
                                             ("u 3", "0", False), ("u 4", "0", True), ("", "1", False),
                                             ("u 2", "1", False), ("garbage", "0", False)):
                with self.subTest(response=response, code=code):
                    gate = GATE.replace("$$", "$").replace("/var/lib/monet/auto-updates-off", str(Path(tmp) / "off"))
                    done = subprocess.run(shlex.split(gate),
                                          env=dict(os.environ, PATH=tmp, FIXTURE_METERED=response, FIXTURE_EXIT=code),
                                          capture_output=True, timeout=5)
                    self.assertEqual(done.returncode == 0, allowed)


@unittest.skipUnless(os.environ.get("MONET_NATIVE_SYSTEMD_TESTS") == "1", "opt-in transient user-service fixture")
class NativeRetry(unittest.TestCase):
    def test_native_success_failure_and_skip_events_keep_their_meaning(self):
        helper = quick_helper()
        for mode, expected in (("success", "done"), ("failure", "failed"), ("skip", "skipped")):
            name = "monet-history-fixture-" + uuid.uuid4().hex + ".service"
            args = ["systemd-run", "--user", "--quiet", "--wait", "--unit=" + name, "--property=Type=oneshot"]
            if mode == "skip":
                args.append("--property=ExecCondition=/bin/false")
            args.append("/bin/false" if mode == "failure" else "/bin/true")
            try:
                subprocess.run(args, capture_output=True, timeout=10)
                journal = subprocess.run(["journalctl", "--user", "-u", name, "--no-pager", "-o", "json"],
                                         capture_output=True, text=True, timeout=5, check=True)
                entries = [json.loads(line) for line in journal.stdout.splitlines()]
                # A disposable user unit exercises the same native events without
                # starting the laptop's real privileged updater.
                for entry in entries:
                    entry["INVOCATION_ID"] = entry.get("USER_INVOCATION_ID")
                items = helper.recent_update_results("\n".join(json.dumps(entry) for entry in entries))
                self.assertEqual([item["result"] for item in items], [expected])
            finally:
                subprocess.run(["systemctl", "--user", "stop", name], capture_output=True, timeout=10)
                subprocess.run(["systemctl", "--user", "reset-failed", name], capture_output=True, timeout=10)

    def scenario(self, behavior, expected, final_state):
        with tempfile.TemporaryDirectory(prefix="monet-retry-fixture-") as tmp:
            root = Path(tmp)
            count, mode, script, bus, off = [root / name for name in ("count", "metered", "run", "busctl", "off")]
            mode.write_text("u 4")
            bus.write_text(f'#!/bin/sh\nIFS= read -r value < "{mode}" || :\nprintf "%s\\n" "$value"\n')
            bus.chmod(0o700)
            script.write_text(f'''#!/bin/sh
n=0
if [ -f "{count}" ]; then read -r n < "{count}"; fi
n=$((n + 1))
printf '%s\\n' "$n" > "{count}"
case {behavior} in
 recover) [ "$n" -ge 2 ] ;;
 metered) printf 'u 1\\n' > "{mode}"; exit 1 ;;
 off) printf 'off\\n' > "{off}"; exit 1 ;;
 *) exit 1 ;;
esac
''')
            script.chmod(0o700)
            name = "monet-update-fixture-" + uuid.uuid4().hex + ".service"
            policy = dict(line.split("=", 1) for line in UNIT.splitlines()
                          if line.startswith(("Type=", "Restart=", "StartLimitBurst=")))
            args = ["systemd-run", "--user", "--no-block", "--quiet", "--unit=" + name,
                    "--property=RestartSec=200ms", "--property=StartLimitIntervalSec=10s",
                    "--property=ConditionPathExists=!" + str(off),
                    "--property=ExecCondition=" + GATE.replace("/var/lib/monet/auto-updates-off", str(off)),
                    "--setenv=PATH=" + tmp]
            args += ["--property=" + key + "=" + value for key, value in policy.items()]
            try:
                started = subprocess.run([*args, str(script)], capture_output=True, text=True, timeout=10)
                self.assertEqual(started.returncode, 0, started.stderr)
                state = {}
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    shown = subprocess.run(["systemctl", "--user", "show", name, "--property=ActiveState,SubState,Result"],
                                           capture_output=True, text=True, timeout=5)
                    state = dict(line.split("=", 1) for line in shown.stdout.splitlines() if "=" in line)
                    if count.exists() and state.get("ActiveState") in ("failed", "inactive"):
                        break
                    time.sleep(.05)
                self.assertEqual(int(count.read_text()), expected, str(state))
                self.assertEqual(state.get("ActiveState"), final_state, str(state))
                # A terminal state must stay terminal beyond several retry intervals.
                time.sleep(1)
                self.assertEqual(int(count.read_text()), expected)
            finally:
                subprocess.run(["systemctl", "--user", "stop", name], capture_output=True, timeout=10)
                subprocess.run(["systemctl", "--user", "reset-failed", name], capture_output=True, timeout=10)

    def test_a_temporary_failure_recovers_on_the_next_attempt(self):
        self.scenario("recover", 2, "inactive")

    def test_a_persistent_failure_stops_after_three_attempts(self):
        self.scenario("fail", 3, "failed")

    def test_switching_to_a_metered_network_cancels_the_retry(self):
        self.scenario("metered", 1, "inactive")

    def test_turning_automatic_updates_off_cancels_the_retry(self):
        self.scenario("off", 1, "inactive")
