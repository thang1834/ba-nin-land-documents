"""Giao diện cho hồ sơ đơn ĐKĐĐ chưa có GCN (05/11/2026), phần lõi: lệnh Bước 4 chế độ "OCR đơn ĐKĐĐ (chưa có GCN)" (argv --loai ddk),
hàng ô form của dòng đơn (không D/E) và nhãn ảnh Đơn ĐKĐĐ / CCCD. Trang (AppTest) bỏ cùng giao diện Streamlit — tests/api/
test_api_luong_ocr.py::test_don_dkdd và test_api_ra_soat_ocr.py::test_dong_don_c_may_chu_tinh kiểm ở tầng API."""

import sys
from datetime import date
from pathlib import Path

import pytest

import config
from ocr import don_dkdd, review


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import commands, image_viewer, ra_soat  # noqa: E402
from test_review_roundtrip import _row  # noqa: E402
from conftest import pdf_gia  # noqa: E402

MA = 'CHUACOGIAY_01234_23_67'
MA_TAM = 'DDK_CHUA_RO_02'
THON = 'An Đức'


def _phien_ddk(cfg, ma_dot='ddk_an_duc'):
    td = cfg.thu_muc_dot(ma_dot)
    for ma in (MA, MA_TAM):
        (td['HO_SO'] / ma).mkdir(parents=True)
        pdf_gia(td['HO_SO'] / ma / f'{ma} - GCN.pdf')
        pdf_gia(td['HO_SO'] / ma / f'{ma} - GT.pdf', pages=2)
    td['TONG_KET'].write_text('{"loai": "DDK"}', encoding='utf-8')
    rows = [_row(f'{MA}#1', MA, C=MA, H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), K='Nam', T='23', U='67', Z='ONT', AA=120.0,
                 AY='Loại 5', _file_gcn=f'{MA} - GCN.pdf', _file_gt=f'{MA} - GT.pdf', _rel=don_dkdd.REL_KHOP, _phan_loai='Đủ C, I, J, T, U',
                 _issues=[]),
            _row(f'{MA_TAM}#1', MA_TAM, C='', H='TRAN B', I='012345678902', J=date(1980, 1, 1), T='', U='', AY='Loại 5',
                 _file_gcn=f'{MA_TAM} - GCN.pdf', _file_gt=f'{MA_TAM} - GT.pdf', _rel=don_dkdd.REL_KHOP, _phan_loai='Thiếu C, T, U',
                 _issues=['Chưa có mã CHUACOGIAY (thiếu mã xã hoặc tờ/thửa): điền T/U, C tự tính khi Lưu'])]
    review.write_review(td['RA_SOAT'], rows, [], {MA: (1, 1), MA_TAM: (1, 1)})
    return td


# ---------------------------------------------------------------- core
def test_hang_form_va_nhan_anh_dong_don(dia_ban_tam):
    cot = [c for cot, _ in ra_soat.hang_form(True) for c in cot]
    assert 'D' not in cot and 'E' not in cot and 'O' not in cot and 'AZ' not in cot
    assert {'C', 'H', 'I', 'J', 'K', 'L', 'T', 'U', 'V', 'W', 'X', 'AY', 'Z'} <= set(cot)
    assert [c for cot, _ in ra_soat.hang_form() for c in cot][:3] == ['C', 'D', 'E']           # dòng GCN giữ bố cục cũ
    td = _phien_ddk(dia_ban_tam)
    r = {'C': MA, '_ma_ho_so': MA, '_file_gcn': f'{MA} - GCN.pdf', '_file_gt': f'{MA} - GT.pdf'}
    trang = image_viewer.danh_sach_trang(td['DOT'], r)
    assert [t['label'] for t in trang] == ['Đơn ĐKĐĐ 1/1', 'CCCD 1/2', 'CCCD 2/2']
    assert image_viewer.nhan_loai({'C': 'DH 1', '_ma_ho_so': 'HS1'}, 'gcn') == 'GCN'
    config.luu_ma_xa('01234')
    assert ra_soat.c_dong_don({'T': '5', 'U': '12'}, {}) == 'CHUACOGIAY_01234_5_12' and ra_soat.c_dong_don({'T': ''}, {'U': '12'}) == ''
    assert ra_soat.c_dong_don({'V': '105'}, {'T': '5', 'U': '12', 'W': '7'}) == 'CHUACOGIAY_01234_105_7'      # V/W thắng T/U (19/11/2026)
    assert ra_soat.c_dong_don({'V': ''}, {'T': '5', 'U': '12', 'W': '7'}) == 'CHUACOGIAY_01234_5_12'


def test_build_argv_buoc4_loai_ddk(dia_ban_tam, monkeypatch):
    config.luu_thon([THON])
    with pytest.raises(ValueError, match='mã xã'):
        commands.build_argv(4, {'don_vi': THON, 'loai': 'ddk', 'engine': 'llm'})
    config.luu_ma_xa('01234')
    _, a, warn = commands.build_argv(4, {'don_vi': THON, 'loai': 'ddk', 'engine': 'llm', 'ghi_de': True})
    assert '--loai' in a and a[a.index('--loai') + 1] == 'ddk' and '--don-vi' in a and '--ghi-de' in a
    assert warn and 'ddk_an_duc' in warn[0]
    _, a, _ = commands.build_argv(4, {'don_vi': THON, 'engine': 'llm'})
    assert '--loai' not in a
    monkeypatch.setattr(commands, '_che_do_kho', lambda: 'drive')
    with pytest.raises(ValueError, match='kho Drive'):
        commands.build_argv(4, {'don_vi': THON, 'loai': 'ddk', 'engine': 'llm'})


# ---------------------------------------------------------------- trang Chạy bước OCR


# ---------------------------------------------------------------- trang Rà soát OCR
