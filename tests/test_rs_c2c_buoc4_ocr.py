"""Rà soát C2c — Bước 0 / Bước 4 luồng OCR (không gọi 9router, OCR từng hồ sơ thay bằng hàm giả; dữ liệu đều bịa).

T8-901  Bước 0 --luong ocr nêu tên PDF hỏng: PDF pypdf không đọc được, và PDF pypdf đọc được mà pdfium (Bước 4 dựng ảnh trang) không
        mở được — trước 29/10/2026 cả hai kết thúc '✅ Không có lỗi chặn'. Tiếp nhận Bước 4 (ingest.inspect_pdf) dùng cùng phép kiểm nên
        PDF pdfium không mở được thành 'loi', không làm dừng phiên.
T3-206 / T8-201  Bước 4 tat-ca: một hồ sơ ném lỗi không dừng cả phiên — dòng ✗, OCR tiếp hồ sơ khác, vẫn ghi ra_soat.xlsx +
        tong_ket.json (khóa ho_so_loi, một dòng "Chưa OCR xong" cho hồ sơ lỗi), thoát mã 1.
T8-902  Bước 4 --skip-ocr không in 'ảnh giấy tờ được gửi ra ngoài máy'.
"""

import concurrent.futures
import io
import json
import sys

import openpyxl
import pytest
from PIL import Image

from conftest import load_script
from ocr import ingest, review
from test_ocr_dot import _pdf_trang


@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')


# ---------------------------------------------------------------- T8-901: Bước 0 nêu tên PDF hỏng
def _pdf_hop_le():
    buf = io.BytesIO()
    Image.new('RGB', (200, 300), 'white').save(buf, format='PDF', resolution=72)
    return buf.getvalue()


HONG = {
    'rac': lambda: bytes(range(256)) * 16,             # bytes rác: pypdf không đọc được
    'pdx': lambda: b'%PDX' + _pdf_hop_le()[4:],        # 4 byte đầu hỏng: pypdf đọc được 1 trang, pdfium không mở
}


@pytest.fixture
def kt(dia_ban_tam, monkeypatch):
    """0_kiem_tra trên địa bàn tạm t/p; máy giả không khóa OCR, Tesseract tắt, không LibreOffice (như tests/test_kiem_tra.py)."""
    from ocr import llm_ocr
    monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
    monkeypatch.setattr(dia_ban_tam, 'TESSERACT_ENABLED', False)
    monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
    return load_script('0_kiem_tra.py')


def _bo(tmp_path, loai):
    src = tmp_path / 'bo'
    src.mkdir()
    (src / 'HS 1-GCN.pdf').write_bytes(_pdf_hop_le())
    (src / 'HS 2-GCN.pdf').write_bytes(HONG[loai]())
    return src


@pytest.mark.parametrize('loai', ['rac', 'pdx'])
def test_t8_901_buoc0_neu_ten_pdf_hong(kt, tmp_path, capsys, loai):
    """Bước 0 (trả lời 'đầu vào đúng chưa' trước khi tốn thời gian OCR) nêu tên PDF mà Bước 4 sẽ ghi lỗi, không tính mã hồ sơ của nó."""
    kt.main(['--luong', 'ocr', '--incoming', str(_bo(tmp_path, loai)), '--dot', 'd1', '--dia-ban', 't/p'])
    out = capsys.readouterr().out
    assert 'HS 2-GCN.pdf' in out, out
    assert '1 PDF không mở được' in out and '1 mã hồ sơ' in out, out


def test_t8_901_tiep_nhan_buoc4_pdf_pdfium_khong_mo_la_loi(tmp_path):
    """Ca 'pdx': extract.render_pdf (pdfium) vẫn ném lỗi như lần chạy sống, nhưng tiếp nhận (ingest.inspect_pdf, pypdf + pdfium) đánh
    'loi' ngay — Bước 4 ghi lý do vào manifest / tab file bỏ qua và OCR tiếp hồ sơ khác (trước đây inspect_pdf trả (1, ''))."""
    from ocr import extract
    src = _bo(tmp_path, 'pdx')
    with pytest.raises(Exception, match='Failed to load document'):
        extract.render_pdf(src / 'HS 2-GCN.pdf', tmp_path / 'anh')
    so_trang, loi = ingest.inspect_pdf(src / 'HS 2-GCN.pdf')
    assert so_trang == 0 and loi.startswith('PDF lỗi'), (so_trang, loi)
    assert ingest.inspect_pdf(src / 'HS 1-GCN.pdf') == (1, '')


# ---------------------------------------------------------------- T3-206 / T8-201: một hồ sơ lỗi không dừng cả phiên
def _dong(ma):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}, 'H': 'A'})
    return r


