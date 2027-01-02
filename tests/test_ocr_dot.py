"""Bước 4: --ghi-de chuyển kết quả cũ sang _cu_<thời gian>/ (không xóa, lỗi thì trả lại), --chi-tao-ra-soat chỉ dựng tong_ket.json
khi mọi hồ sơ trong manifest đã có JSON; main() chạy trọn tới dòng tổng kết cuối (OCR từng hồ sơ được thay bằng hàm giả)."""
import importlib
import json
import os
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import config  # noqa: E402


@pytest.fixture(scope='module')
def b4():
    return importlib.import_module('4_ocr_processor')


def test_chuyen_ket_qua_cu(b4, tmp_path):
    td = config.batch_folder('x', batch_dir=tmp_path)
    (td['DOSSIER'] / 'HS1').mkdir(parents=True)
    (td['DOSSIER'] / 'HS1' / 'HS1.json').write_text('{}', encoding='utf-8')
    td['REVIEW'].write_bytes(b'x')
    td['REVIEW_BACKUP'].mkdir(parents=True)
    (td['BATCH'] / 'ra_soat_moi_20261024_101010.xlsx').write_bytes(b'y')
    td['CLASSIFICATION'].mkdir()
    cu = config.old_ocr_result(td)
    assert {p.name for p in cu} == {'ho_so', 'ra_soat.xlsx', 'log', 'ra_soat_moi_20261024_101010.xlsx'}
    cu_dir = b4.convert_result_old(td, cu)
    assert cu_dir.parent == td['BATCH'] and cu_dir.name.startswith('_cu_')
    assert (cu_dir / 'ho_so' / 'HS1' / 'HS1.json').exists() and (cu_dir / 'ra_soat.xlsx').exists() and (cu_dir / 'log' / 'sao_luu_ra_soat').exists()
    assert not td['DOSSIER'].exists() and not td['REVIEW'].exists() and td['CLASSIFICATION'].exists()   # Bước 1 giữ nguyên
    assert config.old_ocr_result(td) == []
    # chuyển dở (một mục không tồn tại → OSError) → trả lại mọi thứ đã chuyển, không để lại thư mục _cu_ rỗng
    td['REVIEW'].write_bytes(b'z')
    with pytest.raises(OSError):
        b4.convert_result_old(td, [td['REVIEW'], td['BATCH'] / 'khong_co'])
    assert td['REVIEW'].exists() and len([p for p in td['BATCH'].iterdir() if p.name.startswith('_cu_')]) == 1


def _manifest(b4, batch, mas):
    from ocr import ingest
    entries = [ingest.ManifestEntry(ten_file=f'{ma}-GCN.pdf', duong_dan=f'{ma}/{ma}-GCN.pdf', ma_ho_so=ma, loai='GCN', trang_thai='ok', so_trang=1)
               for ma in mas]
    batch.mkdir(parents=True, exist_ok=True)
    (batch / 'manifest.json').write_text(json.dumps({'files': ingest.manifest_to_dicts(entries)}), encoding='utf-8')


def _json_ho_so(batch, ma):
    from ocr import review
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}, 'H': 'A'})
    (batch / 'ho_so' / ma).mkdir(parents=True, exist_ok=True)
    (batch / 'ho_so' / ma / f'{ma}.json').write_text(json.dumps({
        'ma_ho_so': ma, 'rows': [r], 'issues': [],
        'documents': [{'file': f'{ma}-GCN.pdf', 'loai': 'GCN', 'pages': [{'page': 1, 'engine': 'combo:x', 'status': 'ok', 'error': ''},
                                                                         {'page': 2, 'engine': 'none', 'status': 'loi', 'error': 'timeout'}]}]}),
        encoding='utf-8')


def test_rebuild_chi_dung_tong_ket_khi_du_ho_so(b4, tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'LOCALITY', 't/p')
    batch = tmp_path / 'dot' / 'd1'
    _manifest(b4, batch, ['HS1', 'HS2'])
    _json_ho_so(batch, 'HS1')
    target, n = b4.rebuild_review(batch)
    assert target.name == 'ra_soat.xlsx' and n == 1
    assert not (batch / 'tong_ket.json').exists()                        # còn HS2 chưa OCR → đợt vẫn dở dang
    _json_ho_so(batch, 'HS2')
    target, n = b4.rebuild_review(batch)
    assert target.name.startswith('ra_soat_moi_') and n == 2
    tk = json.loads((batch / 'tong_ket.json').read_text(encoding='utf-8'))
    assert tk['ho_so'] == 2 and tk['pdf_hop_le'] == 2 and tk['trang_ok'] == 2 and tk['trang_chua_ocr'] == 2 and tk['trang_llm'] == 2
    assert tk['dong_sau_tach'] == 2 and tk['ghi_chu'] and tk['ocr_tong_giay'] == 0


def _pdf_trang(path):
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    with open(path, 'wb') as f:
        w.write(f)


