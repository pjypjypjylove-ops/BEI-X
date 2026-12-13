"""Build the authenticated local server variant without altering the V7 baseline or local preview."""
from pathlib import Path
import subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
subprocess.run([sys.executable,str(ROOT/'scripts/build_app.py')],check=True)
s=(ROOT/'dist/index.html').read_text()
s=s.replace('</script><script>/* Shared fixed-city environment settings;', '</script><script>window.BEIX_SERVER_MODE=true;/* Shared fixed-city environment settings;',1)
# Edits target only the new program layer, not original image data or Room.
def replace(old,new):
    global s
    assert s.count(old)==1, f'Expected exactly one match: {old[:90]}'
    s=s.replace(old,new,1)
replace("supported=new Set(['Profile'", "supported=new Set(['Guestbook','Profile'")
replace("({Profile:renderProfile,", "({Guestbook:renderGuestbook,Profile:renderProfile,")
replace("const validImage=s=>typeof s==='string'&&", "const validImage=s=>typeof s==='string'&&(/^\\/api\\/media\\/image\\/[a-f0-9]{64}$/.test(s)||")
replace(".test(s), validAudio=s=>typeof s==='string'&&", ".test(s)), validAudio=s=>typeof s==='string'&&(/^\\/api\\/media\\/audio\\/[a-f0-9]{64}$/.test(s)||")
replace("[A-Za-z0-9+/=]+$/.test(s);\nfunction openDB", "[A-Za-z0-9+/=]+$/.test(s));\nfunction openDB")
start=s.index('async function commit(next){');end=s.index('\nasync function change',start)
s=s[:start]+"async function commit(next){return saveServer(next)}"+s[end:]
start=s.index("note(c,'개발용 로컬 모드입니다.");end=s.index("window.BEIX_ENVIRONMENT?.settings",start)
s=s[:start]+"note(c,'로컬 서버 모드 · 관리자 인증 및 공용 저장');authControls(c);"+s[end:]
replace('모든 작업본을 로컬 공개본에 반영','모든 작업본을 서버 공개본에 반영')
replace('현재 브라우저의 공개본을 변경할까요?','모든 프로그램의 공개본을 변경할까요?')
replace('관리자 삭제 보관함 (로컬)','관리자 삭제 보관함')
replace('Room의 기존 개인 저장은 유지됩니다. 전체 백업·복원과 실제 서버 관리자 인증은 다음 단계입니다.','Room은 방문자별 개인 저장입니다. 서버는 현재 로컬 전용이며 전체 백업·복원은 미구현입니다.')
replace('로컬 관리자 편집 모드에서만 사용할 수 있습니다. 서버 인증은 미연결입니다.','관리자 로그인 후 사용할 수 있습니다.')
replace("note(c,'AI 연결 전 수동 등록 모드. 공개 대화 세트만 Room에서 재생하며 방문자 AI 호출은 0회입니다.');", "note(c,'승인한 공개 대화 세트만 Room에서 재생합니다. 방문자 AI 호출은 0회입니다.');if(viewMode==='draft')dialogueAI(c);")
replace('function editDialogue(c,id){const v=clone(', 'function editDialogue(c,id,seed=null){const v=clone(seed||')
replace('현재 저장은 이 브라우저에 한정됩니다.','서버에 저장되며 공개 반영 전에는 관리자만 접근할 수 있습니다.')
replace("msg(n+' · 로컬 개발본')", "msg(n+' · 로컬 서버')")
start=s.index('(async()=>{try{db=await openDB();');end=s.index('\n})();',start)
s=s[:start]+(ROOT/'src/server_bridge.js').read_text()+'\n'+(ROOT/'src/dialogue_ai.js').read_text()+"\nstartServer();"+s[end:]
# No development-state API is included in this variant.
s=s.replace('</style><style>','</style><style>',1)
s=s.replace('</script></html>','</script><style>.guest-paper{background:#eee7d8;color:#29262c;padding:12px;min-height:95%;font-family:Georgia,serif}.guest-paper h2{letter-spacing:.08em}.guest-paper .muted{color:#5b5356}.guest-entry{padding:12px 4px;border-bottom:1px solid #bdb2a5}.guest-entry p{white-space:pre-wrap;overflow-wrap:anywhere}.guest-paper .panel{background:#e7ddcb;color:#28242a}.guest-paper small{color:#62585a}</style></html>',1)
(ROOT/'dist/server.html').write_text(s,encoding='utf-8');print('Built authenticated server variant')
