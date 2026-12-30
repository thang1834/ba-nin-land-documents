"""Kiểm thử Bước 0 (scripts/0_kiem_tra.py) theo luồng: --luong excel chỉ kiểm Excel (không đòi khóa OCR), --luong ocr chỉ kiểm hồ sơ quét,
không --luong kiểm cả hai như trước. Gọi main([...]) trong tiến trình trên địa bàn tạm t/p, Excel TDP giả (make_tdp) và PDF giả một trang trắng."""

import pytest

from conftest import load_script
from test_stage1 import make_tdp


@pytest.fixture
def kt(dia_ban_tam, monkeypatch):
    """Module 0_kiem_tra trên địa bàn tạm t/p; máy giả không có khóa OCR, Tesseract tắt, LibreOffice chưa cài (như máy thật 22/10/2026)."""
    from ocr import llm_ocr
    monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
    monkeypatch.setattr(dia_ban_tam, 'TESSERACT_ENABLED', False)
    monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
    return load_script('0_kiem_tra.py')


def co_khoa(monkeypatch):
    from ocr import llm_ocr
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [{'name': 'x', 'model': 'm'}])
    monkeypatch.setattr(llm_ocr, 'check_connection', lambda provs=None, timeout=3: (True, 'x (m)'))      # 9router trả lời


def excel_gia(tmp_path):
    p = tmp_path / 'TDP_moi.xlsx'
    make_tdp(p, [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, 'B', 'y', 200, 'LUC', None)])
    return p


def ho_so_gia(tmp_path):
    """Bộ hồ sơ quét: một hồ sơ đủ GCN+GT, mỗi PDF một trang trắng (PDF không mở được thì Bước 0 cảnh báo và không tính mã hồ sơ —
    tests/test_rs_cac_buoc.py::TestC2cBuoc4Ocr)."""
    from test_ocr_dot import _pdf_trang
    src = tmp_path / 'bo'
    (src / 'AB 1').mkdir(parents=True)
    for loai in ('GCN', 'GT'):
        _pdf_trang(src / 'AB 1' / f'AB 1-{loai}.pdf')
    return src


def chay(kt, capsys, *argv):
    """main() với --dia-ban t/p; trả stdout. Lỗi chặn → SystemExit(1) để pytest.raises bắt."""
    kt.main([*argv, '--dia-ban', 't/p'])
    return capsys.readouterr().out


def chay_loi(kt, capsys, *argv):
    with pytest.raises(SystemExit) as e:
        chay(kt, capsys, *argv)
    assert e.value.code == 1
    return capsys.readouterr().out


def test_help_co_luong(kt, capsys):
    with pytest.raises(SystemExit) as e:
        kt.main(['--help'])
    assert e.value.code == 0
    out = ' '.join(capsys.readouterr().out.split())           # argparse ngắt dòng theo bề rộng terminal → gom khoảng trắng rồi so
    assert '--luong {excel,ocr}' in out and 'excel = Bước 1→2' in out and 'ocr = Bước 4→5' in out


def test_luong_excel_thieu_moi_la_loi_chan(kt, capsys):
    out = chay_loi(kt, capsys, '--luong', 'excel', '--dot', 'd1')
    assert '✗ --moi: bắt buộc cho luồng Excel' in out
    assert '1 lỗi phải sửa' in out


def test_luong_excel_khong_can_khoa_ocr(kt, dia_ban_tam, tmp_path, capsys):
    out = chay(kt, capsys, '--luong', 'excel', '--moi', str(excel_gia(tmp_path)), '--dot', 'd1')      # không SystemExit: mã thoát 0
    assert 'BƯỚC 0: KIỂM TRA TRƯỚC KHI CHẠY — LUỒNG EXCEL ĐẤT ĐAI (Bước 1 → 2)' in out
    assert '[1] Công cụ' in out and '[2] Excel đầu vào Bước 1' in out and '[4] Đầu ra' in out
    assert '[3]' not in out and '[3a]' not in out
    assert 'Khóa OCR' not in out and 'Tesseract' not in out and 'NINE_ROUTER_API_KEY' not in out
    assert '⚠ LibreOffice: chưa cài (không đọc được .xls)' in out
    assert '✓ --moi: sheet "Đông Lương", 2 dòng' in out
    assert '⚠ --cu: không truyền' in out and '⚠ --da-xu-ly: không truyền' in out
    assert '✓ Mã phiên "d1": chưa dùng' in out and 'Sổ theo dõi: chưa có' in out and 'Phiên đã có' in out
    assert '✅ Không có lỗi chặn' in out
    assert dia_ban_tam.LOCALITY == 't/p'


