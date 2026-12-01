"""Offline server tests. Run python -m unittest test_beta (no VoiceMeeter required)."""
import unittest, tempfile, ctypes, threading, urllib.request, urllib.error, json
from pathlib import Path
from unittest.mock import patch
import server as s
class FakeMixer(s.Mixer):
 def __init__(self):
  self.logged=True; self.last=0; self.cache={}; self.selection=None; self.loaded=None; self.reads=[]; self.level_reads=[]; self.writes=[]
 def connect(self): return True
 def IsParametersDirty(self): return 0
 def GetParameterFloat(self,p,out): self.reads.append(p.decode()); out._obj.value=0; return 0
 def GetLevel(self,t,i,out): self.level_reads.append(i); out._obj.value=.1; return 0
 def SetParameterFloat(self,p,v): self.writes.append((p.decode(),v)); return 0
 def SetParameterStringW(self,p,v): self.writes.append((p.decode(),v)); return 0
class Tests(unittest.TestCase):
 def test_selection(self):
  m=FakeMixer(); d=m.state([0,5],False,True); self.assertEqual(len(m.level_reads),4); self.assertTrue(all(x.startswith(('Strip[0]','Strip[5]')) for x in d['values'])); self.assertEqual(d['levels'][1],[-60,-60]); m.reads.clear(); m.level_reads.clear(); d=m.state([],True,False); self.assertTrue(all(x.startswith('Recorder.') for x in d['values'])); self.assertFalse(m.level_reads)
 def test_commands(self):
  m=FakeMixer()
  for p in s.COMMANDS: m.set(p,1)
  self.assertEqual(set(m.writes),{(p,1) for p in s.COMMANDS})
  for p,v in [('Recorder.pause',1),('Recorder.record',0),('Strip[0].Gain',99),('Strip[0].Gain',float('nan')),('Strip[9].Gain',0)]:
   with self.assertRaises(ValueError): m.set(p,v)
 def test_sound_paths(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)/'Music'; root.mkdir(); (root/'sound.wav').touch(); (root/'ignore.txt').touch(); (Path(d)/'outside.wav').touch()
   with patch.object(s,'roots',return_value=[root]):
    self.assertEqual([x['name'] for x in s.browse(0,'')['entries']],['sound.wav']); self.assertEqual(FakeMixer().load(0,'sound.wav'),'sound.wav')
    with self.assertRaises(ValueError): s.safe_path(0,'../outside.wav')
    with self.assertRaises(ValueError): FakeMixer().load(0,'ignore.txt')
 def test_http(self):
  with patch.object(s,'PORT',0),patch.object(s,'mixer',FakeMixer()):
   with s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler) as http:
    s.PORT=http.server_port; t=threading.Thread(target=http.serve_forever,daemon=True); t.start(); base=f'http://127.0.0.1:{s.PORT}'
    try:
     self.assertIn(b'<!doctype html>',urllib.request.urlopen(base+'/?test=1').read().lower())
     with self.assertRaises(urllib.error.HTTPError): urllib.request.urlopen(base+'/api/state')
     r=urllib.request.Request(base+'/api/state?channels=0,5&tape=0&meters=0',headers={'X-Mixer-Token':s.TOKEN}); d=json.load(urllib.request.urlopen(r)); self.assertTrue(d['connected']); self.assertFalse(any(k.startswith('Recorder') for k in d['values']))
    finally: http.shutdown(); t.join()
class FakeClock:
 def __init__(self): self.t=0.0
 def __call__(self): return self.t

class CacheTests(unittest.TestCase):
 def test_ttl_hit_and_expiry(self):
  clock=FakeClock(); c=s.TTLCache(1.0,clock); calls=[]
  produce=lambda:calls.append(1) or len(calls)
  self.assertEqual(c.get('k',produce),1); self.assertEqual(c.get('k',produce),1)
  clock.t=0.99; self.assertEqual(c.get('k',produce),1)
  clock.t=1.0; self.assertEqual(c.get('k',produce),2)
  self.assertEqual(c.get('other',produce),3)
 def test_clear(self):
  c=s.TTLCache(60); n=iter(range(10))
  first=c.get('k',lambda:next(n)); c.clear(); self.assertNotEqual(c.get('k',lambda:next(n)),first)
 def test_errors_not_cached(self):
  c=s.TTLCache(60)
  def boom(): raise RuntimeError('x')
  with self.assertRaises(RuntimeError): c.get('k',boom)
  self.assertEqual(c.get('k',lambda:'ok'),'ok')
 def test_bounded(self):
  clock=FakeClock(); c=s.TTLCache(1.0,clock,max_entries=4)
  for i in range(20): c.get(i,lambda:i)
  self.assertLessEqual(len(c.entries),4)
  clock.t=5; c.get('new',lambda:0); self.assertEqual(list(c.entries),['new'])
 def test_page_cached_until_file_changes(self):
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'index.html'; f.write_text('<p>__TOKEN__</p>',encoding='utf-8'); page=s.Page(f)
   with patch.object(Path,'read_text',autospec=True,side_effect=Path.read_text) as reads:
    body,etag=page.get(); self.assertEqual(body,('<p>'+s.TOKEN+'</p>').encode())
    self.assertEqual(page.get(),(body,etag)); self.assertEqual(reads.call_count,1)
    f.write_text('<p>changed __TOKEN__</p>',encoding='utf-8')
    body2,etag2=page.get(); self.assertIn(b'changed',body2); self.assertNotEqual(etag,etag2); self.assertEqual(reads.call_count,2)
 def test_roots_cached_until_config_changes(self):
  with tempfile.TemporaryDirectory() as d:
   cfg=Path(d)/'sound-folders.json'; a=str(Path(d)/'a'); b=str(Path(d)/'bb')
   with patch.object(s,'CONFIG',cfg),patch.object(s.json,'loads',wraps=json.loads) as loads:
    self.assertEqual(s.roots(),[Path.home().joinpath('Music').resolve()])
    cfg.write_text(json.dumps([a]),encoding='utf-8')
    self.assertEqual(s.roots(),[Path(a).resolve()]); self.assertEqual(s.roots(),[Path(a).resolve()]); self.assertEqual(loads.call_count,1)
    cfg.write_text(json.dumps([a,b]),encoding='utf-8')
    self.assertEqual(s.roots(),[Path(a).resolve(),Path(b).resolve()]); self.assertEqual(loads.call_count,2)
    s.roots().clear(); self.assertEqual(len(s.roots()),2)
    cfg.write_text('{"not":"a list"}',encoding='utf-8')
    for _ in range(2):
     with self.assertRaises(ValueError): s.roots()

