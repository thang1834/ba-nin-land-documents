"""Rà soát C5a — lớp bảng Sheets (kho/bang.py) dưới trang Rà soát OCR (chép từ hunter T1b): dòng bị dời giữa lúc đọc và ghi (T1-202 —
ô ghi nhầm vào dòng khác được trả lại giá trị cũ), values.append không gửi lại sau lỗi mạng (T1-208). `test_ctl_*` là control (xanh).
Chỉ dữ liệu giả, Drive giả + Sheets giả, không mạng, không sleep."""

import sys
from datetime import date
from types import SimpleNamespace
from urllib.parse import unquote

import pytest
import requests

import kho
from conftest import ROOT
from kho import bang as B, chia_se
from kho.bang_gia import MayChuSheets, SheetsGia
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.sheets_rest import GOC_SHEETS, SheetsRest
from ocr import review

st_testing = pytest.importorskip('streamlit.testing.v1')
import streamlit as st  # noqa: E402

sys.path.insert(0, str(ROOT / 'ui'))
from core import ra_soat  # noqa: E402

TRANG = ROOT / 'ui' / 'views' / '3_ra_soat_ocr.py'
KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
BO_QUA = [{'ma_ho_so': '', 'ten_file': 'x.pdf', 'trang_thai': 'bo_qua', 'ly_do': 'sai', 'canh_bao': ''}]
SO_HS = {'HS1': (1, 1), 'HS2': (1, 1)}
COT_H = review.data_header('H', 'Họ và tên')


def _row(_id, ma, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}})
    r.update(kw)
    return r


def _dong():
    return [_row('HS1#1', 'HS1', C='AB 444 429', H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), AA=86.3),
            _row('HS1#2', 'HS1', H='', I='', J=''),
            _row('HS2#1', 'HS2', C='CD 000001', D=date(2020, 1, 1), H='TRAN THI GIA', I='000000000002', J=date(1980, 2, 2))]


# ---------------------------------------------------------------- khung chạy trang bằng AppTest


def _run():
    st.cache_data.clear()
    at = st_testing.AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _o(at, nhan, form_id):
    """Ô text_input theo nhãn (bỏ dấu 🟨) trong form form_id."""
    return next(w for w in at.text_input if w.label.split(' 🟨')[0] == nhan and w.proto.form_id == form_id)


def _nut(at, nhan):
    return next(b for b in at.button if b.label == nhan)


def _thong_bao(at):
    return [w.value for w in list(at.warning) + list(at.error)] + [t.value for t in at.toast]


# ---------------------------------------------------------------- chế độ máy: phiên p1 có ra_soat.xlsx


@pytest.fixture
def kg(dia_ban_tam, monkeypatch):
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
    st.cache_resource.clear()
    st.cache_data.clear()
    yield SimpleNamespace(mc=mc, ms=ms, mo=mo)
    st.cache_resource.clear()
    st.cache_data.clear()


def _bang(kg, p='t/p/dot/p1/ra_soat.xlsx'):
    k, b = kg.mo()
    t = k.tao_sheet(p)
    review.tao_ra_soat_sheets(b, t.id, _dong(), BO_QUA, SO_HS)
    return k, b, B.BangRef(t.id, review.SHEET)


def test_t1_202_dong_bi_doi_cho_luc_ghi_tren_kho_giao_dien_khong_bao_ghi_nham(kg):
    """T1-202 (GT4; scripts/kho/bang.py:218-239 + ui/views/3_ra_soat_ocr.py:233-247): có người sắp xếp/chèn dòng trên web giữa lúc đọc
    và ghi → _kiem_lai ghi lại đúng dòng, KHÔNG khôi phục ô đã ghi nhầm vào dòng khác, chỉ thêm kq.canh_bao 'bị ghi nhầm — xem lịch sử
    phiên bản'. Trang Rà soát chỉ đọc kq.xung_dot, bỏ qua kq.canh_bao → toast '✅ Đã lưu', không ai biết dòng HS1#2 vừa bị ghi H sai.
    ĐÚNG mong đợi: cảnh báo 'ghi nhầm' hiện trên trang (hoặc ô bị ghi nhầm được trả lại giá trị cũ)."""
    k, b, ref = _bang(kg)
    at = _run()

    def doi_cho(sid):                                            # Bình đổi chỗ dòng 2 (HS1#1) và 3 (HS1#2) ngay trước lần ghi đầu
        kg.ms.truoc_ghi = None
        tab = next(t for t in kg.ms.bang[sid]['tabs'] if t['properties']['title'] == review.SHEET)
        n = tab['properties']['gridProperties']['columnCount']
        for c in range(n):
            tab['o'][(1, c)], tab['o'][(2, c)] = tab['o'].get((2, c), {}), tab['o'].get((1, c), {})
    kg.ms.truoc_ghi = doi_cho
    _o(at, COT_H, 'form_HS1#1').set_value('SUA THEO ANH')
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    doc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}
    assert doc['HS1#1']['H'] == 'SUA THEO ANH'                  # ghi lại đúng dòng (rào có sẵn)
    tb = _thong_bao(at)
    assert doc['HS1#2']['H'] == '' or any('ghi nhầm' in m for m in tb), \
        f'HS1#2 bị ghi H={doc["HS1#2"]["H"]!r} (trước là trống) mà trang chỉ báo: {tb}'


