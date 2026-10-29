"""Rà soát C1b — bảng cập nhật thửa từ bản đồ CAP_NHAT_THUA.xlsx (chế độ máy): luu_cap_nhat đọc-sửa-ghi cả file không khóa, tên .tmp
cố định (T1-301, T4-104, T1-302); bộ bản đồ tên "Sao lưu" / "Raw" nhận chính thư mục hệ thống ban_do/sao_luu/ (T1-310). Chép từ bộ
test tái lập của đợt rà soát (test_rs_t1_cap_nhat_thua.py, test_rs_t4a_tmp_chung.py), giữ ID trong tên hàm; chỗ khác bản của hunter
ghi ở docstring; test control xanh trước và sau khi sửa. Dữ liệu toàn bịa."""

import os
import sys
import threading
from pathlib import Path

import openpyxl
import pytest

from conftest import ROOT
from test_bang_kho_loai_b import DB, kg  # noqa: F401  (fixture Drive + Sheets giả, kho.mo_kho_bang → An)

sys.path.insert(0, str(ROOT / 'ui'))
import config  # noqa: E402
from core import ban_do as BD  # noqa: E402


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


# ---------------------------------------------------------------- T1-301 / T4-104 / T1-302: luu_cap_nhat chế độ máy
def test_hai_tab_luu_hai_thua_khac_nhau_cung_luc_mat_mot_ban_ghi(tmp_path, monkeypatch):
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


def test_hai_tab_cung_ten_tmp_mot_tab_FileNotFoundError(tmp_path, monkeypatch):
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


def test_T4_104_ban_do_cap_nhat_thua_hai_tab_mat_thua_va_FileNotFoundError(tmp_path, monkeypatch):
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


def test_control_kho_upsert_theo_dong_hai_may_khong_mat_cung_thua_bao_xung_dot(kg):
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


def test_t1_302_trang_ban_do_bat_loi_ghi_khac(dia_ban_tam, monkeypatch):
    """T1-302 / T4-104: trang Bản đồ chỉ bắt PermissionError / KhoLoi → FileNotFoundError (hay lỗi ghi khác) khi tự lưu thửa là
    traceback. ĐÚNG: báo lỗi trên thẻ, giá trị vẫn còn trong ô."""
    import json
    import pandas as pd
    from streamlit.testing.v1 import AppTest
    from test_ui_pages import _thua, _to_json
    tm = dia_ban_tam.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])), encoding='utf-8')
    td = dia_ban_tam.thu_muc_dot('dot1')
    td['PHAN_LOAI'].mkdir(parents=True)
    cot = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
           'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']
    with pd.ExcelWriter(td['PHAN_LOAI'] / dia_ban_tam.PHAN_LOAI_FILE) as w:
        pd.DataFrame([[''] * len(cot), cot, [1, '81_2', None, None, 81, 2, None, '', 80.0, 'LUC', '']]).to_excel(
            w, sheet_name='NN - Chưa có chủ', index=False, header=False)

    def nem(*a, **k):
        raise FileNotFoundError(2, 'không thấy file tạm')
    monkeypatch.setattr(BD, 'luu_cap_nhat', nem)
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
    at.session_state['to_truoc'] = '81'
    at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_2'}
    at.run()
    assert not at.exception, at.exception
    next(t for t in at.text_input if t.label == 'Chủ sử dụng xác minh').set_value('Chủ Giả').run()
    assert not at.exception, at.exception
    assert any('Không ghi được bảng cập nhật' in e.value for e in at.error), [e.value for e in at.error]
    assert next(t for t in at.text_input if t.label == 'Chủ sử dụng xác minh').value == 'Chủ Giả'


# ---------------------------------------------------------------- T1-310: bộ bản đồ tên trùng thư mục hệ thống
def test_bo_ban_do_ten_sao_luu_nhan_chinh_thu_muc_sao_luu_cap_nhat(dia_ban_tam):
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


def test_xoa_bo_ten_sao_luu_xoa_het_sao_luu_cap_nhat_thua(dia_ban_tam):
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


def test_t1_310_bo_cu_trung_thu_muc_he_thong_khong_xoa(dia_ban_tam):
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