def _ocr_gia(b4, hong=()):
    """Như process_ho_so: ghi <Mã>.json vào ho_so/<Mã>/, trả (dòng, số vấn đề, thống kê); hồ sơ trong `hong` ném lỗi (pdfium / ảnh
    hỏng / lỗi lập trình)."""
    def ocr(ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract'):
        if ma in hong:
            raise RuntimeError(f'pdfium: không đọc được {ma}-GCN.pdf (lỗi giả)')
        d = ingest.thu_muc_ho_so_ket_qua(out_dir, ma)
        d.mkdir(parents=True, exist_ok=True)
        r = _dong(ma)
        (d / f'{ingest.safe_stem(ma)}.json').write_text(
            json.dumps({'ma_ho_so': ma, 'documents': [], 'rows': [r], 'issues': []}, ensure_ascii=False), encoding='utf-8')
        st = {k: 0 for k in b4.TRANG_KEYS}
        st.update({'trang_ok': 1, 'trang_llm': 1, 'giay': 0.1})
        return [r], len(r['_issues']), st
    return ocr


def _chuan_bi(b4, monkeypatch, hong=(), workers=1):
    monkeypatch.setattr(b4, 'process_ho_so', _ocr_gia(b4, hong))
    if workers > 1:
        monkeypatch.setattr(b4, 'ProcessPoolExecutor', concurrent.futures.ThreadPoolExecutor)   # hàm giả chạy trong luồng, vẫn qua fut.result()
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng


def _nguon(tmp_path, mas):
    src = tmp_path / 'nguon'
    for ma in mas:
        (src / ma).mkdir(parents=True, exist_ok=True)
        _pdf_trang(src / ma / f'{ma}-GCN.pdf')
    return src


def _chay(b4, monkeypatch, *tham_so, dot='p1'):
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', dot, '--dia-ban', 't/p', '--engine', 'llm', *tham_so])
    b4.main()


def _dong_bang(p):
    ws = openpyxl.load_workbook(p)[review.SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1]) if c.value}
    return [{k: r[i] for k, i in hm.items()} for r in ws.iter_rows(min_row=2, values_only=True) if any(v not in (None, '') for v in r)]


@pytest.mark.parametrize('workers', [1, 2])
def test_t3_206_mot_ho_so_loi_dung_ca_buoc_4_va_chan_lan_chay_sau(b4, dia_ban_tam, tmp_path, monkeypatch, capsys, workers):
    """T3-206 (4_ocr_processor.py vòng tat-ca): 3 hồ sơ, HS02 ném lỗi. ĐÚNG mong đợi (như vong_nhan_viec của phiên nhiều máy — 'một hồ sơ
    lỗi không dừng cả vòng'): dòng ✗ nêu HS02, hai hồ sơ kia vẫn có ra_soat.xlsx + tong_ket.json; tong_ket ghi hồ sơ lỗi; thoát mã 1 (như
    --tham-gia khi có hồ sơ lỗi). Test của hunter đòi main() không ném gì — sửa thành: chỉ được ném SystemExit mã 1 SAU khi đã ghi đủ."""
    _chuan_bi(b4, monkeypatch, {'HS02'}, workers)
    src = _nguon(tmp_path, ['HS01', 'HS02', 'HS03'])
    td = dia_ban_tam.thu_muc_dot('p1')
    loi = None
    try:
        _chay(b4, monkeypatch, '--source', str(src), '--khong-sap-xep', '--workers', str(workers))
    except BaseException as e:  # noqa: BLE001 — ghi lại để báo trong assert
        loi = e
    out = capsys.readouterr().out
    assert isinstance(loi, SystemExit) and loi.code not in (0, None), f'phải thoát mã 1 sau khi ghi đủ; lỗi lọt khỏi main(): {loi!r}'
    assert 'HS02' in str(loi.code), loi.code
    assert td['RA_SOAT'].exists() and td['TONG_KET'].exists(), (td['RA_SOAT'].exists(), td['TONG_KET'].exists())
    tk = json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
    assert list(tk['ho_so_loi']) == ['HS02'] and 'pdfium' in tk['ho_so_loi']['HS02'], tk.get('ho_so_loi')
    assert '✗' in out and 'HS02' in out


