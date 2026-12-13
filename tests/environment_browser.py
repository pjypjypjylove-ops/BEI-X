"""Real Chromium DOM and actual local server HTTP bridge; upstream weather fixture only."""
import http.cookiejar,json,os,sys,tempfile,threading,urllib.request,urllib.error
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from server.app import Store,make_server
from server.environment import WeatherCache
HTML=(ROOT/'dist/server.html').read_text();out=Path(os.environ.get('BEIX_TEST_OUTPUT',ROOT/'test-results'));out.mkdir(parents=True,exist_ok=True)
results=[];bridge=os.getenv('BEIX_BRIDGE')=='1'
def check(name,fn):fn();results.append(name);print('PASS',name,flush=True)
with tempfile.TemporaryDirectory() as d,sync_playwright() as p:
 store=Store(d);store.setup('test-only-passphrase');calls=[];srv=make_server(store,HTML.encode(),0);srv.weather=WeatherCache(lambda city:calls.append(city) or ('snow' if city=='35.87,128.60' else 'rain'));threading.Thread(target=srv.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{srv.server_port}'
 browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
 def makepage(width):
  ctx=browser.new_context(viewport={'width':width,'height':844},reduced_motion='reduce');page=ctx.new_page();page.set_default_timeout(8000);errs=[];page.on('pageerror',lambda e:errs.append(str(e)));client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
  if bridge:
   def request(path,method,body):
    req=urllib.request.Request(url+path,data=body.encode() if body else None,method=method,headers={'Content-Type':'application/json','X-BEIX-Request':'1'})
    try:r=client.open(req,timeout=5)
    except urllib.error.HTTPError as e:r=e
    with r:return {'status':r.code,'body':r.read().decode('utf8')}
   page.expose_function('__real_http',request);page.evaluate('''()=>{const local=new Map(),session=new Map(),storage=m=>({getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)});Object.defineProperty(window,'localStorage',{value:storage(local)});Object.defineProperty(window,'sessionStorage',{value:storage(session)});window.fetch=async(path,opts={})=>{if(!String(path).startsWith('/api/'))throw Error('External browser network disabled');const r=await window.__real_http(path,opts.method||'GET',opts.body||'');return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>JSON.parse(r.body)}}}''');page.set_content(HTML,wait_until='load')
  else:page.goto(url)
  page.get_by_role('button',name='CONNECT',exact=True).click();expect(page.locator('.beix-entrance')).to_have_count(0);page.evaluate("openApp('Settings')");expect(page.get_by_role('button',name='관리자 로그인')).to_be_visible();return ctx,page,errs
 def state(page,t,w):page.wait_for_function('([t,w])=>roomTime===t&&roomWeather===w',arg=[t,w]);
 a_ctx,a,errs=makepage(1280);check('approved default night/rain preserved',lambda:state(a,'night','rain'));check('visitor has no admin controls',lambda:expect(a.locator('[data-env-shared]')).to_have_count(0));a.get_by_label('관리자 비밀번호').fill('test-only-passphrase');a.get_by_role('button',name='관리자 로그인').click();expect(a.locator('[data-env-shared]')).to_have_count(3)
 a.locator('[data-env-shared=time]').select_option('day');a.locator('[data-env-shared=weather]').select_option('auto');a.locator('[data-env-shared=city]').select_option('35.87,128.60');a.get_by_role('button',name='기본 환경 저장').click();check('admin saves default and auto weather applies',lambda:state(a,'day','snow'));a.screenshot(path=str(out/'environment-settings-desktop.png'))
 v_ctx,v,verrs=makepage(390);check('fresh visitor inherits shared defaults',lambda:state(v,'day','snow'));check('server cache shared by visitors',lambda:(_ for _ in ()).throw(AssertionError(calls)) if len(calls)!=1 else None)
 v.locator('[data-env-personal=weather]').select_option('rain');v.locator('[data-env-personal=time]').select_option('night');check('personal manual weather and time independent',lambda:state(v,'night','rain'));check('visitor does not alter shared default',lambda:(_ for _ in ()).throw(AssertionError()) if store.environment()['weather']!='auto' else None);check('admin unaffected by visitor',lambda:state(a,'day','snow'))
 v.get_by_role('button',name='홈페이지 기본 환경 사용').click();check('reset to published environment',lambda:state(v,'day','snow'));v.locator('[data-env-personal=weather]').select_option('clear');v.locator('[data-env-personal=time]').select_option('auto');check('time uses KST and manual weather stays clear',lambda:v.wait_for_function("roomWeather==='clear'&&roomTime===(()=>{let h=Number(new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Seoul',hour:'2-digit',hourCycle:'h23'}).format(new Date()));return h>=5&&h<8?'dawn':h>=8&&h<17?'day':h>=17&&h<20?'dusk':'night'})()"));v.screenshot(path=str(out/'environment-settings-mobile.png'))
 a.evaluate("openApp('Room')");check('Room uses shared environment and renders',lambda:(expect(a.get_by_label('방 선택')).to_be_visible(),state(a,'day','snow')));a.evaluate("openApp('Settings')");check('Room disposed',lambda:a.wait_for_function('roomController===null'));a.get_by_role('button',name='관리자 로그아웃').click();check('admin controls removed on logout',lambda:expect(a.locator('[data-env-shared]')).to_have_count(0));check('no page errors',lambda:(_ for _ in ()).throw(AssertionError(errs+verrs)) if errs+verrs else None)
 a_ctx.close();v_ctx.close();browser.close();srv.shutdown();srv.server_close();store.db.close()
(out/'environment-browser-results.json').write_text(json.dumps({'transport':'HTTP bridge, browser storage mock' if bridge else 'native HTTP','upstream':'fixture','results':[{ 'test':n,'status':'PASS'} for n in results]},ensure_ascii=False,indent=2));print('PASS',len(results))