def test_luong_excel_bo_qua_incoming_sap_xep(kt, tmp_path, capsys):
    out = chay(kt, capsys, '--luong', 'excel', '--moi', str(excel_gia(tmp_path)), '--dot', 'd1', '--incoming', 'x', '--sap-xep')
    assert '⚠ --incoming/--sap-xep không thuộc luồng Excel → bỏ qua' in out
    assert '[3]' not in out and '[3a]' not in out and 'không thấy x' not in out


def test_luong_ocr_can_khoa_ocr(kt, tmp_path, monkeypatch, capsys):
    """Máy không gọi được model OCR (không khóa / 9router không chạy) chỉ CẢNH BÁO, không chặn: OCR chỉ chạy ở máy có 9router
    (28/10/2026), máy khác vẫn kiểm hồ sơ quét để tiếp nhận; Bước 4 tự từ chối OCR ở máy đó."""
    from ocr import llm_ocr
    src = ho_so_gia(tmp_path)
    out = chay(kt, capsys, '--luong', 'ocr', '--incoming', str(src), '--dot', 'd1')
    assert '⚠ Máy này không gọi được model OCR (không có khóa NINE_ROUTER_API_KEY)' in out and 'chỉ chạy ở máy có 9router' in out
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [{'name': 'x', 'model': 'm'}])
    monkeypatch.setattr(llm_ocr, 'check_connection', lambda provs=None, timeout=3: (False, 'không kết nối được http://localhost:20128/v1'))
    out = chay(kt, capsys, '--luong', 'ocr', '--incoming', str(src), '--dot', 'd1')
    assert '⚠ Máy này không gọi được model OCR (không kết nối được http://localhost:20128/v1)' in out
    co_khoa(monkeypatch)
    out = chay(kt, capsys, '--luong', 'ocr', '--incoming', str(src), '--dot', 'd1')
    assert 'BƯỚC 0: KIỂM TRA TRƯỚC KHI CHẠY — LUỒNG HỒ SƠ QUÉT (Bước 4 → 5)' in out
    assert '[1] Công cụ' in out and '[3] Hồ sơ quét đầu vào Bước 4' in out and '[4] Đầu ra' in out
    assert '[2]' not in out and '--moi' not in out
    assert '✓ Khóa OCR LLM: x (m)' in out
    assert '✓ Hồ sơ quét: 2 PDF, 0 ZIP, 1 mã hồ sơ (1 đủ GCN+GT, 0 thiếu một loại)' in out
    assert '✓ Mã phiên "d1": chưa có kết quả OCR' in out
    assert 'Sổ theo dõi' not in out                      # chỉ có nghĩa với Bước 2
    assert '✅ Không có lỗi chặn' in out


def test_luong_ocr_thieu_incoming_va_bo_qua_excel(kt, tmp_path, monkeypatch, capsys):
    co_khoa(monkeypatch)
    out = chay_loi(kt, capsys, '--luong', 'ocr', '--moi', str(excel_gia(tmp_path)), '--dot', 'd1')
    assert '✗ --incoming: bắt buộc cho luồng hồ sơ quét (thư mục bộ hồ sơ hoặc file ZIP)' in out
    assert '⚠ --moi/--cu/--da-xu-ly không thuộc luồng hồ sơ quét → bỏ qua' in out
    assert '[2]' not in out and 'sheet "Đông Lương"' not in out


