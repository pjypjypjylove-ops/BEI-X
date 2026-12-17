"""Local BEI-X server. Python stdlib, SQLite, loopback only. Optional preset-city weather."""
import argparse, base64, binascii, getpass, hashlib, hmac, http.cookies, json, os, re, secrets, sqlite3, threading, time
from collections import defaultdict, deque
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from datetime import datetime, timezone
try:
    from .environment import CITIES, DEFAULT, valid_settings, WeatherCache
    from .design import init_design, read_design, save_design
    from . import dialogue_ai as ai
except ImportError:
    from environment import CITIES, DEFAULT, valid_settings, WeatherCache
    from design import init_design, read_design, save_design
    import dialogue_ai as ai

ROOT=Path(__file__).resolve().parents[1]
MAX_BODY=32*1024*1024; MAX_FILE=8*1024*1024; MAX_STORAGE=256*1024*1024
KEYS=('profiles','relation','gallery','folders','log','archive','calendar','trash','music','dialogue','deleted')
MEDIA=re.compile(r'^/api/media/(image|audio)/([0-9a-f]{64})$')
DATA=re.compile(r'^data:(image/(?:png|jpeg|gif|webp)|audio/(?:mpeg|mp3|ogg|wav|x-wav|mp4|aac|webm));base64,([A-Za-z0-9+/=]+)$')
class Error(Exception):
    def __init__(self,status,msg): self.status=status; super().__init__(msg)
def require(ok,msg='잘못된 요청입니다.',status=400):
    if not ok: raise Error(status,msg)
def dumps(x): return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def empty():
    def p(n): return dict(name=n,facts=[],sections=[],outfits=[],voices=[],udimo=dict(text='',image=''))
    return dict(profiles=dict(beili=p('Beili'),x=p('X')),relation=dict(image='',beili='',x='',timeline=[],extra=''),gallery=[],folders=[],log=[],archive=[],calendar=[],trash=[],music=[],dialogue=[],deleted=[])
def password_hash(p,salt): return hashlib.scrypt(p.encode(),salt=salt,n=2**14,r=8,p=1).hex()
def password_ok(p): return isinstance(p,str) and 10<=len(p)<=128

def refs(v):
    if isinstance(v,str) and MEDIA.fullmatch(v): yield v
    elif isinstance(v,dict):
        for x in v.values(): yield from refs(x)
    elif isinstance(v,list):
        for x in v: yield from refs(x)

def sniff(m,b):
    if m=='image/png': return b.startswith(b'\x89PNG\r\n\x1a\n')
    if m=='image/jpeg': return b.startswith(b'\xff\xd8\xff')
    if m=='image/gif': return b.startswith((b'GIF87a',b'GIF89a'))
    if m=='image/webp': return b[:4]==b'RIFF' and b[8:12]==b'WEBP'
    if m in ('audio/wav','audio/x-wav'): return b[:4]==b'RIFF' and b[8:12]==b'WAVE'
    if m in ('audio/mpeg','audio/mp3'): return b.startswith(b'ID3') or (len(b)>1 and b[0]==255 and b[1]&224==224)
    if m=='audio/ogg': return b.startswith(b'OggS')
    if m=='audio/mp4': return b[4:8]==b'ftyp'
    if m=='audio/aac': return len(b)>1 and b[0]==255 and b[1]&246==240
    if m=='audio/webm': return b.startswith(b'\x1a\x45\xdf\xa3')
    return False

