"""Rà soát C6 — data/cau_hinh.json đọc-sửa-ghi không khóa (T3-308, T4-101; chép từ hunter T3c / T4a). Hai tab trình duyệt = hai luồng
trong CÙNG tiến trình máy chủ Streamlit → hai luồng gọi thẳng config.luu_tdp / luu_dia_ban / luu_ten_dia_ban; lịch chạy ép bằng
threading.Barrier. Mọi file trong tmp_path.

Khác bản hunter: Barrier của hunter chờ VÔ ĐIỀU KIỆN cả hai luồng cùng đọc (T3-308) / cùng tới chỗ ghi (T4-101) — có khóa thì luồng
thứ hai không vào được, luồng đầu chờ tới hết giờ rồi lỗi BrokenBarrierError. Ở đây rào chỉ chờ tối đa 2 s: không khóa → hai luồng xen
nhau như hunter ép (mất cập nhật); có khóa → luồng đầu đi tiếp sau 2 s, luồng sau đọc bản mới. Hook ghi của T4-101 bắt cả file tạm
cau_hinh.json.<pid>_<luồng>.tmp (C5 đã đổi sang ghi file tạm rồi os.replace — hook theo tên cũ không còn ép được gì)."""

import json
import pathlib
import threading

import pytest

import config


def _cho(rao):
    try:
        rao.wait()
    except threading.BrokenBarrierError:
        pass


def _chay_song_song(*viec):
    """Chạy các hàm trên các luồng riêng, trả {thứ tự: ngoại lệ} của luồng bị lỗi."""
    loi = {}

    def boc(i, f):
        def _():
            try:
                f()
            except BaseException as e:      # noqa: BLE001 — ghi lại mọi lỗi của luồng
                loi[i] = e
        return _

    ts = [threading.Thread(target=boc(i, f), daemon=True) for i, f in enumerate(viec)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in ts), 'luồng treo'
    return loi


# ---------------------------------------------------------------- T3-308: hai tab cùng lưu TDP và địa bàn
def test_T3_308_hai_tab_cung_luu_tdp_va_dia_ban_mat_mot_cap_nhat(tmp_path, monkeypatch):
    """T3-308 (config.luu_tdp, luu_dia_ban): đọc cả file → sửa một khóa → ghi đè cả file, không khóa giữa các luồng (hai tab Streamlit
    cùng server). Cả hai đọc bản cũ rồi lần lượt ghi. ĐÚNG mong đợi: cau_hinh.json giữ cả 'dia_ban' mới lẫn 'tdp' mới (và 'kho')."""
    root = tmp_path / 'may'
    f = root / 'data' / config.CAU_HINH_FILE_NAME
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({'kho': 'drive', 'dia_ban': 't/p'}), encoding='utf-8')
    rao = threading.Barrier(2, timeout=2)
    goc = pathlib.Path.read_text

    def read_text_xen(self, *a, **kw):
        s = goc(self, *a, **kw)
        if self.name == config.CAU_HINH_FILE_NAME:
            _cho(rao)                                            # cả hai tab đã đọc bản cũ, chưa ai ghi (nếu không có khóa)
        return s
    monkeypatch.setattr(pathlib.Path, 'read_text', read_text_xen)
    loi = _chay_song_song(lambda: config.luu_tdp('t/p', 'Bích Động', root=root), lambda: config.luu_dia_ban('t/q', root=root))
    monkeypatch.setattr(pathlib.Path, 'read_text', goc)
    assert not loi, loi
    van = f.read_text(encoding='utf-8')
    try:
        d = json.loads(van)
    except ValueError:
        d = {'JSON hỏng': van}
    assert (d.get('dia_ban'), (d.get('tdp') or {}).get('t/p'), d.get('kho')) == ('t/q', 'Bích Động', 'drive'), d


