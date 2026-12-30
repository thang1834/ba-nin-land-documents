"""Đổi tên PDF hồ sơ quét theo mã GCN (scripts/doi_ten_gcn.py — thí điểm 10/11/2026): read_pdf_code và LLM giả, không chạy model; mã
trong test là số giả."""

import importlib
import re
import sys
from pathlib import Path

import pytest

from conftest import pdf_gia

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'ui'))


@pytest.fixture
def DT(dia_ban_tam):
    """Module hiện hành (trang giao diện có thể đã làm core.nap_lai gỡ bản cũ) với data/_he_thong của cây tạm."""
    return importlib.import_module('doi_ten_gcn')


def _muc(ma, can_kiem=False, ly_do='', khung=True, phieu=4, diem=0.99):
    return {'ma': ma, 'can_kiem': can_kiem, 'ly_do': ly_do, 'ung_vien': [ma] if ma else [], 'trang': 1 if ma else None,
            'phieu': {ma: {'phieu': phieu, 'diem': diem, 'sach': True}} if ma else {}, 'khung': [0.6, 0.8, 0.8, 0.83] if khung else None,
            'anh': b'jpeg-' + (ma or 'trang').encode()}


def _thu_muc(tmp_path, DT, monkeypatch, ket_qua):
    """Thư mục có các PDF giả theo ket_qua {tên: mục read_pdf_code}; read_pdf_code giả ghi lại tên đã đọc → (thư mục, danh sách đã đọc)."""
    tm = tmp_path / 'quet'
    for ten in ket_qua:
        pdf_gia(tm / ten)
    da_doc = []
    monkeypatch.setattr(DT, 'read_pdf_code', lambda p, luong=None: (da_doc.append(p.name), ket_qua[p.name])[1])
    return tm, da_doc


def _ten(tm):
    """Tên các mục trong thư mục, không kể file nhật ký đọc mã (mỗi lượt read_folder ghi một file — 13/11/2026)."""
    return sorted(p.name for p in tm.iterdir() if not p.name.startswith('nhat_ky_doc_ma_'))


def test_chuan_ma_ten_moi_va_thu_tu_file(tmp_path, DT):
    assert DT.normalize_code('ci540241') == DT.normalize_code(' CI 540241 ') == 'CI 540241'
    assert DT.normalize_code('aa00305474') == 'AA 00305474' and DT.normalize_code('q 616685') == 'Q 616685' and DT.normalize_code('BĐ 123456') == 'BĐ 123456'
    assert DT.normalize_code('ABC 123456') == DT.normalize_code('CI 54024') == DT.normalize_code('CI 5402411') == DT.normalize_code(None) == ''
    # mặc định KHÔNG nối "-GCN" (người dùng chốt 10/11/2026 sau khi thử); bật tùy chọn thì ra tên đúng cú pháp Bước 4 nhận
    assert DT.name_by_code('CI 540241') == 'CI540241.pdf' and DT.name_by_code('CI 540241', gcn=True) == 'CI540241-GCN.pdf'
    from ocr import ingest
    assert ingest.parse_name('CI540241-GCN.pdf')[:2] == ('CI540241', 'GCN')
    for ten in ('10.pdf', '9.pdf', '061.PDF', 'ghi chu.txt', 'con/1.pdf'):
        (tmp_path / ten).parent.mkdir(exist_ok=True)
        (tmp_path / ten).write_bytes(b'x')
    assert [p.name for p in DT.list_pdf(tmp_path)] == ['9.pdf', '10.pdf', '061.PDF']     # tự nhiên, không vào thư mục con, không phải PDF bỏ


def test_doc_thu_muc_nho_ket_qua_va_chi_doc_file_moi(tmp_path, DT, monkeypatch):
    tm, da_doc = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230'), '2.pdf': _muc(None, True, 'khong_doc_duoc', khung=False)})
    buoc = []
    kho, hong = DT.read_folder(tm, progress=lambda i, n, ten: buoc.append((i, n, ten)))
    assert da_doc == ['1.pdf', '2.pdf'] and buoc == [(0, 2, '1.pdf'), (1, 2, '2.pdf')] and hong == 0
    assert kho['1.pdf']['ma'] == 'CI 540230' and kho['1.pdf']['khung'] is True and kho['1.pdf']['llm'] is None
    assert DT.read_cache(tm) == kho and DT.cache_file(tm).parent == DT.config.SYSTEM_DIR / 'doi_ten'
    DT.read_folder(tm)
    assert da_doc == ['1.pdf', '2.pdf']                                                # đã nhớ: không đọc lại
    pdf_gia(tm / '2.pdf', pages=2)                                                     # file đổi nội dung → đọc lại riêng file đó
    pdf_gia(tm / '3.pdf')
    monkeypatch.setattr(DT, 'read_pdf_code', lambda p, luong=None: (da_doc.append(p.name), _muc('CI 540231'))[1])
    kho, _ = DT.read_folder(tm)
    assert da_doc[2:] == ['2.pdf', '3.pdf'] and kho['2.pdf']['ma'] == 'CI 540231'
    (tm / '3.pdf').unlink()
    assert '3.pdf' not in DT.read_folder(tm)[0]                                        # file không còn → bỏ khỏi bộ nhớ


def test_doi_chieu_llm_chi_gui_anh_cat_va_ngung_khi_llm_khong_tra_loi(tmp_path, DT, monkeypatch):
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CL 540198'), '2.pdf': _muc('CI 540212', True, 'nhieu_ung_vien'),
                                                 '3.pdf': _muc(None, True, 'khong_doc_duoc', khung=False), '4.pdf': _muc('CI 540241')})
    gui = []
    def llm(anh, prompt=None):
        gui.append(open(anh, 'rb').read())
        assert prompt == DT.PROMPT_CODE
        return {b'jpeg-CL 540198': 'CI 540198', b'jpeg-CI 540212': 'Mã: ci540212.', b'jpeg-CI 540241': 'không rõ'}[gui[-1]], 'giả'
    kho, hong = DT.read_folder(tm, llm=True, transcribe=llm)
    assert gui == [b'jpeg-CL 540198', b'jpeg-CI 540212', b'jpeg-CI 540241'] and hong == 0       # file không có khung dòng mã: không gửi
    assert [kho[t]['llm'] for t in ('1.pdf', '2.pdf', '3.pdf', '4.pdf')] == ['CI 540198', 'CI 540212', None, '']
    kh = {d['ten']: d for d in DT.plan(tm, kho)}
    # hai máy đọc khác nhau → cần kiểm, mã đề xuất VẪN là mã RapidOCR (người dùng chốt 10/11/2026: RapidOCR là chính, LLM để so sánh),
    # ghi chú nêu mã LLM; trùng nhau → chắc dù RapidOCR chưa chắc; LLM không ra mã → giữ kết quả RapidOCR
    assert (kh['1.pdf']['ma'], kh['1.pdf']['ma_may'], kh['1.pdf']['tinh_trang'], kh['1.pdf']['doi']) == ('CL 540198', 'CL 540198', 'can_kiem', False)
    assert kh['1.pdf']['ghi_chu'] == 'Model OCR đọc khác: CI 540198' and kh['1.pdf']['may_doc'] == 'RapidOCR: CL 540198 (4 phiếu, điểm 0.99) · LLM: CI 540198'
    assert (kh['2.pdf']['ma'], kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi']) == ('CI 540212', 'chac', True)
    assert (kh['3.pdf']['tinh_trang'], kh['3.pdf']['ghi_chu']) == ('khong_ma', DT.REASON_NAME['khong_doc_duoc'])
    assert (kh['4.pdf']['ma'], kh['4.pdf']['tinh_trang']) == ('CI 540241', 'chac')
    gui.clear()
    DT.read_folder(tm, llm=True, transcribe=llm)
    assert gui == []                                                                    # đã hỏi rồi (kể cả trả lời không ra mã): không hỏi lại
    # LLM không trả lời (None) → hỏi đúng một lần rồi ngừng, đếm số file chưa đối chiếu; lần sau hỏi lại
    for ten in ('5.pdf', '6.pdf', '7.pdf'):
        pdf_gia(tm / ten)
    monkeypatch.setattr(DT, 'read_pdf_code', lambda p, luong=None: _muc('CI 54025' + p.stem))
    goi = []
    kho, hong = DT.read_folder(tm, llm=True, transcribe=lambda anh, prompt=None: (goi.append(1), (None, 'mất kết nối'))[1])
    assert len(goi) == 1 and hong == 3 and kho['7.pdf']['ma'] == 'CI 540257' and kho['7.pdf']['llm'] is None
    # tách mã từ câu trả lời: nhận mã giữa câu, không cắt 6 số đầu của dãy 7 chữ số, không lấy đuôi của cụm 3 chữ cái
    tra_loi = lambda chu: DT.reconcile_llm(b'x', lambda anh, prompt=None: (chu, 'giả'))
    assert (tra_loi('Số: CI540241.'), tra_loi('aa 00305474'), tra_loi('CI 5402411'), tra_loi('ABC 540241'), tra_loi(None)) == \
        ('CI 540241', 'AA 00305474', '', '', None)


def test_tuy_chon_noi_gcn_va_da_dung_ten_theo_kieu_dang_chon(tmp_path, DT, monkeypatch):
    """Công tắc Nối -GCN vào tên: tắt (mặc định) → <Mã>.pdf, bật → <Mã>-GCN.pdf; Đã đúng tên / tick sẵn / trùng tính theo kiểu đang
    chọn — file đã mang tên kiểu kia được đề xuất đổi sang kiểu đang chọn."""
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230'), 'CI540229.pdf': _muc('CI 540229'), 'CI540228-GCN.pdf': _muc('CI 540228')})
    kho, _ = DT.read_folder(tm)
    tat = {d['ten']: (d['ten_moi'], d['tinh_trang'], d['doi']) for d in DT.plan(tm, kho)}
    assert tat == {'1.pdf': ('CI540230.pdf', 'chac', True), 'CI540229.pdf': ('CI540229.pdf', 'da_dung', False),
                   'CI540228-GCN.pdf': ('CI540228.pdf', 'chac', True)}
    bat = {d['ten']: (d['ten_moi'], d['tinh_trang'], d['doi']) for d in DT.plan(tm, kho, gcn=True)}
    assert bat == {'1.pdf': ('CI540230-GCN.pdf', 'chac', True), 'CI540229.pdf': ('CI540229-GCN.pdf', 'chac', True),
                   'CI540228-GCN.pdf': ('CI540228-GCN.pdf', 'da_dung', False)}
    assert DT.rename(tm, DT.plan(tm, kho, gcn=True))[0] == [('1.pdf', 'CI540230-GCN.pdf', ''), ('CI540229.pdf', 'CI540229-GCN.pdf', '')]
    # đổi lại kiểu không nối: mã đã duyệt được nhớ nên cả ba là Chắc, không đọc lại
    kq, _ = DT.rename(tm, DT.plan(tm, DT.read_cache(tm)))
    assert [k[1] for k in kq] == ['CI540228.pdf', 'CI540229.pdf', 'CI540230.pdf'] and not any(k[2] for k in kq)
    assert [p.name for p in DT.list_pdf(tm)] == ['CI540228.pdf', 'CI540229.pdf', 'CI540230.pdf'] and len(DT.journal_list(tm)) == 2


def test_nhat_ky_doc_ma_tom_tat_thoi_gian_va_tung_file(tmp_path, DT, monkeypatch):
    """Nhật ký đọc mã (người dùng 10/11/2026: xem đọc được bao nhiêu, tốn bao nhiêu thời gian, đọc ra kết quả gì): read_folder ghi
    thời gian từng file + gọi lại sau mỗi file; read_journal tóm tắt và liệt kê từng file từ bộ nhớ."""
    kq = {'1.pdf': _muc('CI 540230'), '2.pdf': _muc('CI 540229'), '3.pdf': _muc('CI 540228'), '4.pdf': _muc('CL 540198', phieu=4, diem=0.977),
          '5.pdf': _muc('CI 540212', True, 'nhieu_ung_vien', phieu=3, diem=0.978), '6.pdf': _muc(None, True, 'khong_doc_duoc', khung=False)}
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, kq)
    dong_ho = iter(range(0, 1000, 5))                 # đồng hồ giả: mỗi lần xem +5 giây → mỗi file tự mất 5 s, thời gian thực 15 s
    monkeypatch.setattr(DT.time, 'perf_counter', lambda: next(dong_ho))
    xong = []
    kho, _ = DT.read_folder(tm, after=lambda i, n, ten, muc: xong.append((i, n, ten, muc['ma'], muc['giay'])))
    assert xong == [(0, 6, '1.pdf', 'CI 540230', 5), (1, 6, '2.pdf', 'CI 540229', 5), (2, 6, '3.pdf', 'CI 540228', 5),
                    (3, 6, '4.pdf', 'CL 540198', 5), (4, 6, '5.pdf', 'CI 540212', 5), (5, 6, '6.pdf', None, 5)]
    assert kho['1.pdf']['luc'][:2] == '20' and 'giay_llm' not in kho['1.pdf']
    kq['7.pdf'] = _muc('CI 540231')
    pdf_gia(tm / '7.pdf')                                                              # chưa đọc: tính vào số file, không có dòng
    tt, dong = DT.read_journal_rows(tm, kho)
    assert tt == {'tep': 7, 'da_doc': 6, 'ra_ma': 5, 'khong_ma': 1, 'chac': 3, 'can_kiem': 2, 'giay': 90, 'co_giay': 6, 'trang': 0, 'giay_trang': 0}
    # file biết số trang (đọc kiểu quét mọi trang): cộng số trang + thời gian của riêng các file đó → tính được giây mỗi TRANG
    tt = DT.read_journal_rows(tm, {**kho, '1.pdf': {**kho['1.pdf'], 'so_trang': 12}, '2.pdf': {**kho['2.pdf'], 'so_trang': 346}})[0]
    assert (tt['trang'], tt['giay_trang'], tt['giay']) == (358, 30, 90)
    assert [d['Tên file'] for d in dong] == ['1.pdf', '2.pdf', '3.pdf', '4.pdf', '5.pdf', '6.pdf']
    assert dong[0] == {'Tên file': '1.pdf', 'Mã máy đọc': 'CI 540230', 'Kết quả': 'Chắc', 'Phiếu': 4, 'Điểm': 0.99, 'Trang': 1,
                       'Model OCR đọc': '', 'Giây': 5, 'Đọc lúc': kho['1.pdf']['luc']}
    assert dong[3]['Kết quả'] == 'Cần kiểm: ' + DT.REASON_NAME['tien_to_le'] and dong[3]['Điểm'] == 0.977       # "CL" lẻ giữa các "CI"
    assert dong[4]['Kết quả'] == 'Cần kiểm: Đọc ra nhiều mã khác nhau' and dong[4]['Phiếu'] == 3
    assert (dong[5]['Mã máy đọc'], dong[5]['Kết quả'], dong[5]['Phiếu']) == ('', 'Chưa có mã: ' + DT.REASON_NAME['khong_doc_duoc'], None)
    # dòng chạy trực tiếp lúc đang đọc (chưa xét cả lô): theo riêng RapidOCR
    assert DT.read_row('4.pdf', kho['4.pdf'])['Kết quả'] == 'Chắc' and DT.read_row('6.pdf', kho['6.pdf'])['Kết quả'].startswith('Chưa có mã: ')
    # đối chiếu model OCR: cộng thời gian, ghi mã model đọc; đổi tên xong dòng ghi mã đã duyệt; file đọc từ trước không có số đo
    kho, _ = DT.read_folder(tm, llm=True, transcribe=lambda anh, prompt=None: ('CI 540198', 'giả'))
    tt, dong = DT.read_journal_rows(tm, kho)
    assert tt['da_doc'] == 7 and tt['giay'] == 5 * 30 + 15 + 25 and dong[3]['Model OCR đọc'] == 'CI 540198' and dong[3]['Giây'] == 10
    assert dong[3]['Kết quả'] == 'Cần kiểm: Model OCR đọc khác: CI 540198'
    DT.rename(tm, DT.plan(tm, kho, {'4.pdf': {'ma': 'CI 540198', 'doi': False}}))
    kho = DT.read_cache(tm)
    del kho['1.pdf']['giay']
    tt, dong = DT.read_journal_rows(tm, kho)
    assert tt['co_giay'] == tt['da_doc'] - 1
    assert next(d for d in dong if d['Tên file'] == 'CI540198.pdf')['Kết quả'] == 'Đã đổi tên theo mã CI 540198'
    assert (DT.duration_text(42.4), DT.duration_text(310), DT.duration_text(3780)) == ('42 giây', '5 phút 10 giây', '1 giờ 3 phút')


