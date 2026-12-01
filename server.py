import ctypes as C, json, math, time, threading, secrets, logging, os, sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
BASE=Path(__file__).resolve().parent
logging.basicConfig(handlers=[RotatingFileHandler(BASE/'widget.log',maxBytes=512000,backupCount=2,encoding='utf-8')],level=logging.INFO,format='%(asctime)s %(message)s')
PORT=8765
TOKEN=secrets.token_urlsafe(24)
IDS=list(range(8))
ROUTES=['A1','A2','A3','A4','A5','B1','B2','B3']
COMMON={'Gain':(-60,12),'Mute':(0,1),'Solo':(0,1),**{r:(0,1) for r in ROUTES}}
MIC={'Comp':(0,10),'Gate':(0,10),'Denoiser':(0,10),'Mono':(0,1)}
EQ={'EQGain1':(-12,12),'EQGain2':(-12,12),'EQGain3':(-12,12)}
ALLOWED={f'Strip[{i}].{p}':bounds for i in IDS for p,bounds in (COMMON | (MIC if i<5 else EQ)).items()}
ALLOWED.update({'Recorder.'+r:(0,1) for r in ROUTES+['mode.Loop']})
ALLOWED['Recorder.gain']=(-60,12)
COMMANDS={'Recorder.'+r for r in ['play','stop','record','rew','ff','replay']}
lock=threading.RLock()
SOUND_EXT={'.wav','.mp3','.aif','.aiff','.bwf'}
CONFIG=BASE/'sound-folders.json'
def roots():
 if CONFIG.exists():
  raw=json.loads(CONFIG.read_text(encoding='utf-8-sig'))
  if not isinstance(raw,list): raise ValueError('sound-folders.json must contain a list of folder paths')
 else: raw=[str(Path.home()/'Music')]
 return [Path(x).expanduser().resolve() for x in raw if isinstance(x,str) and Path(x).expanduser().is_absolute()]
def safe_path(root,relative):
 if type(root) is not int or not isinstance(relative,str): raise ValueError('Invalid path')
 folders=roots()
 if not 0<=root<len(folders): raise ValueError('Unknown folder')
 base=folders[root]; target=(base/relative).resolve()
 if not target.is_relative_to(base): raise ValueError('Outside allowed folder')
 return base,target
def browse(root,relative):
 base,target=safe_path(root,relative)
 if not target.is_dir(): raise ValueError('Folder not found')
 entries=[]
 for child in target.iterdir():
  try:
   resolved=child.resolve()
   if not resolved.is_relative_to(base): continue
   directory=child.is_dir()
   if directory or (child.is_file() and child.suffix.lower() in SOUND_EXT):
    entries.append({'name':child.name,'path':str(child.relative_to(base)),'dir':directory})
  except OSError: continue
 entries.sort(key=lambda e:(not e['dir'],e['name'].casefold()))
 return {'entries':entries,'parent':str(target.parent.relative_to(base)) if target!=base else None,'path':str(target.relative_to(base))}