def test_control_luu_tuan_tu_giu_khoa_khac(tmp_path):
    """CONTROL (như test_config_dia_ban::test_chon_dat_liet_ke_dia_ban): lưu lần lượt thì mỗi hàm giữ các khóa khác."""
    root = tmp_path
    config.luu_dia_ban('t/p', root=root)
    config.luu_tdp('t/p', 'Bích Động', root=root)
    config.luu_ten_dia_ban('u/q', 'U', 'Q', root=root)
    d = json.loads((root / 'data' / config.CAU_HINH_FILE_NAME).read_text(encoding='utf-8'))
    assert d == {'dia_ban': 't/p', 'tdp': {'t/p': 'Bích Động'}, 'ten_dia_ban': {'u/q': ['U', 'Q']}}


# ---------------------------------------------------------------- T4-101: mọi cặp hàm ghi cau_hinh.json
def _cong_ghi_sau_khi_ca_hai_da_doc(monkeypatch, ten_file):
    """Hook lịch chạy: Path.write_text lên <ten_file> (hoặc file tạm <ten_file>.*.tmp) chỉ ghi khi cả hai luồng đã đọc-sửa xong và tới
    chỗ ghi (chờ tối đa 2 s); hai lượt ghi sau đó tuần tự."""
    rao, tuan_tu = threading.Barrier(2, timeout=2), threading.Lock()
    goc = pathlib.Path.write_text

    def ghi(self, data, *a, **k):
        if self.name == ten_file or (self.name.startswith(ten_file + '.') and self.name.endswith('.tmp')):
            _cho(rao)
            with tuan_tu:
                return goc(self, data, *a, **k)
        return goc(self, data, *a, **k)

    monkeypatch.setattr(pathlib.Path, 'write_text', ghi)


@pytest.mark.parametrize('ten, viec_a, viec_b, kiem', [
    ('tab A đổi Tổ dân phố (luu_tdp) · tab B tạo địa bàn có dấu (tao_dia_ban → luu_ten_dia_ban)',
     lambda r: config.luu_tdp('t/p', 'Bích Động', r),
     lambda r: config.luu_ten_dia_ban('u/q', 'U', 'Q', r),
     lambda d: d.get('tdp', {}).get('t/p') == 'Bích Động' and d.get('ten_dia_ban', {}).get('u/q') == ['U', 'Q']),
    ('tab A đổi Tổ dân phố (luu_tdp) · tab B chọn địa bàn khác (dat_dia_ban luu=True → luu_dia_ban)',
     lambda r: config.luu_tdp('t/p', 'Bích Động', r),
     lambda r: config.luu_dia_ban('u/q', r),
     lambda d: d.get('tdp', {}).get('t/p') == 'Bích Động' and d.get('dia_ban') == 'u/q'),
    ('tab A tạo địa bàn có dấu (luu_ten_dia_ban) · tab B chọn địa bàn khác (luu_dia_ban)',
     lambda r: config.luu_ten_dia_ban('u/q', 'U', 'Q', r),
     lambda r: config.luu_dia_ban('u/q', r),
     lambda d: d.get('ten_dia_ban', {}).get('u/q') == ['U', 'Q'] and d.get('dia_ban') == 'u/q'),
])
def test_T4_101_hai_tab_ghi_cau_hinh_mat_cap_nhat_cua_nhau(tmp_path, monkeypatch, ten, viec_a, viec_b, kiem):
    """T4-101 (config.luu_tdp, luu_dia_ban, luu_ten_dia_ban): hai tab (hai luồng) cùng đọc bản gốc rồi lần lượt ghi → bản ghi sau xóa
    khóa bản ghi trước vừa thêm. MONG ĐỢI: sau hai lượt ghi, file có ĐỦ cả hai cập nhật."""
    root = tmp_path
    f = root / 'data' / config.CAU_HINH_FILE_NAME
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({'dia_ban': 't/p'}, ensure_ascii=False), encoding='utf-8')
    _cong_ghi_sau_khi_ca_hai_da_doc(monkeypatch, config.CAU_HINH_FILE_NAME)
    loi = _chay_song_song(lambda: viec_a(root), lambda: viec_b(root))
    assert not loi, f'luồng lỗi: {loi}'
    d = json.loads(f.read_text(encoding='utf-8'))
    assert kiem(d), f'{ten}: cau_hinh.json sau hai lượt ghi chỉ còn {d} — một cập nhật bị mất'
