import base64,copy,http.cookiejar,json,sys,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server.app import Store,make_server,empty
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X9x0AAAAASUVORK5CYII=')
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(self.tmp.name);self.store.setup('test-only-passphrase');self.server=make_server(self.store,b'html',0);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.url=f'http://127.0.0.1:{self.server.server_port}';self.vis=urllib.request.build_opener();self.admin=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
 def tearDown(self):self.server.shutdown();self.server.server_close();self.store.db.close();self.tmp.cleanup()
 def req(self,path,data=None,method=None,client=None,status=200,headers=None):
  h={'Content-Type':'application/json','X-BEIX-Request':'1',**(headers or {})};req=urllib.request.Request(self.url+path,data=json.dumps(data).encode() if data is not None else None,headers=h,method=method);c=client or self.vis
  try:r=c.open(req,timeout=5)
  except urllib.error.HTTPError as e:r=e
  with r:
   self.assertEqual(r.code,status,(path,r.read() if r.code!=status else ''));b=r.read();return json.loads(b) if r.headers.get_content_type()=='application/json' else b
 def login(self):self.req('/api/login',{'password':'test-only-passphrase'},client=self.admin)
 def state(self):return self.req('/api/admin/site',client=self.admin)
 def save(self,d,status=200):return self.req('/api/admin/site',d,'PUT',self.admin,status)
 def guest(self,secret=False):return self.req('/api/guestbook',{'nickname':'test','body':'private text' if secret else '<script>literal</script>','password':'guest-test-password','secret':secret},status=201)
 def test_auth(self):
  self.req('/api/admin/site',status=401);self.req('/api/admin/site',{},'PUT',status=401);self.req('/api/login',{'password':'incorrect'},status=401);self.login();self.assertTrue(self.req('/api/session',client=self.admin)['authenticated']);self.assertFalse(self.req('/api/session')['authenticated']);self.req('/api/logout',{},client=self.admin);self.req('/api/admin/site',client=self.admin,status=401)
 def test_login_rate_limit(self):
  for i in range(8):self.req('/api/login',{'password':'incorrect-test-password'},status=401)
  self.req('/api/login',{'password':'test-only-passphrase'},status=429)
 def test_csrf(self):
  self.login();self.req('/api/admin/site',self.state(),'PUT',self.admin,403,{'Origin':'https://evil.example'});self.req('/api/admin/site',self.state(),'PUT',self.admin,403,{'X-BEIX-Request':'0'})
 def test_drafts_media_publish_and_revision(self):
  self.login();d=self.state();d['draft']['profiles']['x']['facts']=[{'label':'secret','value':'draft only'}];d['draft']['profiles']['x']['udimo']['image']='data:image/png;base64,'+base64.b64encode(PNG).decode();r=self.save(d);url=r['draft']['profiles']['x']['udimo']['image'];self.assertNotIn('draft only',json.dumps(self.req('/api/public/site')));self.req(url,status=404);self.assertEqual(self.req(url,client=self.admin),PNG);self.save(d,409);r['public']['profiles']=copy.deepcopy(r['draft']['profiles']);r=self.save(r);self.assertEqual(self.req(url),PNG);self.assertEqual(self.req(url,status=206,headers={'Range':'bytes=0-7'}),PNG[:8]);self.req(url,status=416,headers={'Range':'bytes=99999-'});self.assertIn('draft only',json.dumps(self.req('/api/public/site')));r['draft']['profiles']['x']['udimo']['image']='';r['public']['profiles']=copy.deepcopy(r['draft']['profiles']);self.save(r);self.req(url,status=404)
 def test_invalid_and_private_fields(self):
  self.login();d=self.state();d['draft']['profiles']['x']['udimo']['image']='data:image/png;base64,SGVsbG8=';self.save(d,400);d=self.state();d['public']['profiles']['x']['private_chat']='leak';self.save(d,400);d=self.state();d['public']['profiles']['x']['name']='unauthorized publish';self.save(d,400);self.assertEqual(self.state()['revision'],0)
 def test_guest_secret_owner(self):
  a=self.guest();b=self.guest(True);p=self.req('/api/guestbook');self.assertEqual(len(p['entries']),2);self.assertNotIn('private text',json.dumps(p));self.assertNotIn('hash',json.dumps(p));self.assertIn('<script>literal</script>',json.dumps(p));v={'id':b['id'],'password':'guest-test-password'};self.req('/api/guestbook/read',{**v,'password':'wrong-password'},status=403);self.assertEqual(self.req('/api/guestbook/read',v)['body'],'private text');self.req('/api/guestbook/edit',{**v,'body':'edited'});self.assertEqual(self.req('/api/guestbook/read',v)['body'],'edited');self.req('/api/guestbook/delete',v);self.req('/api/guestbook/read',v,status=404);self.assertEqual(len(self.req('/api/guestbook')['entries']),1)
 def test_moderation(self):
  self.login();self.req('/api/admin/guestbook/settings',{'approval':True},client=self.admin);a=self.guest(True);self.assertEqual(a['status'],'pending');self.assertFalse(self.req('/api/guestbook')['entries']);self.req('/api/admin/guestbook/moderate',{'id':a['id'],'status':'public','reply':'secret reply'},client=self.admin);self.assertNotIn('secret reply',json.dumps(self.req('/api/guestbook')));r=self.req('/api/admin/guestbook',client=self.admin);self.assertEqual(r['entries'][0]['reply'],'secret reply');self.req('/api/admin/guestbook/moderate',{'id':a['id'],'status':'hidden','reply':''},client=self.admin);self.assertFalse(self.req('/api/guestbook')['entries'])
 def test_persistence(self):
  self.login();d=self.state();d['draft']['profiles']['x']['name']='persistent';self.save(d);self.guest();other=Store(self.tmp.name);self.assertEqual(other.site()['draft']['profiles']['x']['name'],'persistent');self.assertEqual(other.db.execute('SELECT COUNT(*) FROM guest').fetchone()[0],1);other.db.close()
 def test_no_static_private_paths(self):
  for p in ['/prototype/index.html','/local-data/site.sqlite3','/docs/PROJECT_SPEC.md','/BEI-X_Work_Handoff.zip','/api/admin/guestbook']:self.req(p,status=401 if p.startswith('/api/admin') else 404)
 def test_backup_restore(self):
  from scripts.backup_site import backup,restore
  with tempfile.TemporaryDirectory() as root:
   self.login();d=self.state();d['draft']['profiles']['x']['name']='backed up';d['draft']['profiles']['x']['udimo']['image']='data:image/png;base64,'+base64.b64encode(PNG).decode();r=self.save(d);g=self.guest(True)
   archive=Path(root)/'backup.zip';target=Path(root)/'restored';self.assertEqual(backup(self.tmp.name,archive),2);restore(archive,target);other=Store(target)
   self.assertEqual(other.site()['draft']['profiles']['x']['name'],'backed up');self.assertEqual(other.db.execute('SELECT COUNT(*) FROM admin').fetchone()[0],0);self.assertEqual(other.db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0],0);self.assertEqual(other.guest(g['id'])['body'],'private text');self.assertEqual(other.media.joinpath(r['draft']['profiles']['x']['udimo']['image'].split('/')[-1]).read_bytes(),PNG);other.db.close()
   with self.assertRaises(ValueError):restore(archive,target)
 def test_tampered_backup(self):
  from scripts.backup_site import backup,restore
  from zipfile import ZipFile
  with tempfile.TemporaryDirectory() as root:
   archive=Path(root)/'backup.zip';bad=Path(root)/'bad.zip';target=Path(root)/'restored';backup(self.tmp.name,archive)
   with ZipFile(archive) as a,ZipFile(bad,'w') as b:
    for name in a.namelist():b.writestr(name,a.read(name)+ (b'x' if name=='site.sqlite3' else b''))
   with self.assertRaises(ValueError):restore(bad,target)
   self.assertFalse(target.exists())
if __name__=='__main__':unittest.main(verbosity=2)
