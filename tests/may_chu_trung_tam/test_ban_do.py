"""Bản đồ trên máy chủ trung tâm (GĐ4 — trung_tam/ban_do.py, routers/ban_do.py, phần bản đồ của day_len + routers/nhap.py): một lượt
day_len đưa bộ, tờ, Bước 1, nhật ký quy chủ lên; mọi tuyến đọc (cả cách xem theo bộ lẫn tờ 2 cấp, so sánh bộ, lớp tất cả tờ, Cần quy
chủ, tìm theo tên). Đẩy lại chỉ tải tờ đổi; bộ / tờ bỏ ở máy quản
trị bị xóa trên máy chủ; đọc theo quyền địa bàn, ghi chỉ quản trị viên. Dữ liệu giả, không PII."""

import base64
import csv
import gzip
import io
import json

import pytest
from sqlalchemy import func, select

import quy_chu as QC
from core import ban_do as BD
from test_bao_cao_ngay import _phan_loai_gia
from trung_tam import ban_do as BDT
from trung_tam import day_len
from trung_tam import mo_hinh as M

from .test_day_len import kho  # noqa: F401 — kho tệp của máy chủ thử (phần tệp gốc của day_len)

QUY_DOI_GIA = {'xa_moi': 'Xã Mới', 'xa_cu': [{'ten': 'Xã Mới', 'to_tu': 1, 'to_den': 30, 'cong': 0},
                                             {'ten': 'Bắc Giả', 'to_tu': 1, 'to_den': 9, 'cong': 10, 'to_doi_thua': [11]},
                                             {'ten': 'Nam Giả', 'to_tu': 1, 'to_den': 9, 'cong': 20}]}


def _thua(so, x0, ma='ODT', chu='A'):
    return {'so_thua': so, 'so_khac': [], 'ma_loai_dat': ma, 'dien_tich': 100.0, 'dien_tich_tinh': 100.0, 'chu': chu, 'dia_chi': '',
            'ghi_chu': '', 'canh_bao': '', 'vn2000': [(x0, 0), (x0 + 10, 0), (x0 + 10, 10), (x0, 10)],
            'wgs84': [(106.1 + x0 / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.3)],
            'tam': (106.1 + (x0 + 5) / 1e4, 21.23)}


def _ghi_to(cfg, ma_bo, so, thua, loi='', xu_dong=None):
    tm = cfg.map_set_folder(ma_bo)
    tm['JSON'].mkdir(parents=True, exist_ok=True)
    tj = {'to': so, 'nguon': f'DC{so}.dgn', 'xuat_luc': '2026-10-24T08:00:00', 'level_ranh': '10', 'loi': loi, 'to_ung_vien': [so],
          'thong_ke': {'so_da_giac': len(thua)}, 'thua': thua, **({'xu_dong': xu_dong} if xu_dong else {})}
    (tm['JSON'] / f'{so}.json').write_text(json.dumps(tj), encoding='utf-8')


@pytest.fixture
def ban_do_gia(dia_ban_tam):
    """Địa bàn t/p như Cẩm Lý thật: bảng xã cũ (Xã Mới +0, Bắc Giả +10, Nam Giả +20), bộ Nam Giả-Ở / Nam giả-NN (cùng xã cũ, tờ 5 ở cả
    hai), Xã Mới, Bắc Giả, Sau quy hoạch (bộ chính); Bước 1 theo tờ 2 cấp; nhật ký quy chủ sửa tên chủ 25_3 và ghi chú 1_1; hai thôn."""
    cfg = dia_ban_tam
    cfg.save_sheet_conversion(QUY_DOI_GIA)
    for ten in ('Nam Giả-Ở', 'Nam giả-NN', 'Xã Mới', 'Bắc Giả', 'Sau quy hoạch'):
        BD.create_set(ten)
    BD.set_main_set('xa_moi')
    _ghi_to(cfg, 'xa_moi', 1, [_thua(1, 0), _thua(2, 20)])
    _ghi_to(cfg, 'xa_moi', 25, [_thua(3, 40, chu='')], xu_dong=[{'ten': 'Đồng Cửa Giả', 'tam': [106.1, 21.23], 'ranh': None}])
    _ghi_to(cfg, 'bac_gia', 1, [_thua(1, 0, chu=''), _thua(2, 20)])
    _ghi_to(cfg, 'nam_gia_o', 5, [_thua(1, 0), _thua(2, 20, chu=''), _thua(3, 40, chu='')])
    _ghi_to(cfg, 'nam_gia_nn', 5, [_thua(1, 0, 'CLN'), _thua(2, 20, chu='')])
    _ghi_to(cfg, 'nam_gia_nn', 6, [_thua(1, 0)], loi='thiếu ranh tờ')
    _phan_loai_gia(cfg.batch_folder('p1')['CLASSIFICATION'], '', [('1_1', 'Đất ở - Có chủ', 'Chủ Giả Một'), ('11_1', 'NN - Chưa có chủ', ''),
                                                             ('25_2', 'NN - Chưa có chủ', ''), ('25_3', 'Đất khác', '')])
    QC.write_journal(cfg.MAP_JOURNAL, [{'TDP': '', 'Phiên': 'p1', 'Sheet': 'Đất khác', 'Mã tờ-thửa': '25_3', 'Cột': 'Tên chủ', 'Cũ': '',
                                         'Mới': 'Đồng Thêm Giả'},
                                        {'TDP': '', 'Phiên': 'p1', 'Sheet': 'Đất ở - Có chủ', 'Mã tờ-thửa': '1_1', 'Cột': 'Ghi chú', 'Cũ': '',
                                         'Mới': 'ghi chú giả'}])
    cfg.save_villages(['Thôn A', 'Thôn B'], sheet_map={'Thôn A': '1, 25', 'Thôn B': ['11']})
    return cfg


def _gui(may_khach, h):
    def gui(method, duong, json=None, content=None):
        r = may_khach.request(method, duong, json=json, content=content, headers=h)
        return day_len.reply(r.status_code, r)
    return gui


def _day(may_khach, h, goc, **kw):
    da_in = []
    hong = day_len.push(_gui(may_khach, h), goc, 't/p', in_ra=da_in.append, **kw)
    assert not [m for m, _ in hong if m.startswith('bản đồ') or m == 'địa bàn'], hong
    return da_in


@pytest.fixture
def tren_may_chu(ban_do_gia, tmp_path, phien, may_khach, vao):
    """Đẩy ban_do_gia lên → (header admin, id địa bàn, hàm get(đường, tham) của máy chủ trung tâm)."""
    admin = vao('admin@gmail.com', 'admin')
    _day(may_khach, admin, tmp_path)
    db_id = phien.execute(select(M.Locality.id).where(M.Locality.ma == 't/p')).scalar_one()

    def get(duong, **tham):
        r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', params=tham, headers=admin)
        assert r.status_code == 200, r.text
        return r.json()
    return admin, db_id, get


def test_moi_tuyen(tren_may_chu):
    _, _, get = tren_may_chu
    a = get('tong-quan')
    assert a['che_do'] == 'trung_tam' and a['dia_ban'] == 't/p'
    assert a['bo']['chinh'] == 'xa_moi' and a['to_thon'] == [{'ten': 'Thôn A', 'to': ['1', '25']}, {'ten': 'Thôn B', 'to': ['11']}]
    # một tờ: theo bộ (có / không so sánh, tờ chỉ ở bộ phụ) và tờ 2 cấp (kèm bộ so sánh cùng xã cũ, tờ đánh lại số thửa)
    for tham in ({'so_to': '1'}, {'so_to': '1', 'bo_phu': 'bac_gia'}, {'so_to': '5', 'bo_phu': 'nam_gia_o'}, {'so_to': '25'},
                 {'so_to': '6'}, {'so_to': '25', 'cach': 'hai_cap'}, {'so_to': '25', 'cach': 'hai_cap', 'bo_phu': 'nam_gia_nn'},
                 {'so_to': '11', 'cach': 'hai_cap'}, {'so_to': '26', 'cach': 'hai_cap'}):
        get('to', **tham)
    d = get('to', so_to='25', cach='hai_cap', bo_phu='nam_gia_nn')
    p = {f['properties']['ma_to_thua']: f['properties'] for f in d['chinh']['features']}
    assert p['25_3']['chu'] == 'Đồng Thêm Giả' and p['25_3']['da_cap_nhat'] and p['25_2']['trang_thai'] == 'Chưa có chủ' and d['bo']['phu']
    assert get('to', so_to='26', cach='hai_cap')['loi'] == ['Tờ 6 (Nam giả-NN): thiếu ranh tờ']
    # lớp tất cả tờ (nhớ đệm: lần hai giống lần một), Cần quy chủ, tìm theo tên
    for tham in ({'so_to': '1,25'}, {'so_to': '1,11,25,26', 'cach': 'hai_cap'}):
        assert get('nhieu-to', **tham) == get('nhieu-to', **tham), tham
    assert [r['ma'] for r in get('tim-chu', q='dong them')['ds']] == ['25_3']
    assert get('tim-chu', q='dong cua')['xu_dong'] == [{'ten': 'Đồng Cửa Giả', 'to': '25', 'tam': [106.1, 21.23]}]



def test_khong_so_thua_trong_to_ban_do(tren_may_chu):
    """Sheet con "không có số thửa trong tờ bản đồ" (21/12/2026): thửa sheet TDP (Bước 1, mọi sheet) mà mã tờ-thửa không có
    trong số thửa trên tờ bản đồ của cách xem đang chọn. Fixture: 1_1 + 25_3 có trên bộ chính, 25_2 không (tờ 25 bộ chính chỉ
    thửa 3) nhưng có ở nguồn đầu tờ 25 cách xem 2 cấp (Nam Giả-Ở tờ 5, thửa 1–3 — xem test #1115), 11_1 chỉ có ở cách xem
    2 cấp (Bắc Giả tờ 1 → tờ hiện 11): theo bộ hiện cả hai, 2 cấp không còn thửa nào thiếu (Kiểm tổng #744)."""
    _, _, get = tren_may_chu
    kst = get('can-quy-chu')['khong_so_thua']
    assert [r['ma'] for r in kst] == ['11_1', '25_2']
    r = kst[1]
    assert (r['to'], r['thua'], r['sheet']) == ('25', '2', 'NN - Chưa có chủ') and r['chu'] == '' and r['trang_thai_don'] == ''
    assert get('can-quy-chu', cach='hai_cap')['khong_so_thua'] == []
    # nhớ đệm tập mã bản đồ: lượt hai giống lượt một
    assert get('can-quy-chu')['khong_so_thua'] == kst


def test_tim_chu_nho_xu_dong(tren_may_chu, monkeypatch):
    """tim-chu nhớ xứ đồng mọi tờ theo dấu vân tay danh sách tờ: lượt tìm thứ hai không đọc lại tờ nào (trước đây mỗi lượt
    đọc + giải nén + phân tích JSON cả ~313 tờ nên ô tìm bản đồ chậm vài giây)."""
    _, _, get = tren_may_chu
    BDT._CACHE_XD.clear()
    doc_that, dem = BDT.read_sheet, []
    monkeypatch.setattr(BDT, 'read_sheet', lambda *a: dem.append(a) or doc_that(*a))
    assert get('tim-chu', q='dong cua')['xu_dong'] == [{'ten': 'Đồng Cửa Giả', 'to': '25', 'tam': [106.1, 21.23]}]
    assert dem
    dem.clear()
    assert get('tim-chu', q='dong cua')['xu_dong'] == [{'ten': 'Đồng Cửa Giả', 'to': '25', 'tam': [106.1, 21.23]}]
    assert not dem


