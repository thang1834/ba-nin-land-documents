"""scripts/cham_anh_dien_thoai.py: phone-photo benchmark / per-field RapidOCR scoring (CN-10).

Pure helpers and summarize() only — no OCR, no PDF rendering, fake data. Identifiers and comments are English
(#1045, second batch); the JSON keys, method names (goc/tu_dong/...), printed tables and CLI help asserted here
are the unchanged Vietnamese contracts shared with the benchmark/result files on disk.
"""

import json

import pytest

import cham_anh_dien_thoai as phone_benchmark


@pytest.mark.parametrize(('producer', 'creator', 'expected'), [
    ('Intsig Information Co.,Ltd', '', 'camscanner'),
    ('', 'CamScanner', 'camscanner'),
    ('iOS Quartz PDFContext', '', 'iphone'),
    ('ClearScanner', '', 'iphone'),
    ('Adobe Scan', '', 'iphone'),
    ('MLKit', '', 'android'),
    ('Haru Free PDF Library', '', 'android'),
    ('macOS Quartz PDFContext', '', 'mac'),
    ('Canon iR-ADV scanner', '', ''),
    ('Microsoft Print to PDF', '', ''),
    ('', '', ''),
])
def test_source_group_recognizes_phone_producers(producer, creator, expected):
    assert phone_benchmark._source_group(producer, creator) == expected


def test_normalize_certificate_number():
    assert phone_benchmark._normalize_certificate_number('aa01234567') == 'AA 01234567'
    assert phone_benchmark._normalize_certificate_number(' AA  012345 ') == 'AA 012345'
    assert phone_benchmark._normalize_certificate_number('Q616685') == 'Q 616685'
    for invalid in ('', None, 'không phải mã', 'AA 123', '01234567'):
        assert phone_benchmark._normalize_certificate_number(invalid) == ''


def test_ratio_and_average_seconds():
    assert phone_benchmark._ratio(1, 3) == '1/3 (33 %)'
    assert phone_benchmark._ratio(0, 0) == '—'
    assert phone_benchmark._average_seconds([1.0, 2.0]) == '1.50'
    assert phone_benchmark._average_seconds([]) == '—'


def test_method_result_skipped_auto_falls_back_to_baseline():
    baseline = {'truong': {'C': True}, 'giay': 1.0}
    results = {'goc': baseline, 'tu_dong': {'bo_qua': True}, 'sang': {'truong': {'C': False}, 'giay': 2.0}}
    assert phone_benchmark._method_result(results, 'tu_dong') is baseline
    assert phone_benchmark._method_result(results, 'sang') is results['sang']
    assert phone_benchmark._method_result(results, 'clahe') is None
    assert phone_benchmark._method_result({'tu_dong': {'bo_qua': True}}, 'tu_dong') == {}


def test_outside_project_rejects_project_tree(tmp_path):
    with pytest.raises(SystemExit, match='nằm trong thư mục dự án'):
        phone_benchmark._outside_project(phone_benchmark.PROJECT_ROOT / 'bo_chuan.json')
    with pytest.raises(SystemExit, match='nằm trong thư mục dự án'):
        phone_benchmark._outside_project(phone_benchmark.PROJECT_ROOT)
    outside = tmp_path / 'bo_chuan.json'
    assert phone_benchmark._outside_project(outside) == outside.resolve()


def test_method_and_field_contracts_unchanged():
    # Method names are written into result JSON and passed to ocr.tien_xu_ly; field letters are review-sheet columns.
    assert phone_benchmark.DEFAULT_METHODS == 'goc,tu_dong,sang,keo_gian,clahe,khu_nhieu,lam_net,xoay_thang,phong_to'
    assert phone_benchmark.CERTIFICATE_FIELDS == ('C', 'T', 'U', 'AA', 'H')
    assert phone_benchmark.ID_CARD_FIELDS == ('I', 'J', 'H')


def test_cli_help_keeps_vietnamese_flags_and_epilog(monkeypatch, capsys):
    monkeypatch.setattr('sys.argv', ['cham_anh_dien_thoai.py', '--help'])
    with pytest.raises(SystemExit) as exit_info:
        phone_benchmark.main()
    assert exit_info.value.code == 0
    help_text = capsys.readouterr().out
    assert '--dung THU_MUC_DIA_BAN' in help_text
    assert '--toi-da TOI_DA' in help_text
    assert '--phep PHEP' in help_text
    assert '--tong-hop JSON' in help_text
    assert phone_benchmark.HELP_TEXT in help_text


def _code(correct, confident, present):
    return {'dung': correct, 'chac': confident, 'co': present, 'ly_do': ''}


