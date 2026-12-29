"""Rà soát — bảng ra_soat.xlsx (phần lõi còn lại sau khi bỏ giao diện Streamlit, 11/11/2026): ghi không đè, bảng cụt, nhãn nút đọc lại.

Gộp ngày 02/11/2026 từ 6 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c1a_ra_soat_ocr.py
- test_rs_c1a_ghi_ra_soat.py
- test_rs_c2a_ra_soat_ocr.py
- test_rs_c4a_ra_soat_so.py
- test_rs_c1_rv.py (phần A)"""

import json
import os
import re
import sys
import threading
from pathlib import Path

import openpyxl
import pytest
from ocr import review

from conftest import load_script, ROOT

sys.path.insert(0, str(ROOT / 'ui'))


# ======================================================================== từ test_rs_c1a_ra_soat_ocr.py
def _row(_id, ma, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}})
    r.update(kw)
    return r


# ======================================================================== từ test_rs_c1a_ghi_ra_soat.py
def _bang_ra_soat(tmp_path):
    rows = [_row('HS1#1', 'HS1', H='NGUYEN VAN GIA'), _row('HS2#1', 'HS2', H='TRAN THI GIA')]
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, rows, [], {'HS1': (1, 1), 'HS2': (1, 1)})
    return p


# ---------------------------------------------------------------- T4-105: cổng tại os.replace
def _ban_python(monkeypatch, *ten):
    """Test thay os.replace / openpyxl: chạy thân bản Python cả khi bật lõi Rust (BANIN_LOI_RUST=1 — bản Rust không qua hai hàm đó;
    file tạm / bảng bị ghi giữa chừng của bản Rust thử ở tests/test_so_sach_rust.py)."""
    for t in ten:
        monkeypatch.setattr(review, t, getattr(getattr(review, t), '__wrapped__', getattr(review, t)))


class _CongDoiTen:
    """Ép lịch tại os.replace(.tmp → <ten_dich>): luồng tới chỗ đổi tên báo Event rồi chờ cổng riêng của mình. A chạy tới chỗ đổi tên
    (đã lưu .tmp) → B bắt đầu và chạy tới chỗ đổi tên (đè .tmp của A) → A đổi tên xong → B đổi tên.
    Khác bản của hunter: B không bắt buộc phải tới chỗ đổi tên trong lúc A đang chờ — sau khi sửa, update_review giữ khóa nên B đứng
    chờ khóa (không nạp bảng cũ); khi đó cổng của A mở sau 2 s và B chạy trọn sau A."""

    def __init__(self, monkeypatch, ten_dich):
        self.ten, self.cong, self.toi, self.goc = ten_dich, {}, {}, os.replace
        monkeypatch.setattr(os, 'replace', self._replace)

    def _replace(self, src, dst):
        if Path(dst).name == self.ten:
            ten = threading.current_thread().name
            self.toi[ten].set()
            assert self.cong[ten].wait(timeout=20), 'cổng không mở'
        return self.goc(src, dst)

    def chay(self, viec_a, viec_b):
        loi = {}

        def boc(ten, f):
            def _():
                try:
                    f()
                except BaseException as e:      # noqa: BLE001 — traceback người dùng sẽ thấy
                    loi[ten] = e
                    self.toi[ten].set()
            return _

        self.toi = {'A': threading.Event(), 'B': threading.Event()}
        self.cong = {'A': threading.Event(), 'B': threading.Event()}
        ta = threading.Thread(target=boc('A', viec_a), name='A', daemon=True)
        ta.start()
        assert self.toi['A'].wait(timeout=20), 'A không tới chỗ đổi tên'
        tb = threading.Thread(target=boc('B', viec_b), name='B', daemon=True)
        tb.start()
        self.toi['B'].wait(timeout=2)           # trước khi sửa: B tới chỗ đổi tên (đã đè .tmp); sau khi sửa: B chờ khóa
        self.cong['A'].set()
        ta.join(timeout=20)
        self.cong['B'].set()
        tb.join(timeout=20)
        assert not ta.is_alive() and not tb.is_alive(), 'luồng treo'
        return {k: f'{type(v).__name__}: {v}' for k, v in loi.items()}