def test_can_quy_chu_dien_thoai_nho_than_dong_goi(tren_may_chu, monkeypatch):
    """can-quy-chu + dien-thoai/to nhớ thân JSON đã đóng gói theo mốc dữ liệu ghép (21/12/2026): lượt hai cùng
    dữ liệu không đọc lại tờ (dien-thoai/to) và trả đúng nội dung lượt một; nhieu-to giữ nguyên kết quả."""
    _, _, get = tren_may_chu
    BDT._CACHE_CQC.clear(); BDT._CACHE_DT.clear()
    qc = get('can-quy-chu')
    assert BDT._CACHE_CQC and get('can-quy-chu') == qc
    dt = get('dien-thoai/to', so_to='1,25')
    assert BDT._CACHE_DT
    doc_that, dem = BDT.read_sheet, []
    monkeypatch.setattr(BDT, 'read_sheet', lambda *a: dem.append(a) or doc_that(*a))
    assert get('dien-thoai/to', so_to='1,25') == dt and not dem
    assert get('nhieu-to', so_to='1,25') == get('nhieu-to', so_to='1,25')


def test_tim_chu_chi_muc_khop_ban_goc():
    """Chỉ mục tên chủ/xứ đồng đã bỏ dấu của tim-chu (dựng một lần theo mốc dữ liệu/bản vẽ) cho kết quả đúng như
    BD.search_by_owner / BD.search_field_names quét trực tiếp: thứ tự, tổng, chủ xác minh, thửa ngoài danh sách, khử trùng xứ
    đồng lấy mục đầu trong số mục khớp (không phải mục đầu tuyệt đối)."""
    gd1 = {f'{200 + i // 50}_{i % 50 + 1}': {'Tên chủ': f'Nguyễn Văn {i}', 'Thông tin chủ': '', 'Mã loại đất': 'LUC',
                                              'Diện tích': 500, 'TDP': 'Mỏ Thổ'} for i in range(300)}
    cn = {'999_1': {'Chủ sử dụng xác minh': 'Ngoài Danh Sách'}, '200_1': {'Chủ sử dụng xác minh': 'Chủ Xác Minh'}}
    dl = {'gd1': gd1, 'cap_nhat': cn, 'moc': ((1, 1), (0, None), (0, None, 0)), 'tdp': ''}
    BDT._CACHE_FIND.clear()
    muc = BDT._index_find(9, dl)
    assert BDT._index_find(9, dl) is muc                       # nhớ theo mốc: lượt hai không dựng lại
    for q in ('nguyen van 12', 'nguyen', '', 'chu xac minh', 'ngoai danh sach', 'khong co ai nay'):
        assert BDT._find_in_index(muc, q) == BD.search_by_owner(gd1, cn, q, BDT.MAX_OWNER_SEARCH), q
    cac_to = [('25', [{'ten': 'Đồng Cửa', 'tam': [1, 2]}, {'ten': 'Xứ Cửa', 'tam': [3, 4]}]),
              ('1', [{'ten': 'Xứ đồng Bãi Cháy', 'tam': [5, 6]}])]
    muc_xd = BDT._index_process_row(cac_to)
    for q in ('dong cua', 'xu cua', 'cua', 'bai chay', ''):
        assert BDT._find_process_row_index(muc_xd, q) == BD.search_field_names(cac_to, q), q


def test_tim_chu_chi_muc_tu_khop_ban_goc_va_fallback():
    """Chỉ mục từ của tim-chu (#1221/#1235): từ truy vấn là chuỗi con của một từ riêng trong tên bỏ dấu — kết quả phải
    đúng BD.search_by_owner / BD.search_field_names cả khi tên lặp từ, truy vấn lặp từ, khớp một phần từ, tên rỗng; từ riêng quá
    nhiều (tên tự do không lặp) thì chỉ mục từ là None và quét thẳng, kết quả vẫn khớp đường gốc."""
    gd1 = {'1_1': {'Tên chủ': 'Nguyễn Nguyễn Văn', 'Thông tin chủ': 'Văn Văn', 'Mã loại đất': 'ONT', 'Diện tích': 1},
           '1_2': {'Tên chủ': '', 'Thông tin chủ': '', 'Mã loại đất': '', 'Diện tích': ''},
           '1_3': {'Tên chủ': 'Trần Thị (Năm) 2', 'Thông tin chủ': '', 'Mã loại đất': 'CLN', 'Diện tích': 2},
           '2_1': {'Tên chủ': 'Nguyễn Văn An', 'Thông tin chủ': '', 'Mã loại đất': 'ONT', 'Diện tích': 3}}
    dl = {'gd1': gd1, 'cap_nhat': {}, 'moc': ((3, 3), (0, None), (0, None, 0)), 'tdp': ''}
    BDT._CACHE_FIND.clear()
    ds, chi_tu = BDT._index_find(9, dl)
    assert chi_tu is not None and chi_tu['nguyen'] == [0, 3]        # tên lặp từ: mục chỉ vào danh sách vị trí một lần
    for q in ('nguyen', 'nguyen nguyen', 'guy', 'van an', '(nam)', '2', 'khong co', ''):
        assert BDT._find_in_index((ds, chi_tu), q) == BD.search_by_owner(gd1, {}, q, BDT.MAX_OWNER_SEARCH), q
    cac_to = [('1', [{'ten': 'Đồng Đồng Cửa', 'tam': [1, 2]}, {'ten': 'Đồng Cửa', 'tam': [3, 4]}]),
              ('2', [{'ten': 'Bãi Cửa Cửa', 'tam': [5, 6]}])]
    muc_xd = BDT._index_process_row(cac_to)
    assert muc_xd[1] is not None
    for q in ('dong cua', 'cua cua', 'ua', 'bai', 'khong co', ''):
        assert BDT._find_process_row_index(muc_xd, q) == BD.search_field_names(cac_to, q), q
    # fallback: 400 thửa × 3 từ riêng không lặp = 1.200 từ riêng > trần max(1024, 400//2) → quét thẳng
    gd1_la = {f'{i // 50 + 1}_{i % 50 + 1}': {'Tên chủ': f'Ten{i} Dem{i} Ho{i}', 'Thông tin chủ': '',
                                               'Mã loại đất': '', 'Diện tích': ''} for i in range(400)}
    dl_la = {'gd1': gd1_la, 'cap_nhat': {}, 'moc': ((4, 4), (0, None), (0, None, 0)), 'tdp': ''}
    BDT._CACHE_FIND.clear()
    ds_la, chi_tu_la = BDT._index_find(9, dl_la)
    assert chi_tu_la is None
    for q in ('ten12', 'dem7 ho7', 'khong co', ''):
        assert BDT._find_in_index((ds_la, chi_tu_la), q) == BD.search_by_owner(gd1_la, {}, q, BDT.MAX_OWNER_SEARCH), q


def test_do_tim_chu_duong_do_khop_ban_goc(monkeypatch):
    """Đường đo baseline tim-chu (#1340, do_tim_chu.py) khóa với BD.search_by_owner / BD.search_field_names trên chỉ mục tổng hợp
    cỡ S: _do_co tự khẳng định khớp mọi truy vấn cố định; lượt ấm thứ hai không dựng lại chỉ mục (đếm bằng counter
    qua _chi_muc_tim trả cùng đối tượng) và không đọc tờ nào."""
    from .do_tim_chu import TRUY_VAN, _do_co, _du_lieu
    kq = _do_co('S', 2)
    assert kq['thua'] == 300 and set(kq['truy_van']) == set(TRUY_VAN)
    assert kq['truy_van']['nguyen van']['tong'] == kq['truy_van']['nguyen van an']['tong']   # ngữ nghĩa chuỗi con
    assert kq['truy_van']['']['tong'] == 0
    dl, _ = _du_lieu('S')
    BDT._CACHE_FIND.clear()
    muc = BDT._index_find(9, dl)
    doc_that, dem = BDT.read_sheet, []
    monkeypatch.setattr(BDT, 'read_sheet', lambda *a: dem.append(a) or doc_that(*a))
    assert BDT._index_find(9, dl) is muc and not dem


def test_do_tim_chu_dem_sql_khoa():
    """Đếm SQL/lượt gõ tim-chu (#1340 giả thuyết 1) bằng phiên giả chạy qua mã thật: ấm admin 5 câu (xác thực 1 +
    GET địa bàn 1 + _moc 1 gộp ba bảng như cửa Rust + cac_bo 2; trước #1221/#1235 _moc là 3 câu nên ấm 7/8, lạnh 6),
    người thường 6 (thêm quyền địa bàn), lạnh dữ liệu ghép 4 (_moc 1 + 3 bảng), lạnh xứ đồng doc_to đúng số tờ của
    bộ giả (3; mỗi tờ chưa nhớ = 1 SQL). Thêm SQL vào đường nóng là test đỏ để cân nhắc có chủ đích, không lặng lẽ tăng."""
    from .do_tim_chu import dem_sql_tim_chu
    kq = dem_sql_tim_chu()
    assert (kq['am_admin'], kq['am_thuong'], kq['lanh_du_lieu'], kq['lanh_xu_dong_doc_to']) == (5, 6, 4, 3)


def test_tim_chu_duoi_nho_dem_khoa():
    """Đuổi nhớ đệm tim-chu (#1340 giả thuyết 5) khóa bằng đếm xác định qua mã thật + phiên giả (dem_duoi_nho):
    _CACHE_DL/_CACHE_FIND/_CACHE_XD giữ 4 mục LRU khóa theo địa bàn, không TTL. Vòng tròn đúng 4 địa bàn thì ấm hẳn từ
    vòng hai (SQL/lượt 6→3, không đọc tờ); 5–8 địa bàn vòng tròn thì mọi lượt lạnh cả ba nhớ (LRU vòng > sức chứa
    không trúng lần nào) — máy chủ nhiều xã đang gõ cùng lúc trả giá dựng lại mỗi lượt, đổi sức chứa là quyết định
    riêng có số này làm căn cứ. Địa bàn nóng xen kẽ địa bàn nguội không bị đuổi (trúng nhớ làm mới LRU cả ba nhớ).
    Một địa bàn sửa quy chủ 4 lần liên tiếp: 4 bản chỉ mục theo mốc của riêng nó chiếm hết _CACHE_FIND, địa bàn khác
    dựng lại chỉ mục dù dữ liệu ghép + xứ đồng còn ấm (SQL 3, không đọc tờ)."""
    from .do_tim_chu import dem_duoi_nho
    kq = dem_duoi_nho()
    assert kq['vong_4'] == {'luot': 12, 'sql': 48, 'doc_to': 12, 'lanh_dl': 4, 'lanh_tim': 4, 'lanh_xd': 4, 'am': 8}
    assert kq['vong_5'] == {'luot': 15, 'sql': 90, 'doc_to': 45, 'lanh_dl': 15, 'lanh_tim': 15, 'lanh_xd': 15, 'am': 0}
    assert kq['vong_8'] == {'luot': 24, 'sql': 144, 'doc_to': 72, 'lanh_dl': 24, 'lanh_tim': 24, 'lanh_xd': 24, 'am': 0}
    assert kq['nong']['lanh_dl'] == kq['nong']['lanh_tim'] == kq['nong']['lanh_xd'] == 9
    assert kq['nong']['sql'] == 72 and kq['nong']['am'] == 6
    assert kq['nong']['db1_lap'] == [(3, 0, False)] * 6       # địa bàn nóng: mọi lượt lặp ấm hẳn
    assert kq['sua'] == {'luot': 9, 'sql': 51, 'doc_to': 12, 'lanh_dl': 8, 'lanh_tim': 9, 'lanh_xd': 4, 'am': 0,
                         'tim_sau_sua': [1, 1, 1, 1]}


