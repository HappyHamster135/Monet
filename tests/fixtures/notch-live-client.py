"""Exercise Settings against the real notch on a disposable Wayland desktop."""
import json, os, sys, time
from pathlib import Path
from PySide6.QtCore import QUrl, Qt, QPoint
from PySide6.QtDBus import QDBusConnection
from PySide6.QtQml import QQmlExpression
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wayland_pointer import Pointer
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tests.test_resume import r
app=QApplication([])
assert QDBusConnection.sessionBus().registerService('org.monet.NotchSettings')
private=Path(os.environ['XDG_DATA_HOME'])/'monet-desktop-preview/notch/utilities'
sys.path.insert(0,str(Path.home()/'system-share/monet/utilities'));sys.path.insert(0,str(private))
from window import Window
from notch_settings import NotchSettingsWindow
owner=Window('/usr/libexec',defer_catalog=True)
dialog=NotchSettingsWindow(owner);dialog.resize(1160,800);dialog.open_page('content')
output=Path(sys.argv[2]); report=[];root=None

def state():
    rows=[line.split('MONET_LIVE_STATE ',1)[1] for line in (output/'session.log').read_text().splitlines() if 'MONET_LIVE_STATE ' in line]
    return json.loads(rows[-1]) if rows else {}
def until(check,message,seconds=12):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        QTest.qWait(50)
        if check():return
    raise AssertionError(message+' window='+str((dialog.isVisible(),dialog.isMinimized(),dialog.windowHandle().visibility(),dialog.windowHandle().isExposed(),dialog.bridge.previewActive,dialog.stack.currentWidget() is dialog.layout_view))+': '+str(state())+' '+str({k:root.property(k) for k in ('problem','watching','requested','hostActive','visible','token')} if root else ''))
def evaluate(code,obj=None):
    q=dialog.layout_view
    exp=QQmlExpression(q.rootContext(),obj or q.quickWindow(),code)
    value,_=exp.evaluate()
    assert not exp.hasError(),exp.error().toString()
    return value
def lookup(name):
    return evaluate("""(function(){const pending=[contentItem];while(pending.length){const item=pending.pop();
      if(item.objectName===NAME)return item;
      for(const child of item.children)pending.push(child);}return null;})()""".replace('NAME',json.dumps(name)))
def click_named(name):
    item=lookup(name);assert item,name
    point=evaluate('mapToItem(null,width/2,height/2)',item)
    QTest.mouseClick(dialog.layout_view,Qt.LeftButton,pos=QPoint(round(point.x()),round(point.y())))
def command(value):
    until(lambda:not dialog.bridge.busy,'Settings command still busy')
    dialog.bridge.request(value)
    until(lambda:not dialog.bridge.busy,'Settings command failed')
    assert not dialog.bridge.problem,dialog.bridge.problem