# ---------------------------------------------------------------- T1-307 / T1-308: hai luồng cùng lưu
def _chay_song_song(ham, n=2):
    """ham(i) trên n luồng (như n phiên Streamlit trong một tiến trình). → [('ok', kq) | ('loi', exc)]."""
    kq = [None] * n

    def _w(i):
        try:
            kq[i] = ('ok', ham(i))
        except BaseException as e:  # noqa: BLE001
            kq[i] = ('loi', e)
    ts = [threading.Thread(target=_w, args=(i,)) for i in range(n)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=90)
    assert all(not t.is_alive() for t in ts), 'luồng treo'
    return kq


class TestC1aGhiRaSoat:
    """Rà soát C1a — bảng rà soát ra_soat.xlsx (chế độ máy): review.update_review đọc-sửa-ghi cả workbook không khóa, tên tạm cố định
    ra_soat.tmp.xlsx (T4-105, T1-307, T1-308). Hai tab Streamlit là hai luồng của CÙNG tiến trình máy chủ nên gọi thẳng update_review trên
    hai luồng, ép lịch tại load_workbook / wb.save / os.replace. Chép từ bộ test tái lập của đợt rà soát (test_rs_t4a_tmp_chung.py,
    test_rs_t1_ghi_file_dich.py), giữ ID trong tên hàm. Chỉ dữ liệu giả."""

    def test_T4_105_ra_soat_hai_tab_luu_cung_luc_mat_sua_va_FileNotFoundError(self, tmp_path, monkeypatch):
        """T4-105: update_review nạp cả ra_soat.xlsx → sửa → save <tên>.tmp.xlsx cố định → os.replace. Hai người kiểm hai dòng khác nhau trên
        hai tab bấm Lưu gần nhau: sửa của tab trước mất, tab sau FileNotFoundError. MONG ĐỢI: cả hai sửa đều còn, không traceback."""
        p = _bang_ra_soat(tmp_path)
        bk = tmp_path / 'bk'
        _ban_python(monkeypatch, '_ghi_review')
        cong = _CongDoiTen(monkeypatch, p.name)
        loi = cong.chay(lambda: review.update_review(p, {'HS1#1': {'_ghi_chu': 'tab A'}}, backup_dir=bk),
                        lambda: review.update_review(p, {'HS2#1': {'_ghi_chu': 'tab B'}}, backup_dir=bk))
        ghi = {r['_id']: r['_ghi_chu_kiem'] for r in review.read_review(p, full=True)}
        assert not loi and ghi == {'HS1#1': 'tab A', 'HS2#1': 'tab B'}, f'ra_soat sau hai lượt lưu: {ghi}; tab bị traceback: {loi}'

    def test_t1_307_update_review_hai_nguoi_cung_luu_mat_sua_doi_mot_ben(self, tmp_path, monkeypatch):
        """T1-307: update_review nạp cả workbook → sửa → ghi lại cả file, không khóa. Hai tab lưu hai dòng khác nhau cùng lúc: cả hai được
        'Đã lưu' nhưng file cuối chỉ còn sửa đổi của một người. ĐÚNG: cả hai dòng đều mang trạng thái vừa lưu.
        Khác bản của hunter: rào hai bên cùng nạp có hạn 2 s và được bỏ qua khi vỡ — sau khi sửa, khóa không cho hai lần nạp chồng nhau."""
        p = _bang_ra_soat(tmp_path)
        rao, khoa, dang_thu = threading.Barrier(2, timeout=2), threading.Lock(), [True]
        goc_load, goc_save, goc_replace = openpyxl.load_workbook, openpyxl.Workbook.save, os.replace

        def load_roi_cho(path, *a, **k):
            wb = goc_load(path, *a, **k)
            if dang_thu[0] and Path(str(path)).name == 'ra_soat.xlsx':
                try:
                    rao.wait()                                # cả hai đã nạp bảng cũ (hai tab cùng bấm Lưu)
                except threading.BrokenBarrierError:
                    pass
            return wb

        def save_giu_khoa(self, filename):                    # cặp ghi .tmp + os.replace của mỗi luồng chạy trọn — chỉ còn lỗi đọc-sửa-ghi
            khoa.acquire()
            try:
                goc_save(self, filename)
            except BaseException:
                khoa.release()
                raise

        def replace_tra_khoa(src, dst):
            try:
                goc_replace(src, dst)
            finally:
                if khoa.locked():
                    khoa.release()

        monkeypatch.setattr(openpyxl, 'load_workbook', load_roi_cho)
        monkeypatch.setattr(openpyxl.Workbook, 'save', save_giu_khoa)
        monkeypatch.setattr(os, 'replace', replace_tra_khoa)
        kq = _chay_song_song(lambda i: review.update_review(p, {f'HS{i + 1}#1': {'_trang_thai': review.STATUS_DA, '_ghi_chu': f'kiểm {i}'}}))
        dang_thu[0] = False
        assert all(k[0] == 'ok' for k in kq), kq              # cả hai đều 'Đã lưu'
        got = {r['_id']: r for r in review.read_review(p)}
        assert got['HS1#1']['_trang_thai'] == review.STATUS_DA and got['HS2#1']['_trang_thai'] == review.STATUS_DA, \
            f'mất sửa đổi của một người kiểm: {[(k, v["_trang_thai"]) for k, v in got.items()]}'

    def test_t1_308_update_review_cung_ten_tmp_mot_tab_FileNotFoundError(self, tmp_path, monkeypatch):
        """T1-308: update_review ghi ra tên tạm CỐ ĐỊNH ra_soat.tmp.xlsx rồi os.replace. Hai tab cùng ghi: bên ghi .tmp sau đè .tmp của
        bên trước, os.replace của bên replace sau ném FileNotFoundError. ĐÚNG: hai luồng cùng ghi không ném lỗi."""
        p = _bang_ra_soat(tmp_path)
        rao, khoa, khoa_replace = threading.Barrier(2, timeout=30), threading.Lock(), threading.Lock()
        goc_save, goc_replace = openpyxl.Workbook.save, os.replace

        def save_roi_cho(self, filename):
            with khoa:
                goc_save(self, filename)
            if Path(str(filename)).name == 'ra_soat.tmp.xlsx':
                rao.wait()                                    # cả hai đã ghi xong CÙNG MỘT file .tmp, giờ mới os.replace

        def replace_tuan_tu(src, dst):
            with khoa_replace:
                goc_replace(src, dst)
        monkeypatch.setattr(openpyxl.Workbook, 'save', save_roi_cho)
        monkeypatch.setattr(os, 'replace', replace_tuan_tu)
        kq = _chay_song_song(lambda i: review.update_review(p, {f'HS{i + 1}#1': {'_ghi_chu': f'kiểm {i}'}}))
        loi = [k[1] for k in kq if k[0] == 'loi']
        assert not loi, f'một tab vỡ: {[repr(e) for e in loi]}'

    # ---------------------------------------------------------------- mtime lúc nạp (trang truyền vào), kiểm trong khóa
    def test_t4_105_update_review_mtime_lech_thi_khong_ghi(self, tmp_path):
        """T4-105 (bổ sung): update_review(mtime=<mtime lúc trang nạp>) — bảng đã đổi (tab khác vừa lưu, Excel) thì ném BangDaDoi, không
        ghi, không để file tạm; mtime khớp thì ghi bình thường."""
        p = _bang_ra_soat(tmp_path)
        m0 = p.stat().st_mtime
        review.update_review(p, {'HS1#1': {'_ghi_chu': 'tab A'}}, mtime=m0)
        with pytest.raises(review.BangDaDoi):
            review.update_review(p, {'HS2#1': {'_ghi_chu': 'tab B'}}, mtime=m0)
        assert {r['_id']: r['_ghi_chu_kiem'] for r in review.read_review(p)} == {'HS1#1': 'tab A', 'HS2#1': ''}
        assert sorted(x.name for x in tmp_path.iterdir()) == ['ra_soat.xlsx']


