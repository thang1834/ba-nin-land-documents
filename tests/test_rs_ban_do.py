"""Rà soát — trang Bản đồ (phần lõi còn lại sau khi bỏ giao diện Streamlit, 11/11/2026): tài liệu gọi đúng nhãn nút, xóa .dgn
(dời sang _cu_), bảng cập nhật thửa CAP_NHAT_THUA, chi phí tự lưu chế độ kho, câu hết lần thử Drive / Sheets.

Gộp ngày 02/11/2026 từ 8 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên test, docstring và mốc ngày của
file đó. Các test AppTest / JS (streamlit-folium) của trang Streamlit đã bỏ cùng giao diện cũ (phần còn giá trị đã có test API ở
tests/api/test_api_ban_do.py, Vitest ở ui/web/tests/ban-do.test.ts)."""

import functools
import inspect
import json
import os
import shutil
import sys
import threading
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import config
import openpyxl
import pytest
from kho.bang_gia import SheetsGia
from kho.kho_gia import DriveGia

from conftest import ROOT
from test_bang_kho_loai_b import DB
import test_bang_kho_loai_b
import test_giao_dien_kho

sys.path.insert(0, str(ROOT / 'ui'))

from core import ban_do as BD, huong_dan  # noqa: E402


# ======================================================================== từ test_rs_c4b_ban_do.py
HD = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
GD = (ROOT / 'docs' / 'giao-dien.md').read_text(encoding='utf-8')


class TestC4bBanDo:
    """Rà soát C4b — trang Bản đồ: tài liệu gọi đúng nhãn nút đọc .dgn và cách sửa ô Số tờ (T10-109, chốt người dùng). Phần AppTest
    của trang (ô có key theo giá trị trên đĩa, đổi địa bàn, kích thước khung, escape thẻ thửa) bỏ cùng giao diện Streamlit."""

    def test_t10_109_tai_lieu_ten_nut_va_cach_sua_so_to(self):
        """HUONG_DAN mục 2b và Hỏi đáp (giống từng chữ ở ui/core/huong_dan.py) gọi đúng nhãn nút thật và cách sửa số tờ có tác dụng;
        docs/giao-dien.md gọi đúng tên mục. 13/11/2026: tải / đọc .dgn là mục Bộ bản đồ của trang Quản trị (trước là tab Quản lý bản đồ
        của trang Bản đồ) — HUONG_DAN tả ở dòng Quản trị của bảng mục 2b, giao-dien.md ở mục 2.7."""
        dong = next(ln for ln in HD.split('\n') if ln.startswith('| **Quản trị** |'))
        tl = next(a for _, q, a in huong_dan.HOI_DAP if q == 'Đọc file .dgn bản đồ thế nào?')
        for ten, s in (('HUONG_DAN 2b', dong), ('Hỏi đáp', tl)):
            sai = [c for c in ('nút **Đọc**', 'bấm **Đọc**', 'gõ vào ô **Số tờ** và **Đọc lại**', 'gõ ô **Số tờ** rồi **Đọc lại**') if c in s]
            assert not sai, (ten, sai)
            for nhan in ('Đọc N file cần đọc', 'Số tờ (tùy chọn)', 'Đọc lại 1 file đã chọn'):     # nhãn dựng lúc chạy: in đậm hoặc trong ngoặc kép
                assert f'**{nhan}**' in s or f'"{nhan}"' in s, (ten, nhan)
        assert 'Bản đồ DGN của địa bàn' not in GD and '### 2.7 Mục Bộ bản đồ của trang Quản trị' in GD
        assert 'Khối File bản đồ (.dgn) của địa bàn' not in GD and 'tab **Quản lý bản đồ**' not in HD + GD


# ======================================================================== từ test_rs_c1b_ban_do_xoa.py
def _tra_loi(cau):
    return next(a for _, q, a in huong_dan.HOI_DAP if q == cau)


