"""Hai trang Chạy bước ở chế độ kho Drive (Drive + Sheets giả `kg` của tests/test_giao_dien_kho.py) — 03-chay-buoc.md mục 7.1 và danh sách
kiểm D (D.10, D.11, D.15, D.19, D.20, D.21, D.26, D.36, D.42, D.44). Thay các test AppTest chế độ kho của test_giao_dien_kho,
test_hieu_nang_kho_ui (chốt Bước 1 lúc bấm, hỏi định kỳ không gọi Drive), test_rs_kho (kho ≥ 95 % chặn tải lên)."""

import io
import zipfile

import pytest

from core import commands, kho_ui, paths
from kho import dung_luong
from test_api_luong_excel import _goi_start, gia_viec_xong
from test_giao_dien_kho import BINH, DB, kg  # noqa: F401 — fixture Drive giả

EX, OCR = '/api/luong-excel', '/api/luong-ocr'
PDF = 'application/pdf'


@pytest.fixture
def kho_may(kg, app_api, monkeypatch):  # noqa: F811
    """Chế độ kho, đơn vị OCR 'Bích Động', model OCR giả gọi được; trả `kg`."""
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    import config
    config.luu_tdp('t/p', 'Bích Động')
    return kg


def _tai_excel(may, *ds):
    return may.post(f'{EX}/tai-len-excel', files=[('tep', (t, nd, 'application/octet-stream')) for t, nd in ds],
                    data={'duong_dan': [t for t, _ in ds]})


def test_excel_tai_len_kho_khong_de_va_loc_duoi(kho_may, may):
    """D.11: Excel lên dau_vao/excel/ trên kho, không đè, tên NFC, máy chủ chỉ nhận xlsx / xls / xlsm / ods; danh sách đọc từ kho."""
    may.lay_nc()
    r = _tai_excel(may, ('TDP Bích Động.xlsx', b'1'), ('TDP B.xlsx', b'2'), ('ghi chu.txt', b'3'))
    assert r.status_code == 200, r.json()
    kq = {x['ten']: x for x in r.json()['ket_qua']}
    assert kq['TDP Bích Động.xlsx']['dich'] == f'{DB}/dau_vao/excel/TDP Bích Động.xlsx'
    assert kq['ghi chu.txt']['dich'] is None and kq['ghi chu.txt']['ghi_chu'].startswith('loại file không nhận')
    assert _tai_excel(may, ('TDP B.xlsx', b'khac')).json()['ket_qua'][0]['ghi_chu'].startswith('đã có file cùng tên')
    assert kho_may.k.doc_bytes(f'{DB}/dau_vao/excel/TDP B.xlsx') == b'2'
    d = may.get(f'{EX}/ngu-canh').json()
    assert d['che_do'] == 'drive' and [t['ten'] for t in d['tep_excel']] == ['TDP B.xlsx', 'TDP Bích Động.xlsx']
    assert d['thu_muc_excel'] == 'dau_vao/excel/' and d['loi_kho'] == ''


def test_kho_day_tu_choi_ca_lan_tai(kho_may, may, monkeypatch):
    """D.10: kho ≥ 95 % → 507, câu "Không tải lên kho được: …; chưa tải file nào lên — …", không file nào lên (Excel và hồ sơ)."""
    may.lay_nc()
    monkeypatch.setattr(dung_luong, 'chan_day', lambda k, them=0: 'Kho gần đầy (96 %) — KHÔNG đẩy (kho từ 95%)')
    r = _tai_excel(may, ('TDP A.xlsx', b'1'))
    assert r.status_code == 507 and r.json()['ma'] == 'kho_gan_day'
    assert r.json()['loi'].startswith('Không tải lên kho được: Kho gần đầy') and 'chưa tải file nào lên' in r.json()['loi']
    r = may.post(f'{OCR}/tai-len-ho-so', files=[('tep', ('HS1 - GCN.pdf', b'%PDF', PDF))], data={'duong_dan': ['HS1 - GCN.pdf']})
    assert r.status_code == 507
    assert kho_may.k.thong_tin(f'{DB}/dau_vao/excel/TDP A.xlsx') is None
    assert kho_may.k.thong_tin(f'{DB}/dau_vao/ho_so_quet/Bích Động/HS1/HS1 - GCN.pdf') is None


