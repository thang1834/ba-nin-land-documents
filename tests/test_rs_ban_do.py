"""Rà soát — trang Bản đồ (phần lõi còn lại sau khi bỏ giao diện Streamlit, 11/11/2026): tài liệu gọi đúng nhãn nút, xóa .dgn
(dời sang _cu_), bộ bản đồ trùng tên thư mục hệ thống.

Gộp ngày 02/11/2026 từ 8 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên test, docstring và mốc ngày của
file đó. Các test AppTest / JS (streamlit-folium) của trang Streamlit đã bỏ cùng giao diện cũ (phần còn giá trị đã có test API ở
tests/api/test_api_ban_do.py, Vitest ở ui/web/tests/ban-do.test.ts)."""

import sys

import pytest

from conftest import ROOT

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
        """T10-104: 'Xóa hẳn bộ' gọi BD.delete_set → rmtree cả thư mục .dgn của bộ. ĐÚNG (chốt): thư mục .dgn của bộ dời nguyên sang
        dau_vao/ban_do/_cu_<giờ>/<bộ>/, tờ đã đọc bỏ, bộ biến mất khỏi danh sách."""
        cfg = dia_ban_tam
        BD.create_set('Sau quy hoạch')
        ma, _ = BD.create_set('Thử nghiệm')
        tm = cfg.thu_muc_bo_ban_do(ma)
        (tm['DGN'] / 'DC81.dgn').write_bytes(b'gia')
        cfg_moi = BD.delete_set(ma)
        assert ma not in cfg_moi['bo'] and not tm['DGN'].exists() and not tm['JSON'].exists()
        cu = sorted(cfg.INPUT_BAN_DO.glob(f'_cu_*/{ma}/DC81.dgn'))
        assert len(cu) == 1 and cu[0].read_bytes() == b'gia', 'thư mục .dgn của bộ bị xóa vĩnh viễn'
        assert ma not in cfg.doc_bo_ban_do()['bo']                       # thư mục _cu_ không thành bộ mới khi quét
        tl = _tra_loi('Chương trình có xóa hay ghi đè dữ liệu không?')               # câu Hỏi đáp "không xóa" giữ nguyên
        assert tl.startswith('Không xóa. File trong `dau_vao/` không bị sửa (trừ *Tự xếp hồ sơ* và ghép ảnh'), tl[:90]


# ======================================================================== từ test_rs_c1b_cap_nhat_thua.py
def _sao_luu_gia(cfg):
    """Bản sao lưu trong thư mục hệ thống ban_do/sao_luu/ (nhật ký quy chủ mỗi ngày)."""
    cfg.BAN_DO_BACKUP.mkdir(parents=True, exist_ok=True)
    (cfg.BAN_DO_BACKUP / 'nhat_ky_quy_chu_20261029.xlsx').write_bytes(b'gia')


