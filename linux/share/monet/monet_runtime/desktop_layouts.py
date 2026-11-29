"""Versioned desktop snapshots, edit history and named layouts.

Only panel/widget preferences are stored. Running timers, documents, notes,
wallpaper, screen modes and application state never form part of a layout.
"""
import copy
import base64
import binascii
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET

LIMIT = 4 * 1024 * 1024
TOKEN = re.compile(r'[a-zA-Z0-9_-]{1,80}\Z')
RUNTIME = {'deadline', 'warnedDevices', 'timerResult', 'timerPaused', 'focusRound', 'focus', 'watchStart', 'watchElapsed'}


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix='.layout-')
    try:
        with os.fdopen(descriptor, 'w') as stream:
            json.dump(data, stream, ensure_ascii=False, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def read(path):
    if path.stat().st_size > LIMIT:
        raise ValueError('This layout is too large.')
    return json.loads(path.read_text())


def validate(snapshot):
    if not isinstance(snapshot, dict) or snapshot.get('schema') != 1:
        raise ValueError('This layout uses an unsupported format.')
    panels = snapshot.get('panels')
    if not isinstance(panels, list) or not 1 <= len(panels) <= 32:
        raise ValueError('A layout must contain between one and 32 panels.')
    keys = set()
    nested_count = 0
    def children(rows, depth=0):
        nonlocal nested_count
        if not isinstance(rows, list) or len(rows) > 128 or depth > 4:
            raise ValueError('Invalid nested widget container.')
        for row in rows:
            nested_count += 1
            if not isinstance(row, dict) or nested_count > 512:
                raise ValueError('Too many nested widgets.')
            key = row.get('key', '')
            if not isinstance(key, str) or not TOKEN.fullmatch(key) or key in keys:
                raise ValueError('Invalid nested widget identity.')
            keys.add(key)
            if not isinstance(row.get('plugin'), str) or not re.fullmatch(r'[a-zA-Z0-9_.-]{1,180}', row['plugin']):
                raise ValueError('Invalid nested widget type.')
            encoded = row.get('settings')
            try:
                if not isinstance(encoded, str) or len(encoded) > LIMIT:
                    raise ValueError('Invalid nested widget preferences.')
                if base64.b64encode(base64.b64decode(encoded, validate=True)).decode('ascii') != encoded:
                    raise ValueError('Invalid nested widget preferences.')
            except (binascii.Error, UnicodeError) as error:
                raise ValueError('Invalid nested widget preferences.') from error
            if 'nested' in row:
                children(row['nested'], depth+1)
    for panel in panels:
        key = panel.get('key', '')
        if not isinstance(key, str) or not TOKEN.fullmatch(key) or key in keys:
            raise ValueError('This layout has duplicate or invalid panels.')
        keys.add(key)
        if not isinstance(panel.get('screen'), int) or not isinstance(panel.get('connector'), str):
            raise ValueError('Invalid display assignment.')
        geometry = panel.get('geometry', {})
        for name, choices in {'location':('top','bottom','left','right'), 'alignment':('left','center','right'),
                              'lengthMode':('fit','fill','custom'), 'hiding':('none','autohide','windowsgobelow','dodgewindows'),
                              'opacity':('adaptive','opaque','translucent')}.items():
            if geometry.get(name) not in choices:
                raise ValueError('Invalid panel ' + name + '.')
        for name in ('height','minimumLength','maximumLength','offset'):
            if type(geometry.get(name)) not in (int,float) or not -32768 <= geometry[name] <= 32768:
                raise ValueError('Invalid panel dimensions.')
        if not 16 <= geometry['height'] <= 512:
            raise ValueError('Invalid panel height.')
        if any(type(geometry.get(name)) is not bool for name in ('floating','floatingApplets')):
            raise ValueError('Invalid panel appearance.')
        widgets = panel.get('widgets')
        if not isinstance(widgets, list) or len(widgets) > 128:
            raise ValueError('Too many widgets in this layout.')
        for widget in widgets:
            key = widget.get('key','')
            if not isinstance(key,str) or not TOKEN.fullmatch(key) or key in keys:
                raise ValueError('This layout has duplicate or invalid items.')
            keys.add(key)
            if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,180}', widget.get('plugin','')):
                raise ValueError('Invalid widget type.')
            if 'nested' in widget:
                children(widget['nested'])
        for object_ in [panel, *widgets]:
            if not isinstance(object_.get('config'), list) or len(object_['config']) > 128:
                raise ValueError('Invalid widget preferences.')
            for group in object_['config']:
                if not isinstance(group.get('path'),list) or len(group['path']) > 8 or any(
                    not isinstance(p,str) or not p or len(p)>180 or p in ('Applets','Configuration','MonetLayout')
                    for p in group['path']):
                    raise ValueError('Invalid preference group.')
                if not isinstance(group.get('values'),dict) or len(group['values']) > 512:
                    raise ValueError('Invalid preference values.')
                for name, value in group['values'].items():
                    if not isinstance(name,str) or len(name)>180 or isinstance(value,dict) or value is None:
                        raise ValueError('Invalid preference value.')
    return snapshot