# Exact field allowlists. No arbitrary HTML or private metadata can be stored in public objects.
T=('text',30000); S=('text',500); I=('media','image'); A=('media','audio'); B=('bool',); N=('int',0,10**9)
def arr(schema,n=500): return ('array',schema,n)
section={'title':S,'text':T,'image':I}; profile={'name':S,'facts':arr({'label':S,'value':T},100),'sections':arr(section,100),'outfits':arr({'name':S,'image':I},100),'voices':arr({'title':S,'text':T,'audio':A},100),'udimo':{'text':T,'image':I}}
gallery={'id':S,'title':S,'artist':S,'source':('url',),'date':S,'folder':S,'category':S,'tags':arr(S,100),'description':T,'download':B,'images':arr(I,30),'cover':('int',0,29)}
record={'id':S,'title':S,'body':T,'date':S,'folder':S,'tags':S,'blocks':arr({'type':S,'title':S,'text':T,'image':I},100)}
event={'id':S,'date':S,'title':S,'body':T,'repeat':B,'image':I}
track={'slot':('int',0,4),'title':S,'artist':S,'image':I,'audio':A}
dialogue={'id':S,'title':S,'kind':('enum','pair','beili','x'),'action':S,'room':S,'weather':S,'time':S,'date':S,'weight':('number',1,100),'cooldown':('number',1,3600),'enabled':B,'lines':arr({'speaker':('enum','beili','x'),'text':('text',240),'duration':('number',800,8000)},20)}
SCHEMA={'profiles':{'beili':profile,'x':profile},'relation':{'image':I,'beili':T,'x':T,'timeline':arr(section,100),'extra':T},'gallery':arr(gallery),'folders':arr(S),'log':arr(record),'archive':arr(record),'calendar':arr(event),'trash':arr(record),'music':arr(track,5),'dialogue':arr(dialogue),'deleted':arr(('deleted',))}

def validate(v,s,media):
    if isinstance(s,dict):
        require(type(v) is dict and set(v)==set(s),'데이터 필드가 일치하지 않습니다.')
        return {k:validate(v[k],x,media) for k,x in s.items()}
    kind=s[0]
    if kind=='array':
        require(type(v) is list and len(v)<=s[2],'목록 한도를 초과했습니다.');return [validate(x,s[1],media) for x in v]
    if kind=='text': require(type(v) is str and len(v)<=s[1]);return v
    if kind=='url': require(type(v) is str and len(v)<=500 and (not v or v.startswith(('http://','https://'))));return v
    if kind=='bool': require(type(v) is bool);return v
    if kind in ('int','number'): require(type(v) in ((int,) if kind=='int' else (int,float)) and s[1]<=v<=s[2]);return v
    if kind=='enum': require(v in s[1:]);return v
    if kind=='media': require(type(v) is str);return media(v,s[1]) if v else ''
    if kind=='deleted':
        require(type(v) is dict and set(v)=={'kind','record'} and v['kind'] in ('gallery','log','archive','calendar','trash'))
        return {'kind':v['kind'],'record':validate(v['record'],SCHEMA[v['kind']][1],media)}
    raise RuntimeError('unknown schema')

