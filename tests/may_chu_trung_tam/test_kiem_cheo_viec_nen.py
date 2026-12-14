"""Kiểm chéo việc nền bản Rust (#742 `banin-may-chu quan-tri`, #745 `banin-may-chu lam-viec`) — ca riêng, khác cấu trúc ca của tác giả:
- quan-tri: CHUỖI lệnh chạy nối nhau trên cùng CSDL (trạng thái lệnh trước là đầu vào lệnh sau), đầu vào lạ (khoảng trắng Python
  `strip()` nhận mà `char::is_whitespace` không: \\x1c–\\x1f; khoảng trắng Unicode; giá trị bắt đầu bằng `-` qua `=`).
- lam-viec: giờ trong sự kiện `viec` so TỪNG CHỮ (ca của tác giả chỉ so có / không) trên CSDL thử múi giờ có đổi giờ mùa hè, các nhánh lọc
  của viec.nhan mà hàng đợi mẫu chưa có (may_tho là JSON null / chuỗi rỗng, đang làm không hạn thuê, đã hủy, quá hạn lần 2, hai việc quá
  hạn ≥ 3 lần cùng lúc).

Cần nhị phân như test_quan_tri_rust.py (BANIN_MAY_CHU_RUST hoặc bản dựng trong CARGO_TARGET_DIR)."""

import json
import re
import shutil

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M

from .http_that import don_bang, kiem_csdl_thu
from .test_lam_viec_rust import _chay as _chay_viec
from .test_quan_tri_rust import _anh as _anh_qt
from .test_quan_tri_rust import _chay as _chay_qt
from .test_quan_tri_rust import _dung as _dung_qt
from .test_quan_tri_rust import _nhi_phan

pytestmark = [pytest.mark.chi_python, pytest.mark.nhieu_ket_noi]


@pytest.fixture
def rust():
    exe = _nhi_phan()
    if not exe:
        pytest.skip('chưa dựng banin-may-chu (cargo build -p may_chu --release, hoặc BANIN_MAY_CHU_RUST)')
    return exe


