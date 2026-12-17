"""Actual browser UI against real local HTTP API, optional transport bridge for blocked navigation.
BEIX_BRIDGE=1 is NOT a browser-cookie/origin/network verification. API tests cover actual cookies.
"""
import base64, http.cookiejar, json, os, sys, tempfile, threading, urllib.error, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from server.app import Store,make_server
HTML=(ROOT/'dist/server.html').read_text();out=Path(os.environ.get('BEIX_TEST_OUTPUT',ROOT/'test-results'));out.mkdir(parents=True,exist_ok=True)
bridge=os.environ.get('BEIX_BRIDGE')=='1';results=[]
def check(label,fn):
 fn();results.append({'test':label,'status':'PASS'});print('PASS',label,flush=True)
with tempfile.TemporaryDirectory() as d,sync_playwright() as p:
 store=Store(d);store.setup('test-only-passphrase');srv=make_server(store,HTML.encode(),0);threading.Thread(target=srv.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{srv.server_port}'
 browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
 def makepage(width):
  ctx=browser.new_context(viewport={'width':width,'height':850},reduced_motion='reduce');page=ctx.new_page();page.set_default_timeout(8000);errs=[];page.on('pageerror',lambda e:errs.append(str(e)));page.on('dialog',lambda d:d.accept());client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
  if bridge:
   def request(path,method,body):
    req=urllib.request.Request(url+path,data=body.encode() if body else None,method=method,headers={'Content-Type':'application/json','X-BEIX-Request':'1'});r=None
    try:r=client.open(req,timeout=5)
    except urllib.error.HTTPError as e:r=e
    with r:return {'status':r.code,'body':r.read().decode('utf8')}
   page.expose_function('__real_http',request);page.evaluate('''()=>{const local=new Map(),session=new Map(),storage=m=>({getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)});Object.defineProperty(window,'localStorage',{value:storage(local)});Object.defineProperty(window,'sessionStorage',{value:storage(session)});window.fetch=async (path,opts={})=>{if(!String(path).startsWith('/api/'))throw Error('External network disabled');const r=await window.__real_http(path,opts.method||'GET',opts.body||'');return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>JSON.parse(r.body)}}}''');page.set_content(HTML,wait_until='load')
  else:page.goto(url)
  page.get_by_role('button',name='CONNECT',exact=True).click();expect(page.locator('.beix-entrance')).to_have_count(0);page.get_by_role('button',name='Settings',exact=True).first.click();expect(page.get_by_role('button',name='관리자 로그인')).to_be_visible();return ctx,page,errs
 def op(page,name):page.evaluate('(name)=>openApp(name)',name);expect(page.locator('.screen .app')).to_have_count(1)
 def press(page,name):page.get_by_role('button',name=name,exact=True).click()
 ctx,a,errs=makepage(1280);vctx,v,verrs=makepage(390)
 op(v,'Dialogue Studio');check('visitor cannot see AI panel',lambda:expect(v.locator('[data-dialogue-ai]')).to_have_count(0))
 a.get_by_label('관리자 비밀번호').fill('test-only-passphrase');press(a,'관리자 로그인');expect(a.get_by_role('button',name='관리자 로그아웃')).to_be_visible();press(a,'Dialogue Studio');ed=a.locator('[data-dialogue-ai]');expect(ed.get_by_role('button',name='AI 대화 생성')).to_be_visible()
 check('provider disabled by default',lambda:expect(ed.get_by_role('button',name='AI 대화 생성')).to_be_disabled())
 class Provider:
  enabled=True
  def generate(self,config,request):return {'lines':[{'speaker':'beili','text':'검사용 연구 기록을 정리하자.'},{'speaker':'x','text':'좋아. 계산부터 확인할게.'}]}
 srv.ai_provider=Provider();op(a,'Dialogue Studio');ed=a.locator('[data-dialogue-ai]');expect(ed.get_by_role('button',name='AI 대화 생성')).to_be_enabled();ed.get_by_label('Beili 성격·말투·가치관').fill('검수용 비공개 설정');press(a,'캐릭터 설정 저장');a.wait_for_function("document.querySelector('[data-dialogue-ai]')!==null");check('config persisted',lambda:__import__('unittest').TestCase().assertEqual(__import__('server.dialogue_ai',fromlist=['read_ai']).read_ai(store.db)['config']['beili'],'검수용 비공개 설정'))
 ed.get_by_label('상황 / 작가의 연출 요청').fill('연구 자료 정리');press(a,'AI 대화 생성');expect(ed.get_by_role('button',name='대사 편집기로 가져오기')).to_be_visible();check('generated scene still private',lambda:__import__('unittest').TestCase().assertEqual(store.site()['public']['dialogue'],[]));ed.get_by_role('button',name='대사 편집기로 가져오기').scroll_into_view_if_needed();a.screenshot(path=str(out/'dialogue-studio-desktop.png'));press(a,'대사 편집기로 가져오기');a.get_by_label('대화 제목').fill('검수용 장면');expect(a.get_by_label('대사',exact=True).first).to_have_value('검사용 연구 기록을 정리하자.');a.get_by_label('대사',exact=True).first.fill('수정한 연구 대사');press(a,'작업본 저장');expect(a.get_by_role('button',name='이 프로그램 공개본에 반영')).to_be_visible();check('edited dialogue only in draft',lambda:__import__('unittest').TestCase().assertEqual(store.site()['draft']['dialogue'][0]['lines'][0]['text'],'수정한 연구 대사'));check('public remains empty before approval',lambda:__import__('unittest').TestCase().assertEqual(store.site()['public']['dialogue'],[]));press(a,'이 프로그램 공개본에 반영');expect(a.get_by_text('검수용 장면',exact=True)).to_be_visible();check('explicit publication',lambda:__import__('unittest').TestCase().assertEqual(store.site()['public']['dialogue'][0]['lines'][0]['text'],'수정한 연구 대사'))
 op(v,'Settings');v.get_by_label('관리자 비밀번호').fill('test-only-passphrase');press(v,'관리자 로그인');expect(v.get_by_role('button',name='관리자 로그아웃')).to_be_visible();press(v,'Dialogue Studio');med=v.locator('[data-dialogue-ai]');expect(med.get_by_role('button',name='AI 대화 생성')).to_be_enabled();check('mobile private history loaded',lambda:expect(med.get_by_text('연구 자료 정리',exact=True)).to_be_visible());med.get_by_role('button',name='AI 대화 생성').scroll_into_view_if_needed();v.screenshot(path=str(out/'dialogue-studio-mobile.png'));check('mobile panel fits viewport',lambda:__import__('unittest').TestCase().assertTrue(v.evaluate("(()=>{const r=document.querySelector('[data-dialogue-ai]').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth+1})()")))
 med.get_by_label('상황 / 작가의 연출 요청').fill('모바일 요청문 검사');press(v,'AI 요청문 만들기');expect(med.get_by_label('복사할 AI 요청문')).to_be_visible();check('mobile prompt includes saved reference and situation',lambda:__import__('unittest').TestCase().assertTrue(all(t in med.get_by_label('복사할 AI 요청문').input_value() for t in ('모바일 요청문 검사','검수용 비공개 설정','Output only JSON'))));check('mobile prompt copy button enabled',lambda:expect(med.get_by_role('button',name='요청문 복사')).to_be_enabled());med.get_by_role('button',name='AI 요청문 만들기').scroll_into_view_if_needed();v.screenshot(path=str(out/'dialogue-studio-prompt-mobile.png'));med.get_by_label('상황 / 작가의 연출 요청').fill('변경된 요청');check('changed prompt input clears old result',lambda:expect(med.get_by_role('button',name='요청문 복사')).to_be_disabled())
 before=store.site()['revision'];remaining=__import__('server.dialogue_ai',fromlist=['read_ai']).read_ai(store.db)['remaining'];med.get_by_label('대사 JSON').fill(json.dumps({'lines':[{'speaker':'beili','text':'가져오기 검수용 연구 대사'}]},ensure_ascii=False));press(v,'가져오기 전 검수');expect(med.get_by_role('button',name='대사 편집기로 가져오기')).to_be_visible();check('mobile paste validates without saving or spending AI quota',lambda:__import__('unittest').TestCase().assertEqual((store.site()['revision'],__import__('server.dialogue_ai',fromlist=['read_ai']).read_ai(store.db)['remaining']),(before,remaining)));press(v,'대사 편집기로 가져오기');check('mobile imported text editable',lambda:expect(v.get_by_label('대사',exact=True).first).to_have_value('가져오기 검수용 연구 대사'));
 check('no uncaught browser errors',lambda:__import__('unittest').TestCase().assertEqual(errs+verrs,[]))
 ctx.close();vctx.close();browser.close();srv.shutdown();srv.server_close();store.db.close()
(out/'dialogue-browser-results.json').write_text(json.dumps({'transport':'Python HTTP bridge; mock visitor localStorage' if bridge else 'native browser HTTP','results':results},ensure_ascii=False,indent=2));print('PASS',len(results),'/',len(results))