class TestC1bBanDoXoa:
    """Rà soát C1b — T10-104: tài liệu nói "Không xóa. File trong dau_vao/ không bị sửa", còn trang Bản đồ (chế độ máy) xóa vĩnh viễn file .dgn
    trong dau_vao/ban_do/<bộ>/ (nút Xóa hẳn / Xóa hẳn bộ). Chốt 29/10/2026: đổi thành dời .dgn sang dau_vao/ban_do/_cu_<giờ>/ (nút bỏ
    từng file .dgn bỏ 04/11/2026, BD.xoa_dgn bỏ 11/11/2026 — còn Bỏ bộ),
    tài liệu "không xóa" giữ nguyên. Chép từ test_rs_t10_huong_dan_ui.py (giữ ID), đổi phần mã theo phương án đã chốt (phía API:
    tests/api/test_api_ban_do.py::test_bo_bo_doi_dgn_sang_cu). Dữ liệu giả."""

    def test_t10_104_xoa_bo_doi_dgn_sang_cu(self, dia_ban_tam):
        """T10-104: 'Xóa hẳn bộ' gọi BD.xoa_bo → rmtree cả thư mục .dgn của bộ. ĐÚNG (chốt): thư mục .dgn của bộ dời nguyên sang
        dau_vao/ban_do/_cu_<giờ>/<bộ>/, tờ đã đọc bỏ, bộ biến mất khỏi danh sách."""
        cfg = dia_ban_tam
        BD.tao_bo('Sau quy hoạch')
        ma, _ = BD.tao_bo('Thử nghiệm')
        tm = cfg.thu_muc_bo_ban_do(ma)
        (tm['DGN'] / 'DC81.dgn').write_bytes(b'gia')
        cfg_moi = BD.xoa_bo(ma)
        assert ma not in cfg_moi['bo'] and not tm['DGN'].exists() and not tm['JSON'].exists()
        cu = sorted(cfg.INPUT_BAN_DO.glob(f'_cu_*/{ma}/DC81.dgn'))
        assert len(cu) == 1 and cu[0].read_bytes() == b'gia', 'thư mục .dgn của bộ bị xóa vĩnh viễn'
        assert ma not in cfg.doc_bo_ban_do()['bo']                       # thư mục _cu_ không thành bộ mới khi quét
        tl = _tra_loi('Chương trình có xóa hay ghi đè dữ liệu không?')               # câu Hỏi đáp "không xóa" giữ nguyên
        assert tl.startswith('Không xóa. File trong `dau_vao/` không bị sửa (trừ *Tự xếp hồ sơ* và ghép ảnh'), tl[:90]


# ======================================================================== từ test_rs_c1b_cap_nhat_thua.py
def _chay_song_song(ham, n=2):
    """ham(i) trên n luồng (như n tab Streamlit — mỗi phiên một luồng trong cùng tiến trình). → [('ok', kq) | ('loi', exc)]."""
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


class _CongDoiTen:
    """Ép lịch tại os.replace(.tmp → <ten_dich>): A chạy tới chỗ đổi tên (đã lưu .tmp) → B bắt đầu, chạy tới chỗ đổi tên (đè .tmp
    của A) → A đổi tên xong → B đổi tên. Khác bản của hunter: B không bắt buộc phải tới chỗ đổi tên trong lúc A chờ — sau khi sửa
    luu_cap_nhat giữ khóa nên B đứng chờ khóa; cổng của A mở sau 2 s và B chạy trọn sau A."""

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
                except BaseException as e:      # noqa: BLE001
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
        self.toi['B'].wait(timeout=2)
        self.cong['A'].set()
        ta.join(timeout=20)
        self.cong['B'].set()
        tb.join(timeout=20)
        assert not ta.is_alive() and not tb.is_alive(), 'luồng treo'
        return {k: f'{type(v).__name__}: {v}' for k, v in loi.items()}