def _chen_dong_trong(kg):
    """Móc truoc_ghi: Bình chèn một dòng trống ngay trên dòng 2 (HS1#1) trên web Sheets, trước lần ghi đầu."""
    def chen(sid):
        kg.ms.truoc_ghi = None
        tab = next(t for t in kg.ms.bang[sid]['tabs'] if t['properties']['title'] == review.SHEET)
        tab['o'] = {((r + 1) if r >= 1 else r, c): o for (r, c), o in tab['o'].items()}
        tab['properties']['gridProperties']['rowCount'] += 1
    return chen


def test_ctl_rv2_chen_dong_trong_lop_bang_ghi_lai_dung_dong_va_co_canh_bao(kg):
    """CONTROL RV-2 (lớp bảng): dòng trống chèn giữa đọc–ghi → H tới đúng dòng mới của HS1#1, ô ghi nhầm vào dòng trống không trả lại
    được (dòng không có khóa) nên kq.canh_bao báo 'ghi nhầm — xem lịch sử phiên bản'; không có xung đột."""
    k, b, ref = _bang(kg)
    goc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref, full=True)}
    kg.ms.truoc_ghi = _chen_dong_trong(kg)
    kq, _ = review.sua_ra_soat_sheets(b, ref, {'HS1#1': {'H': 'SUA'}}, goc)
    doc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}
    assert doc['HS1#1']['H'] == 'SUA' and kq.xung_dot == []
    assert any('ghi nhầm' in c and 'xem lịch sử phiên bản' in c and 'đã trả lại' not in c for c in kq.canh_bao), kq.canh_bao


@pytest.mark.xfail(strict=True, reason='RV-2:trang Rà soát (ui/views/3_ra_soat_ocr.py, chuỗi C1 đang sửa — ngoài phạm vi C5) chưa hiện '
                                       'kq.canh_bao khi lưu / thêm dòng tay trên kho')
def test_rv2_chen_dong_trong_luc_ghi_trang_ra_soat_bao_ghi_nham(kg):
    """RV-2 (rà soát bản sửa T1-202): _tra_lai chỉ trả lại ô ghi nhầm khi dòng đích là của một khóa có trong bản đọc trước. Bình chèn
    một dòng trống phía trên HS1#1 trên web Sheets đúng lúc An bấm Lưu → H ghi vào dòng trống vừa chèn, _kiem_lai ghi lại đúng dòng mới
    của HS1#1, _tra_lai bỏ qua (dòng trống không có khóa) nên chỉ thêm kq.canh_bao '… bị ghi nhầm — xem lịch sử phiên bản'. Trang chỉ
    đọc kq.xung_dot → '✅ Đã lưu', ô sai nằm im trên Sheet. MONG ĐỢI: trang hiện cảnh báo 'ghi nhầm' (bền sau st.rerun)."""
    k, b, ref = _bang(kg)
    at = _run()
    kg.ms.truoc_ghi = _chen_dong_trong(kg)
    _o(at, COT_H, 'form_HS1#1').set_value('SUA THEO ANH')
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    doc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}
    assert doc['HS1#1']['H'] == 'SUA THEO ANH'                  # ghi lại đúng dòng mới của HS1#1
    tb = _thong_bao(at)
    assert any('ghi nhầm' in m for m in tb), f'ô H ghi nhầm vào dòng trống vừa chèn mà trang chỉ báo: {tb}'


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


def test_t1_208_values_append_thu_lai_sau_timeout_nhan_dong_roi_khoa_trung():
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


def test_ctl_kiem_lai_ghi_lai_dung_dong_khi_doi_cho(kg):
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