def test_du_lieu_nho_lru_khong_duoi_dia_ban_nong():
    """Dữ liệu ghép trúng nhớ phải làm mới LRU như lay_dl của cửa Rust + mọi nhớ đệm khác trong ban_do.py (#1340):
    địa bàn 1 dùng liên tục không bị đuổi khi địa bàn 5 vào nhớ; địa bàn 2 nguội nhất bị đuổi. Đếm SQL qua phiên
    giả: trúng = 1 câu (_moc), trượt = 4 câu (_moc + 3 bảng). Trước sửa, lượt trúng không move_to_end nên địa bàn
    nóng nhất (cất đầu tiên) bị đuổi trước — harness dem_duoi_nho đo lạnh dữ liệu ghép 11 lượt thay vì 9."""
    from types import SimpleNamespace

    from .do_tim_chu import _PhienGia
    cu = dict(BDT._CACHE_DL)
    try:
        BDT._CACHE_DL.clear()

        def goi(db_id):
            phien = _PhienGia(SimpleNamespace(id=db_id, ma=f'do{db_id}', cau_hinh={}))
            BDT.data(phien, db_id)
            return len(phien.ghi)

        assert [goi(db) for db in (1, 2, 3, 4)] == [4, 4, 4, 4]
        assert goi(1) == 1 and goi(5) == 4
        assert goi(1) == 1 and goi(2) == 4
        assert len(BDT._CACHE_DL) == BDT.MAX_DATA_CACHE
    finally:
        BDT._CACHE_DL.clear(); BDT._CACHE_DL.update(cu)


def test_sheet_drive_theo_tdp(tren_may_chu, may_khach, vao):
    admin, db_id, get = tren_may_chu
    kq = get('sheet-drive', tdp='Ngân Xuân')
    assert kq == {'tdp': 'Ngân Xuân', 'ten_file': 'TDP Ngân Xuân', 'quyen': 'sua', 'sua_duoc': True,
                  'url': 'https://docs.google.com/spreadsheets/d/1iXdlaLrjHU1CK_aQwtLLWZXFm7dPEC5B/edit'}
    # Mỏ Thổ cố ý không ánh xạ (Walter 26/12/2026): file Drive là của anh, hệ thống không ghi vào
    for tdp in ('Mỏ Thổ', 'Đức Liễn', 'TDP Lạ', ''):      # chưa ánh xạ / lạ / trống: rõ chưa có file, không 500
        assert get('sheet-drive', tdp=tdp) == {'tdp': tdp, 'ten_file': None, 'url': None, 'quyen': 'sua', 'sua_duoc': True}
    # #1675: quyền xem chỉ /view + không đồng bộ; quyền sửa /edit
    xem = vao('xem-sheet@gmail.com', quyen={db_id: 'xem'})
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/sheet-drive', params={'tdp': 'Ngân Xuân'}, headers=xem)
    assert r.status_code == 200 and r.json()['url'].endswith('/view') and r.json()['quyen'] == 'xem' and not r.json()['sua_duoc']
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ban-do/dong-bo-sheet',
                          json={'tdp': 'Ngân Xuân', 'che_do': 'thu'}, headers=xem).status_code == 403
    sua = vao('sua-sheet@gmail.com', quyen={db_id: 'sua'})
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/sheet-drive', params={'tdp': 'Ngân Xuân'}, headers=sua)
    assert r.json()['url'].endswith('/edit') and r.json()['sua_duoc']
    la = vao('la-sheet@gmail.com')
    assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/sheet-drive', params={'tdp': 'Mỏ Thổ'},
                         headers=la).status_code == 403
    assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/sheet-drive',
                         params={'tdp': 'Mỏ Thổ'}).status_code == 401


def test_nhieu_to_theo_bo(tren_may_chu):
    """Ô Phạm vi "Bộ …" (27/11/2026, người dùng: "cho phép xem toàn bộ tờ bản đồ theo bộ"): nhieu-to?bo= vẽ bản của bộ đó — theo bộ:
    các tờ của bộ; 2 cấp: tờ 2 cấp có bộ đó trong nguồn. Bộ là lớp chính của tờ (bộ chính / nguồn đầu) → như không có bo; bộ khác chỉ
    bản vẽ, cùng thửa với lớp so sánh của GET /to."""
    _, _, get = tren_may_chu
    ma = lambda d: sorted(f['properties']['ma_to_thua'] for f in d['chinh']['features'])   # noqa: E731
    # theo bộ: bộ chính = như cũ; bộ phụ = mọi tờ của bộ đó, thửa như lớp so sánh của tờ đó
    assert get('nhieu-to', so_to='1,25', bo='xa_moi') == get('nhieu-to', so_to='1,25')
    d = get('nhieu-to', so_to='5,6', bo='nam_gia_nn')
    assert [t['to'] for t in d['to']] == ['5', '6'] and {t['bo']['chinh']['ma'] for t in d['to']} == {'nam_gia_nn'}
    phu = get('to', so_to='5', bo_phu='nam_gia_nn')['phu']
    assert ma(d['to'][0]) == sorted(f['properties']['ma_to_thua'] for f in phu['features']) == ['5_1', '5_2']
    assert d['to'][1]['loi'] == ['Tờ 6 (Nam giả-NN): thiếu ranh tờ']
    assert get('nhieu-to', so_to='5,6', bo='nam_gia_nn') == d                                 # nhớ đệm: lần hai như lần một
    # 2 cấp: tờ 26 chỉ có ở Nam giả-NN (nguồn đầu) → như không có bo; tờ 25 bản Nam giả-NN chỉ bản vẽ
    hc = get('nhieu-to', so_to='26', cach='hai_cap', bo='nam_gia_nn')
    assert hc == get('nhieu-to', so_to='26', cach='hai_cap')
    d = get('nhieu-to', so_to='25', cach='hai_cap', bo='nam_gia_nn')['to'][0]
    assert d['bo']['chinh']['ma'] == 'nam_gia_nn' and d['cach'] == 'hai_cap' and ma(d) == ['25_1', '25_2']
    assert ma(get('nhieu-to', so_to='11', cach='hai_cap', bo='bac_gia')['to'][0]) == ['11_1', '11_2']


def test_nhieu_to_co_xu_dong_gon(tren_may_chu):
    """Lớp tất cả tờ (#1079): nhieu-to trả nhãn xứ đồng gọn (tên + tâm, ranh None) cho mọi tờ — trước đây bật "Hiện xứ đồng" ở phạm vi
    Cả xã/thôn/bộ chỉ tờ đang mở (GET /to) có nhãn. Cùng nguồn với GET /to: lớp đã xuất lại, không thì tính từ tên trong thửa."""
    _, _, get = tren_may_chu
    d = get('nhieu-to', so_to='1,25')['to']
    assert d[0]['xu_dong'] == []                                                    # tờ 1: không lớp, thửa không mang tên xứ đồng
    assert d[1]['xu_dong'] == [{'ten': 'Đồng Cửa Giả', 'tam': [106.1, 21.23], 'ranh': None}]
    assert get('nhieu-to', so_to='1,25') == get('nhieu-to', so_to='1,25')          # nhớ đệm giữ nguyên xứ đồng
    # bản vẽ của bộ khác (2 cấp, bo=) cũng có xứ đồng của chính bản vẽ đó
    assert get('nhieu-to', so_to='25', cach='hai_cap', bo='nam_gia_nn')['to'][0]['xu_dong'] == []
    # _xu_dong_gon: bỏ đa giác ranh của lớp đã xuất lại; tờ cũ tính nhãn từ tên trong thửa; mục lạ bị bỏ
    from core import ban_do as BD2
    tj = {'xu_dong': [{'ten': 'Đồng Cửa', 'tam': [106.1, 21.23], 'ranh': [[106.0, 21.2], [106.2, 21.2], [106.2, 21.3]]}, {'la': 1}, 'x']}
    assert BDT._process_compact_row(BD2, tj) == [{'ten': 'Đồng Cửa', 'tam': [106.1, 21.23], 'ranh': None}]
    tj_cu = {'thua': [{'tam': (106.05, 21.25), 'dien_tich_tinh': 100, 'ghi_chu': 'xứ đồng Năm Sống', 'chu': '', 'dia_chi': ''}]}
    assert BDT._process_compact_row(BD2, tj_cu) == [{'ten': 'xứ đồng Năm Sống', 'tam': (106.05, 21.25), 'ranh': None}]


@pytest.mark.parametrize('duong, tham', [('to', {'so_to': '99'}), ('to', {'so_to': '1', 'bo_phu': 'xa_moi'}), ('to', {'so_to': '1', 'bo_phu': '..'}),
                                         ('to', {'so_to': '1', 'cach': 'la'}), ('nhieu-to', {'so_to': '5'}), ('nhieu-to', {'so_to': ','.join(['1'] * 41)}),
                                         ('nhieu-to', {'so_to': '1', 'bo': 'nam_gia_nn'}), ('nhieu-to', {'so_to': '1', 'bo': 'khong'}),
                                         ('nhieu-to', {'so_to': '11', 'cach': 'hai_cap', 'bo': 'nam_gia_nn'}),
                                         ('nhieu-to', {'so_to': '1', 'bo': 'sau_quy_hoach'}),
                                         ('can-quy-chu', {'cach': 'la'})])
def test_dinh_danh_sai_422(tren_may_chu, may_khach, duong, tham):
    admin, db_id, _ = tren_may_chu
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', params=tham, headers=admin)
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'


def test_quyen_doc_va_ghi(tren_may_chu, may_khach, vao, phien):
    admin, db_id, _ = tren_may_chu
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    la = vao('la@gmail.com')
    for duong in ('tong-quan', 'to?so_to=1', 'nhieu-to?so_to=1', 'can-quy-chu', 'tim-chu?q=a'):
        assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', headers=xem).status_code == 200, duong
        assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', headers=la).status_code == 403, duong
        assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}').status_code == 401, duong
    assert may_khach.get('/api/v1/dia-ban/999999/ban-do/tong-quan', headers=admin).status_code == 404
    for method, duong, than in (('PUT', 'bo', {'chinh': None, 'bo': []}), ('POST', 'to-khac', {'theo_bo': {}}),
                                ('PUT', 'phan-loai', {'tdp': [], 'quy_chu': {}})):
        assert may_khach.request(method, f'/api/v1/nhap/dia-ban/{db_id}/ban-do/{duong}', json=than, headers=xem).status_code == 403, duong
    assert phien.execute(select(func.count()).select_from(M.MapSet)).scalar() == 5


def test_day_lai_chi_tai_to_doi_bo_va_to_bo_di_bi_xoa(tren_may_chu, ban_do_gia, tmp_path, may_khach, phien):
    admin, db_id, get = tren_may_chu
    da_in = _day(may_khach, admin, tmp_path)
    assert any('tải 0 tờ' in s and '6 tờ không đổi' in s for s in da_in), da_in
    _ghi_to(ban_do_gia, 'xa_moi', 1, [_thua(1, 0, chu='Chủ Bản Vẽ Mới')])
    (ban_do_gia.map_set_folder('bac_gia')['JSON'] / '1.json').unlink()
    BD.delete_set('nam_gia_nn')
    da_in = _day(may_khach, admin, tmp_path)
    assert any('tải 1 tờ' in s for s in da_in), da_in
    tq = get('tong-quan')
    assert [(b['ma'], b['so_to']) for b in tq['bo']['ds']] == [('nam_gia_o', 1), ('xa_moi', 2), ('bac_gia', 0), ('sau_quy_hoach', 0)]
    assert [f['properties']['chu'] for f in get('to', so_to='1')['chinh']['features']] == ['Chủ Giả Một']        # Bước 1 trước bản vẽ
    assert phien.execute(select(func.count()).select_from(M.MapSheet)).scalar() == 3
    # nguồn tờ (.dgn, lúc đọc) đi kèm tờ tải lên — bảng file .dgn của trang Quản trị → Bộ bản đồ trên máy chủ dùng
    goc = dict(phien.execute(select(M.MapSheet.so_to, M.MapSheet.goc)).all())
    assert goc['1'] == {'nguon': 'DC1.dgn', 'xuat_luc': '2026-10-24T08:00:00', 'sha_nguon': '', 'loi': ''}
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ban_do')).scalars().all()
    assert nk and all(n.nguoi_dung_id for n in nk)