# ======================================================================== từ test_rs_c2a_ra_soat_ocr.py


# ---------------------------------------------------------------- T8-203: ra_soat.xlsx cụt (write_review ghi thẳng)
def _dong_b4(ma):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}, 'H': 'A'})
    return r


def _phien_bang_cut(cfg, ma='dot1'):
    """Phiên có ho_so/HS1/HS1.json, manifest và ra_soat.xlsx bị cụt — như Bước 4 bị giết giữa wb.save."""
    td = cfg.thu_muc_dot(ma)
    (td['HO_SO'] / 'HS1').mkdir(parents=True)
    (td['HO_SO'] / 'HS1' / 'HS1.json').write_text(json.dumps({'ma_ho_so': 'HS1', 'documents': [], 'rows': [_dong_b4('HS1')], 'issues': []}),
                                                   encoding='utf-8')
    td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
    review.write_review(td['RA_SOAT'], [_dong_b4('HS1')], [], {'HS1': (1, 0)})
    nd = td['RA_SOAT'].read_bytes()
    td['RA_SOAT'].write_bytes(nd[: len(nd) // 2])
    return td


class TestC2aRaSoatOcr:
    """Rà soát C2a — bảng rà soát cụt (T8-203): Bước 5 báo một câu có nguyên nhân, write_review ghi qua file tạm. Các test trang Rà soát
    OCR (AppTest: kết nối kho cũ sau nạp lại code, lỗi kho lúc đọc bảng / ảnh, trạng thái gõ tay ngoài danh mục) bỏ cùng giao diện
    Streamlit — tests/api/test_api_ra_soat_ocr.py kiểm ở tầng API. Chỉ dữ liệu giả."""

    def test_buoc5_bang_cut_bao_ro_khong_traceback(self, dia_ban_tam, monkeypatch):
        """T8-203b: Bước 5 đọc ra_soat.xlsx cụt. ĐÚNG: SystemExit '✗ Không đọc được bảng rà soát …'. Hiện: traceback BadZipFile."""
        td = _phien_bang_cut(dia_ban_tam)
        td['TONG_KET'].write_text('{}', encoding='utf-8')
        b5 = load_script('5_export_ocr_report.py')
        monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', 'dot1', '--dia-ban', 't/p'])
        with pytest.raises(SystemExit, match='bảng rà soát'):
            b5.main()

    def test_t8_203_write_review_ghi_qua_file_tam(self, tmp_path, monkeypatch):
        """T8-203 (gốc): write_review ghi file tạm rồi os.replace như update_review — bị ngắt giữa lúc lưu thì ra_soat.xlsx cũ còn nguyên
        (hoặc chưa có), không có file đích cụt; file tạm không trùng mẫu 'ra_soat*.xlsx' của list_ra_soat."""
        p = tmp_path / 'ra_soat.xlsx'
        review.write_review(p, [_dong_b4('HS1')], [], {'HS1': (1, 0)})
        truoc = p.read_bytes()

        def ngat(self, ten):
            open(ten, 'wb').write(b'PK\x03\x04 cut')
            raise OSError('mất điện giữa lúc lưu (giả)')
        monkeypatch.setattr(openpyxl.Workbook, 'save', ngat)
        _ban_python(monkeypatch, 'write_review')
        with pytest.raises(OSError):
            review.write_review(p, [_dong_b4('HS2')], [], {'HS2': (1, 0)})
        assert p.read_bytes() == truoc and sorted(x.name for x in tmp_path.iterdir()) == ['ra_soat.xlsx']


# ======================================================================== từ test_rs_c4a_ra_soat_so.py
NUT_DOC_LAI = '↻ Đọc lại'


class TestC4aRaSoatSo:
    """Rà soát C4a — câu báo nhắc nút không tồn tại (T2-310) và tài liệu đi cùng nhãn nút mới (T6-103). Các test widget của trang
    Rà soát OCR / Sổ theo dõi (AppTest) bỏ cùng giao diện Streamlit. Chỉ dữ liệu giả."""

    # ---------------------------------------------------------------- T6-103 / T2-310: câu nhắc nút đọc lại
    @pytest.mark.ma_nguon
    def test_t2_310_cau_nhac_nut_dung_nhan_that(self):
        """T2-310: câu báo ở Rà soát OCR / Sổ theo dõi (và lớp ui/core của hai trang) nhắc nút 'Làm mới' / 'Làm mới từ file' không còn trên
        trang. ĐÚNG: không còn chữ 'Làm mới' — câu nhắc nút đọc lại dùng đúng nhãn '↻ Đọc lại', và hai trang bản web có thật nút đó
        (biểu tượng doc_lai = mũi tên vòng ↻, aria-label 'Đọc lại bảng' / 'Đọc lại sổ')."""
        # 13/11/2026: cách làm của nút ? (nhắc ↻ Đọc lại) chuyển từ ui/core/ra_soat.py sang Hỏi đáp (ui/core/huong_dan.py)
        # 28/11/2026: ui/api/routers/{ra_soat_ocr,so_theo_doi}.py gỡ cùng giao diện 8501 (24/11/2026) — câu nhắc của hai trang nay nằm ở
        # trang Vue (ui/web/src/pages); router máy chủ trung tâm chỉ nói 'đọc lại bảng', không nêu tên nút
        trang = ('ui/web/src/pages/ra_soat_ocr.vue', 'ui/web/src/pages/so_theo_doi.vue')
        for f in trang + ('ui/core/tracker_io.py', 'ui/core/huong_dan.py'):
            nd = (ROOT / f).read_text(encoding='utf-8')
            assert 'Làm mới' not in nd, f
            assert NUT_DOC_LAI in nd, f
        for f in trang:                                   # nút thật trên trang: biểu tượng ↻ + nhãn đọc màn hình bắt đầu bằng 'Đọc lại'
            nd = (ROOT / f).read_text(encoding='utf-8')
            assert re.search(r"""<UButton :icon="bieuTuong\('doc_lai'\)"[^>]*:?aria-label="(?:Đọc lại |chu[(]'[^']*doc_lai[^']*'[)])""", nd), f
        for f in ('trung_tam/routers/ra_soat.py', 'trung_tam/routers/so_theo_doi.py'):
            assert 'Làm mới' not in (ROOT / f).read_text(encoding='utf-8'), f

    # ---------------------------------------------------------------- tài liệu đi cùng nhãn mới
    def test_t6_103_hai_ban_huong_dan_cung_nhan_nut_moi(self):
        """Đổi nhãn nút thì sửa mọi chỗ tài liệu nhắc nhãn cũ: HUONG_DAN_SU_DUNG.md và trang Hướng dẫn trong app (ui/core/huong_dan.py) cùng
        nêu '↻ Đọc lại', '⏹ Dừng' + 'Xác nhận dừng'; không còn 'Làm mới', '■ Dừng',
        'Bản xem (Sheet)' (báo cáo ngày trên kho bỏ 09/11/2026), và không còn câu của khung Thêm dòng tay (bỏ 03/11/2026)."""
        from core import huong_dan
        md = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
        for ten, nd in (('HUONG_DAN_SU_DUNG.md', md), ('ui/core/huong_dan.py', huong_dan.guide_markdown('t/p'))):
            for y in ('↻ Đọc lại', '⏹ Dừng', 'Xác nhận dừng'):
                assert y in nd, (ten, y)
            for cu in ('Làm mới', '■ Dừng', 'Bản xem (Sheet)', 'Không thêm được dòng', 'Thêm dòng tay'):
                assert cu not in nd, (ten, cu)
