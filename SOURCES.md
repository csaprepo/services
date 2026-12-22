# Sources

## CSAP 인증서 발급현황

- 공식 목록: [KISA CSAP 인증서 발급현황](https://www.isms-p.or.kr/sttus/vrtl/selectVrtlCrtfctList.do)
- 확인일: 2026-12-22
- 적용 경로:
  - `data/services.json`
  - `data/services.csv`
  - `data/provenance.json`
- 수집기: 로컬 운영 디렉터리의 `repository-ops/collect_certified_services.py`
- 상태: 수집 시점의 공개 현황

`services.json`과 `services.csv`는 공식 목록의 서비스 속성을 정규화한 최신 산출물입니다. 실제 수집 URL, 수집 시각, 조회 조건, 건수와 출력 파일 SHA-256은 `data/provenance.json`에 기록합니다. 인증 유효성은 공식 목록에서 최종 확인하세요.