def test_to_sai_bi_tu_choi(tren_may_chu, may_khach):
    admin, db_id, _ = tren_may_chu
    sha, nen = BDT.pack_sheet({'to': 1, 'thua': []})
    duong = f'/api/v1/nhap/dia-ban/{db_id}/ban-do/to'

    def gui(**kw):
        return may_khach.put(duong, json={'to': [{'bo': 'xa_moi', 'so_to': '1', 'sha256': sha, 'noi_dung': base64.b64encode(nen).decode(), **kw}]},
                             headers=admin)
    assert gui(sha256='0' * 64).json()['ma'] == 'sai_sha256'
    assert gui(noi_dung=base64.b64encode(b'khong phai gzip').decode()).status_code == 422
    assert gui(noi_dung='@@').status_code == 422
    assert gui(noi_dung=base64.b64encode(gzip.compress(b'[1, 2]')).decode()).status_code == 422
    assert gui(bo='bo_khong_co').status_code == 404
    assert gui().json() == {'them': 0, 'sua': 1, 'khong_doi': 0, 'canh_bao_nham_so_thua': {'so': 0, 'ds': []}} and gui().json()['khong_doi'] == 1
    assert may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ban-do/bo', headers=admin,
                         json={'chinh': 'x', 'bo': [{'ma': 'y', 'ten': 'Y', 'mau': '#000'}]}).status_code == 422


def test_dong_goi_to_gon_va_on_dinh():
    """Không cần CSDL: tờ gọn bỏ khóa trang không dùng, cùng tờ cùng bytes / sha256, mở lại đúng."""
    tj = {'to': 81, 'nguon': 'DC81.dgn', 'xuat_luc': 'x', 'thong_ke': {'a': 1}, 'loi': '', 'thua': [{**_thua(1, 0), 'la': 1}]}
    sha, nen = BDT.pack_sheet(tj)
    assert (sha, nen) == BDT.pack_sheet(json.loads(json.dumps(tj)))
    sha2, gon = BDT.unpack_sheet(nen)
    assert sha2 == sha and set(gon) == {'to', 'loi', 'thua', 'xu_dong'} and 'la' not in gon['thua'][0] and gon['thua'][0]['so_thua'] == 1
    with pytest.raises(ValueError):
        BDT.unpack_sheet(b'abc')


def test_hau_kiem_nham_so_thua_trong_to():
    """Không cần CSDL (#1115): mẫu Hồng Thái tờ 27 = tờ 345 — đa giác 473,5 m² gán 246, phân loại chỉ có 345_249 cùng diện tích
    (cột Diện tích dấu phẩy) → cảnh báo; so_thua đã khớp phân loại / diện tích lệch / so_khac không có trong phân loại → không."""
    pl = {'345_249': {'Diện tích': '473,5'}}
    thua = [{**_thua(246, 0), 'so_khac': [249], 'dien_tich': 473.5}]
    assert BDT.parcel_number_mismatch_inside_sheet('hong_thai', '345', '27', thua, pl) == [
        {'bo': 'hong_thai', 'to': '345', 'to_bo': '27', 'so_thua': 246, 'so_khac': 249, 'dien_tich': 473.5}]
    assert BDT.parcel_number_mismatch_inside_sheet('hong_thai', '345', '27', thua, {**pl, '345_246': {'Diện tích': '100'}}) == []
    assert BDT.parcel_number_mismatch_inside_sheet('hong_thai', '345', '27', [{**thua[0], 'dien_tich': 200.0}], pl) == []
    assert BDT.parcel_number_mismatch_inside_sheet('hong_thai', '345', '27', [{**thua[0], 'so_khac': [250]}], pl) == []
    # lệch trong ngưỡng 1 m² vẫn khớp; so_khac lặp / bằng so_thua không nhân đôi cảnh báo
    assert len(BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'so_khac': [246, 249, 249], 'dien_tich': 474.4}], pl)) == 1
    # không diện tích nhãn: đối chiếu diện tích tính từ hình học; cả hai cùng thiếu/lệch thì không cảnh báo
    khong_nhan = {**thua[0], 'dien_tich': None, 'dien_tich_tinh': 473.5}
    assert BDT.parcel_number_mismatch_inside_sheet('hong_thai', '345', '27', [khong_nhan], pl)[0]['dien_tich'] == 473.5
    assert BDT.parcel_number_mismatch_inside_sheet('hong_thai', '345', '27', [{**khong_nhan, 'dien_tich_tinh': 200.0}], pl) == []
    assert BDT.parcel_number_mismatch_inside_sheet('hong_thai', '345', '27', [{**khong_nhan, 'dien_tich_tinh': None}], pl) == []
    # diện tích nhãn không hợp lệ (0) cũng coi như không có nhãn → đối chiếu dien_tich_tinh;
    # nhãn hợp lệ thì nhãn thắng: nhãn lệch mà diện tích tính khớp vẫn không cảnh báo
    assert len(BDT.parcel_number_mismatch_inside_sheet('hong_thai', '345', '27', [{**khong_nhan, 'dien_tich': 0}], pl)) == 1
    assert BDT.parcel_number_mismatch_inside_sheet('hong_thai', '345', '27', [{**khong_nhan, 'dien_tich': 200.0}], pl) == []
    # biên ngưỡng (parity bản Rust nhap_hau_kiem.rs::bien_nguong_va_dang_so): lệch đúng 1 m² khớp, lệch 1,1 m² ở thửa nhỏ
    # (1 % chỉ 0,5 m²) không; lệch đúng 1 % của diện tích lớn hơn khớp, quá 1 % không
    assert len(BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'dien_tich': 474.5}], pl)) == 1
    assert BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'dien_tich': 50.0}], {'345_249': {'Diện tích': '48,9'}}) == []
    assert len(BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'dien_tich': 990.0}], {'345_249': {'Diện tích': '1000'}})) == 1
    assert BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'dien_tich': 989.0}], {'345_249': {'Diện tích': '1000'}}) == []
    # nhãn "0" không phải số thửa thật (Minh Đức 278_0 → 276): so_thua 0 không có trong phân loại vẫn cảnh báo theo so_khac
    assert BDT.parcel_number_mismatch_inside_sheet('minh_duc', '278', '48', [{**_thua(0, 0), 'so_khac': [276], 'dien_tich': 212.0}],
                                     {'278_276': {'Diện tích': '212'}})[0]['so_thua'] == 0
    # dạng số: so_thua/so_khac chữ số / float nguyên đọc được và khử trùng; bool / float lẻ thì bỏ qua đa giác / số đó
    assert len(BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'so_thua': '246', 'so_khac': ['249', 249.0, True]}], pl)) == 1
    assert BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'so_thua': True}], pl) == []
    assert BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'so_thua': 246.5}], pl) == []
    # hai so_khac cùng khớp phân loại + diện tích → hai dòng (không gộp mất một số đúng ứng viên)
    hai = BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'so_khac': [249, 250]}],
                                    {**pl, '345_250': {'Diện tích': '473,5'}})
    assert [d['so_khac'] for d in hai] == [249, 250]
    # diện tích chữ kiểu Việt có dấu chấm nghìn; gạch dưới không phải số hợp lệ (không lặng lẽ đọc thành 1234,5)
    assert BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'dien_tich': '1.234,5', 'dien_tich_tinh': None}],
                                     {'345_249': {'Diện tích': '1234,5'}})[0]['dien_tich'] == 1234.5
    assert BDT.parcel_number_mismatch_inside_sheet('b', '345', '27', [{**thua[0], 'dien_tich': '1_234,5', 'dien_tich_tinh': None}],
                                     {'345_249': {'Diện tích': '1234,5'}}) == []
    # số tờ có số 0 đầu / đuôi .0 chuẩn hóa như mã tờ-thửa của Bước 1
    assert len(BDT.parcel_number_mismatch_inside_sheet('b', '0345', '27', thua, pl)) == 1
    assert len(BDT.parcel_number_mismatch_inside_sheet('b', '345.0', '27', thua, pl)) == 1


def test_day_len_hau_kiem_nham_so_thua_canh_bao(tren_may_chu, ban_do_gia, tmp_path, may_khach, phien):
    """#1115: tờ 5 bộ Nam Giả-Ở (tờ 2 cấp 25, nguồn đầu) đa giác gán 99, so_khac 2 khớp phân loại 25_2 + diện tích 100 → day_len in
    cảnh báo, nhật ký day_len mang danh sách; import vẫn xong (chỉ cảnh báo, không chặn)."""
    admin, db_id, _ = tren_may_chu
    _ghi_to(ban_do_gia, 'nam_gia_o', 5, [{**_thua(99, 0), 'so_khac': [2]}, _thua(3, 40, chu='')])
    da_in = _day(may_khach, admin, tmp_path)
    assert any('hậu kiểm nhầm số thửa: 1 đa giác' in s for s in da_in), da_in
    assert any('tờ 25 (bộ nam_gia_o tờ 5): đang gán thửa 99, số khớp phân loại + diện tích 2 (100.0 m²)' in s for s in da_in), da_in
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ban_do', M.AuditLog.hanh_dong == 'day_len')).scalars().all()
    assert any((n.sau or {}).get('canh_bao_nham_so_thua', {}).get('so') == 1 for n in nk), [n.sau for n in nk]


def test_day_len_kiem_nham_so_thua_dry_run_chi_doc_may(ban_do_gia, tmp_path, capsys):
    """#1115: --kiem-nham-so-thua dry-run chỉ đọc file máy này (không --may-chu, không phiên, không CSDL): tờ 5 bộ Nam Giả-Ở
    (tờ 2 cấp 25) gán 99 / so_khac 2 khớp phân loại → checklist theo tờ kèm nguồn .dgn, mã thoát 1; tờ lớp chính mang 'loi'
    (kiểu Bích Động tờ 100) cũng vào checklist dù không mẫu khớp; đọc lại .dgn xong (tờ sạch) → mã thoát 0."""
    _ghi_to(ban_do_gia, 'nam_gia_o', 5, [{**_thua(99, 0), 'so_khac': [2]}, _thua(3, 40, chu='')])
    _ghi_to(ban_do_gia, 'xa_moi', 1, [_thua(1, 0), _thua(2, 20)], loi='183/194 đa giác cùng số thửa 19')
    kq = BDT.check_parcel_number_mismatch_machine(tmp_path, 't/p')
    assert kq['so'] == 1 and kq['so_phan_loai'] == 4 and kq['loi'] == []
    assert [(t['bo'], t['to'], t['to_bo'], t['nguon'], len(t['ds'])) for t in kq['theo_to']] == [
        ('xa_moi', '1', '1', 'DC1.dgn', 0), ('nam_gia_o', '25', '5', 'DC5.dgn', 1), ('nam_gia_nn', '26', '6', 'DC6.dgn', 0)]
    assert day_len.main(['t/p', '--goc', str(tmp_path), '--kiem-nham-so-thua']) == 1
    ra = capsys.readouterr().out
    assert 'dry-run, chỉ đọc máy này — không đẩy, không sửa CSDL' in ra
    assert '☐ tờ 25 (bộ nam_gia_o tờ 5, nguồn DC5.dgn): 1 mẫu nghi nhầm' in ra
    assert 'đang gán thửa 99, số khớp phân loại + diện tích 2 (100.0 m²)' in ra
    assert 'tờ đang lỗi: 183/194 đa giác cùng số thửa 19' in ra
    # đọc lại .dgn xong: tờ 5 gán đúng 2, tờ 1 hết lỗi → sạch, mã thoát 0
    _ghi_to(ban_do_gia, 'nam_gia_o', 5, [_thua(2, 0, chu=''), _thua(3, 40, chu='')])
    _ghi_to(ban_do_gia, 'xa_moi', 1, [_thua(1, 0), _thua(2, 20)])
    _ghi_to(ban_do_gia, 'nam_gia_nn', 6, [_thua(1, 0)])
    assert day_len.main(['t/p', '--goc', str(tmp_path), '--kiem-nham-so-thua']) == 0
    assert 'không mẫu nghi nhầm' in capsys.readouterr().out
    # thiếu --may-chu mà không có cờ dry-run thì argparse báo lỗi, không lặng lẽ chạy
    with pytest.raises(SystemExit):
        day_len.main(['t/p', '--goc', str(tmp_path)])


