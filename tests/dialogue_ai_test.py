import unittest, tempfile, json, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server_test import Tests as HTTPBase
from server import dialogue_ai as ai
class Fixture:
 enabled=True
 def __init__(self):self.calls=[];self.bad=False
 def generate(self,config,request):
  self.calls.append((config,request))
  return {'lines':[{'speaker':'beili' if self.bad else ('x' if request['kind']=='x' else 'beili'),'text':'검사용 연구 대사'}]}
class DialogueTests(HTTPBase):
 def setUp(self):
  super().setUp();self.fixture=Fixture();self.server.ai_provider=self.fixture
 def test_ai_auth_budget_and_csrf(self):
  p='/api/admin/dialogue-ai';g=p+'/generate';v={'kind':'x','situation':'연구실 정리','previous':''}
  self.req(p,status=401);self.req(g,v,status=401);self.login();self.req(g,v,client=self.admin,status=403,headers={'Origin':'https://bad.example'});self.assertEqual(len(self.fixture.calls),0)
  self.server.ai_provider=ai.LocalProvider('');self.req(g,v,client=self.admin,status=503);self.assertEqual(self.req(p,client=self.admin)['remaining'],20)
  self.server.ai_provider=self.fixture;self.req(g,{**v,'kind':'invalid'},client=self.admin,status=400);self.req(g,v,client=self.admin);self.assertEqual(self.req(p,client=self.admin)['remaining'],19);self.assertEqual(len(self.fixture.calls),1)
  with self.store.lock:self.store.db.execute('UPDATE dialogue_ai SET used=20');self.store.db.commit()
  self.req(g,v,client=self.admin,status=429);self.assertEqual(len(self.fixture.calls),1)
 def test_ai_private_config_history_and_publish(self):
  self.login();p='/api/admin/dialogue-ai';cfg=self.req(p,client=self.admin);cfg['config']['x']='private-character-test';r=self.req(p,{'revision':cfg['revision'],'config':cfg['config']},'PUT',self.admin);self.assertEqual(r['revision'],1);self.req(p,{'revision':0,'config':cfg['config']},'PUT',self.admin,409)
  v={'kind':'x','situation':'private-scene-test','previous':'private-context-test'};r=self.req(p+'/generate',v,client=self.admin);self.assertEqual(self.fixture.calls[0][0]['x'],'private-character-test');self.assertEqual(self.fixture.calls[0][1],v);self.assertEqual(len(self.req(p,client=self.admin)['history']),1)
  self.assertNotIn('private-',json.dumps(self.req('/api/public/site')));self.assertEqual(self.state()['draft']['dialogue'],[]);self.assertEqual(self.state()['public']['dialogue'],[])
  self.req(p+'/history/clear',{},client=self.admin);self.assertEqual(self.req(p,client=self.admin)['history'],[])
 def test_ai_malformed_response(self):
  self.login();self.fixture.bad=True;self.req('/api/admin/dialogue-ai/generate',{'kind':'x','situation':'test','previous':''},client=self.admin,status=502);self.assertEqual(self.req('/api/admin/dialogue-ai',client=self.admin)['history'],[]);self.assertFalse(self.server.ai_lock.locked())
 def test_ai_backup(self):
  from scripts.backup_site import backup,restore
  from server.app import Store
  self.login();p='/api/admin/dialogue-ai';r=self.req(p,client=self.admin);r['config']['x']='backup-private';self.req(p,{'revision':r['revision'],'config':r['config']},'PUT',self.admin);self.req(p+'/generate',{'kind':'x','situation':'test','previous':''},client=self.admin)
  with tempfile.TemporaryDirectory() as d:
   z=Path(d)/'b.zip';dest=Path(d)/'restore';backup(self.tmp.name,z);restore(z,dest);s=Store(dest);self.assertEqual(ai.read_ai(s.db)['config']['x'],'backup-private');self.assertEqual(len(ai.read_ai(s.db)['history']),1);self.assertFalse(s.db.execute('SELECT 1 FROM admin').fetchone());s.db.close()
if __name__=='__main__':
 suite=unittest.TestSuite(DialogueTests(n) for n in unittest.defaultTestLoader.getTestCaseNames(DialogueTests) if n.startswith('test_ai_'));r=unittest.TextTestRunner(verbosity=2).run(suite);sys.exit(not r.wasSuccessful())