def _result_pages():
    return [
        {'id': 1, 'nguon': 'iphone', 'loai': 'GCN', 'ly_do': [], 'chi_so': {}, 'giay_chi_so': 0.10, 'cot': ['C', 'T', 'H'],
         'kq': {'goc': {'truong': {'C': True, 'T': True, 'H': False}, 'giay': 1.0, 'ma': _code(True, True, True), 'giay_ma': 0.5},
                'tu_dong': {'bo_qua': True},
                'sang': {'ma': _code(False, True, True), 'giay_ma': 0.7}}},
        {'id': 2, 'nguon': 'camscanner', 'loai': 'GCN', 'ly_do': ['mo'], 'chi_so': {}, 'giay_chi_so': 0.20, 'cot': ['C', 'T', 'U'],
         'kq': {'goc': {'truong': {'C': False, 'T': False, 'U': True}, 'giay': 2.0, 'ma': _code(False, False, True), 'giay_ma': 1.0},
                'tu_dong': {'truong': {'C': True, 'T': True, 'U': True}, 'giay': 3.0, 'ma': _code(True, True, True), 'giay_ma': 1.5},
                'sang': {'truong': {'C': False, 'T': True, 'U': False}, 'giay': 2.5, 'ma': _code(False, False, False), 'giay_ma': 0.9}}},
        {'id': 3, 'nguon': 'android', 'loai': 'GT', 'ly_do': ['toi', 'mo'], 'chi_so': {}, 'giay_chi_so': 0.30, 'cot': ['I', 'J', 'H'],
         'kq': {'goc': {'truong': {'I': True, 'J': False, 'H': True}, 'giay': 1.2},
                'tu_dong': {'truong': {'I': True, 'J': True, 'H': False}, 'giay': 1.8}}},
        {'id': 4, 'nguon': 'mac', 'loai': 'GCN', 'ly_do': [], 'chi_so': {}, 'giay_chi_so': 0.40, 'cot': ['AA', 'H'],
         'kq': {'goc': {'truong': {'AA': False, 'H': True}, 'giay': 0.8},
                'tu_dong': {'bo_qua': True}}},
        {'id': 5, 'nguon': 'iphone', 'loai': 'GCN', 'ly_do': ['nghieng'], 'chi_so': {}, 'giay_chi_so': 0.50, 'cot': ['C'],
         'kq': {'goc': {'truong': {'C': False}, 'giay': 1.1, 'ma': _code(False, False, False), 'giay_ma': 0.6},
                'tu_dong': {'truong': {'C': True}, 'giay': 1.4, 'ma': _code(False, True, True), 'giay_ma': 0.8},
                'sang': {'truong': {'C': True}, 'giay': 1.3, 'ma': _code(True, False, True), 'giay_ma': 0.4}}},
    ]


def test_summarize_prints_field_and_cover_tables(tmp_path, capsys):
    results_path = tmp_path / 'ket_qua.json'
    results_path.write_text(json.dumps(_result_pages(), ensure_ascii=False), encoding='utf-8')
    phone_benchmark.summarize(str(results_path))
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == '# Chấm RapidOCR theo trường — 5 trang ảnh điện thoại'
    assert 'Nguồn: android 1, camscanner 1, iphone 2, mac 1; đo chỉ số 0.30 s/trang' in lines
    # tu_dong on good pages counts as the goc result (bo_qua), so its totals cover all 5 pages
    assert ('| mọi trang (5) | tu_dong | 3/3 (100 %) | 2/2 (100 %) | 1/1 (100 %) | 0/1 (0 %) | 1/3 (33 %) | 1/1 (100 %) '
            '| 1/1 (100 %) | 9/12 (75 %) | 6/12 (50 %) | 1.60 |') in lines
    assert '| xấu: mo (2) | goc | 0/1 (0 %) | 0/1 (0 %) | 1/1 (100 %) | — | 1/1 (100 %) | 1/1 (100 %) | 0/1 (0 %) | 3/6 (50 %) | 3/6 (50 %) | 1.60 |' in lines
    # cover codes: a confident-but-wrong tu_dong code on a bad page counts as auto-set WRONG
    assert '| mọi trang (3) | tu_dong | 2/3 (67 %) | 2/3 (67 %) | 1 | 2 / 2 / 1 | 1.15 |' in lines
    assert '| tốt (1) | sang | 1/1 (100 %) | 1/1 (100 %) | 0 | 1 / 1 / 0 | — |' in lines


def test_summarize_empty_results(tmp_path, capsys):
    results_path = tmp_path / 'ket_qua.json'
    results_path.write_text('[]', encoding='utf-8')
    phone_benchmark.summarize(str(results_path))
    out = capsys.readouterr().out
    assert out.startswith('# Chấm RapidOCR theo trường — 0 trang ảnh điện thoại\n')
    assert 'Nguồn: ; đo chỉ số — s/trang' in out


def test_score_benchmark_resume_skips_finished_pages(tmp_path, capsys):
    benchmark_path = tmp_path / 'bo_chuan.json'
    results_path = tmp_path / 'ket_qua.json'
    benchmark_path.write_text(json.dumps(
        [{'id': page['id'], 'truong': {'C': 'AA 01234567'} if page['id'] in (1, 2, 5) else {'I': 'x'}}
         for page in _result_pages()]), encoding='utf-8')
    results_path.write_text(json.dumps(_result_pages(), ensure_ascii=False), encoding='utf-8')
    before = results_path.read_bytes()
    phone_benchmark.score_benchmark(str(benchmark_path), str(results_path), ['goc', 'tu_dong'], 1, None, False, 1)
    out = capsys.readouterr().out
    assert '· 5 trang (3 bìa), còn 0; phép: goc, tu_dong' in out
    assert results_path.read_bytes() == before
