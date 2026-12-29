"""Build a public visitor-only preview from verified V7 assets.
No server, real data, credentials, or admin editing are published.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
subprocess.run([sys.executable, str(ROOT/'scripts/build_app.py')], check=True)
source = (ROOT/'dist/index.html').read_text(encoding='utf-8')
start = source.index("note(c,'개발용 로컬 모드입니다.")
end = source.index('window.BEIX_ENVIRONMENT?.settings', start)
source = source[:start] + "note(c,'공개 방문자 미리보기 · Room과 개인 환경 설정은 이 기기에 저장됩니다. 공용 방명록, 관리자 편집, AI 생성은 서버 연결 전입니다.');" + source[end:]
start = source.index('(async()=>{try{db=await openDB();')
end = source.index('})();\n</script>', start)
source = source[:start] + "ready=true;updateTrack();if(supported.has(current))rerender();\n" + source[end:]
source = source.replace('공용 방명록은 서버 인증 및 작성자 비밀번호 검증 구현 후 열립니다.', '공용 방명록은 아직 서버 연결 전입니다. 개인 정보나 비밀번호를 입력하지 마세요.')
assert 'window.BEIX_DEV=' not in source
assert '로컬 편집 모드 시작' not in source
assert '(async()=>{try{db=await openDB();' not in source
target = ROOT/'public-preview'
target.mkdir(exist_ok=True)
(target/'index.html').write_text(source, encoding='utf-8')
(target/'.nojekyll').touch()
print('Visitor-only preview built:', target/'index.html')