class HttpCacheTests(unittest.TestCase):
 def setUp(self):
  self.mixer=FakeMixer(); self.state=patch.object(self.mixer,'state',wraps=self.mixer.state)
  patches=[patch.object(s,'mixer',self.mixer),patch.object(s,'STATE_CACHE',s.TTLCache(60)),self.state]
  for x in patches: x.start(); self.addCleanup(x.stop)
  self.calls=self.mixer.state
  self.http=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler); port=patch.object(s,'PORT',self.http.server_port); port.start(); self.addCleanup(port.stop)
  t=threading.Thread(target=self.http.serve_forever,kwargs={'poll_interval':0.05},daemon=True); t.start()
  self.addCleanup(lambda:(self.http.shutdown(),self.http.server_close(),t.join()))
  self.base=f'http://127.0.0.1:{self.http.server_port}'
 def get(self,path,headers=None):
  try: r=urllib.request.urlopen(urllib.request.Request(self.base+path,headers=headers or {}))
  except urllib.error.HTTPError as e: self.addCleanup(e.close); raise
  self.addCleanup(r.close); return r
 def api(self,path): return json.load(self.get(path,{'X-Mixer-Token':s.TOKEN}))
 def post(self,body):
  try: return self._post(body)
  except urllib.error.HTTPError as e: self.addCleanup(e.close); raise
 def _post(self,body): return json.load(urllib.request.urlopen(urllib.request.Request(self.base+'/api/set',data=json.dumps(body).encode(),headers={'X-Mixer-Token':s.TOKEN,'Content-Type':'application/json'})))
 def test_state_shared_between_identical_requests(self):
  a=self.api('/api/state?channels=0,5&tape=0'); b=self.api('/api/state?channels=0,5&tape=0')
  self.assertEqual(a,b); self.assertEqual(self.calls.call_count,1)
 def test_state_keyed_by_query(self):
  self.api('/api/state?channels=0'); self.api('/api/state?channels=1'); self.api('/api/state?channels=0&meters=0')
  self.assertEqual(self.calls.call_count,3)
  self.api('/api/state?channels=0,0'); self.assertEqual(self.calls.call_count,3)
 def test_write_invalidates_state(self):
  self.api('/api/state?channels=0'); self.assertTrue(self.post({'parameter':'Strip[0].Gain','value':0})['ok'])
  self.api('/api/state?channels=0'); self.assertEqual(self.calls.call_count,2)
 def test_rejected_write_keeps_cache(self):
  self.api('/api/state?channels=0')
  with self.assertRaises(urllib.error.HTTPError): self.post({'parameter':'Strip[0].Gain','value':99})
  self.api('/api/state?channels=0'); self.assertEqual(self.calls.call_count,1)
 def test_state_requires_token_even_when_cached(self):
  self.api('/api/state?channels=0')
  with self.assertRaises(urllib.error.HTTPError) as e: self.get('/api/state?channels=0')
  self.assertEqual(e.exception.code,404)
 def test_state_not_browser_cacheable(self):
  self.assertEqual(self.get('/api/state',{'X-Mixer-Token':s.TOKEN}).headers['Cache-Control'],'no-store')
 def test_index_etag_and_304(self):
  r=self.get('/'); etag=r.headers['ETag']; self.assertTrue(etag); self.assertIn(s.TOKEN.encode(),r.read())
  self.assertEqual(r.headers['Cache-Control'],'private, no-cache')
  with self.assertRaises(urllib.error.HTTPError) as e: self.get('/',{'If-None-Match':etag})
  self.assertEqual(e.exception.code,304); self.assertEqual(e.exception.headers['ETag'],etag)
  self.assertEqual(self.get('/',{'If-None-Match':'"stale"'}).status,200)

if __name__=='__main__': unittest.main()
