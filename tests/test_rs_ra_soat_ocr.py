"""Rà soát — bảng ra_soat.xlsx / Sheet rà soát (phần lõi còn lại sau khi bỏ giao diện Streamlit, 11/11/2026): ghi lại đúng dòng khi bảng bị dời, values.append không nhân đôi, ghi không đè, bảng cụt, nhãn nút đọc lại.

Gộp ngày 02/11/2026 từ 6 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c1a_ra_soat_ocr.py
- test_rs_c5a_bang_ra_soat.py
- test_rs_c1a_ghi_ra_soat.py
- test_rs_c2a_ra_soat_ocr.py
- test_rs_c4a_ra_soat_so.py
- test_rs_c1_rv.py (phần A)"""

import json
import os
import sys
import threading
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

import kho
import openpyxl
import pytest
import requests
from kho import bang as B, chia_se
from kho.bang_gia import MayChuSheets, SheetsGia
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.sheets_rest import GOC_SHEETS, SheetsRest
from ocr import review

from conftest import load_script, ROOT

sys.path.insert(0, str(ROOT / 'ui'))

from core import ra_soat  # noqa: E402


# ======================================================================== từ test_rs_c1a_ra_soat_ocr.py
KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
BO_QUA = [{'ma_ho_so': '', 'ten_file': 'x.pdf', 'trang_thai': 'bo_qua', 'ly_do': 'sai', 'canh_bao': ''}]
SO_HS = {'HS1': (1, 1), 'HS2': (1, 1)}


def _row(_id, ma, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}})
    r.update(kw)
    return r


def _dong():
    return [_row('HS1#1', 'HS1', C='AB 400 400', H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), AA=86.3),
            _row('HS1#2', 'HS1', H='', I='', J=''),
            _row('HS2#1', 'HS2', C='CD 000001', D=date(2020, 1, 1), H='TRAN THI GIA', I='000000000002', J=date(1980, 2, 2))]


def _bang(kg, p='t/p/dot/p1/ra_soat.xlsx'):
    k, b = kg.mo()
    t = k.tao_sheet(p)
    review.tao_ra_soat_sheets(b, t.id, _dong(), BO_QUA, SO_HS)
    return k, b, B.BangRef(t.id, review.SHEET)


# ======================================================================== từ test_rs_c5a_bang_ra_soat.py
def _chen_dong_trong(kg):
    """Móc truoc_ghi: Bình chèn một dòng trống ngay trên dòng 2 (HS1#1) trên web Sheets, trước lần ghi đầu."""
    def chen(sid):
        kg.ms.truoc_ghi = None
        tab = next(t for t in kg.ms.bang[sid]['tabs'] if t['properties']['title'] == review.SHEET)
        tab['o'] = {((r + 1) if r >= 1 else r, c): o for (r, c), o in tab['o'].items()}
        tab['properties']['gridProperties']['rowCount'] += 1
    return chen


class _PhienHttpGia:
    """Phiên HTTP giả cho SheetsRest: chuyển lời gọi REST sang SheetsGia (máy chủ). `het_gio_sau_append` lần: máy chủ đã nhận và ghi
    xong values:append rồi phía khách mới hết giờ đọc (requests.Timeout) — như mất mạng ngay sau khi gửi."""

    def __init__(self, sg, het_gio_sau_append=0):
        self.sg, self.con, self.append = sg, het_gio_sau_append, 0

    def request(self, method, url, stream=False, **kw):
        p, body = kw.get('params') or {}, kw.get('json')
        sid, _, phan = url[len(GOC_SHEETS) + 1:].partition('/')
        if sid.endswith(':batchUpdate'):
            d = self.sg.sheets_cap_nhat(sid[:-len(':batchUpdate')], body['requests'], body.get('includeSpreadsheetInResponse', False))
        elif phan == '':
            d = self.sg.sheets_lay(sid, fields=p.get('fields'), ranges=p.get('ranges'), include_grid=p.get('includeGridData') == 'true')
        elif phan == 'values:batchGet':
            d = {'valueRanges': [{'values': v} for v in self.sg.sheets_doc(sid, p['ranges'], p['valueRenderOption'], p['dateTimeRenderOption'], p['majorDimension'])]}
        elif phan == 'values:batchUpdate':
            d = self.sg.sheets_ghi_nhieu(sid, [(x['range'], x['values']) for x in body['data']], body['valueInputOption'])
        elif phan.startswith('values/') and phan.endswith(':append'):
            self.append += 1
            d = self.sg.sheets_noi_dong(sid, unquote(phan[len('values/'):-len(':append')]), body['values'], p['valueInputOption'],
                                        p['insertDataOption'] == 'INSERT_ROWS')
            if self.con:
                self.con -= 1
                raise requests.Timeout('Read timed out (máy chủ đã ghi xong)')
        elif phan.startswith('values/') and method == 'PUT':
            d = self.sg.sheets_ghi_gia_tri(sid, unquote(phan[len('values/'):]), body['values'], p['valueInputOption'])
        else:
            raise NotImplementedError(f'{method} {url}')
        return SimpleNamespace(status_code=200, headers={}, text='', json=lambda: d)


