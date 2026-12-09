# 검수 범위 — 최종 ACCEPTANCE_TESTS 44항목 대체 아님

실제 실행한 검사: 원본 597개 크기/SHA-256, JS 구문 검사, 1280×850 및 390×844 Chromium에서 60개 브라우저 상호작용. 새 페이지는 직접 HTML을 주입하고 IndexedDB/localStorage/sessionStorage 모의 구현으로 테스트했다. 실제 사용자 클릭/입력·FileReader·이미지 디코딩·WAV 오디오 재생·Room RAF·대사 말풍선은 브라우저에서 수행했다. 실제 주소 접근이 ERR_BLOCKED_BY_ADMINISTRATOR로 차단되었으므로 브라우저 원본 주소/실제 IndexedDB 저장·재접속·서버 검사는 미검사. 테스트용 이미지와 음원·문구는 제품 기본 콘텐츠에 포함하지 않았다.

- A01: PASS (597개 원본 해시 및 크기)
- A02–A14: PARTIAL / NOT RUN (승인 이미지 보존, 기본 아이콘 및 창 전환, 입장 스킵·실제 WAV 재생 확인; 전체 시각/물리 클릭/마스크/날씨/접근성 미검사)
- A15–A19: PARTIAL (Profile/Gallery 로컬 입력·등록·출력·검색·뷰어, Log/Archive 기본 흐름 확인; 전수 편집 및 디자인/첨부·실제 저장 미검사)
- A20–A21: BLOCKED (공용 Guestbook 서버 없음)
- A22–A23: PARTIAL (윤일·이스터에그 발견 검증, 전체 일정 정책 및 서버 권한 미검사)
- A24–A31: PARTIAL (Room 기본 창·방·Care·24 아이템 및 공동 행동 대사 검증, 전체 모션/가구/아이템/상태 미검사)
- A32: PARTIAL (모의 데이터 복원, 실제 IndexedDB 격리·재접속 미검사)
- A33–A34: BLOCKED/PARTIAL (서버 인증 없음, 로컬 편집만)
- A35: PARTIAL (기존 레이아웃 컨트롤 비활성 및 숨김 확인, 전체 관리자 UI 미검사)
- A36–A40: BLOCKED/PARTIAL (공개 복사 및 수동 대사 순차 재생 확인, 서버 공개 범위·AI·보안·백업 미완)
- A41–A43: BLOCKED/NOT RUN (무료 배포·실제 서버·최종 전수 회귀 미완)
- A44: PARTIAL (로컬 빌드·테스트 코드·현황 문서 있음, 정식 서버·배포 가이드 미완)