def test_thu_muc_va_ten_file_tieng_viet_dau_gop_va_dau_roi(tmp_path, DT, monkeypatch):
    """Đường dẫn dùng nguyên văn (không chuẩn hóa Unicode): thư mục / tên file tiếng Việt dấu gộp (NFC) hay dấu rời (NFD) đều đọc, đổi
    tên, ghi nhật ký được; mỗi thư mục một bộ nhớ riêng."""
    import unicodedata
    monkeypatch.setattr(DT, 'read_pdf_code', lambda p, luong=None: _muc('CI 540241'))
    bo_nho = set()
    for kieu in ('NFC', 'NFD'):
        tm = tmp_path / unicodedata.normalize(kieu, 'Hồ sơ quét Cẩm Lý') / unicodedata.normalize(kieu, 'Đợt 1 — tổ dân phố số 3')
        ten = unicodedata.normalize(kieu, 'hồ sơ số 61 (bản quét lại).pdf')
        pdf_gia(tm / ten)
        kho, _ = DT.read_folder(tm)
        assert list(kho) == [ten]
        kq, ten_nk = DT.rename(tm, DT.plan(tm, kho))
        assert kq == [(ten, 'CI540241.pdf', '')] and _ten(tm) == ['CI540241.pdf', ten_nk]
        nk = DT.read_journal(tm)
        assert (nk[0]['Tên cũ'], nk[0]['Tên mới']) == (unicodedata.normalize('NFC', ten), 'CI540241.pdf')      # nhật ký đọc ra dạng NFC
        assert DT.plan(tm, DT.read_cache(tm))[0]['tinh_trang'] == 'da_dung'
        assert DT.nearest_folder(str(tm)) == str(tm) == DT.nearest_folder()
        bo_nho.add(DT.cache_file(tm))
    assert len(bo_nho) == 2


