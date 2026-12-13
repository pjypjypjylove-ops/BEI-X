# BEI-X 서버 개발 — 로컬 검증 단계 (2026-12-13)

## 변경 범위
- `server/app.py`: 표준 라이브러리 기반 로컬 HTTP 서버, SQLite 영속 저장, 관리자 비밀번호 scrypt 해시, 서버 세션 및 8시간 만료, HttpOnly/SameSite=Strict 쿠키, 동일 호스트 및 Origin 검사, JSON 변경 요청 헤더 검사, 로그인/방명록 작성/작성자 인증 제한. **127.0.0.1 전용 HTTP 서버**이며 공개 서비스용 TLS/Secure 쿠키, 외부 프록시, 분산 요청 제한은 구현되지 않음.
- `scripts/server_build.py`: 기존 build_app.py를 호출하여 V7 파일 597개를 검증하고 기존 프로그램 위에 서버 연동 레이어를 합성. `dist/server.html` 생성. 기존 `dist/index.html` 로컬 개발본은 보존. 서버 버전에는 BEIX_DEV 테스트 전역 객체와 로컬 편집 전환 버튼이 없음. 원본 PNG와 HTML은 변경하지 않음.
- `src/server_bridge.js`: 관리자 로그인/로그아웃 및 초안/공개본 서버 저장, 서버 revision 충돌 감지, 공개 읽기, 비로그인 방문자 방명록, 작성자 비밀번호 확인 UI, 비밀글/승인/숨김/삭제/관리자 답글. 기존 Room 개인 저장 및 공개 대사 재생 구조 유지. 관리자 AI 생성은 아직 미연결.
- 콘텐츠 필드 allowlist와 입력 한도. 공개 API는 공개본만 반환하며 삭제 자료·미공개 대화 제외. 이미지/음원 data URL은 서버에서 디코딩해 별도 파일에 SHA-256 이름으로 저장, DB에는 참조만 저장. 공개본에서 참조되는 파일만 방문자 열람 허용, 관리자 파일과 별도 접근 검사. 파일당 8MiB, 요청 32MiB, 전체 파일 256MiB 한도. 파일 서명/MIME 검사 및 단일 byte range 지원. 파일 서명 검사만으로 완전한 이미지/음원 디코딩, 악성 파일 탐지, 이미지 치수/썸네일 생성을 보장하지 않는다. 삭제된 첨부의 자동 수거는 미구현.
- `scripts/backup_site.py`: 서버를 중지한 상태에서 DB와 미디어 백업, SHA-256 및 스키마/참조 검사 후 **새 디렉터리**에만 복원. 관리자 비밀번호 해시와 세션 제외. 방명록 작성자 확인용 해시·비밀글·초안은 포함되므로 백업은 개인 보관. 방문자 브라우저 Room 데이터는 별도이며 이 백업에 포함하지 않음. 복원 후 새 관리자 초기화 필요. 관리자 GUI 백업 미연결.

## 실행 (PC/로컬 개발 환경, Python 3.10+ 권장)

```sh
python3 scripts/server_build.py
python3 server/app.py --setup
python3 server/app.py
```

최초 한 번만 --setup을 사용하며 비밀번호는 자신의 터미널에 입력. 채팅·GitHub·소스에 실제 비밀번호를 입력하거나 저장하지 않는다. http://127.0.0.1:4173 접속 후 Settings → 관리자 로그인. 로그인하지 않은 방문자는 게시된 콘텐츠 및 공용 방명록만 이용. 서버 데이터는 기본 `local-data/` 아래(비공개, Git 무시). 같은 서버 주소의 서로 다른 브라우저 프로필에서 공개 데이터가 공유되지만 Room은 기존 브라우저별 독립 저장 방식. 기존 로컬 개발 IndexedDB의 콘텐츠는 자동 이관하지 않으며, 서버에는 빈 콘텐츠로 시작.

백업/복원 (서버를 종료하고 실행, 백업 경로는 저장소 밖 개인 폴더 권장):

```sh
python3 scripts/backup_site.py backup local-data /path/to/private/bei-x-backup.zip
python3 scripts/backup_site.py restore /path/to/private/bei-x-backup.zip local-data-restored
python3 server/app.py --data local-data-restored --setup
python3 server/app.py --data local-data-restored
```

## 실제 검수 결과
- V7 원본 597개 파일 크기/SHA-256 통과, 서버 빌드 및 JS 구문 검사 통과.
- `python3 tests/server_test.py`: 11개 실제 HTTP/SQLite 및 백업 테스트 통과. 모의 DB 아님. 테스트 계정/문구/첨부는 임시 디렉터리에서 생성 후 삭제. 인증·CSRF·로그인 제한·초안/공개 분리·파일 접근 및 range·revision 충돌·입력 검증·비밀글 및 작성자 CRUD·승인/답글·DB 재열기·백업 복원/변조 거부·비공개 경로 차단 검증.
- `BEIX_BRIDGE=1 python3 tests/server_browser.py`: 1280px/390px Chromium의 UI 검사 14개 통과. `Page.goto(http://127.0.0.1:...)`는 ERR_BLOCKED_BY_ADMINISTRATOR. 대신 HTML 직접 주입, 브라우저 fetch를 Python HTTP 중계하여 실제 서버/SQLite에 요청. visitor localStorage/sessionStorage는 모의. 실제 브라우저 쿠키 전달·CSP·동일 출처·미디어 네트워크/재접속 저장은 **미검증**. Python API 테스트에서는 실제 HTTP 쿠키 사용. 제한 없는 환경에서는 `python3 tests/server_browser.py`로 native HTTP 경로 재검사 가능.
- 테스트 로그 `docs/server-api-results.txt`, `docs/server-browser-results.json`. 예전 60개 브라우저 검사와 22개 기본 검사 및 최종 ACCEPTANCE_TESTS 44항목은 별개. 해당 44개 전부 통과했다고 주장하지 않음.

## 미완 및 배포 금지
실제 브라우저 HTTP 통합 및 전체 44개 수용 기준, 서버 공개 배포/HTTPS Secure 세션, 외부 무료 서비스·약관·연령 자격 확인, 파일 검증 강화 및 용량 관리, 서버 스팸 차단 관리 UI, 완전한 종이노트 디자인/페이지 넘김 애니메이션, 관리자 테마/에셋 관리 및 백업 GUI, 날씨 캐시, 관리자 AI adapter, 기존 로컬 콘텐츠 이관, Room 전수 모션/저장/꾸미기 검수, 브라우저별 장기 저장. 이 서버는 로컬 전용으로 구현했으며 공개 인터넷에 노출하지 않는다. 비용 발생·계정 생성·외부 서비스 연결·공개 배포 없음.
