"""Real Chromium DOM and actual local server HTTP bridge; upstream weather fixture only."""
import base64,http.cookiejar,json,os,sys,tempfile,threading,urllib.request,urllib.error
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from server.app import Store,make_server
from server.environment import WeatherCache
from design_test import png
from server.design import read_design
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
  page.get_by_role('button',name='SKIP',exact=True).click();expect(page.locator('.beix-entrance')).to_have_count(0);page.evaluate("openApp('Settings')");expect(page.get_by_role('button',name='관리자 로그인')).to_be_visible();return ctx,page,errs
 a_ctx,a,errs=makepage(1280);v_ctx,v,verrs=makepage(390)
 check('visitor design editor absent',lambda:expect(v.locator('[data-design-editor]')).to_have_count(0))
 a.get_by_label('관리자 비밀번호').fill('test-only-passphrase');a.get_by_role('button',name='관리자 로그인').click();ed=a.locator('[data-design-editor]');expect(ed.get_by_role('button',name='디자인 작업본 저장')).to_be_visible();a.evaluate("window.origIcon=desktop.children[0].querySelector('img').getAttribute('src')")
 check('fixed slot count 31 and dynamic slots excluded',lambda:(_ for _ in ()).throw(AssertionError()) if ed.get_by_label('교체할 고정 슬롯').locator('option').count()!=31 or ed.get_by_label('교체할 고정 슬롯').locator('option[value=keyboard]').count() else None)
 ed.locator('[data-design-color=titlebar]').fill('#52678a');ed.get_by_label('프로그램 글꼴').select_option('serif');ed.get_by_label('교체할 고정 슬롯').select_option('icon_profile');ed.get_by_label('고정 슬롯 PNG').set_input_files({'name':'test.png','mimeType':'image/png','buffer':png()});expect(ed.get_by_text('24 × 24 px · 교체됨')).to_be_visible();check('draft preview applies uploaded icon',lambda:expect(ed.locator('.mini-crt img').first).to_have_attribute('src',__import__('re').compile('^data:image/png')))
 check('draft does not change actual chrome',lambda:(_ for _ in ()).throw(AssertionError()) if a.evaluate("S.hasAttribute('data-beix-design')") else None);ed.locator('.beix-design-preview').scroll_into_view_if_needed();a.screenshot(path=str(out/'design-editor-desktop.png'));ed.get_by_role('button',name='디자인 작업본 저장').click();expect(ed.get_by_text('작업본 저장 완료',exact=False)).to_be_visible();check('draft stored but not public',lambda:(_ for _ in ()).throw(AssertionError()) if read_design(store.db)['public']['assets'] or not read_design(store.db)['draft']['assets'] else None)
 v.evaluate('BEIX_DESIGN.sync()');check('visitor remains original',lambda:(_ for _ in ()).throw(AssertionError()) if v.evaluate("S.hasAttribute('data-beix-design')") else None)
 a.on('dialog',lambda d:d.accept());ed.get_by_role('button',name='디자인 공개 반영').click();expect(ed.get_by_text('공개 디자인 적용 완료')).to_be_visible();check('published color and icon source applied',lambda:a.wait_for_function("S.style.getPropertyValue('--beix-titlebar')==='#52678a'&&desktop.children[0].querySelector('img').getAttribute('src').startsWith('/api/media/image/')"));v.evaluate('BEIX_DESIGN.sync()');check('visitor receives published theme',lambda:v.wait_for_function("S.style.getPropertyValue('--beix-titlebar')==='#52678a' && S.dataset.beixDesignFont==='serif'"));v.screenshot(path=str(out/'design-published-mobile.png'))
 ed.get_by_label('교체할 고정 슬롯').select_option('icon_profile');ed.get_by_label('고정 슬롯 PNG').set_input_files({'name':'wrong.png','mimeType':'image/png','buffer':png(23,24)});check('wrong size rejected in UI',lambda:expect(ed.get_by_text('이미지 규격은 24×24px이어야 합니다.')).to_be_visible());ed.get_by_role('button',name='전체 원본 복원 (작업본)').click();check('reset draft leaves published intact',lambda:a.wait_for_function("S.style.getPropertyValue('--beix-titlebar')==='#52678a'"));ed.get_by_role('button',name='디자인 공개 반영').click();expect(ed.get_by_text('공개 디자인 적용 완료')).to_be_visible();check('publish reset restores exact icon and default chrome',lambda:a.wait_for_function("!S.hasAttribute('data-beix-design') && desktop.children[0].querySelector('img').getAttribute('src')===window.origIcon"));a.get_by_role('button',name='관리자 로그아웃').click();check('logout removes design controls',lambda:expect(a.locator('[data-design-editor]')).to_have_count(0));check('no browser errors',lambda:(_ for _ in ()).throw(AssertionError(errs+verrs)) if errs+verrs else None)
 v.evaluate('BEIX_DESIGN.sync()');check('visitor sync restores original theme',lambda:v.wait_for_function("!S.hasAttribute('data-beix-design')"));v.get_by_label('관리자 비밀번호').fill('test-only-passphrase');v.get_by_role('button',name='관리자 로그인').click();med=v.locator('[data-design-editor]');expect(med.get_by_role('button',name='디자인 작업본 저장')).to_be_visible();med.locator('.beix-design-preview').scroll_into_view_if_needed();v.screenshot(path=str(out/'design-editor-mobile.png'));check('mobile editor fits viewport',lambda:(_ for _ in ()).throw(AssertionError()) if v.evaluate("(()=>{let r=document.querySelector('.beix-design-preview').getBoundingClientRect();return r.left<0||r.right>innerWidth+1})()") else None)
 a_ctx.close();v_ctx.close();browser.close();srv.shutdown();srv.server_close();store.db.close()
(out/'design-browser-results.json').write_text(json.dumps({'transport':'HTTP bridge, browser storage mock' if bridge else 'native HTTP','results':[{'test':n,'status':'PASS'} for n in results]},ensure_ascii=False,indent=2));print('PASS',len(results))
