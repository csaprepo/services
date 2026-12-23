# AI Agent Instructions

## Repository purpose

이 저장소는 KISA CSAP 인증서 발급현황의 공개 목록을 정규화하여 JSON과 CSV로 제공한다. 수집 코드가 아니라 최신 데이터 산출물을 배포하는 저장소다.

## Primary data

- `data/services.json`: 인증 서비스 전체 배열
- `data/services.csv`: Excel 호환 UTF-8 CSV
- `data/provenance.json`: 출처, 조회 조건, 수집 시각, 건수와 산출물 SHA-256
- `SOURCES.md`: 공식 인증서 발급현황과 프로젝트 데이터의 관계

## Source of truth

- 이 저장소의 데이터는 수집 시점의 공개 목록을 정규화한 스냅샷이다.
- 현재 인증 유효성과 최신 상태는 `SOURCES.md`가 연결하는 KISA 공식 인증서 발급현황에서 최종 확인한다.
- `provenance.json`의 수집 시각과 조회 조건 없이 데이터의 최신성을 단정하지 않는다.

## Reading and analysis guidance

- JSON은 텍스트 정규식이 아니라 JSON 파서로 읽고, 자동 분석 전 대응 스키마로 검증한다.
- 전체 파일을 분석할 때 `services.json`이 배열이라는 점을 고려한다.
- 서비스명, 업체명, 인증번호, 인증범위, 유형, 등급, 유효기간과 유지상태를 구분한다.
- 동일 업체의 여러 인증이나 동일 서비스의 갱신을 단순 중복으로 제거하지 않는다.
- 결과를 인용할 때 인증번호와 수집 시각을 함께 제시한다.
- 확인된 데이터, 누락된 필드와 해석을 구분하고 데이터에 없는 인증 상태를 추론하지 않는다.

## Schema relationships

- 개별 항목: `csaprepo/schemas/service.schema.json`
- 배열 전체: `csaprepo/schemas/services.schema.json`
- 수집 이력: `csaprepo/schemas/provenance.schema.json`

## Editing guardrails

- `data/`의 파일은 생성 산출물이므로 특별한 사유 없이 직접 편집하지 않는다.
- 갱신할 때 JSON, CSV와 provenance를 같은 실행에서 교체한다.
- 레코드 필드와 인증번호를 임의로 변경하지 않는다.
- 별도 요청 없이 과거 스냅샷을 추가하지 않는다.
- CSV는 배포 산출물이며 Excel 통합문서 원본이 아니다.
- 테스트나 스키마 검증을 통과시키기 위해 생성 데이터를 직접 수정하지 않는다. 수집기, 공식 페이지와 스키마 중 어디에서 불일치가 생겼는지 먼저 확인한다.
- 데이터 구조나 레코드를 바꾸는 작업은 영향받는 필드, 생성 산출물과 스키마를 먼저 제시하고 사용자의 명시적 요청을 확인한다.
- 기존 작업 트리의 관련 없는 사용자 변경사항을 보존한다.

## Instruction scope

- 이 파일에는 지속적으로 적용되는 저장소 전체 규칙만 유지한다.
- 반복되는 갱신·검증 절차는 수집기와 테스트에서 관리한다.
- 하위 폴더의 `AGENTS.md`가 더 구체적인 지침을 제공하면 가까운 지침을 우선한다.

## Validation

- JSON 문법, 배열 구조, 필수 필드, 중복과 총 건수를 확인한다.
- `services.json`과 `provenance.json`을 대응 스키마로 검증한다.
- provenance의 파일 크기와 SHA-256이 실제 JSON·CSV와 일치하는지 확인한다.
- 공식 페이지의 표시 건수와 수집 건수를 비교한다.
- 변경 후 `git diff --check`와 `git status --short`를 확인한다.