@pytest.mark.parametrize('workers', [1, 2])
def test_t8_201_mot_ho_so_nem_loi_khong_lam_mat_ca_phien(b4, dia_ban_tam, tmp_path, monkeypatch, capsys, workers):
    """T8-201: hồ sơ thứ 2/3 ném lỗi ở chế độ tat-ca. ĐÚNG mong đợi: ✗ cho hồ sơ đó, OCR tiếp hồ sơ còn lại, vẫn ghi ra_soat.xlsx +
    tong_ket.json, hồ sơ lỗi có một dòng 'Chưa OCR xong' trong bảng rà soát (như trang chưa OCR) để Bước 5 không lặng lẽ bỏ nó."""
    _chuan_bi(b4, monkeypatch, {'HS2'}, workers)
    src = _nguon(tmp_path, ['HS1', 'HS2', 'HS3'])
    td = dia_ban_tam.thu_muc_dot('p1')
    loi = None
    try:
        _chay(b4, monkeypatch, '--source', str(src), '--workers', str(workers))
    except BaseException as e:  # noqa: BLE001
        loi = e
    out = capsys.readouterr().out
    assert td['TONG_KET'].exists() and td['RA_SOAT'].exists(), f'phiên không có tong_ket.json / ra_soat.xlsx; lỗi lọt khỏi main(): {loi!r}'
    assert (td['HO_SO'] / 'HS3' / 'HS3.json').exists(), 'hồ sơ sau hồ sơ lỗi không được OCR'
    assert '✗' in out and 'HS2' in out
    dong = {d['ID dòng']: d for d in _dong_bang(td['RA_SOAT'])}
    assert set(dong) == {'HS1#1', 'HS2#1', 'HS3#1'}, list(dong)
    assert dong['HS2#1']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong' and 'pdfium' in dong['HS2#1']['Vấn đề tự phát hiện']
    assert '1 HỒ SƠ LỖI' in out


def test_t8_201_sau_ho_so_loi_chi_tao_lai_bang_giu_dong_va_chay_lai_ho_so_bang_ma_moi(b4, dia_ban_tam, tmp_path, monkeypatch, capsys):
    """Trước 29/10/2026 (chứng cứ của hunter): sau khi vỡ giữa chừng chỉ còn --ghi-de OCR lại TẤT CẢ. Nay: phiên có đủ bảng + tổng kết nên
    chạy lại cùng mã vẫn bị chặn đúng ('Đã có kết quả OCR'); 'Chỉ tạo lại bảng rà soát' giữ dòng 'Chưa OCR xong' của hồ sơ lỗi (đọc từ
    tong_ket.ho_so_loi); hồ sơ lỗi chạy lại riêng bằng mã phiên mới mà không OCR lại hồ sơ đã xong."""
    _chuan_bi(b4, monkeypatch, {'HS2'})
    src = _nguon(tmp_path, ['HS1', 'HS2', 'HS3'])
    td = dia_ban_tam.thu_muc_dot('p1')
    with pytest.raises(SystemExit):
        _chay(b4, monkeypatch, '--source', str(src))
    with pytest.raises(SystemExit, match=r'Đã có kết quả OCR cho phiên p1'):
        _chay(b4, monkeypatch, '--source', str(src))
    capsys.readouterr()
    _chay(b4, monkeypatch, '--chi-tao-ra-soat')
    moi = next(td['DOT'].glob('ra_soat_moi_*.xlsx'))
    dong = {d['ID dòng']: d for d in _dong_bang(moi)}
    assert set(dong) == {'HS1#1', 'HS2#1', 'HS3#1'} and dong['HS2#1']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong', list(dong)
    _chuan_bi(b4, monkeypatch)                                           # lần sau HS2 đọc được
    goi, goc = [], b4.process_ho_so
    monkeypatch.setattr(b4, 'process_ho_so', lambda ma, *a, **k: goi.append(ma) or goc(ma, *a, **k))
    _chay(b4, monkeypatch, '--source', str(_nguon(tmp_path / 'lai', ['HS2'])), dot='p1_lai')
    assert goi == ['HS2'] and dia_ban_tam.thu_muc_dot('p1_lai')['TONG_KET'].exists()


# ---------------------------------------------------------------- T8-902: --skip-ocr không báo gửi ảnh ra ngoài
def test_t8_902_skip_ocr_khong_bao_gui_anh_ra_ngoai(dia_ban_tam, monkeypatch, capsys):
    """main() gọi chon_engine(args.engine, env, kiem_mang=not args.skip_ocr): với --skip-ocr không trang nào được gửi đi."""
    b4 = load_script('4_ocr_processor.py')
    monkeypatch.setattr(b4.config, 'TESSERACT_ENABLED', False)
    monkeypatch.setattr(b4.llm_ocr, 'available_providers',
                        lambda: [{'name': 'combo-9router', 'model': 'bat-lin', 'base_url': 'http://localhost:20128/v1'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (False, 'không kết nối được'))
    assert b4.chon_engine('llm', {'tesseract': None, 'tessdata': False}, kiem_mang=False) == 'llm'
    out = capsys.readouterr().out
    assert 'gửi ra ngoài máy' not in out and '--skip-ocr' in out, out