CHUOI = {
    # thêm admin thứ hai → khóa admin đầu được → khóa admin thứ hai bị chặn (admin cuối) → mở lại admin đầu bằng them-nguoi
    'admin_xoay_vong': [['them-nguoi', '--email', 'admin2@gmail.com', '--vai', 'admin'], ['khoa-nguoi', '--email', 'admin@gmail.com'],
                        ['khoa-nguoi', '--email', 'admin2@gmail.com'], ['them-nguoi', '--email', 'ADMIN@gmail.com', '--vai', 'admin'],
                        ['khoa-nguoi', '--email', 'admin2@gmail.com']],
    # cấp → đổi → như cũ → bỏ → bỏ lần nữa, cho người đã khóa (khóa không chặn quyền)
    'quyen_vong_doi': [['quyen', '--email', 'khoa@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'xem'],
                       ['quyen', '--email', 'khoa@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'sua'],
                       ['quyen', '--email', 'khoa@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'sua'],
                       ['quyen', '--email', 'khoa@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'bo'],
                       ['quyen', '--email', 'khoa@gmail.com', '--dia-ban', 'bac_ninh/cam_ly', '--vai', 'bo']],
    # khoảng trắng hai đầu Python strip() cắt mà Rust trim() thường không (\x1c–\x1f), khoảng trắng Unicode, tên bắt đầu bằng '-'
    'khoang_trang_la': [['them-nguoi', '--email', '\x1fla@gmail.com\x1c', '--ho-ten', '\u3000\x1eTên\u00a0lạ\x1d\u2003'],
                        ['khoa-nguoi', '--email', ' la@gmail.com\x1f'], ['them-nguoi', '--email=LA@gmail.com', '--ho-ten=-Gạch đầu'],
                        ['thiet-bi', '--email', '\x1f\x1e']],
    # thu hồi xong thì liệt kê: dòng thu hồi + giờ; thu hồi lại báo đã thu hồi
    'thu_hoi_roi_liet_ke': [['thu-hoi-thiet-bi', 'TB0'], ['thiet-bi', '--ca-da-thu-hoi'], ['thu-hoi-thiet-bi', 'TB0']],
    # họ tên chỉ khoảng trắng lạ: giữ tên cũ; email trong câu lỗi giữ nguyên như gõ
    'ten_trang_giu_cu': [['them-nguoi', '--email', 'nv@gmail.com', '--ho-ten', '\x1c\x1d'],
                         ['khoa-nguoi', '--email', ' Khong.Co@Gmail.com\x1f']],
}


@pytest.mark.parametrize('ca', list(CHUOI))
def test_chuoi_lenh_quan_tri_trung_python(rust, phien, engine_thu, url_thu, ca):
    kq = []
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        ids = _dung_qt(phien)
        ra = []
        for args in CHUOI[ca]:
            ma, out, loi = _chay_qt(lenh, [ids.get(x, x) for x in args], url_thu)
            out = re.sub(r'thu hồi (?!02/11/2026)\d\d/\d\d/\d{4} \d\d:\d\d', 'thu hồi <lúc chạy>', out)    # thu hồi trong lượt: phút khác nhau
            for nhan, id_ in ids.items():                           # số thiết bị chỉ ở đầu dòng liệt kê và sau "thiết bị" (không đụng giờ)
                if re.fullmatch(r'TB\d', nhan):
                    out = re.sub(rf'(?m)^{id_}\t', f'{nhan}\t', out)
                    out = re.sub(rf'(hiết bị (?:số )?){id_}\b', rf'\g<1>{nhan}', out)
            ra.append((ma, out, loi))
        kq.append((ra, _anh_qt(phien)))
    (ra_py, csdl_py), (ra_rs, csdl_rs) = kq
    assert all(m in (0, 1) and 'Traceback' not in loi for m, _, loi in ra_py), ra_py
    assert ra_rs == ra_py
    for k in csdl_py:
        assert csdl_rs[k] == csdl_py[k], k


# ---------------------------------------------------------------------------------------------------------------- lam-viec
MAU_GIO = re.compile(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{6})?[+-]\d\d:\d\d$')
GIO_CO_DINH = ('tao_luc', 'khong_truoc')
GIO_THEO_LUC_CHAY = ('han_thue', 'bat_dau_luc', 'xong_luc')


def _hang_doi(phien):
    db = M.DiaBan(ma='tinh_k/xa_c', ten_tinh='Tỉnh K', ten_xa='Xã C')
    phien.add(db)
    phien.flush()
    qua = text("now() - interval '2 hours'")
    viec = {
        # giờ cố định: một có phần giây lẻ, một không; một giữa mùa hè, một mùa đông — kỳ vọng tính theo múi giờ phiên CSDL thử (đổi 14/12/2026 sang Asia/Ho_Chi_Minh, #1037)
        'cho_qua_gio': M.Viec(dia_ban_id=db.id, loai='cap_nhat_so', tham_so={'bang': 'ra_soat.xlsx', 'lon': 12345678901234567890,
                                                                             'rong': None, 'chu': 'Tên có dấu'},
                              tao_luc=text("'2026-07-01 12:00:00+00'::timestamptz"),
                              khong_truoc=text("'2026-01-02 03:04:05.123456+00'::timestamptz")),
        'may_tho_null': M.Viec(dia_ban_id=db.id, loai='cap_nhat_so', tham_so={'may_tho': None, 'may_tho_cua': None},
                               tao_luc=text("'2026-01-15 00:00:00.5+00'::timestamptz")),
        'may_tho_rong': M.Viec(dia_ban_id=db.id, loai='cap_nhat_so', tham_so={'may_tho': ''}),
        'dang_lam_khong_han': M.Viec(dia_ban_id=db.id, loai='cap_nhat_so', trang_thai='dang_lam', so_lan_nhan=1),
        'da_huy': M.Viec(dia_ban_id=db.id, loai='bao_cao', trang_thai='huy'),
        'qua_han_lan_2': M.Viec(dia_ban_id=db.id, loai='cap_nhat_so', trang_thai='dang_lam', so_lan_nhan=2, han_thue=qua,
                                bat_dau_luc=qua, tien_do=90, thong_bao='sắp xong', nhat_ky_truc_tiep=None),
        'qua_han_4_lan': M.Viec(dia_ban_id=db.id, loai='buoc_2', trang_thai='dang_lam', so_lan_nhan=4, han_thue=qua),
        'qua_han_5_lan': M.Viec(dia_ban_id=db.id, loai='cap_nhat_so', trang_thai='dang_lam', so_lan_nhan=5, han_thue=qua,
                                ket_qua={'cu': [1, 2.5, 'x']}),
        'buoc_1_thieu': M.Viec(dia_ban_id=db.id, loai='buoc_1', tham_so={}),
    }
    for v in viec.values():
        if v.tao_luc is None:                                       # tao_luc so từng chữ: hai lượt phải cùng giá trị
            v.tao_luc = text("'2026-03-08 10:30:00+00'::timestamptz")
        phien.add(v)
        phien.flush()
    phien.commit()
    return {v.id: k for k, v in viec.items()}, db.id


def _anh_viec(phien, nhan, db_id):
    phien.rollback()
    q = lambda sql: [list(r) for r in phien.execute(text(sql))]      # noqa: E731

    def gon(d):
        d = dict(d)
        for k in GIO_THEO_LUC_CHAY:                                     # giờ theo lúc chạy (sự kiện): đúng dạng isoformat, chỉ giữ múi
            if isinstance(d.get(k), str):
                assert MAU_GIO.match(d[k]), (k, d[k])
                d[k] = re.sub(r'^.*?([+-]\d\d:\d\d)$', r'giờ\1', d[k])
        if 'id' in d:
            d['id'] = nhan.get(d['id'], d['id'])
        if d.get('dia_ban_id') == db_id:
            d['dia_ban_id'] = 'db'
        return json.dumps(d, ensure_ascii=False, sort_keys=True)
    cot = [c.name for c in M.Viec.__table__.columns]
    viec = sorted(gon({c: (v.isoformat() if hasattr(v, 'isoformat') and c in GIO_CO_DINH else
                           (v is not None if hasattr(v, 'isoformat') else v)) for c, v in zip(cot, r)})
                  for r in q(f'SELECT {", ".join(cot)} FROM viec'))
    su_kien = [(r[0], r[1], gon(r[2])) for r in q("SELECT loai, doi_tuong, du_lieu FROM su_kien WHERE doi_tuong = 'viec' ORDER BY id")]
    return {'viec': viec, 'su_kien': su_kien}


def test_lam_viec_gio_su_kien_va_nhanh_loc_trung_python(rust, phien, engine_thu, url_thu, tmp_path):
    kq = []
    for lenh in ('py', rust):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        kho = tmp_path / 'kho_tep'
        shutil.rmtree(kho, ignore_errors=True)
        kho.mkdir()
        nhan, db_id = _hang_doi(phien)
        r = _chay_viec(lenh, ['--mot-lan', '--nghi=0.1'], url_thu, kho)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[-3000:]
        kq.append(_anh_viec(phien, nhan, db_id))
    py, rs = kq
    viec = {json.loads(v)['id']: json.loads(v) for v in py['viec']}
    assert {k: viec[k]['trang_thai'] for k in ('may_tho_rong', 'dang_lam_khong_han', 'da_huy')} == \
        {'may_tho_rong': 'cho', 'dang_lam_khong_han': 'dang_lam', 'da_huy': 'huy'}
    assert viec['may_tho_null']['so_lan_nhan'] == 1 and viec['qua_han_lan_2']['so_lan_nhan'] == 3
    assert {viec[k]['trang_thai'] for k in ('qua_han_4_lan', 'qua_han_5_lan')} == {'loi'} and '5 lần' in viec['qua_han_5_lan']['loi']
    gio = [json.loads(s[2]) for s in py['su_kien'] if json.loads(s[2])['id'] == 'cho_qua_gio']
    # kỳ vọng = đúng hai mốc UTC đã gieo, diễn đạt theo múi giờ phiên của CSDL thử (không ghim offset: #1037)
    ky_vong = tuple(phien.execute(text(f"SELECT '{moc}'::timestamptz")).scalar().isoformat()
                    for moc in ('2026-07-01 12:00:00+00', '2026-01-02 03:04:05.123456+00'))
    assert (gio[0]['tao_luc'], gio[0]['khong_truoc']) == ky_vong, gio
    assert rs['viec'] == py['viec']
    # thứ tự sự kiện của hai việc quá hạn ≥ 3 lần cùng lượt: câu SELECT không ORDER BY ở cả hai bản — so như tập trong từng nhóm liền nhau
    assert sorted(rs['su_kien']) == sorted(py['su_kien'])
    assert [s for s in rs['su_kien'] if 'qua_han_' not in s[2]] == [s for s in py['su_kien'] if 'qua_han_' not in s[2]]