class TestC1bCapNhatThua:
    """Rà soát C1b — bảng cập nhật thửa từ bản đồ CAP_NHAT_THUA.xlsx (chế độ máy): luu_cap_nhat đọc-sửa-ghi cả file không khóa, tên .tmp
    cố định (T1-301, T4-104, T1-302); bộ bản đồ tên "Sao lưu" / "Raw" nhận chính thư mục hệ thống ban_do/sao_luu/ (T1-310). Chép từ bộ
    test tái lập của đợt rà soát (test_rs_t1_cap_nhat_thua.py, test_rs_t4a_tmp_chung.py), giữ ID trong tên hàm; chỗ khác bản của hunter
    ghi ở docstring; test control xanh trước và sau khi sửa. Dữ liệu toàn bịa."""

    kg = staticmethod(test_bang_kho_loai_b.kg)

    # ---------------------------------------------------------------- T1-301 / T4-104 / T1-302: luu_cap_nhat chế độ máy
    def test_hai_tab_luu_hai_thua_khac_nhau_cung_luc_mat_mot_ban_ghi(self, tmp_path, monkeypatch):
        """T1-301: luu_cap_nhat nạp CẢ file → tat_ca[khoa] = rec → ghi lại CẢ file, không khóa. Hai tab tự lưu hai thửa khác nhau trong
        cùng khoảnh khắc: cả hai thấy toast 'Đã lưu thửa …' nhưng file cuối chỉ còn một thửa. ĐÚNG: file cuối có 81_1, 81_2 và 81_3.
        Khác bản của hunter: rào "cả hai đã nạp" có hạn 2 s và được bỏ qua khi vỡ — sau khi sửa, khóa không cho hai lần nạp chồng nhau."""
        p = tmp_path / 'CAP_NHAT_THUA.xlsx'
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'có sẵn'}, backup_dir=tmp_path / 'sl')
        rao, khoa_ghi = threading.Barrier(2, timeout=2), threading.Lock()
        goc_nap, goc_ghi, goc_copy = BD.nap_cap_nhat, BD._ghi_cap_nhat, BD.shutil.copy2

        def nap_roi_cho(path):
            d = goc_nap(path)
            try:
                rao.wait()                                    # cả hai tab đã nạp trạng thái cũ (cùng bấm lưu)
            except threading.BrokenBarrierError:
                pass
            return d

        def sao_luu_giu_khoa(src, dst):                       # sao lưu + ghi của mỗi tab chạy trọn, không chen nhau — chỉ còn lỗi đọc-sửa-ghi
            khoa_ghi.acquire()
            try:
                return goc_copy(src, dst)
            except BaseException:
                khoa_ghi.release()
                raise

        def ghi_tra_khoa(path, tat_ca):
            try:
                goc_ghi(path, tat_ca)
            finally:
                khoa_ghi.release()
        monkeypatch.setattr(BD, 'nap_cap_nhat', nap_roi_cho)
        monkeypatch.setattr(BD.shutil, 'copy2', sao_luu_giu_khoa)
        monkeypatch.setattr(BD, '_ghi_cap_nhat', ghi_tra_khoa)
        thua = ['81_2', '81_3']
        kq = _chay_song_song(lambda i: BD.luu_cap_nhat(p, thua[i], 81, 2 + i, {'Chủ sử dụng xác minh': f'Chủ Giả {i}', 'Xác minh chủ': 'Đã xác minh'},
                                                       backup_dir=tmp_path / 'sl'))
        assert all(k[0] == 'ok' for k in kq), kq              # cả hai tab đều 'Đã lưu thửa …'
        con = goc_nap(p)
        assert set(con) == {'81_1', '81_2', '81_3'}, f'mất bản ghi: file chỉ còn {sorted(con)}'

    def test_hai_tab_cung_ten_tmp_mot_tab_FileNotFoundError(self, tmp_path, monkeypatch):
        """T1-302: _ghi_cap_nhat ghi ra tên tạm CỐ ĐỊNH CAP_NHAT_THUA.tmp.xlsx rồi os.replace. Hai tab cùng ghi: .tmp của tab sau đè .tmp
        của tab trước; os.replace của tab replace sau ném FileNotFoundError (trang chỉ bắt PermissionError/KhoLoi). ĐÚNG: hai luồng cùng ghi
        không ném lỗi, file có cả hai thửa, không để file tạm."""
        p = tmp_path / 'CAP_NHAT_THUA.xlsx'
        rao, khoa, khoa_replace = threading.Barrier(2, timeout=30), threading.Lock(), threading.Lock()
        goc_save, goc_replace = openpyxl.Workbook.save, os.replace

        def save_roi_cho(self, filename):
            with khoa:
                goc_save(self, filename)
            if Path(str(filename)).name == 'CAP_NHAT_THUA.tmp.xlsx':
                rao.wait()                                    # cả hai đã ghi xong CÙNG MỘT .tmp, giờ mới os.replace

        def replace_tuan_tu(src, dst):
            with khoa_replace:                                # hai os.replace chạy lần lượt
                goc_replace(src, dst)
        monkeypatch.setattr(openpyxl.Workbook, 'save', save_roi_cho)
        monkeypatch.setattr(os, 'replace', replace_tuan_tu)
        kq = _chay_song_song(lambda i: BD.luu_cap_nhat(p, f'81_{i + 1}', 81, i + 1, {'Ghi chú': f'ghi chú {i}'}, backup_dir=tmp_path / 'sl'))
        loi = [k[1] for k in kq if k[0] == 'loi']
        assert not loi, f'một tab vỡ: {[repr(e) for e in loi]}'
        assert set(BD.nap_cap_nhat(p)) == {'81_1', '81_2'}
        assert sorted(x.name for x in tmp_path.iterdir() if x.is_file()) == [p.name]

    def test_T4_104_ban_do_cap_nhat_thua_hai_tab_mat_thua_va_FileNotFoundError(self, tmp_path, monkeypatch):
        """T4-104: luu_cap_nhat nạp CẢ file CAP_NHAT_THUA.xlsx → thêm thửa → ghi lại cả file qua CAP_NHAT_THUA.tmp.xlsx cố định; trang Bản đồ
        tự lưu khi đổi ô, hai tab sửa hai thửa gần cùng lúc: thửa của tab trước biến mất, tab sau FileNotFoundError.
        MONG ĐỢI: cả hai thửa đều được lưu, không traceback."""
        p = tmp_path / 'ban_do' / config.BAN_DO_CAP_NHAT_FILE
        bk = tmp_path / 'ban_do' / 'sao_luu'
        cong = _CongDoiTen(monkeypatch, p.name)
        loi = cong.chay(lambda: BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'tab A'}, backup_dir=bk),
                        lambda: BD.luu_cap_nhat(p, '81_5', 81, 5, {'Ghi chú': 'tab B'}, backup_dir=bk))
        co = {k: v['Ghi chú'] for k, v in BD.nap_cap_nhat(p).items()}
        assert not loi and co == {'81_1': 'tab A', '81_5': 'tab B'}, f'CAP_NHAT_THUA sau hai lượt: {co}; tab bị traceback: {loi}'

    def test_control_kho_upsert_theo_dong_hai_may_khong_mat_cung_thua_bao_xung_dot(self, kg):
        """CONTROL T1-301 (xanh): chế độ kho luu_cap_nhat_kho ghi theo DÒNG bằng bang.upsert_theo_khoa với ky_vong = bản ghi lúc nạp: hai
        máy cùng phiên lưu hai thửa khác nhau từ cùng một bản nạp cũ → cả hai còn; lưu CÙNG thửa với bản nạp cũ → ô người kia vừa ghi
        không bị đè, báo xung_dot."""
        (k1, b1), (k2, b2) = kg.mo(viec='ban_do'), kg.mo(viec='ban_do')
        _, kq1 = BD.luu_cap_nhat_kho(k1, b1, DB, '81_1', 81, 1, {'Chủ sử dụng xác minh': 'Chủ Giả A', 'Xác minh chủ': 'Đã xác minh'}, {})
        _, kq2 = BD.luu_cap_nhat_kho(k2, b2, DB, '81_2', 81, 2, {'Ghi chú': 'ghi chú B'}, {})
        assert not kq1.xung_dot and not kq2.xung_dot
        t = k1.thong_tin(BD.cap_nhat_tren_kho(DB))
        con = BD.nap_cap_nhat_kho(b1, t.id)
        assert set(con) == {'81_1', '81_2'} and con['81_1']['Chủ sử dụng xác minh'] == 'Chủ Giả A' and con['81_2']['Ghi chú'] == 'ghi chú B'
        _, kq3 = BD.luu_cap_nhat_kho(k2, b2, DB, '81_1', 81, 1, {'Chủ sử dụng xác minh': 'Chủ Giả B', 'Số điện thoại': '0900000000'}, {})
        assert 'Chủ sử dụng xác minh' in {x['cot'] for x in kq3.xung_dot}
        con = BD.nap_cap_nhat_kho(b1, t.id)
        assert con['81_1']['Chủ sử dụng xác minh'] == 'Chủ Giả A' and con['81_1']['Số điện thoại'] == '0900000000'


    # ---------------------------------------------------------------- T1-310: bộ bản đồ tên trùng thư mục hệ thống
    def test_bo_ban_do_ten_sao_luu_nhan_chinh_thu_muc_sao_luu_cap_nhat(self, dia_ban_tam):
        """T1-310: ma_bo_tu_ten('Sao Lưu') = 'sao_luu' và thu_muc_bo_ban_do ghép thẳng mã vào ban_do/<mã> → thư mục TỜ của bộ trùng
        config.BAN_DO_BACKUP (ban_do/sao_luu/); tương tự 'Raw' trùng raw/. ĐÚNG: mã bộ không bao giờ là thư mục hệ thống (tên vẫn tạo
        được, mã nhận hậu tố)."""
        cfg = dia_ban_tam
        for ten in ('Sao Lưu', 'Raw'):
            try:
                ma, _ = BD.tao_bo(ten)
            except ValueError:
                continue
            assert BD._tm(ma)['JSON'] != cfg.BAN_DO_BACKUP and BD._tm(ma)['JSON'] != cfg.BAN_DO_DIR / 'raw', \
                f'bộ "{ten}" → mã {ma!r}, thư mục tờ {BD._tm(ma)["JSON"]} là thư mục hệ thống'
        assert BD.ma_bo_tu_ten('Sao lưu') == 'sao_luu_2' and BD.ma_bo_tu_ten('RAW') == 'raw_2'

    def test_xoa_bo_ten_sao_luu_xoa_het_sao_luu_cap_nhat_thua(self, dia_ban_tam):
        """T1-310 (hệ quả): xoa_bo rmtree thư mục tờ của bộ = ban_do/sao_luu/ → mọi bản sao lưu CAP_NHAT_THUA bị xóa bằng nút xóa bộ.
        ĐÚNG mong đợi: sao lưu còn nguyên sau khi xóa bộ.
        Khác bản của hunter: không skip khi đã sửa — bộ 'Sao Lưu' tạo được với mã khác thư mục sao lưu, xóa bộ đó không đụng sao lưu."""
        cfg = dia_ban_tam
        p = cfg.BAN_DO_CAP_NHAT
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'lần 1'})                  # chưa có file → chưa sao lưu
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'lần 2'})                  # sao lưu vào ban_do/sao_luu/
        sao_luu = sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx'))
        assert sao_luu
        ma, _ = BD.tao_bo('Sao Lưu')
        BD.xoa_bo(ma)
        assert sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx')) == sao_luu, 'xóa bộ "Sao Lưu" xóa luôn thư mục sao lưu CAP_NHAT_THUA'

    def test_t1_310_bo_cu_trung_thu_muc_he_thong_khong_xoa(self, dia_ban_tam):
        """T1-310 (bổ sung): bộ ghi trong bo_ban_do.json từ trước khi chặn tên (mã 'sao_luu') → xoa_bo từ chối, sao lưu còn nguyên."""
        cfg = dia_ban_tam
        BD.luu_cap_nhat(cfg.BAN_DO_CAP_NHAT, '81_1', 81, 1, {'Ghi chú': 'lần 1'})
        BD.luu_cap_nhat(cfg.BAN_DO_CAP_NHAT, '81_1', 81, 1, {'Ghi chú': 'lần 2'})
        sao_luu = sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx'))
        cfg.ghi_bo_ban_do({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau quy hoạch', 'mau': '#000000'},
                                                             'sao_luu': {'ten': 'Sao lưu', 'mau': '#111111'}}})
        with pytest.raises(ValueError, match='thư mục hệ thống'):
            BD.xoa_bo('sao_luu')
        assert sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx')) == sao_luu and sao_luu