def test_checklist_nham_so_thua_csv_bien():
    """#1115: CSV checklist từ kết quả dry-run — cột tờ/thửa/cảnh báo/hành động rõ ràng; rỗng chỉ tiêu đề; trùng hệt gộp một dòng
    (Số mẫu gộp đếm đủ, khác diện tích vẫn dòng riêng); thứ tự ổn định bất kể đầu vào xáo trộn; nguồn/lỗi chứa dấu phẩy, ngoặc
    kép, xuống dòng được quote đúng, ô bắt đầu bằng = bị trung hòa công thức; tờ mang lỗi không mẫu vẫn một dòng đọc lại toàn bộ."""
    tieu_de = [nhan for _, nhan in BDT.COLUMN_CHECKLIST_PARCEL_NUMBER_MISMATCH]
    assert BDT.checklist_parcel_number_mismatch_csv({'so': 0, 'ds': [], 'theo_to': [], 'loi': []}, 'bac_ninh/viet_yen') == \
        '\ufeff' + ','.join(tieu_de) + '\r\n'
    mau = {'bo': 'hong_thai', 'to': '345', 'to_bo': '27', 'so_thua': 246, 'so_khac': 249, 'dien_tich': 473.5}
    kq = {'so': 4, 'loi': ['tờ 9 hỏng: "x", y', 'tờ 9 hỏng: "x", y'],
          'theo_to': [   # cố ý xáo trộn: tờ 100 trước tờ 345, mẫu lớn trước mẫu nhỏ
              {'bo': 'bich_dong', 'to': '100', 'to_bo': '100', 'nguon': 'dc100-19.dgn',
               'loi_to': '=183/194 đa giác cùng số thửa 19', 'ds': []},
              {'bo': 'hong_thai', 'to': '345', 'to_bo': '27', 'nguon': 'DC27, "345".DGN\nbản sao', 'loi_to': '',
               'ds': [{**mau, 'so_thua': 419, 'so_khac': 475, 'dien_tich': 117.5}, mau, dict(mau),
                      {**mau, 'dien_tich': 474.0}]}]}
    van_ban = BDT.checklist_parcel_number_mismatch_csv(kq, 'bac_ninh/viet_yen')
    assert van_ban.startswith('\ufeff') and '\r\n' in van_ban
    dong = list(csv.DictReader(io.StringIO(van_ban.lstrip('\ufeff'))))
    assert list(dong[0]) == tieu_de
    # không đối chiếu được đứng đầu (trùng gộp), rồi tờ 100 mang lỗi, rồi tờ 345 theo thửa/diện tích tăng dần
    assert [(d['Loại cảnh báo'], d['Tờ hiện'], d['Thửa đang gán'], d['Số mẫu gộp']) for d in dong] == [
        ('Không đối chiếu được', '', '', '2'), ('Tờ mang lỗi', '100', '', '1'),
        ('Mẫu nghi nhầm số thửa', '345', '246', '2'), ('Mẫu nghi nhầm số thửa', '345', '246', '1'),
        ('Mẫu nghi nhầm số thửa', '345', '419', '1')]
    assert dong[0]['Cảnh báo'] == 'tờ 9 hỏng: "x", y' and 'chạy lại dry-run' in dong[0]['Hành động đọc lại']
    assert dong[1]['Lỗi tờ'] == "'=183/194 đa giác cùng số thửa 19"   # trung hòa công thức, không chạy khi mở Excel
    assert 'Đọc lại toàn bộ .dgn' in dong[1]['Hành động đọc lại'] and dong[1]['Nguồn .dgn'] == 'dc100-19.dgn'
    d345 = dong[2]
    assert (d345['Địa bàn'], d345['Bộ bản đồ'], d345['Tờ trong bộ'], d345['Số khớp phân loại'],
            d345['Mã tờ-thửa đang gán'], d345['Mã tờ-thửa khớp phân loại'], d345['Diện tích đối chiếu (m²)']) == \
        ('bac_ninh/viet_yen', 'hong_thai', '27', '249', '345_246', '345_249', '473.5')
    assert d345['Nguồn .dgn'] == 'DC27, "345".DGN\nbản sao'           # escaping phẩy/ngoặc kép/xuống dòng đọc lại nguyên văn
    assert d345['Đã đọc lại (điền tay)'] == '' and d345['Ghi chú kiểm tra (điền tay)'] == ''
    assert sum(int(d['Số mẫu gộp']) for d in dong if d['Loại cảnh báo'] == 'Mẫu nghi nhầm số thửa') == kq['so']
    # đầu vào đảo thứ tự vẫn ra đúng một văn bản (thứ tự ổn định)
    kq_dao = {**kq, 'loi': list(reversed(kq['loi'])),
              'theo_to': [{**t, 'ds': list(reversed(t['ds']))} for t in reversed(kq['theo_to'])]}
    assert BDT.checklist_parcel_number_mismatch_csv(kq_dao, 'bac_ninh/viet_yen') == van_ban


def test_day_len_kiem_nham_so_thua_xuat_csv(ban_do_gia, tmp_path, capsys):
    """#1115: --kiem-nham-so-thua --xuat-csv ghi checklist CSV (tạo thư mục cha, ghi đè) mà mã thoát vẫn theo dry-run — còn mẫu 1,
    đọc lại sạch 0 và file chỉ còn tiêu đề; --xuat-csv không kèm cờ dry-run thì argparse lỗi; không ghi được file thì mã thoát 1
    dù sạch, không lặng lẽ báo xong."""
    _ghi_to(ban_do_gia, 'nam_gia_o', 5, [{**_thua(99, 0), 'so_khac': [2]}, _thua(3, 40, chu='')])
    _ghi_to(ban_do_gia, 'xa_moi', 1, [_thua(1, 0), _thua(2, 20)], loi='183/194 đa giác cùng số thửa 19')
    tep = tmp_path / 'checklist' / 'nham-so-thua-1115.csv'
    assert day_len.main(['t/p', '--goc', str(tmp_path), '--kiem-nham-so-thua', '--xuat-csv', str(tep)]) == 1
    assert '✓ checklist CSV:' in capsys.readouterr().out
    dong = list(csv.DictReader(io.StringIO(tep.read_text(encoding='utf-8-sig'))))
    assert [(d['Tờ hiện'], d['Loại cảnh báo'], d['Mã tờ-thửa đang gán'], d['Mã tờ-thửa khớp phân loại']) for d in dong] == [
        ('1', 'Tờ mang lỗi', '', ''), ('25', 'Mẫu nghi nhầm số thửa', '25_99', '25_2'), ('26', 'Tờ mang lỗi', '', '')]
    assert dong[1]['Nguồn .dgn'] == 'DC5.dgn' and 'Đọc lại .dgn tờ này' in dong[1]['Hành động đọc lại']
    # đọc lại xong: sạch → mã 0, file ghi đè chỉ còn tiêu đề
    _ghi_to(ban_do_gia, 'nam_gia_o', 5, [_thua(2, 0, chu=''), _thua(3, 40, chu='')])
    _ghi_to(ban_do_gia, 'xa_moi', 1, [_thua(1, 0), _thua(2, 20)])
    _ghi_to(ban_do_gia, 'nam_gia_nn', 6, [_thua(1, 0)])
    assert day_len.main(['t/p', '--goc', str(tmp_path), '--kiem-nham-so-thua', '--xuat-csv', str(tep)]) == 0
    assert list(csv.DictReader(io.StringIO(tep.read_text(encoding='utf-8-sig')))) == []
    # cờ CSV đứng một mình không được lặng lẽ đẩy / chạy gì
    with pytest.raises(SystemExit):
        day_len.main(['t/p', '--goc', str(tmp_path), '--xuat-csv', str(tep)])
    # đường dẫn là thư mục: không ghi được → mã 1 dù dry-run sạch
    assert day_len.main(['t/p', '--goc', str(tmp_path), '--kiem-nham-so-thua', '--xuat-csv', str(tmp_path)]) == 1
    assert 'không ghi được' in capsys.readouterr().out


def test_so_sanh_checklist_nham_so_thua_truoc_sau():
    """#1115: đối chiếu checklist trước–sau đọc lại .dgn — hết/còn/mới theo trọng số Số mẫu gộp, hai cột điền tay và tiền tố
    trung hòa công thức không làm lệch khóa; file không phải checklist thì ValueError, không so nhầm."""
    mau = {'bo': 'bo_gia', 'to': '900', 'to_bo': '9', 'so_thua': 11, 'so_khac': 12, 'dien_tich': 100.0}
    kq_cu = {'so': 3, 'loi': [], 'theo_to': [
        {'bo': 'bo_gia', 'to': '900', 'to_bo': '9', 'nguon': '=nguon.dgn', 'loi_to': '', 'ds': [mau, dict(mau),
         {**mau, 'so_thua': 13, 'so_khac': 14}]}]}
    cu = BDT.read_checklist_parcel_number_mismatch_csv(BDT.checklist_parcel_number_mismatch_csv(kq_cu, 't/p'))
    for d in cu:
        d['da_doc_lai'] = 'x'          # cột điền tay không tính vào khóa so sánh
    kq_moi = {'so': 2, 'loi': [], 'theo_to': [
        {'bo': 'bo_gia', 'to': '900', 'to_bo': '9', 'nguon': '=nguon.dgn', 'loi_to': '', 'ds': [mau,
         {**mau, 'so_thua': 15, 'so_khac': 16}]}]}
    ss = BDT.compare_checklist_parcel_number_mismatch(cu, BDT.mismatch_checklist_row_parcel_number(kq_moi, 't/p'))
    assert [(d['so_thua_dang_gan'], n) for d, n in ss['het']] == [('11', 1), ('13', 1)]
    assert [(d['so_thua_dang_gan'], n) for d, n in ss['con']] == [('11', 1)]
    assert [(d['so_thua_dang_gan'], n) for d, n in ss['moi']] == [('15', 1)]
    with pytest.raises(ValueError):
        BDT.read_checklist_parcel_number_mismatch_csv('a,b\r\n1,2\r\n')