def test_ke_hoach_tien_to_le_sua_tay_trung_va_da_dung(tmp_path, DT, monkeypatch):
    kq = {'1.pdf': _muc('CI 540230'), '2.pdf': _muc('CI 540229'), '3.pdf': _muc('CI 540228'), '4.pdf': _muc('CL 540198'),
          '5.pdf': _muc('CI 540212', True, 'nhieu_ung_vien'), '6.pdf': _muc(None, True, 'trang_noi_dung', khung=False),
          'CI540226.pdf': _muc('CI 540226'), '8.pdf': _muc('CI 540230'), '9.pdf': _muc('CI 540227')}
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, kq)
    kho, _ = DT.read_folder(tm)
    pdf_gia(tm / '9.pdf', pages=3)                                                     # đổi sau khi đọc → Chưa đọc
    kh = {d['ten']: d for d in DT.plan(tm, kho)}
    assert [d['ten'] for d in DT.plan(tm, kho)][:3] == ['1.pdf', '2.pdf', '3.pdf']
    assert (kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi'], kh['2.pdf']['ten_moi'], kh['2.pdf']['nguon']) == ('chac', True, 'CI540229.pdf', 'Máy đọc')
    # "CL" chỉ gặp một lần giữa nhiều "CI" → cần kiểm, không tick sẵn (đo 10/11/2026: chữ I mất chân đọc thành L, chắc 4/4 phiếu)
    assert (kh['4.pdf']['tinh_trang'], kh['4.pdf']['doi'], kh['4.pdf']['ghi_chu']) == ('can_kiem', False, DT.REASON_NAME['tien_to_le'])
    assert (kh['5.pdf']['tinh_trang'], kh['5.pdf']['doi'], kh['5.pdf']['ghi_chu']) == ('can_kiem', False, DT.REASON_NAME['nhieu_ung_vien'])
    assert (kh['6.pdf']['tinh_trang'], kh['6.pdf']['ten_moi'], kh['6.pdf']['doi']) == ('khong_ma', '', False)
    assert (kh['CI540226.pdf']['tinh_trang'], kh['CI540226.pdf']['doi']) == ('da_dung', False)
    # cùng mã, cả hai Chắc: file đứng trước giữ tên, file sau chuyển vào _trung (test_trung_ma_chuyen_vao_thu_muc_trung)
    assert (kh['1.pdf']['tinh_trang'], kh['1.pdf']['doi'], kh['8.pdf']['tinh_trang'], kh['8.pdf']['ten_moi']) == \
        ('chac', True, 'trung_chuyen', '_trung/CI540230 (2).pdf')
    assert (kh['9.pdf']['tinh_trang'], kh['9.pdf']['doi']) == ('chua_doc', False)
    assert DT.odd_prefix({'a': 'CI 1', 'b': 'CI 2', 'c': 'CL 3'}) == set()              # lô nhỏ: chưa đủ căn cứ
    # bảng trên trang: gõ lại mã (thường / liền đều được) = Sửa tay và đồng ý đổi; tick dòng cần kiểm; bỏ tick dòng chắc; gõ sai dạng
    sua = {'4.pdf': {'ma': 'ci540198', 'doi': False}, '5.pdf': {'ma': 'CI 540212', 'doi': True}, '2.pdf': {'ma': 'CI 540229', 'doi': False},
           '6.pdf': {'ma': 'CI 5402', 'doi': True}, '8.pdf': {'ma': 'CI 540231', 'doi': False}, '3.pdf': {'ma': '', 'doi': True}}
    kh = {d['ten']: d for d in DT.plan(tm, kho, sua)}
    assert (kh['4.pdf']['ma'], kh['4.pdf']['tinh_trang'], kh['4.pdf']['nguon'], kh['4.pdf']['doi'], kh['4.pdf']['ten_moi']) == \
        ('CI 540198', 'sua_tay', 'Sửa tay', True, 'CI540198.pdf')
    assert (kh['5.pdf']['tinh_trang'], kh['5.pdf']['nguon'], kh['5.pdf']['doi']) == ('can_kiem', 'Máy đọc', True)
    assert (kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi']) == ('chac', False)
    assert (kh['6.pdf']['tinh_trang'], kh['6.pdf']['doi']) == ('ma_sai', False) and 'ví dụ CI 540241' in kh['6.pdf']['ghi_chu']
    assert (kh['8.pdf']['tinh_trang'], kh['8.pdf']['doi']) == ('sua_tay', False)        # dòng vốn tick sẵn: theo ô tick, người dùng đã bỏ
    assert (kh['1.pdf']['tinh_trang'], kh['1.pdf']['doi']) == ('chac', True)            # 8.pdf sửa mã → hết trùng
    assert (kh['3.pdf']['tinh_trang'], kh['3.pdf']['doi']) == ('khong_ma', False)       # xóa mã → không đổi


def test_doi_ten_khong_ghi_de_ghi_nhat_ky_va_chuyen_bo_nho(tmp_path, DT, monkeypatch):
    tm, da_doc = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230'), '2.pdf': _muc('CI 540229'), '3.pdf': _muc('CI 540228'),
                                                      '4.pdf': _muc('CE 902771', True, 'mot_phieu')})
    kho, _ = DT.read_folder(tm)
    kh = DT.plan(tm, kho, {'4.pdf': {'ma': 'CE 902771', 'doi': False}})
    (tm / 'CI540229.pdf').write_bytes(b'file khac da co')                          # đích đã có → không ghi đè
    (tm / '3.pdf').unlink()                                                            # file biến mất sau khi lập kế hoạch
    kq, ten_nk = DT.rename(tm, kh)
    assert kq == [('1.pdf', 'CI540230.pdf', ''), ('2.pdf', 'CI540229.pdf', 'thư mục đã có file cùng tên'),
                  ('3.pdf', 'CI540228.pdf', 'không còn file này trong thư mục')]
    assert re.fullmatch(r'nhat_ky_doi_ten_\d{8}_\d{6}\.xlsx', ten_nk)                   # mỗi lần bấm Đổi tên một file nhật ký riêng
    assert _ten(tm) == ['2.pdf', '4.pdf', 'CI540229.pdf', 'CI540230.pdf', ten_nk]
    assert (tm / 'CI540229.pdf').read_bytes() == b'file khac da co'
    nk = DT.read_journal(tm)
    assert [(r['Tên cũ'], r['Tên mới'], r['Kết quả']) for r in nk[::-1]] == [
        ('1.pdf', 'CI540230.pdf', 'Đã đổi'), ('2.pdf', 'CI540229.pdf', 'Không đổi: thư mục đã có file cùng tên'),
        ('3.pdf', 'CI540228.pdf', 'Không đổi: không còn file này trong thư mục')]
    assert nk[-1]['Mã GCN'] == 'CI 540230' and nk[-1]['Nguồn mã'] == 'Máy đọc' and nk[-1]['Máy đọc'].startswith('RapidOCR: CI 540230 (4 phiếu')
    assert nk[-1]['Thời điểm'] and nk[-1]['Máy']
    # file đã đổi: bộ nhớ theo sang tên mới (không phải đọc lại), giờ là Đã đúng tên; file lạ trùng tên đích thì chưa đọc
    kho = DT.read_cache(tm)
    assert 'CI540230.pdf' in kho and '1.pdf' not in kho and da_doc == ['1.pdf', '2.pdf', '3.pdf', '4.pdf']
    kh = {d['ten']: d for d in DT.plan(tm, kho)}
    assert kh['CI540230.pdf']['tinh_trang'] == 'da_dung' and kh['CI540229.pdf']['tinh_trang'] == 'chua_doc'
    assert (kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi'], kh['2.pdf']['ghi_chu']) == ('trung', False, 'Thư mục đã có file CI540229.pdf')
    # lần đổi sau ghi file nhật ký KHÁC (cùng giây thì thêm _2); trang gộp mọi file, mới nhất trước; dòng Sửa tay ghi nguồn
    kq, ten_nk2 = DT.rename(tm, DT.plan(tm, kho, {'4.pdf': {'ma': 'CE 902772', 'doi': False}}))
    assert kq == [('4.pdf', 'CE902772.pdf', '')] and ten_nk2 != ten_nk and [f.name for f in DT.journal_list(tm)] == [ten_nk2, ten_nk]
    nk = DT.read_journal(tm)
    assert len(nk) == 4 and (nk[0]['Tên mới'], nk[0]['Mã GCN'], nk[0]['Nguồn mã']) == ('CE902772.pdf', 'CE 902772', 'Sửa tay')
    assert [d['File nhật ký'] for d in nk] == [ten_nk2, ten_nk, ten_nk, ten_nk]
    # mã sửa tay đã duyệt được nhớ: file vừa đổi là Đã đúng tên, không bị đề xuất đổi ngược về mã máy đọc (CE 902771)
    kh = {d['ten']: d for d in DT.plan(tm, DT.read_cache(tm))}
    assert (kh['CE902772.pdf']['tinh_trang'], kh['CE902772.pdf']['ma']) == ('da_dung', 'CE 902772')
    assert DT.rename(tm, DT.plan(tm, DT.read_cache(tm))) == ([], None) and len(DT.journal_list(tm)) == 2      # không còn gì để đổi: không ghi file


def test_loi_ghi_sau_khi_doi_bao_dung_file_da_doi(tmp_path, DT, monkeypatch):
    """Lỗi 10/11/2026: ghi bộ nhớ / nhật ký lỗi SAU os.rename → OSError, trang báo "Chưa đổi tên file nào" dù file đã đổi thật. Nay
    DaDoiChuaGhiDu mang kết quả thật (không phải OSError); phần ghi còn lại vẫn làm (nhật ký có khi chỉ bộ nhớ lỗi)."""
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230'), '2.pdf': _muc('CI 540229')})
    kho, _ = DT.read_folder(tm)
    monkeypatch.setattr(DT, '_save_cache', lambda *a: (_ for _ in ()).throw(PermissionError(13, 'Permission denied')))
    with pytest.raises(DT.RenamedNotFullyWritten, match='Đã đổi tên 1 file nhưng chưa ghi được bộ nhớ mã đã duyệt') as e:
        DT.rename(tm, DT.plan(tm, kho, {'2.pdf': {'ma': 'CI 540229', 'doi': False}}))
    assert not isinstance(e.value, OSError)
    assert e.value.result == [('1.pdf', 'CI540230.pdf', '')] and (tm / 'CI540230.pdf').is_file() and not (tm / '1.pdf').exists()
    assert e.value.name_nk and [d['Tên mới'] for d in DT.read_journal(tm)] == ['CI540230.pdf']
    monkeypatch.setattr(DT, '_save_journal', lambda *a: (_ for _ in ()).throw(OSError(28, 'No space left on device')))
    with pytest.raises(DT.RenamedNotFullyWritten, match='và file nhật ký của lần này') as e:
        DT.rename(tm, DT.plan(tm, DT.read_cache(tm)))
    assert e.value.name_nk is None and e.value.result[0][2] == '' and not list(tm.glob('*.tmp'))
    with pytest.raises(OSError):                                            # không file nào đổi được: lỗi ghi ném nguyên như cũ
        DT.rename(tm, [{'doi': True, 'tinh_trang': next(iter(DT.RENAMEABLE)), 'ten': 'khong_co.pdf', 'ten_moi': 'X1.pdf', 'ma': 'X 1',
                         'nguon': '', 'may_doc': ''}])


def test_trung_ma_chuyen_vao_thu_muc_trung(tmp_path, DT, monkeypatch):
    """Người dùng chốt 10/11/2026: nhiều file cùng mã, file nào cũng chắc → một file giữ tên <Mã>.pdf (file đang mang sẵn tên đó, không
    thì file đứng trước), các file còn lại chuyển vào _trung/<Mã> (2).pdf…, nhật ký ghi Trùng. Có file Cần kiểm trong nhóm → không tự
    xử lý (máy có thể đọc sai một file)."""
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230'), '8.pdf': _muc('CI 540230'), '3.pdf': _muc('CI 540228'),
                                                 'CI540228.pdf': _muc('CI 540228'), '5.pdf': _muc('CI 540229'),
                                                 '6.pdf': _muc('CI 540229', True, 'mot_phieu')})
    kho, _ = DT.read_folder(tm)
    pdf_gia(tm / '_trung' / 'CI540230 (2).pdf')                                         # lần trước đã chuyển một bản: không đè, đánh số tiếp
    kh = {d['ten']: d for d in DT.plan(tm, kho)}
    assert (kh['1.pdf']['tinh_trang'], kh['1.pdf']['ten_moi'], kh['1.pdf']['doi']) == ('chac', 'CI540230.pdf', True)
    assert (kh['8.pdf']['tinh_trang'], kh['8.pdf']['ten_moi'], kh['8.pdf']['doi'], kh['8.pdf']['ghi_chu']) == \
        ('trung_chuyen', '_trung/CI540230 (3).pdf', True, 'Cùng mã với 1.pdf — chuyển vào _trung')
    assert (kh['3.pdf']['tinh_trang'], kh['3.pdf']['ten_moi']) == ('trung_chuyen', '_trung/CI540228 (2).pdf')   # file đã mang tên giữ tên
    assert kh['CI540228.pdf']['tinh_trang'] == 'da_dung'
    assert [(kh[t]['tinh_trang'], kh[t]['doi']) for t in ('5.pdf', '6.pdf')] == [('trung', False)] * 2
    # bỏ tick file giữ tên → không tự chuyển file kia; tick lại / Nối -GCN vào tên → đánh số theo tên đó
    kh = {d['ten']: d for d in DT.plan(tm, kho, {'1.pdf': {'ma': 'CI 540230', 'doi': False}})}
    assert [(kh[t]['tinh_trang'], kh[t]['doi']) for t in ('1.pdf', '8.pdf')] == [('trung', False)] * 2
    assert {d['ten']: d['ten_moi'] for d in DT.plan(tm, kho, gcn=True)}['8.pdf'] == '_trung/CI540230-GCN (2).pdf'
    kq, ten_nk = DT.rename(tm, DT.plan(tm, kho))
    assert kq == [('1.pdf', 'CI540230.pdf', ''), ('3.pdf', '_trung/CI540228 (2).pdf', ''), ('8.pdf', '_trung/CI540230 (3).pdf', '')]
    assert _ten(tm) == ['5.pdf', '6.pdf', 'CI540228.pdf', 'CI540230.pdf', '_trung', ten_nk]
    assert sorted(p.name for p in (tm / '_trung').iterdir()) == ['CI540228 (2).pdf', 'CI540230 (2).pdf', 'CI540230 (3).pdf']
    nk = {r['Tên cũ']: r for r in DT.read_journal(tm)}
    assert (nk['8.pdf']['Tên mới'], nk['8.pdf']['Kết quả']) == ('_trung/CI540230 (3).pdf', 'Trùng mã với CI540230.pdf — đã chuyển vào _trung')
    kho = DT.read_cache(tm)
    assert '8.pdf' not in kho and '3.pdf' not in kho and 'CI540230.pdf' in kho
    assert {d['ten']: d['tinh_trang'] for d in DT.plan(tm, kho)} == {'5.pdf': 'trung', '6.pdf': 'trung', 'CI540228.pdf': 'da_dung',
                                                                        'CI540230.pdf': 'da_dung'}
    # dòng Cần kiểm người dùng đã xem ảnh và tick → tính là chắc; file giữ tên đổi hỏng → file trùng để nguyên, ghi lý do
    kh = DT.plan(tm, kho, {'6.pdf': {'ma': 'CI 540229', 'doi': True}})
    assert [(d['ten'], d['tinh_trang']) for d in kh if d['ten'] in ('5.pdf', '6.pdf')] == [('5.pdf', 'chac'), ('6.pdf', 'trung_chuyen')]
    (tm / '5.pdf').unlink()
    kq, _ = DT.rename(tm, kh)
    assert kq == [('5.pdf', 'CI540229.pdf', 'không còn file này trong thư mục'),
                  ('6.pdf', '_trung/CI540229 (2).pdf', 'chưa có file CI540229.pdf giữ mã này nên chưa chuyển')]
    assert (tm / '6.pdf').is_file()


