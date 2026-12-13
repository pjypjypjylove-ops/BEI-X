"""Fixed-slot design settings and bounded PNG validation (stdlib only)."""
import base64, binascii, hashlib, json, os, re, struct, zlib

COLORS={'window':'#e6dfeb','text':'#292638','titlebar':'#77718d','titletext':'#ffffff','accent':'#8675a4'}
FONTS=('default','sans','serif','mono')
SLOTS={'wall':(824,464),'desk_surface':(824,464),'wallpaper':(213,150),
       'standing_books':(75,107),'headphones':(62,76),'sticky_notes':(38,35),'sticky_pink':(30,25),
       'id_x':(41,83),'id_beili':(41,84),'display_tube':(25,79),'right_papers':(75,49),
       'blueprints':(204,79),'mug_left':(65,58),'mug_right':(63,53),'cassette_player':(63,49),
       'sticky_pad':(53,25),'pen_notebook':(148,76),'pen':(69,43),'cassette_stack':(80,55),
       'cassette_upper':(68,24),'mouse_mat':(123,51)}
SLOTS.update({'icon_'+x:(24,24) for x in ('profile','gallery','log','archive','guestbook','music','room','settings','calendar','trash')})
MAX_PNG=2*1024*1024
REF=re.compile(r'^/api/media/image/([a-f0-9]{64})$')

def default_design():return {'colors':{k:'' for k in COLORS},'font':'default','assets':{}}
def require(ok,message='디자인 설정 오류'):
    if not ok:raise ValueError(message)

def png_size(raw):
    # Reject animation, unsupported color formats, CRC errors, excess/truncated data and decompression bombs.
    require(len(raw)<=MAX_PNG and raw.startswith(b'\x89PNG\r\n\x1a\n'),'PNG 파일이 필요합니다.')
    i=8;header=None;pieces=[];ended=False
    while i+12<=len(raw):
        n=struct.unpack_from('>I',raw,i)[0];kind=raw[i+4:i+8];end=i+12+n
        require(end<=len(raw) and zlib.crc32(raw[i+4:end-4])&0xffffffff==struct.unpack_from('>I',raw,end-4)[0],'PNG 손상')
        payload=raw[i+8:end-4];i=end
        if header is None:
            require(kind==b'IHDR' and n==13);header=struct.unpack('>IIBBBBB',payload)
            w,h,depth,color,comp,flt,interlace=header
            require(0<w<=824 and 0<h<=464 and depth==8 and color in (2,6) and (comp,flt,interlace)==(0,0,0),'8비트 RGB/RGBA PNG만 지원합니다.')
        elif kind==b'IDAT':pieces.append(payload)
        elif kind==b'IEND':require(n==0);ended=True;break
        else:require(kind not in (b'IHDR',b'acTL',b'fcTL',b'fdAT') and bool(kind[0]&32),'지원하지 않는 PNG 청크')
    require(header and ended and i==len(raw) and pieces,'PNG 구조 오류')
    w,h,_,color,*_=header;stride=w*(4 if color==6 else 3)+1;size=stride*h
    try:
        d=zlib.decompressobj();data=d.decompress(b''.join(pieces),size+1)
    except zlib.error:raise ValueError('PNG 압축 오류') from None
    require(len(data)==size and d.eof and not d.unused_data and not d.unconsumed_tail and all(data[j]<=4 for j in range(0,size,stride)),'PNG 픽셀 오류')
    return (w,h)

def validate_design(v,resolve):
    require(type(v) is dict and set(v)=={'colors','font','assets'})
    colors=v['colors'];assets=v['assets'];require(type(colors) is dict and set(colors)==set(COLORS) and all(type(c) is str and (not c or re.fullmatch(r'#[0-9a-fA-F]{6}',c)) for c in colors.values()))
    require(type(v['font']) is str and v['font'] in FONTS and type(assets) is dict and set(assets)<=set(SLOTS))
    return {'colors':{k:c.lower() for k,c in colors.items()},'font':v['font'],'assets':{k:resolve(k,x) for k,x in assets.items()}}

def init_design(db):
    db.execute('CREATE TABLE IF NOT EXISTS design(id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, draft TEXT NOT NULL, public TEXT NOT NULL)')
    v=json.dumps(default_design());db.execute('INSERT OR IGNORE INTO design VALUES(1,0,?,?)',(v,v));db.commit()

def read_design(db):
    r=db.execute('SELECT revision,draft,public FROM design WHERE id=1').fetchone()
    return {'revision':r[0],'draft':json.loads(r[1]),'public':json.loads(r[2])}

def save_design(store,request,max_storage):
    require(type(request) is dict and set(request)=={'revision','draft','publish'} and type(request['revision']) is int and type(request['publish']) is bool)
    old=read_design(store.db)
    if request['revision']!=old['revision']:return None
    pending={}
    def resolve(slot,value):
        require(type(value) is str)
        m=REF.fullmatch(value)
        if m:
            row=store.db.execute('SELECT mime,size FROM media WHERE id=?',(m[1],)).fetchone()
            require(row and row[0]=='image/png' and row[1]<=MAX_PNG,'이미지 참조 오류');raw=(store.media/m[1]).read_bytes()
            require(hashlib.sha256(raw).hexdigest()==m[1],'이미지 해시 오류');require(png_size(raw)==SLOTS[slot],'슬롯 규격 오류');return value
        prefix='data:image/png;base64,';require(value.startswith(prefix) and len(value)<=MAX_PNG*4//3+64,'PNG 크기 한도 초과')
        try:raw=base64.b64decode(value[len(prefix):],validate=True)
        except (ValueError,binascii.Error):raise ValueError('PNG 인코딩 오류') from None
        require(png_size(raw)==SLOTS[slot],'슬롯 규격 오류');digest=hashlib.sha256(raw).hexdigest();pending[digest]=raw;return '/api/media/image/'+digest
    draft=validate_design(request['draft'],resolve);public=draft if request['publish'] else old['public']
    new={k:v for k,v in pending.items() if not store.db.execute('SELECT 1 FROM media WHERE id=?',(k,)).fetchone()}
    total=store.db.execute('SELECT COALESCE(SUM(size),0) FROM media').fetchone()[0];require(total+sum(map(len,new.values()))<=max_storage,'저장 한도 초과')
    created=[]
    try:
        with store.db:
            for digest,raw in new.items():
                target=store.media/digest;tmp=target.with_suffix('.tmp');tmp.write_bytes(raw);os.replace(tmp,target);created.append(target);store.db.execute('INSERT INTO media VALUES(?,?,?)',(digest,'image/png',len(raw)))
            store.db.execute('UPDATE design SET revision=?,draft=?,public=? WHERE id=1',(old['revision']+1,json.dumps(draft),json.dumps(public)))
    except Exception:
        for f in created:f.unlink(missing_ok=True)
        raise
    return read_design(store.db)