def test_day_len_kiem_nham_so_thua_so_sanh_csv(ban_do_gia, tmp_path, capsys):
    """#1115: --so-sanh-csv đối chiếu dry-run lượt này với checklist lượt trước — đọc lại xong sạch thì đã hết đủ mẫu, mã 0;
    file cũ hỏng thì mã 1 dù sạch; cờ đứng một mình thì argparse lỗi."""
    _ghi_to(ban_do_gia, 'nam_gia_o', 5, [{**_thua(99, 0), 'so_khac': [2]}, _thua(3, 40, chu='')])
    tep = tmp_path / 'checklist-truoc.csv'
    assert day_len.main(['t/p', '--goc', str(tmp_path), '--kiem-nham-so-thua', '--xuat-csv', str(tep)]) == 1
    capsys.readouterr()
    _ghi_to(ban_do_gia, 'nam_gia_o', 5, [_thua(2, 0, chu=''), _thua(3, 40, chu='')])
    _ghi_to(ban_do_gia, 'xa_moi', 1, [_thua(1, 0), _thua(2, 20)])
    _ghi_to(ban_do_gia, 'nam_gia_nn', 6, [_thua(1, 0)])
    assert day_len.main(['t/p', '--goc', str(tmp_path), '--kiem-nham-so-thua', '--so-sanh-csv', str(tep)]) == 0
    ra = capsys.readouterr().out
    assert 'đã hết 2 mẫu, còn 0 mẫu, mới phát sinh 0 mẫu' in ra, ra
    tep.write_text('khong,phai,checklist\n', encoding='utf-8')
    assert day_len.main(['t/p', '--goc', str(tmp_path), '--kiem-nham-so-thua', '--so-sanh-csv', str(tep)]) == 1
    assert 'không đọc được' in capsys.readouterr().out
    with pytest.raises(SystemExit):
        day_len.main(['t/p', '--goc', str(tmp_path), '--so-sanh-csv', str(tep)])


# ------------------------------------------------------------------------------------------------ quy chủ trên máy chủ (16/11/2026)
def _the_tt(may_khach, h, db_id, **tham):
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/thua', params=tham, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _luu_tt(may_khach, h, db_id, the, khoa=None, cach='', **o):
    hh = {**h, **({'Idempotency-Key': khoa} if khoa else {})}
    return may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/quy-chu', headers=hh,
                         json={'so_to': the['to'], 'ma': the['ma'], 'gia_tri': {**the['o'], **o}, 'goc': the['o'], 'cach': cach})


def test_the_thua_va_quy_chu_ghi_nhat_ky_su_kien(tren_may_chu, may_khach, vao, phien):
    admin, db_id, get = tren_may_chu
    for tham in ({'so_to': '1', 'ma': '1_1'}, {'so_to': '25', 'ma': '25_3', 'cach': 'hai_cap'}, {'so_to': '1', 'ma': '1_2'}):
        a = _the_tt(may_khach, admin, db_id, **tham)
        assert a['che_do'] == 'trung_tam' and a['ghi_nen'] is None and a['sua_boi'] == ''
    sua = vao('sua@gmail.com', quyen={db_id: 'sua'})
    the = _the_tt(may_khach, sua, db_id, so_to='25', ma='25_2', cach='hai_cap')
    assert the['o'] == {'chu': '', 'ghi_chu': ''} and not the['ly_do']
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/quy-chu', headers=sua,
                      json={'so_to': '25', 'ma': '25_2', 'cach': 'hai_cap', 'gia_tri': {'chu': '  Chủ Máy Chủ  '}, 'goc': the['o']})
    assert r.status_code == 200, r.text
    kq = r.json()
    assert kq['da_luu'] == ['Tên chủ'] and kq['the']['o']['chu'] == 'Chủ Máy Chủ' and kq['the']['sua_boi'] == 'sua'
    assert kq['thua']['chu'] == 'Chủ Máy Chủ' and kq['thua']['da_cap_nhat'] and kq['the']['sua_luc']
    # mọi lượt đọc thấy ngay: tờ, lớp tất cả tờ, Cần quy chủ, tìm theo tên
    p = {f['properties']['ma_to_thua']: f['properties'] for f in get('to', so_to='25', cach='hai_cap')['chinh']['features']}
    assert p['25_2']['chu'] == 'Chủ Máy Chủ'
    assert [x for x in get('can-quy-chu', cach='hai_cap')['ds'] if x['ma'] == '25_2'][0]['da_quy_chu']
    assert [x['ma'] for x in get('tim-chu', q='chu may chu')['ds']] == ['25_2']
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'quy_chu')).scalars().all()
    assert [(n.doi_tuong_id, n.truoc, n.sau) for n in nk] == [('25_2', {'Tên chủ': ''}, {'Tên chủ': 'Chủ Máy Chủ'})]
    sk = phien.execute(select(M.Event).where(M.Event.doi_tuong == 'quy_chu')).scalars().all()
    assert [(s.dia_ban_id, s.du_lieu) for s in sk] == [(db_id, {'ma': '25_2', 'cot': ['Tên chủ']})]
    # không đổi ô nào: không ghi
    assert _luu_tt(may_khach, sua, db_id, kq['the'], cach='hai_cap').json()['da_luu'] == []


def test_quy_chu_xung_dot_gui_trung_va_quyen(tren_may_chu, may_khach, vao, phien):
    admin, db_id, _ = tren_may_chu
    a, b = vao('a@gmail.com', quyen={db_id: 'sua'}), vao('b@gmail.com', quyen={db_id: 'sua'})
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    the_a = _the_tt(may_khach, a, db_id, so_to='1', ma='1_1')
    the_b = _the_tt(may_khach, b, db_id, so_to='1', ma='1_1')
    assert _luu_tt(may_khach, b, db_id, the_b, chu='Tên Của B').status_code == 200
    r = _luu_tt(may_khach, a, db_id, the_a, chu='Tên Của A')            # A mở thẻ trước B lưu → không đè
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi'
    assert r.json()['xung_dot'] == [{'o': 'chu', 'cot': 'Tên chủ', 'hien_tai': 'Tên Của B'}] and r.json()['the']['o']['chu'] == 'Tên Của B'
    assert _luu_tt(may_khach, a, db_id, the_a, ghi_chu='ghi chú A').status_code == 200   # ô khác thì được (giá trị lúc mở vẫn đúng)
    # gửi lại cùng Idempotency-Key: một lần ghi, phản hồi cũ
    the = _the_tt(may_khach, a, db_id, so_to='11', ma='11_1', cach='hai_cap')
    r1, r2 = (_luu_tt(may_khach, a, db_id, the, khoa='k-quy-chu-1', cach='hai_cap', chu='Lặp Lại') for _ in range(2))
    assert r1.status_code == r2.status_code == 200 and r2.headers.get('Idempotent-Replayed') == 'true' and r1.json() == r2.json()
    assert phien.execute(select(func.count()).select_from(M.AuditLog).where(M.AuditLog.doi_tuong_id == '11_1')).scalar() == 1
    dong = phien.execute(select(M.OwnerAssignmentEdit).where(M.OwnerAssignmentEdit.ma_to_thua == '1_1')).scalar_one()
    assert dong.phien_ban == 2 and dong.gia_tri['Tên chủ'] == 'Tên Của B' and dong.gia_tri['Ghi chú'] == 'ghi chú A'
    # quyền xem: đọc thẻ được, lưu thì 403; ô lạ / thửa không có trên tờ → 422
    assert _luu_tt(may_khach, xem, db_id, _the_tt(may_khach, xem, db_id, so_to='1', ma='1_1'), chu='x').status_code == 403
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/quy-chu', headers=a, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'Loại đất': 'x'}, 'goc': {}})
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/quy-chu', headers=a, json={'so_to': '1', 'ma': '1_9', 'gia_tri': {'chu': 'x'}, 'goc': {}})
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'           # thửa không có trên tờ


def test_quy_chu_ngoai_danh_sach(tren_may_chu, ban_do_gia, tmp_path, may_khach, vao, phien):
    """18/11/2026: thửa không có trong Bước 1 (1_2) quy chủ được — tên chỉ để nhận diện: quy_chu_sua mang Sheet = NGOAI_DS; nhãn / tìm theo
    tên thấy, trạng thái và Cần quy chủ, Tiến độ (ghep_quy_chu) không đổi; day_len kéo về nhật ký máy với dấu đó, không áp file phân loại;
    tên gõ trên máy cũng lên máy chủ; thửa vào danh sách rồi quy chủ thật thì bỏ tên nhận diện cũ."""
    admin, db_id, get = tren_may_chu
    sua = vao('sua@gmail.com', quyen={db_id: 'sua'})
    qc_truoc = get('can-quy-chu')
    the = _the_tt(may_khach, sua, db_id, so_to='1', ma='1_2')
    assert the['ngoai_ds'] and not the['ly_do'] and the['o'] == {'chu': '', 'ghi_chu': ''}
    r = _luu_tt(may_khach, sua, db_id, the, chu='Tên Nhận Diện')
    assert r.status_code == 200, r.text
    kq = r.json()
    assert kq['the']['o']['chu'] == 'Tên Nhận Diện' and kq['the']['sua_boi'] == 'sua' and kq['the']['ngoai_ds']
    assert kq['thua']['chu'] == 'Tên Nhận Diện' and kq['thua']['trang_thai'] == 'Không có trong danh sách phân loại'
    dong = phien.execute(select(M.OwnerAssignmentEdit).where(M.OwnerAssignmentEdit.ma_to_thua == '1_2')).scalar_one()
    assert (dong.gia_tri['Sheet'], dong.gia_tri['TDP'], dong.gia_tri['Phiên']) == (BDT.OUTSIDE_LIST, '', '')
    p = {f['properties']['ma_to_thua']: f['properties'] for f in get('to', so_to='1')['chinh']['features']}
    assert p['1_2']['chu'] == 'Tên Nhận Diện' and p['1_2']['trang_thai'] == 'Không có trong danh sách phân loại'
    assert get('can-quy-chu') == qc_truoc
    assert [x['ma'] for x in get('tim-chu', q='nhan dien')['ds']] == ['1_2']
    qs = dict(phien.execute(select(M.OwnerAssignmentEdit.ma_to_thua, M.OwnerAssignmentEdit.gia_tri)).all())
    assert '1_2' not in BDT.join_owner_assignment({}, qs) and BDT.join_owner_assignment({}, qs, outside=True)['1_2']['Tên chủ'] == 'Tên Nhận Diện'
    # day_len kéo về: dòng nhật ký mang dấu, không áp file phân loại
    f = ban_do_gia.batch_folder('p1')['CLASSIFICATION'] / ban_do_gia.CLASSIFICATION_FILE
    truoc = f.read_bytes()
    da_in = _day(may_khach, admin, tmp_path)
    assert not any('không có phiên Bước 1' in x for x in da_in), da_in
    nk = [d for d in QC.read_journal(ban_do_gia.MAP_JOURNAL) if d['Mã tờ-thửa'] == '1_2']
    assert [(d['Sheet'], d['Mới']) for d in nk] == [(QC.OUTSIDE_LIST, 'Tên Nhận Diện')] and f.read_bytes() == truoc
    # tên gõ trên máy (thửa 1_9 ngoài danh sách — tờ 1 thêm thửa) → đẩy lên, bản web thấy
    _ghi_to(ban_do_gia, 'xa_moi', 1, [_thua(1, 0), _thua(2, 20), _thua(9, 40, chu='')])
    QC.write_journal(ban_do_gia.MAP_JOURNAL, [{'TDP': '', 'Phiên': '', 'Sheet': QC.OUTSIDE_LIST, 'Mã tờ-thửa': '1_9', 'Cột': 'Tên chủ', 'Cũ': '',
                                                'Mới': 'Tên Trên Máy'}])
    _day(may_khach, admin, tmp_path)
    the9 = _the_tt(may_khach, sua, db_id, so_to='1', ma='1_9')
    assert the9['ngoai_ds'] and the9['o']['chu'] == 'Tên Trên Máy' and get('can-quy-chu') == qc_truoc
    # thửa vào danh sách (Bước 1 chạy lại có 1_2): tên nhận diện không phủ lên Bước 1; quy chủ thật thì bỏ dấu và cột cũ
    _phan_loai_gia(ban_do_gia.batch_folder('p1')['CLASSIFICATION'], '', [('1_1', 'Đất ở - Có chủ', 'Chủ Giả Một'), ('1_2', 'NN - Chưa có chủ', ''),
                                                                   ('11_1', 'NN - Chưa có chủ', ''), ('25_2', 'NN - Chưa có chủ', ''),
                                                                   ('25_3', 'Đất khác', '')])
    _day(may_khach, admin, tmp_path)
    the = _the_tt(may_khach, sua, db_id, so_to='1', ma='1_2')
    assert not the['ngoai_ds'] and the['o'] == {'chu': '', 'ghi_chu': ''}
    assert _luu_tt(may_khach, sua, db_id, the, ghi_chu='đã vào danh sách').status_code == 200
    dong = phien.execute(select(M.OwnerAssignmentEdit).where(M.OwnerAssignmentEdit.ma_to_thua == '1_2')).scalar_one()
    phien.refresh(dong)
    assert dong.gia_tri['Sheet'] == 'NN - Chưa có chủ' and 'Tên chủ' not in dong.gia_tri and dong.gia_tri['Ghi chú'] == 'đã vào danh sách'