def test_thu_muc_khong_ghi_duoc_thi_khong_doi_va_nhat_ky_cu_hong_bo_qua(tmp_path, DT, monkeypatch):
    """File nhật ký tạm được tạo TRƯỚC khi đổi: thư mục không ghi được → OSError, chưa file nào bị đổi. Nhật ký kiểu cũ (một file
    nhat_ky_doi_ten.xlsx ghi nối) vẫn đọc, xếp sau các file theo lần; file nhật ký hỏng thì bỏ qua, không chặn đổi tên."""
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230'), '2.pdf': _muc('CI 540229')})
    kho, _ = DT.read_folder(tm)
    that = DT.tempfile.mkstemp
    monkeypatch.setattr(DT.tempfile, 'mkstemp', lambda **kw: (_ for _ in ()).throw(PermissionError(13, 'Permission denied')))
    with pytest.raises(OSError):
        DT.rename(tm, DT.plan(tm, kho))
    assert _ten(tm) == ['1.pdf', '2.pdf'] and DT.read_journal(tm) == []
    monkeypatch.setattr(DT.tempfile, 'mkstemp', that)
    kq, ten_nk = DT.rename(tm, DT.plan(tm, kho, {'2.pdf': {'ma': 'CI 540229', 'doi': False}}))
    assert kq == [('1.pdf', 'CI540230.pdf', '')]
    (tm / 'nhat_ky_doi_ten.xlsx').write_bytes((tm / ten_nk).read_bytes())               # nhật ký kiểu cũ của bản thí điểm đầu
    (tm / 'nhat_ky_doi_ten_20260101_000000.xlsx').write_bytes(b'khong phai excel')      # file hỏng
    assert [f.name for f in DT.journal_list(tm)] == [ten_nk, 'nhat_ky_doi_ten_20260101_000000.xlsx', 'nhat_ky_doi_ten.xlsx']
    assert [d['File nhật ký'] for d in DT.read_journal(tm)] == [ten_nk, 'nhat_ky_doi_ten.xlsx']
    kq, _ = DT.rename(tm, DT.plan(tm, DT.read_cache(tm)))
    assert kq == [('2.pdf', 'CI540229.pdf', '')] and len(DT.read_journal(tm)) == 3


def test_nhat_ky_chu_bang_dau_bang_la_o_chu(tmp_path, DT, monkeypatch):
    """BM-9: tên file / mã '=…' trong hai file nhật ký (đổi tên, đọc mã) là ô chữ — không thành công thức khi mở, đọc lại đúng chữ."""
    import openpyxl
    f = tmp_path / f'{DT.JOURNAL_PREFIX}_20261128_000000.xlsx'
    DT._save_journal(f, [{'Thời điểm': '2026-11-28 08:00:00', 'Tên cũ': '=1+1.pdf', 'Tên mới': '=HYPERLINK("http://x.invalid").pdf',
                         'Mã GCN': 'CI 540230', 'Kết quả': ''}])
    (d,) = DT._read_one_journal(f)
    assert (d['Tên cũ'], d['Tên mới']) == ('=1+1.pdf', '=HYPERLINK("http://x.invalid").pdf')
    monkeypatch.setattr(DT, 'read_journal_rows', lambda tm, kho: ({}, [{'Tên file': '=x.pdf', 'Đọc lúc': None, 'Mã máy đọc': '=1'}]))
    ws = openpyxl.load_workbook(tmp_path / DT._save_read_journal(tmp_path, {}, ['=x.pdf'])).active
    for w in (ws, openpyxl.load_workbook(f).active):
        assert not [c.coordinate for hang in w.iter_rows() for c in hang if c.data_type == 'f']
    assert (ws.cell(2, 3).value, ws.cell(2, 5).value) == ('=x.pdf', '=1')          # Tên file, Mã máy đọc


# Chữ RapidOCR đọc thật trên bản quét (13/11/2026): chữ có dấu hay rụng — mẫu nhận trang phải chịu được
_BIA = [['CNG HOA XA HI CHU NGHA VIT NAM', 0.5, 0.1, 0.9, 0.12, 0.9], ['GIY CHNG NHN', 0.6, 0.4, 0.8, 0.45, 0.95],
        ['QUYEN SU DUNG DAT', 0.6, 0.46, 0.8, 0.48, 0.9], ['DE 545293', 0.8, 0.9, 0.9, 0.92, 0.99]]
_BIA_CHI_MA = [['Ni dung thay di va co s phap ly', 0.1, 0.1, 0.3, 0.12, 0.9], ['DE 545294', 0.8, 0.9, 0.9, 0.92, 0.99]]
_TRONG = [['II. Tha dt, nha  va tai sn khac gn lin voi dt', 0.1, 0.1, 0.4, 0.12, 0.9], ['5. Cay lau nam: -/-', 0.1, 0.5, 0.3, 0.52, 0.9],
          ['3. Cong trinh xay dng khac: -/-', 0.1, 0.4, 0.3, 0.42, 0.9], ['S vao s cp GCN: CH 000041', 0.1, 0.9, 0.3, 0.92, 0.9]]
_TRONG_NHIEU = [['IV. Nhng thay di sau khi cp giy chng nhn', 0.5, 0.5, 0.9, 0.52, 0.8], ['n n kh t in', 0.1, 0.2, 0.2, 0.22, 0.6]]
_QUYET_DINH = [['QUYET DINH', 0.4, 0.2, 0.6, 0.22, 0.9], ['Ve viec giao dat, giao rung va cap Giay chung nhan quyen su dung dat cho', 0.1, 0.25, 0.9, 0.27, 0.9],
               ['So: 2870/QD-UBND', 0.1, 0.1, 0.3, 0.12, 0.9]]
_CCCD = [['IDVNM0770017259011077001725<<3', 0.1, 0.5, 0.9, 0.55, 0.97], ['011089005525', 0.3, 0.3, 0.6, 0.35, 0.95]]


def _may_doc_gia(DT, monkeypatch, cac_trang):
    """RapidOCR giả: trang thứ i của PDF đọc ra cac_trang[i] (dòng khung_dong); code_suggestion.read_code giả trả mã có trong các dòng đó.
    → danh sách cỡ ảnh các trang bìa đã đưa cho read_code."""
    thu_tu, hien, goi = iter(cac_trang), [], []
    monkeypatch.setattr(DT.toa_do, 'has_rapidocr', lambda: True)
    monkeypatch.setattr(DT.toa_do, 'row_frames', lambda img, luong=None: (hien.append(next(thu_tu)), hien[-1])[1])

    def doc_ma(img, luong=None):
        goi.append(img.size)
        ma = next((m.group(0) for d in hien[-1] for m in [re.fullmatch(r'[A-Z]{2} \d{6}', d[0])] if m), None)
        return {'ma': ma, 'can_kiem': not ma, 'ung_vien': [ma] if ma else [], 'ly_do': '' if ma else 'khong_doc_duoc',
                'phieu': {ma: {'phieu': 4, 'diem': 0.99, 'sach': True}} if ma else {}, 'khung': [0.5, 0.8, 0.7, 0.84] if ma else None}
    monkeypatch.setattr(DT.goi_y_ma, 'read_code', doc_ma)
    return goi


def test_loai_trang_bia_mat_trong_va_giay_to_khac(DT):
    assert DT._page_kind(_BIA)[0] == DT._page_kind(_BIA_CHI_MA)[0] == 'bia'            # dòng tiêu đề đứng riêng, hoặc chỉ có số phát hành
    assert DT._page_kind(_TRONG) == ('trong', 3) and DT._page_kind(_TRONG_NHIEU) == ('khac', 1)
    # quyết định nhắc "cấp Giấy chứng nhận" trong câu, CCCD có dãy chữ + số: không phải bìa; số vào sổ "CH 000041" không phải số phát hành
    assert DT._page_kind(_QUYET_DINH)[0] == DT._page_kind(_CCCD)[0] == DT._page_kind([])[0] == 'khac'
    # dòng mã máy đọc mặt sau CCCD đọc ra "A 01020106" (Doc0007.pdf trang 11, 13/11/2026): không phải số phát hành → không phải bìa
    assert DT._page_kind([['7>>>>>>>>>>>A01020106', 0.3, 0.39, 0.68, 0.41, 0.73]])[0] == 'khac'
    assert DT._page_kind([["GIAY CHU'NG NHAN", 0, 0, 1, 1, 0.9]])[0] == DT._page_kind([['GIAY CHUPNG NHAN', 0, 0, 1, 1, 0.9]])[0] == 'bia'


def test_doc_ma_pdf_quet_moi_trang_tim_gcn_o_giua_va_cuoi_file(tmp_path, DT, monkeypatch):
    """Người dùng 13/11/2026: GCN nằm lẫn giữa / cuối file hồ sơ, có file nhiều GCN. Quét mọi trang; mỗi GCN = bìa + trang mặt trong
    liền sau (trang ngay sau bìa chỉ cần một từ khóa); giấy tờ khác không thuộc GCN nào; ảnh trả về cắt quanh khung dòng mã."""
    pdf = pdf_gia(tmp_path / 'a.pdf', pages=8, size=(120, 80))
    goi = _may_doc_gia(DT, monkeypatch, [_QUYET_DINH, _CCCD, _BIA, _TRONG, _BIA_CHI_MA, _TRONG_NHIEU, _TRONG, _QUYET_DINH])
    buoc = []
    kq = DT.read_pdf_code(pdf, report_page=lambda i, n: buoc.append((i, n)))
    assert buoc == [(i, 8) for i in range(8)] and kq['so_trang'] == 8
    assert [(g['ma'], g['trang'], g['cac_trang'], g['can_kiem'], g['ly_do']) for g in kq['gcn']] == [
        ('DE 545293', 3, [3, 4], False, ''), ('DE 545294', 5, [5, 6, 7], True, 'nhieu_trang')]
    assert (kq['ma'], kq['trang'], kq['khung']) == ('DE 545293', 3, [0.5, 0.8, 0.7, 0.84])     # các khóa đầu: GCN đầu tiên
    assert goi == [(DT.EDGE, round(DT.EDGE * 80 / 120))] * 2                            # chỉ trang bìa mới đọc mã đủ biến thể, dựng cạnh dài EDGE px
    from PIL import Image
    import io
    w, h = Image.open(io.BytesIO(kq['gcn'][1]['anh'])).size
    assert w / h > 3 and w <= 640                                                       # dải ngang quanh dòng mã, không phải cả trang
    # một GCN ở cuối file: không có danh sách 'gcn' (đổi tên cả file), vẫn biết GCN ở trang nào
    _may_doc_gia(DT, monkeypatch, [_QUYET_DINH] * 6 + [_BIA, _TRONG])
    kq = DT.read_pdf_code(pdf)
    assert (kq['ma'], kq['trang'], kq['cac_trang'], kq['gcn'], kq['can_kiem']) == ('DE 545293', 7, [7, 8], [], False)
    # file hai GCN mà một GCN chỉ có bìa → cần kiểm; bìa không đọc ra mã vẫn là một GCN (chưa có mã)
    _may_doc_gia(DT, monkeypatch, [_BIA, _BIA_CHI_MA, _TRONG, [['GIAY CHUNG NHAN', 0, 0, 1, 1, 0.9]], _TRONG] + [[]] * 3)
    kq = DT.read_pdf_code(pdf)
    assert [(g['ma'], g['cac_trang'], g['ly_do']) for g in kq['gcn']] == [('DE 545293', [1], 'mot_trang'), ('DE 545294', [2, 3], ''),
                                                                         (None, [4, 5], 'khong_doc_duoc')]
    # bìa không khoanh được dòng mã: ảnh góc dưới phải của bìa (đọc được số để gõ tay), không phải cả trang thu nhỏ
    w, h = Image.open(io.BytesIO(kq['gcn'][2]['anh'])).size
    assert w == 900 and 530 < h < 550                                                   # nửa phải × 45 % dưới của trang 3:2
    # không trang nào là bìa: không có mã, ảnh cả trang 1 thu nhỏ; máy đọc lỗi ở trang → không dừng cả file
    _may_doc_gia(DT, monkeypatch, [_QUYET_DINH, _CCCD] * 4)
    kq = DT.read_pdf_code(pdf)
    assert (kq['ma'], kq['trang'], kq['ly_do'], kq['khung'], kq['gcn'], kq['so_trang']) == (None, None, 'khong_thay_bia', None, [], 8)
    assert max(Image.open(io.BytesIO(kq['anh'])).size) == 900
    monkeypatch.setattr(DT.toa_do, 'row_frames', lambda img, luong=None: (_ for _ in ()).throw(RuntimeError('model')))
    assert DT.read_pdf_code(pdf)['ly_do'] == 'bien_the_loi'
    (tmp_path / 'hong.pdf').write_bytes(b'khong phai pdf')
    assert DT.read_pdf_code(tmp_path / 'hong.pdf')['ly_do'] == 'pdf_loi'
    monkeypatch.setattr(DT.toa_do, 'has_rapidocr', lambda: False)
    assert DT.read_pdf_code(pdf)['ly_do'] == 'khong_rapidocr'


