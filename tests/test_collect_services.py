import importlib.util
import pathlib
import sys
import unittest


MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "collect_services.py"
SPEC = importlib.util.spec_from_file_location("collect_services", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


SAMPLE = """
<div><p>전체<em>1</em>건</p><span>페이지 1 / 1</span></div>
<table><tbody><tr class="tr_group">
<td class="comp_name"><div class="tit">업체(기관)명</div><div class="cont"><img src="x">(주)테스트</div></td>
<td class="auth_number"><div class="tit">인증번호</div><div class="cont">CSAP-2026-001호</div></td>
<td class="auth_range"><div class="tit">인증범위</div><div class="cont">테스트 서비스 (SaaS 간편등급)</div></td>
<td class="validity"><div class="tit">유효기간</div><div class="cont">2026-01-01 ~ 2031-12-31</div></td>
<td class="maint_status"><div class="tit">유지여부</div><div class="cont blue">유지</div></td>
</tr></tbody></table>
"""


class CollectorTests(unittest.TestCase):
    def test_page_metadata(self):
        self.assertEqual(MODULE.page_metadata(SAMPLE), (1, 1, 1))

    def test_parse_page(self):
        rows = MODULE.parse_page(SAMPLE, "https://example.test?pageIndex=1", "2026-01-01T00:00:00+00:00")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["provider_name"], "(주)테스트")
        self.assertEqual(row["service_name"], "테스트 서비스")
        self.assertEqual(row["service_type"], "SaaS")
        self.assertEqual(row["grade"], "간편등급")
        self.assertEqual(row["valid_from"], "2026-01-01")
        self.assertEqual(row["valid_until"], "2031-12-31")

    def test_scope_without_label_is_preserved(self):
        self.assertEqual(
            MODULE.derive_scope_fields("레이블 없는 범위"),
            ("레이블 없는 범위", None, None),
        )


if __name__ == "__main__":
    unittest.main()
