# CSAP Services

[KISA CSAP 인증서 발급현황](https://isms-p.or.kr/sttus/vrtl/selectVrtlCrtfctList.do)의 공개 목록을 정규화한 데이터 전용 저장소입니다. 이 저장소에는 Python 수집 코드를 포함하지 않습니다.

## 산출물

- `data/services.json`: 정규화한 전체 목록
- `data/services.csv`: Excel 호환 UTF-8 CSV
- `data/provenance.json`: 원본 URL, 조회 조건, 수집 시각, 건수, SHA-256
- [`SOURCES.md`](SOURCES.md): 공식 인증서 발급현황과 수집 데이터의 관계

`services.json`과 `services.csv`에는 서비스 자체 속성만 저장합니다. 원본 URL과 수집 시각 같은 수집 이력은 `provenance.json`에서 별도로 관리합니다.

수집할 때마다 `data/`의 최신 파일을 원자적으로 교체합니다. 별도 스냅샷은 생성하지 않습니다. 서비스 현황은 수집 시점의 공개 정보이므로 인증 유효성은 공식 페이지에서 최종 확인하세요.

## 데이터 갱신

수집기와 테스트는 같은 상위 폴더의 로컬 운영 디렉터리 `repository-ops`에서 관리합니다. 아래 명령은 결과를 이 저장소의 `data/`에 직접 저장합니다.

```powershell
cd 'C:\Users\admin\myRepo\csapmaster\CSAP Github Repository\repository-ops'
python .\collect_certified_services.py
```