# ======================================================================== từ test_rs_c5b_tu_luu_ban_do.py
DOC_SHEETS = {'sheets_lay', 'sheets_doc'}


class Dem:
    def __init__(self):
        self.nk, self._sau = [], threading.local()

    def moc(self):
        return len(self.nk)

    def tu(self, moc):
        ds = self.nk[moc:]
        drive = [t for l, t, _ in ds if l == 'drive']
        sh = [t for l, t, _ in ds if l == 'sheets']
        return SimpleNamespace(drive=len(drive), sh_doc=sum(t in DOC_SHEETS for t in sh), sh_ghi=sum(t not in DOC_SHEETS for t in sh),
                               chi_tiet=Counter(f'{l}.{t}' for l, t, _ in ds))


GT0 = {'Chủ sử dụng xác minh': '', 'Xác minh chủ': '', 'Tình trạng cấp GCN': '', 'Số điện thoại': '0900000000', 'Ghi chú': 'a'}


# Thẻ thửa chỉ còn ô Chủ sử dụng xác minh + Ghi chú (04/11/2026); Số điện thoại có sẵn trong GT0 phải còn nguyên sau các lần lưu
DOI = [('Chủ sử dụng xác minh', 'NGUYEN VAN GIA'), ('Ghi chú', 'b'), ('Ghi chú', 'c')]


