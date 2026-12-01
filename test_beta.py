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
if __name__=='__main__': unittest.main()
