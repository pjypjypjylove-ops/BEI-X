# BEI-X — 클라우드 API 이식 1차 (2026-12-21)

기존 그래픽 / HTML / Room 브라우저 로컬 저장 / Python 서버는 변경하지 않았다.
이 단계는 Node Fetch API + PostgreSQL 저장소 어댑터의 구현 및 모의 테스트이며 Netlify에서 실행되거나 검증된 상태가 아니다.

## 구현된 부분

- `serverless/security.mjs`: 명시적 HTTPS origin, 동일 출처 쓰기 요청 검사, 제한된 JSON 스트림 읽기, Secure/HttpOnly/SameSite=Strict 관리자 세션 쿠키, no-store, CSP, HSTS. 기존 Python scrypt (N=16384, r=8, p=1, dklen=64) 비밀번호 해시와 호환한다.
- `serverless/postgres-store.mjs`: 주입된 서버 측 PostgreSQL pool을 사용한다. 실제 연결은 하지 않는다. 관리자 초기화는 HTTP API가 아닌 오프라인 운영자 전용 메서드로만 제공한다. 세션은 토큰 해시와 만료 시각으로 저장. rate ledger는 해시된 신뢰 가능한 peer 및 aggregate 제한을 트랜잭션과 advisory lock으로 관리.
- `serverless/api.mjs`: 기존 프론트엔드 API 경로 형식을 유지. 관리자의 로그인/로그아웃/세션, 공개·관리자 사이트/디자인 읽기, 환경 읽기/설정 저장, 방명록 쓰기·목록·글 비밀번호 확인·편집·삭제·모더레이션·승인 설정. 공개/비공개 미디어 읽기, 파일 조각/해시 검증 및 단일 Range 요청.
- Dialogue Studio의 관리자 전용 캐릭터 설정·저장·생성 기록 읽기·지우기, 요청문 생성과 수동 JSON 가져오기. 요청문은 외부로 보내지 않고 반환하기만 한다. 직접 생성은 의도적으로 비활성화. 일반 관람용 창작 대화에 적합한 안전한 요청문을 유지한다.
- 지원하지 않는 관리자 쓰기 기능은 성공으로 위장하지 않고 503 반환. 날씨는 실제 외부 호출 없이 명시적인 fallback만 제공.

## 현재 막혀 있는 기능 / 배포 전 요구사항

- 실제 PostgreSQL 인스턴스에서 SQL 실행·schema 적용·동시성 테스트·공식 Netlify DB 연결 검증. 기존 ZIP 이식 결과를 실제 DB로 전달하는 원자적 import는 아직 없음.
- 사이트 및 디자인 쓰기 로직, 신규 미디어 업로드·분할·슬롯 검증·용량 한도·트랜잭션 이식은 아직 없음. 이 서버를 기존 로컬 서버 대신 실행하지 말 것.
- 실시간 날씨, 신뢰 가능한 gateway peer/HTTPS, Netlify 함수/정적 라우팅·전송 크기·무료 credits 예산 검증 및 브라우저 모바일 테스트 필요.
- 실제 외부 AI 자동 생성 제공자를 연결하지 않음. 무료 상한과 연령/이용 자격, 안전성 확인 전에는 수동 초안 작업 흐름만 유지.
- 아직 계정이나 공개 URL 생성, 가입, 결제, 실제 데이터 전송을 수행하지 않았다. 일반 호스팅 약관/국내 이용 요건 확인과 배포 별도 요청 전에는 진행하지 않는다. 사용자에게 지금은 비밀번호, API 키, 카드정보 또는 가입을 요구하지 않는다.

## 검수

`node --test tests/serverless_api.test.mjs`: 신규 13개 통과. Python으로 계산한 테스트용 Unicode scrypt 해시와 호환, origin/JSON/크기 검사, 세션 쿠키, 비공개 작업본 및 방명록 마스킹, 관리자 권한, 글 CRUD 요청 검증, 미디어 범위·변조 거절, 수동 AI 요청문/가져오기, DB adapter의 transaction/rollback/release, rate-lock 및 hashed-peer SQL 호출 검증.
모의 store/pool을 사용하므로 실제 PostgreSQL 쿼리 결과 및 트랜잭션 동시성이 검증된 것은 아니다.
