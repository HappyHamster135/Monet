"""Exercise native blank-area window moves in a disposable KWin desktop."""
import argparse,os,sys,time,shutil,shlex,subprocess,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests/fixtures')]
from tools.test import private_session,stop
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--binary',type=Path,default=Path('/usr/bin/plasma-systemmonitor'))
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
args=parser.parse_args()
OUT=args.output.resolve();OUT.mkdir(parents=True,exist_ok=True)
BIN=str(args.binary.resolve())
def worker():
 from PySide6.QtCore import QCoreApplication
 from tests.test_resume import r
 from wayland_pointer import Pointer
 app=QCoreApplication([])
 def pump(t=.25):
  end=time.monotonic()+t
  while time.monotonic()<end:app.processEvents();time.sleep(.005)
 children=[]
 def start(cmd,name):
  f=(OUT/name).open('w');p=subprocess.Popen(cmd,stdout=f,stderr=f,start_new_session=True);children.append(p);return p
 try:
  start(['/usr/libexec/at-spi-bus-launcher','--launch-immediately'],'a11y.log');subprocess.run(['gdbus','wait','--session','--timeout=8','org.a11y.Bus'],check=True);start(['/usr/libexec/at-spi2-registryd'],'registry.log');proc=start([BIN],'app.log')
  import pyatspi
  def geometry():return r.kwin_script(f'const w=windows().find(w=>w.pid==={proc.pid});reply(w?{{x:w.frameGeometry.x,y:w.frameGeometry.y,width:w.frameGeometry.width,height:w.frameGeometry.height}}:null)')
  for i in range(10):
   pump(.2)
   if geometry():break
  assert geometry(),'Task Manager window missing'
  r.kwin_script(f'const w=windows().find(w=>w.pid==={proc.pid});w.frameGeometry={{x:150,y:90,width:900,height:620}};workspace.activeWindow=w;reply(true)');pump(1)
  pointer=Pointer(Path(os.environ['XDG_RUNTIME_DIR'])/os.environ['WAYLAND_DISPLAY'],4)
  def nodes(n,depth=0):
   yield n
   if depth<16 and n.getRoleName() not in ('table','tree table','table row'):
    for child in n:
     if child is not None:yield from nodes(child,depth+1)
  root=pyatspi.Registry.getDesktop(0)
  def named(name):return next((n for n in nodes(root) if n.name==name and n.getState().contains(pyatspi.STATE_SHOWING)),None)
  def click(name):
   n=named(name);assert n,name
   b=n.queryComponent().getExtents(pyatspi.DESKTOP_COORDS);pointer.point(b.x+b.width/2,b.y+b.height/2);pointer.click();pump(.5)
  click('Applications');pump(1)
  records=[]
  for title,x,y in [('sidebar',100,430),('page heading',550,55),('table content',600,450),('bottom margin',500,600)]:
   before=geometry();pointer.point(before['x']+x,before['y']+y);pump(.1);pointer.button(True);pump(.1)
   pointer.point(before['x']+x+20,before['y']+y+15);pump(.1);pointer.point(before['x']+x+90,before['y']+y+50);pump(.2);pointer.button(False);pump(.2)
   after=geometry();records.append(dict(area=title,before=before,after=after,moved=abs(before['x']-after['x'])>20));print(records[-1],flush=True)
  (OUT/'drag-result.json').write_text(json.dumps(records,indent=2))
  assert all(x['moved'] for x in records if x['area'] != 'table content'),records
  assert not next(x for x in records if x['area']=='table content')['moved']
  Path.home().joinpath('passed').touch()

 finally:
  for p in reversed(children):stop(p)
def run():
 with private_session() as env:
  home=Path(env['HOME']);env.pop('QT_QUICK_BACKEND',None);env['QSG_RHI_BACKEND']='opengl';env.pop('AT_SPI_BUS_ADDRESS',None);env.pop('QT_QPA_PLATFORMTHEME',None);env.update(WAYLAND_DISPLAY='task-drag-test',QT_QPA_PLATFORM='wayland',XDG_CURRENT_DESKTOP='KDE',XDG_SESSION_TYPE='wayland',LIBGL_ALWAYS_SOFTWARE='1',LP_NUM_THREADS='1',QT_LINUX_ACCESSIBILITY_ALWAYS_ON='1',QT_LOGGING_RULES='*.debug=false;*.warning=true;*.critical=true',QT_FORCE_STDERR_LOGGING='1',LANG='C.UTF-8',LANGUAGE='en')
  env['QT_QUICK_CONTROLS_STYLE']='org.kde.desktop';
  Path(env['XDG_CONFIG_HOME'],'kwinrc').write_text('[MouseBindings]\nCommandWindow1=Activate, raise and pass click\n')
  runner=home/'kwin_wayland';shutil.copyfile(shutil.which('kwin_wayland'),runner);runner.chmod(0o700)
  session=home/'session.sh';session.write_text('#!/bin/sh\nexec '+shlex.join([sys.executable,__file__,'--worker','--binary',BIN,'--output',str(OUT)])+'\n');session.chmod(0o700)
  with (OUT/'kwin.log').open('w') as f:server=subprocess.Popen([runner,'--virtual','--width','1400','--height','1000','--xwayland','--no-lockscreen','--no-kactivities','--socket',env['WAYLAND_DISPLAY'],'--exit-with-session',session],env=env,stdout=f,stderr=f,start_new_session=True)
  try:
   server.wait(timeout=110);assert (home/'passed').exists(),(OUT/'kwin.log').read_text()[-6000:]
  finally:stop(server)
if __name__=='__main__':worker() if args.worker else run()