try:
    until(lambda:bool(lookup('notchDesktopEdit')),'Settings did not create edit session')
    root=lookup('notchDesktopEdit');editor=lookup('notchVisualEditor')
    until(lambda:root.property('ready') and state().get('editing'),'Notch did not enter edit mode',20)
    token=root.property('token')
    assert state()['opened'] and state()['route']=='sections'
    assert not lookup('notchPreviewLoader'),'A second notch was rendered in Settings'
    # Pages choose actual content; no sample or embedded image is involved.
    for key in ('music','lyrics','queue','clipboard','calendar','time','controls','mixer','files','activity','notes','camera','tools','agents','notifications','captures','downloads','agenda','awake','system','tool-text-tools','tool-color-tools','tool-snippets','tool-emoji'):
        editor.setProperty('selected',key)
        until(lambda:state().get('route')==key and state().get('ready'),'No live page '+key)
        assert root.property('token')==token,'Page changes restarted edit mode'
        report.append(dict(page=key,width=state()['width'],height=state()['height']))
    click_named('notchShowAllPages');until(lambda:state()['route']=='sections','All pages did not open')
    command('pages-music,clipboard,queue,lyrics,tool-snippets,captures')
    until(lambda:state()['sections'][:4]==['music','clipboard','queue','lyrics'],'Real page order did not update')
    # Companion appears even when normally hidden between visits.
    dialog.select_route('activity');command('companion-on');command('companion-rest-hide')
    until(lambda:state()['mode']=='companion' and state()['buddyShowing'] and not state()['opened'],'Companion not presented')
    original_width=state()['restWidth']
    command('closedClock-on');command('headerClock-off')
    until(lambda:state()['closedClock'] and not state()['headerClock'] and state()['restWidth']>original_width,'Clock preferences did not apply')
    assert ':' in state()['clockText'],state()['clockText']
    command('closedClock-off');command('headerClock-on')
    until(lambda:not state()['closedClock'] and state()['headerClock'] and state()['restWidth']==original_width,'Clock preferences did not restore')
    for value in ('companion-style-robot','companion-shape-egg','companion-color-lilac','companion-side-right'):
        command(value)
    until(lambda:state()['buddyStyle']=='robot' and state()['buddyShape']=='egg' and state()['buddyColor']=='lilac' and state()['buddySide']=='right','Companion did not update');QTest.qWait(550)
    # Stop while remaining on the page, then resume explicitly.
    click_named('notchEditToggle');until(lambda:not state()['editing'],'Done did not restore notch')
    until(lambda:not state()['buddyShowing'],'Idle companion stayed forced visible',5)
    click_named('notchEditToggle');until(lambda:state()['editing'] and state()['buddyShowing'],'Resume failed')
    dialog.select_route('layout');until(lambda:state()['mode']=='layout' and state()['opened'],'Layout did not expand')
    # Unsaved size drafts render immediately, without writing config for every frame.
    editor.setProperty('resizing',True)
    evaluate('previewSize(530,480)',editor)
    until(lambda:state()['width']==530 and state()['wanted']==480,'Live size draft not rendered')
    assert state()['savedWidth']!=530
    evaluate('saveSize()',editor)
    until(lambda:not dialog.bridge.busy and state()['savedWidth']==530 and state()['width']==530 and state()['wanted']==480,'Size was not saved')
    QTest.qWait(250)
    # Drag the actual desktop grip through KWin's private virtual pointer.
    pointer=Pointer(Path(os.environ['XDG_RUNTIME_DIR'])/os.environ['WAYLAND_DISPLAY'],version=4)
    until(lambda:bool(state()['grip']),'Missing actual corner grip')
    x,y=state()['grip']; pointer.point(round(x),round(y));QTest.qWait(100)
    pointer.button(True)
    for i in range(1,9): pointer.point(round(x+2*i),round(y+2*i));QTest.qWait(35)
    until(lambda:state()['width']>530,'Real corner did not resize while held')
    assert state()['savedWidth']==530,'Grip wrote settings before release'
    pointer.button(False)
    until(lambda:state()['savedWidth']>530,'Grip did not save on release')
    dialog.grab().save(str(output/'settings-edit-layout.png'))
    # Focus changes, minimization, route changes and locking release the lease.
    dialog.showMinimized();until(lambda:not state()['editing'] and not state()['opened'] and not dialog.windowHandle().isExposed(),'Minimize did not restore');QTest.qWait(250)
    # The previous real pointer serial belongs to Plasma. Restore through the
    # compositor like a taskbar click, rather than a tokenless background activation.
    r.kwin_script('const w=workspace.stackingOrder.find(w=>w.pid==='+str(os.getpid())+');w.minimized=false;workspace.activeWindow=w;reply(true);')
    until(lambda:dialog.windowHandle().isExposed(),'Compositor did not restore Settings')
    dialog.open_page('content');until(lambda:state()['editing'],'Reopen failed')
    dialog.select_route('behavior');until(lambda:not state()['editing'] and not state()['opened'],'Leaving edit pages failed')
    dialog.select_route('content');until(lambda:state()['editing'],'Return to Pages failed')
    import dbus
    locker=dbus.Interface(dbus.SessionBus().get_object('org.freedesktop.ScreenSaver','/ScreenSaver'),'org.monet.Test')
    locker.SetActive(True);until(lambda:not state()['editing'],'Lock did not exit edit mode')
    locker.SetActive(False);QTest.qWait(200);click_named('notchEditToggle');until(lambda:state()['editing'],'Unlock resume failed')
    dialog.select_route('behavior');until(lambda:not state()['editing'],'Edit mode did not end')
    command('wide')
    until(lambda:state()['opened'] and state()['route']=='music' and state()['pinned'],'Pinned fixture did not open')
    dialog.select_route('content');until(lambda:state()['editing'] and state()['route']=='sections','Edit did not replace pinned page')
    click_named('notchEditToggle')
    until(lambda:not state()['editing'] and state()['opened'] and state()['route']=='music' and state()['pinned'],'Prior pinned page was not restored')
    command('compact');until(lambda:not state()['opened'],'Pinned fixture did not close')
    click_named('notchEditToggle');until(lambda:state()['editing'],'Final edit did not start')
    dialog.close();until(lambda:not state()['editing'] and not state()['opened'],'Closing Settings failed to restore')
    (output/'client.json').write_text(json.dumps(report,indent=2))
finally:
    dialog.close();dialog.layout_view.setSource(QUrl());dialog.deleteLater();QTest.qWait(100)
    owner.deleteLater();QTest.qWait(100)