def find_dll():
 candidates=[]
 override=os.environ.get('VM_EDGE_DLL')
 if override: candidates.append(Path(override))
 if sys.platform=='win32':
  import winreg
  for hive in (winreg.HKEY_LOCAL_MACHINE,winreg.HKEY_CURRENT_USER):
   for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
    try:
     with winreg.OpenKey(hive,r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',0,winreg.KEY_READ|view) as key:
      for i in range(winreg.QueryInfoKey(key)[0]):
       try:
        with winreg.OpenKey(key,winreg.EnumKey(key,i)) as sub:
         name=winreg.QueryValueEx(sub,'DisplayName')[0]
         if 'voicemeeter' not in name.lower(): continue
         for field in ('InstallLocation','UninstallString'):
          try:
           raw=winreg.QueryValueEx(sub,field)[0].strip()
           if not raw: continue
           if field=='UninstallString': raw=raw.split('"')[1] if raw.startswith('"') else raw[:raw.lower().find('.exe')+4]; raw=str(Path(raw).parent)
           candidates.append(Path(raw.strip('"'))/'VoicemeeterRemote64.dll')
          except (OSError,IndexError): pass
       except OSError: pass
    except OSError: pass
 for key in ('ProgramFiles(x86)','ProgramFiles','ProgramW6432'):
  if os.environ.get(key): candidates.append(Path(os.environ[key])/'VB'/'Voicemeeter'/'VoicemeeterRemote64.dll')
 for candidate in candidates:
  if candidate.is_file(): return candidate.resolve()
 raise FileNotFoundError('VoiceMeeter Remote DLL not found; install Potato or set VM_EDGE_DLL to the full DLL path')

class Mixer:
 def __init__(self):
  self.dll=C.WinDLL(str(find_dll()))
  for name,args in {'Login':[],'Logout':[],'IsParametersDirty':[],'GetVoicemeeterType':[C.POINTER(C.c_long)],'GetParameterFloat':[C.c_char_p,C.POINTER(C.c_float)],'SetParameterFloat':[C.c_char_p,C.c_float],'GetLevel':[C.c_long,C.c_long,C.POINTER(C.c_float)]}.items():
   f=getattr(self.dll,'VBVMR_'+name); f.argtypes=args; f.restype=C.c_long; setattr(self,name,f)
  self.SetParameterStringW=self.dll.VBVMR_SetParameterStringW
  self.SetParameterStringW.argtypes=[C.c_char_p,C.c_wchar_p]; self.SetParameterStringW.restype=C.c_long
  self.logged=False; self.last=0; self.cache={}; self.loaded=None; self.selection=None
 def connect(self):
  if not self.logged:
   if self.Login()<0: return False
   self.logged=True
  t=C.c_long()
  if self.GetVoicemeeterType(C.byref(t))!=0 or t.value!=3:
   self.Logout(); self.logged=False; self.cache={}; return False
  return True
 def state(self, selected=None, tape=True, meters=True):
  if not self.connect(): return {'connected':False}
  dirty=self.IsParametersDirty()
  if dirty<0: self.Logout(); self.logged=False; self.cache={}; return {'connected':False}
  now=time.monotonic()
  selection=(tuple(IDS if selected is None else selected),tape)
  if dirty or now-self.last>0.5 or selection!=self.selection:
   vals={}
   for p in ALLOWED:
    if p.startswith('Strip[') and int(p.split('[')[1].split(']')[0]) not in selection[0]: continue
    if p.startswith('Recorder.') and not tape: continue
    v=C.c_float()
    if self.GetParameterFloat(p.encode(),C.byref(v))==0 and math.isfinite(v.value): vals[p]=round(v.value,2)
   self.cache=vals; self.last=now; self.selection=selection
  levels=[]
  for i in IDS:
   if i not in selection[0] or not meters:
    levels.append([-60,-60]); continue
   offset=i*2 if i<5 else 10+(i-5)*8
   pair=[]
   for j in range(2):
    v=C.c_float(); rc=self.GetLevel(0,offset+j,C.byref(v)); pair.append(max(-60,min(12,20*math.log10(max(v.value,1e-6)))) if rc==0 and math.isfinite(v.value) else -60)
   levels.append(pair)
  return {'connected':True,'values':self.cache,'levels':levels,'loaded':self.loaded}
 def load(self,root,relative):
  _,target=safe_path(root,relative)
  if not target.is_file() or target.suffix.lower() not in SOUND_EXT: raise ValueError('Unsupported or missing sound')
  if not self.connect(): raise RuntimeError('VoiceMeeter unavailable')
  if self.SetParameterStringW(b'Recorder.load',str(target))!=0: raise RuntimeError('Recorder load rejected')
  self.loaded=target.name
  return self.loaded
 def set(self,p,v):
  if p in COMMANDS:
   if type(v) not in (int,float) or v!=1: raise ValueError('Invalid command')
   if not self.connect(): raise RuntimeError('VoiceMeeter unavailable')
   if self.SetParameterFloat(p.encode(),1)!=0: raise RuntimeError('Recorder command rejected')
   self.last=0; return
  if p not in ALLOWED or type(v) not in (int,float) or not math.isfinite(v): raise ValueError('Invalid parameter')
  lo,hi=ALLOWED[p]
  if not lo<=v<=hi: raise ValueError('Out of range')
  if not self.connect(): raise RuntimeError('VoiceMeeter unavailable')
  if self.SetParameterFloat(p.encode(),v)!=0: raise RuntimeError('Parameter rejected')
  self.last=0
mixer=None
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def valid(self): return self.headers.get('Host') in (f'127.0.0.1:{PORT}',f'localhost:{PORT}')
 def reply(self,status,data,ctype='application/json'):
  if not isinstance(data,bytes): data=json.dumps(data).encode()
  self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
 def do_GET(self):
  if not self.valid(): return self.reply(403,{})
  if self.path.split('?',1)[0]=='/': return self.reply(200,(BASE/'index.html').read_text(encoding='utf-8').replace('__TOKEN__',TOKEN).encode(),'text/html; charset=utf-8')
  if self.headers.get('X-Mixer-Token')==TOKEN:
   try:
    url=urlsplit(self.path)
    if url.path=='/api/sounds/roots': return self.reply(200,{'roots':[{'id':i,'name':r.name or str(r)} for i,r in enumerate(roots())]})
    if url.path=='/api/sounds/list':
     q=parse_qs(url.query); return self.reply(200,browse(int(q.get('root',['0'])[0]),q.get('path',[''])[0]))
   except Exception as e: return self.reply(400,{'error':str(e)})
  if urlsplit(self.path).path=='/api/state' and self.headers.get('X-Mixer-Token')==TOKEN:
   try:
    q=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
    selected=sorted(set(int(x) for x in q.get('channels',[','.join(map(str,IDS))])[0].split(',') if x))
    if any(x not in IDS for x in selected): raise ValueError('Invalid channel')
    with lock: state=mixer.state(selected,q.get('tape',['1'])[0]=='1',q.get('meters',['1'])[0]=='1')
    return self.reply(200,state)
   except Exception as e: logging.exception('State'); return self.reply(503,{'connected':False,'error':str(e)})
  return self.reply(404,{})
 def do_POST(self):
  if not self.valid() or self.headers.get('X-Mixer-Token')!=TOKEN or self.path not in ('/api/set','/api/sounds/load'): return self.reply(403,{})
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<=16384: raise ValueError('Invalid length')
   data=json.loads(self.rfile.read(n))
   if self.path=='/api/sounds/load':
    with lock: name=mixer.load(data['root'],data['path'])
    return self.reply(200,{'loaded':name})
   with lock: mixer.set(data['parameter'],data['value'])
   self.reply(200,{'ok':True})
  except Exception as e: self.reply(400,{'error':str(e)})
if __name__=='__main__':
 if '--check' in sys.argv:
  print(find_dll()); sys.exit(0)
 try:
  mixer=Mixer(); server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler); logging.info('Listening on %s',PORT); print(f'Open http://127.0.0.1:{PORT}/',flush=True) if __import__('sys').stdout is not None else None; server.serve_forever()
 except KeyboardInterrupt: pass
 except Exception: logging.exception('Startup failed'); raise
 finally:
  if mixer and mixer.logged: mixer.Logout()
