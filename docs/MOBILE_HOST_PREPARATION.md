# BEI-X — 모바일 이용을 위한 서버 이식 준비 (2026-12-18)

목표: 개인 PC를 계속 켜 둘 필요가 없는 운영 구조. 기존 승인 에셋, 프로그램, SQLite, 비공개 작업본·공개본, Room의 브라우저별 저장을 유지한다. 이번 작업은 **호스팅 업체와 독립적인 WSGI 호환 계층 및 모의 HTTPS 검수**이며 실제 클라우드 사이트나 AI 연결이 아니다. 계정 생성, 배포, 데이터 외부 전송 및 유료 전환은 하지 않았다.

## 변경

- `server/hosted.py`: 기존 API와 검증 로직 재사용. 서버 시작에 명시적인 HTTPS 호스트 및 초기화된 영속 데이터 폴더 필요. WSGI 게이트웨이의 신뢰 가능한 HTTPS scheme/Host만 인정하고 임의 forwarded-proto/host를 인정하지 않음. 모든 POST/PUT에 동일 Origin 및 기존 요청 표시 헤더 필요. 로그인/로그아웃 쿠키에 Secure, 기존 HttpOnly/SameSite=Strict 유지. HSTS, 기존 CSP 및 미디어 권한 체크 유지.
- 호스팅용 SQLite 데이터베이스와 미디어는 기존 형식 유지. 별도 rate.sqlite3에 만료 가능한 요청 제한 기록을 유지하여 프로세스 재시작 후에도 제한 유지. 관리자 인증용 기존 DB와 세션은 외부로 보내지 않음. 단일 프로세스만 허용하고 공유 볼륨 잠금 중복 구동 차단. 원본/참고/DB는 HTTP 경로로 제공하지 않음.
- 기존 백업 도구로 로컬 SQLite와 미디어의 이동을 검증. 관리자 해시/세션은 백업에 포함하지 않으므로 복원 후 별도 초기화가 필요하다. 요청 제한 ledger는 백업에 포함하지 않으며 동일 데이터 디렉터리 재시작 시에만 유지된다.
- Dialogue Studio: 상황과 저장한 캐릭터 설정으로 관리자 전용 AI 요청문 작성 → 검토 → 복사 → 사용할 수 있는 AI를 직접 이용해 JSON 작성 → 기존 검수 가져오기 → 작업본 저장 → 명시적 공개. 요청문 작성은 AI 호출, 자동 전송, 자동 공개, 생성 횟수 차감이 아니다. 외부로 보낼 내용은 개인 정보/민감 설정/저작권 자료가 없는지 먼저 확인한다. 기존 수동 입력과 로컬 AI 옵션 유지. 새 호스팅 모드에서는 직접 추론을 기본 비활성화한다.

## 검수

- 빌드: 승인 원본 597개 SHA-256·크기 검증 및 인증 서버 빌드 생성 성공.
- Python 테스트 총 38개 통과: 서버 11, 환경 5, 디자인 4, 대화 4, 기존 클라우드 프로토콜 8, 호스팅 WSGI 6. WSGI 테스트는 HTTPS gateway 환경을 모의 구성하고 WSGI validator 사용. 실제 TLS, 외부 서비스, 클라우드 네트워크를 검증한 것이 아님.
- JavaScript 요청문 UI 상태 테스트 2개 통과: fake DOM/API/clipboard로 명시적 생성, 복사, 변경 시 무효화, 오래된 응답 무시 및 직접 복사 폴백 검증. 실제 화면/브라우저 클립보드 검증은 아님.
- Chromium UI 회귀 검사를 시도했으나 런처가 참조하는 Chromium 실행 바이너리가 환경에 없어 실행되지 않음. 모바일 및 PC 신규 화면 캡처 없음. 기존 브라우저 검증 결과를 이번 결과로 재사용하지 않았다.

## 호스팅 전 남은 작업

WSGI 호환 영속 저장 환경, 단일 프로세스, 신뢰 가능한 HTTPS 및 실제 peer 전달, 안전한 관리자 초기 설정, 데이터 백업, 무료 제한 및 이용 조건을 검토해야 한다. HTTPS gateway가 전달하는 scheme/Host의 신뢰성과 실제 보안 설정 및 모바일 네트워크 전수 확인 필요. 기존 로컬 서버와 같은 데이터 폴더를 동시에 열지 않는다. 임시 디스크, 자동 유료 전환, 공개 파일에 개인 데이터 보관은 금지. 이 모듈은 외부 호스팅 환경으로 향하는 연결 설정이나 배포 설정을 제공하지 않는다. 대사 추론 제공자 역시 이용 가능 여부와 비용 조건이 확인되기 전에는 연결하지 않는다.

- 기존 후보 Cloudflare는 현재 정책에 만 18세 미만 이용 관련 제한이 있으며, 변경 약관(2027-01-15 시행 예정) 및 현지 요건을 확인하기 전에는 진행하지 않는다.
- HTTPS WSGI 환경을 사용하는 호스팅은 아직 확정하지 않았으며, 기존 기술 제안의 Workers/D1 포팅을 완료한 것이 아니다. 월 0원 및 실제 이용 자격 검토가 필요하다.
- 실제 모델의 한국어 말투와 안전성, 실 요청량/무료 상한은 미검증. 실제 생성이 연결되기 전에는 요청문 복사 및 JSON 가져오기만 가능하다.
- Room의 방문자별 로컬 저장 및 나머지 시각·상호작용 미완 항목은 이전 상태 유지.

## 로컬 재현

기존 로컬 실행은 `README.md`대로 유지한다. 새 호스팅 코드에 대해 외부 계정 없이 다음 테스트를 실행할 수 있다.

```sh
python3 scripts/server_build.py
python3 tests/hosted_test.py
node --test tests/dialogue_prompt.test.mjs
python3 tests/server_test.py
python3 tests/environment_test.py
python3 tests/design_test.py
python3 tests/dialogue_ai_test.py
python3 tests/cloud_dialogue_test.py
```

검증 가능한 브라우저가 있는 환경에서 `python3 tests/dialogue_ai_browser.py` 추가 실행. 네이티브 브라우저 네트워킹이 막힌 경우에만 기존 bridge 테스트와 구별해서 실행한다.

공식 조건 확인 (2026-12-18): https://www.cloudflare.com/privacypolicy/ , https://blog.cloudflare.com/terms-and-privacy-policy-update/ , https://www.cloudflare.com/terms-update/