def test_excel_tai_len_chi_che_do_kho(dia_ban_tam, may):
    r = _tai_excel(may, ('TDP A.xlsx', b'1'))
    assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_kho' and not list(dia_ban_tam.INPUT_EXCEL.glob('*'))


def test_ho_so_tai_len_kho_chi_pdf_zip(kho_may, may):
    """03 A.1: trên kho ảnh bị từ chối "chỉ nhận PDF hoặc ZIP"; PDF vào thẳng <đơn vị>/<Mã>/; hồ sơ đơn vị đọc từ kho."""
    may.lay_nc()
    r = may.post(f'{OCR}/tai-len-ho-so', files=[('tep', ('GCN.pdf', b'%PDF 1', PDF)), ('tep', ('1.jpg', b'jpg', 'image/jpeg'))],
                 data={'duong_dan': ['HS1/GCN.pdf', 'HS2/1.jpg']})
    d = r.json()
    assert r.status_code == 200 and d['ho_so'] == ['HS1'] and d['bo'] == [{'ten': 'HS2/1.jpg', 'ly_do': 'chỉ nhận PDF hoặc ZIP'}]
    assert kho_may.k.doc_bytes(f'{DB}/dau_vao/ho_so_quet/Bích Động/HS1/HS1 - GCN.pdf') == b'%PDF 1'
    h = may.get(f'{OCR}/ho-so-don-vi').json()
    assert [(o['nhan'], o['gia_tri']) for o in h['o_so']] == [('Hồ sơ', 1), ('Đã OCR', 0), ('Chờ OCR', 1)]
    assert h['da_lam'] == {'co': False, 'ten': '', 'canh_bao': ''}                                    # kho không đọc danh sách đã làm


def test_lenh_tren_kho_boc_bo_chay_va_bo_co(kho_may, may, dv, monkeypatch):
    """D.19, D.20, D.21, D.33: lệnh bọc chay_tren_kho.py với kho:<đường dẫn trong địa bàn>; Kể cả hồ sơ đã làm bị bỏ; Bước 5 không xuất
    kèm hồ sơ; OCR đơn ĐKĐĐ chặn; cảnh báo "Chế độ kho Drive: …"."""
    may.lay_nc()
    goi = _goi_start(dv, monkeypatch)
    _tai_excel(may, ('TDP A.xlsx', b'1'))
    r = may.post(f'{EX}/chay', json={'buoc': 1, 'tham_so': {'phien': 'p1', 'moi': 'TDP A.xlsx', 'tdp': 'A'}})
    assert r.status_code == 202, r.json()
    assert goi[-1][1:3] == ('chay_tren_kho.py', ['--buoc', '1', '--dot', 'p1', '--', '1_process_land_data.py', '--moi',
                                                 'kho:dau_vao/excel/TDP A.xlsx', '--dot', 'p1', '--tdp', 'A', '--roi-buoc-2'])
    assert dv.viec.viec_hien_tai()['du_lieu']['qua_kho'] is True
    r = may.post(f'{OCR}/chay', json={'buoc': 4, 'tham_so': {'ke_ca_da_lam': True, 'workers': 2}})
    assert r.status_code == 202 and goi[-1][2] == ['--buoc', '4', '--dot', 'ocr_bich_dong', '--', '4_ocr_processor.py', '--don-vi',
                                                   'Bích Động', '--engine', 'llm', '--workers', '2']
    k = may.post(f'{OCR}/kiem-lenh', json={'buoc': 4, 'tham_so': {'che_do4': 'ddk'}}).json()
    assert k['loi'].startswith('OCR đơn đăng ký chưa chạy được trên kho Drive')
    assert may.get(f'{OCR}/don-dkdd').json() == {'kho': True}
    kho_may.k.ghi_bytes(f'{DB}/dot/ocr_bich_dong/manifest.json', b'{}')
    kho_may.k.ghi_bytes(f'{DB}/dot/ocr_bich_dong/tong_ket.json', b'{}')
    kho_ui.lam_moi()
    r = may.post(f'{OCR}/chay', json={'buoc': 5, 'tham_so': {'phien5': 'ocr_bich_dong', 'xuat_ho_so': 'chung'}})
    assert r.status_code == 202 and '--xuat-ho-so' not in goi[-1][2]
    k = may.post(f'{OCR}/kiem-lenh', json={'buoc': 5, 'tham_so': {'phien5': 'ocr_bich_dong'}}).json()
    assert k['canh_bao'] == ['Chế độ kho Drive: kéo đầu vào về vùng tạm, chạy, đẩy kết quả lên kho rồi xóa bản trên máy']


