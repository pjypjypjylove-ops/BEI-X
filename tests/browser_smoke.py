"""Browser interaction tests; BEIX_MOCK_STORAGE=1 for restricted browser environments."""
from pathlib import Path
import json,os,base64
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
HTML=(ROOT/'dist/index.html').read_bytes();results=[]
OUT=Path(os.environ.get('BEIX_TEST_OUTPUT',str(ROOT/'test-results')));OUT.mkdir(parents=True,exist_ok=True)
# Original transparent 1x1 PNG generated for test only, not a published illustration.
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+WQWQAAAAASUVORK5CYII=')
# Chromium may reject this fixture's checksum; generate valid pixel PNG with stdlib.
import struct,zlib
chunk=lambda t,d:struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d)&0xffffffff)
PNG=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',48,64,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\x00'+bytes([159,190,197])*48)*64))+chunk(b'IEND',b'')
def run(page,label,fn):
 try:fn();results.append({'test':label,'status':'PASS'})
 except Exception as e:results.append({'test':label,'status':'FAIL','detail':str(e)[:500]});print(label,'FAIL',str(e)[:200]);raise
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
 for width,height in [(1280,850),(390,844)]:
  ctx=b.new_context(viewport={'width':width,'height':height},reduced_motion='reduce'); page=ctx.new_page();errs=[];page.on('pageerror',lambda e:errs.append(str(e)))
  mock=os.environ.get('BEIX_MOCK_STORAGE')=='1'
  def load(target,previous=None):
   if not mock:
    target.route('**/*',lambda r:r.fulfill(status=200,content_type='text/html; charset=utf-8',body=HTML) if r.request.url=='http://beix.test/' else r.abort())
    target.goto('http://beix.test/')
   else:
    target.evaluate("""previous=>{const store=new Map(),ses=new Map();if(previous){for(const [k,v] of previous.local)store.set(k,v);ses.set('beix-entered','1')}const storage=m=>({getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)});Object.defineProperty(window,'localStorage',{value:storage(store)});Object.defineProperty(window,'sessionStorage',{value:storage(ses)});let saved=previous?.saved;const db={createObjectStore(){},transaction(){const t={objectStore(){return {get(){const q={result:saved};setTimeout(()=>q.onsuccess?.(),0);return q},put(v){saved=JSON.parse(JSON.stringify(v));setTimeout(()=>t.oncomplete?.(),0)}}}};return t}};Object.defineProperty(window,'indexedDB',{value:{open(){const q={result:db};setTimeout(()=>q.onsuccess?.(),0);return q}}});window.__snapshot=()=>({saved,local:[...store]})}""",previous)
    target.set_content(HTML.decode('utf-8'),wait_until='load')
  load(page);page.wait_for_function('window.BEIX_DEV?.ready');page.get_by_role('button',name='CONNECT',exact=True).click();expect(page.locator('.beix-entrance')).to_have_count(0)
  prefix=str(width)+' ';run(page,prefix+'entry & 10 icons',lambda:expect(page.locator('.desktop button')).to_have_count(10))
  page.screenshot(path=str(OUT/f'desk-{width}.png'))
  def op(name):page.evaluate('(n)=>BEIX_DEV.open(n)',name);expect(page.locator('.screen .app')).to_have_count(1)
  def press(name):page.get_by_role('button',name=name,exact=True).click()
  def stored(expr):page.wait_for_function(expr)
  run(page,prefix+'Room + single window',lambda:op('Room'));page.get_by_label('방 선택').select_option('beili');run(page,prefix+'Beili room',lambda:stored("roomController.getState().roomKey==='beili'"));page.get_by_label('육성 상태',exact=True).click();run(page,prefix+'Care stats',lambda:expect(page.locator('.carePanel progress')).to_have_count(6));page.get_by_label('육성 상태 닫기').click();page.get_by_label('아이템 보기').click();run(page,prefix+'24 items',lambda:expect(page.locator('.invGrid button')).to_have_count(24));page.get_by_label('아이템 닫기').click()
  op('Profile');run(page,prefix+'Room timer stopped on switch',lambda:stored("roomController===null && document.querySelectorAll('.app').length===1"));expect(page.get_by_text('PERSONNEL IMAGE',exact=False)).to_be_visible();page.screenshot(path=str(OUT/f'profile-empty-{width}.png'))
  op('Settings');press('로컬 편집 모드 시작');op('Profile');press('편집');page.get_by_label('표시 이름').fill('Beili')
  facts=page.locator('.panel').filter(has=page.get_by_role('heading',name='기본 정보 / 세부 항목'));facts.get_by_role('button',name='+ 항목 추가').click();facts.get_by_label('항목명').fill('테스트 항목');facts.get_by_label('내용').fill('테스트 내용');outfits=page.locator('.panel').filter(has=page.get_by_role('heading',name='의상 / 일러스트'));outfits.get_by_role('button',name='+ 항목 추가').click();outfits.get_by_label('의상명').fill('기본');outfits.locator('input[type=file]').set_input_files({'name':'test.png','mimeType':'image/png','buffer':PNG});press('작업본 저장');stored("BEIX_DEV.state.draft.profiles.beili.facts.length===1");run(page,prefix+'profile draft image saved',lambda:stored("BEIX_DEV.state.draft.profiles.beili.outfits[0].image.startsWith('data:image/png')"));run(page,prefix+'draft not public',lambda:stored("BEIX_DEV.state.public.profiles.beili.facts.length===0"));press('이 프로그램 공개본에 반영');stored("BEIX_DEV.state.public.profiles.beili.facts.length===1");expect(page.get_by_text('테스트 내용',exact=True)).to_be_visible();page.screenshot(path=str(OUT/f'profile-test-{width}.png'))
  press('공개본 보기 중');press('Relationship');press('편집');page.get_by_label('Beili → X').fill('테스트 관계');press('작업본 저장');stored("BEIX_DEV.state.draft.relation.beili==='테스트 관계'");run(page,prefix+'relationship saved',lambda:expect(page.get_by_text('테스트 관계',exact=True)).to_be_visible())
  op('Gallery');press('작품 추가');page.get_by_label('제목',exact=True).fill('테스트 작품');page.get_by_label('폴더 경로').fill('그림/테스트');page.get_by_label('태그 (쉼표 구분)').fill('test, draw');page.locator('.beixApp input[type=file]').set_input_files([{'name':'one.png','mimeType':'image/png','buffer':PNG},{'name':'two.png','mimeType':'image/png','buffer':PNG}]);press('작업본 저장');stored('BEIX_DEV.state.draft.gallery.length===1');run(page,prefix+'gallery multiple images',lambda:stored('BEIX_DEV.state.draft.gallery[0].images.length===2'));page.get_by_label('갤러리 폴더').select_option('그림');page.get_by_label('갤러리 검색').fill('wrong');expect(page.locator('.tile')).to_have_count(0);page.get_by_label('갤러리 검색').fill('test');run(page,prefix+'gallery nested folder & search',lambda:expect(page.locator('.tile')).to_have_count(1));page.locator('.tile').click();press('+');run(page,prefix+'viewer zoom',lambda:expect(page.get_by_text('1 / 2 · 125%',exact=True)).to_be_visible());press('▶');run(page,prefix+'viewer next image',lambda:expect(page.get_by_text('2 / 2 · 100%',exact=True)).to_be_visible());page.screenshot(path=str(OUT/f'gallery-viewer-{width}.png'));press('← 목록');press('이 프로그램 공개본에 반영');stored('BEIX_DEV.state.public.gallery.length===1')
  if mock:
   previous=page.evaluate('__snapshot()');page.close();page=ctx.new_page();page.on('pageerror',lambda e:errs.append(str(e)));load(page,previous)
  else: page.reload()
  page.wait_for_function('BEIX_DEV.ready');run(page,prefix+('mock restored state' if mock else 'reload IndexedDB persistence'),lambda:stored('BEIX_DEV.state.public.gallery.length===1 && BEIX_DEV.state.public.profiles.beili.facts.length===1'));op('Gallery');run(page,prefix+'visitor cannot see editor',lambda:expect(page.get_by_role('button',name='작품 추가')).to_have_count(0));op('Calendar');run(page,prefix+'calendar month rendered',lambda:expect(page.locator('.calendar-grid')).to_have_count(1));op('Settings');run(page,prefix+'layout controls disabled',lambda:stored("document.querySelector('#editDesk').disabled"));run(page,prefix+'no uncaught errors',lambda:(_ for _ in ()).throw(AssertionError(errs)) if errs else None);ctx.close()
 b.close()
(OUT/'browser-results.json').write_text(json.dumps({'storage':'mock' if os.environ.get('BEIX_MOCK_STORAGE')=='1' else 'IndexedDB','results':results},ensure_ascii=False,indent=2));print('PASS',len(results),'/',len(results))
