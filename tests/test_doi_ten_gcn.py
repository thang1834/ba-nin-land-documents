"""Đổi tên PDF hồ sơ quét theo mã GCN (scripts/doi_ten_gcn.py — thí điểm 10/11/2026): doc_ma_pdf và LLM giả, không chạy model; mã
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
    """Thư mục có các PDF giả theo ket_qua {tên: mục doc_ma_pdf}; doc_ma_pdf giả ghi lại tên đã đọc → (thư mục, danh sách đã đọc)."""
    tm = tmp_path / 'quet'
    for ten in ket_qua:
        pdf_gia(tm / ten)
    da_doc = []
    monkeypatch.setattr(DT, 'doc_ma_pdf', lambda p, luong=None: (da_doc.append(p.name), ket_qua[p.name])[1])
    return tm, da_doc


def test_chuan_ma_ten_moi_va_thu_tu_file(tmp_path, DT):
    assert DT.chuan_ma('ci116241') == DT.chuan_ma(' CI 116241 ') == 'CI 116241'
    assert DT.chuan_ma('aa00118474') == 'AA 00118474' and DT.chuan_ma('q 616685') == 'Q 616685' and DT.chuan_ma('BĐ 123456') == 'BĐ 123456'
    assert DT.chuan_ma('ABC 123456') == DT.chuan_ma('CI 11624') == DT.chuan_ma('CI 1162411') == DT.chuan_ma(None) == ''
    # mặc định KHÔNG nối "-GCN" (người dùng chốt 10/11/2026 sau khi thử); bật tùy chọn thì ra tên đúng cú pháp Bước 4 nhận
    assert DT.ten_theo_ma('CI 116241') == 'CI116241.pdf' and DT.ten_theo_ma('CI 116241', gcn=True) == 'CI116241-GCN.pdf'
    from ocr import ingest
    assert ingest.parse_name('CI116241-GCN.pdf')[:2] == ('CI116241', 'GCN')
    for ten in ('10.pdf', '9.pdf', '061.PDF', 'ghi chu.txt', 'con/1.pdf'):
        (tmp_path / ten).parent.mkdir(exist_ok=True)
        (tmp_path / ten).write_bytes(b'x')
    assert [p.name for p in DT.ds_pdf(tmp_path)] == ['9.pdf', '10.pdf', '061.PDF']     # tự nhiên, không vào thư mục con, không phải PDF bỏ


def test_doc_thu_muc_nho_ket_qua_va_chi_doc_file_moi(tmp_path, DT, monkeypatch):
    tm, da_doc = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 116230'), '2.pdf': _muc(None, True, 'khong_doc_duoc', khung=False)})
    buoc = []
    kho, hong = DT.doc_thu_muc(tm, tien_do=lambda i, n, ten: buoc.append((i, n, ten)))
    assert da_doc == ['1.pdf', '2.pdf'] and buoc == [(0, 2, '1.pdf'), (1, 2, '2.pdf')] and hong == 0
    assert kho['1.pdf']['ma'] == 'CI 116230' and kho['1.pdf']['khung'] is True and kho['1.pdf']['llm'] is None
    assert DT.doc_kho_nho(tm) == kho and DT.tep_kho_nho(tm).parent == DT.config.HE_THONG_DIR / 'doi_ten'
    DT.doc_thu_muc(tm)
    assert da_doc == ['1.pdf', '2.pdf']                                                # đã nhớ: không đọc lại
    pdf_gia(tm / '2.pdf', pages=2)                                                     # file đổi nội dung → đọc lại riêng file đó
    pdf_gia(tm / '3.pdf')
    monkeypatch.setattr(DT, 'doc_ma_pdf', lambda p, luong=None: (da_doc.append(p.name), _muc('CI 116231'))[1])
    kho, _ = DT.doc_thu_muc(tm)
    assert da_doc[2:] == ['2.pdf', '3.pdf'] and kho['2.pdf']['ma'] == 'CI 116231'
    (tm / '3.pdf').unlink()
    assert '3.pdf' not in DT.doc_thu_muc(tm)[0]                                        # file không còn → bỏ khỏi bộ nhớ


def test_doi_chieu_llm_chi_gui_anh_cat_va_ngung_khi_llm_khong_tra_loi(tmp_path, DT, monkeypatch):
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CL 116198'), '2.pdf': _muc('CI 116212', True, 'nhieu_ung_vien'),
                                                 '3.pdf': _muc(None, True, 'khong_doc_duoc', khung=False), '4.pdf': _muc('CI 116241')})
    gui = []
    def llm(anh, prompt=None):
        gui.append(open(anh, 'rb').read())
        assert prompt == DT.PROMPT_MA
        return {b'jpeg-CL 116198': 'CI 116198', b'jpeg-CI 116212': 'Mã: ci116212.', b'jpeg-CI 116241': 'không rõ'}[gui[-1]], 'giả'
    kho, hong = DT.doc_thu_muc(tm, llm=True, transcribe=llm)
    assert gui == [b'jpeg-CL 116198', b'jpeg-CI 116212', b'jpeg-CI 116241'] and hong == 0       # file không có khung dòng mã: không gửi
    assert [kho[t]['llm'] for t in ('1.pdf', '2.pdf', '3.pdf', '4.pdf')] == ['CI 116198', 'CI 116212', None, '']
    kh = {d['ten']: d for d in DT.ke_hoach(tm, kho)}
    # hai máy đọc khác nhau → cần kiểm, mã đề xuất VẪN là mã RapidOCR (người dùng chốt 10/11/2026: RapidOCR là chính, LLM để so sánh),
    # ghi chú nêu mã LLM; trùng nhau → chắc dù RapidOCR chưa chắc; LLM không ra mã → giữ kết quả RapidOCR
    assert (kh['1.pdf']['ma'], kh['1.pdf']['ma_may'], kh['1.pdf']['tinh_trang'], kh['1.pdf']['doi']) == ('CL 116198', 'CL 116198', 'can_kiem', False)
    assert kh['1.pdf']['ghi_chu'] == 'Model OCR đọc khác: CI 116198' and kh['1.pdf']['may_doc'] == 'RapidOCR: CL 116198 (4 phiếu, điểm 0.99) · LLM: CI 116198'
    assert (kh['2.pdf']['ma'], kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi']) == ('CI 116212', 'chac', True)
    assert (kh['3.pdf']['tinh_trang'], kh['3.pdf']['ghi_chu']) == ('khong_ma', DT.TEN_LY_DO['khong_doc_duoc'])
    assert (kh['4.pdf']['ma'], kh['4.pdf']['tinh_trang']) == ('CI 116241', 'chac')
    gui.clear()
    DT.doc_thu_muc(tm, llm=True, transcribe=llm)
    assert gui == []                                                                    # đã hỏi rồi (kể cả trả lời không ra mã): không hỏi lại
    # LLM không trả lời (None) → hỏi đúng một lần rồi ngừng, đếm số file chưa đối chiếu; lần sau hỏi lại
    for ten in ('5.pdf', '6.pdf', '7.pdf'):
        pdf_gia(tm / ten)
    monkeypatch.setattr(DT, 'doc_ma_pdf', lambda p, luong=None: _muc('CI 11625' + p.stem))
    goi = []
    kho, hong = DT.doc_thu_muc(tm, llm=True, transcribe=lambda anh, prompt=None: (goi.append(1), (None, 'mất kết nối'))[1])
    assert len(goi) == 1 and hong == 3 and kho['7.pdf']['ma'] == 'CI 116257' and kho['7.pdf']['llm'] is None
    # tách mã từ câu trả lời: nhận mã giữa câu, không cắt 6 số đầu của dãy 7 chữ số, không lấy đuôi của cụm 3 chữ cái
    tra_loi = lambda chu: DT.doi_chieu_llm(b'x', lambda anh, prompt=None: (chu, 'giả'))
    assert (tra_loi('Số: CI116241.'), tra_loi('aa 00118474'), tra_loi('CI 1162411'), tra_loi('ABC 116241'), tra_loi(None)) == \
        ('CI 116241', 'AA 00118474', '', '', None)


def test_tuy_chon_noi_gcn_va_da_dung_ten_theo_kieu_dang_chon(tmp_path, DT, monkeypatch):
    """Công tắc Nối -GCN vào tên: tắt (mặc định) → <Mã>.pdf, bật → <Mã>-GCN.pdf; Đã đúng tên / tick sẵn / trùng tính theo kiểu đang
    chọn — file đã mang tên kiểu kia được đề xuất đổi sang kiểu đang chọn."""
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 116230'), 'CI116229.pdf': _muc('CI 116229'), 'CI116228-GCN.pdf': _muc('CI 116228')})
    kho, _ = DT.doc_thu_muc(tm)
    tat = {d['ten']: (d['ten_moi'], d['tinh_trang'], d['doi']) for d in DT.ke_hoach(tm, kho)}
    assert tat == {'1.pdf': ('CI116230.pdf', 'chac', True), 'CI116229.pdf': ('CI116229.pdf', 'da_dung', False),
                   'CI116228-GCN.pdf': ('CI116228.pdf', 'chac', True)}
    bat = {d['ten']: (d['ten_moi'], d['tinh_trang'], d['doi']) for d in DT.ke_hoach(tm, kho, gcn=True)}
    assert bat == {'1.pdf': ('CI116230-GCN.pdf', 'chac', True), 'CI116229.pdf': ('CI116229-GCN.pdf', 'chac', True),
                   'CI116228-GCN.pdf': ('CI116228-GCN.pdf', 'da_dung', False)}
    assert DT.doi_ten(tm, DT.ke_hoach(tm, kho, gcn=True))[0] == [('1.pdf', 'CI116230-GCN.pdf', ''), ('CI116229.pdf', 'CI116229-GCN.pdf', '')]
    # đổi lại kiểu không nối: mã đã duyệt được nhớ nên cả ba là Chắc, không đọc lại
    kq, _ = DT.doi_ten(tm, DT.ke_hoach(tm, DT.doc_kho_nho(tm)))
    assert [k[1] for k in kq] == ['CI116228.pdf', 'CI116229.pdf', 'CI116230.pdf'] and not any(k[2] for k in kq)
    assert [p.name for p in DT.ds_pdf(tm)] == ['CI116228.pdf', 'CI116229.pdf', 'CI116230.pdf'] and len(DT.ds_nhat_ky(tm)) == 2


def test_nhat_ky_doc_ma_tom_tat_thoi_gian_va_tung_file(tmp_path, DT, monkeypatch):
    """Nhật ký đọc mã (người dùng 10/11/2026: xem đọc được bao nhiêu, tốn bao nhiêu thời gian, đọc ra kết quả gì): doc_thu_muc ghi
    thời gian từng file + gọi lại sau mỗi file; nhat_ky_doc tóm tắt và liệt kê từng file từ bộ nhớ."""
    kq = {'1.pdf': _muc('CI 116230'), '2.pdf': _muc('CI 116229'), '3.pdf': _muc('CI 116228'), '4.pdf': _muc('CL 116198', phieu=4, diem=0.977),
          '5.pdf': _muc('CI 116212', True, 'nhieu_ung_vien', phieu=3, diem=0.978), '6.pdf': _muc(None, True, 'khong_doc_duoc', khung=False)}
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, kq)
    dong_ho = iter(range(0, 1000, 5))                 # đồng hồ giả: mỗi lần xem +5 giây → mỗi file tự mất 5 s, thời gian thực 15 s
    monkeypatch.setattr(DT.time, 'perf_counter', lambda: next(dong_ho))
    xong = []
    kho, _ = DT.doc_thu_muc(tm, sau=lambda i, n, ten, muc: xong.append((i, n, ten, muc['ma'], muc['giay'])))
    assert xong == [(0, 6, '1.pdf', 'CI 116230', 5), (1, 6, '2.pdf', 'CI 116229', 5), (2, 6, '3.pdf', 'CI 116228', 5),
                    (3, 6, '4.pdf', 'CL 116198', 5), (4, 6, '5.pdf', 'CI 116212', 5), (5, 6, '6.pdf', None, 5)]
    assert kho['1.pdf']['luc'][:2] == '20' and 'giay_llm' not in kho['1.pdf']
    kq['7.pdf'] = _muc('CI 116231')
    pdf_gia(tm / '7.pdf')                                                              # chưa đọc: tính vào số file, không có dòng
    tt, dong = DT.nhat_ky_doc(tm, kho)
    assert tt == {'tep': 7, 'da_doc': 6, 'ra_ma': 5, 'khong_ma': 1, 'chac': 3, 'can_kiem': 2, 'giay': 90, 'co_giay': 6}
    assert [d['Tên file'] for d in dong] == ['1.pdf', '2.pdf', '3.pdf', '4.pdf', '5.pdf', '6.pdf']
    assert dong[0] == {'Tên file': '1.pdf', 'Mã máy đọc': 'CI 116230', 'Kết quả': 'Chắc', 'Phiếu': 4, 'Điểm': 0.99, 'Trang': 1,
                       'Model OCR đọc': '', 'Giây': 5, 'Đọc lúc': kho['1.pdf']['luc']}
    assert dong[3]['Kết quả'] == 'Cần kiểm: ' + DT.TEN_LY_DO['tien_to_le'] and dong[3]['Điểm'] == 0.977       # "CL" lẻ giữa các "CI"
    assert dong[4]['Kết quả'] == 'Cần kiểm: Đọc ra nhiều mã khác nhau' and dong[4]['Phiếu'] == 3
    assert (dong[5]['Mã máy đọc'], dong[5]['Kết quả'], dong[5]['Phiếu']) == ('', 'Chưa có mã: ' + DT.TEN_LY_DO['khong_doc_duoc'], None)
    # dòng chạy trực tiếp lúc đang đọc (chưa xét cả lô): theo riêng RapidOCR
    assert DT.dong_doc('4.pdf', kho['4.pdf'])['Kết quả'] == 'Chắc' and DT.dong_doc('6.pdf', kho['6.pdf'])['Kết quả'].startswith('Chưa có mã: ')
    # đối chiếu model OCR: cộng thời gian, ghi mã model đọc; đổi tên xong dòng ghi mã đã duyệt; file đọc từ trước không có số đo
    kho, _ = DT.doc_thu_muc(tm, llm=True, transcribe=lambda anh, prompt=None: ('CI 116198', 'giả'))
    tt, dong = DT.nhat_ky_doc(tm, kho)
    assert tt['da_doc'] == 7 and tt['giay'] == 5 * 30 + 15 + 25 and dong[3]['Model OCR đọc'] == 'CI 116198' and dong[3]['Giây'] == 10
    assert dong[3]['Kết quả'] == 'Cần kiểm: Model OCR đọc khác: CI 116198'
    DT.doi_ten(tm, DT.ke_hoach(tm, kho, {'4.pdf': {'ma': 'CI 116198', 'doi': False}}))
    kho = DT.doc_kho_nho(tm)
    del kho['1.pdf']['giay']
    tt, dong = DT.nhat_ky_doc(tm, kho)
    assert tt['co_giay'] == tt['da_doc'] - 1
    assert next(d for d in dong if d['Tên file'] == 'CI116198.pdf')['Kết quả'] == 'Đã đổi tên theo mã CI 116198'
    assert (DT.thoi_gian(42.4), DT.thoi_gian(310), DT.thoi_gian(3780)) == ('42 giây', '5 phút 10 giây', '1 giờ 3 phút')


def test_thu_muc_va_ten_file_tieng_viet_dau_gop_va_dau_roi(tmp_path, DT, monkeypatch):
    """Đường dẫn dùng nguyên văn (không chuẩn hóa Unicode): thư mục / tên file tiếng Việt dấu gộp (NFC) hay dấu rời (NFD) đều đọc, đổi
    tên, ghi nhật ký được; mỗi thư mục một bộ nhớ riêng."""
    import unicodedata
    monkeypatch.setattr(DT, 'doc_ma_pdf', lambda p, luong=None: _muc('CI 116241'))
    bo_nho = set()
    for kieu in ('NFC', 'NFD'):
        tm = tmp_path / unicodedata.normalize(kieu, 'Hồ sơ quét Cẩm Lý') / unicodedata.normalize(kieu, 'Đợt 1 — tổ dân phố số 3')
        ten = unicodedata.normalize(kieu, 'hồ sơ số 61 (bản quét lại).pdf')
        pdf_gia(tm / ten)
        kho, _ = DT.doc_thu_muc(tm)
        assert list(kho) == [ten]
        kq, ten_nk = DT.doi_ten(tm, DT.ke_hoach(tm, kho))
        assert kq == [(ten, 'CI116241.pdf', '')] and sorted(p.name for p in tm.iterdir()) == ['CI116241.pdf', ten_nk]
        nk = DT.doc_nhat_ky(tm)
        assert (nk[0]['Tên cũ'], nk[0]['Tên mới']) == (unicodedata.normalize('NFC', ten), 'CI116241.pdf')      # nhật ký đọc ra dạng NFC
        assert DT.ke_hoach(tm, DT.doc_kho_nho(tm))[0]['tinh_trang'] == 'da_dung'
        assert DT.thu_muc_gan_nhat(str(tm)) == str(tm) == DT.thu_muc_gan_nhat()
        bo_nho.add(DT.tep_kho_nho(tm))
    assert len(bo_nho) == 2


def test_ke_hoach_tien_to_le_sua_tay_trung_va_da_dung(tmp_path, DT, monkeypatch):
    kq = {'1.pdf': _muc('CI 116230'), '2.pdf': _muc('CI 116229'), '3.pdf': _muc('CI 116228'), '4.pdf': _muc('CL 116198'),
          '5.pdf': _muc('CI 116212', True, 'nhieu_ung_vien'), '6.pdf': _muc(None, True, 'trang_noi_dung', khung=False),
          'CI116226.pdf': _muc('CI 116226'), '8.pdf': _muc('CI 116230'), '9.pdf': _muc('CI 116227')}
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, kq)
    kho, _ = DT.doc_thu_muc(tm)
    pdf_gia(tm / '9.pdf', pages=3)                                                     # đổi sau khi đọc → Chưa đọc
    kh = {d['ten']: d for d in DT.ke_hoach(tm, kho)}
    assert [d['ten'] for d in DT.ke_hoach(tm, kho)][:3] == ['1.pdf', '2.pdf', '3.pdf']
    assert (kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi'], kh['2.pdf']['ten_moi'], kh['2.pdf']['nguon']) == ('chac', True, 'CI116229.pdf', 'Máy đọc')
    # "CL" chỉ gặp một lần giữa nhiều "CI" → cần kiểm, không tick sẵn (đo 10/11/2026: chữ I mất chân đọc thành L, chắc 4/4 phiếu)
    assert (kh['4.pdf']['tinh_trang'], kh['4.pdf']['doi'], kh['4.pdf']['ghi_chu']) == ('can_kiem', False, DT.TEN_LY_DO['tien_to_le'])
    assert (kh['5.pdf']['tinh_trang'], kh['5.pdf']['doi'], kh['5.pdf']['ghi_chu']) == ('can_kiem', False, DT.TEN_LY_DO['nhieu_ung_vien'])
    assert (kh['6.pdf']['tinh_trang'], kh['6.pdf']['ten_moi'], kh['6.pdf']['doi']) == ('khong_ma', '', False)
    assert (kh['CI116226.pdf']['tinh_trang'], kh['CI116226.pdf']['doi']) == ('da_dung', False)
    # cùng mã, cả hai Chắc: file đứng trước giữ tên, file sau chuyển vào _trung (test_trung_ma_chuyen_vao_thu_muc_trung)
    assert (kh['1.pdf']['tinh_trang'], kh['1.pdf']['doi'], kh['8.pdf']['tinh_trang'], kh['8.pdf']['ten_moi']) == \
        ('chac', True, 'trung_chuyen', '_trung/CI116230 (2).pdf')
    assert (kh['9.pdf']['tinh_trang'], kh['9.pdf']['doi']) == ('chua_doc', False)
    assert DT.tien_to_le({'a': 'CI 1', 'b': 'CI 2', 'c': 'CL 3'}) == set()              # lô nhỏ: chưa đủ căn cứ
    # bảng trên trang: gõ lại mã (thường / liền đều được) = Sửa tay và đồng ý đổi; tick dòng cần kiểm; bỏ tick dòng chắc; gõ sai dạng
    sua = {'4.pdf': {'ma': 'ci116198', 'doi': False}, '5.pdf': {'ma': 'CI 116212', 'doi': True}, '2.pdf': {'ma': 'CI 116229', 'doi': False},
           '6.pdf': {'ma': 'CI 1162', 'doi': True}, '8.pdf': {'ma': 'CI 116231', 'doi': False}, '3.pdf': {'ma': '', 'doi': True}}
    kh = {d['ten']: d for d in DT.ke_hoach(tm, kho, sua)}
    assert (kh['4.pdf']['ma'], kh['4.pdf']['tinh_trang'], kh['4.pdf']['nguon'], kh['4.pdf']['doi'], kh['4.pdf']['ten_moi']) == \
        ('CI 116198', 'sua_tay', 'Sửa tay', True, 'CI116198.pdf')
    assert (kh['5.pdf']['tinh_trang'], kh['5.pdf']['nguon'], kh['5.pdf']['doi']) == ('can_kiem', 'Máy đọc', True)
    assert (kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi']) == ('chac', False)
    assert (kh['6.pdf']['tinh_trang'], kh['6.pdf']['doi']) == ('ma_sai', False) and 'ví dụ CI 116241' in kh['6.pdf']['ghi_chu']
    assert (kh['8.pdf']['tinh_trang'], kh['8.pdf']['doi']) == ('sua_tay', False)        # dòng vốn tick sẵn: theo ô tick, người dùng đã bỏ
    assert (kh['1.pdf']['tinh_trang'], kh['1.pdf']['doi']) == ('chac', True)            # 8.pdf sửa mã → hết trùng
    assert (kh['3.pdf']['tinh_trang'], kh['3.pdf']['doi']) == ('khong_ma', False)       # xóa mã → không đổi


def test_doi_ten_khong_ghi_de_ghi_nhat_ky_va_chuyen_bo_nho(tmp_path, DT, monkeypatch):
    tm, da_doc = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 116230'), '2.pdf': _muc('CI 116229'), '3.pdf': _muc('CI 116228'),
                                                      '4.pdf': _muc('CE 733771', True, 'mot_phieu')})
    kho, _ = DT.doc_thu_muc(tm)
    kh = DT.ke_hoach(tm, kho, {'4.pdf': {'ma': 'CE 733771', 'doi': False}})
    (tm / 'CI116229.pdf').write_bytes(b'file khac da co')                          # đích đã có → không ghi đè
    (tm / '3.pdf').unlink()                                                            # file biến mất sau khi lập kế hoạch
    kq, ten_nk = DT.doi_ten(tm, kh)
    assert kq == [('1.pdf', 'CI116230.pdf', ''), ('2.pdf', 'CI116229.pdf', 'thư mục đã có file cùng tên'),
                  ('3.pdf', 'CI116228.pdf', 'không còn file này trong thư mục')]
    assert re.fullmatch(r'nhat_ky_doi_ten_\d{8}_\d{6}\.xlsx', ten_nk)                   # mỗi lần bấm Đổi tên một file nhật ký riêng
    assert sorted(p.name for p in tm.iterdir()) == ['2.pdf', '4.pdf', 'CI116229.pdf', 'CI116230.pdf', ten_nk]
    assert (tm / 'CI116229.pdf').read_bytes() == b'file khac da co'
    nk = DT.doc_nhat_ky(tm)
    assert [(r['Tên cũ'], r['Tên mới'], r['Kết quả']) for r in nk[::-1]] == [
        ('1.pdf', 'CI116230.pdf', 'Đã đổi'), ('2.pdf', 'CI116229.pdf', 'Không đổi: thư mục đã có file cùng tên'),
        ('3.pdf', 'CI116228.pdf', 'Không đổi: không còn file này trong thư mục')]
    assert nk[-1]['Mã GCN'] == 'CI 116230' and nk[-1]['Nguồn mã'] == 'Máy đọc' and nk[-1]['Máy đọc'].startswith('RapidOCR: CI 116230 (4 phiếu')
    assert nk[-1]['Thời điểm'] and nk[-1]['Máy']
    # file đã đổi: bộ nhớ theo sang tên mới (không phải đọc lại), giờ là Đã đúng tên; file lạ trùng tên đích thì chưa đọc
    kho = DT.doc_kho_nho(tm)
    assert 'CI116230.pdf' in kho and '1.pdf' not in kho and da_doc == ['1.pdf', '2.pdf', '3.pdf', '4.pdf']
    kh = {d['ten']: d for d in DT.ke_hoach(tm, kho)}
    assert kh['CI116230.pdf']['tinh_trang'] == 'da_dung' and kh['CI116229.pdf']['tinh_trang'] == 'chua_doc'
    assert (kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi'], kh['2.pdf']['ghi_chu']) == ('trung', False, 'Thư mục đã có file CI116229.pdf')
    # lần đổi sau ghi file nhật ký KHÁC (cùng giây thì thêm _2); trang gộp mọi file, mới nhất trước; dòng Sửa tay ghi nguồn
    kq, ten_nk2 = DT.doi_ten(tm, DT.ke_hoach(tm, kho, {'4.pdf': {'ma': 'CE 733772', 'doi': False}}))
    assert kq == [('4.pdf', 'CE733772.pdf', '')] and ten_nk2 != ten_nk and [f.name for f in DT.ds_nhat_ky(tm)] == [ten_nk2, ten_nk]
    nk = DT.doc_nhat_ky(tm)
    assert len(nk) == 4 and (nk[0]['Tên mới'], nk[0]['Mã GCN'], nk[0]['Nguồn mã']) == ('CE733772.pdf', 'CE 733772', 'Sửa tay')
    assert [d['File nhật ký'] for d in nk] == [ten_nk2, ten_nk, ten_nk, ten_nk]
    # mã sửa tay đã duyệt được nhớ: file vừa đổi là Đã đúng tên, không bị đề xuất đổi ngược về mã máy đọc (CE 733771)
    kh = {d['ten']: d for d in DT.ke_hoach(tm, DT.doc_kho_nho(tm))}
    assert (kh['CE733772.pdf']['tinh_trang'], kh['CE733772.pdf']['ma']) == ('da_dung', 'CE 733772')
    assert DT.doi_ten(tm, DT.ke_hoach(tm, DT.doc_kho_nho(tm))) == ([], None) and len(DT.ds_nhat_ky(tm)) == 2      # không còn gì để đổi: không ghi file


def test_loi_ghi_sau_khi_doi_bao_dung_file_da_doi(tmp_path, DT, monkeypatch):
    """Lỗi 10/11/2026: ghi bộ nhớ / nhật ký lỗi SAU os.rename → OSError, trang báo "Chưa đổi tên file nào" dù file đã đổi thật. Nay
    DaDoiChuaGhiDu mang kết quả thật (không phải OSError); phần ghi còn lại vẫn làm (nhật ký có khi chỉ bộ nhớ lỗi)."""
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 116230'), '2.pdf': _muc('CI 116229')})
    kho, _ = DT.doc_thu_muc(tm)
    monkeypatch.setattr(DT, '_luu_kho_nho', lambda *a: (_ for _ in ()).throw(PermissionError(13, 'Permission denied')))
    with pytest.raises(DT.DaDoiChuaGhiDu, match='Đã đổi tên 1 file nhưng chưa ghi được bộ nhớ mã đã duyệt') as e:
        DT.doi_ten(tm, DT.ke_hoach(tm, kho, {'2.pdf': {'ma': 'CI 116229', 'doi': False}}))
    assert not isinstance(e.value, OSError)
    assert e.value.kq == [('1.pdf', 'CI116230.pdf', '')] and (tm / 'CI116230.pdf').is_file() and not (tm / '1.pdf').exists()
    assert e.value.ten_nk and [d['Tên mới'] for d in DT.doc_nhat_ky(tm)] == ['CI116230.pdf']
    monkeypatch.setattr(DT, '_luu_nhat_ky', lambda *a: (_ for _ in ()).throw(OSError(28, 'No space left on device')))
    with pytest.raises(DT.DaDoiChuaGhiDu, match='và file nhật ký của lần này') as e:
        DT.doi_ten(tm, DT.ke_hoach(tm, DT.doc_kho_nho(tm)))
    assert e.value.ten_nk is None and e.value.kq[0][2] == '' and not list(tm.glob('*.tmp'))
    with pytest.raises(OSError):                                            # không file nào đổi được: lỗi ghi ném nguyên như cũ
        DT.doi_ten(tm, [{'doi': True, 'tinh_trang': next(iter(DT.DOI_DUOC)), 'ten': 'khong_co.pdf', 'ten_moi': 'X1.pdf', 'ma': 'X 1',
                         'nguon': '', 'may_doc': ''}])


def test_trung_ma_chuyen_vao_thu_muc_trung(tmp_path, DT, monkeypatch):
    """Người dùng chốt 10/11/2026: nhiều file cùng mã, file nào cũng chắc → một file giữ tên <Mã>.pdf (file đang mang sẵn tên đó, không
    thì file đứng trước), các file còn lại chuyển vào _trung/<Mã> (2).pdf…, nhật ký ghi Trùng. Có file Cần kiểm trong nhóm → không tự
    xử lý (máy có thể đọc sai một file)."""
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 116230'), '8.pdf': _muc('CI 116230'), '3.pdf': _muc('CI 116228'),
                                                 'CI116228.pdf': _muc('CI 116228'), '5.pdf': _muc('CI 116229'),
                                                 '6.pdf': _muc('CI 116229', True, 'mot_phieu')})
    kho, _ = DT.doc_thu_muc(tm)
    pdf_gia(tm / '_trung' / 'CI116230 (2).pdf')                                         # lần trước đã chuyển một bản: không đè, đánh số tiếp
    kh = {d['ten']: d for d in DT.ke_hoach(tm, kho)}
    assert (kh['1.pdf']['tinh_trang'], kh['1.pdf']['ten_moi'], kh['1.pdf']['doi']) == ('chac', 'CI116230.pdf', True)
    assert (kh['8.pdf']['tinh_trang'], kh['8.pdf']['ten_moi'], kh['8.pdf']['doi'], kh['8.pdf']['ghi_chu']) == \
        ('trung_chuyen', '_trung/CI116230 (3).pdf', True, 'Cùng mã với 1.pdf — chuyển vào _trung')
    assert (kh['3.pdf']['tinh_trang'], kh['3.pdf']['ten_moi']) == ('trung_chuyen', '_trung/CI116228 (2).pdf')   # file đã mang tên giữ tên
    assert kh['CI116228.pdf']['tinh_trang'] == 'da_dung'
    assert [(kh[t]['tinh_trang'], kh[t]['doi']) for t in ('5.pdf', '6.pdf')] == [('trung', False)] * 2
    # bỏ tick file giữ tên → không tự chuyển file kia; tick lại / Nối -GCN vào tên → đánh số theo tên đó
    kh = {d['ten']: d for d in DT.ke_hoach(tm, kho, {'1.pdf': {'ma': 'CI 116230', 'doi': False}})}
    assert [(kh[t]['tinh_trang'], kh[t]['doi']) for t in ('1.pdf', '8.pdf')] == [('trung', False)] * 2
    assert {d['ten']: d['ten_moi'] for d in DT.ke_hoach(tm, kho, gcn=True)}['8.pdf'] == '_trung/CI116230-GCN (2).pdf'
    kq, ten_nk = DT.doi_ten(tm, DT.ke_hoach(tm, kho))
    assert kq == [('1.pdf', 'CI116230.pdf', ''), ('3.pdf', '_trung/CI116228 (2).pdf', ''), ('8.pdf', '_trung/CI116230 (3).pdf', '')]
    assert sorted(p.name for p in tm.iterdir()) == ['5.pdf', '6.pdf', 'CI116228.pdf', 'CI116230.pdf', '_trung', ten_nk]
    assert sorted(p.name for p in (tm / '_trung').iterdir()) == ['CI116228 (2).pdf', 'CI116230 (2).pdf', 'CI116230 (3).pdf']
    nk = {r['Tên cũ']: r for r in DT.doc_nhat_ky(tm)}
    assert (nk['8.pdf']['Tên mới'], nk['8.pdf']['Kết quả']) == ('_trung/CI116230 (3).pdf', 'Trùng mã với CI116230.pdf — đã chuyển vào _trung')
    kho = DT.doc_kho_nho(tm)
    assert '8.pdf' not in kho and '3.pdf' not in kho and 'CI116230.pdf' in kho
    assert {d['ten']: d['tinh_trang'] for d in DT.ke_hoach(tm, kho)} == {'5.pdf': 'trung', '6.pdf': 'trung', 'CI116228.pdf': 'da_dung',
                                                                        'CI116230.pdf': 'da_dung'}
    # dòng Cần kiểm người dùng đã xem ảnh và tick → tính là chắc; file giữ tên đổi hỏng → file trùng để nguyên, ghi lý do
    kh = DT.ke_hoach(tm, kho, {'6.pdf': {'ma': 'CI 116229', 'doi': True}})
    assert [(d['ten'], d['tinh_trang']) for d in kh if d['ten'] in ('5.pdf', '6.pdf')] == [('5.pdf', 'chac'), ('6.pdf', 'trung_chuyen')]
    (tm / '5.pdf').unlink()
    kq, _ = DT.doi_ten(tm, kh)
    assert kq == [('5.pdf', 'CI116229.pdf', 'không còn file này trong thư mục'),
                  ('6.pdf', '_trung/CI116229 (2).pdf', 'chưa có file CI116229.pdf giữ mã này nên chưa chuyển')]
    assert (tm / '6.pdf').is_file()


def test_thu_muc_khong_ghi_duoc_thi_khong_doi_va_nhat_ky_cu_hong_bo_qua(tmp_path, DT, monkeypatch):
    """File nhật ký tạm được tạo TRƯỚC khi đổi: thư mục không ghi được → OSError, chưa file nào bị đổi. Nhật ký kiểu cũ (một file
    nhat_ky_doi_ten.xlsx ghi nối) vẫn đọc, xếp sau các file theo lần; file nhật ký hỏng thì bỏ qua, không chặn đổi tên."""
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 116230'), '2.pdf': _muc('CI 116229')})
    kho, _ = DT.doc_thu_muc(tm)
    that = DT.tempfile.mkstemp
    monkeypatch.setattr(DT.tempfile, 'mkstemp', lambda **kw: (_ for _ in ()).throw(PermissionError(13, 'Permission denied')))
    with pytest.raises(OSError):
        DT.doi_ten(tm, DT.ke_hoach(tm, kho))
    assert sorted(p.name for p in tm.iterdir()) == ['1.pdf', '2.pdf'] and DT.doc_nhat_ky(tm) == []
    monkeypatch.setattr(DT.tempfile, 'mkstemp', that)
    kq, ten_nk = DT.doi_ten(tm, DT.ke_hoach(tm, kho, {'2.pdf': {'ma': 'CI 116229', 'doi': False}}))
    assert kq == [('1.pdf', 'CI116230.pdf', '')]
    (tm / 'nhat_ky_doi_ten.xlsx').write_bytes((tm / ten_nk).read_bytes())               # nhật ký kiểu cũ của bản thí điểm đầu
    (tm / 'nhat_ky_doi_ten_20260101_000000.xlsx').write_bytes(b'khong phai excel')      # file hỏng
    assert [f.name for f in DT.ds_nhat_ky(tm)] == [ten_nk, 'nhat_ky_doi_ten_20260101_000000.xlsx', 'nhat_ky_doi_ten.xlsx']
    assert [d['File nhật ký'] for d in DT.doc_nhat_ky(tm)] == [ten_nk, 'nhat_ky_doi_ten.xlsx']
    kq, _ = DT.doi_ten(tm, DT.ke_hoach(tm, DT.doc_kho_nho(tm)))
    assert kq == [('2.pdf', 'CI116229.pdf', '')] and len(DT.doc_nhat_ky(tm)) == 3


def test_doc_ma_pdf_trang_hai_va_anh_cat_dong_ma(tmp_path, DT, monkeypatch):
    """Trang 1 không ra mã (mặt trong) → đọc trang 2; ảnh trả về cắt quanh khung dòng mã; PDF hỏng → pdf_loi."""
    goi = []
    def doc_ma(img, luong=None):
        goi.append(img.size)
        if len(goi) == 1:
            return {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'trang_noi_dung', 'phieu': {}}
        return {'ma': 'CI 116241', 'can_kiem': False, 'ung_vien': ['CI 116241'], 'ly_do': '', 'phieu': {}, 'khung': [0.5, 0.8, 0.7, 0.84]}
    monkeypatch.setattr(DT.goi_y_ma, 'doc_ma', doc_ma)
    kq = DT.doc_ma_pdf(pdf_gia(tmp_path / 'a.pdf', pages=3, size=(120, 80)))
    assert (kq['ma'], kq['trang'], kq['khung']) == ('CI 116241', 2, [0.5, 0.8, 0.7, 0.84]) and len(goi) == 2
    assert goi[0] == (DT.CANH, round(DT.CANH * 80 / 120))                               # dựng cạnh dài CANH px
    from PIL import Image
    import io
    w, h = Image.open(io.BytesIO(kq['anh'])).size
    assert w / h > 3 and w <= 640                                                       # dải ngang quanh dòng mã, không phải cả trang
    goi.clear()
    monkeypatch.setattr(DT.goi_y_ma, 'doc_ma', lambda img, luong=None: {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'khong_doc_duoc', 'phieu': {}})
    kq = DT.doc_ma_pdf(tmp_path / 'a.pdf')
    assert (kq['ma'], kq['trang'], kq['ly_do'], kq['khung']) == (None, 1, 'khong_doc_duoc', None)      # không trang nào ra: kết quả trang 1
    assert max(Image.open(io.BytesIO(kq['anh'])).size) == 900                           # không có khung → ảnh cả trang thu nhỏ
    (tmp_path / 'hong.pdf').write_bytes(b'khong phai pdf')
    assert DT.doc_ma_pdf(tmp_path / 'hong.pdf')['ly_do'] == 'pdf_loi'


def test_thu_muc_gan_nhat(DT):
    assert DT.thu_muc_gan_nhat() == ''
    assert DT.thu_muc_gan_nhat(r'D:\quet\CH00193') == r'D:\quet\CH00193' == DT.thu_muc_gan_nhat()


@pytest.mark.ma_nguon                       # nạp bản riêng của ocr/toa_do.py theo đường dẫn nguồn (bản đóng gói chỉ có .pyd)
def test_moi_luong_doc_mot_nhan_cpu(tmp_path, DT, monkeypatch):
    """Người dùng 10/11/2026: đồng nghiệp báo "full 100 % CPU kể cả giảm luồng". Đọc lần lượt cũng chỉ một luồng onnxruntime; engine
    RapidOCR đã dựng với số luồng khác (trang khác dựng mặc định) thì dựng lại, cùng số luồng / không chỉ rõ thì dùng lại."""
    goi = []
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 116230')})
    monkeypatch.setattr(DT, 'doc_ma_pdf', lambda p, luong=None: (goi.append(luong), _muc('CI 116230'))[1])
    DT.doc_thu_muc(tm)
    assert goi == [1]
    import importlib.util
    import rapidocr
    from ocr import toa_do as goc
    spec = importlib.util.spec_from_file_location('toa_do_rieng', goc.__file__)     # bản riêng: conftest đã chặn _lay_engine của bản chung
    toa_do = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(toa_do)
    dung = []
    monkeypatch.setattr(rapidocr, 'RapidOCR', lambda params: dung.append(params) or object())
    monkeypatch.setattr(toa_do, 'luong_toi_da', lambda so_luong_cpu=None: 8)
    e0 = toa_do._lay_engine()
    assert toa_do._lay_engine(None) is e0 and toa_do._lay_engine(8) is e0 and toa_do._lay_engine(1) is not e0
    e1 = toa_do._engine
    assert toa_do._lay_engine(1) is e1 and toa_do._lay_engine() is e1 and len(dung) == 2
    assert [d['EngineConfig.onnxruntime.intra_op_num_threads'] for d in dung] == [8, 1]


def test_doc_song_song_bang_tien_trinh_con_va_lui_ve_doc_lan_luot(tmp_path, DT, monkeypatch):
    """song_song > 1: đọc bằng tiến trình con — ở đây bộ chạy giả chạy ngay trong tiến trình test (không mở tiến trình thật, không
    RapidOCR); số tiến trình không quá số file phải đọc và toa_do.tien_trinh_toi_da (GPU: 2), mỗi tiến trình MỘT luồng onnxruntime (số
    luồng đọc = số nhân CPU chiếm); tiến trình con chết giữa chừng → phần còn lại đọc lần lượt và thong_ke báo."""
    from concurrent.futures import BrokenExecutor, Future
    kq = {f'{i}.pdf': _muc(f'CI 11623{i}') for i in range(1, 6)}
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
    monkeypatch.setattr(DT, 'cau_hinh_may', lambda: {'cpu': 'CPU thử', 'nhan': 8, 'luong': 16, 'ram_gb': None, 'ram_trong_gb': None})
    xong, tk = [], {}
    kho, _ = DT.doc_thu_muc(tm, song_song=4, sau=lambda i, n, ten, muc: xong.append((i, n, ten)), thong_ke=tk)
    assert tao == [(4, (1,)), 'đóng'] and DT._LUONG_TIEN_TRINH == 1                     # 4 tiến trình × 1 luồng = 4 nhân
    assert sorted(kho) == sorted(kq) and [x[:2] for x in xong] == [(i, 5) for i in range(5)] and {x[2] for x in xong} == set(kq)
    assert (tk['song_song'], tk['song_song_hong'], tk['so_file']) == (4, False, 5) and tk['giay'] >= 0
    assert all(kho[t]['giay'] >= 0 and 'giay_thuc' in kho[t] for t in kq)
    assert DT.doc_kho_nho(tm) == kho
    # GPU: mỗi tiến trình ~1 GB bộ nhớ GPU → chỉ RAPIDOCR_GPU_TIEN_TRINH (2) tiến trình dù chọn 4
    tao.clear()
    DT.doc_lai_tu_dau(tm)
    monkeypatch.setattr(DT.toa_do, 'co_gpu', lambda: True)
    DT.doc_thu_muc(tm, song_song=4, thong_ke=tk)
    assert tao == [(2, (1,)), 'đóng'] and tk['song_song'] == 2
    monkeypatch.setattr(DT.toa_do, 'co_gpu', lambda: False)
    # 8 luồng cho 2 file → chỉ 2 tiến trình; một file → không mở tiến trình con
    tao.clear()
    for ten in ('6.pdf', '7.pdf'):
        kq[ten] = _muc('CI 11624' + ten[0])
        pdf_gia(tm / ten)
    DT.doc_thu_muc(tm, song_song=8, thong_ke=tk)
    assert tao == [(2, (1,)), 'đóng'] and tk['song_song'] == 2
    tao.clear()
    kq['8.pdf'] = _muc('CI 116248')
    pdf_gia(tm / '8.pdf')
    DT.doc_thu_muc(tm, song_song=8, thong_ke=tk)
    assert tao == [] and (tk['song_song'], tk['song_song_hong'], tk['so_file']) == (1, False, 1)
    # tiến trình con chết: các file chưa xong được đọc lần lượt, không mất file nào
    tao.clear()
    for ten in ('a.pdf', 'b.pdf', 'c.pdf'):
        kq[ten] = _muc('CE 73377' + str(ord(ten[0]) - 96))
        pdf_gia(tm / ten)
    chet.update(['a.pdf', 'b.pdf', 'c.pdf'])
    kho, _ = DT.doc_thu_muc(tm, song_song=3, thong_ke=tk)
    assert (tk['song_song'], tk['song_song_hong']) == (3, True) and {'a.pdf', 'b.pdf', 'c.pdf'} <= set(kho) and kho['c.pdf']['ma'] == 'CE 733773'
    assert DT.doc_toc_do() == {}                                                       # lượt dưới 10 file / lượt hỏng không ghi số đo


def test_doc_lai_tu_dau_giu_ma_da_duyet(tmp_path, DT, monkeypatch):
    """Đọc lại từ đầu (thử số luồng khác trên thư mục đã đọc hết): mọi file thành Chưa đọc rồi được đọc lại; mã người dùng đã duyệt khi
    đổi tên vẫn giữ — file đã sửa tay không bị đề xuất đổi ngược về mã máy đọc."""
    tm, da_doc = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 116230'), '2.pdf': _muc('CL 116198')})
    kho, _ = DT.doc_thu_muc(tm)
    DT.doi_ten(tm, DT.ke_hoach(tm, kho, {'2.pdf': {'ma': 'CI 116198', 'doi': True}}))
    assert [p.name for p in DT.ds_pdf(tm)] == ['CI116198.pdf', 'CI116230.pdf'] and DT.doc_lai_tu_dau(tm) == 2
    assert [d['tinh_trang'] for d in DT.ke_hoach(tm, DT.doc_kho_nho(tm))] == ['chua_doc', 'chua_doc']
    assert DT.nhat_ky_doc(tm, DT.doc_kho_nho(tm))[0]['da_doc'] == 0
    monkeypatch.setattr(DT, 'doc_ma_pdf', lambda p, luong=None: (da_doc.append(p.name), _muc('CL 116198' if p.name == 'CI116198.pdf' else 'CI 116230'))[1])
    kho, _ = DT.doc_thu_muc(tm)
    assert da_doc == ['1.pdf', '2.pdf', 'CI116198.pdf', 'CI116230.pdf']
    assert (kho['CI116198.pdf']['ma'], kho['CI116198.pdf']['chot']) == ('CL 116198', 'CI 116198')
    assert [d['tinh_trang'] for d in DT.ke_hoach(tm, kho)] == ['da_dung', 'da_dung']
    assert DT.doc_lai_tu_dau(tmp_path / 'chua_tung_doc') == 0


def test_cau_hinh_may_va_goi_y_so_luong_doc(DT, monkeypatch):
    """Gợi ý số luồng đọc song song theo cấu hình máy (đo 10/11/2026: nhanh nhất là một tiến trình mỗi nhân thật, mỗi tiến trình một
    luồng onnxruntime); tối đa nửa số luồng CPU (người dùng 10/11/2026: không để đọc chiếm hết CPU; config.RAPIDOCR_LUONG_CPU đổi được),
    GPU NVIDIA thì RAPIDOCR_GPU_TIEN_TRINH; theo RAM đang trống (mỗi luồng đọc ~0,6 GB, chừa 1,5 GB), không quá số file."""
    may = DT.cau_hinh_may()
    assert set(may) == {'cpu', 'nhan', 'luong', 'ram_gb', 'ram_trong_gb'} and may['luong'] >= 1 and isinstance(may['cpu'], str)
    assert may['nhan'] is None or 1 <= may['nhan'] <= may['luong']                     # số nhân thật đọc từ chính máy đang chạy
    g = DT.goi_y_song_song
    assert g({'nhan': 8, 'luong': 16, 'ram_gb': 39.4, 'ram_trong_gb': 20.4}) == (8, 8)
    assert g({'nhan': 6, 'luong': 6, 'ram_gb': 16, 'ram_trong_gb': 9.0}) == (3, 3)       # CPU không chia đôi luồng: vẫn chỉ nửa số luồng
    assert g({'nhan': 14, 'luong': 20, 'ram_gb': 32, 'ram_trong_gb': 20.0}) == (10, 10)  # CPU nhân lớn + nhân nhỏ
    assert g({'nhan': None, 'luong': 16, 'ram_gb': 39.4, 'ram_trong_gb': 20.4}) == (8, 8)        # không đọc được nhân thật: ước nửa số luồng
    assert g({'nhan': 8, 'luong': 16, 'ram_gb': 8, 'ram_trong_gb': 3.0}) == (2, 2)       # (3 − 1,5) / 0,6 = 2 luồng đọc
    assert g({'nhan': None, 'luong': 4, 'ram_gb': None, 'ram_trong_gb': None}) == (2, 2) # không đọc được RAM: chỉ theo CPU
    assert g({'nhan': 8, 'luong': 16, 'ram_gb': 32, 'ram_trong_gb': 20}, so_file=3) == (3, 3)
    assert g({'nhan': 2, 'luong': 2, 'ram_gb': 4, 'ram_trong_gb': 0.5}) == (1, 1) and g({'nhan': None, 'luong': 1, 'ram_gb': None, 'ram_trong_gb': None}) == (1, 1)
    monkeypatch.setattr(importlib.import_module('config'), 'RAPIDOCR_LUONG_CPU', 12)
    assert g({'nhan': 8, 'luong': 16, 'ram_gb': 39.4, 'ram_trong_gb': 20.4}) == (8, 12)
    monkeypatch.setattr(DT.toa_do, 'co_gpu', lambda: True)
    assert g({'nhan': 8, 'luong': 16, 'ram_gb': 39.4, 'ram_trong_gb': 20.4}) == (2, 2)


def test_toc_do_do_that_cua_may_va_goi_y_theo_muc_nhanh_nhat(tmp_path, DT, monkeypatch):
    """Số đo tốc độ là của CHÍNH MÁY ĐANG CHẠY (toc_do_mot_nhan.json trong data/_he_thong của máy, cộng dồn các lượt đọc từ 10 file, không tính
    lượt có model OCR): chưa đo đủ hai mức luồng thì gợi ý theo số nhân thật, đo rồi thì theo mức nhanh nhất — không còn con số
    "10–15 %" cố định của máy thử."""
    may = {'cpu': 'CPU thử', 'nhan': 8, 'luong': 16, 'ram_gb': 32, 'ram_trong_gb': 20}
    assert DT.doc_toc_do() == {} and DT.goi_y_song_song(may, toc_do=DT.doc_toc_do()) == (8, 8)
    DT.ghi_toc_do(8, 9, 40)                                                            # dưới 10 file: không ghi
    assert DT.doc_toc_do() == {}
    DT.ghi_toc_do(8, 62, 268)
    assert DT.doc_toc_do() == {8: {'file': 62, 'giay': 268.0}}
    assert DT.goi_y_song_song(may, toc_do=DT.doc_toc_do()) == (8, 8)                     # mới một mức: chưa so được, vẫn theo nhân thật
    DT.ghi_toc_do(1, 62, 250)
    DT.ghi_toc_do(8, 38, 162)                                                          # cộng dồn
    assert DT.doc_toc_do() == {1: {'file': 62, 'giay': 250.0}, 8: {'file': 100, 'giay': 430.0}}
    assert DT.goi_y_song_song(may, toc_do=DT.doc_toc_do()) == (1, 8)                     # máy này 1 luồng nhanh hơn → gợi ý 1
    assert DT.goi_y_song_song(may, so_file=3, toc_do={4: {'file': 20, 'giay': 60}, 8: {'file': 20, 'giay': 70}}) == (3, 3)
    # doc_thu_muc tự ghi: lượt đọc trọn từ 10 file, không model OCR
    kq = {f'{i:02d}.pdf': _muc(f'CI 1162{i:02d}') for i in range(1, 13)}
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, kq)
    dong_ho = iter(range(0, 10000, 5))
    monkeypatch.setattr(DT.time, 'perf_counter', lambda: next(dong_ho))
    DT._tep_toc_do().unlink()
    tk = {}
    DT.doc_thu_muc(tm, thong_ke=tk)
    assert (tk['so_file'], tk['song_song']) == (12, 1) and DT.doc_toc_do() == {1: {'file': 12, 'giay': float(tk['giay'])}}
    DT.doc_lai_tu_dau(tm)
    DT.doc_thu_muc(tm, llm=True, transcribe=lambda anh, prompt=None: ('CI 116201', 'giả'))
    assert DT.doc_toc_do()[1]['file'] == 12                                             # lượt có model OCR không tính vào số đo
    DT._tep_toc_do().write_text('hỏng', encoding='utf-8')
    assert DT.doc_toc_do() == {}
    # đọc bằng GPU (11/11/2026) nhanh gấp mấy lần CPU: số đo riêng, không lẫn với số đo CPU
    assert DT._tep_toc_do().name == 'toc_do_mot_nhan.json'
    monkeypatch.setattr(DT.toa_do, 'co_gpu', lambda: True)
    assert DT._tep_toc_do().name == 'toc_do_gpu.json' and DT.doc_toc_do() == {}
    DT.ghi_toc_do(2, 12, 30.0)
    assert DT.doc_toc_do() == {2: {'file': 12, 'giay': 30.0}}
    monkeypatch.setattr(DT.toa_do, 'co_gpu', lambda: False)
    assert DT.doc_toc_do() == {}


# ---------------------------------------------------------------- hộp chọn thư mục (paths.chon_thu_muc, trang Đổi tên)
def test_chon_thu_muc_chay_tien_trinh_con_utf8(monkeypatch):
    """paths.chon_thu_muc: hộp thoại ở tiến trình con Python (-X utf8), kết quả UTF-8 → đường dẫn tiếng Việt nguyên vẹn; Hủy → '';
    tiến trình con lỗi / không chạy được → None."""
    import os
    import subprocess
    paths = importlib.import_module('core.paths')
    goi = []
    def chay(argv, **kw):
        goi.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0, stdout='D:/Hồ sơ quét/Cẩm Lý — đợt 1'.encode('utf-8'), stderr=b'')
    monkeypatch.setattr(paths.subprocess, 'run', chay)
    assert paths.chon_thu_muc('Chọn thư mục', r'D:\Hồ sơ quét') == os.path.normpath('D:/Hồ sơ quét/Cẩm Lý — đợt 1')
    argv, kw = goi[0]
    assert argv[:4] == [paths.PYTHON, '-X', 'utf8', '-c'] and argv[5:] == ['Chọn thư mục', r'D:\Hồ sơ quét'] and kw['capture_output']
    assert 'askdirectory' in argv[4] and '-topmost' in argv[4] and 'encode("utf-8")' in argv[4]
    compile(argv[4], 'hop_chon', 'exec')                                     # mã của tiến trình con đúng cú pháp
    monkeypatch.setattr(paths.subprocess, 'run', lambda argv, **kw: subprocess.CompletedProcess(argv, 0, stdout=b'', stderr=b''))
    assert paths.chon_thu_muc('Chọn thư mục') == ''
    monkeypatch.setattr(paths.subprocess, 'run', lambda argv, **kw: subprocess.CompletedProcess(argv, 1, stdout=b'', stderr=b'No module named tkinter'))
    assert paths.chon_thu_muc('Chọn thư mục') is None
    monkeypatch.setattr(paths.subprocess, 'run', lambda argv, **kw: (_ for _ in ()).throw(OSError('không chạy được')))
    assert paths.chon_thu_muc('Chọn thư mục') is None