def test_day_lai_giu_phan_sua_tren_may_chu_ghep_tung_cot(tren_may_chu, ban_do_gia, tmp_path, may_khach, vao):
    admin, db_id, get = tren_may_chu
    sua = vao('sua@gmail.com', quyen={db_id: 'sua'})
    the = _the_tt(may_khach, sua, db_id, so_to='1', ma='1_1')
    assert the['o'] == {'chu': 'Chủ Giả Một', 'ghi_chu': 'ghi chú giả'}
    assert _luu_tt(may_khach, sua, db_id, the, chu='Tên Máy Chủ').status_code == 200
    _day(may_khach, admin, tmp_path)                                     # đẩy lại: quy_chu_thua thay cả bảng, phần sửa trên máy chủ còn
    assert _the_tt(may_khach, sua, db_id, so_to='1', ma='1_1')['o'] == {'chu': 'Tên Máy Chủ', 'ghi_chu': 'ghi chú giả'}
    # máy quản trị sửa sau (Ghi chú, rồi Tên chủ) → cột đó lấy của máy, cột kia vẫn của máy chủ
    QC.write_journal(ban_do_gia.MAP_JOURNAL, [{'Thời điểm': '2099-01-01 00:00:00', 'TDP': '', 'Phiên': 'p1', 'Sheet': 'Đất ở - Có chủ',
                                                'Mã tờ-thửa': '1_1', 'Cột': 'Ghi chú', 'Cũ': 'ghi chú giả', 'Mới': 'ghi chú máy'}])
    _day(may_khach, admin, tmp_path)
    the = _the_tt(may_khach, sua, db_id, so_to='1', ma='1_1')
    assert the['o'] == {'chu': 'Tên Máy Chủ', 'ghi_chu': 'ghi chú máy'} and the['sua_luc'] == '2099-01-01 00:00:00'
    assert the['sua_boi'] == 'sua'                                       # Tên chủ đang hiện vẫn là của lần sửa trên máy chủ
    QC.write_journal(ban_do_gia.MAP_JOURNAL, [{'Thời điểm': '2099-01-02 00:00:00', 'TDP': '', 'Phiên': 'p1', 'Sheet': 'Đất ở - Có chủ',
                                                'Mã tờ-thửa': '1_1', 'Cột': 'Tên chủ', 'Cũ': '', 'Mới': 'Tên Máy Quản Trị'}])
    _day(may_khach, admin, tmp_path)
    the = _the_tt(may_khach, sua, db_id, so_to='1', ma='1_1')
    assert the['o']['chu'] == 'Tên Máy Quản Trị' and the['sua_boi'] == ''


def test_ghep_quy_chu_theo_cot():
    """Không cần CSDL: từng cột lấy lúc sửa mới hơn; nhật ký cũ chưa có 'luc' dùng Thời điểm của thửa; Thông tin chủ chỉ từ nhật ký."""
    may = {'1_1': {'Tên chủ': 'M', 'Ghi chú': 'mg', 'Thông tin chủ': 'tt', 'Thời điểm': '2026-11-10 08:00:00', 'TDP': 'A', 'Phiên': 'p'},
           '1_2': {'Tên chủ': 'M2', 'Thời điểm': '2026-11-10 08:00:00', 'luc': {'Tên chủ': '2026-11-10 08:00:00'}}}
    sv = {'1_1': {'Tên chủ': 'S', 'luc': {'Tên chủ': '2026-11-12 08:00:00'}},
          '1_2': {'Tên chủ': 'S2', 'luc': {'Tên chủ': '2026-11-09 08:00:00'}},
          '9_9': {'Ghi chú': 'moi', 'luc': {'Ghi chú': '2026-11-12 09:00:00'}, 'TDP': 'B', 'Phiên': 'q'}}
    kq = BDT.join_owner_assignment(may, sv)
    assert kq['1_1']['Tên chủ'] == 'S' and kq['1_1']['Ghi chú'] == 'mg' and kq['1_1']['Thông tin chủ'] == 'tt'
    assert kq['1_1']['Thời điểm'] == '2026-11-12 08:00:00' and kq['1_2']['Tên chủ'] == 'M2'
    assert kq['9_9'] == {'TDP': 'B', 'Phiên': 'q', 'Ghi chú': 'moi', 'luc': {'Ghi chú': '2026-11-12 09:00:00'},
                         'Thời điểm': '2026-11-12 09:00:00'}
    assert may['1_1']['Tên chủ'] == 'M'                                  # đầu vào giữ nguyên
    # tên của thửa ngoài danh sách phân loại (Sheet = OUTSIDE_LIST, cùng chữ với quy_chu): ghép riêng, không vào quy chủ của danh sách
    assert BDT.OUTSIDE_LIST == QC.OUTSIDE_LIST
    sv['5_5'] = {'Tên chủ': 'Nhận Diện', 'Sheet': BDT.OUTSIDE_LIST, 'luc': {'Tên chủ': '2026-11-18 08:00:00'}}
    may['6_6'] = {'Tên chủ': 'Trên Máy', 'Sheet': BDT.OUTSIDE_LIST, 'Thời điểm': '2026-11-18 07:00:00', 'luc': {'Tên chủ': '2026-11-18 07:00:00'}}
    assert '5_5' not in BDT.join_owner_assignment(may, sv) and '6_6' not in BDT.join_owner_assignment(may, sv)
    assert {m: d['Tên chủ'] for m, d in BDT.join_owner_assignment(may, sv, outside=True).items()} == {'5_5': 'Nhận Diện', '6_6': 'Trên Máy'}


# ------------------------------------------------------------------------------------------------ lọc theo Thôn / TDP (16/11/2026)
@pytest.fixture
def ban_do_tdp(ban_do_gia):
    """Thêm hai phiên Bước 1 gắn TDP (Thôn A: 1_1, 1_2; Thôn B: 11_1, 1_2 — thửa 1_2 có ở cả hai) mới hơn phiên p1 chưa gắn TDP."""
    cfg = ban_do_gia
    _phan_loai_gia(cfg.batch_folder('pa')['CLASSIFICATION'], 'Thôn A', [('1_1', 'Đất ở - Có chủ', 'Chủ A'), ('1_2', 'NN - Chưa có chủ', '')],
                   luc='2026-10-28T10:00:00')
    _phan_loai_gia(cfg.batch_folder('pb')['CLASSIFICATION'], 'Thôn B', [('11_1', 'NN - Chưa có chủ', ''), ('1_2', 'Đất ở - Có chủ', 'Chủ B')],
                   luc='2026-10-29T10:00:00')
    return cfg


def test_cau_thua_thuoc_thon_khac_theo_cap():
    """#1677: câu thửa thuộc thôn/TDP khác theo cấp địa bàn — phường TDP, đặc khu thôn / TDP, xã / chưa biết thôn."""
    from types import SimpleNamespace

    def db(xa_moi):
        return SimpleNamespace(ma='t/p', cau_hinh={'dia_chi_2_cap': {'xa_moi': xa_moi}} if xa_moi else {})

    assert BDT.other_hamlet_message(db('Phường Giả'), 'Minh Đức') == \
        'Thửa thuộc TDP Minh Đức — ngoài TDP đang chọn. Đổi TDP ở ô Địa bàn làm việc đầu trang để cập nhật.'
    assert BDT.other_hamlet_message(db('Đặc khu Giả'), 'A') == \
        'Thửa thuộc thôn / TDP A — ngoài Thôn / TDP đang chọn. Đổi thôn / TDP ở ô Địa bàn làm việc đầu trang để cập nhật.'
    assert BDT.other_hamlet_message(db('Xã Giả'), 'A').startswith('Thửa thuộc thôn A — ngoài Thôn đang chọn.')
    assert BDT.other_hamlet_message(db(''), 'A').startswith('Thửa thuộc thôn A — ngoài Thôn đang chọn.')


def test_loc_tdp(ban_do_tdp, tmp_path, phien, may_khach, vao):
    admin = vao('admin@gmail.com', 'admin')
    _day(may_khach, admin, tmp_path)
    db_id = phien.execute(select(M.Locality.id).where(M.Locality.ma == 't/p')).scalar_one()

    def get(duong, **tham):
        r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', params=tham, headers=admin)
        assert r.status_code == 200, r.text
        return r.json()

    assert get('tong-quan')['tdp_ds'] == ['Thôn B', 'Thôn A']           # thứ tự TDP như máy quản trị (phiên mới trước)
    for tdp in ('', 'Thôn A', 'Thôn B'):
        for tham in ({'so_to': '1'}, {'so_to': '11', 'cach': 'hai_cap'}):
            get('to', tdp=tdp, **tham)
        for tham in ({'so_to': '1,25'}, {'so_to': '1,11,25,26', 'cach': 'hai_cap'}):
            get('nhieu-to', tdp=tdp, **tham)
        for tham in ({}, {'cach': 'hai_cap'}):
            get('can-quy-chu', tdp=tdp, **tham)
        get('thua', so_to='1', ma='1_2', tdp=tdp)
    p = {f['properties']['ma_to_thua']: f['properties'] for f in get('to', so_to='1', tdp='thôn a')['chinh']['features']}
    assert p['1_2']['tdp'] == 'Thôn A'                                   # tên TDP so không phân biệt hoa / thường
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/to', params={'so_to': '11', 'cach': 'hai_cap', 'tdp': 'Thôn Lạ'}, headers=admin)
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'
    # chữ thôn theo cấp địa bàn (#1677): địa bàn giả chưa khai cấp → "thôn" như câu cũ, không ghi cứng Thôn / TDP
    assert r.json()['loi'] == 'Thôn này không có kết quả Bước 1 riêng trên máy chủ trung tâm — tải lại trang.'
    # thửa TDP khác không quy chủ được khi đang chọn một TDP
    the = get('thua', so_to='11', ma='11_1', cach='hai_cap', tdp='Thôn A')
    assert the['ly_do'] == 'tdp_khac'
    r = may_khach.put(f'/api/v1/dia-ban/{db_id}/ban-do/quy-chu', headers=admin,
                      json={'so_to': '11', 'ma': '11_1', 'cach': 'hai_cap', 'tdp': 'Thôn A', 'gia_tri': {'chu': 'x'}, 'goc': the['o']})
    assert r.status_code == 422 and r.json()['ma'] == 'khong_sua_duoc'
    assert r.json()['loi'] == 'Thửa thuộc thôn Thôn B — ngoài Thôn đang chọn. Đổi thôn ở ô Địa bàn làm việc đầu trang để cập nhật.'