def _so_trang(pdf):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf))
    try:
        return [tuple(round(x) for x in doc[i].get_size()) for i in range(len(doc))]
    finally:
        doc.close()


def _pdf_nhieu_co(path, cac_co):
    """PDF giả mỗi trang một cỡ riêng (nhận ra trang nào được cắt sang file mới)."""
    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True)
    imgs = [Image.new('RGB', co, 'white') for co in cac_co]
    imgs[0].save(path, save_all=True, append_images=imgs[1:])
    return path


def test_file_nhieu_gcn_tach_tung_gcn_ra_file_rieng_va_chuyen_file_goc(tmp_path, DT, monkeypatch):
    """Người dùng chốt 13/11/2026: file có từ hai GCN → mỗi GCN một dòng, bấm Đổi tên là cắt riêng CÁC TRANG GCN thành <Mã>.pdf (giấy tờ
    khác không theo); file gốc tách đủ mọi GCN thì chuyển vào _goc, chưa đủ thì ở lại tách tiếp; file MỘT GCN vẫn đổi tên cả file. Mọi
    việc ghi nhật ký Excel: lượt đọc một file, lần đổi tên / tách một file."""
    tm = tmp_path / 'quet'
    co = [(60 + i, 40) for i in range(8)]
    _pdf_nhieu_co(tm / 'gop.pdf', co)
    pdf_gia(tm / 'mot.pdf', pages=4)
    gop = {**_muc('DE 545293'), 'trang': 3, 'cac_trang': [3, 4], 'so_trang': 8}
    gop['gcn'] = [{**_muc('DE 545293'), 'trang': 3, 'cac_trang': [3, 4]}, {**_muc('DE 545294', True, 'mot_phieu'), 'trang': 5, 'cac_trang': [5, 6]},
                  {**_muc(None, True, 'khong_doc_duoc', khung=False), 'trang': 7, 'cac_trang': [7, 8]}]
    mot = {**_muc('DE 545146'), 'trang': 3, 'cac_trang': [3, 4], 'so_trang': 4, 'gcn': []}
    monkeypatch.setattr(DT, 'read_pdf_code', lambda p, luong=None: {'gop.pdf': gop, 'mot.pdf': mot}[p.name])
    thong_ke = {}
    kho, _ = DT.read_folder(tm, notice_list=thong_ke)
    # nhật ký đọc mã ra Excel: mỗi GCN một dòng kèm trang
    assert re.fullmatch(r'nhat_ky_doc_ma_\d{8}_\d{6}\.xlsx', thong_ke['nhat_ky']) and DT.journal_list(tm) == []
    import openpyxl
    hang = list(openpyxl.load_workbook(tm / thong_ke['nhat_ky'])[DT.SHEET].iter_rows(values_only=True))
    assert list(hang[0]) == DT.READ_JOURNAL_COLUMN and [(r[2], r[3], r[4], r[5].split(':')[0]) for r in hang[1:]] == [
        ('gop.pdf', '3–4', 'DE 545293', 'Chắc'), ('gop.pdf', '5–6', 'DE 545294', 'Cần kiểm'), ('gop.pdf', '7–8', None, 'Chưa có mã'),
        ('mot.pdf', '3–4', 'DE 545146', 'Chắc')]
    assert DT.read_row('gop.pdf', kho['gop.pdf'])['Mã máy đọc'] == '3 GCN'             # bảng chạy trực tiếp: một dòng tóm tắt cho file gộp
    tt, dong = DT.read_journal_rows(tm, kho)
    assert (tt['tep'], tt['da_doc'], tt['ra_ma'], tt['khong_ma'], tt['chac'], tt['can_kiem']) == (2, 2, 3, 1, 2, 1) and len(dong) == 4
    kh = DT.plan(tm, kho)
    assert [(d['khoa'], d['ten'], d['tach'], d['trang'], d['tinh_trang'], d['doi'], d['ten_moi']) for d in kh] == [
        ('gop.pdf|0', 'gop.pdf', True, '3–4', 'chac', True, 'DE545293.pdf'), ('gop.pdf|1', 'gop.pdf', True, '5–6', 'can_kiem', False, 'DE545294.pdf'),
        ('gop.pdf|2', 'gop.pdf', True, '7–8', 'khong_ma', False, ''), ('mot.pdf', 'mot.pdf', False, '3–4', 'chac', True, 'DE545146.pdf')]
    assert DT.item_of(kho, 'gop.pdf|1')['ma'] == 'DE 545294' and DT.item_of(kho, 'mot.pdf') is kho['mot.pdf'] and DT.item_of(kho, 'gop.pdf|9') is None
    # lần 1: tách GCN chắc + đổi tên file một GCN; file gộp còn GCN chưa tách → ở lại
    kq, ten_nk = DT.rename(tm, kh)
    assert kq == [('mot.pdf', 'DE545146.pdf', ''), ('gop.pdf', 'DE545293.pdf', '')]
    assert _ten(tm) == ['DE545146.pdf', 'DE545293.pdf', 'gop.pdf', ten_nk]
    assert _so_trang(tm / 'DE545293.pdf') == co[2:4] and _so_trang(tm / 'DE545146.pdf') == [(60, 40)] * 4 and _so_trang(tm / 'gop.pdf') == co
    nk = DT.read_journal(tm)[::-1]
    assert [(r['Tên cũ'], r['Trang'], r['Tên mới'], r['Kết quả']) for r in nk] == [
        ('mot.pdf', '', 'DE545146.pdf', 'Đã đổi'), ('gop.pdf', '3–4', 'DE545293.pdf', 'Đã tách ra file riêng')]
    kho = DT.read_cache(tm)
    kh = {d['khoa']: d for d in DT.plan(tm, kho)}
    assert (kh['gop.pdf|0']['tinh_trang'], kh['gop.pdf|0']['doi'], kh['gop.pdf|0']['ghi_chu']) == ('da_tach', False, 'Đã tách thành DE545293.pdf')
    assert kh['DE545293.pdf']['tinh_trang'] == kh['DE545146.pdf']['tinh_trang'] == 'da_dung'      # file mới tách: đã chốt mã, không đọc lại
    # hai GCN gõ cùng mã → trùng, không tách; mã trùng file đã có → trùng
    kh = {d['khoa']: d for d in DT.plan(tm, kho, {'gop.pdf|1': {'ma': 'DE 545299'}, 'gop.pdf|2': {'ma': 'de545299'}})}
    assert [(kh[k]['tinh_trang'], kh[k]['doi']) for k in ('gop.pdf|1', 'gop.pdf|2')] == [('trung', False)] * 2
    assert kh['gop.pdf|1']['ghi_chu'] == 'Cùng mã với gop.pdf (trang 7–8)'
    kh = {d['khoa']: d for d in DT.plan(tm, kho, {'gop.pdf|2': {'ma': 'DE 545293'}})}
    assert (kh['gop.pdf|2']['tinh_trang'], kh['gop.pdf|2']['ghi_chu'], kh['DE545293.pdf']['tinh_trang']) == ('trung', 'Cùng mã với DE545293.pdf', 'da_dung')
    # lần 2: tick dòng cần kiểm + gõ mã dòng chưa có mã → tách nốt, file gốc nguyên vẹn chuyển vào _goc
    kq, ten_nk2 = DT.rename(tm, DT.plan(tm, kho, {'gop.pdf|1': {'doi': True}, 'gop.pdf|2': {'ma': 'DE 545295'}}))
    assert kq == [('gop.pdf', 'DE545294.pdf', ''), ('gop.pdf', 'DE545295.pdf', ''), ('gop.pdf', '_goc/gop.pdf', '')]
    assert _ten(tm) == sorted(['DE545146.pdf', 'DE545293.pdf', 'DE545294.pdf', 'DE545295.pdf', '_goc', ten_nk, ten_nk2])
    assert _so_trang(tm / 'DE545295.pdf') == co[6:8] and _so_trang(tm / '_goc' / 'gop.pdf') == co
    nk = DT.read_journal(tm)
    assert (nk[0]['Tên cũ'], nk[0]['Tên mới'], nk[0]['Kết quả']) == ('gop.pdf', '_goc/gop.pdf', 'Đã tách đủ 3 GCN — file gốc chuyển vào _goc')
    assert (nk[1]['Tên mới'], nk[1]['Mã GCN'], nk[1]['Nguồn mã'], nk[1]['Trang']) == ('DE545295.pdf', 'DE 545295', 'Sửa tay', '7–8')
    kho = DT.read_cache(tm)
    assert 'gop.pdf' not in kho and {d['ten']: d['tinh_trang'] for d in DT.plan(tm, kho)} == {
        t: 'da_dung' for t in ('DE545146.pdf', 'DE545293.pdf', 'DE545294.pdf', 'DE545295.pdf')}
    assert DT.read_folder(tm)[0] == kho                                                 # file vừa tách không phải đọc lại


def test_tach_khong_ghi_de_va_doc_lai_giu_gcn_da_tach(tmp_path, DT, monkeypatch):
    tm = tmp_path / 'quet'
    pdf_gia(tm / 'gop.pdf', pages=4)
    gop = {**_muc('DE 545293'), 'trang': 1, 'cac_trang': [1, 2], 'so_trang': 4,
           'gcn': [{**_muc('DE 545293'), 'trang': 1, 'cac_trang': [1, 2]}, {**_muc('DE 545294'), 'trang': 3, 'cac_trang': [3, 4]}]}
    monkeypatch.setattr(DT, 'read_pdf_code', lambda p, luong=None: gop)
    kho, _ = DT.read_folder(tm)
    kh = DT.plan(tm, kho)
    (tm / 'DE545294.pdf').write_bytes(b'file khac da co')                              # đích có sau khi lập kế hoạch → không ghi đè
    kq, _ = DT.rename(tm, kh)
    assert kq == [('gop.pdf', 'DE545293.pdf', ''), ('gop.pdf', 'DE545294.pdf', 'thư mục đã có file cùng tên')]
    assert (tm / 'DE545294.pdf').read_bytes() == b'file khac da co' and (tm / 'gop.pdf').is_file() and not (tm / '_goc').exists()
    assert not list(tm.glob('*.tmp')) and DT.read_journal(tm)[0]['Kết quả'] == 'Không tách: thư mục đã có file cùng tên'
    # Đọc lại từ đầu: GCN đã tách vẫn là đã tách (không đề xuất tách lần nữa)
    DT.reread_from_start(tm)
    kho, _ = DT.read_folder(tm)
    kh = {d['khoa']: d['tinh_trang'] for d in DT.plan(tm, kho)}
    assert kh['gop.pdf|0'] == 'da_tach' and kh['gop.pdf|1'] == 'trung'


