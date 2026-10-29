"""Rà soát C1a — bảng rà soát ra_soat.xlsx (chế độ máy): review.update_review đọc-sửa-ghi cả workbook không khóa, tên tạm cố định
ra_soat.tmp.xlsx (T4-105, T1-307, T1-308). Hai tab Streamlit là hai luồng của CÙNG tiến trình máy chủ nên gọi thẳng update_review trên
hai luồng, ép lịch tại load_workbook / wb.save / os.replace. Chép từ bộ test tái lập của đợt rà soát (test_rs_t4a_tmp_chung.py,
test_rs_t1_ghi_file_dich.py), giữ ID trong tên hàm. Chỉ dữ liệu giả."""

import os
import threading
from pathlib import Path

import openpyxl
import pytest

from ocr import review
from test_review_update import _row


def _bang_ra_soat(tmp_path):
    rows = [_row('HS1#1', 'HS1', H='NGUYEN VAN GIA'), _row('HS2#1', 'HS2', H='TRAN THI GIA')]
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, rows, [], {'HS1': (1, 1), 'HS2': (1, 1)})
    return p


# ---------------------------------------------------------------- T4-105: cổng tại os.replace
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


def test_T4_105_ra_soat_hai_tab_luu_cung_luc_mat_sua_va_FileNotFoundError(tmp_path, monkeypatch):
    """T4-105: update_review nạp cả ra_soat.xlsx → sửa → save <tên>.tmp.xlsx cố định → os.replace. Hai người kiểm hai dòng khác nhau trên
    hai tab bấm Lưu gần nhau: sửa của tab trước mất, tab sau FileNotFoundError. MONG ĐỢI: cả hai sửa đều còn, không traceback."""
    p = _bang_ra_soat(tmp_path)
    bk = tmp_path / 'bk'
    cong = _CongDoiTen(monkeypatch, p.name)
    loi = cong.chay(lambda: review.update_review(p, {'HS1#1': {'_ghi_chu': 'tab A'}}, backup_dir=bk),
                    lambda: review.update_review(p, {'HS2#1': {'_ghi_chu': 'tab B'}}, backup_dir=bk))
    ghi = {r['_id']: r['_ghi_chu_kiem'] for r in review.read_review(p, full=True)}
    assert not loi and ghi == {'HS1#1': 'tab A', 'HS2#1': 'tab B'}, f'ra_soat sau hai lượt lưu: {ghi}; tab bị traceback: {loi}'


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


def test_t1_307_update_review_hai_nguoi_cung_luu_mat_sua_doi_mot_ben(tmp_path, monkeypatch):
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


def test_t1_308_update_review_cung_ten_tmp_mot_tab_FileNotFoundError(tmp_path, monkeypatch):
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
def test_t4_105_update_review_mtime_lech_thi_khong_ghi(tmp_path):
    """T4-105 (bổ sung): update_review(mtime=<mtime lúc trang nạp>) — bảng đã đổi (tab khác vừa lưu, Excel) thì ném BangDaDoi, không
    ghi, không để file tạm; mtime khớp thì ghi bình thường."""
    p = _bang_ra_soat(tmp_path)
    m0 = p.stat().st_mtime
    review.update_review(p, {'HS1#1': {'_ghi_chu': 'tab A'}}, mtime=m0)
    with pytest.raises(review.BangDaDoi):
        review.update_review(p, {'HS2#1': {'_ghi_chu': 'tab B'}}, mtime=m0)
    assert {r['_id']: r['_ghi_chu_kiem'] for r in review.read_review(p)} == {'HS1#1': 'tab A', 'HS2#1': ''}
    assert sorted(x.name for x in tmp_path.iterdir()) == ['ra_soat.xlsx']