# ------------------------------------------------------------------------------------------------ app Bá Nin Quét (16/11/2026)
def test_dien_thoai_to_2_cap_moi_bo_va_phien_ban(tren_may_chu, may_khach, vao):
    """Mặc định tờ 2 cấp (mọi bộ thuộc xã cũ, nhãn như tong-quan); thửa giữ VN-2000, chủ / địa chỉ khớp GeoJSON của trang; xem từng bộ
    (cả bộ không phải bộ chính — không ghép Bước 1); phien_ban đổi khi quy chủ đổi, chỉ ở cách xem ghép Bước 1."""
    admin, db_id, get = tren_may_chu
    ds = get('dien-thoai')
    assert ds['xem'] == {'cach': 'hai_cap', 'bo': '', 'ten': 'Tờ 2 cấp'} and ds['hai_cap'] and ds['chinh'] == 'xa_moi'
    assert [(b['ma'], b['so_to']) for b in ds['bo']] == [('nam_gia_o', 1), ('nam_gia_nn', 2), ('xa_moi', 2), ('bac_gia', 1), ('sau_quy_hoach', 0)]
    tq = get('tong-quan')
    assert [(t['to'], t['nhan']) for t in ds['to']] == [(t['to'], t['nhan']) for t in tq['hai_cap']['to']]
    to_ds = [t['to'] for t in ds['to']]
    d = {x['to']: x for x in get('dien-thoai/to', so_to=','.join(to_ds))['to']}
    assert list(d) == to_ds and (d['11']['bo'], d['11']['to_cu']) == ('bac_gia', '1') and d['26']['loi'] == 'thiếu ranh tờ'
    assert {t['to']: t['phien_ban'] for t in ds['to']} == {t: x['phien_ban'] for t, x in d.items()}
    for t in to_ds:
        fs = get('to', so_to=t, cach='hai_cap')['chinh']['features']
        p = {f['properties']['so_thua']: f['properties'] for f in fs}
        assert {x['so_thua']: (x['chu'], x['dia_chi'], x['ma_loai_dat'], x['trang_thai'], x['mau']) for x in d[t]['thua']} == \
            {n: (q['chu'], q['dia_chi'], q['loai_dat'], q['trang_thai'], q['mau']) for n, q in p.items()}, t
        # WGS84 như GeoJSON của trang (GeoJSON thêm đỉnh đóng vòng)
        assert {x['so_thua']: x['wgs84'] for x in d[t]['thua']} == {f['properties']['so_thua']: f['geometry']['coordinates'][0][:-1] for f in fs}, t
    t25 = {x['so_thua']: x for x in d['25']['thua']}
    assert t25[3]['chu'] == 'Đồng Thêm Giả' and t25[3]['chu_ban_do'] == '' and t25[3]['vn2000'] == [[40, 0], [50, 0], [50, 10], [40, 10]]
    # từng bộ: bộ chính ghép Bước 1, bộ khác chỉ bản vẽ
    chinh = get('dien-thoai', cach='', bo='')
    assert chinh['xem'] == {'cach': '', 'bo': 'xa_moi', 'ten': 'Xã Mới'} and [t['to'] for t in chinh['to']] == ['1', '25']
    assert get('dien-thoai/to', so_to='1', cach='')['to'][0]['thua'][0]['chu'] == 'Chủ Giả Một'
    bac = get('dien-thoai', cach='', bo='bac_gia')
    assert bac['xem']['ten'] == 'Bắc Giả' and [t['to'] for t in bac['to']] == ['1']
    assert [x['chu'] for x in get('dien-thoai/to', so_to='1', cach='', bo='bac_gia')['to'][0]['thua']] == ['', 'A']
    # quy chủ trên máy chủ → tờ 2 cấp đổi phien_ban, bộ không ghép Bước 1 giữ nguyên
    sua = vao('sua@gmail.com', quyen={db_id: 'sua'})
    the = _the_tt(may_khach, sua, db_id, so_to='25', ma='25_2', cach='hai_cap')
    assert _luu_tt(may_khach, sua, db_id, the, cach='hai_cap', chu='Chủ Điện Thoại').status_code == 200
    ds2 = get('dien-thoai')
    assert all(a['phien_ban'] != b['phien_ban'] for a, b in zip(ds['to'], ds2['to']))
    assert get('dien-thoai', cach='', bo='bac_gia')['to'] == bac['to']
    assert {x['so_thua']: x['chu'] for x in get('dien-thoai/to', so_to='25')['to'][0]['thua']}[2] == 'Chủ Điện Thoại'
    # quyền xem đủ; người lạ 403
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    la = vao('la@gmail.com')
    for duong in ('dien-thoai', 'dien-thoai/to?so_to=1'):
        assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', headers=xem).status_code == 200, duong
        assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', headers=la).status_code == 403, duong


@pytest.mark.parametrize('duong, tham', [('dien-thoai', {'cach': 'hai_cap', 'bo': 'xa_moi'}), ('dien-thoai', {'cach': '', 'bo': '..'}),
                                         ('dien-thoai', {'cach': 'la'}), ('dien-thoai/to', {'so_to': '99'}),
                                         ('dien-thoai/to', {'so_to': '25', 'cach': '', 'bo': 'bac_gia'}),
                                         ('dien-thoai/to', {'so_to': ','.join(['1'] * 41)})])
def test_dien_thoai_sai_422(tren_may_chu, may_khach, duong, tham):
    admin, db_id, _ = tren_may_chu
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', params=tham, headers=admin)
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai', r.text


# ------------------------------------------------------------------------------------------------ kéo quy chủ về máy quản trị (16/11/2026)
def test_day_len_keo_quy_chu_ve_nhat_ky_va_file_phan_loai(tren_may_chu, ban_do_gia, tmp_path, may_khach, vao):
    admin, db_id, _ = tren_may_chu
    sua = vao('sua@gmail.com', quyen={db_id: 'sua'})
    the = _the_tt(may_khach, sua, db_id, so_to='25', ma='25_2', cach='hai_cap')
    assert _luu_tt(may_khach, sua, db_id, the, cach='hai_cap', chu='Chủ Từ Máy Chủ').status_code == 200
    the = _the_tt(may_khach, sua, db_id, so_to='1', ma='1_1')
    assert _luu_tt(may_khach, sua, db_id, the, ghi_chu='ghi chú máy chủ').status_code == 200
    assert may_khach.get(f'/api/v1/nhap/dia-ban/{db_id}/ban-do/quy-chu-sua', headers=vao('xem@gmail.com', quyen={db_id: 'xem'})).status_code == 403
    da_in = _day(may_khach, admin, tmp_path)
    assert any('kéo về 2 ô của 2 thửa' in s and 'vào 1 file phân loại' in s for s in da_in), da_in      # ô: sheet của thửa + TỔNG HỢP
    nk = QC.read_journal(ban_do_gia.MAP_JOURNAL)
    moi = [d for d in nk if d['Máy'].startswith('Máy chủ trung tâm')]
    assert [(d['Mã tờ-thửa'], d['Cột'], d['Cũ'], d['Mới'], d['Máy'], d['Phiên']) for d in moi] == [
        ('1_1', 'Ghi chú', 'ghi chú giả', 'ghi chú máy chủ', 'Máy chủ trung tâm · sua', 'p1'),
        ('25_2', 'Tên chủ', '', 'Chủ Từ Máy Chủ', 'Máy chủ trung tâm · sua', 'p1')]
    assert all(d['Thời điểm'] for d in moi)
    # file phân loại Bước 1 (Bước 1/2/3 trên máy đọc file này) có tên vừa quy trên máy chủ
    gd1 = BD.load_step1(ban_do_gia.batch_folder('p1')['CLASSIFICATION'] / ban_do_gia.CLASSIFICATION_FILE)
    assert gd1['25_2']['Tên chủ'] == 'Chủ Từ Máy Chủ' and gd1['1_1']['Ghi chú'] == 'ghi chú máy chủ'
    # kéo lại: không thêm dòng; máy chủ vẫn hiện đúng sau lần đẩy kèm các dòng vừa kéo
    da_in = _day(may_khach, admin, tmp_path)
    assert any('2 thửa, máy này đã có đủ' in s for s in da_in), da_in
    assert len(QC.read_journal(ban_do_gia.MAP_JOURNAL)) == len(nk)
    assert _the_tt(may_khach, sua, db_id, so_to='25', ma='25_2', cach='hai_cap')['o']['chu'] == 'Chủ Từ Máy Chủ'


def test_day_len_keo_quy_chu_file_dang_mo(tren_may_chu, ban_do_gia, tmp_path, may_khach, vao, monkeypatch, kho):  # noqa: F811 — kho: phần tệp gốc
    """File phân loại đang mở trong Excel: nhật ký vẫn có dòng, báo lỗi để chạy lại; lần sau áp được."""
    admin, db_id, _ = tren_may_chu
    the = _the_tt(may_khach, admin, db_id, so_to='25', ma='25_2', cach='hai_cap')
    assert _luu_tt(may_khach, admin, db_id, the, cach='hai_cap', chu='Tên Chờ Ghi').status_code == 200
    ap = QC.apply_use

    def dang_mo(*a, **k):
        raise PermissionError('dang mo')
    monkeypatch.setattr(QC, 'apply_use', dang_mo)
    da_in = []
    hong = day_len.push(_gui(may_khach, admin), tmp_path, 't/p', in_ra=da_in.append)
    assert [m for m, _ in hong] == ['quy chủ trên máy chủ'] and 'đang mở trong Excel' in hong[0][1]
    assert any(d['Mới'] == 'Tên Chờ Ghi' for d in QC.read_journal(ban_do_gia.MAP_JOURNAL))
    monkeypatch.setattr(QC, 'apply_use', ap)
    f = ban_do_gia.batch_folder('p1')['CLASSIFICATION'] / ban_do_gia.CLASSIFICATION_FILE
    assert QC.apply_use(f, ban_do_gia.MAP_JOURNAL)['o'] and BD.load_step1(f)['25_2']['Tên chủ'] == 'Tên Chờ Ghi'


def test_dong_nhat_ky_tu_may_chu():
    """Không cần CSDL: một dòng mỗi cột sửa trên máy chủ, theo lúc sửa; dòng đã có không thêm lại; Cũ = giá trị mới nhất của máy."""
    nk = [{'Thời điểm': '2026-11-10 08:00:00', 'Máy': 'M', 'TDP': '', 'Phiên': 'p', 'Sheet': 'S', 'Mã tờ-thửa': '1_1', 'Cột': 'Tên chủ',
           'Cũ': '', 'Mới': 'Tên Máy'},
          {'Thời điểm': '2026-11-12 08:00:00', 'Máy': 'Máy chủ trung tâm · a', 'TDP': '', 'Phiên': 'p', 'Sheet': 'S', 'Mã tờ-thửa': '2_2',
           'Cột': 'Tên chủ', 'Cũ': '', 'Mới': 'Đã Kéo'}]
    ds = [{'ma': '1_1', 'nguoi': 'a', 'gia_tri': {'Tên chủ': 'Tên Sv', 'Ghi chú': 'gc', 'TDP': '', 'Phiên': 'p', 'Sheet': 'S',
                                                  'luc': {'Tên chủ': '2026-11-12 09:00:00', 'Ghi chú': '2026-11-12 07:00:00'}}},
          {'ma': '2_2', 'nguoi': '', 'gia_tri': {'Tên chủ': 'Đã Kéo', 'luc': {'Tên chủ': '2026-11-12 08:00:00'}}}]
    out = BDT.log_line_from_server(ds, nk)
    assert [(d['Mã tờ-thửa'], d['Cột'], d['Cũ'], d['Mới'], d['Thời điểm'], d['Máy']) for d in out] == [
        ('1_1', 'Ghi chú', '', 'gc', '2026-11-12 07:00:00', 'Máy chủ trung tâm · a'),
        ('1_1', 'Tên chủ', 'Tên Máy', 'Tên Sv', '2026-11-12 09:00:00', 'Máy chủ trung tâm · a')]