class TestC5aBangRaSoat:
    """Rà soát C5a — lớp bảng Sheets (kho/bang.py) dưới trang Rà soát OCR (chép từ hunter T1b): dòng bị dời giữa lúc đọc và ghi (T1-202 —
    ô ghi nhầm vào dòng khác được trả lại giá trị cũ), values.append không gửi lại sau lỗi mạng (T1-208). `test_ctl_*` là control (xanh).
    Chỉ dữ liệu giả, Drive giả + Sheets giả, không mạng, không sleep."""

    # ---------------------------------------------------------------- chế độ máy: phiên p1 có ra_soat.xlsx
    @pytest.fixture
    def kg(self, dia_ban_tam, monkeypatch):
        """Như tests/test_ra_soat_kho.py::kg, thêm: (1) Drive giả không tự tăng version sau khi tạo (nền ổn định); (2) mỗi lần ghi Sheet qua
        SheetsGia thì version/modifiedTime của file trên Drive giả tăng — như Drive thật (TepKho.phien_ban = Drive `version`, tăng mỗi lần
        đổi: scripts/kho/kho.py:79); (3) KHO_BACKEND=drive, ra_soat.ket_noi_kho → An."""
        mc = MayChuGia(KHO)
        mc.tang_phien_ban_sau_tao = False
        mc.goc = mc.tao_goc()
        kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
        kk.tao_thu_muc('t/p')
        chia_se.cap_quyen(kk, 't/p', AN)
        ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))
        xong_goc = SheetsGia._xong

        def _xong(self, sheet_id, bang):
            xong_goc(self, sheet_id, bang)
            f = mc.files.get(sheet_id)
            if f is not None:
                f['version'] += 1
                f['modifiedTime'] = mc._gio()
        monkeypatch.setattr(SheetsGia, '_xong', _xong)

        def mo(vai=None, viec=None):
            k = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY01', email=AN, viec=viec), cho_chi_muc=0)
            return k, B.Bang(ms.ket_noi(AN), k.ai, KHO)
        monkeypatch.setattr(kho, 'mo_kho_bang', mo)
        monkeypatch.setenv('KHO_BACKEND', 'drive')
        monkeypatch.setattr(ra_soat, 'ket_noi_kho', lambda: mo(viec='ra_soat'))
        return SimpleNamespace(mc=mc, ms=ms, mo=mo)

    def test_ctl_rv2_chen_dong_trong_lop_bang_ghi_lai_dung_dong_va_co_canh_bao(self, kg):
        """CONTROL RV-2 (lớp bảng): dòng trống chèn giữa đọc–ghi → H tới đúng dòng mới của HS1#1, ô ghi nhầm vào dòng trống không trả lại
        được (dòng không có khóa) nên kq.canh_bao báo 'ghi nhầm — xem lịch sử phiên bản'; không có xung đột."""
        k, b, ref = _bang(kg)
        goc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref, full=True)}
        kg.ms.truoc_ghi = _chen_dong_trong(kg)
        kq, _ = review.sua_ra_soat_sheets(b, ref, {'HS1#1': {'H': 'SUA'}}, goc)
        doc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}
        assert doc['HS1#1']['H'] == 'SUA' and kq.xung_dot == []
        assert any('ghi nhầm' in c and 'xem lịch sử phiên bản' in c and 'đã trả lại' not in c for c in kq.canh_bao), kq.canh_bao

    def test_t1_208_values_append_thu_lai_sau_timeout_nhan_dong_roi_khoa_trung(self):
        """T1-208 (GT5; scripts/kho/drive_rest.py:118-127 + scripts/kho/bang.py:300): _goi thử lại MỌI lời gọi khi lỗi mạng / hết giờ đọc,
        kể cả POST values:append không lũy đẳng. Máy chủ đã nhận lần một → lần hai chèn thêm bộ dòng y hệt. Hậu quả: upsert theo khóa
        thấy 'khóa trùng trong bảng — sửa trên Sheet trước' → dòng đó không lưu được từ giao diện nữa (cả bảng nếu là Bước 4 đang thêm).
        ĐÚNG mong đợi: mỗi ID một dòng sau khi thử lại (append kiểm lại khóa trước khi gửi lại, hoặc dọn dòng trùng)."""
        ms = MayChuSheets(KHO)
        ms.tao('S1')
        phien = _PhienHttpGia(ms.ket_noi(AN))
        b = B.Bang(SheetsRest(phien, ngu=lambda giay: None), NguoiLam(may='MAY01', email=AN, viec='ra_soat'), KHO)
        ref = B.BangRef('S1', review.SHEET)
        review.tao_ra_soat_sheets(b, 'S1', _dong(), BO_QUA, SO_HS)              # dựng bảng: mạng tốt
        phien.con = 1                                                           # lần append kế tiếp: máy chủ nhận xong rồi mới hết giờ
        kq, n = review.sua_ra_soat_sheets(b, ref, {}, {}, new_rows=[{'_ma_ho_so': 'HS2', 'H': 'Lê Văn Giả', '_ghi_chu': 'Thêm tay'}])
        ids = [r['_id'] for r in review.doc_ra_soat_sheets(b, ref)]
        goc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref, full=True)}
        kq2, _ = review.sua_ra_soat_sheets(b, ref, {'HS2#tay1': {'_trang_thai': review.STATUS_LOAI}}, goc)
        assert n == 1 and ids.count('HS2#tay1') == 1, \
            f'append gọi {phien.append} lần, bảng có {ids}; lưu dòng tay sau đó: {[(x["cot"], x["ly_do"]) for x in kq2.xung_dot]}'

    def test_ctl_kiem_lai_ghi_lai_dung_dong_khi_doi_cho(self, kg):
        """GT4 (scripts/kho/bang.py:218-239): dòng bị dời giữa đọc–ghi → giá trị vẫn tới đúng dòng theo khóa và có canh_bao
        (tests/test_kho_bang.py::test_upsert_dong_bi_doi_cho_luc_ghi_thi_ghi_lai_dung_dong đã có; đây là bản trên bảng rà soát)."""
        k, b, ref = _bang(kg)
        goc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref, full=True)}

        def doi_cho(sid):
            kg.ms.truoc_ghi = None
            tab = next(t for t in kg.ms.bang[sid]['tabs'] if t['properties']['title'] == review.SHEET)
            for c in range(tab['properties']['gridProperties']['columnCount']):
                tab['o'][(1, c)], tab['o'][(2, c)] = tab['o'].get((2, c), {}), tab['o'].get((1, c), {})
        kg.ms.truoc_ghi = doi_cho
        kq, _ = review.sua_ra_soat_sheets(b, ref, {'HS1#1': {'H': 'SUA'}}, goc)
        doc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}
        assert doc['HS1#1']['H'] == 'SUA' and any('ghi nhầm' in c for c in kq.canh_bao) and kq.xung_dot == []


