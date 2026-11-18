"""Cột Theo ngày của trang Nhập đơn trên bản web có cả hồ sơ đơn ĐKĐĐ trong các phiên OCR đơn của thôn (18/11/2026 — người dùng: "dựa vào
data, những ngày cũ hơn thì gom vào 1 ngày, những ngày mới thì cập nhật cho đúng"; "Trước ngày 17.11 gộp 1 mục nếu không rõ ngày tháng
upload, nếu rõ thì để đúng ngày"): day_len gửi lúc từng hồ sơ vào phiên (ui/core/don_phien_ddk.py), GET /dia-ban/{id}/don xếp hồ sơ
theo ngày (rõ, từ 17.11) hoặc mục "Trước 17.11", mọi thôn, bỏ hồ sơ trùng đơn đã lưu, chỉ quản trị viên; PDF mở được; đơn sổ đơn nhập từ
máy khác không ghi giờ đặt sẵn."""

import json
from datetime import datetime

import pytest
from sqlalchemy import select

from trung_tam import day_len
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS

from .test_day_len import MA_DB, _gui, goc, kho  # noqa: F401 — fixture dùng chung
from .test_ho_so import _pdf

# lúc tạo thư mục hồ sơ trên "máy quản trị" (thay giờ tạo thật của hệ điều hành)
LUC = {'CL 000111': datetime(2026, 11, 10, 9, 0),          # OCR từ trước 17.11 → Trước 17.11
       'CL 000222': datetime(2026, 11, 17, 11, 2),         # vừa chuyển từ phiên khác sang (lần chuyển 11:00) → không rõ → Trước 17.11
       'CL 000333': datetime(2026, 11, 17, 12, 40),        # OCR ngày 17.11 (lần chạy ghi lúc xong 13:00) → 17.11, 12:40
       'CL 000444': datetime(2026, 11, 17, 12, 41),        # trùng mã đơn đã lưu (sổ đơn) → không hiện
       'CL 000555': datetime(2026, 11, 18, 8, 15)}         # phiên Thôn B


def _phien(db, ten, thon, cac_ma, lan_chay):
    dot = db / 'dot' / ten
    for ma in cac_ma:
        hs = dot / 'ho_so' / ma
        _pdf(hs / f'{ma} - GCN.pdf', 1)
        _pdf(hs / f'{ma} - GT.pdf', 1, mau='gray')
        (hs / f'{ma}.json').write_text(json.dumps({'ma_ho_so': ma, 'don': {'ho_ten': {'value': f'NGƯỜI GIẢ {ma[-3:]}'}, 'thua': [{}, {}]},
                                                   'rows': [{'H': 'KHÁC'}]}, ensure_ascii=False), encoding='utf-8')
    (dot / 'manifest.json').write_text(json.dumps({'don_vi': thon, 'lan_chay': lan_chay}, ensure_ascii=False), encoding='utf-8')


@pytest.fixture
def may(goc, monkeypatch):  # noqa: F811
    cfg = SS.loi()[0]
    from core import don_phien_ddk as DP
    from core import so_don as SD
    monkeypatch.setattr(DP, 'luc_tao', lambda p: LUC[p.name])
    dd = cfg.duong_dan(goc, MA_DB)
    db = goc / 'data' / 'tinh_t' / 'xa_p'
    _phien(db, 'ddk_thon_a', 'Thôn A', ['CL 000111', 'CL 000222', 'CL 000333', 'CL 000444'],
           [{'thoi_gian': '2026-11-10T09:30:00', 'ho_so_moi': 1}, {'thoi_gian': '2026-11-17T11:00:00', 'chuyen_tu': 'ddk_cu', 'ho_so_them': 1},
            {'thoi_gian': '2026-11-17T13:00:00', 'ho_so_moi': 2}])
    _phien(db, 'ddk_thon_b', 'Thôn B', ['CL 000555'], [{'thoi_gian': '2026-11-18T08:20:00', 'ho_so_moi': 1}])
    so = SD.SoDon(dd['NHAP_DON_DIR'])
    ban_ghi = {'thon': 'Thôn A', 'mau': 'dat_o', 'ho_ten': 'Người Giả', 'thua': [{'to': '5', 'thua': '12'}], 'du_lieu': {}, 'form': {},
               'cccd': {}, 'duong_dan': '', 'phien': 'ddk_thon_a'}
    that = so.tao({**ban_ghi, 'ma': 'CL 000444'}, luc=datetime(2026, 11, 12, 8, 5))
    nhap = so.tao({**ban_ghi, 'ma': 'CL 000666', 'nguon_nhap': 'Nhập từ thư mục (đơn dựng ở máy khác)'}, luc=datetime(2026, 11, 11, 12, 0))
    return so, that, nhap


