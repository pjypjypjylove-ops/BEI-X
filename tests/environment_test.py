import copy,json,sys,tempfile,threading,unittest,urllib.request,urllib.error,http.cookiejar
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server.app import Store,make_server
from server.environment import WeatherCache,weather_type,DEFAULT
from scripts.backup_site import backup,restore
class WeatherTests(unittest.TestCase):
 def test_codes(self):
  for code,typ in [(0,'clear'),(1,'cloud'),(3,'cloud'),(45,'fog'),(48,'fog'),(51,'rain'),(66,'rain'),(71,'snow'),(77,'snow'),(85,'snow'),(95,'rain')]:self.assertEqual(weather_type(code),typ)
  for bad in [True,4,100,'0',None]:
   with self.assertRaises(ValueError):weather_type(bad)
 def test_cache_failure_and_recovery(self):
  now=[1000];calls=[];fail=[False]
  def fetch(city):
   calls.append(city)
   if fail[0]:raise OSError('offline')
   return 'snow'
  c=WeatherCache(fetch,lambda:now[0]);city=DEFAULT['city'];self.assertEqual(c.get(city)['status'],'live');self.assertEqual(c.get(city)['status'],'cached');self.assertEqual(len(calls),1)
  now[0]+=1801;fail[0]=True;self.assertEqual(c.get(city)['status'],'stale');self.assertEqual(c.get(city)['weather'],'snow');self.assertEqual(len(calls),2)
  now[0]+=86401;self.assertEqual(c.get(city)['status'],'fallback');self.assertEqual(c.get(city)['weather'],'cloud');self.assertEqual(len(calls),3)
  now[0]+=601;fail[0]=False;self.assertEqual(c.get(city)['status'],'live');self.assertEqual(len(calls),4)
  with self.assertRaises(ValueError):c.get('0,0')
 def test_concurrent_cache(self):
  active=threading.Event();release=threading.Event();calls=[]
  def fetch(city):calls.append(city);active.set();release.wait(2);return 'rain'
  c=WeatherCache(fetch);t=threading.Thread(target=lambda:c.get(DEFAULT['city']));t.start();self.assertTrue(active.wait(1));self.assertEqual(c.get(DEFAULT['city'])['status'],'fallback');release.set();t.join();self.assertEqual(c.get(DEFAULT['city'])['status'],'cached');self.assertEqual(len(calls),1)
 def test_api_and_persistence(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'data');s.setup('test-only-passphrase');srv=make_server(s,b'html',0);calls=[];srv.weather=WeatherCache(lambda city:calls.append(city) or 'rain');threading.Thread(target=srv.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{srv.server_port}';client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()));visitor=urllib.request.build_opener()
   def req(path,method='GET',data=None,admin=False,expected=200):
    request=urllib.request.Request(url+path,method=method,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json','X-BEIX-Request':'1'});
    try:r=(client if admin else visitor).open(request,timeout=5)
    except urllib.error.HTTPError as e:r=e
    with r:self.assertEqual(r.status,expected);return json.loads(r.read())
   try:
    self.assertEqual(req('/api/public/environment'),DEFAULT);v={'city':'35.87,128.60','time':'auto','weather':'auto'};req('/api/admin/environment','PUT',v,expected=401);req('/api/login','POST',{'password':'test-only-passphrase'},admin=True);self.assertEqual(req('/api/admin/environment','PUT',v,True),v);self.assertEqual(req('/api/public/environment'),v);req('/api/admin/environment','PUT',{**v,'city':'0,0'},True,400);req('/api/admin/environment','PUT',{**v,'private':'secret'},True,400);req('/api/weather?city=0,0',expected=400);r=req('/api/weather?city=35.87,128.60');self.assertEqual(r['status'],'live');self.assertEqual(req('/api/weather?city=35.87,128.60')['status'],'cached');self.assertEqual(len(calls),1);other=Store(Path(d)/'data');self.assertEqual(other.environment(),v);other.db.close()
   finally:srv.shutdown();srv.server_close();s.db.close()
   backup(Path(d)/'data',Path(d)/'backup.zip');restore(Path(d)/'backup.zip',Path(d)/'restored');other=Store(Path(d)/'restored');self.assertEqual(other.environment(),v);other.db.close()
 def test_old_database_migration(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(Path(d)/'legacy');s.db.execute('DROP TABLE environment');s.db.commit();s.db.close();backup(Path(d)/'legacy',Path(d)/'legacy.zip');restore(Path(d)/'legacy.zip',Path(d)/'restored');s=Store(Path(d)/'restored');self.assertEqual(s.environment(),DEFAULT);s.db.close()
if __name__=='__main__':unittest.main(verbosity=2)
