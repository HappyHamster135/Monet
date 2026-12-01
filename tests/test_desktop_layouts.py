"""Exercise layout history and persistence without touching the user's desktop."""
import copy
import base64
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('desktop_layouts',ROOT/'linux/share/monet/monet_runtime/desktop_layouts.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def snapshot():
    return {'schema':1,'panels':[{'key':'p7','screen':0,'connector':'eDP-1','config':[],
        'geometry':{'location':'bottom','alignment':'center','offset':0,'lengthMode':'fit','minimumLength':0,
        'maximumLength':0,'height':60,'hiding':'none','floating':True,'floatingApplets':False,'opacity':'translucent'},
        'widgets':[{'key':'w9','plugin':'org.kde.plasma.icontasks','config':[{'path':['General'],
        'values':{'launchers':['applications:my-app.desktop']}}]},
        {'key':'w10','plugin':'org.monet.quick','config':[{'path':['General'],'values':{'showVolume':True}}]}]}]}


class Layouts(unittest.TestCase):
    def test_keep_visible_panels_roundtrip_the_real_plasma_policy(self):
        value=snapshot()
        for mode in ('none','autohide','dodgewindows','windowsgobelow'):
            value['panels'][0]['geometry']['hiding']=mode
            self.assertEqual(m.validate(copy.deepcopy(value)),value)
        for mode in ('windowsbelow','windowscover','unknown'):
            value['panels'][0]['geometry']['hiding']=mode
            with self.assertRaises(ValueError):m.validate(value)

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.service=m.Layouts(None,ROOT/'linux/share',state=root/'state',data=root/'data')
        self.live=snapshot();self.operations=[]
        self.service.snapshot=lambda:copy.deepcopy(self.live)
        def apply(value):
            self.operations.append(copy.deepcopy(value));self.live=copy.deepcopy(value)
        self.service.apply=apply
        self.call('begin')

    def call(self,action,arg=''):
        return self.service.command('editor',action,arg)

    def test_undo_captures_latest_edit_and_redo_returns_it(self):
        baseline=copy.deepcopy(self.live)
        self.live['panels'][0]['geometry']['height']=80
        self.assertTrue(self.call('undo')['canRedo'])
        self.assertEqual(self.live,baseline)
        self.assertTrue(self.call('redo')['canUndo'])
        self.assertEqual(self.live['panels'][0]['geometry']['height'],80)
        self.call('undo')
        self.live['panels'][0]['geometry']['height']=40
        self.assertFalse(self.call('capture')['canRedo'])

    def test_restore_original_survives_bounded_history_and_can_be_undone(self):
        before=copy.deepcopy(self.live)
        for index in range(65):
            self.live['panels'][0]['geometry']['height']=30+index;self.call('capture')
        self.call('restore');self.assertEqual(self.live,before)
        self.call('undo');self.assertEqual(self.live['panels'][0]['geometry']['height'],94)
        session=m.read(self.service.state/'sessions/editor.json')
        self.assertLessEqual(len(session['states']),50)

    def test_saved_layout_roundtrip_and_preview_does_not_apply(self):
        baseline=copy.deepcopy(self.live)
        rows=self.call('save','My laptop 🎨'.encode().hex())['layouts']
        saved=next(row for row in rows if not row['preset'])
        self.live['panels'][0]['widgets'].pop()
        preview=self.call('preview',saved['id'])
        self.assertEqual(preview['preview'][0]['items'],['org.kde.plasma.icontasks','org.monet.quick'])
        self.assertEqual(self.operations,[])
        self.call('apply',saved['id']);self.assertEqual(self.live,baseline)
        self.assertEqual((self.service.data/(saved['id']+'.json')).stat().st_mode & 0o777,0o600)
        self.call('delete',saved['id'])
        self.assertFalse(any(not row['preset'] for row in self.service.catalog()))

    def test_notch_tool_shortcuts_survive_saved_layout_restore(self):
        values={'leftRail':'tool-color,captures,lyrics','rightRail':'tool-files,tool-snippets',
                'tabs':'music,clipboard,tools','pageOrder':'lyrics,clipboard,tool-snippets,captures',
                'expandedWidth':464,'toolHeight':420}
        self.live['panels'][0]['widgets'].append({'key':'w11','plugin':'org.monet.notch',
            'config':[{'path':['General'],'values':values.copy()}]})
        saved=next(row for row in self.call('save','Notch tools'.encode().hex())['layouts'] if not row['preset'])
        self.live['panels'][0]['widgets'][-1]['config'][0]['values']['leftRail']='none'
        self.live['panels'][0]['widgets'][-1]['config'][0]['values']['pageOrder']='none'
        self.call('apply',saved['id'])
        self.assertEqual(self.live['panels'][0]['widgets'][-1]['config'][0]['values'],values)

    def test_presets_keep_app_pins_and_custom_widgets(self):
        self.live['panels'][0]['widgets'].append({'key':'w15','plugin':'custom.clock','config':[]})
        pins=copy.deepcopy(self.live['panels'][0]['widgets'][0])
        for name in ('minimal','laptop','full'):
            target=m.preset(self.live,name);m.validate(target)
            self.assertIn(pins,target['panels'][0]['widgets'])
            self.assertTrue(any(w['plugin']=='custom.clock' for w in target['panels'][0]['widgets']))
            self.assertEqual(len([w for w in target['panels'][0]['widgets'] if w['plugin']=='org.monet.quick']),1)

    def test_failed_apply_restores_before_and_keeps_recovery_copy(self):
        before=copy.deepcopy(self.live);operations=[]
        def fail_once(value):
            operations.append(value)
            if len(operations)==1:
                self.live['panels'][0]['widgets']=[]
                raise ValueError('Injected applet creation failure')
            self.live=copy.deepcopy(value)
        self.service.apply=fail_once
        with self.assertRaisesRegex(ValueError,'Injected'):
            self.call('apply','preset-laptop')
        self.assertEqual(self.live,before)
        self.assertEqual(m.read(self.service.state/'recovery.json')['snapshot'],before)
        self.assertEqual(self.call('status')['canUndo'],False)

    def test_invalid_data_never_reaches_apply(self):
        for modify in (lambda s:s.update(schema=55),lambda s:s['panels'][0]['geometry'].update(height=-1),
                       lambda s:s['panels'][0]['widgets'][1].update(key='w9'),
                       lambda s:s['panels'][0]['widgets'][0].update(plugin='../../bad')):
            bad=snapshot();modify(bad)
            with self.assertRaises(ValueError):m.validate(bad)
        for token in ('../escape','','x'*81):
            with self.assertRaises(ValueError):self.service.command(token,'begin')
        for name in ('','0a','00','z'*20):
            with self.assertRaises(ValueError):self.call('save',name)
        self.assertEqual(self.operations,[])

    def test_corrupt_saved_file_does_not_hide_good_layouts(self):
        self.call('save','Good'.encode().hex())
        (self.service.data/'broken.json').write_text('{bad')
        self.assertEqual([r['name'] for r in self.service.catalog() if not r['preset']],['Good'])

    def test_explicit_defaults_include_previously_unwritten_switches(self):
        defaults=m.defaults(ROOT/'linux/share')
        self.assertTrue(defaults['org.monet.quick']['General']['showVolume'])
        self.assertFalse(defaults['org.monet.sound']['General']['showPercent'])

    def test_compiled_kde_task_managers_keep_launcher_lists_typed(self):
        from unittest.mock import patch
        with patch.object(Path, 'glob', return_value=iter(())):
            defaults=m.defaults(self.tmp.name)
        for plugin in ('org.kde.plasma.icontasks', 'org.kde.plasma.taskmanager'):
            self.assertEqual(defaults[plugin]['General']['launchers'], [])

    def test_nested_preferences_survive_named_layout_and_reject_corruption(self):
        child = {'key':'t18', 'plugin':'org.kde.plasma.volume',
                 'settings':base64.b64encode(b'[General]\nshowPercent=true\n').decode()}
        self.live['panels'][0]['widgets'].append({'key':'w17','plugin':'org.kde.plasma.systemtray',
                                                'config':[], 'nested':[child]})
        baseline = copy.deepcopy(self.live)
        m.validate(baseline)
        saved = next(row for row in self.call('save', 'Tray layout'.encode().hex())['layouts'] if not row['preset'])
        self.live['panels'][0]['widgets'].pop()
        self.call('apply', saved['id'])
        self.assertEqual(self.live, baseline)
        for change in ({'settings':'broken!'}, {'settings':'🎨'}, {'key':'w9'}, {'plugin':'../bad'}, {'nested':{}}, {'settings':None}):
            bad = copy.deepcopy(baseline)
            bad['panels'][0]['widgets'][-1]['nested'][0].update(change)
            with self.assertRaises(ValueError): m.validate(bad)

    def test_nested_failure_stops_before_retiring_live_panels(self):
        service = m.Layouts(None, ROOT/'linux/share')
        stages = []
        def evaluate(action, **extra):
            stages.append(extra['plan'])
            return {'ok':True,'pending':{'stage':'nested','nested':{'17':[]}}}
        service.evaluate = evaluate
        def fail(*args, **kwargs): raise ValueError('Nested restore failed')
        service.native = fail
        with self.assertRaisesRegex(ValueError, 'Nested restore failed'): service.apply(snapshot())
        self.assertEqual(stages, [None])

    def test_reconnected_display_names_are_kept_during_an_editing_session(self):
        for names in (['eDP-1'],['eDP-1','DP-2'],['eDP-1']):
            self.call('capture',json.dumps(names).encode().hex())
        self.assertEqual(self.service.screens,['eDP-1','DP-2'])
        self.assertEqual(m.read(self.service.state/'sessions/editor.json')['screens'],['eDP-1','DP-2'])
        for names in ({'name':'DP-1'},['']):
            with self.assertRaises(ValueError):self.call('capture',json.dumps(names).encode().hex())

if __name__=='__main__':unittest.main()