def test_ho_so_phien_ddk_o_cot_theo_ngay(phien, may_khach, vao, goc, kho, may):  # noqa: F811
    admin = vao('admin@gmail.com', 'admin')
    hong = day_len.day(_gui(may_khach, admin), goc, MA_DB, cac_phien=['ddk_thon_a', 'ddk_thon_b'], in_ra=lambda _: None, ban_do=False)
    assert hong == []
    db = phien.execute(select(M.DiaBan)).scalar_one()
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.ma == 'ddk_thon_a')).scalar_one()
    assert po.vao_phien['CL 000222'] == {'luc': '2026-11-17T11:02:00', 'ro': False}
    url = f'/api/v1/dia-ban/{db.id}/don'

    ds = may_khach.get(url, headers=admin, params={'ngay': '2026-11-17'}).json()
    ngay = {x['ngay']: x for x in ds['cac_ngay']}
    assert ds['cac_ngay'][-1] == {'ngay': 'truoc', 'so': 2, 'nhan': 'Trước 17.11'}           # mục gộp cuối danh sách
    assert ngay['2026-11-18']['so'] >= 1 and ngay['2026-11-17']['so'] == 1 and ngay['2026-11-12']['so'] == 1
    (h,) = ds['ho_so']
    assert (h['ma'], h['ho_ten'], h['thon'], h['phien'], h['so_thua'], h['gio'], h['co_don'], h['co_gt']) == \
        ('CL 000333', 'NGƯỜI GIẢ 333', 'Thôn A', 'ddk_thon_a', 2, '12:40', True, True)
    assert ds['ds'] == [] and ds['tong']['ho_so'] == 1 and ds['tong']['don'] == 0

    truoc = may_khach.get(url, headers=admin, params={'ngay': 'truoc'}).json()
    assert truoc['ngay'] == 'truoc' and truoc['ds'] == []
    assert [(x['ma'], x['gio']) for x in truoc['ho_so']] == [('CL 000222', ''), ('CL 000111', '')]
    # hồ sơ trùng mã đơn đã lưu (sổ đơn đẩy lên) không hiện lần hai: đơn nằm ở ngày lưu của nó
    d12 = may_khach.get(url, headers=admin, params={'ngay': '2026-11-12'}).json()
    assert [x['ma'] for x in d12['ds']] == ['CL 000444'] and d12['ho_so'] == []
    # đơn sổ đơn nhập từ máy khác: giờ đặt sẵn 12:00 không hiện; đơn lưu thật giữ giờ
    d11 = may_khach.get(url, headers=admin, params={'ngay': '2026-11-11'}).json()
    assert [(x['ma'], x['gio']) for x in d11['ds']] == [('CL 000666', '')] and d12['ds'][0]['gio'] == '08:05'

    # mọi thôn như đơn đã lưu (18/11/2026 — trước đó lọc theo thôn đang chọn: bản web chọn một thôn thì mất mục "Trước 17.11");
    # lọc một người / người làm đơn không phải quản trị viên → không có hồ sơ phiên
    b = may_khach.get(url, headers=admin, params={'ngay': '2026-11-18', 'thon': 'thôn  b'}).json()
    assert [x['ma'] for x in b['ho_so']] == ['CL 000555'] and 'truoc' in {x['ngay'] for x in b['cac_ngay']}
    assert may_khach.get(url, headers=admin, params={'ngay': 'truoc', 'nguoi': 0}).json()['ho_so'] == []
    nv = vao('nv@gmail.com', quyen={db.id: 'sua'})
    r = may_khach.get(url, headers=nv, params={'ngay': 'truoc'}).json()
    assert r['ho_so'] == [] and 'truoc' not in {x['ngay'] for x in r['cac_ngay']}

    # tìm theo mã / họ tên có cả hồ sơ phiên
    assert [x['ma'] for x in may_khach.get(f'{url}/tim', headers=admin, params={'tu': 'giả 555'}).json()['ho_so']] == ['CL 000555']
    # PDF đơn / CCCD của hồ sơ
    duong = f'/api/v1/ho-so-ddk/{h["id"]}/tep'
    goc_pdf = goc / 'data' / 'tinh_t' / 'xa_p' / 'dot' / 'ddk_thon_a' / 'ho_so' / 'CL 000333'
    assert may_khach.get(f'{duong}/don', headers=admin).content == (goc_pdf / 'CL 000333 - GCN.pdf').read_bytes()
    assert may_khach.get(f'{duong}/cccd', headers=admin).content == (goc_pdf / 'CL 000333 - GT.pdf').read_bytes()
    assert may_khach.get(f'{duong}/don', headers=nv).status_code == 404
    # bấm hồ sơ: khung bên phải hiện bản quét gốc — đơn nối tiếp CCCD trong một PDF (thiếu GT thì chỉ đơn)
    import io

    from pypdf import PdfReader
    r = may_khach.get(f'{duong}/ca', headers=admin)
    assert r.status_code == 200 and len(PdfReader(io.BytesIO(r.content)).pages) == 2
    assert may_khach.get(f'{duong}/ca', headers=nv).status_code == 404
    phien.execute(M.HoSoTep.__table__.delete().where(M.HoSoTep.ho_so_id == h['id'], M.HoSoTep.ten.ilike('% - GT.pdf')))
    phien.commit()
    r = may_khach.get(f'{duong}/ca', headers=admin)
    assert r.status_code == 200 and r.content == (goc_pdf / 'CL 000333 - GCN.pdf').read_bytes()
    # bấm hồ sơ → kết quả đọc đổi sang ô nhập của trang (core/nhap_don_form.form_ocr), nạp vào form như đơn mới
    f = may_khach.get(f'/api/v1/ho-so-ddk/{h["id"]}/form', headers=admin).json()
    assert (f['ma'], f['phien'], f['form']['ho_ten'], f['form']['mau'], f['ngay_don']) == ('CL 000333', 'ddk_thon_a', 'NGƯỜI GIẢ 333', 'nn1', '')
    assert may_khach.get(f'/api/v1/ho-so-ddk/{h["id"]}/form', headers=nv).status_code == 404
    gcn = phien.execute(select(M.HoSo).where(M.HoSo.ma == 'HS1')).scalar_one_or_none()
    assert gcn is None or may_khach.get(f'/api/v1/ho-so-ddk/{gcn.id}/tep/don', headers=admin).status_code == 404


