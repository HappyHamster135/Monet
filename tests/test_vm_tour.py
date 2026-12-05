"""A launcher screenshot cannot qualify Settings when another app has focus."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('vm_tour', ROOT / 'tools/vm-test.py')
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)


def activation(resource='monet-settings', **values):
    return 'kwin_wayland: js: MONET_VM_ACTIVE ' + json.dumps(dict(
        resource=resource, pid=42, minimized=False, width=900, height=700, **values))


class DesktopTour(unittest.TestCase):
    def test_lock_requires_a_new_transition_and_rejects_later_read_failures(self):
        machine = Mock()
        previous = 'MONET_VM_LOCKED false\n'
        machine.serial.return_value = previous
        with self.assertRaises(RuntimeError): vm.require_lock(machine, False, len(previous), seconds=0)
        machine.serial.return_value = previous + 'MONET_VM_LOCKED true\n'
        vm.require_lock(machine, True, len(previous), seconds=0)
        machine.serial.return_value += 'MONET_VM_LOCKED unknown\n'
        with self.assertRaises(RuntimeError): vm.require_lock(machine, True, len(previous), seconds=0)
        mark = len(machine.serial.return_value)
        machine.serial.return_value += 'MONET_VM_LOCKED false\n'
        vm.require_lock(machine, False, mark, seconds=0)

    def test_guest_observer_treats_failed_or_malformed_lock_reads_as_unknown(self):
        import subprocess
        spec = importlib.util.spec_from_file_location('desktop_observer', ROOT / 'tools/vm-desktop-observer.py')
        observer = importlib.util.module_from_spec(spec); spec.loader.exec_module(observer)
        for output, code, expected in [('b true\n', 0, 'true'), ('b false\n', 0, 'false'),
                                        ('b true\n', 1, 'unknown'), ('', 0, 'unknown')]:
            invoke = Mock(return_value=subprocess.CompletedProcess([], code, output))
            self.assertEqual(observer.lock_state(['busctl', '--user', 'call'], invoke), expected)
            self.assertEqual(invoke.call_args.args[0][-1], 'GetActive')

    def test_incomplete_or_interrupted_tour_blocks_the_release(self):
        with tempfile.TemporaryDirectory() as folder:
            run = vm.Run(Mock(), folder)
            with patch.object(vm, 'tour', return_value=True):
                self.assertEqual(run.desktop_tour(), 10)  # unlock alone is insufficient
            run.tour_checks = {name: {'verified': True} for name in ('terminal', 'app-menu', 'files', 'settings', 'lock', 'unlock')}
            with patch.object(vm, 'tour', return_value=False):
                self.assertEqual(run.desktop_tour(), 10)
            with patch.object(vm, 'tour', side_effect=RuntimeError('Steam stole focus')):
                self.assertEqual(run.desktop_tour(), 10)
            with patch.object(vm, 'tour', return_value=True):
                self.assertEqual(run.desktop_tour(), 0)

    def test_only_latest_verified_app_identity_counts(self):
        self.assertEqual(vm.active_window(activation())['resource'], 'monet-settings')
        for later in ('{}', 'null', 'broken', '{"resource":"monet-settings"}'):
            self.assertEqual(vm.active_window(activation() + '\njs: MONET_VM_ACTIVE ' + later), {})
        self.assertEqual(vm.active_window(activation() + '\n' + activation('steam'))['resource'], 'steam')
        self.assertEqual(vm.active_window('screenshot 39-settings\nSteam: Monet Settings'), {})

    def test_wrong_window_receives_no_query_or_command(self):
        machine = Mock()
        machine.serial.return_value = activation('steam')
        with patch.object(vm.time, 'monotonic', side_effect=[0, 20]):
            with self.assertRaisesRegex(RuntimeError, 'observed steam'):
                vm.type_in(machine, vm.RUNNER_WINDOWS, 'monet-settings')
        machine.type.assert_not_called()
        machine.keys.assert_not_called()

    def test_focus_stolen_while_typing_never_reaches_enter(self):
        machine = Mock()
        machine.serial.side_effect = [activation('krunner'), activation('steam')]
        with self.assertRaisesRegex(RuntimeError, 'observed steam'):
            vm.type_in(machine, vm.RUNNER_WINDOWS, 'monet-settings')
        machine.type.assert_called_once_with('monet-settings')
        machine.keys.assert_not_called()

    def test_interrupted_launch_retries_but_stops_after_three_attempts(self):
        machine = Mock()
        with patch.object(vm, 'require_focus', side_effect=[RuntimeError('steam'), {'resource': 'krunner'}]):
            self.assertEqual(vm.open_shortcut(machine, 'meta_l-r', vm.RUNNER_WINDOWS)['resource'], 'krunner')
        self.assertEqual([call.args for call in machine.keys.call_args_list], [('meta_l-r',), ('esc',), ('meta_l-r',)])
        machine.reset_mock()
        with patch.object(vm, 'require_focus', side_effect=RuntimeError('steam')):
            with self.assertRaises(RuntimeError): vm.open_shortcut(machine, 'meta_l-r', vm.RUNNER_WINDOWS)
        self.assertEqual(len(machine.keys.call_args_list), 5)
        machine.type.assert_not_called()

    def test_screenshot_is_verified_on_both_sides_of_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            machine = Mock()
            machine.serial.side_effect = [activation(), activation('steam')]
            run = vm.Run(machine, folder)
            with self.assertRaises(RuntimeError):
                run.checked_shot('settings', vm.SETTINGS_WINDOWS)
            self.assertEqual(run.tour_checks, {})
            run.tour_result(unlocked=True)
            result = json.loads((Path(folder) / 'desktop-tour.json').read_text())
            self.assertFalse(result['complete'])
            machine.serial.side_effect = None
            for name, resources in (('files', vm.FILES_WINDOWS), ('settings', vm.SETTINGS_WINDOWS),
                                    ('terminal', vm.TERMINAL_WINDOWS), ('app-menu', {'plasmashell'})):
                machine.serial.return_value = activation(sorted(resources)[0])
                run.checked_shot(name, resources)
            run.tour_checks.update(lock={'verified': True}, unlock={'verified': True})
            run.tour_result(unlocked=True)
            self.assertTrue(json.loads((Path(folder) / 'desktop-tour.json').read_text())['complete'])
            run.tour_result(unlocked=True, error='Lock test interrupted')
            self.assertFalse(json.loads((Path(folder) / 'desktop-tour.json').read_text())['complete'])