def test_muc_bo_nho_kieu_cu_khong_ra_ma_thi_doc_lai(tmp_path, DT, monkeypatch):
    """Bộ nhớ đọc trước 13/11/2026 chỉ xem hai trang đầu: mục không ra mã → coi là chưa đọc (GCN có thể ở giữa / cuối file); mục đã có
    mã hoặc đã duyệt thì giữ, không bắt đọc lại cả thư mục."""
    tm, da_doc = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230'), '2.pdf': _muc(None, True, 'khong_doc_duoc', khung=False)})
    kho, _ = DT.read_folder(tm)
    for muc in kho.values():
        del muc['kieu']
    DT._save_cache(tm, kho)
    assert [d['tinh_trang'] for d in DT.plan(tm, kho)] == ['chac', 'chua_doc']
    DT.read_folder(tm)
    assert da_doc == ['1.pdf', '2.pdf', '2.pdf']


def test_thu_muc_gan_nhat(DT):
    assert DT.nearest_folder() == ''
    assert DT.nearest_folder(r'D:\quet\CH00193') == r'D:\quet\CH00193' == DT.nearest_folder()


@pytest.mark.ma_nguon                       # nạp bản riêng của ocr/toa_do.py theo đường dẫn nguồn (bản đóng gói chỉ có .pyd)
def test_moi_luong_doc_mot_nhan_cpu(tmp_path, DT, monkeypatch):
    """Người dùng 10/11/2026: đồng nghiệp báo "full 100 % CPU kể cả giảm luồng". Đọc lần lượt cũng chỉ một luồng onnxruntime; engine
    RapidOCR đã dựng với số luồng khác (trang khác dựng mặc định) thì dựng lại, cùng số luồng / không chỉ rõ thì dùng lại."""
    goi = []
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230')})
    monkeypatch.setattr(DT, 'read_pdf_code', lambda p, luong=None: (goi.append(luong), _muc('CI 540230'))[1])
    DT.read_folder(tm)
    assert goi == [1]
    import importlib.util
    import rapidocr
    from ocr import toa_do as goc
    spec = importlib.util.spec_from_file_location('toa_do_rieng', goc.__file__)     # bản riêng: conftest đã chặn _lay_engine của bản chung
    toa_do = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(toa_do)
    dung = []
    monkeypatch.setattr(rapidocr, 'RapidOCR', lambda params: dung.append(params) or object())
    monkeypatch.setattr(toa_do, 'max_threads', lambda so_luong_cpu=None: 8)
    e0 = toa_do._get_engine()
    assert toa_do._get_engine(None) is e0 and toa_do._get_engine(8) is e0 and toa_do._get_engine(1) is not e0
    e1 = toa_do._engine
    assert toa_do._get_engine(1) is e1 and toa_do._get_engine() is e1 and len(dung) == 2
    assert [d['EngineConfig.onnxruntime.intra_op_num_threads'] for d in dung] == [8, 1]


def test_doc_song_song_bang_tien_trinh_con_va_lui_ve_doc_lan_luot(tmp_path, DT, monkeypatch):
    """song_song > 1: đọc bằng tiến trình con — ở đây bộ chạy giả chạy ngay trong tiến trình test (không mở tiến trình thật, không
    RapidOCR); số tiến trình không quá số file phải đọc và toa_do.max_processes (GPU: 2), mỗi tiến trình MỘT luồng onnxruntime (số
    luồng đọc = số nhân CPU chiếm); tiến trình con chết giữa chừng → phần còn lại đọc lần lượt và thong_ke báo."""
    from concurrent.futures import BrokenExecutor, Future
    kq = {f'{i}.pdf': _muc(f'CI 54023{i}') for i in range(1, 6)}
    tm, da_doc = _thu_muc(tmp_path, DT, monkeypatch, kq)
    tao, chet = [], set()

    class BoChayGia:
        def __init__(self, max_workers, initializer, initargs):
            tao.append((max_workers, initargs))
            initializer(*initargs)

        def submit(self, ham, duong_dan):
            f = Future()
            if Path(duong_dan).name in chet:
                f.set_exception(BrokenExecutor('tiến trình con chết'))
            else:
                f.set_result(ham(duong_dan))
            return f

        def shutdown(self, wait=True, cancel_futures=False):
            tao.append('đóng')

    monkeypatch.setattr(DT, 'ProcessPoolExecutor', BoChayGia)
    monkeypatch.setattr(DT, 'machine_config', lambda: {'cpu': 'CPU thử', 'nhan': 8, 'luong': 16, 'ram_gb': None, 'ram_trong_gb': None})
    xong, tk = [], {}
    kho, _ = DT.read_folder(tm, parallel=4, after=lambda i, n, ten, muc: xong.append((i, n, ten)), notice_list=tk)
    assert tao == [(4, (1,)), 'đóng'] and DT._PROCESS_FLOW == 1                     # 4 tiến trình × 1 luồng = 4 nhân
    assert sorted(kho) == sorted(kq) and [x[:2] for x in xong] == [(i, 5) for i in range(5)] and {x[2] for x in xong} == set(kq)
    assert (tk['song_song'], tk['song_song_hong'], tk['so_file']) == (4, False, 5) and tk['giay'] >= 0
    assert all(kho[t]['giay'] >= 0 and 'giay_thuc' in kho[t] for t in kq)
    assert DT.read_cache(tm) == kho
    # GPU: mỗi tiến trình 1,2–1,5 GB bộ nhớ card → số tiến trình theo bộ nhớ card của máy (gpu_ceiling, 13/11/2026) dù chọn 4: không
    # đọc được bộ nhớ card → RAPIDOCR_GPU_PROCESSES (2); card 6 GB → 3
    tao.clear()
    DT.reread_from_start(tm)
    monkeypatch.setattr(DT.toa_do, 'has_gpu', lambda: True)
    monkeypatch.setattr(DT.toa_do, 'gpu_type', lambda: 'CUDA')
    monkeypatch.setattr(DT.toa_do, 'gpu_memory_gb', lambda: None)
    DT.read_folder(tm, parallel=4, notice_list=tk)
    assert tao == [(2, (1,)), 'đóng'] and tk['song_song'] == 2
    tao.clear()
    DT.reread_from_start(tm)
    monkeypatch.setattr(DT.toa_do, 'gpu_memory_gb', lambda: 6.0)
    DT.read_folder(tm, parallel=4, notice_list=tk)
    assert tao == [(3, (1,)), 'đóng'] and tk['song_song'] == 3
    monkeypatch.setattr(DT.toa_do, 'has_gpu', lambda: False)
    monkeypatch.setattr(DT.toa_do, 'gpu_type', lambda: '')
    # 8 luồng cho 2 file → chỉ 2 tiến trình; một file → không mở tiến trình con
    tao.clear()
    for ten in ('6.pdf', '7.pdf'):
        kq[ten] = _muc('CI 54024' + ten[0])
        pdf_gia(tm / ten)
    DT.read_folder(tm, parallel=8, notice_list=tk)
    assert tao == [(2, (1,)), 'đóng'] and tk['song_song'] == 2
    tao.clear()
    kq['8.pdf'] = _muc('CI 540248')
    pdf_gia(tm / '8.pdf')
    DT.read_folder(tm, parallel=8, notice_list=tk)
    assert tao == [] and (tk['song_song'], tk['song_song_hong'], tk['so_file']) == (1, False, 1)
    # tiến trình con chết: các file chưa xong được đọc lần lượt, không mất file nào
    tao.clear()
    for ten in ('a.pdf', 'b.pdf', 'c.pdf'):
        kq[ten] = _muc('CE 90277' + str(ord(ten[0]) - 96))
        pdf_gia(tm / ten)
    chet.update(['a.pdf', 'b.pdf', 'c.pdf'])
    kho, _ = DT.read_folder(tm, parallel=3, notice_list=tk)
    assert (tk['song_song'], tk['song_song_hong']) == (3, True) and {'a.pdf', 'b.pdf', 'c.pdf'} <= set(kho) and kho['c.pdf']['ma'] == 'CE 902773'
    assert DT.read_speed() == {}                                                       # lượt dưới 10 file / lượt hỏng không ghi số đo


def test_file_dai_chia_doan_trang_cho_cac_tien_trinh_cung_doc(tmp_path, DT, monkeypatch):
    """Người dùng 13/11/2026 ("sao lâu thế"): file gộp 346 trang đọc một mình mất 14 phút. Đọc song song: file dài hơn PAGES_PER_SEGMENT
    trang chia thành các đoạn trang, mỗi đoạn một việc cho tiến trình con — MỘT file dài cũng mở được nhiều tiến trình; kết quả ghép
    lại y như đọc lần lượt (GCN vắt qua ranh hai đoạn vẫn đủ trang); tiến độ / Dừng theo số trang đã xong."""
    from concurrent.futures import Future
    tm = tmp_path / 'quet'
    pdf_gia(tm / 'a_dai.pdf', pages=30)
    pdf_gia(tm / 'b.pdf')
    # trang 11–12: GCN nằm gọn trong đoạn đầu; trang 24–25: bìa cuối đoạn hai, mặt trong đầu đoạn ba
    cac_trang = [_QUYET_DINH] * 10 + [_BIA, _TRONG] + [_QUYET_DINH] * 11 + [_BIA_CHI_MA, _TRONG] + [_QUYET_DINH] * 5
    _may_doc_gia(DT, monkeypatch, cac_trang + [_BIA])                                   # b.pdf: một trang bìa
    tao, giao = [], []

    class BoChayGia:                                    # chạy ngay trong tiến trình test, theo thứ tự giao việc
        def __init__(self, max_workers, initializer, initargs):
            tao.append(max_workers)
            initializer(*initargs)

        def submit(self, ham, *tham_so):
            giao.append((ham.__name__, Path(tham_so[0]).name, *tham_so[1:]))
            f = Future()
            f.set_result(ham(*tham_so))
            return f

        def shutdown(self, wait=True, cancel_futures=False):
            pass

    monkeypatch.setattr(DT, 'ProcessPoolExecutor', BoChayGia)
    monkeypatch.setattr(DT, 'machine_config', lambda: {'cpu': 'CPU thử', 'nhan': 8, 'luong': 16, 'ram_gb': None, 'ram_trong_gb': None})
    assert DT.PAGES_PER_SEGMENT == 12 and DT.pdf_page_count(tm / 'a_dai.pdf') == 30 and DT.pdf_page_count(tm / 'khong_co.pdf') == 0
    assert DT.read_job_count(DT.list_pdf(tm)) == 4 and DT.read_job_count(DT.list_pdf(tm), enough=2) == 3      # 3 đoạn + 1 file ngắn; đủ `du` thì thôi đếm
    buoc, tk = [], {}
    kho, _ = DT.read_folder(tm, parallel=8, notice_list=tk, page=lambda ten, i, n: buoc.append((ten, i + 1, n)))
    assert tao == [4] and tk['song_song'] == 4 and not tk['song_song_hong']             # 4 việc → 4 tiến trình dù chỉ có 2 file
    assert giao == [('_read_segment_in_process', 'a_dai.pdf', 0, 12), ('_read_segment_in_process', 'a_dai.pdf', 12, 24),
                    ('_read_segment_in_process', 'a_dai.pdf', 24, 36), ('_read_in_process', 'b.pdf')]
    dai = kho['a_dai.pdf']
    assert dai['so_trang'] == 30 and [(g['ma'], g['cac_trang']) for g in dai['gcn']] == [('DE 545293', [11, 12]), ('DE 545294', [24, 25])]
    assert kho['b.pdf']['ma'] == 'DE 545293' and kho['b.pdf']['so_trang'] == 1 and dai['giay'] >= 0
    assert len(buoc) == 2 and all(ten == 'a_dai.pdf' and n == 30 and so in (6, 12, 18, 24) for ten, so, n in buoc)      # hai đoạn xong trước đoạn chót
    # MỘT file dài: vẫn đọc song song (trước đây số tiến trình không quá số file → một file luôn đọc một mình)
    (tm / 'b.pdf').unlink()
    DT.reread_from_start(tm)
    tao.clear()
    _may_doc_gia(DT, monkeypatch, cac_trang)
    kho, _ = DT.read_folder(tm, parallel=2, notice_list=tk)
    assert tao == [2] and [g['cac_trang'] for g in kho['a_dai.pdf']['gcn']] == [[11, 12], [24, 25]]
    # ghép từ kết quả từng trang cho đúng kết quả đọc lần lượt cả file
    _may_doc_gia(DT, monkeypatch, cac_trang)
    lan_luot = DT.read_pdf_code(tm / 'a_dai.pdf')
    assert [(g['ma'], g['cac_trang'], g['can_kiem'], g['ly_do']) for g in lan_luot['gcn']] == [
        (g['ma'], g['cac_trang'], g['can_kiem'], g['ly_do']) for g in kho['a_dai.pdf']['gcn']]
    # một đoạn không đọc được (file hỏng giữa chừng): cả file báo lỗi PDF, không dựng kết quả từ phần đọc dở
    DT.reread_from_start(tm)
    that = DT._read_segment_in_process
    monkeypatch.setattr(DT, '_read_segment_in_process', lambda duong_dan, tu, den: (None, 0.0) if tu == 12 else that(duong_dan, tu, den))
    _may_doc_gia(DT, monkeypatch, cac_trang)
    kho, _ = DT.read_folder(tm, parallel=2)
    assert (kho['a_dai.pdf']['ma'], kho['a_dai.pdf']['ly_do']) == (None, 'pdf_loi')


