# CSAP Services

[KISA CSAP 인증서 발급현황](https://isms-p.or.kr/sttus/vrtl/selectVrtlCrtfctList.do)의 공개 목록을 정규화한 JSON·CSV와 수집기를 제공합니다.

## 실행

Python 외부 패키지는 필요하지 않습니다. 전송에는 시스템 `curl`을 우선 사용하고, 없으면 Python 표준 라이브러리로 대체합니다. 저장소 루트에서 실행하세요.

```powershell
python .\collect_services.py
python .\collect_services.py --year 2026
python .\collect_services.py --search-option 1 --keyword "업체명"
```

기본 실행은 페이지 사이에 1초 대기하고, 전체 페이지의 화면 건수와 실제 수집 건수가 다르면 실패합니다.

## 산출물

- `data/services.json`: 정규화한 전체 목록
- `data/services.csv`: Excel 호환 UTF-8 CSV
- `data/provenance.json`: 원본 URL, 조회 조건, 수집 시각, 건수, SHA-256
- `snapshots/YYYY-MM-DD/`: 실행 일자별 JSON·CSV·출처 메타데이터

원본 HTML까지 보존하려면 `--save-raw`를 사용합니다. 서비스 현황은 수집 시점의 공개 정보이므로 인증 유효성은 공식 페이지에서 최종 확인하세요.

## 테스트

```powershell
python -m unittest discover -s tests -v
```