class Store:
    def __init__(self,path):
        self.path=Path(path); self.path.mkdir(parents=True,exist_ok=True,mode=0o700); self.media=self.path/'media';self.media.mkdir(exist_ok=True,mode=0o700)
        self.lock=threading.RLock();self.rates=defaultdict(deque);self.db=sqlite3.connect(self.path/'site.sqlite3',check_same_thread=False);self.db.row_factory=sqlite3.Row
        self.db.executescript('''PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS admin(id INTEGER PRIMARY KEY CHECK(id=1),salt TEXT NOT NULL,hash TEXT NOT NULL); CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,expires INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS site(id INTEGER PRIMARY KEY CHECK(id=1),revision INTEGER NOT NULL,draft TEXT NOT NULL,public TEXT NOT NULL); CREATE TABLE IF NOT EXISTS media(id TEXT PRIMARY KEY,mime TEXT NOT NULL,size INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS guest(id TEXT PRIMARY KEY,nickname TEXT NOT NULL,body TEXT NOT NULL,secret INTEGER NOT NULL,salt TEXT NOT NULL,hash TEXT NOT NULL,status TEXT NOT NULL,reply TEXT NOT NULL,created TEXT NOT NULL); CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK(id=1),approval INTEGER NOT NULL);''')
        self.db.execute('INSERT OR IGNORE INTO site VALUES(1,0,?,?)',(dumps(empty()),dumps(empty())));self.db.execute('INSERT OR IGNORE INTO settings VALUES(1,0)');self.db.commit()
        self.db.execute("CREATE TABLE IF NOT EXISTS environment(id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL)")
        self.db.execute("INSERT OR IGNORE INTO environment VALUES(1,?)",(dumps(DEFAULT),));self.db.commit()
        init_design(self.db)
        ai.init_ai(self.db)
    def environment(self):
        v=json.loads(self.db.execute("SELECT config FROM environment WHERE id=1").fetchone()[0]);return v if valid_settings(v) else dict(DEFAULT)
    def save_environment(self,v):
        require(valid_settings(v),"환경 설정 오류");self.db.execute("UPDATE environment SET config=? WHERE id=1",(dumps(v),));self.db.commit();return v
    def setup(self,p):
        require(password_ok(p),'관리자 비밀번호는 10~128자입니다.'); require(not self.db.execute('SELECT 1 FROM admin').fetchone(),'이미 설정됨',409)
        salt=secrets.token_bytes(16);self.db.execute('INSERT INTO admin VALUES(1,?,?)',(salt.hex(),password_hash(p,salt)));self.db.commit()
    def throttle(self,key,n,seconds):
        now=time.monotonic();q=self.rates[key]
        while q and now-q[0]>seconds:q.popleft()
        require(len(q)<n,'요청이 너무 많습니다. 잠시 후 다시 시도하세요.',429);q.append(now)
    def login(self,p,peer):
        self.throttle(('login',peer),8,300);r=self.db.execute('SELECT * FROM admin').fetchone()
        require(r is not None and password_ok(p) and hmac.compare_digest(password_hash(p,bytes.fromhex(r['salt'])),r['hash']),'로그인 실패',401)
        token=secrets.token_urlsafe(32);self.db.execute('DELETE FROM sessions WHERE expires<?',(int(time.time()),));self.db.execute('INSERT INTO sessions VALUES(?,?)',(hashlib.sha256(token.encode()).hexdigest(),int(time.time())+8*3600));self.db.commit();return token
    def session(self,token): return bool(token and self.db.execute('SELECT 1 FROM sessions WHERE token=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),int(time.time()))).fetchone())
    def site(self):
        r=self.db.execute('SELECT * FROM site WHERE id=1').fetchone();return dict(revision=r['revision'],draft=json.loads(r['draft']),public=json.loads(r['public']))
    def save(self,v):
        require(type(v) is dict and set(v)=={'revision','draft','public'} and type(v['revision']) is int)
        old=self.site();require(v['revision']==old['revision'],'다른 편집본이 저장됐습니다. 새로고침 후 다시 편집하세요.',409)
        pending={}
        def media(s,kind):
            match=MEDIA.fullmatch(s)
            if match:
                r=self.db.execute('SELECT mime FROM media WHERE id=?',(match[2],)).fetchone();require(match[1]==kind and r and r['mime'].startswith(kind+'/') and (self.media/match[2]).is_file(),'잘못된 파일 참조');return s
            m=DATA.fullmatch(s);require(m and m[1].startswith(kind+'/'),'지원하지 않는 미디어')
            try: b=base64.b64decode(m[2],validate=True)
            except (ValueError,binascii.Error): raise Error(400,'잘못된 파일 인코딩')
            require(0<len(b)<=MAX_FILE and sniff(m[1],b),'파일 형식 또는 크기 오류');digest=hashlib.sha256(b).hexdigest();pending[digest]=(m[1],b);return f'/api/media/{kind}/{digest}'
        d=validate(v['draft'],SCHEMA,media);p=validate(v['public'],SCHEMA,media);require(not p['deleted'],'삭제 자료는 공개할 수 없습니다.')
        for k in KEYS:
            require(p[k]==old['public'][k] or p[k]==d[k] or k=='deleted','공개본은 저장된 작업본에서만 반영할 수 있습니다.')
        for x in d['gallery']+p['gallery']:require(bool(x['images']) and x['cover']<len(x['images']),'갤러리 대표 이미지 오류')
        for x in d['dialogue']+p['dialogue']:require(bool(x['lines']) and (x['kind']=='pair' or all(l['speaker']==x['kind'] for l in x['lines'])),'대화 화자 오류')
        for k in ('gallery','log','archive','calendar','trash','dialogue','music'):
            for doc in (d,p):
                ids=[x['slot' if k=='music' else 'id'] for x in doc[k]];require(len(ids)==len(set(ids)),'중복 ID')
        new={k:v for k,v in pending.items() if not self.db.execute('SELECT 1 FROM media WHERE id=?',(k,)).fetchone()}
        total=self.db.execute('SELECT COALESCE(SUM(size),0) FROM media').fetchone()[0];require(total+sum(len(b) for _,b in new.values())<=MAX_STORAGE,'저장 한도에 도달했습니다.',413)
        # DB transaction: files are immutable content-addressed objects; rollback removes newly created objects.
        created=[]
        try:
            with self.db:
                for digest,(mime,b) in new.items():
                    f=self.media/digest;tmp=f.with_suffix('.tmp');tmp.write_bytes(b);os.replace(tmp,f);created.append(f);self.db.execute('INSERT INTO media VALUES(?,?,?)',(digest,mime,len(b)))
                self.db.execute('UPDATE site SET revision=?,draft=?,public=? WHERE id=1',(old['revision']+1,dumps(d),dumps(p)))
        except Exception:
            for f in created:f.unlink(missing_ok=True)
            raise
        return self.site()
    def public(self):
        r=self.site();p=r['public'];p['deleted']=[];p['dialogue']=[x for x in p['dialogue'] if x['enabled']];return {'revision':r['revision'],'public':p}
    def guest_view(self,r,admin=False,owner=False):
        if r['status']!='public' and not (admin or owner):return None
        allowed=admin or owner or not r['secret'];return dict(id=r['id'],nickname=r['nickname'],body=r['body'] if allowed else None,secret=bool(r['secret']),status=r['status'],reply=r['reply'] if allowed else '',created=r['created'])
    def guest_create(self,v,peer):
        self.throttle(('post',peer),5,60);require(type(v) is dict and set(v)=={'nickname','body','password','secret'});n=v['nickname'];b=v['body'];p=v['password'];require(type(n) is str and 1<=len(n.strip())<=40 and type(b) is str and 1<=len(b.strip())<=2000 and password_ok(p) and type(v['secret']) is bool,'닉네임·본문·10~128자 글 비밀번호를 확인하세요.')
        salt=secrets.token_bytes(16);id=secrets.token_hex(12);status='pending' if self.db.execute('SELECT approval FROM settings').fetchone()[0] else 'public';self.db.execute('INSERT INTO guest VALUES(?,?,?,?,?,?,?,?,?)',(id,n.strip(),b.strip(),int(v['secret']),salt.hex(),password_hash(p,salt),status,'',datetime.now(timezone.utc).isoformat()));self.db.commit();return self.guest_view(self.guest(id),owner=True)
    def guest(self,id):
        r=self.db.execute('SELECT * FROM guest WHERE id=?',(id,)).fetchone();require(r is not None,'글을 찾을 수 없습니다.',404);return r
    def owner(self,id,p,peer):
        self.throttle(('owner',peer),12,300);r=self.guest(id);require(password_ok(p) and hmac.compare_digest(password_hash(p,bytes.fromhex(r['salt'])),r['hash']),'비밀번호가 일치하지 않습니다.',403);return r

class Handler(BaseHTTPRequestHandler):
    server_version='BEIXLocal/1';sys_version=''
    def log_message(self,fmt,*args): pass
    def respond(self,status,data=b'',mime='application/json; charset=utf-8',cookie=None,extra=None):
        if not isinstance(data,bytes):data=dumps(data).encode()
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'self' data: blob:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'")
        if cookie is not None:self.send_header('Set-Cookie',cookie)
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers();self.wfile.write(data)
    def cookie(self):
        try:c=http.cookies.SimpleCookie(self.headers.get('Cookie',''));return c['beix_session'].value if 'beix_session' in c else ''
        except http.cookies.CookieError:return ''
    def body(self):
        require(self.headers.get('X-BEIX-Request')=='1','요청 출처 오류',403);origin=self.headers.get('Origin');require(not origin or origin in self.server.origins,'요청 출처 오류',403)
        require(self.headers.get('Content-Type','').split(';')[0]=='application/json','JSON 필요',415)
        try:n=int(self.headers.get('Content-Length','0'));require(0<n<=MAX_BODY,'요청 크기 초과',413);return json.loads(self.rfile.read(n))
        except (ValueError,UnicodeError):raise Error(400,'JSON 오류')
    def do_GET(self):self.handle_request('GET')
    def do_POST(self):self.handle_request('POST')
    def do_PUT(self):self.handle_request('PUT')
    def handle_request(self,method):
        try:
            require(self.headers.get('Host') in self.server.hosts,'허용되지 않은 호스트',403)
            path=urlsplit(self.path).path;store=self.server.store;token=self.cookie();peer=self.client_address[0]
            v=self.body() if method!='GET' else None
            if method=='GET' and path=='/api/weather':
                q=parse_qs(urlsplit(self.path).query);values=q.get('city',[]);require(len(values)==1 and values[0] in CITIES,'지원하지 않는 도시')
                return self.respond(200,self.server.weather.get(values[0]))
            if path=='/api/admin/dialogue-ai/generate' and method=='POST':
                with store.lock:
                    require(store.session(token),'관리자 인증 필요',401)
                    request=ai.validate_request(v);require(self.server.ai_provider.enabled,'로컬 AI가 미연결 상태입니다.',503)
                    require(self.server.ai_lock.acquire(blocking=False),'이전 생성이 진행 중입니다.',429)
                    try:
                        require(ai.reserve(store.db),'하루 생성 한도에 도달했습니다.',429)
                        config=ai.read_ai(store.db)['config']
                    except Exception:
                        self.server.ai_lock.release();raise
                try:
                    try:lines=ai.validate_lines(self.server.ai_provider.generate(config,request),request['kind'])
                    except (RuntimeError,ValueError,KeyError,TypeError):raise Error(502,'AI 응답이 올바르지 않습니다. 수동 작성 또는 다시 시도하세요.') from None
                    with store.lock:
                        require(store.session(token),'관리자 인증 필요',401)
                        ai.record(store.db,request,lines);remaining=ai.read_ai(store.db)['remaining']
                    return self.respond(200,{'lines':lines,'remaining':remaining})
                finally:self.server.ai_lock.release()
            with store.lock:
                admin=store.session(token);db=store.db
                if method=='GET' and path in ('/','/index.html'):return self.respond(200,self.server.html,'text/html; charset=utf-8')
                if method=='GET' and path=='/api/public/environment':return self.respond(200,store.environment())
                if method=='GET' and path=='/api/public/design':
                    design=read_design(db);return self.respond(200,{'revision':design['revision'],'public':design['public']})
                if method=='GET' and path=='/api/public/site':return self.respond(200,store.public())
                if method=='GET' and path=='/api/session':return self.respond(200,{'authenticated':admin})
                if method=='POST' and path=='/api/login':
                    require(type(v) is dict);t=store.login(v.get('password'),peer);return self.respond(200,{'authenticated':True},cookie='beix_session='+t+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800')
                if method=='POST' and path=='/api/logout':
                    db.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(token.encode()).hexdigest(),));db.commit();return self.respond(200,{'authenticated':False},cookie='beix_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0')
                if path.startswith('/api/admin/'):
                    require(admin,'관리자 인증 필요',401)
                    if path=='/api/admin/dialogue-ai' and method=='GET':return self.respond(200,{**ai.read_ai(db),'enabled':self.server.ai_provider.enabled,'limit':ai.DAILY_LIMIT})
                    if path=='/api/admin/dialogue-ai/prompt' and method=='POST':
                        request=ai.validate_request(v)
                        store.throttle(('dialogue-prompt',peer),30,60)
                        messages=ai.scene_messages(ai.read_ai(db)['config'],request)
                        prompt=messages[0]['content']+'\n\n'+messages[1]['content']
                        return self.respond(200,{'prompt':prompt})
                    if path=='/api/admin/dialogue-ai/import' and method=='POST':
                        require(type(v) is dict and set(v)=={'kind','text'} and v['kind'] in ai.KINDS and type(v['text']) is str and len(v['text'])<=16000,'대사 입력 오류')
                        store.throttle(('dialogue-import',peer),30,60)
                        try:lines=ai.validate_lines(json.loads(v['text']),v['kind'])
                        except (ValueError,TypeError,KeyError):raise Error(400,'JSON 또는 화자/대사 형식을 확인하세요.') from None
                        return self.respond(200,{'lines':lines})
                    if path=='/api/admin/dialogue-ai' and method=='PUT':
                        result=ai.save_config(db,v);require(result is not None,'다른 설정이 저장되었습니다.',409);return self.respond(200,result)
                    if path=='/api/admin/dialogue-ai/history/clear' and method=='POST':
                        require(v=={});require(not self.server.ai_lock.locked(),'생성 중에는 기록을 지울 수 없습니다.',409);ai.clear_history(db);return self.respond(200,{'ok':True})
                    if path=='/api/admin/environment' and method=='PUT':return self.respond(200,store.save_environment(v))
                    if path=='/api/admin/design' and method=='GET':return self.respond(200,read_design(db))
                    if path=='/api/admin/design' and method=='PUT':
                        try:result=save_design(store,v,MAX_STORAGE)
                        except ValueError as e:raise Error(400,str(e)) from None
                        require(result is not None,'다른 디자인 편집본이 저장되었습니다. 다시 불러오세요.',409);return self.respond(200,result)
                    if path=='/api/admin/site' and method=='GET':return self.respond(200,store.site())
                    if path=='/api/admin/site' and method=='PUT':return self.respond(200,store.save(v))
                    if path=='/api/admin/guestbook' and method=='GET':return self.respond(200,{'entries':[store.guest_view(r,True) for r in db.execute('SELECT * FROM guest ORDER BY created DESC LIMIT 500')],'approval':bool(db.execute('SELECT approval FROM settings').fetchone()[0])})
                    if path=='/api/admin/guestbook/settings' and method=='POST':
                        require(type(v) is dict and type(v.get('approval')) is bool);db.execute('UPDATE settings SET approval=? WHERE id=1',(int(v['approval']),));db.commit();return self.respond(200,{'ok':True})
                    if path=='/api/admin/guestbook/moderate' and method=='POST':
                        require(type(v) is dict and type(v.get('id')) is str and v.get('status') in ('public','pending','hidden','deleted') and type(v.get('reply')) is str and len(v['reply'])<=2000);store.guest(v['id']);db.execute('UPDATE guest SET status=?,reply=? WHERE id=?',(v['status'],v['reply'],v['id']));db.commit();return self.respond(200,{'ok':True})
                if method=='GET' and path=='/api/guestbook':
                    try:page=max(0,min(10000,int(parse_qs(urlsplit(self.path).query).get('page',['0'])[0])))
                    except ValueError:raise Error(400,'페이지 오류')
                    entries=db.execute("SELECT * FROM guest WHERE status='public' ORDER BY created DESC LIMIT 11 OFFSET ?",(page*10,)).fetchall();return self.respond(200,{'entries':[store.guest_view(r) for r in entries[:10]],'more':len(entries)>10})
                if method=='POST' and path=='/api/guestbook':return self.respond(201,store.guest_create(v,peer))
                if method=='POST' and path in ('/api/guestbook/read','/api/guestbook/edit','/api/guestbook/delete'):
                    require(type(v) is dict and type(v.get('id')) is str);r=store.owner(v['id'],v.get('password'),peer);require(r['status']!='deleted','삭제된 글',404)
                    if path.endswith('/read'):return self.respond(200,store.guest_view(r,owner=True))
                    if path.endswith('/edit'):
                        require(type(v.get('body')) is str and 1<=len(v['body'].strip())<=2000);db.execute('UPDATE guest SET body=? WHERE id=?',(v['body'].strip(),r['id']))
                    else:db.execute("UPDATE guest SET status='deleted' WHERE id=?",(r['id'],))
                    db.commit();return self.respond(200,{'ok':True})
                match=MEDIA.fullmatch(path)
                if method=='GET' and match:
                    require(admin or path in set(refs(store.public()['public'])) or path in set(refs(read_design(db)['public'])),'파일을 찾을 수 없습니다.',404);r=db.execute('SELECT * FROM media WHERE id=?',(match[2],)).fetchone();require(r and r['mime'].startswith(match[1]+'/'),'파일을 찾을 수 없습니다.',404);data=(store.media/match[2]).read_bytes();size=len(data);requested=self.headers.get('Range')
                    if requested:
                        rg=re.fullmatch(r'bytes=(\d*)-(\d*)',requested)
                        if not rg or not (rg[1] or rg[2]):return self.respond(416,b'',r['mime'],extra={'Content-Range':f'bytes */{size}'})
                        if rg[1]:start=int(rg[1]);end=min(size-1,int(rg[2])) if rg[2] else size-1
                        else:start=max(0,size-int(rg[2]));end=size-1
                        if not 0<=start<=end<size:return self.respond(416,b'',r['mime'],extra={'Content-Range':f'bytes */{size}'})
                        return self.respond(206,data[start:end+1],r['mime'],extra={'Accept-Ranges':'bytes','Content-Range':f'bytes {start}-{end}/{size}'})
                    return self.respond(200,data,r['mime'],extra={'Accept-Ranges':'bytes'})
            raise Error(404,'찾을 수 없습니다.')
        except Error as e:self.respond(e.status,{'error':str(e)})
        except (ValueError,TypeError,KeyError,OverflowError,RecursionError):self.respond(400,{'error':'잘못된 데이터입니다.'})
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception:self.respond(500,{'error':'서버 처리 실패'})

def make_server(store,html,port=4173):
    srv=ThreadingHTTPServer(('127.0.0.1',port),Handler);p=srv.server_port;srv.store=store;srv.weather=WeatherCache();srv.ai_provider=ai.LocalProvider();srv.ai_lock=threading.Lock();srv.html=html;srv.hosts={f'127.0.0.1:{p}',f'localhost:{p}'};srv.origins={'http://'+h for h in srv.hosts};return srv

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=ROOT/'local-data');p.add_argument('--port',type=int,default=4173);p.add_argument('--setup',action='store_true');args=p.parse_args();store=Store(args.data)
    if args.setup:
        a=getpass.getpass('관리자 비밀번호 (10자 이상): ');b=getpass.getpass('다시 입력: ');require(a==b,'일치하지 않습니다.');store.setup(a);print('관리자 초기화 완료');return
    html=(ROOT/'dist/server.html').read_bytes();srv=make_server(store,html,args.port);print(f'Local only: http://127.0.0.1:{srv.server_port}',flush=True);srv.serve_forever()
if __name__=='__main__':main()
