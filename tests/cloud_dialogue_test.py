"""Offline Cloudflare protocol and actual local HTTP import tests; no cloud account."""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import cloud_dialogue as cloud, dialogue_ai as ai
from server_test import Tests as HTTPBase

REQ={'kind':'pair','situation':'연구실의 오전','previous':''}
LINES=[{'speaker':'beili','text':'연구 기록을 정리하자.'},{'speaker':'x','text':'계산부터 확인할게.'}]
def completion(lines=LINES,finish='stop'):
    return json.dumps({'choices':[{'finish_reason':finish,'message':{'content':json.dumps({'lines':lines})}}]}).encode()

class ProtocolTests(unittest.TestCase):
    def test_disabled_by_default(self):
        p=cloud.CloudProvider();self.assertFalse(p.enabled)
        with self.assertRaises(RuntimeError):p.generate(ai.default_config(),REQ)
    def test_payload_and_single_call(self):
        calls=[];p=cloud.CloudProvider(lambda data:(calls.append(data),completion())[1]);self.assertEqual(p.generate(ai.default_config(),REQ),{'lines':LINES});self.assertEqual(len(calls),1)
        data=calls[0];self.assertEqual(data['model'],cloud.MODEL);self.assertFalse(data['stream']);self.assertEqual(data['max_tokens'],700);self.assertNotIn('tools',data);self.assertIn('platonic',data['messages'][0]['content'])
    def test_rejects_oversize_before_call(self):
        p=cloud.CloudProvider(lambda _:self.fail('network transport called'));c={k:'한'*3000 for k in ai.CONFIG_KEYS}
        with self.assertRaises(ValueError):p.generate(c,REQ)
    def test_malformed_completion(self):
        for data in [b'null',b'[]',b'{}',b'x'*131073,completion(finish='length'),completion([{'speaker':'admin','text':'bad'}]),b'{"choices":[{"finish_reason":"stop","message":{"tool_calls":[{}],"content":"{}"}}]}']:
            with self.subTest(data=data[:80]),self.assertRaises(ValueError):cloud.parse_completion(data,'pair')
    def test_wrong_speaker(self):
        with self.assertRaises(ValueError):cloud.parse_completion(completion(),'x')

class ImportTests(HTTPBase):
    def test_import_auth_csrf_and_no_side_effects(self):
        path='/api/admin/dialogue-ai/import';payload={'kind':'pair','text':json.dumps({'lines':LINES},ensure_ascii=False)}
        self.req(path,payload,status=401);self.login();self.req(path,payload,client=self.admin,status=403,headers={'Origin':'https://evil.example'});before=self.req('/api/admin/dialogue-ai',client=self.admin)
        self.assertEqual(self.req(path,payload,client=self.admin),{'lines':LINES});after=self.req('/api/admin/dialogue-ai',client=self.admin);self.assertEqual(before,after);self.assertEqual(self.state()['draft']['dialogue'],[]);self.assertEqual(self.req('/api/public/site')['public']['dialogue'],[])
    def test_import_invalid(self):
        self.login();path='/api/admin/dialogue-ai/import'
        for payload in [{'kind':'x','text':json.dumps({'lines':LINES})},{'kind':'pair','text':'invalid'},{'kind':'pair','text':'x'*16001},{'kind':'pair','text':'{"lines":[],"private":"bad"}'}]:self.req(path,payload,client=self.admin,status=400)
    def test_cloud_fixture_existing_admin_gate(self):
        calls=[];self.server.ai_provider=cloud.CloudProvider(lambda data:(calls.append(data),completion())[1]);path='/api/admin/dialogue-ai/generate';self.req(path,REQ,status=401);self.assertEqual(calls,[]);self.login();self.assertEqual(self.req(path,REQ,client=self.admin)['lines'],LINES);self.assertEqual(len(calls),1);self.assertEqual(self.req('/api/admin/dialogue-ai',client=self.admin)['remaining'],19);self.assertEqual(self.req('/api/public/site')['public']['dialogue'],[])

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(ProtocolTests)
    suite.addTests(ImportTests(n) for n in ('test_import_auth_csrf_and_no_side_effects','test_import_invalid','test_cloud_fixture_existing_admin_gate'))
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