def test_doc_lai_tu_dau_giu_ma_da_duyet(tmp_path, DT, monkeypatch):
    """Đọc lại từ đầu (thử số luồng khác trên thư mục đã đọc hết): mọi file thành Chưa đọc rồi được đọc lại; mã người dùng đã duyệt khi
    đổi tên vẫn giữ — file đã sửa tay không bị đề xuất đổi ngược về mã máy đọc."""
    tm, da_doc = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230'), '2.pdf': _muc('CL 540198')})
    kho, _ = DT.read_folder(tm)
    DT.rename(tm, DT.plan(tm, kho, {'2.pdf': {'ma': 'CI 540198', 'doi': True}}))
    assert [p.name for p in DT.list_pdf(tm)] == ['CI540198.pdf', 'CI540230.pdf'] and DT.reread_from_start(tm) == 2
    assert [d['tinh_trang'] for d in DT.plan(tm, DT.read_cache(tm))] == ['chua_doc', 'chua_doc']
    assert DT.read_journal_rows(tm, DT.read_cache(tm))[0]['da_doc'] == 0
    monkeypatch.setattr(DT, 'read_pdf_code', lambda p, luong=None: (da_doc.append(p.name), _muc('CL 540198' if p.name == 'CI540198.pdf' else 'CI 540230'))[1])
    kho, _ = DT.read_folder(tm)
    assert da_doc == ['1.pdf', '2.pdf', 'CI540198.pdf', 'CI540230.pdf']
    assert (kho['CI540198.pdf']['ma'], kho['CI540198.pdf']['chot']) == ('CL 540198', 'CI 540198')
    assert [d['tinh_trang'] for d in DT.plan(tm, kho)] == ['da_dung', 'da_dung']
    assert DT.reread_from_start(tmp_path / 'chua_tung_doc') == 0


def test_tinh_lai_khong_can_thu_muc_va_cau_dung_chung(tmp_path, DT, monkeypatch):
    """17/11/2026 — bản web (việc ở máy thợ): máy chủ trung tâm tính lại kế hoạch theo ô sửa từ chính các dòng kế hoạch máy thợ đã gửi
    lên (qua JSON), không có thư mục — cùng kết quả với ke_hoach trên thư mục thật: trùng tên mới, mã gõ sai dạng, file trùng mã chuyển
    vào _trung đánh số tiếp. plan_summary / rename_result_sentence: câu của khối đổi tên dùng chung cho trang trên máy và máy thợ."""
    import json
    import shutil
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 540230'), '8.pdf': _muc('CI 540230'), '3.pdf': _muc('CI 540228'),
                                                 'CI540228.pdf': _muc('CI 540228'), '5.pdf': _muc('CI 540229'),
                                                 '6.pdf': _muc('CI 540229', True, 'mot_phieu'), '9.pdf': _muc('CI 540240')})
    kho, _ = DT.read_folder(tm)
    pdf_gia(tm / '10.pdf')                                                              # chưa đọc
    pdf_gia(tm / '_trung' / 'CI540230 (2).pdf')
    cac_sua = [None, {'1.pdf': {'ma': 'CI 540230', 'doi': False}}, {'9.pdf': {'ma': 'ci540228'}}, {'9.pdf': {'ma': 'CI 5402'}},
               {'6.pdf': {'ma': 'CI 540229', 'doi': True}, '10.pdf': {'ma': 'CI 540250'}, 'khong_co.pdf': {'ma': 'CI 540251'}}]
    mong = [(s, g, DT.plan(tm, kho, s, g)) for s in cac_sua for g in (False, True)]
    nen = json.loads(json.dumps(DT.plan(tm, kho, cac_sua[1], True)))                # kế hoạch lập với ô sửa / kiểu tên KHÁC vẫn đủ để tính lại
    trung = sorted(DT.name_in_duplicate(tm))
    assert all(k in d for d in nen for k in DT.BASE_FIELDS) and trung == ['ci540230 (2).pdf']
    shutil.rmtree(tm)
    for s, g, kh in mong:
        assert DT.recalculate(nen, s, g, trung) == kh, (s, g)
    kh = {d['ten']: d for d in DT.recalculate(nen, cac_sua[2], False, trung)}              # gõ mã trùng file đang mang tên đó: cả nhóm chắc → _trung
    assert (kh['9.pdf']['tinh_trang'], kh['9.pdf']['ten_moi']) == ('trung_chuyen', '_trung/CI540228 (3).pdf')
    kh = DT.recalculate(nen, cac_sua[3], False, trung)
    assert {d['ten']: d['tinh_trang'] for d in kh}['9.pdf'] == 'ma_sai'
    tt = DT.plan_summary(kh)
    assert tt['tom_tat'] == ('Sẽ đổi tên **1** file · chuyển **2** file trùng mã vào thư mục _trung · 1 mã gõ sai dạng · 2 trùng tên mới · '
                             '1 đã đúng tên · 1 chưa đọc')
    assert (tt['se_doi'], tt['so_tach']) == (3, 0) and [x['ten'] for x in tt['xem_truoc']] == ['1.pdf', '3.pdf', '8.pdf']
    assert tt['chu_thich'] == [{'ten': '5.pdf', 'ghi_chu': 'Cùng mã với 6.pdf'}, {'ten': '6.pdf', 'ghi_chu': 'Cùng mã với 5.pdf'},
                               {'ten': '9.pdf', 'ghi_chu': 'Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 540241'}]
    kq = [('1.pdf', 'CI540230.pdf', ''), ('3.pdf', '_trung/CI540228 (2).pdf', ''), ('8.pdf', '_trung/CI540230 (3).pdf', 'file đang mở ở chương trình khác')]
    assert DT.rename_result_sentence(kh, kq, 'nhat_ky_doi_ten_x.xlsx') == {
        'thanh_cong': 'Đã đổi tên 1 file, chuyển 1 file trùng mã vào thư mục _trung — nhật ký của lần này: nhat_ky_doi_ten_x.xlsx.', 'canh_bao': '',
        'loi': ['Không đổi được 8.pdf → _trung/CI540230 (3).pdf: file đang mở ở chương trình khác.']}
    assert DT.rename_result_sentence(kh, kq[2:], None, 'Đã đổi nhưng chưa ghi được nhật ký') == {
        'thanh_cong': '', 'canh_bao': 'Đã đổi nhưng chưa ghi được nhật ký.', 'loi': ['Không đổi được 8.pdf → _trung/CI540230 (3).pdf: file đang mở ở chương trình khác.']}


def test_cau_hinh_may_va_goi_y_so_luong_doc(DT, monkeypatch):
    """Gợi ý số luồng đọc song song theo cấu hình máy (đo 10/11/2026: nhanh nhất là một tiến trình mỗi nhân thật, mỗi tiến trình một
    luồng onnxruntime); tối đa nửa số luồng CPU (người dùng 10/11/2026: không để đọc chiếm hết CPU; config.RAPIDOCR_CPU_THREADS đổi được),
    GPU NVIDIA thì RAPIDOCR_GPU_PROCESSES; theo RAM đang trống (mỗi luồng đọc ~0,6 GB, chừa 1,5 GB), không quá số file."""
    may = DT.machine_config()
    assert set(may) == {'cpu', 'nhan', 'luong', 'ram_gb', 'ram_trong_gb'} and may['luong'] >= 1 and isinstance(may['cpu'], str)
    assert may['nhan'] is None or 1 <= may['nhan'] <= may['luong']                     # số nhân thật đọc từ chính máy đang chạy
    g = DT.parallel_suggestion
    assert g({'nhan': 8, 'luong': 16, 'ram_gb': 39.4, 'ram_trong_gb': 20.4}) == (8, 8)
    assert g({'nhan': 6, 'luong': 6, 'ram_gb': 16, 'ram_trong_gb': 9.0}) == (3, 3)       # CPU không chia đôi luồng: vẫn chỉ nửa số luồng
    assert g({'nhan': 14, 'luong': 20, 'ram_gb': 32, 'ram_trong_gb': 20.0}) == (10, 10)  # CPU nhân lớn + nhân nhỏ
    assert g({'nhan': None, 'luong': 16, 'ram_gb': 39.4, 'ram_trong_gb': 20.4}) == (8, 8)        # không đọc được nhân thật: ước nửa số luồng
    assert g({'nhan': 8, 'luong': 16, 'ram_gb': 8, 'ram_trong_gb': 3.0}) == (2, 2)       # (3 − 1,5) / 0,6 = 2 luồng đọc
    assert g({'nhan': None, 'luong': 4, 'ram_gb': None, 'ram_trong_gb': None}) == (2, 2) # không đọc được RAM: chỉ theo CPU
    assert g({'nhan': 8, 'luong': 16, 'ram_gb': 32, 'ram_trong_gb': 20}, file_count=3) == (3, 3)
    assert g({'nhan': 2, 'luong': 2, 'ram_gb': 4, 'ram_trong_gb': 0.5}) == (1, 1) and g({'nhan': None, 'luong': 1, 'ram_gb': None, 'ram_trong_gb': None}) == (1, 1)
    monkeypatch.setattr(importlib.import_module('config'), 'RAPIDOCR_CPU_THREADS', 12)
    assert g({'nhan': 8, 'luong': 16, 'ram_gb': 39.4, 'ram_trong_gb': 20.4}) == (8, 12)
    # đọc bằng GPU: trần theo BỘ NHỚ CARD của từng máy (người dùng 13/11/2026: "những máy dùng gpu, cpu khác thì sao") — mỗi luồng đọc
    # chiếm 1,3 GB (CUDA) / 1,5 GB (DirectML) bộ nhớ card, chừa 1,5 GB, không quá config.RENAME_GPU_PROCESSES (4), không dưới
    # RAPIDOCR_GPU_PROCESSES (2: card nhỏ, card tích hợp, không đọc được bộ nhớ card)
    monkeypatch.setattr(DT.toa_do, 'has_gpu', lambda: True)
    may = {'nhan': 8, 'luong': 16, 'ram_gb': 39.4, 'ram_trong_gb': 20.4}
    for loai, cac in (('DirectML', ((None, 2), (0.5, 2), (4.0, 2), (6.0, 3), (8.0, 4), (24.0, 4))),
                      ('CUDA', ((None, 2), (0.5, 2), (4.0, 2), (6.0, 3), (8.0, 4), (24.0, 4)))):
        monkeypatch.setattr(DT.toa_do, 'gpu_type', lambda loai=loai: loai)
        for gb, cho in cac:
            monkeypatch.setattr(DT.toa_do, 'gpu_memory_gb', lambda gb=gb: gb)
            assert DT.gpu_ceiling() == cho and g(may) == (cho, cho), (loai, gb)
    monkeypatch.setattr(importlib.import_module('config'), 'RENAME_GPU_PROCESSES', 6)
    assert DT.gpu_ceiling() == 6 and g(may) == (6, 6)                                       # CUDA, card 24 GB
    monkeypatch.setattr(DT.toa_do, 'gpu_type', lambda: 'DirectML')
    # RAM mỗi luồng đọc GPU: DirectML 0,8 GB, CUDA 1,5 GB (thư viện CUDA nạp vào RAM từng tiến trình)
    assert g({**may, 'ram_trong_gb': 5.0}) == (4, 4)                                     # (5 − 1,5) / 0,8 = 4
    monkeypatch.setattr(DT.toa_do, 'gpu_type', lambda: 'CUDA')
    assert g({**may, 'ram_trong_gb': 5.0}) == (2, 2)                                     # (5 − 1,5) / 1,5 = 2


