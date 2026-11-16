"""Quyền dùng phần quản trị của bản đóng gói theo Gmail đăng nhập app (ui/api/quyen_quan_tri.py, 16/11/2026): địa chỉ máy chủ trung tâm
đọc từ cài đặt của app (không nhận từ trang), vai hỏi /api/v1/toi bằng phiên, kết quả nhớ theo băm phiên có hạn."""

import io
import json
import urllib.error

import pytest


@pytest.fixture
def QQ(monkeypatch):
    from api import quyen_quan_tri
    monkeypatch.setattr(quyen_quan_tri, '_nho', {})
    return quyen_quan_tri


def test_may_chu_doc_cai_dat_app(QQ, monkeypatch, tmp_path):
    import config
    monkeypatch.setattr(config, 'CAI_DAT_APP', tmp_path / 'khong_co.json')
    assert QQ.may_chu() == config.MAY_CHU_TRUNG_TAM_MAC_DINH
    tep = tmp_path / 'cai_dat.json'
    monkeypatch.setattr(config, 'CAI_DAT_APP', tep)
    tep.write_text(json.dumps({'mayChu': 'https://khac.example.vn/'}), encoding='utf-8')
    assert QQ.may_chu() == 'https://khac.example.vn'
    for sai in ('http://khac.example.vn', '', 'javascript:x'):           # không https → địa chỉ gắn sẵn
        tep.write_text(json.dumps({'mayChu': sai}), encoding='utf-8')
        assert QQ.may_chu() == config.MAY_CHU_TRUNG_TAM_MAC_DINH, sai
    tep.write_text('{hỏng', encoding='utf-8')
    assert QQ.may_chu() == config.MAY_CHU_TRUNG_TAM_MAC_DINH


def test_hoi_vai(QQ, monkeypatch):
    goi = []

    def mo(yc, timeout):
        goi.append((yc.full_url, yc.get_header('Authorization')))
        if 'het' in yc.get_header('Authorization'):
            raise urllib.error.HTTPError(yc.full_url, 401, 'het', {}, io.BytesIO(b'{}'))
        if 'sap' in yc.get_header('Authorization'):
            raise urllib.error.HTTPError(yc.full_url, 502, 'sap', {}, io.BytesIO(b''))
        if 'mat' in yc.get_header('Authorization'):
            raise OSError('mất mạng')
        return io.BytesIO(json.dumps({'nguoi': {'email': 'a@gmail.com', 'vai': 'admin'}}).encode('utf-8'))

    monkeypatch.setattr(QQ.urllib.request, 'urlopen', mo)
    assert QQ.hoi_vai('p1', 'https://may.example.vn') == 'admin'
    assert goi[-1] == ('https://may.example.vn/api/v1/toi', 'Bearer p1')
    assert QQ.hoi_vai('het', 'https://may.example.vn') is None                  # phiên hết / bị thu hồi
    from api.loi import LoiApi
    for p in ('sap', 'mat'):
        with pytest.raises(LoiApi) as e:
            QQ.hoi_vai(p, 'https://may.example.vn')
        assert e.value.status == 503 and e.value.loi == QQ.MAT_KET_NOI


def test_la_quan_tri_nho_theo_phien_co_han(QQ):
    hoi, gio = [], [0.0]
    vai = {'pa': 'admin', 'pn': 'nhan_vien'}
    h = lambda p: hoi.append(p) or vai.get(p)
    assert QQ.la_quan_tri('pa', h, lambda: gio[0]) and not QQ.la_quan_tri('pn', h, lambda: gio[0]) and not QQ.la_quan_tri('', h)
    assert QQ.la_quan_tri('pa', h, lambda: gio[0]) and hoi == ['pa', 'pn']        # nhớ: không hỏi lại
    assert not any('pa' in k for k in QQ._nho)                                     # nhớ theo băm, không giữ chuỗi phiên
    vai['pa'] = 'nhan_vien'                                                         # bị hạ vai trên máy chủ: hết hạn nhớ thì theo
    gio[0] = QQ.NHO_GIAY + 1
    assert not QQ.la_quan_tri('pa', h, lambda: gio[0]) and hoi == ['pa', 'pn', 'pa']