def test_chot_ghi_de_buoc1_tren_kho(kho_may, may, dv, monkeypatch):
    """D.15 (test_hieu_nang_kho_ui::test_bam_chay_buoc1_kiem_lai_ket_qua_tren_kho): bấm Chạy Bước 1 mà trình duyệt chưa thấy cảnh báo
    ghi đè của phiên → hỏi thẳng kho; máy khác vừa chạy Bước 1 phiên này → 409, không chạy, trả cảnh báo; bấm lại (đã thấy) mới chạy."""
    may.lay_nc()
    goi = _goi_start(dv, monkeypatch)
    _tai_excel(may, ('TDP A.xlsx', b'1'))
    yc = {'buoc': 1, 'tham_so': {'phien': 'p1', 'moi': 'TDP A.xlsx', 'tdp': 'A'}}
    assert not may.post(f'{EX}/kiem-lenh', json=yc).json()['ghi_de_buoc1']                    # nhớ "chưa có" 60 s từ đây
    kho_may.mo('MAY_B', BINH)[0].ghi_bytes(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', b'x')    # máy khác vừa chạy Bước 1 phiên p1
    r = may.post(f'{EX}/chay', json=yc)
    assert r.status_code == 409 and r.json()['ma'] == 'ghi_de_buoc1' and goi == []
    assert r.json()['loi'] == ('Danh sách phân loại đã có kết quả Bước 1 trên kho — sẽ bị ghi đè (máy khác vừa chạy Bước 1'
                               ') — chưa chạy; kiểm lại rồi bấm ▶ Chạy lần nữa nếu vẫn muốn ghi đè.')
    assert may.post(f'{EX}/kiem-lenh', json=yc).json()['ghi_de_buoc1']
    assert may.post(f'{EX}/chay', json={**yc, 'da_thay_ghi_de': 'p2'}).status_code == 409             # thấy cảnh báo của phiên khác
    import unicodedata
    nfd = unicodedata.normalize('NFD', 'p1')                                      # mã ASCII: NFD == NFC; thử thêm mã có dấu bên dưới
    assert may.post(f'{EX}/chay', json={**yc, 'da_thay_ghi_de': nfd}).status_code == 202 and len(goi) == 1


def test_chot_ghi_de_buoc1_ma_phien_nfd(kho_may, may, dv, monkeypatch):
    """Soát PR #145 điểm 3: trình duyệt gửi da_thay_ghi_de dạng NFD (gõ dấu tổ hợp) vẫn khớp mã phiên NFC — không 409 mãi."""
    import unicodedata
    may.lay_nc()
    goi = _goi_start(dv, monkeypatch)
    _tai_excel(may, ('TDP A.xlsx', b'1'))
    ma = 'phiên_đông'
    kho_may.k.ghi_bytes(f'{DB}/dot/{ma}/phan_loai/PHAN_LOAI_DAT.xlsx', b'x')
    kho_ui.lam_moi()
    yc = {'buoc': 1, 'tham_so': {'phien': unicodedata.normalize('NFD', ma), 'moi': 'TDP A.xlsx', 'tdp': 'A'},
          'da_thay_ghi_de': unicodedata.normalize('NFD', ma)}
    r = may.post(f'{EX}/chay', json=yc)
    assert r.status_code == 202, r.json()
    assert len(goi) == 1


def test_excel_ten_ky_tu_windows_bi_bo(kho_may, may):
    """Soát PR #145 điểm 11: tên Excel có ký tự Windows không nhận → bỏ kèm lý do, không lên kho (bộ chạy kéo về sẽ hỏng; trước đây cả lần tải vỡ vì ValueError của kho)."""
    may.lay_nc()
    kq = _tai_excel(may, ('a?b.xlsx', b'1'), ('ok.xlsx', b'2')).json()['ket_qua']
    t = {x['ten']: x for x in kq}
    assert t['a?b.xlsx']['dich'] is None and 'Windows' in t['a?b.xlsx']['ghi_chu'] and t['ok.xlsx']['dich']


def test_ket_qua_kho_mo_tren_drive_va_tai_ve(kho_may, may, dv, monkeypatch):
    """D.44: xong trên kho → đường dẫn trên kho, link Mở trên Drive, ⬇ Tải về đọc kho lúc bấm (zip trong RAM, bỏ _cu_), dòng thống kê
    đổi vùng tạm thành đường dẫn kho; 📂 Mở thư mục không dùng ở kho."""
    from kho import vung_tam
    may.lay_nc()
    # Thư mục kết quả: Bước 1 Tách theo thôn (phan_loai/theo_thon/) — Bước 3 đơn Word (bieu_mau/) gỡ hẳn 16/11/2026
    k, g = kho_may.k, f'{DB}/dot/p1/phan_loai'
    k.ghi_bytes(f'{g}/theo_thon/Đông phân loại đất.xlsx', b'thon Dong')
    k.ghi_bytes(f'{g}/theo_thon/_cu_20261027_090000/Tây phân loại đất.xlsx', b'cu')
    tt = vung_tam.goc_vung_tam() / '20261027_101500_b1_ab12' / 'data' / 't' / 'p' / 'dot' / 'p1' / 'phan_loai' / 'theo_thon'
    gia_viec_xong(dv, 'Bước 1 — Gộp, lọc, phân loại',
                  ['chay_tren_kho.py', '--buoc', '1', '--dot', 'p1', '--', '1_process_land_data.py', '--tach-theo-thon', '--dot', 'p1'],
                  0, ['✅ HOÀN THÀNH TÁCH THEO THÔN: 1 file', f'📁 Thư mục: {tt} (1 thôn)', '--- kết thúc, mã thoát 0 ---'],
                  commands.ket_qua_duong_dan(1, {'run_id': 'p1', 'tach_theo_thon': True}))
    doc = []
    goc = k.doc_bytes
    monkeypatch.setattr(k, 'doc_bytes', lambda p, *a, **kw: doc.append(p) or goc(p, *a, **kw))
    d = may.get(f'{EX}/ket-qua').json()
    assert d['xong'] and d['kho'] and d['duong_dan'] == f'{g}/theo_thon' and d['link'].startswith('https://drive.google.com/drive/folders/')
    assert d['ten_tai_ve'] == 'phan_loai_theo_thon.zip' and d['dong_thong_ke'] == [f'📁 Thư mục: `{g}/theo_thon` (1 thôn)'] and doc == []
    r = may.get(f'{EX}/tai-ve-ket-qua')
    assert r.status_code == 200 and "phan_loai_theo_thon.zip" in r.headers['content-disposition']
    assert zipfile.ZipFile(io.BytesIO(r.content)).namelist() == ['Đông phân loại đất.xlsx']
    assert may.post(f'{EX}/mo-thu-muc').status_code == 409


def test_loi_kho_hien_kho_drive_khong_noi_chua_co(kho_may, may, monkeypatch):
    """D.36 (03 A.6, A.7): lỗi kho khi đọc danh sách → loi_kho "…", không đổi thành "chưa có hồ sơ"."""
    from kho.loi import KhoMatKetNoi
    may.lay_nc()

    def hong():
        raise KhoMatKetNoi('Mất kết nối Google Drive')
    monkeypatch.setattr(kho_ui, 'ket_noi', hong)
    from api.kho import KhoFacade
    monkeypatch.setattr(KhoFacade, 'can_chia_se', lambda self, d: None)       # cổng của vỏ đã qua (danh sách địa bàn nhớ từ trước)
    kho_ui.lam_moi()
    d = may.get(f'{EX}/ngu-canh').json()
    assert d['danh_sach'] == [] and 'Mất kết nối' in d['loi_kho']         # không thành "chưa có Bước 1" rồi mở phiên mới
    h = may.get(f'{OCR}/ho-so-don-vi').json()
    assert h['co_ho_so'] is None and 'Mất kết nối' in h['loi_kho']


def test_hoi_dinh_ky_khong_goi_drive(kho_may, may, dv, monkeypatch, kich_ban):
    """03 rủi ro 5 / B.14: /api/viec/trang-thai (1 s khi chạy) không chạm Drive; việc qua bộ chạy kho có dải pha."""
    may.lay_nc()
    ngu = kich_ban('chay_tren_kho.py', 'import time\nprint("[kho] Chạy 1_process_land_data.py trên kho Drive", flush=True)\n'
                                       'print("[kho] ✓ Kéo về 0 file", flush=True)\ntime.sleep(20)\n')
    dv.viec.chay('chay_buoc', 'Bước 1 — Gộp, lọc, phân loại', ngu,
                 ['--buoc', '1', '--dot', 'p1', '--', '1_process_land_data.py', '--tach-theo-thon', '--dot', 'p1'],
                 du_lieu={'qua_kho': True}, dia_ban='t/p')
    try:
        def cam(*a, **k):
            raise AssertionError('hỏi định kỳ không được gọi Drive')
        monkeypatch.setattr(kho_ui, 'ket_noi', cam)
        from core.runner import wait_until
        assert wait_until(lambda: dv.viec.trang_thai()['tong_dong'] >= 2, 10)
        tt = may.get('/api/viec/trang-thai').json()
        assert tt['tien_do']['pha_kho'] == 'chay' and tt['tien_do']['thanh_pha'] == '✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm'
        assert tt['buoc'] == {'luong': 'excel', 'so': 1, 'don_vi': None}
    finally:
        dv.viec.runner.stop()


def test_buoc5_kho_ca_xa_mot_thon_co_dot(kho_may, may, dv, monkeypatch):
    """03 câu hỏi 10 (sửa ở PR #135): chế độ kho, "(cả xã)" có thon.json, Bước 5 chọn đúng một thôn → lệnh bọc bộ chạy có --dot của thôn
    đó; hai thôn → lỗi "Báo cáo gom nhiều thôn chưa chạy được trên kho Drive"."""
    import json
    import config
    config.luu_tdp('t/p', '')
    config.THON_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.THON_PATH.write_text(json.dumps({'thon': ['Thôn A', 'Thôn B']}, ensure_ascii=False), encoding='utf-8')
    for ph in ('ocr_thon_a', 'ocr_thon_b'):
        kho_may.k.ghi_bytes(f'{DB}/dot/{ph}/manifest.json', b'{}')
        kho_may.k.ghi_bytes(f'{DB}/dot/{ph}/tong_ket.json', b'{}')
    kho_ui.lam_moi()
    may.lay_nc()
    goi = _goi_start(dv, monkeypatch)
    r = may.post(f'{OCR}/chay', json={'buoc': 5, 'tham_so': {'thon5': ['Thôn A']}})
    assert r.status_code == 202, r.json()
    assert goi[-1][2][:5] == ['--buoc', '5', '--dot', 'ocr_thon_a', '--']
    k = may.post(f'{OCR}/kiem-lenh', json={'buoc': 5, 'tham_so': {}}).json()
    assert k['loi'].startswith('Báo cáo gom nhiều thôn chưa chạy được trên kho Drive')


def test_loi_kho_nho_theo_luong():
    """Soát PR #145 điểm 2: câu lỗi kho (kho_ui._loi) mỗi luồng một bản — yêu cầu song song không xóa / ghi đè lỗi của nhau."""
    import threading
    kho_ui.xoa_loi()
    kho_ui._loi['cau'] = 'Mất kết nối Google Drive'
    thay = []

    def khac():
        thay.append(kho_ui.loi_gan_nhat())
        kho_ui.xoa_loi()
    t = threading.Thread(target=khac)
    t.start()
    t.join()
    assert thay == [''] and kho_ui.loi_gan_nhat() == 'Mất kết nối Google Drive'
    kho_ui.xoa_loi()


def test_tien_do_ra_soat_buoc5_tren_kho(kho_may, may):
    """Thẻ Tiến độ rà soát của Bước 5 (14/11/2026) đọc được bảng Google Sheet của phiên trên kho (qua đường đọc bảng của trang Rà soát)."""
    from ocr import review
    g = f'{DB}/dot/ocr_bich_dong'
    kho_may.k.ghi_bytes(f'{g}/manifest.json', b'{}')
    kho_may.k.ghi_bytes(f'{g}/tong_ket.json', b'{}')
    rows = [{'_id': f'HS{i}#1', '_ma_ho_so': f'HS{i}'} for i in range(3)]
    review.tao_ra_soat_sheets(kho_may.b, kho_may.k.tao_sheet(f'{g}/ra_soat.xlsx').id, rows, [], {})
    kho_ui.lam_moi()
    may.lay_nc()
    d = may.get(f'{OCR}/tien-do-ra-soat', params={'phien': 'ocr_bich_dong'}).json()['phien']
    assert [(p['bang'], p['tong'], p['da_kiem'], p['chua_kiem'], p['ho_so_chua_kiem_het']) for p in d] == [('ra_soat.xlsx', 3, 0, 3, 3)], d


def _doi_chieu(ma_ds):
    """bytes xlsx một báo cáo cũ: sheet DoiChieu, dòng có STT từ dòng 6 (cột B mã hồ sơ)."""
    import io
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'DoiChieu'
    for i, ma in enumerate(ma_ds, 6):
        ws.cell(i, 1).value, ws.cell(i, 2).value = i - 5, ma
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_ban_giao_tren_kho(kho_may, may):
    """Sổ bàn giao trên kho Drive (14/11/2026 tối): bảng Báo cáo đã xuất liệt kê báo cáo của phiên trên kho (bản Google Sheet _xem không
    tính; báo cáo cũ chưa đếm hồ sơ — đếm lúc đánh dấu, đọc DoiChieu tải về), Đánh dấu / Bỏ đánh dấu ghi file sổ trên kho, thẻ Tiến độ đọc
    sổ trên kho; máy khác ghi sổ xen giữa → đọc lại, không đè mất của nhau; sổ hỏng → câu lỗi, không ghi."""
    import json
    import ban_giao
    from ocr import review
    k = kho_may.k
    g = f'{DB}/dot/ocr_bich_dong'
    so_p = f'{DB}/ban_giao/so_ban_giao.xlsx'
    k.ghi_bytes(f'{g}/manifest.json', b'{}')
    k.ghi_bytes(f'{g}/tong_ket.json', b'{}')
    rows = [{'_id': f'HS{i}#1', '_ma_ho_so': f'HS{i}'} for i in range(3)]
    review.tao_ra_soat_sheets(kho_may.b, k.tao_sheet(f'{g}/ra_soat.xlsx').id, rows, [], {})
    k.ghi_bytes(f'{g}/bao_cao/BaoCao_moi.xlsx', _doi_chieu([]))
    k.ghi_bytes(f'{g}/log/BaoCao_moi_kiem.json', json.dumps(
        {'thoi_gian': '2026-11-14T20:00:00', 'ho_so': {'HS0': {'phien': 'ocr_bich_dong', 'dong': 1, 'dau': 'x'}}}).encode())
    k.ghi_bytes(f'{g}/bao_cao/BaoCao_cu.xlsx', _doi_chieu(['HS1', 'HS1']))
    k.tao_sheet(f'{g}/bao_cao/BaoCao_moi_xem.xlsx')                                  # bản xem (Google Sheet): không liệt kê
    kho_ui.lam_moi()
    may.lay_nc()
    ds = {b['ten']: b for b in may.get(f'{OCR}/bao-cao', params={'phien': 'ocr_bich_dong'}).json()['bao_cao']}
    assert set(ds) == {'BaoCao_moi.xlsx', 'BaoCao_cu.xlsx'}, ds
    assert ds['BaoCao_moi.xlsx']['so_ho_so'] == 1 and ds['BaoCao_cu.xlsx']['so_ho_so'] is None
    assert ds['BaoCao_moi.xlsx']['luc'] == '2026-11-14T20:00:00' and ds['BaoCao_cu.xlsx']['luc']
    r = may.post(f'{OCR}/ban-giao', json={'bao_cao': 'dot/ocr_bich_dong/bao_cao/BaoCao_moi.xlsx', 'ngay': '2026-11-14', 'ghi_chu': 'VPĐK'})
    assert r.status_code == 200 and r.json()['so_ho_so'] == 1, r.json()
    goc_sua = kho_ui.sua_so_ban_giao

    def xen(ham):                                                               # máy khác ghi sổ ngay trước lần ghi đầu của mình
        da = []

        def ham2(dong):
            if not da:
                da.append(1)
                k.ghi_bytes(so_p, ban_giao.noi_dung(dong + [{'ma': 'HSX', 'bao_cao': 'khac.xlsx'}]),
                            neu_phien_ban=k.thong_tin(so_p).phien_ban)
            return ham(dong)
        return goc_sua(ham2)
    kho_ui.sua_so_ban_giao = xen
    try:
        r = may.post(f'{OCR}/ban-giao', json={'bao_cao': 'dot/ocr_bich_dong/bao_cao/BaoCao_cu.xlsx'})
    finally:
        kho_ui.sua_so_ban_giao = goc_sua
    assert r.status_code == 200 and r.json()['so_ho_so'] == 1, r.json()
    so = {d['ma']: d for d in kho_ui.doc_so_ban_giao()}
    assert set(so) == {'HS0', 'HS1', 'HSX'} and so['HS1']['phien'] == 'ocr_bich_dong' and so['HS0']['ghi_chu'] == 'VPĐK', so
    td = may.get(f'{OCR}/tien-do-ra-soat', params={'phien': 'ocr_bich_dong'}).json()['phien'][0]
    assert td['da_ban_giao'] == 2, td
    ds = {b['ten']: b for b in may.get(f'{OCR}/bao-cao', params={'phien': 'ocr_bich_dong'}).json()['bao_cao']}
    assert ds['BaoCao_cu.xlsx']['ban_giao']['so_ho_so'] == 1 and ds['BaoCao_moi.xlsx']['ban_giao']['ngay'] == '2026-11-14'
    assert may.post(f'{OCR}/bo-ban-giao', json={'bao_cao': 'dot/ocr_bich_dong/bao_cao/BaoCao_moi.xlsx'}).json()['so_ho_so'] == 1
    assert {d['ma'] for d in kho_ui.doc_so_ban_giao()} == {'HS1', 'HSX'}
    r = may.post(f'{OCR}/ban-giao', json={'bao_cao': 'dot/ocr_bich_dong/bao_cao/khong_co.xlsx'})
    assert r.status_code == 422 and r.json()['truong'] == 'bao_cao'
    k.ghi_bytes(so_p, b'hong', neu_phien_ban=k.thong_tin(so_p).phien_ban)
    assert 'không đọc được' in may.get(f'{OCR}/bao-cao', params={'phien': 'ocr_bich_dong'}).json()['loi_so']
    r = may.post(f'{OCR}/ban-giao', json={'bao_cao': 'dot/ocr_bich_dong/bao_cao/BaoCao_moi.xlsx'})
    assert r.status_code == 422 and 'không đọc được' in r.json()['loi']
