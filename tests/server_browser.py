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
 check('desktop and mobile 10 icons',lambda:(expect(a.locator('.desktop button')).to_have_count(10),expect(v.locator('.desktop button')).to_have_count(10)))
 a.get_by_label('관리자 비밀번호').fill('test-only-passphrase');press(a,'관리자 로그인');expect(a.get_by_role('button',name='관리자 로그아웃')).to_be_visible();check('admin UI after server login',lambda:expect(a.get_by_role('button',name='Dialogue Studio')).to_be_visible())
 op(a,'Profile');press(a,'편집');a.get_by_label('표시 이름').fill('Test-Beili');press(a,'작업본 저장');expect(a.get_by_role('button',name='이 프로그램 공개본에 반영')).to_be_visible();check('server draft saved',lambda:(_ for _ in ()).throw(AssertionError()) if store.site()['draft']['profiles']['beili']['name']!='Test-Beili' else None)
 op(v,'Profile');check('visitor cannot see draft',lambda:expect(v.get_by_text('Test-Beili',exact=True)).to_have_count(0));press(a,'이 프로그램 공개본에 반영');expect(a.get_by_text('Test-Beili',exact=True)).to_be_visible();check('server publication',lambda:(_ for _ in ()).throw(AssertionError()) if store.site()['public']['profiles']['beili']['name']!='Test-Beili' else None)
 # New visitor context receives server-published state without sharing administrator cookies.
 vctx.close();vctx,v,verrs=makepage(390);op(v,'Profile');check('fresh visitor reads published content',lambda:expect(v.get_by_text('Test-Beili',exact=True)).to_be_visible());v.screenshot(path=str(out/'server-profile-mobile.png'))
 op(v,'Guestbook');v.get_by_label('닉네임',exact=True).fill('TEST VISITOR');v.get_by_label('내용',exact=True).fill('<script>test literal</script>');v.get_by_label('글 비밀번호 (10~128자)').fill('guest-test-password');press(v,'글 남기기');expect(v.get_by_text('<script>test literal</script>',exact=True)).to_be_visible();check('guest post text only',lambda:expect(v.locator('.guest-paper script')).to_have_count(0));v.screenshot(path=str(out/'server-guestbook-mobile.png'))
 op(a,'Guestbook');expect(a.get_by_text('TEST VISITOR / public',exact=True)).to_be_visible();a.get_by_label('관리자 답글').fill('TEST REPLY');press(a,'관리 저장');expect(a.get_by_text('관리자: TEST REPLY',exact=True)).to_be_visible();check('admin reply visible',lambda:expect(a.get_by_text('관리자: TEST REPLY',exact=True)).to_be_visible());a.screenshot(path=str(out/'server-guestbook-desktop.png'))
 op(v,'Guestbook');expect(v.get_by_text('관리자: TEST REPLY',exact=True)).to_be_visible();v.locator('.guest-entry').get_by_role('button',name='수정',exact=True).click();v.get_by_label('글 비밀번호',exact=True).fill('guest-test-password');press(v,'확인');v.get_by_label('수정할 내용').fill('edited by owner');press(v,'수정 저장');check('visitor password edit',lambda:expect(v.get_by_text('edited by owner',exact=True)).to_be_visible())
 op(a,'Room');a.get_by_label('방 선택').select_option('x');check('room preserved',lambda:expect(a.get_by_label('방 선택')).to_have_value('x'));op(a,'Settings');check('room stopped on switch',lambda:a.wait_for_function('roomController===null'));press(a,'관리자 로그아웃');check('logout removes editor',lambda:expect(a.get_by_role('button',name='관리자 로그인')).to_be_visible());check('no test API',lambda:a.wait_for_function('typeof window.BEIX_DEV==="undefined"'));check('no uncaught browser errors',lambda:(_ for _ in ()).throw(AssertionError(errs+verrs)) if errs+verrs else None)
 ctx.close();vctx.close();browser.close();srv.shutdown();srv.server_close();store.db.close()
(out/'server-browser-results.json').write_text(json.dumps({'transport':'Python HTTP bridge; mock visitor localStorage' if bridge else 'native browser HTTP','results':results},ensure_ascii=False,indent=2));print('PASS',len(results),'/',len(results))
