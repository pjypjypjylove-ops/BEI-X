"""Chromium desk interaction tests; storage is mocked in restricted environments."""
import os,json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=Path(os.getenv('BEIX_TEST_OUTPUT',ROOT/'test-results/desk'));OUT.mkdir(parents=True,exist_ok=True)
HTML=(ROOT/'dist/index.html').read_text();mock=os.getenv('BEIX_MOCK_STORAGE')=='1';results=[]
def check(label,fn):
 fn();results.append({'test':label,'status':'PASS'});print('PASS',label,flush=True)
def require(v):
 assert v
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
 for w,h in [(1280,720),(390,844)]:
  context=browser.new_context(viewport={'width':w,'height':h},reduced_motion='no-preference');page=context.new_page();page.set_default_timeout(3500);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  if mock:
   page.evaluate('''()=>{const m=new Map();const storage={getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)};Object.defineProperty(window,'localStorage',{value:storage});Object.defineProperty(window,'sessionStorage',{value:storage});let saved;const db={createObjectStore(){},transaction(){const t={objectStore(){return {get(){const q={result:saved};setTimeout(()=>q.onsuccess?.(),0);return q},put(v){saved=v;setTimeout(()=>t.oncomplete?.(),0)}}}};return t}};Object.defineProperty(window,'indexedDB',{value:{open(){const q={result:db};setTimeout(()=>q.onsuccess?.(),0);return q}}});}''');page.set_content(HTML,wait_until='load')
  else:
   page.route('**/*',lambda r:r.fulfill(status=200,content_type='text/html; charset=utf-8',body=HTML) if r.request.url=='http://beix.test/' else r.abort());page.goto('http://beix.test/')
  page.evaluate('''()=>{window.soundStarts=0;const old=AudioBufferSourceNode.prototype.start;AudioBufferSourceNode.prototype.start=function(...args){window.soundStarts++;return old.apply(this,args)}}''')
  page.get_by_role('button',name='SKIP',exact=True).click();page.wait_for_function('window.BEIX_DEV?.ready');prefix=f'{w} '
  check(prefix+'no external chrome',lambda:require(page.evaluate("getComputedStyle(document.querySelector('main>h1')).display==='none' && document.documentElement.scrollHeight===innerHeight")))
  r=page.locator('#scene').bounding_box();check(prefix+'aspect preserved',lambda:require(abs(r['width']/r['height']-824/464)<.02 and abs(r['width']-min(w,h*824/464))<2))
  page.screenshot(path=str(OUT/f'desk-{w}.png'));check(prefix+'10 icons',lambda:expect(page.locator('.desktop button')).to_have_count(10))
  check(prefix+'81 independent keys',lambda:expect(page.locator('svg[aria-label="책상 키보드 개별 키"] .desk-hit')).to_have_count(81))
  def click(control):
   el=page.locator(f'.desk-hit[data-control="{control}"]');el.click();return el
  click('KeyA');check(prefix+'only clicked cap pressed',lambda:require(page.evaluate("document.querySelectorAll('.desk-hit.desk-pressed').length===1 && document.querySelector('.desk-hit.desk-pressed').dataset.control==='KeyA'")));page.wait_for_timeout(140)
  click('Space');check(prefix+'space sound',lambda:require(page.evaluate('soundStarts>=2')));page.wait_for_timeout(140)
  page.locator('body').click(position={'x':1,'y':1});page.keyboard.press('KeyB');check(prefix+'physical key sound',lambda:require(page.evaluate('soundStarts>=3')));page.wait_for_timeout(140)
  for control in ['left','right','wheel']:
   prior=page.evaluate('soundStarts');click(control);check(prefix+f'mouse {control} independent',lambda:require(page.evaluate('soundStarts')>prior));page.wait_for_timeout(140)
  wh=page.locator('.desk-hit[data-control="wheel"]').bounding_box();page.mouse.move(wh['x']+wh['width']/2,wh['y']+wh['height']/2);prior=page.evaluate('soundStarts');page.mouse.wheel(0,100);page.wait_for_timeout(150);check(prefix+'wheel scroll click',lambda:require(page.evaluate('soundStarts')>prior))
  cord=page.get_by_role('button',name='블라인드 줄');cord.click();page.wait_for_timeout(500);check(prefix+'blind half',lambda:expect(cord).to_have_attribute('data-blind','1'));page.screenshot(path=str(OUT/f'blind-half-{w}.png'));cord.click();page.wait_for_timeout(500);check(prefix+'blind closed',lambda:expect(cord).to_have_attribute('data-blind','2'));page.screenshot(path=str(OUT/f'blind-closed-{w}.png'));cord.click();page.wait_for_timeout(500);check(prefix+'blind open',lambda:expect(cord).to_have_attribute('data-blind','0'))
  dome=page.locator('[data-layer="shelf_dome"] canvas');orb=page.locator('[data-layer="shelf_orrery"] canvas');page.locator('[data-layer="shelf_dome"]').click(force=True);page.wait_for_timeout(200);check(prefix+'butterfly active',lambda:expect(dome).to_be_visible());page.screenshot(path=str(OUT/f'wing-motion-{w}.png'));page.wait_for_timeout(640);check(prefix+'butterfly restores base',lambda:expect(dome).to_be_hidden());check(prefix+'orrery active',lambda:expect(orb).to_be_visible());a=orb.evaluate('(c)=>c.toDataURL()');page.wait_for_timeout(650);check(prefix+'orrery frame changes',lambda:require(a!=orb.evaluate('(c)=>c.toDataURL()')))
  page.locator('.desktop button').filter(has_text='Settings').click();check(prefix+'settings controls',lambda:expect(page.get_by_text('데스크 소리 및 움직임',exact=True)).to_be_visible());check(prefix+'expanded CRT covers viewport',lambda:require(page.evaluate("(()=>{const r=screen.getBoundingClientRect();return Math.abs(r.x)<2&&Math.abs(r.y)<2&&Math.abs(r.width-innerWidth)<2&&Math.abs(r.height-innerHeight)<2})()")));page.screenshot(path=str(OUT/f'expanded-{w}.png'))
  page.get_by_label('키보드·마우스 소리').uncheck();page.get_by_label('나비·천체 장식 움직임').uncheck();page.get_by_role('button',name='프로그램 닫기').click();page.wait_for_timeout(650);check(prefix+'motion disabled',lambda:expect(orb).to_be_hidden());prior=page.evaluate('soundStarts');click('KeyA');check(prefix+'sound disabled',lambda:require(page.evaluate('soundStarts')==prior));check(prefix+'preferences saved',lambda:require(page.evaluate("JSON.parse(localStorage.getItem('beix-desk-effects-v1')).sound===false")))
  check(prefix+'no white hover filter',lambda:require(page.evaluate("getComputedStyle(document.querySelector('[data-layer=cat]')).filter==='none'")));page.emulate_media(reduced_motion='reduce');check(prefix+'reduced motion respected',lambda:expect(orb).to_be_hidden());check(prefix+'no script errors',lambda:require(not errors));context.close()
 browser.close()
(OUT/'desk-results.json').write_text(json.dumps({'mode':'mock storage' if mock else 'route-backed browser origin','results':results},ensure_ascii=False,indent=2));print('PASS',len(results),'/',len(results))