# ======================================================================== từ test_rs_c1a_ghi_ra_soat.py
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
        trang. ĐÚNG: không còn chữ 'Làm mới' — câu nhắc nút đọc lại dùng đúng nhãn '↻ Đọc lại' (máy chủ giao diện: ui/api/routers)."""
        # 13/11/2026: cách làm của nút ? (nhắc ↻ Đọc lại) chuyển từ ui/core/ra_soat.py sang Hỏi đáp (ui/core/huong_dan.py)
        for f in ('ui/api/routers/ra_soat_ocr.py', 'ui/api/routers/so_theo_doi.py', 'ui/core/tracker_io.py', 'ui/core/huong_dan.py'):
            nd = (ROOT / f).read_text(encoding='utf-8')
            assert 'Làm mới' not in nd, f
            assert NUT_DOC_LAI in nd, f

    # ---------------------------------------------------------------- tài liệu đi cùng nhãn mới
    def test_t6_103_hai_ban_huong_dan_cung_nhan_nut_moi(self):
        """Đổi nhãn nút thì sửa mọi chỗ tài liệu nhắc nhãn cũ: HUONG_DAN_SU_DUNG.md và trang Hướng dẫn trong app (ui/core/huong_dan.py) cùng
        nêu '↻ Đọc lại', '⏹ Dừng' + 'Xác nhận dừng'; không còn 'Làm mới', '■ Dừng',
        'Bản xem (Sheet)' (báo cáo ngày trên kho bỏ 09/11/2026), và không còn câu của khung Thêm dòng tay (bỏ 03/11/2026)."""
        from core import huong_dan
        md = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
        for ten, nd in (('HUONG_DAN_SU_DUNG.md', md), ('ui/core/huong_dan.py', huong_dan.noi_dung('t/p'))):
            for y in ('↻ Đọc lại', '⏹ Dừng', 'Xác nhận dừng'):
                assert y in nd, (ten, y)
            for cu in ('Làm mới', '■ Dừng', 'Bản xem (Sheet)', 'Không thêm được dòng', 'Thêm dòng tay'):
                assert cu not in nd, (ten, cu)
