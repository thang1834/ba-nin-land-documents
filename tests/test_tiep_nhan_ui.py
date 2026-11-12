"""Trang Tiếp nhận hồ sơ, phần thuần (ui/core/tiep_nhan.py + scripts/may_chu/kho_tam.py) với vùng chờ giả: cột Theo ngày, tìm theo mã
mọi ngày, dấu / câu trạng thái, tổng kết; khóa chung của KhoTam theo thư mục. Trang (AppTest) bỏ cùng giao diện Streamlit —
tests/api/test_api_tiep_nhan.py kiểm ở tầng API.

Module core/may_chu lấy bằng importlib trong fixture (không import ở đầu file): test chạy sau trang khác có thể đã bị core.nap_lai gỡ
module cục bộ khỏi sys.modules — bản import ở đầu file sẽ trỏ config cũ, khác config của dia_ban_tam."""

import importlib
import io
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))


def _jpeg():
    ra = io.BytesIO()
    Image.new('RGB', (800, 600), 'white').save(ra, 'JPEG')
    return ra.getvalue()


@pytest.fixture
def m(dia_ban_tam):
    """Module hiện hành + vùng chờ của địa bàn tạm (chỉ đọc / ghi file, không gọi máy chủ tiếp nhận)."""
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức'])
    TN = importlib.import_module('core.tiep_nhan')
    KT = importlib.import_module('may_chu.kho_tam')
    ANH = importlib.import_module('may_chu.anh')
    return SimpleNamespace(cfg=cfg, TN=TN, KT=KT, ANH=ANH, kho=KT.KhoTam(cfg.TIEP_NHAN_DIR))


def _ho_so(m, ma, can_kiem, hoan_tat=True, luc=None, gcn=1, gt=0):
    hs = m.kho.tao_ho_so('An Đức', {'id': 'tb1', 'ten': 'Máy A'}, 't/p', luc=luc)
    jpeg, w, h = m.ANH.chuan_hoa_anh(_jpeg())
    for loai, so in (('GCN', gcn), ('GT', gt)):
        for i in range(so):
            m.kho.them_trang(hs['id'], loai, jpeg, w, h, f'op-{hs["id"]}-{loai}-{i}')
    if gcn:                                                             # máy chủ chỉ đọc mã sau khi có trang GCN đầu
        m.kho.ghi_goi_y(hs['id'], ma, can_kiem, [ma] if ma else [])
    return m.kho.hoan_tat(hs['id']) if hoan_tat else m.kho.doc(hs['id'])


def test_kho_tam_cung_thu_muc_chung_khoa(m):
    """Lỗi 10/11/2026: mỗi KhoTam tạo khóa riêng — hai luồng ghi thẳng cùng ho_so.json không chặn nhau. Cùng thư mục → chung khóa."""
    d = m.cfg.TIEP_NHAN_DIR
    a, b = m.KT.KhoTam(d), m.KT.KhoTam(d)
    assert a is not b and a._khoa is b._khoa and a._khoa is m.kho._khoa
    assert m.KT.KhoTam(d.parent / 'khac')._khoa is not a._khoa


def test_cot_theo_ngay_va_tim_theo_ma_moi_ngay(m):
    """Cột Theo ngày: mỗi ngày một hàng + số hồ sơ; ô Tìm theo mã lọc trên mọi ngày (GET /api/tiep-nhan/tim)."""
    from datetime import datetime, timedelta
    hom_qua = datetime.now() - timedelta(days=1)
    cu = _ho_so(m, 'BR 730289', False, luc=hom_qua)
    _ho_so(m, 'AA 00305474', False)
    assert m.TN.nhan_ngay(hom_qua.date()) == f'{hom_qua:%d.%m.%y}'
    assert m.TN.dem_theo_ngay() == [(date.today().isoformat(), 1), (hom_qua.date().isoformat(), 1)]
    assert [(n, h['id']) for n, h in m.TN.tim_ho_so('br73')] == [(hom_qua.date().isoformat(), cu['id'])] and m.TN.tim_ho_so('  ') == []


def test_dau_va_cau_trang_thai_tong_ket(m):
    """dau_hieu / cau_trang_thai / tong_ket của phần thuần (khung chi tiết và thanh đáy danh sách)."""
    TN = m.TN
    hs = _ho_so(m, 'AA 00305474', True, gcn=2, gt=1)
    dang = _ho_so(m, None, False, hoan_tat=False, gcn=0, gt=1)                  # điện thoại chụp GT trước: chờ GCN
    assert TN.dau_hieu(m.kho.doc(hs['id'])) == 'cho_xac_nhan' and TN.dau_hieu(m.kho.doc(dang['id'])) == 'cho_gcn'
    assert TN.cau_trang_thai(m.kho.doc(dang['id'])) == 'Chờ GCN. Mã hồ sơ sẽ đọc từ trang bìa GCN.'
    assert TN.tong_ket(TN.ho_so_ngay(date.today())) == {'ho_so': 2, 'trang': 4, 'can_kiem': 1, 'dang_chup': 1, 'da_chuyen': 0, 'cho_chuyen': 1}
    da = {'trang_thai': m.KT.DA_CHUYEN, 'chuyen': {'dich': 'dau_vao/ho_so_quet/An Đức/AA 00305474', 'luc': '2026-11-09T08:05:00'}}
    assert TN.dau_hieu(da) == 'da_chuyen'
    assert TN.cau_trang_thai(da) == 'Đã chuyển vào dau_vao/ho_so_quet/An Đức/AA 00305474 lúc 08:05.'