def test_toc_do_do_that_cua_may_va_goi_y_theo_muc_nhanh_nhat(tmp_path, DT, monkeypatch):
    """Số đo tốc độ là của CHÍNH MÁY ĐANG CHẠY (toc_do_mot_nhan.json trong data/_he_thong của máy, cộng dồn các lượt đọc từ 10 file, không tính
    lượt có model OCR): chưa đo đủ hai mức luồng thì gợi ý theo số nhân thật, đo rồi thì theo mức nhanh nhất — không còn con số
    "10–15 %" cố định của máy thử."""
    may = {'cpu': 'CPU thử', 'nhan': 8, 'luong': 16, 'ram_gb': 32, 'ram_trong_gb': 20}
    assert DT.read_speed() == {} and DT.parallel_suggestion(may, speed=DT.read_speed()) == (8, 8)
    DT.write_speed(8, 9, 40)                                                            # dưới 10 file: không ghi
    assert DT.read_speed() == {}
    DT.write_speed(8, 62, 268)
    assert DT.read_speed() == {8: {'file': 62, 'giay': 268.0}}
    assert DT.parallel_suggestion(may, speed=DT.read_speed()) == (8, 8)                     # mới một mức: chưa so được, vẫn theo nhân thật
    DT.write_speed(1, 62, 250)
    DT.write_speed(8, 38, 162)                                                          # cộng dồn
    assert DT.read_speed() == {1: {'file': 62, 'giay': 250.0}, 8: {'file': 100, 'giay': 430.0}}
    assert DT.parallel_suggestion(may, speed=DT.read_speed()) == (1, 8)                     # máy này 1 luồng nhanh hơn → gợi ý 1
    assert DT.parallel_suggestion(may, file_count=3, speed={4: {'file': 20, 'giay': 60}, 8: {'file': 20, 'giay': 70}}) == (3, 3)
    # read_folder tự ghi: lượt đọc trọn từ 10 file, không model OCR
    kq = {f'{i:02d}.pdf': _muc(f'CI 5402{i:02d}') for i in range(1, 13)}
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, kq)
    dong_ho = iter(range(0, 10000, 5))
    monkeypatch.setattr(DT.time, 'perf_counter', lambda: next(dong_ho))
    DT._speed_file().unlink()
    tk = {}
    DT.read_folder(tm, notice_list=tk)
    assert (tk['so_file'], tk['song_song']) == (12, 1) and DT.read_speed() == {1: {'file': 12, 'giay': float(tk['giay'])}}
    DT.reread_from_start(tm)
    DT.read_folder(tm, llm=True, transcribe=lambda anh, prompt=None: ('CI 540201', 'giả'))
    assert DT.read_speed()[1]['file'] == 12                                             # lượt có model OCR không tính vào số đo
    DT._speed_file().write_text('hỏng', encoding='utf-8')
    assert DT.read_speed() == {}
    # lượt đọc biết số trang (13/11/2026): ghi thêm số trang, gợi ý so theo giây mỗi TRANG — lô có file 346 trang chậm theo file mà
    # nhanh theo trang; mức đã lẫn lượt không biết số trang thì giữ số đo theo file
    DT._speed_file().unlink()
    DT.write_speed(1, 10, 100, 1000)
    DT.write_speed(2, 10, 50, 100)
    assert DT.read_speed() == {1: {'file': 10, 'giay': 100.0, 'trang': 1000}, 2: {'file': 10, 'giay': 50.0, 'trang': 100}}
    assert DT._seconds_per_unit(DT.read_speed()) == ({1: 0.1, 2: 0.5}, 'trang') and DT.parallel_suggestion(may, speed=DT.read_speed()) == (1, 8)
    DT.write_speed(1, 10, 100, 500)
    DT.write_speed(2, 10, 50)                                                           # lượt không biết số trang → mức 2 hết so được theo trang
    assert DT.read_speed() == {1: {'file': 20, 'giay': 200.0, 'trang': 1500}, 2: {'file': 20, 'giay': 100.0}}
    assert DT._seconds_per_unit(DT.read_speed()) == ({1: 10.0, 2: 5.0}, 'file') and DT.parallel_suggestion(may, speed=DT.read_speed()) == (2, 8)
    DT.write_speed(2, 10, 50, 300)
    assert 'trang' not in DT.read_speed()[2]
    DT._speed_file().unlink()
    # đọc bằng GPU (11/11/2026) nhanh gấp mấy lần CPU: số đo riêng, không lẫn với số đo CPU
    assert DT._speed_file().name == 'toc_do_mot_nhan.json'
    monkeypatch.setattr(DT.toa_do, 'has_gpu', lambda: True)
    assert DT._speed_file().name == 'toc_do_gpu.json' and DT.read_speed() == {}
    DT.write_speed(2, 12, 30.0)
    assert DT.read_speed() == {2: {'file': 12, 'giay': 30.0}}
    monkeypatch.setattr(DT.toa_do, 'has_gpu', lambda: False)
    assert DT.read_speed() == {}


# ---------------------------------------------------------------- hộp chọn thư mục (paths.choose_folder, trang Đổi tên)
def test_chon_thu_muc_chay_tien_trinh_con_utf8(monkeypatch):
    """paths.choose_folder: hộp thoại ở tiến trình con Python (-X utf8), kết quả UTF-8 → đường dẫn tiếng Việt nguyên vẹn; Hủy → '';
    tiến trình con lỗi / không chạy được → None."""
    import os
    import subprocess
    paths = importlib.import_module('core.paths')
    goi = []
    def chay(argv, **kw):
        goi.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0, stdout='D:/Hồ sơ quét/Cẩm Lý — đợt 1'.encode('utf-8'), stderr=b'')
    monkeypatch.setattr(paths.subprocess, 'run', chay)
    assert paths.choose_folder('Chọn thư mục', r'D:\Hồ sơ quét') == os.path.normpath('D:/Hồ sơ quét/Cẩm Lý — đợt 1')
    argv, kw = goi[0]
    assert argv[:4] == [paths.PYTHON, '-X', 'utf8', '-c'] and argv[5:] == ['Chọn thư mục', r'D:\Hồ sơ quét'] and kw['capture_output']
    assert 'askdirectory' in argv[4] and '-topmost' in argv[4] and 'encode("utf-8")' in argv[4]
    compile(argv[4], 'hop_chon', 'exec')                                     # mã của tiến trình con đúng cú pháp
    monkeypatch.setattr(paths.subprocess, 'run', lambda argv, **kw: subprocess.CompletedProcess(argv, 0, stdout=b'', stderr=b''))
    assert paths.choose_folder('Chọn thư mục') == ''
    monkeypatch.setattr(paths.subprocess, 'run', lambda argv, **kw: subprocess.CompletedProcess(argv, 1, stdout=b'', stderr=b'No module named tkinter'))
    assert paths.choose_folder('Chọn thư mục') is None
    monkeypatch.setattr(paths.subprocess, 'run', lambda argv, **kw: (_ for _ in ()).throw(OSError('không chạy được')))
    assert paths.choose_folder('Chọn thư mục') is None


def test_chu_dung_chung_trang_tren_may_va_ban_web(DT):
    """17/11/2026: thứ tự bảng, câu cảnh báo sau lượt đọc, tóm tắt nhật ký đọc, dòng cấu hình máy ở lõi — trang trên máy và máy thợ
    (bản web) cùng dùng."""
    kh = [{'khoa': k, 'tinh_trang': t} for k, t in (('a.pdf', 'da_dung'), ('b.pdf', 'chac'), ('c.pdf', 'trung'), ('d.pdf', 'can_kiem'),
                                                     ('e.pdf', 'chua_doc'), ('f.pdf', 'ma_sai'))]
    assert DT.table_order(kh) == ['c.pdf', 'f.pdf', 'd.pdf', 'b.pdf', 'e.pdf', 'a.pdf']
    assert DT.read_warning({'nhat_ky': 'x.xlsx', 'so_file': 3}, 0) == []
    assert DT.read_warning({'nhat_ky': None, 'so_file': 3, 'song_song_hong': True}, 2, 'Đọc mã') == [
        'Không ghi được file nhật ký đọc mã vào thư mục này (thư mục / ổ đĩa không ghi được) — kết quả đọc vẫn được nhớ.',
        'Model OCR không trả lời nên 2 file chưa được đối chiếu — các file đó chỉ có kết quả máy đọc; khi model OCR gọi lại được thì bấm '
        'Đọc mã để hỏi tiếp.',
        'Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.']
    tt = {'tep': 5, 'da_doc': 4, 'ra_ma': 3, 'khong_ma': 1, 'chac': 2, 'can_kiem': 1, 'giay': 130, 'co_giay': 3, 'trang': 1078, 'giay_trang': 970}
    assert DT.read_journal_summary(tt) == ('**Nhật ký đọc mã** — đã đọc **4/5** file · ra mã **3** (Chắc 2, Cần kiểm 1) · không ra mã **1** · '
                                          'tổng **2 phút 10 giây**, trung bình 0,9 giây/trang (1.078 trang) (1 file đọc trước đó chưa đo thời gian)')
    assert DT.read_journal_summary({**tt, 'co_giay': 0}).endswith('thời gian: các file này đọc trước khi có số đo')
    may = {'cpu': 'CPU thử', 'nhan': 8, 'luong': 16, 'ram_gb': 32.0, 'ram_trong_gb': 20.5}
    cau = DT.machine_sentence(may, {}, 4, 5, owner='Máy thợ')
    assert cau.startswith('Máy thợ: CPU thử · 8 nhân / 16 luồng CPU · RAM 32 GB (đang trống 20,5 GB)')
    assert 'Máy thợ chưa có số đo tốc độ' in cau and DT.machine_sentence(may, {}, 4, 5).startswith('Máy này: ')