class _Resp429:
    status_code = 429
    headers = {}
    text = '{"error": {"code": 429, "message": "Quota exceeded for quota metric \'Read requests\'", "status": "RESOURCE_EXHAUSTED"}}'

    def json(self):
        return json.loads(self.text)


class TestC5bTuLuuBanDo:
    """Rà soát C5b (T7-201, chép từ hunter T7b): trang Bản đồ chế độ kho tự lưu mỗi lần đổi MỘT ô (người dùng chốt 24/10/2026, giữ nguyên).
    Đếm lời gọi Drive / Sheets ở lớp DriveGia / SheetsGia (mỗi phương thức công khai = một yêu cầu HTTP của DriveRest / SheetsRest thật,
    chỉ tính lời gọi ngoài cùng). Hạn mức Sheets: 60 đọc/phút/người, 300/phút cả dự án (một OAuth client chung)."""

    kg = staticmethod(test_giao_dien_kho.kg)

    @pytest.fixture
    def dem(self, monkeypatch):
        d = Dem()
        for lop, loai in ((DriveGia, 'drive'), (SheetsGia, 'sheets')):
            for ten, ham in list(vars(lop).items()):
                if ten.startswith('_') or not inspect.isfunction(ham):
                    continue

                def boc(self, *a, _h=ham, _t=ten, _l=loai, **kw):
                    sau = getattr(d._sau, 'n', 0)
                    if sau == 0:
                        d.nk.append((_l, _t, threading.current_thread().name))
                    d._sau.n = sau + 1
                    try:
                        return _h(self, *a, **kw)
                    finally:
                        d._sau.n = sau
                monkeypatch.setattr(lop, ten, functools.wraps(ham)(boc))
        return d

    # ---------------------------------------------------------------- lớp bảng (ngoài phạm vi C5b): ≤ 1 đọc + 1 ghi mỗi lần lưu
    def test_t7_do_ban_do_tu_luu(self, kg, dem):
        """Đo (không khẳng định): BD.luu_cap_nhat_kho mỗi lần đổi một ô — thửa mới, rồi đổi lần lượt 4 ô của thửa đó. Sau bản sửa trang
        không còn lượt đọc lại cả bảng, nên chỉ còn chi phí của một lần upsert."""
        k, b = kg.k, kg.b
        bang, goc = [], {}
        gt = {**GT0, 'Ghi chú': ''}
        for i, (c, v) in enumerate([('Ghi chú', 'a'), *DOI]):
            gt = {**gt, c: v}
            m = dem.moc()
            goc, _ = BD.luu_cap_nhat_kho(k, b, DB, '1_1', 1, 1, gt, goc)
            r = dem.tu(m)
            bang.append((f'ban_do_luu_o_{i}_{c}', r.drive, r.sh_doc, r.sh_ghi, dict(r.chi_tiet)))
        print('\nlượt | Drive | Sheets đọc | Sheets ghi | chi tiết')
        for x in bang:
            print(' | '.join(str(y) for y in x))

    def test_t7_201b_ban_do_tu_luu_moi_o_giu_2_doc_2_ghi_co_kiem_lai(self, kg, dem, monkeypatch):
        """T7-201 (người dùng chốt 29/10/2026 "giữ an toàn 2+2, không gộp"): mỗi lần đổi một ô = luu_cap_nhat_kho (upsert) đúng 2 đọc + 2
        ghi Sheets — đọc bảng, ghi ô (values.batchUpdate), đọc lại cột khóa (_kiem_lai: dòng bị dời vì người khác chèn / xóa / sắp xếp thì
        ghi lại đúng dòng, trả giá trị cũ cho ô ghi nhầm), ghi _NHAT_KY (values.append). Phương án gộp ghi ô + _NHAT_KY một batchUpdate và
        bỏ _kiem_lai (bản xfail trước: ≤ 1 đọc + 1 ghi mỗi ô) KHÔNG được chọn — test giữ đúng chi phí hiện tại, đổi là phải hỏi lại."""
        from kho import bang as B
        k, b = kg.k, kg.b
        kiem, goc_kiem = [], B.Bang._kiem_lai
        monkeypatch.setattr(B.Bang, '_kiem_lai', lambda self, *a, **kw: kiem.append(1) or goc_kiem(self, *a, **kw))
        gt = dict(GT0)
        goc, _ = BD.luu_cap_nhat_kho(k, b, DB, '1_1', 1, 1, gt, {})                # thửa đã có dòng trong bảng cập nhật
        for c, v in DOI:
            gt = {**gt, c: v}
            m, n = dem.moc(), len(kiem)
            goc, _ = BD.luu_cap_nhat_kho(k, b, DB, '1_1', 1, 1, gt, goc)           # tự lưu khi rời ô (trang giữ bản vừa lưu)
            r = dem.tu(m)
            assert (r.sh_doc, r.sh_ghi) == (2, 2), f'ô {c}: {r.sh_doc} đọc + {r.sh_ghi} ghi Sheets: {dict(r.chi_tiet)}'
            assert (r.chi_tiet['sheets.sheets_doc'], r.chi_tiet['sheets.sheets_ghi_nhieu'], r.chi_tiet['sheets.sheets_noi_dong']) == (2, 1, 1), \
                dict(r.chi_tiet)
            assert len(kiem) - n == 1, f'ô {c}: không đọc lại cột khóa sau khi ghi (_kiem_lai)'
        tren_kho = BD.nap_cap_nhat_kho(b, k.thong_tin(BD.cap_nhat_tren_kho(DB)).id)['1_1']
        assert (tren_kho['Số điện thoại'], tren_kho['Chủ sử dụng xác minh'], tren_kho['Ghi chú']) == ('0900000000', 'NGUYEN VAN GIA', 'c')

    def test_t7_201c_het_lan_thu_vi_429_bao_vuot_han_muc(self):
        """T7-201: Google trả 429 hết 8 lần thử → câu nêu Google Sheets (theo URL) quá hạn mức 429, chờ khoảng một phút rồi sửa lại ô —
        trước đây 'Drive không phản hồi sau 8 lần thử (…)' cả khi là Sheets."""
        from kho.drive_rest import DriveRest
        from kho.loi import KhoMatKetNoi

        class Phien:
            def request(self, *a, **kw):
                return _Resp429()
        with pytest.raises(KhoMatKetNoi) as e:
            DriveRest(Phien(), ngu=lambda s: None)._goi('GET', 'https://sheets.googleapis.com/v4/spreadsheets/x/values:batchGet')
        cau = str(e.value)
        assert 'hạn mức' in cau, cau
        assert cau.startswith('Google Sheets quá hạn mức (429') and 'chờ khoảng một phút rồi sửa lại ô' in cau and 'không phản hồi' not in cau, cau

    def test_control_t7_201c_het_lan_thu_vi_5xx_van_la_khong_phan_hoi(self):
        """CONTROL: hết lần thử vì 503 (máy chủ quá tải, không phải hạn mức) → vẫn 'Drive không phản hồi sau 8 lần thử'; 429 của Drive
        (URL googleapis.com/drive) nêu Google Drive."""
        from kho.drive_rest import DriveRest
        from kho.loi import KhoMatKetNoi

        class Resp503(_Resp429):
            status_code = 503
            text = '{"error": {"code": 503, "message": "Backend Error", "status": "UNAVAILABLE"}}'

        class Phien:
            def __init__(self, resp):
                self.resp = resp

            def request(self, *a, **kw):
                return self.resp
        with pytest.raises(KhoMatKetNoi, match='^Drive không phản hồi sau 8 lần thử'):
            DriveRest(Phien(Resp503()), ngu=lambda s: None)._goi('GET', 'https://sheets.googleapis.com/v4/spreadsheets/x/values:batchGet')
        with pytest.raises(KhoMatKetNoi, match=r'^Google Drive quá hạn mức \(429'):
            DriveRest(Phien(_Resp429()), ngu=lambda s: None)._goi('GET', 'https://www.googleapis.com/drive/v3/files')