def test_nhan_gio_dat_san_cap_nhat_khi_day_lai_khong_doi_don(phien, may_khach, vao, goc, kho, may):  # noqa: F811
    """Đơn đã đẩy trước khi day_len biết nhãn giờ: đẩy lại (đơn trên máy không đổi rev) chỉ sửa nhãn, không tính là đổi đơn."""
    so, that, _ = may
    admin = vao('admin@gmail.com', 'admin')
    gui = _gui(may_khach, admin)
    assert day_len.day(gui, goc, MA_DB, in_ra=lambda _: None, ban_do=False) == []
    d = phien.execute(select(M.DonDkdd).where(M.DonDkdd.ma == 'CL 000444')).scalar_one()
    ban = d.phien_ban
    r = json.loads((so.thu_muc(that['id']) / 'don.json').read_text(encoding='utf-8'))
    r['nguon_nhap'] = 'Nhập từ máy khác'                                     # rev giữ nguyên
    (so.thu_muc(that['id']) / 'don.json').write_text(json.dumps(r, ensure_ascii=False), encoding='utf-8')
    da_in = []
    hong = day_len.day(gui, goc, MA_DB, in_ra=da_in.append, ban_do=False)
    assert [c for m, c in hong if m.startswith('sổ đơn')] == []              # sổ bàn giao / theo dõi đã có: lượt hai từ chối nhập đè, đúng
    assert any('không đổi 2' in x for x in da_in), da_in
    phien.expire_all()
    d = phien.execute(select(M.DonDkdd).where(M.DonDkdd.ma == 'CL 000444')).scalar_one()
    assert d.phien_ban == ban and d.form['may_quan_tri']['gio_ro'] is False
    db = phien.execute(select(M.DiaBan)).scalar_one()
    assert may_khach.get(f'/api/v1/dia-ban/{db.id}/don', headers=admin, params={'ngay': '2026-11-12'}).json()['ds'][0]['gio'] == ''


def test_xuat_word_don_da_luu_qua_menu_chuot_phai(phien, may_khach, vao, goc, kho, may):  # noqa: F811
    """Menu chuột phải → Xuất Word (.docx) của một đơn đã lưu: máy chủ dựng lại từ form.than (18/11/2026 — nút Xuất file trên hàng nút
    đã bỏ). Đơn của người khác → 404; đơn không có form.than (điện thoại gửi) → 422 khong_co_form."""
    admin = vao('admin@gmail.com', 'admin')
    assert [c for m, c in day_len.day(_gui(may_khach, admin), goc, MA_DB, in_ra=lambda _: None, ban_do=False) if m.startswith('sổ đơn')] == []
    db = phien.execute(select(M.DiaBan)).scalar_one()
    d = phien.execute(select(M.DonDkdd).where(M.DonDkdd.ma == 'CL 000444')).scalar_one()
    url = f'/api/v1/dia-ban/{db.id}/nhap-don/da-luu/{d.id}/word'
    r = may_khach.get(url, headers=admin)
    assert r.status_code == 200, r.text
    assert r.content[:2] == b'PK' and '.docx' in r.headers['content-disposition']
    nv = vao('nv@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.get(url, headers=nv).status_code == 404
    d.form = {k: v for k, v in d.form.items() if k != 'than'}
    phien.commit()
    r = may_khach.get(url, headers=admin)
    assert r.status_code == 422 and r.json()['ma'] == 'khong_co_form'
