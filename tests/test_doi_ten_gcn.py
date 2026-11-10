"""Đổi tên PDF hồ sơ quét theo mã GCN (scripts/doi_ten_gcn.py — thí điểm 10/11/2026): doc_ma_pdf và LLM giả, không chạy model; mã
trong test là số giả."""

import importlib
import os
import stat

import pytest

from conftest import pdf_gia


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
    assert DT.ten_theo_ma('CI 116241') == 'CI116241-GCN.pdf'
    from ocr import ingest
    assert ingest.parse_name('CI116241-GCN.pdf')[:2] == ('CI116241', 'GCN')          # đúng cú pháp Bước 4 nhận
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
        assert DT.doi_ten(tm, DT.ke_hoach(tm, kho)) == [(ten, 'CI116241-GCN.pdf', '')]
        assert sorted(p.name for p in tm.iterdir()) == ['CI116241-GCN.pdf', DT.TEN_NHAT_KY]
        nk = DT.doc_nhat_ky(tm)
        assert (nk[0]['Tên cũ'], nk[0]['Tên mới']) == (unicodedata.normalize('NFC', ten), 'CI116241-GCN.pdf')      # nhật ký đọc ra dạng NFC
        assert DT.ke_hoach(tm, DT.doc_kho_nho(tm))[0]['tinh_trang'] == 'da_dung'
        assert DT.thu_muc_gan_nhat(str(tm)) == str(tm) == DT.thu_muc_gan_nhat()
        bo_nho.add(DT.tep_kho_nho(tm))
    assert len(bo_nho) == 2


