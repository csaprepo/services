#!/usr/bin/env python3
"""KISA CSAP 인증서 발급현황 수집기.

외부 패키지 없이 공식 공개 페이지를 순차적으로 조회해 JSON, CSV와
provenance.json을 생성한다. 사이트 구조가 바뀌거나 전체 건수가 맞지 않으면
성공으로 처리하지 않는다.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html.parser
import http.client
import io
import json
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Iterable


SOURCE_URL = "https://isms-p.or.kr/sttus/vrtl/selectVrtlCrtfctList.do"
COLLECTOR_VERSION = "1.0.0"
FIELDNAMES = [
    "provider_name",
    "certificate_number",
    "certification_scope",
    "service_name",
    "service_type",
    "grade",
    "valid_from",
    "valid_until",
    "maintenance_status",
    "source_page",
    "source_url",
    "collected_at",
]


def normalize_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").split())


class CertificateTableParser(html.parser.HTMLParser):
    """Parse only rows in the public certificate table."""

    FIELD_BY_CLASS = {
        "comp_name": "provider_name",
        "auth_number": "certificate_number",
        "auth_range": "certification_scope",
        "validity": "validity",
        "maint_status": "maintenance_status",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, str]] = []
        self._row: dict[str, list[str]] | None = None
        self._field: str | None = None
        self._capture_depth = 0

    @staticmethod
    def _classes(attrs: list[tuple[str, str | None]]) -> set[str]:
        value = next((v for k, v in attrs if k == "class"), None) or ""
        return set(value.split())

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = self._classes(attrs)
        if tag == "tr" and "tr_group" in classes:
            self._row = {}
            self._field = None
            self._capture_depth = 0
            return
        if self._row is None:
            return
        if tag == "td":
            self._field = next(
                (field for css, field in self.FIELD_BY_CLASS.items() if css in classes),
                None,
            )
        elif tag == "div" and self._field and "cont" in classes:
            self._capture_depth = 1
            self._row.setdefault(self._field, [])
        elif self._capture_depth:
            self._capture_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self._row is None:
            return
        if self._capture_depth:
            self._capture_depth -= 1
        if tag == "td":
            self._field = None
            self._capture_depth = 0
        elif tag == "tr":
            row = {key: normalize_text("".join(parts)) for key, parts in self._row.items()}
            if row.get("certificate_number"):
                self.rows.append(row)
            self._row = None
            self._field = None
            self._capture_depth = 0

    def handle_data(self, data: str) -> None:
        if self._row is not None and self._field and self._capture_depth:
            self._row.setdefault(self._field, []).append(data)


TOTAL_RE = re.compile(r"전체\s*<em>\s*([0-9,]+)\s*</em>\s*건", re.IGNORECASE)
PAGE_RE = re.compile(r"페이지\s*([0-9,]+)\s*/\s*([0-9,]+)", re.IGNORECASE)
TYPE_RE = re.compile(r"\s*\(([^()]*(?:IaaS|PaaS|SaaS|DaaS)[^()]*)\)\s*$", re.IGNORECASE)
DATE_RANGE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})\s*~\s*(\d{4}-\d{2}-\d{2})")


def derive_scope_fields(scope: str) -> tuple[str, str | None, str | None]:
    """Return service name, service type and grade from the final scope label."""

    match = TYPE_RE.search(scope)
    if not match:
        return scope, None, None
    label = normalize_text(match.group(1))
    service_name = scope[: match.start()].strip()
    type_match = re.search(r"IaaS|PaaS|SaaS|DaaS", label, re.IGNORECASE)
    service_type = type_match.group(0) if type_match else None
    if service_type:
        canonical = {"iaas": "IaaS", "paas": "PaaS", "saas": "SaaS", "daas": "DaaS"}
        service_type = canonical[service_type.lower()]
    grade_text = label
    if type_match:
        grade_text = normalize_text(label[: type_match.start()] + " " + label[type_match.end() :])
    grade = grade_text or None
    return service_name or scope, service_type, grade


def parse_page(document: str, source_page: str, collected_at: str) -> list[dict[str, object]]:
    parser = CertificateTableParser()
    parser.feed(document)
    records: list[dict[str, object]] = []
    for row in parser.rows:
        scope = row.get("certification_scope", "")
        service_name, service_type, grade = derive_scope_fields(scope)
        validity = row.get("validity", "")
        dates = DATE_RANGE_RE.search(validity)
        records.append(
            {
                "provider_name": row.get("provider_name", ""),
                "certificate_number": row.get("certificate_number", ""),
                "certification_scope": scope,
                "service_name": service_name,
                "service_type": service_type,
                "grade": grade,
                "valid_from": dates.group(1) if dates else None,
                "valid_until": dates.group(2) if dates else None,
                "maintenance_status": row.get("maintenance_status", ""),
                "source_page": source_page,
                "source_url": SOURCE_URL,
                "collected_at": collected_at,
            }
        )
    return records


@dataclass(frozen=True)
class Query:
    year: str = ""
    search_option: str = "0"
    keyword: str = ""

    def params(self, page: int) -> dict[str, str]:
        return {
            "pageIndex": str(page),
            "searchType": "0",
            "searchYear": self.year,
            "searchOption": self.search_option,
            "searchKeyword": self.keyword,
        }


def build_url(query: Query, page: int) -> str:
    return f"{SOURCE_URL}?{urllib.parse.urlencode(query.params(page))}"


def fetch_page(
    opener: urllib.request.OpenerDirector,
    url: str,
    timeout: float,
    retries: int,
) -> str:
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if curl:
        command = [
            curl,
            "--fail",
            "--silent",
            "--show-error",
            "--location",
            "--retry",
            str(max(0, retries - 1)),
            "--retry-all-errors",
            "--connect-timeout",
            str(max(1, int(timeout))),
            "--max-time",
            str(max(1, int(timeout))),
            "-A",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
            "-H",
            "Accept-Language: ko-KR,ko;q=0.9,en;q=0.5",
            url,
        ]
        completed = subprocess.run(
            command,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=(timeout * retries) + 10,
        )
        if completed.returncode != 0:
            detail = completed.stderr.decode("utf-8", errors="replace").strip()
            raise ConnectionError(f"curl failed ({completed.returncode}): {detail}")
        if b"</html>" not in completed.stdout.lower():
            raise ConnectionError("curl returned incomplete HTML")
        return completed.stdout.decode("utf-8", errors="replace")

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
            ),
            "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.5",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Encoding": "identity",
            "Connection": "close",
        },
    )
    for attempt in range(1, retries + 1):
        try:
            with opener.open(request, timeout=timeout) as response:
                chunks: list[bytes] = []
                try:
                    while True:
                        chunk = response.read(64 * 1024)
                        if not chunk:
                            break
                        chunks.append(chunk)
                except http.client.IncompleteRead as exc:
                    if exc.partial:
                        chunks.append(exc.partial)
                except ConnectionResetError:
                    # The server occasionally closes a chunked response without
                    # its terminating chunk. Accept only a visibly complete page.
                    pass
                body = b"".join(chunks)
                if b"</html>" not in body.lower():
                    raise ConnectionError("incomplete HTML response")
                charset = response.headers.get_content_charset() or "utf-8"
                return body.decode(charset, errors="replace")
        except (
            urllib.error.URLError,
            TimeoutError,
            ConnectionError,
            OSError,
            http.client.IncompleteRead,
            ssl.SSLError,
        ):
            if attempt == retries:
                raise
            time.sleep(min(2**attempt, 10))
    raise RuntimeError("unreachable")


def page_metadata(document: str) -> tuple[int, int, int]:
    total = TOTAL_RE.search(document)
    page = PAGE_RE.search(document)
    if not total or not page:
        raise ValueError("전체 건수 또는 페이지 정보를 찾지 못했습니다. 사이트 구조를 확인하세요.")
    return int(total.group(1).replace(",", "")), int(page.group(1)), int(page.group(2))


def collect(
    query: Query,
    timeout: float,
    retries: int,
    delay: float,
    max_pages: int | None = None,
) -> tuple[list[dict[str, object]], dict[str, object], list[tuple[int, str]]]:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    collected_at = datetime.now(timezone.utc).isoformat()
    first_url = build_url(query, 1)
    first_document = fetch_page(opener, first_url, timeout, retries)
    advertised_total, actual_page, total_pages = page_metadata(first_document)
    if actual_page != 1:
        raise ValueError(f"첫 요청이 1페이지를 반환하지 않았습니다: {actual_page}")

    last_page = min(total_pages, max_pages) if max_pages else total_pages
    records = parse_page(first_document, first_url, collected_at)
    raw_pages = [(1, first_document)]
    print(f"페이지 1/{last_page}: {len(records)}건", file=sys.stderr, flush=True)

    for page in range(2, last_page + 1):
        if delay:
            time.sleep(delay)
        url = build_url(query, page)
        document = fetch_page(opener, url, timeout, retries)
        _, returned_page, returned_total_pages = page_metadata(document)
        if returned_page != page or returned_total_pages != total_pages:
            raise ValueError(
                f"페이지 응답 불일치: 요청 {page}, 응답 {returned_page}/{returned_total_pages}"
            )
        page_records = parse_page(document, url, collected_at)
        if not page_records:
            raise ValueError(f"{page}페이지에서 인증현황 행을 찾지 못했습니다.")
        records.extend(page_records)
        raw_pages.append((page, document))
        print(
            f"페이지 {page}/{last_page}: {len(page_records)}건 (누계 {len(records)}건)",
            file=sys.stderr,
            flush=True,
        )

    numbers = [str(item["certificate_number"]) for item in records]
    duplicates = sorted({number for number in numbers if numbers.count(number) > 1})
    if duplicates:
        raise ValueError(f"중복 인증번호가 있습니다: {', '.join(duplicates)}")
    if max_pages is None and len(records) != advertised_total:
        raise ValueError(f"전체 건수 불일치: 화면 {advertised_total}, 수집 {len(records)}")

    provenance = {
        "source_url": SOURCE_URL,
        "collected_at": collected_at,
        "query": {
            "year": query.year or None,
            "search_option": query.search_option,
            "keyword": query.keyword or None,
        },
        "advertised_total": advertised_total,
        "records_collected": len(records),
        "pages_advertised": total_pages,
        "pages_collected": last_page,
        "collector": {
            "name": "collect_services.py",
            "version": COLLECTOR_VERSION,
            "python": platform.python_version(),
        },
    }
    return records, provenance, raw_pages


def atomic_write_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def serialize_outputs(records: list[dict[str, object]]) -> tuple[bytes, bytes]:
    json_bytes = (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    csv_buffer = io.StringIO(newline="")
    writer = csv.DictWriter(csv_buffer, fieldnames=FIELDNAMES, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(records)
    csv_bytes = csv_buffer.getvalue().encode("utf-8-sig")
    return json_bytes, csv_bytes


def write_collection(
    output_dir: Path,
    records: list[dict[str, object]],
    provenance: dict[str, object],
    raw_pages: Iterable[tuple[int, str]],
    snapshot: bool,
    save_raw: bool,
) -> None:
    json_bytes, csv_bytes = serialize_outputs(records)
    provenance = dict(provenance)
    provenance["outputs"] = {
        "services.json": {
            "bytes": len(json_bytes),
            "sha256": hashlib.sha256(json_bytes).hexdigest(),
        },
        "services.csv": {
            "bytes": len(csv_bytes),
            "sha256": hashlib.sha256(csv_bytes).hexdigest(),
        },
    }
    provenance_bytes = (json.dumps(provenance, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    atomic_write_bytes(output_dir / "services.json", json_bytes)
    atomic_write_bytes(output_dir / "services.csv", csv_bytes)
    atomic_write_bytes(output_dir / "provenance.json", provenance_bytes)

    if snapshot:
        date = str(provenance["collected_at"])[:10]
        snapshot_dir = output_dir.parent / "snapshots" / date
        atomic_write_bytes(snapshot_dir / "services.json", json_bytes)
        atomic_write_bytes(snapshot_dir / "services.csv", csv_bytes)
        atomic_write_bytes(snapshot_dir / "provenance.json", provenance_bytes)
        if save_raw:
            for page, document in raw_pages:
                atomic_write_bytes(
                    snapshot_dir / "raw" / f"page-{page:03d}.html",
                    document.encode("utf-8"),
                )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    repository = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="KISA CSAP 인증서 발급현황 수집기")
    parser.add_argument("--output-dir", type=Path, default=repository / "data")
    parser.add_argument("--year", default="", help="인증 연도 필터(예: 2026)")
    parser.add_argument(
        "--search-option",
        choices=("0", "1", "2", "3"),
        default="0",
        help="0 전체, 1 업체명, 2 인증번호, 3 인증범위",
    )
    parser.add_argument("--keyword", default="")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--retries", type=int, default=4)
    parser.add_argument("--delay", type=float, default=1.0, help="페이지 요청 간 대기(초)")
    parser.add_argument("--max-pages", type=int, default=None, help=argparse.SUPPRESS)
    parser.add_argument("--no-snapshot", action="store_true")
    parser.add_argument("--save-raw", action="store_true", help="일자별 스냅샷에 원본 HTML도 보존")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.retries < 1:
        raise SystemExit("--retries는 1 이상이어야 합니다.")
    if args.delay < 0:
        raise SystemExit("--delay는 0 이상이어야 합니다.")
    query = Query(args.year, args.search_option, args.keyword)
    records, provenance, raw_pages = collect(
        query=query,
        timeout=args.timeout,
        retries=args.retries,
        delay=args.delay,
        max_pages=args.max_pages,
    )
    write_collection(
        output_dir=args.output_dir.resolve(),
        records=records,
        provenance=provenance,
        raw_pages=raw_pages,
        snapshot=not args.no_snapshot,
        save_raw=args.save_raw,
    )
    print(
        f"수집 완료: {len(records)}건 / {provenance['pages_collected']}페이지 -> "
        f"{args.output_dir.resolve()}"
    )
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