class TestC1bCapNhatThua:
    """Rà soát C1b — (bảng cập nhật thửa CAP_NHAT_THUA.xlsx gỡ 22/11/2026 cùng chế độ kho) bộ bản đồ tên "Sao lưu" / "Raw" nhận chính thư mục hệ thống ban_do/sao_luu/ (T1-310). Chép từ bộ
    test tái lập của đợt rà soát (test_rs_t1_cap_nhat_thua.py, test_rs_t4a_tmp_chung.py), giữ ID trong tên hàm; chỗ khác bản của hunter
    ghi ở docstring; test control xanh trước và sau khi sửa. Dữ liệu toàn bịa."""

    # ---------------------------------------------------------------- T1-310: bộ bản đồ tên trùng thư mục hệ thống
    def test_bo_ban_do_ten_sao_luu_nhan_chinh_thu_muc_sao_luu_cap_nhat(self, dia_ban_tam):
        """T1-310: ma_bo_tu_ten('Sao Lưu') = 'sao_luu' và thu_muc_bo_ban_do ghép thẳng mã vào ban_do/<mã> → thư mục TỜ của bộ trùng
        config.BAN_DO_BACKUP (ban_do/sao_luu/); tương tự 'Raw' trùng raw/. ĐÚNG: mã bộ không bao giờ là thư mục hệ thống (tên vẫn tạo
        được, mã nhận hậu tố)."""
        cfg = dia_ban_tam
        for ten in ('Sao Lưu', 'Raw'):
            try:
                ma, _ = BD.create_set(ten)
            except ValueError:
                continue
            assert BD._set_dir(ma)['JSON'] != cfg.BAN_DO_BACKUP and BD._set_dir(ma)['JSON'] != cfg.BAN_DO_DIR / 'raw', \
                f'bộ "{ten}" → mã {ma!r}, thư mục tờ {BD._set_dir(ma)["JSON"]} là thư mục hệ thống'
        assert BD.set_code_from_name('Sao lưu') == 'sao_luu_2' and BD.set_code_from_name('RAW') == 'raw_2'

    def test_xoa_bo_ten_sao_luu_xoa_het_sao_luu_cap_nhat_thua(self, dia_ban_tam):
        """T1-310 (hệ quả): xoa_bo rmtree thư mục tờ của bộ = ban_do/sao_luu/ → mọi bản sao lưu CAP_NHAT_THUA bị xóa bằng nút xóa bộ.
        ĐÚNG mong đợi: sao lưu còn nguyên sau khi xóa bộ.
        Khác bản của hunter: không skip khi đã sửa — bộ 'Sao Lưu' tạo được với mã khác thư mục sao lưu, xóa bộ đó không đụng sao lưu."""
        cfg = dia_ban_tam
        _sao_luu_gia(cfg)
        sao_luu = sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx'))
        assert sao_luu
        ma, _ = BD.create_set('Sao Lưu')
        BD.delete_set(ma)
        assert sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx')) == sao_luu, 'xóa bộ "Sao Lưu" xóa luôn thư mục sao lưu CAP_NHAT_THUA'

    def test_t1_310_bo_cu_trung_thu_muc_he_thong_khong_xoa(self, dia_ban_tam):
        """T1-310 (bổ sung): bộ ghi trong bo_ban_do.json từ trước khi chặn tên (mã 'sao_luu') → xoa_bo từ chối, sao lưu còn nguyên."""
        cfg = dia_ban_tam
        _sao_luu_gia(cfg)
        sao_luu = sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx'))
        cfg.ghi_bo_ban_do({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau quy hoạch', 'mau': '#000000'},
                                                             'sao_luu': {'ten': 'Sao lưu', 'mau': '#111111'}}})
        with pytest.raises(ValueError, match='thư mục hệ thống'):
            BD.delete_set('sao_luu')
        assert sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx')) == sao_luu and sao_luu


# ======================================================================== từ test_rs_c4_rv.py (phần B: test_rv3_…)
# ---------------------------------------------------------------- RV-3: trang Bản đồ theo quy ước nhãn nút chung
class TestC4Rv:
    """Rà soát C4 — RV-3: tài liệu và câu báo gọi nút dừng đọc bản đồ là ⏹ Dừng (không còn 'Hủy'). Chỉ dữ liệu giả."""

    @pytest.mark.ma_nguon
    def test_rv3_tai_lieu_va_cau_bao_goi_nut_dung_ban_do(self):
        """Tài liệu và câu báo gọi đúng nhãn mới: không còn 'bấm Hủy ở trang Bản đồ' / 'nút **Hủy**' (dừng đọc); docs/bao-tri.md bỏ câu
        ngoại lệ 'Trang Bản đồ … chưa đổi'. 13/11/2026: nút ⏹ Dừng của lần đọc ở trang Quản trị, mục Bộ bản đồ — tài liệu chỉ đúng chỗ đó.
        25/11/2026 gỡ 8501: đọc bản đồ chạy ở máy thợ, mục Bộ bản đồ không còn nút ⏹ Dừng — chỉ giữ các câu không được còn."""
        from ban_do import doc_dgn
        import inspect
        hd = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
        app = huong_dan.noi_dung('t/p')
        gd = (ROOT / 'docs' / 'giao-dien.md').read_text(encoding='utf-8')
        bt = (ROOT / 'docs' / 'bao-tri.md').read_text(encoding='utf-8')
        # 29/11/2026 (UX-2): nhãn **Hủy** dùng chung cho nút bỏ ở trang khác (vd Tên tổ dân phố ở Bước 1) — hướng dẫn chỉ cấm câu về
        # nút Hủy dừng đọc bản đồ; mã đọc bản đồ vẫn không được nhắc 'nút **Hủy**'
        for ten, s in (('HUONG_DAN', hd), ('huong_dan.py', app), ('doc_dgn.py', inspect.getsource(doc_dgn.PhienMicroStation))):
            assert 'Hủy ở trang Bản đồ' not in s and '**Hủy** dừng đọc' not in s, ten
            assert ten != 'doc_dgn.py' or 'nút **Hủy**' not in s, ten
        assert 'bấm **⏹ Dừng** ở trang Bản đồ' not in hd + app
        assert 'Trang Bản đồ còn nút **Hủy**' not in bt and 'chưa đổi.' not in bt.split('Nhãn nút một họ')[1].split('\n')[0]
        assert 'nút Hủy (tắt MicroStation' not in gd and '**Hủy** tắt riêng script' not in gd