def test_ke_hoach_tien_to_le_sua_tay_trung_va_da_dung(tmp_path, DT, monkeypatch):
    kq = {'1.pdf': _muc('CI 116230'), '2.pdf': _muc('CI 116229'), '3.pdf': _muc('CI 116228'), '4.pdf': _muc('CL 116198'),
          '5.pdf': _muc('CI 116212', True, 'nhieu_ung_vien'), '6.pdf': _muc(None, True, 'trang_noi_dung', khung=False),
          'CI116226-GCN.pdf': _muc('CI 116226'), '8.pdf': _muc('CI 116230'), '9.pdf': _muc('CI 116227')}
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, kq)
    kho, _ = DT.doc_thu_muc(tm)
    pdf_gia(tm / '9.pdf', pages=3)                                                     # đổi sau khi đọc → Chưa đọc
    kh = {d['ten']: d for d in DT.ke_hoach(tm, kho)}
    assert [d['ten'] for d in DT.ke_hoach(tm, kho)][:3] == ['1.pdf', '2.pdf', '3.pdf']
    assert (kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi'], kh['2.pdf']['ten_moi'], kh['2.pdf']['nguon']) == ('chac', True, 'CI116229-GCN.pdf', 'Máy đọc')
    # "CL" chỉ gặp một lần giữa nhiều "CI" → cần kiểm, không tick sẵn (đo 10/11/2026: chữ I mất chân đọc thành L, chắc 4/4 phiếu)
    assert (kh['4.pdf']['tinh_trang'], kh['4.pdf']['doi'], kh['4.pdf']['ghi_chu']) == ('can_kiem', False, DT.TEN_LY_DO['tien_to_le'])
    assert (kh['5.pdf']['tinh_trang'], kh['5.pdf']['doi'], kh['5.pdf']['ghi_chu']) == ('can_kiem', False, DT.TEN_LY_DO['nhieu_ung_vien'])
    assert (kh['6.pdf']['tinh_trang'], kh['6.pdf']['ten_moi'], kh['6.pdf']['doi']) == ('khong_ma', '', False)
    assert (kh['CI116226-GCN.pdf']['tinh_trang'], kh['CI116226-GCN.pdf']['doi']) == ('da_dung', False)
    assert kh['1.pdf']['tinh_trang'] == kh['8.pdf']['tinh_trang'] == 'trung' and kh['1.pdf']['ghi_chu'] == 'Cùng mã với 8.pdf' and not kh['1.pdf']['doi']
    assert (kh['9.pdf']['tinh_trang'], kh['9.pdf']['doi']) == ('chua_doc', False)
    assert DT.tien_to_le({'a': 'CI 1', 'b': 'CI 2', 'c': 'CL 3'}) == set()              # lô nhỏ: chưa đủ căn cứ
    # bảng trên trang: gõ lại mã (thường / liền đều được) = Sửa tay và đồng ý đổi; tick dòng cần kiểm; bỏ tick dòng chắc; gõ sai dạng
    sua = {'4.pdf': {'ma': 'ci116198', 'doi': False}, '5.pdf': {'ma': 'CI 116212', 'doi': True}, '2.pdf': {'ma': 'CI 116229', 'doi': False},
           '6.pdf': {'ma': 'CI 1162', 'doi': True}, '8.pdf': {'ma': 'CI 116231', 'doi': False}, '3.pdf': {'ma': '', 'doi': True}}
    kh = {d['ten']: d for d in DT.ke_hoach(tm, kho, sua)}
    assert (kh['4.pdf']['ma'], kh['4.pdf']['tinh_trang'], kh['4.pdf']['nguon'], kh['4.pdf']['doi'], kh['4.pdf']['ten_moi']) == \
        ('CI 116198', 'sua_tay', 'Sửa tay', True, 'CI116198-GCN.pdf')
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
    (tm / 'CI116229-GCN.pdf').write_bytes(b'file khac da co')                          # đích đã có → không ghi đè
    (tm / '3.pdf').unlink()                                                            # file biến mất sau khi lập kế hoạch
    kq = DT.doi_ten(tm, kh)
    assert kq == [('1.pdf', 'CI116230-GCN.pdf', ''), ('2.pdf', 'CI116229-GCN.pdf', 'thư mục đã có file cùng tên'),
                  ('3.pdf', 'CI116228-GCN.pdf', 'không còn file này trong thư mục')]
    assert sorted(p.name for p in tm.iterdir()) == ['2.pdf', '4.pdf', 'CI116229-GCN.pdf', 'CI116230-GCN.pdf', DT.TEN_NHAT_KY]
    assert (tm / 'CI116229-GCN.pdf').read_bytes() == b'file khac da co'
    nk = DT.doc_nhat_ky(tm)
    assert [(r['Tên cũ'], r['Tên mới'], r['Kết quả']) for r in nk[::-1]] == [
        ('1.pdf', 'CI116230-GCN.pdf', 'Đã đổi'), ('2.pdf', 'CI116229-GCN.pdf', 'Không đổi: thư mục đã có file cùng tên'),
        ('3.pdf', 'CI116228-GCN.pdf', 'Không đổi: không còn file này trong thư mục')]
    assert nk[-1]['Mã GCN'] == 'CI 116230' and nk[-1]['Nguồn mã'] == 'Máy đọc' and nk[-1]['Máy đọc'].startswith('RapidOCR: CI 116230 (4 phiếu')
    assert nk[-1]['Thời điểm'] and nk[-1]['Máy']
    # file đã đổi: bộ nhớ theo sang tên mới (không phải đọc lại), giờ là Đã đúng tên; file lạ trùng tên đích thì chưa đọc
    kho = DT.doc_kho_nho(tm)
    assert 'CI116230-GCN.pdf' in kho and '1.pdf' not in kho and da_doc == ['1.pdf', '2.pdf', '3.pdf', '4.pdf']
    kh = {d['ten']: d for d in DT.ke_hoach(tm, kho)}
    assert kh['CI116230-GCN.pdf']['tinh_trang'] == 'da_dung' and kh['CI116229-GCN.pdf']['tinh_trang'] == 'chua_doc'
    assert (kh['2.pdf']['tinh_trang'], kh['2.pdf']['doi'], kh['2.pdf']['ghi_chu']) == ('trung', False, 'Thư mục đã có file CI116229-GCN.pdf')
    # lần đổi sau nối thêm vào nhật ký (mới nhất trước); dòng Sửa tay ghi nguồn
    kq = DT.doi_ten(tm, DT.ke_hoach(tm, kho, {'4.pdf': {'ma': 'CE 733772', 'doi': False}}))
    assert kq == [('4.pdf', 'CE733772-GCN.pdf', '')]
    nk = DT.doc_nhat_ky(tm)
    assert len(nk) == 4 and (nk[0]['Tên mới'], nk[0]['Mã GCN'], nk[0]['Nguồn mã']) == ('CE733772-GCN.pdf', 'CE 733772', 'Sửa tay')
    # mã sửa tay đã duyệt được nhớ: file vừa đổi là Đã đúng tên, không bị đề xuất đổi ngược về mã máy đọc (CE 733771)
    kh = {d['ten']: d for d in DT.ke_hoach(tm, DT.doc_kho_nho(tm))}
    assert (kh['CE733772-GCN.pdf']['tinh_trang'], kh['CE733772-GCN.pdf']['ma']) == ('da_dung', 'CE 733772')
    assert DT.doi_ten(tm, DT.ke_hoach(tm, DT.doc_kho_nho(tm))) == [] and len(DT.doc_nhat_ky(tm)) == 4       # không còn gì để đổi


def test_nhat_ky_dang_mo_hoac_hong_thi_khong_doi_file_nao(tmp_path, DT, monkeypatch):
    tm, _ = _thu_muc(tmp_path, DT, monkeypatch, {'1.pdf': _muc('CI 116230'), '2.pdf': _muc('CI 116229')})
    kho, _ = DT.doc_thu_muc(tm)
    assert DT.doi_ten(tm, DT.ke_hoach(tm, kho, {'2.pdf': {'ma': 'CI 116229', 'doi': False}})) == [('1.pdf', 'CI116230-GCN.pdf', '')]
    nk = tm / DT.TEN_NHAT_KY
    os.chmod(nk, stat.S_IREAD)                                                          # như đang mở trong Excel: không mở ghi được
    try:
        with pytest.raises(PermissionError):
            DT.doi_ten(tm, DT.ke_hoach(tm, DT.doc_kho_nho(tm)))
    finally:
        os.chmod(nk, stat.S_IREAD | stat.S_IWRITE)
    assert (tm / '2.pdf').is_file()
    nk.write_bytes(b'khong phai excel')
    with pytest.raises(ValueError, match='hỏng hoặc không phải file Excel'):
        DT.doi_ten(tm, DT.ke_hoach(tm, DT.doc_kho_nho(tm)))
    assert (tm / '2.pdf').is_file()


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