def defaults(share):
    """Read defaults as well as explicit values, so undo can restore a switch
    whose default had never previously been written to disk."""
    roots = [Path(share), Path(os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share')), Path('/usr/share')]
    result = {}
    for root in roots:
        for path in (root/'plasma/plasmoids').glob('*/contents/config/main.xml'):
            plugin = path.parents[2].name
            if plugin in result:
                continue
            groups = {}
            try:
                tree = ET.parse(path)
                for group in tree.findall('.//{*}group'):
                    values = {}
                    for entry in group.findall('{*}entry'):
                        name = entry.get('name'); node = entry.find('{*}default')
                        if not name or node is None or node.get('code') == 'true':
                            continue
                        text = node.text or ''; kind = entry.get('type','String').lower()
                        if kind == 'bool': value = text.lower() == 'true'
                        elif kind in ('int','uint','longlong','ulonglong'): value = int(text or '0')
                        elif kind == 'double': value = float(text or '0')
                        elif kind == 'stringlist': value = text.split(',') if text else []
                        elif kind == 'enum':
                            choices = [e.get('name') for e in entry.findall('{*}choices/{*}choice')]
                            value = choices.index(text) if text in choices else int(text or '0')
                        elif kind in ('string','path','url'): value = text
                        else: continue
                        values[name] = value
                    if values: groups[group.get('name','General')] = values
            except (ET.ParseError, ValueError, OSError):
                continue
            result[plugin] = groups
    # Monet always hides the compatibility bridge's status icon. Treat its
    # delayed first-login initialization as the same default, not an edit.
    result.setdefault('org.kde.plasma.systemtray', {}).setdefault('General', {}).setdefault(
        'disabledStatusNotifiers', ['Xwayland Video Bridge'])
    # These KDE applets can embed their schema in a compiled resource. With
    # no XML on disk, Plasma's readConfig(key, '') coerces launcher lists to
    # text; writing that text back clears the live task manager's pins.
    # A typed fallback lets KConfig decode its escaped list correctly.
    for plugin in ('org.kde.plasma.icontasks', 'org.kde.plasma.taskmanager'):
        result.setdefault(plugin, {}).setdefault('General', {}).setdefault('launchers', [])
    return result


def record(session, snapshot):
    if session['states'][session['cursor']] == snapshot:
        return False
    session['states'] = session['states'][:session['cursor']+1] + [snapshot]
    if len(session['states']) > 50:
        session['states'] = session['states'][-50:]
    while len(session['states']) > 2 and len(json.dumps(session)) > LIMIT * .8:
        session['states'].pop(0)
    session['cursor'] = len(session['states'])-1
    return True


def summarize(snapshot):
    return [{'edge':p['geometry']['location'], 'height':p['geometry']['height'],
             'lengthMode':p['geometry']['lengthMode'], 'length':p['geometry']['maximumLength'],
             'screen':p['connector'] or 'Display ' + str(p['screen']+1),
             'items':[w['plugin'] for w in p['widgets']]} for p in snapshot['panels']]


def preset(snapshot, name):
    snapshot = copy.deepcopy(snapshot)
    primaries = {}
    for panel in snapshot['panels']:
        if any(w['plugin'] == 'org.monet.notch' for w in panel['widgets']): continue
        score = (100 if any(w['plugin'] == 'org.monet.quick' for w in panel['widgets']) else 0) + len(panel['widgets'])
        screen = panel['connector'] or panel['screen']
        if screen not in primaries or score > primaries[screen][0]: primaries[screen] = (score,panel['key'])
    for panel in snapshot['panels']:
        notch = [w for w in panel['widgets'] if w['plugin'] == 'org.monet.notch']
        if notch:
            for widget in notch:
                general = next((g for g in widget['config'] if g['path'] == ['General']), None)
                if general is None:
                    general = {'path':['General'],'values':{}}; widget['config'].append(general)
                general['values'].update({'expandedWidth':464, 'toolHeight':420, 'autoHide':name == 'minimal'})
            continue
        # App launchers, custom widgets and background app icons stay in place.
        replaceable = {'org.monet.'+key for key in ('quick','sound','battery','wifi','bluetooth','brightness','nightlight','quiet')}
        controls = {'minimal':['quick'], 'laptop':['quick','sound','battery'],
                    'full':['quick','sound','battery','wifi','bluetooth','brightness','nightlight','quiet']}[name]
        primary = primaries[panel['connector'] or panel['screen']][1] == panel['key']
        if not primary: continue
        existing = {w['plugin']:w for w in panel['widgets'] if w['plugin'] in replaceable}
        original = panel['widgets']; insertion = next((i for i,w in enumerate(original) if w['plugin'] in replaceable),len(original))
        retained = [w for w in original if w['plugin'] not in replaceable]
        selected = [existing.get('org.monet.'+key, {'key':'preset-'+uuid.uuid4().hex,
                    'plugin':'org.monet.'+key,'config':[]}) for key in controls]
        panel['widgets'] = retained[:insertion] + selected + retained[insertion:]
        panel['geometry'].update({'floating':name != 'full','alignment':'center','offset':0,
            'lengthMode':'fill' if name == 'full' else 'fit','height':52 if name == 'minimal' else 60,
            'minimumLength':0,'maximumLength':0})
    return snapshot


class Layouts:
    def __init__(self, bus, share, state=None, data=None, screens=None):
        self.bus, self.share = bus, Path(share)
        self.state = Path(state or Path(os.environ.get('XDG_STATE_HOME',Path.home()/'.local/state'))/'monet/desktop-layouts')
        self.data = Path(data or Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share'))/'monet/layouts')
        self.screens = screens or []
        self.schema = defaults(share)
        self.source = (self.share/'monet/desktop-layouts.js').read_text()

    def native(self, action, payload=None, optional=False):
        arguments = ('s', json.dumps(payload, ensure_ascii=True)) if payload is not None else ()
        response = self.bus('--user', 'call', 'org.kde.plasmashell', '/Monet/PanelLayout',
                            'org.monet.PanelLayout1', action, *arguments)
        if not response and optional:
            return None
        try:
            result = json.loads(response[0])
        except (ValueError, IndexError, TypeError) as error:
            raise ValueError('Open the desktop editor before restoring widget settings.') from error
        if not isinstance(result, dict) or result.get('ok') is not True:
            raise ValueError(result.get('problem', 'Could not restore nested widgets.') if isinstance(result, dict) else 'Invalid widget response.')
        return result

    def evaluate(self, action, **extra):
        if action == 'capture':
            native = self.native('capture', optional=True)
            extra['nested'] = native['widgets'] if native else {}
        request = dict(action=action, defaults=self.schema, screens=self.screens, **extra)
        script = self.source.replace('LAYOUT_REQUEST',json.dumps(request,ensure_ascii=True))
        response = self.bus('--user','call','org.kde.plasmashell','/PlasmaShell','org.kde.PlasmaShell','evaluateScript','s',script)
        try: result = json.loads(response[0])
        except (ValueError,IndexError,TypeError) as error:
            raise ValueError('The desktop did not answer. Try again.') from error
        if result.get('ok') is not True: raise ValueError(result.get('problem','The layout could not be changed.'))
        return result

    def snapshot(self):
        return validate(self.evaluate('capture')['snapshot'])

    def apply(self, snapshot):
        validate(snapshot)
        plan = None
        for _ in range(350):
            result = self.evaluate('restore',snapshot=snapshot,plan=plan)
            if not result.get('pending'): return
            plan = result['pending']
            if plan['stage'] == 'nested':
                if plan.get('nested'):
                    self.native('restore', plan['nested'])
                plan['stage'] = 'retire'
            time.sleep(.04)
        raise ValueError('The desktop took too long to restore this layout.')

    def catalog(self):
        rows = [{'id':'preset-'+name,'name':title,'preset':True,'description':description}
                for name,title,description in [('minimal','Minimal','A compact bar with your apps and Quick Settings.'),
                    ('laptop','Laptop','Quick Settings, Sound and Battery within easy reach.'),
                    ('full','Full controls','Separate icons for your everyday controls on a full-width bar.')]]
        for path in sorted(self.data.glob('*.json')):
            try:
                entry = read(path); validate(entry['snapshot'])
                rows.append({'id':path.stem,'name':entry['name'],'description':'Saved layout','preset':False})
            except (OSError,ValueError,KeyError,TypeError): continue
        return rows

    def target(self, ident, current):
        if ident in ('preset-minimal','preset-laptop','preset-full'):
            return preset(current,ident.removeprefix('preset-'))
        if not re.fullmatch(r'[0-9a-f]{32}',ident): raise ValueError('Choose a saved layout.')
        return validate(read(self.data/(ident+'.json'))['snapshot'])

    def command(self, token, action, argument=''):
        if not TOKEN.fullmatch(token): raise ValueError('Invalid editing session.')
        if action in ('begin','capture') and argument:
            try: names = json.loads(bytes.fromhex(argument).decode('utf-8'))
            except (ValueError,UnicodeError) as error: raise ValueError('Could not read connected displays.') from error
            if not isinstance(names,list) or len(names)>64 or any(not isinstance(name,str) or not name or len(name)>256 for name in names):
                raise ValueError('Could not read connected displays.')
            self.screens = names
        self.state.mkdir(parents=True,exist_ok=True,mode=0o700)
        with (self.state/'lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            path = self.state/'sessions'/(token+'.json')
            if action == 'begin' and not path.exists():
                now = self.snapshot()
                session = {'baseline':now,'states':[now],'cursor':0}
            else: session = read(path)
            # Keep disconnected connectors as well as newly attached displays.
            # Screen numbers can change during the same editing session.
            self.screens = list(dict.fromkeys(session.get('screens',[]) + self.screens))
            session['screens'] = self.screens
            if action in ('capture','save','undo','redo','restore','apply','preview'):
                current = self.snapshot(); record(session,current)
            if action in ('undo','redo'):
                cursor = session['cursor'] + (-1 if action == 'undo' else 1)
                if 0 <= cursor < len(session['states']):
                    self.change(session['states'][cursor],current)
                    session['cursor'] = cursor
                    session['states'][cursor] = self.snapshot()
            elif action in ('restore','apply'):
                target = session['baseline'] if action == 'restore' else self.target(argument,current)
                self.change(target,current)
                record(session,self.snapshot())
            elif action == 'save':
                try: name = bytes.fromhex(argument).decode('utf-8').strip()
                except (ValueError,UnicodeError) as error: raise ValueError('Enter a layout name.') from error
                if not name or len(name)>64 or any(ord(c)<32 for c in name): raise ValueError('Use a name between 1 and 64 characters.')
                atomic(self.data/(uuid.uuid4().hex+'.json'),{'name':name,'snapshot':current})
            elif action == 'delete':
                if not re.fullmatch(r'[0-9a-f]{32}',argument): raise ValueError('Choose one of your saved layouts.')
                (self.data/(argument+'.json')).unlink()
            elif action not in ('begin','capture','status','catalog','preview'):
                raise ValueError('Unknown layout action.')
            atomic(path,session)
            result = {'ok':True,'canUndo':session['cursor']>0,'canRedo':session['cursor']<len(session['states'])-1,
                'canRestore':session['states'][session['cursor']] != session['baseline']}
            if action in ('begin','catalog','save','delete'): result['layouts'] = self.catalog()
            if action == 'preview': result['preview'] = summarize(self.target(argument,current))
            return result

    def change(self, target, before):
        atomic(self.state/'recovery.json',{'snapshot':before})
        try: self.apply(target)
        except (ValueError,OSError) as error:
            try: self.apply(before)
            except (ValueError,OSError):
                raise ValueError('Restoring was interrupted. The previous layout is saved for recovery.') from error
            raise


def command(args, bus, share, translate=lambda text:text):
    if not 2 <= len(args) <= 3: return {'ok':False,'problem':translate('Choose a layout action.')}
    if args[1] != 'begin':
        try: return Layouts(bus,share).command(*args)
        except (OSError,ValueError,KeyError,TypeError) as error: return {'ok':False,'problem':translate(str(error))}
    screens = []
    try:
        # Connector names are stable when displays reconnect; numeric indices aren't.
        import subprocess
        response = subprocess.run(['kscreen-doctor','-j'],capture_output=True,text=True,timeout=3)
        screens = [row['name'] for row in json.loads(response.stdout).get('outputs',[]) if row.get('connected')]
    except (OSError,ValueError,KeyError,subprocess.TimeoutExpired): screens=[]
    try: return Layouts(bus,share,screens=screens).command(*args)
    except (OSError,ValueError,KeyError,TypeError) as error: return {'ok':False,'problem':translate(str(error))}
