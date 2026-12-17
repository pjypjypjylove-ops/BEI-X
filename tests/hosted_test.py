"""WSGI contract tests with simulated trusted HTTPS gateway (no live hosting)."""
import base64, io, json, sys, tempfile, unittest
from pathlib import Path
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server.app import Store
from server.hosted import create_application
from scripts.backup_site import backup, restore
from server_test import PNG


class HostedTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.data = Path(self.root.name)/'data'
        s = Store(self.data)
        s.setup('test-only-passphrase')
        s.db.close()
        self.html = Path(self.root.name)/'server.html'
        self.html.write_text('<!doctype html><title>BEI-X fixture</title>')
        self.app = create_application(self.data, 'beix.example', self.html)
        self.addCleanup(lambda: self.app.close())
        self.cookie = ''

    def req(self, path, body=None, method=None, auth=False, status=200, **overrides):
        environ = {}
        setup_testing_defaults(environ)
        raw = json.dumps(body, ensure_ascii=False).encode() if body is not None else b''
        route, _, query = path.partition('?')
        environ.update({'REQUEST_METHOD': method or ('POST' if body is not None else 'GET'),
            'PATH_INFO': route, 'QUERY_STRING': query, 'HTTP_HOST': 'beix.example',
            'wsgi.url_scheme': 'https', 'REMOTE_ADDR': '192.0.2.1',
            'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)),
            'HTTP_ORIGIN': 'https://beix.example', 'HTTP_X_BEIX_REQUEST': '1',
            'wsgi.input': io.BytesIO(raw), 'HTTP_COOKIE': self.cookie if auth else ''})
        environ.update(overrides)
        captured = []
        result = validator(self.app)(environ, lambda s, h, exc_info=None: captured.append((s, dict(h))))
        try: data = b''.join(result)
        finally: result.close()
        actual, self.headers = captured[0]
        self.assertEqual(int(actual.split()[0]), status, data[:500])
        self.assertEqual(self.headers['Cache-Control'], 'no-store')
        self.assertEqual(int(self.headers['Content-Length']), len(data))
        return json.loads(data) if self.headers['Content-Type'].startswith('application/json') else data

    def login(self):
        self.req('/api/login', {'password':'test-only-passphrase'})
        cookie = self.headers['Set-Cookie']
        for flag in ('Secure','HttpOnly','SameSite=Strict','Max-Age=28800'):
            self.assertIn(flag,cookie)
        self.cookie = cookie.split(';',1)[0]

    def test_secure_gateway_contract(self):
        self.req('/', status=403, **{'wsgi.url_scheme':'http','HTTP_X_FORWARDED_PROTO':'https'})
        self.req('/', status=403, HTTP_HOST='attacker.example', HTTP_X_FORWARDED_HOST='beix.example')
        self.req('/', status=503, **{'wsgi.multiprocess':True})
        self.req('/', method='DELETE', status=405)
        self.req('/api/login',{},status=413,CONTENT_LENGTH='9999999999')
        self.req('/api/login',{},status=403,HTTP_ORIGIN='')
        self.req('/api/login',{},status=403,HTTP_ORIGIN='https://evil.example')
        self.req('/', status=200)
        self.assertIn('max-age=', self.headers['Strict-Transport-Security'])

    def test_admin_import_and_publish(self):
        self.req('/api/admin/site',status=401)
        self.login()
        self.req('/api/admin/site',auth=True)
        self.req('/api/admin/dialogue-ai/generate',{'kind':'pair','situation':'연구실','previous':''},auth=True,status=503)
        p={'kind':'beili','text':json.dumps({'lines':[{'speaker':'beili','text':'기록부터 정리할게.'}]})}
        self.req('/api/admin/dialogue-ai/import',p,status=401)
        self.req('/api/admin/dialogue-ai/import',p,auth=True, status=403, HTTP_ORIGIN='')
        before=self.req('/api/admin/dialogue-ai',auth=True)
        self.assertFalse(before['enabled'])
        request={'kind':'beili','situation':'연구 기록 정리','previous':''}
        self.req('/api/admin/dialogue-ai/prompt',request,status=401)
        self.req('/api/admin/dialogue-ai/prompt',request,auth=True,status=403,HTTP_ORIGIN='')
        prompt=self.req('/api/admin/dialogue-ai/prompt',request,auth=True)['prompt']
        self.assertIn('연구 기록 정리',prompt)
        self.assertIn('platonic',prompt)
        self.assertIn('JSON',prompt)
        self.assertEqual(self.req('/api/admin/dialogue-ai',auth=True),before)
        self.assertEqual(self.req('/api/admin/dialogue-ai/import',p,auth=True)['lines'][0]['speaker'],'beili')
        self.assertEqual(self.req('/api/admin/dialogue-ai',auth=True),before)
        self.req('/api/logout',{},auth=True)
        self.assertIn('Secure',self.headers['Set-Cookie'])
        self.req('/api/admin/site',auth=True,status=401)

    def test_private_media_persistence_and_publication(self):
        self.login()
        state=self.req('/api/admin/site',auth=True)
        state['draft']['profiles']['x']['udimo']['image']='data:image/png;base64,'+base64.b64encode(PNG).decode()
        state['draft']['profiles']['x']['name']='private draft'
        saved=self.req('/api/admin/site',state,method='PUT',auth=True)
        media=saved['draft']['profiles']['x']['udimo']['image']
        self.req(media,status=404)
        self.assertEqual(self.req(media,auth=True),PNG)
        self.assertNotIn('private draft',json.dumps(self.req('/api/public/site')))
        # Restarts preserve sessions, edits and media on the persistent volume.
        self.app.close()
        self.app=create_application(self.data,'beix.example',self.html)
        self.assertEqual(self.req('/api/admin/site',auth=True),saved)
        saved['public']['profiles']=saved['draft']['profiles']
        self.req('/api/admin/site',saved,method='PUT',auth=True)
        self.assertEqual(self.req(media),PNG)
        self.assertEqual(self.req(media,status=206,HTTP_RANGE='bytes=0-7'),PNG[:8])
        for path in ['/local-data/site.sqlite3','/prototype/index.html','/docs/PROJECT_SPEC.md','/rate.sqlite3']:
            self.req(path,status=404)

    def test_rate_limit_survives_restart(self):
        for j in range(8):
            self.req('/api/login',{'password':'not-the-correct-password'},status=401)
        self.app.close()
        self.app=create_application(self.data,'beix.example',self.html)
        self.req('/api/login',{'password':'test-only-passphrase'},status=429,
                 HTTP_X_FORWARDED_FOR='1.2.3.4')

    def test_single_process_and_configuration(self):
        with self.assertRaises(RuntimeError):
            create_application(self.data,'beix.example',self.html)
        for host in ('','https://beix.example','beix.example:443','*','localhost'):
            with self.assertRaises(ValueError):
                create_application(self.data,host,self.html)
        with self.assertRaises(ValueError):
            create_application('relative','beix.example',self.html)
        with self.assertRaises(ValueError):
            create_application(Path(self.root.name)/'missing','beix.example',self.html)

    def test_backup_migration_requires_fresh_admin(self):
        self.login()
        state=self.req('/api/admin/site',auth=True)
        state['draft']['profiles']['x']['name']='migration test'
        self.req('/api/admin/site',state,method='PUT',auth=True)
        self.app.close()
        archive=Path(self.root.name)/'site.backup.zip'
        backup(self.data,archive)
        dest=Path(self.root.name)/'restored'
        restore(archive,dest)
        with self.assertRaises(RuntimeError):
            create_application(dest,'beix.example',self.html)
        s=Store(dest)
        s.setup('new-test-passphrase')
        s.db.close()
        self.app=create_application(dest,'beix.example',self.html)
        self.req('/api/admin/site',auth=True,status=401)
        self.req('/api/login',{'password':'new-test-passphrase'})
        self.cookie=self.headers['Set-Cookie'].split(';',1)[0]
        self.assertEqual(self.req('/api/admin/site',auth=True)['draft']['profiles']['x']['name'],'migration test')


if __name__ == '__main__':
    unittest.main(verbosity=2)
