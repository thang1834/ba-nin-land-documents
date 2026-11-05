"""Giao diện cho hồ sơ đơn ĐKĐĐ chưa có GCN (05/11/2026): trang Chạy bước OCR chế độ "OCR đơn ĐKĐĐ (chưa có GCN)" (argv --loai ddk,
chặn khi thiếu mã xã), trang Rà soát OCR với dòng đơn (ô C khóa, không D/E, sửa T/U rồi Lưu → C tự tính; nhãn ảnh Đơn ĐKĐĐ / CCCD)."""

import sys
from datetime import date
from pathlib import Path

import openpyxl
import pytest
from PIL import Image

import config
from ocr import don_dkdd, review

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import commands, image_viewer, ra_soat  # noqa: E402
from test_review_roundtrip import _row  # noqa: E402

MA = 'CHUACOGIAY_01234_23_67'
MA_TAM = 'DDK_CHUA_RO_02'
THON = 'An Đức'


def _phien_ddk(cfg, ma_dot='ddk_an_duc'):
    td = cfg.thu_muc_dot(ma_dot)
    for ma in (MA, MA_TAM):
        (td['HO_SO'] / ma).mkdir(parents=True)
        for ten in (f'{ma} - GCN_p1.png', f'{ma} - GT_p1.png', f'{ma} - GT_p2.png'):
            Image.new('RGB', (60, 40), 'white').save(td['HO_SO'] / ma / ten)
    td['TONG_KET'].write_text('{"loai": "DDK"}', encoding='utf-8')
    rows = [_row(f'{MA}#1', MA, C=MA, H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), K='Nam', T='23', U='67', Z='ONT', AA=120.0,
                 AY='Loại 5', _file_gcn=f'{MA} - GCN.pdf', _file_gt=f'{MA} - GT.pdf', _rel=don_dkdd.REL_KHOP, _phan_loai='Đủ C, I, J, T, U',
                 _issues=[]),
            _row(f'{MA_TAM}#1', MA_TAM, C='', H='TRAN B', I='012345678902', J=date(1980, 1, 1), T='', U='', AY='Loại 5',
                 _file_gcn=f'{MA_TAM} - GCN.pdf', _file_gt=f'{MA_TAM} - GT.pdf', _rel=don_dkdd.REL_KHOP, _phan_loai='Thiếu C, T, U',
                 _issues=['Chưa có mã CHUACOGIAY (thiếu mã xã hoặc tờ/thửa): điền T/U, C tự tính khi Lưu'])]
    review.write_review(td['RA_SOAT'], rows, [], {MA: (1, 1), MA_TAM: (1, 1)})
    return td


def _bang(p):
    ws = openpyxl.load_workbook(p)[review.SHEET]
    hm = [c.value for c in ws[1]]
    return {r[0]: dict(zip(hm, r)) for r in ws.iter_rows(min_row=2, values_only=True) if r[0]}


def _o(at, nhan):
    return next(t for t in at.text_input if t.label.split(' 🟨')[0] == nhan)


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
def test_trang_chay_buoc_che_do_don(dia_ban_tam, monkeypatch):
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    config.luu_thon([THON])
    config.luu_tdp('t/p', THON)
    nguon = config.thu_muc_nguon_ddk(THON)
    (nguon / 'quét 01').mkdir(parents=True)
    (nguon / 'quét 01' / 'a.pdf').write_bytes(b'%PDF')
    (nguon / 'roi.pdf').write_bytes(b'x')
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '2_luong_ocr.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    at.selectbox(key='ocr_mode4').select('OCR đơn ĐKĐĐ (chưa có GCN)').run()
    assert not at.exception, at.exception
    assert any('chưa khai mã xã' in e.value for e in at.error) and at.button(key='ocr_chay').disabled     # thiếu mã xã: chặn
    assert any('1 file nằm rời' in w.value for w in at.warning)
    assert [m.value for m in at.metric] == ['1', '0', '1']
    config.luu_ma_xa('01234')
    at.run()
    assert not at.exception, at.exception
    assert not any('chưa khai mã xã' in e.value for e in at.error) and not at.button(key='ocr_chay').disabled
    assert any('CHUACOGIAY_01234_<tờ>_<thửa>' in c.value and 'ddk_an_duc' in c.value for c in at.caption)


# ---------------------------------------------------------------- trang Rà soát OCR
def test_trang_ra_soat_dong_don_c_tu_tinh(dia_ban_tam):
    config.luu_ma_xa('01234')
    td = _phien_ddk(dia_ban_tam)
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '3_ra_soat_ocr.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    o_c = _o(at, 'C · Số phát hành GCN')
    assert o_c.disabled and o_c.value == MA
    assert not any(t.label.startswith(('D ·', 'E ·', 'O ·', 'AZ ·')) for t in at.text_input)
    assert all(not d.label.startswith('D ·') for d in at.date_input)
    _o(at, 'T · Số tờ ghi trên GCN').set_value('5')
    at.button(key='rs_luu').click().run()
    assert not at.exception, at.exception
    b = _bang(td['RA_SOAT'])
    assert b[f'{MA}#1']['C · Số phát hành GCN'] == 'CHUACOGIAY_01234_5_67' and b[f'{MA}#1']['T · Số tờ ghi trên GCN'] == '5'
    assert any('C thành CHUACOGIAY_01234_5_67' in t.value for t in at.toast), [t.value for t in at.toast]
    # mã tạm: điền T/U rồi Lưu → có C
    hs = next(s for s in at.selectbox if s.key and s.key.startswith('rs_hs_'))
    hs.select(next(o for o in hs.options if MA_TAM in o)).run()
    assert not at.exception, at.exception
    assert _o(at, 'C · Số phát hành GCN').value == ''
    _o(at, 'T · Số tờ ghi trên GCN').set_value('9')
    _o(at, 'U · Số thửa ghi trên GCN').set_value('100')
    at.button(key='rs_luu').click().run()
    assert not at.exception, at.exception
    assert _bang(td['RA_SOAT'])[f'{MA_TAM}#1']['C · Số phát hành GCN'] == 'CHUACOGIAY_01234_9_100'