# ======================================================================== từ test_rs_c4_rv.py (phần B: test_rv3_…)
# ---------------------------------------------------------------- RV-3: trang Bản đồ theo quy ước nhãn nút chung
class TestC4Rv:
    """Rà soát C4 — RV-3: tài liệu và câu báo gọi nút dừng đọc bản đồ là ⏹ Dừng (không còn 'Hủy'). Chỉ dữ liệu giả."""

    @pytest.mark.ma_nguon
    def test_rv3_tai_lieu_va_cau_bao_goi_nut_dung_ban_do(self):
        """Tài liệu và câu báo gọi đúng nhãn mới: không còn 'bấm Hủy ở trang Bản đồ' / 'nút **Hủy**' (dừng đọc); docs/bao-tri.md bỏ câu
        ngoại lệ 'Trang Bản đồ … chưa đổi'. 13/11/2026: nút ⏹ Dừng của lần đọc ở trang Quản trị, mục Bộ bản đồ — tài liệu chỉ đúng chỗ đó."""
        from ban_do import doc_dgn
        import inspect
        hd = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
        app = huong_dan.noi_dung('t/p')
        gd = (ROOT / 'docs' / 'giao-dien.md').read_text(encoding='utf-8')
        bt = (ROOT / 'docs' / 'bao-tri.md').read_text(encoding='utf-8')
        for ten, s in (('HUONG_DAN', hd), ('huong_dan.py', app), ('doc_dgn.py', inspect.getsource(doc_dgn.PhienMicroStation))):
            assert 'Hủy ở trang Bản đồ' not in s and 'nút **Hủy**' not in s and '**Hủy** dừng đọc' not in s, ten
        assert 'bấm **⏹ Dừng** ở trang Quản trị, mục Bộ bản đồ' in hd and 'bấm **⏹ Dừng** ở trang Quản trị, mục Bộ bản đồ' in app
        assert 'bấm **⏹ Dừng** ở trang Bản đồ' not in hd + app
        assert 'Trang Bản đồ còn nút **Hủy**' not in bt and 'chưa đổi.' not in bt.split('Nhãn nút một họ')[1].split('\n')[0]
        assert 'nút Hủy (tắt MicroStation' not in gd and '**Hủy** tắt riêng script' not in gd