def test_main_chay_tron_den_dong_tong_ket(b4, dia_ban_tam, tmp_path, monkeypatch, capsys):
    """main() đi hết: tiếp nhận thật (PDF trắng), OCR từng hồ sơ bằng hàm giả, ghi ra_soat.xlsx + tong_ket.json rồi in dòng tổng kết
    (phiên Bích Động 24/10/2026 OCR xong 66 hồ sơ nhưng thoát mã 1 vì dòng in cuối dùng biến chưa gán)."""
    from ocr import review
    src = tmp_path / 'nguon'
    for ma, loai in (('HS1', 'GCN'), ('HS1', 'GT'), ('HS2', 'GCN')):
        (src / ma).mkdir(parents=True, exist_ok=True)
        _pdf_trang(src / ma / f'{ma}-{loai}.pdf')

    def ocr_gia(ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract'):
        r = {c: '' for c, _ in review.DATA_COLUMNS}
        r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
                  '_phan_loai': 'Đủ C, D, I, J' if ma == 'HS1' else 'Thiếu D', '_issues': [] if ma == 'HS1' else ['Cột D trống'],
                  '_fields_src': {}, 'H': 'A'})
        st = {k: 0 for k in b4.PAGE_KEYS}
        st.update({'trang_ok': len(docs['GCN']) + len(docs['GT']), 'trang_llm': len(docs['GCN']) + len(docs['GT']), 'giay': 1.0})
        return [r], len(r['_issues']), st

    monkeypatch.setattr(b4, 'process_dossier', ocr_gia)
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'check_connection', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', 'p1', '--dia-ban', 't/p', '--source', str(src), '--engine', 'llm'])
    b4.main()
    out = capsys.readouterr().out
    assert 'HOÀN THÀNH OCR' in out
    assert 'Dòng người–thửa: 2; đủ C/D/I/J: 1; cần bổ sung: 1; có vấn đề phải kiểm: 1' in out
    td = dia_ban_tam.batch_folder('p1')
    assert td['REVIEW'].exists()
    tk = json.loads(td['SUMMARY'].read_text(encoding='utf-8'))
    assert tk['ho_so'] == 2 and tk['pdf_hop_le'] == 3 and tk['dong_sau_tach'] == 2 and tk['du_CDIJ'] == 1 and tk['trang_ok'] == 3


def test_kiem_ket_noi_model_ocr(monkeypatch):
    """llm_ocr.check_connection: OCR chỉ chạy ở máy có 9router (28/10/2026) — không khóa, không kết nối được, khóa sai đều trả (False, lý do);
    endpoint liệt kê model trả 200 thì (True, …). Chỉ gọi GET <base_url>/models, không gửi ảnh."""
    import requests
    from ocr import llm_ocr
    p = {'name': 'combo-9router', 'kind': 'openai', 'base_url': 'http://localhost:20128/v1', 'key_env': ['NINE_ROUTER_API_KEY'], 'model': 'm'}
    monkeypatch.setattr(config, 'LLM_PROVIDERS', [p])
    monkeypatch.delenv('NINE_ROUTER_API_KEY', raising=False)
    assert llm_ocr.check_connection() == (False, 'chưa có khóa NINE_ROUTER_API_KEY')
    monkeypatch.setenv('NINE_ROUTER_API_KEY', 'k')
    goi = []

    def get(url, **kw):
        goi.append((url, kw.get('headers')))
        if dap == 'mat_mang':
            raise requests.ConnectionError('refused')
        return type('R', (), {'status_code': dap, 'iter_content': lambda self, n=1: iter([b'{}']), 'close': lambda self: None})()
    monkeypatch.setattr(llm_ocr.requests, 'get', get)
    dap = 'mat_mang'
    assert llm_ocr.check_connection() == (False, 'không kết nối được http://localhost:20128/v1')
    dap = 401
    assert llm_ocr.check_connection() == (False, 'http://localhost:20128/v1 trả HTTP 401 — khóa sai hoặc không có quyền')
    dap = 200
    assert llm_ocr.check_connection() == (True, 'combo-9router (m @ http://localhost:20128/v1)')
    assert goi[-1] == ('http://localhost:20128/v1/models', {'Authorization': 'Bearer k'})


def test_buoc4_may_khong_goi_duoc_model_dung_truoc_khi_nhan_ho_so(b4, monkeypatch, capsys):
    """Máy không chạy 9router: choose_engine dừng với lời giải thích (OCR chỉ chạy ở máy có 9router) TRƯỚC khi nhận hồ sơ nào — không
    ghi trang "chưa OCR" vào phiên chung; --skip-ocr (kiem_mang=False) không gọi mạng."""
    monkeypatch.setattr(b4.config, 'TESSERACT_ENABLED', False)
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'http://localhost:20128/v1'}])
    goi = []
    monkeypatch.setattr(b4.llm_ocr, 'check_connection', lambda provs=None, timeout=3: goi.append(provs) or (False, 'không kết nối được http://localhost:20128/v1'))
    env = {'tesseract': None, 'tessdata': False}
    with pytest.raises(SystemExit, match='không gọi được model OCR .*OCR chỉ chạy ở máy có 9router'):
        b4.choose_engine('llm', env)
    assert len(goi) == 1
    assert b4.choose_engine('llm', env, check_network=False) == 'llm' and len(goi) == 1 and env['ocr_engine'] == 'llm'


def test_9router_goi_bang_ipv4_khong_localhost():
    """9router chỉ nghe IPv4; trên Windows 'localhost' thử ::1 trước, mất ~2 s mỗi kết nối → lần kiểm 3 s của giao diện báo nhầm
    "không kết nối được" (30/10/2026). Địa chỉ mặc định phải gọi thẳng 127.0.0.1."""
    for p in config.LLM_PROVIDERS:
        assert 'localhost' not in p['base_url'], p['base_url']
