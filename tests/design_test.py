import base64,copy,json,struct,zlib,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server.design import default_design, png_size
from server_test import Tests

def png(w=24,h=24):
 def chunk(k,b):return struct.pack('>I',len(b))+k+b+struct.pack('>I',zlib.crc32(k+b)&0xffffffff)
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+bytes([120,70,150,255])*w)*h))+chunk(b'IEND',b'')

class DesignTests(Tests):
 def test_design(self):
  self.req('/api/admin/design',status=401);self.req('/api/admin/design',{},'PUT',status=401);self.assertEqual(self.req('/api/public/design')['public'],default_design());self.login();old=self.req('/api/admin/design',client=self.admin);d=copy.deepcopy(old['draft']);d['font']='serif';d['colors']['titlebar']='#523467';d['assets']['icon_profile']='data:image/png;base64,'+base64.b64encode(png()).decode();payload={'revision':old['revision'],'draft':d,'publish':False};r=self.req('/api/admin/design',payload,'PUT',self.admin);url=r['draft']['assets']['icon_profile'];self.assertEqual(self.req('/api/public/design')['public'],default_design());self.req(url,status=404);self.assertEqual(self.req(url,client=self.admin),png());self.req('/api/admin/design',payload,'PUT',self.admin,409);r=self.req('/api/admin/design',{'revision':r['revision'],'draft':r['draft'],'publish':True},'PUT',self.admin);self.assertEqual(self.req(url),png());self.assertEqual(self.req('/api/public/design')['public']['font'],'serif');other=self.store.__class__(self.tmp.name);self.assertEqual(other.db.execute('SELECT revision FROM design').fetchone()[0],2);other.db.close();r=self.req('/api/admin/design',{'revision':r['revision'],'draft':default_design(),'publish':True},'PUT',self.admin);self.req(url,status=404);self.assertEqual(r['public'],default_design())
 def test_design_validation(self):
  self.login();p={'revision':0,'draft':default_design(),'publish':False}
  for k,v in [('keyboard','data:image/png;base64,'+base64.b64encode(png()).decode()),('icon_profile','data:image/png;base64,'+base64.b64encode(png(23,24)).decode()),('icon_profile','data:image/png;base64,'+base64.b64encode(png()[:-2]).decode()),('icon_profile','https://example.com/a.png')]:
   d=copy.deepcopy(p);d['draft']['assets'][k]=v;self.req('/api/admin/design',d,'PUT',self.admin,400)
  d=copy.deepcopy(p);d['draft']['colors']['window']='url(evil)';self.req('/api/admin/design',d,'PUT',self.admin,400);d=copy.deepcopy(p);d['draft']['font']='url(evil)';self.req('/api/admin/design',d,'PUT',self.admin,400);self.assertEqual(self.req('/api/admin/design',client=self.admin)['revision'],0)
 def test_design_backup(self):
  from scripts.backup_site import backup,restore
  self.login();d=default_design();d['assets']['icon_room']='data:image/png;base64,'+base64.b64encode(png()).decode();r=self.req('/api/admin/design',{'revision':0,'draft':d,'publish':True},'PUT',self.admin)
  with tempfile.TemporaryDirectory() as t:
   z=Path(t)/'b.zip';target=Path(t)/'restored';backup(self.tmp.name,z);restore(z,target);other=self.store.__class__(target);from server.design import read_design;self.assertEqual(read_design(other.db),r);self.assertEqual((other.media/r['public']['assets']['icon_room'].split('/')[-1]).read_bytes(),png());other.db.close()
 def test_png(self):
  self.assertEqual(png_size(png()),(24,24));self.assertRaises(ValueError,png_size,png()+b'x');self.assertRaises(ValueError,png_size,png(825,1))
if __name__=='__main__':
 suite=unittest.TestSuite(DesignTests(n) for n in ('test_design','test_design_validation','test_design_backup','test_png'))
 sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