def test_ma_phien_trung_xet_theo_luong(kt, dia_ban_tam, tmp_path, monkeypatch, capsys):
    co_khoa(monkeypatch)
    excel, src = excel_gia(tmp_path), ho_so_gia(tmp_path)
    td = dia_ban_tam.batch_folder('d1')
    td['CLASSIFICATION'].mkdir(parents=True)
    (td['CLASSIFICATION'] / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'')
    # kết quả Bước 1 không chặn luồng OCR nhưng chặn luồng Excel
    out = chay(kt, capsys, '--luong', 'ocr', '--incoming', str(src), '--dot', 'd1')
    assert '✓ Mã phiên "d1": chưa có kết quả OCR' in out and "Phiên đã có: ['d1']" in out
    out = chay_loi(kt, capsys, '--luong', 'excel', '--moi', str(excel), '--dot', 'd1')
    assert f'✗ Mã phiên "d1": ĐÃ có kết quả (phan_loai) tại {td["BATCH"]} — chọn mã khác' in out
    # kết quả Bước 4 chặn luồng OCR (gợi ý Ép chạy lại), không chặn luồng Excel khi phan_loai/ bieu_mau/ trống
    (td['DOSSIER'] / 'x').mkdir(parents=True)
    (td['DOSSIER'] / 'x' / 'x.json').write_text('{}', encoding='utf-8')
    out = chay_loi(kt, capsys, '--luong', 'ocr', '--incoming', str(src), '--dot', 'd1')
    assert f'✗ Mã phiên "d1": ĐÃ có kết quả OCR (ho_so) tại {td["BATCH"]} — tích "Ép chạy lại" ở Bước 4 hoặc chọn mã khác' in out
    (td['CLASSIFICATION'] / 'PHAN_LOAI_DAT.xlsx').unlink()
    out = chay(kt, capsys, '--luong', 'excel', '--moi', str(excel), '--dot', 'd1')
    assert '✓ Mã phiên "d1": chưa dùng' in out
    # không --luong: bất kỳ thư mục kết quả nào cũng chặn (như trước)
    out = chay_loi(kt, capsys, '--moi', str(excel), '--incoming', str(src), '--dot', 'd1')
    assert 'ĐÃ có kết quả (ho_so)' in out


def test_khong_luong_kiem_ca_hai_nhu_truoc(kt, tmp_path, monkeypatch, capsys):
    co_khoa(monkeypatch)
    out = chay(kt, capsys, '--moi', str(excel_gia(tmp_path)), '--incoming', str(ho_so_gia(tmp_path)), '--dot', 'd2')
    dau = out.split('[1]')[0]
    assert 'BƯỚC 0: KIỂM TRA TRƯỚC KHI CHẠY' in dau and 'LUỒNG' not in dau
    assert '[2] Excel đầu vào Bước 1' in out and '[3] Hồ sơ quét đầu vào Bước 4' in out and '[3a]' not in out
    assert 'Tesseract: đang tắt' in out and '✓ Khóa OCR LLM: x (m)' in out
    assert 'Sổ theo dõi: chưa có' in out and '✓ Mã phiên "d2": chưa dùng' in out
    assert 'không thuộc luồng' not in out


def test_khong_luong_khong_khoa_chi_canh_bao(kt, tmp_path, capsys):
    """Không --luong, máy không có khóa OCR: trước 28/10/2026 là lỗi chặn; nay OCR chỉ chạy ở máy có 9router nên chỉ cảnh báo."""
    out = chay(kt, capsys, '--moi', str(excel_gia(tmp_path)), '--dot', 'd2')
    assert '⚠ Máy này không gọi được model OCR' in out and '[2]' in out and '[3]' in out


def test_tinh_trang_goi_y_buoc_0_theo_luong():
    tt = load_script('tinh_trang.py')
    assert 'scripts/0_kiem_tra.py --luong excel --moi' in tt.next_excel({'excel': []}, [], None)
    assert 'scripts/0_kiem_tra.py --luong ocr --incoming' in tt.next_ocr({'pdf': [], 'zip': ['a.zip']}, [], [])


def test_check_excel_bao_cot_doc_duoc(kt, tmp_path):
    """Thiếu cột bắt buộc: Bước 0 liệt kê "cột đọc được" (và dòng tên cột nếu không phải dòng 2) để nhìn là biết file khác chuẩn chỗ nào."""
    import openpyxl
    p = tmp_path / 'la.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    for dong in (['Tiêu đề'], [], ['STT', 'Số thửa', 'Chủ'], [1, 5, 'A']):
        ws.append(dong)
    wb.save(p)
    bao = []
    kt.check_excel(lambda lvl, msg: bao.append((lvl, msg)), '--moi', p)
    assert bao[-1][0] == kt.ERR and 'THIẾU cột bắt buộc' in bao[-1][1] and "cột đọc được: ['Tiêu đề'" in bao[-1][1]
    q = tmp_path / 'tieu_de_tren.xlsx'                 # tiêu đề phía trên, tên cột ở dòng 4: đủ cột, báo dòng tên cột
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(['BIỂU'])
    ws.append([])
    ws.append(['STT'] + [None] * 7)
    ws.append([None, 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất'])
    ws.append([1, 'x', 'y', 1, 1, 'A', 'đc', 100, 'ONT'])
    wb.save(q)
    bao = []
    kt.check_excel(lambda lvl, msg: bao.append((lvl, msg)), '--moi', q)
    assert bao[-1][0] == kt.OK and 'tên cột ở dòng 4' in bao[-1][1] and '1 dòng' in bao[-1][1]
