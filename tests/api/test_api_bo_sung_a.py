"""Test API thay phần nghiệp vụ / an toàn của các test AppTest Streamlit đã bỏ (nhóm A: test_rs_giao_dien, test_ui_pages, test_nfc,
test_dong_goi) — mục "Đặc tả test API mới" NEW-4 … NEW-10 của bảng đối chiếu (NEW-1 … NEW-3 của chế độ kho Drive gỡ 22/11/2026). Dữ liệu giả (cây tạm
`dia_ban_tam`), không tên / số giấy tờ thật."""

import json
import time
import unicodedata
from datetime import datetime, timedelta

import openpyxl
import pandas as pd
import pytest

import config
from co_dinh_api import CONG, GOC_URL, May
from test_api_ban_do import _ghi_to, _thua, hai_bo  # noqa: F401 — fixture hai_bo (hai bộ bản đồ + Bước 1 giả)

from core import ban_do as BD
from core import tracker_io

T = tracker_io.T
DB = 't/p'
SO = '/api/so-theo-doi/dong'


def nfd(s):
    return unicodedata.normalize('NFD', s)


def la_nfc(s):
    return unicodedata.is_normalized('NFC', s)


# ================================================================================================ NEW-4 bản chỉ Rà soát / chỉ Đổi tên
def _row(_id, ma, **kw):
    """Dòng bảng rà soát giả (chép từ tests/test_review_roundtrip.py)."""
    from ocr import review
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}})
    r.update(kw)
    return r


def _app_ban_rieng(monkeypatch, tmp_path, co, web_gia, runner_tam):
    """Máy cài bản một trang (cờ co = 'CHI_RA_SOAT' / 'CHI_DOI_TEN') mà còn KHO_BACKEND=drive; cây data/ tạm chưa có địa bàn nào."""
    from fastapi.testclient import TestClient

    from api.ung_dung import tao_ung_dung
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setattr(config, co, True)
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    goc = tmp_path / 'may_ban_rieng'
    goc.mkdir()
    config.dat_dia_ban(None, root=goc, root_mau=config.PROJECT_ROOT)        # dia_ban_tam trả lại địa bàn cũ khi xong
    app = tao_ung_dung(root=config.DATA_ROOT, root_mau=config.MAU_ROOT, web_dist=web_gia, cong=CONG, runner=runner_tam)
    m = May(TestClient(app, base_url=GOC_URL))
    m.lay_nc()
    return app, m, goc


def test_ban_chi_ra_soat_nhan_dia_ban_chi_co_dot(dia_ban_tam, web_gia, runner_tam, monkeypatch, tmp_path):
    """Thay test_app_ban_chi_ra_soat (phần còn thiếu): bản chỉ Rà soát luôn chế độ máy, không ô Thôn; chép dot/<phiên>/ của máy chạy
    Bước 4 sang (không có dau_vao/) là địa bàn hiện trong danh sách và trang mở được phiên, bảng."""
    from ocr import review
    app, m, goc = _app_ban_rieng(monkeypatch, tmp_path, 'CHI_RA_SOAT', web_gia, runner_tam)
    try:
        assert config.loi_kho_drive_da_go() == ''                  # bản một trang không xét KHO_BACKEND còn sót
        nc = m.lay_nc()
        assert nc['dia_ban'] is None and nc['co_o_thon'] is False
        assert m.get('/api/dia-ban/danh-sach').json()['ds'] == []
        r = m.get('/api/ra-soat/phien')
        assert r.status_code == 409 and str(goc / 'data') in r.json()['loi'] and 'dot' in r.json()['loi']
        dot = goc / 'data' / 'bac_ninh' / 'cam_ly' / 'dot'                         # máy rà soát chép thư mục phiên sang
        (dot / 'ocr_to_1' / 'ho_so' / 'HS1').mkdir(parents=True)
        (dot / 'ocr_to_1' / 'tong_ket.json').write_text('{}', encoding='utf-8')
        review.write_review(dot / 'ocr_to_1' / 'ra_soat.xlsx', [_row('HS1#1', 'HS1', H='NGUYEN VAN A')], [], {'HS1': (1, 1)})
        assert config.liet_ke_dia_ban(goc) == ['bac_ninh/cam_ly']
        monkeypatch.setattr(config, 'CHI_RA_SOAT', False)
        assert config.liet_ke_dia_ban(goc) == []                                  # bản đầy đủ: chỉ nhận địa bàn có dau_vao/
        monkeypatch.setattr(config, 'CHI_RA_SOAT', True)
        ds = m.get('/api/dia-ban/danh-sach').json()['ds']
        assert [(x['ma'], x['ten_xa']) for x in ds] == [('bac_ninh/cam_ly', 'Cẩm Lý')]
        assert m.post('/api/ngu-canh/tu-chon').json()['dia_ban'] == 'bac_ninh/cam_ly'
        nc = m.lay_nc()
        assert nc['dia_ban'] == 'bac_ninh/cam_ly' and nc['co_o_thon'] is False
        d = m.get('/api/ra-soat/phien').json()
        assert d['che_do'] == 'local' and d['phien'] == [{'ma': 'ocr_to_1', 'ten': 'ocr_to_1', 'xong': True, 'bang': ['ra_soat.xlsx']}]
        bang = m.get('/api/ra-soat/bang', params={'phien': 'ocr_to_1'}).json()
        assert [x['H'] for x in bang['dong']] == ['NGUYEN VAN A']
    finally:
        app.state.dv.noi_bo.dung_het()


def test_ban_chi_doi_ten_khong_o_dia_ban_khong_o_thon(dia_ban_tam, web_gia, runner_tam, monkeypatch, tmp_path):
    """Thay test_app_ban_chi_doi_ten (phần còn thiếu): bản chỉ Đổi tên không có ô Địa bàn, ô Thôn; chế độ máy dù KHO_BACKEND=drive."""
    app, m, _ = _app_ban_rieng(monkeypatch, tmp_path, 'CHI_DOI_TEN', web_gia, runner_tam)
    try:
        nc = m.lay_nc()
        assert nc['co_o_dia_ban'] is False and nc['co_o_thon'] is False and nc['dia_ban'] is None
        assert config.loi_kho_drive_da_go() == ''
    finally:
        app.state.dv.noi_bo.dung_het()


# ================================================================================================ NEW-5 nhắc "Đọc bản đồ xong"
def test_nhac_doc_ban_do_xong_cau_va_han_30_phut(dv, may):
    """Thay test_app_bao_doc_ban_do_xong_o_trang_khac: Đọc bản đồ xong → câu kết quả đúng; xong quá 30 phút trước hoặc việc gần nhất
    không phải Đọc bản đồ thì không nhắc."""
    from test_ban_do import LOG_DOC
    r = dv.viec.runner
    with r._lock:
        r.label, r.returncode, r._finished = 'Đọc bản đồ', 0, 3
        r.started_at, r.ended_at = datetime.now() - timedelta(minutes=6), datetime.now()
        r._lines.clear()
        r._lines.extend(LOG_DOC.splitlines())
    assert may.get('/api/vo/doc-ban-do').json() == {'co': True, 'so_viec_xong': 3, 'muc': 'success',
                                                    'cau': 'Đọc xong tờ 79: 241 thửa (232 có số), 31 cảnh báo'}
    r.ended_at = datetime.now() - timedelta(hours=1)
    assert may.get('/api/vo/doc-ban-do').json() == {'co': False}
    r.label, r.ended_at = 'Bước 1', datetime.now()
    assert may.get('/api/vo/doc-ban-do').json() == {'co': False}


# ================================================================================================ NEW-6 thôn NFD
def test_thon_nfd_mot_muc_nfc_va_luu_nfc(dia_ban_tam, may):
    """Thay test_app_tdp_nfd_trong_log_khong_lap_va_luu_nfc: phan_loai.json và cau_hinh.json ghi thôn dạng NFD → danh sách chỉ MỘT
    mục NFC; đổi chọn rồi chọn lại (kể cả gửi NFD) ghi cau_hinh.json dạng NFC."""
    cfg = dia_ban_tam
    td = cfg.thu_muc_dot('d1')
    td['PHAN_LOAI'].mkdir(parents=True)
    (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
    (td['PHAN_LOAI'] / 'phan_loai.json').write_text(json.dumps({'tdp': nfd('Bích Động')}, ensure_ascii=False), encoding='utf-8')
    ch = cfg.DATA_ROOT / 'data' / 'cau_hinh.json'
    ch.write_text(json.dumps({'dia_ban': DB, 'tdp': {DB: nfd('Bích Động')}}, ensure_ascii=False), encoding='utf-8')
    may.lay_nc()
    d = may.get('/api/thon/danh-sach').json()
    assert d['lua_chon'] == ['Bích Động'] and la_nfc(d['lua_chon'][0])
    assert d['dang_chon'] == 'Bích Động' and la_nfc(d['dang_chon'])
    assert may.put('/api/thon/dang-chon', json={'tdp': ''}).status_code == 200
    r = may.put('/api/thon/dang-chon', json={'tdp': nfd('Bích Động')})
    assert r.status_code == 200 and r.json()['tdp'] == 'Bích Động' and la_nfc(r.json()['tdp'])
    tdp = json.loads(ch.read_text(encoding='utf-8'))['tdp'][DB]
    assert tdp == 'Bích Động' and la_nfc(tdp)


# ================================================================================================ NEW-7 … NEW-10 trang Bản đồ
def _gd1_xlsx(cfg, ma_dot='dot1'):
    """Kết quả Bước 1 giả: 81_1 có chủ, 81_2 NN chưa chủ (chép từ tests/test_nfc.py)."""
    td = cfg.thu_muc_dot(ma_dot)
    td['PHAN_LOAI'].mkdir(parents=True)
    cot = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
           'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']
    with pd.ExcelWriter(td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE) as w:
        pd.DataFrame([[''] * len(cot), cot, [1, '81_1', None, 'Anh A', 81, 1, 'A', '', 100.0, 'ODT', '']]).to_excel(
            w, sheet_name='Đất ở - Có chủ', index=False, header=False)
        pd.DataFrame([[''] * len(cot), cot, [1, '81_2', None, None, 81, 2, None, '', 80.0, 'LUC', '']]).to_excel(
            w, sheet_name='NN - Chưa có chủ', index=False, header=False)
    return td


def test_the_thua_nhat_ky_quy_chu_nfd(dia_ban_tam, may):
    """Thay test_map_card_cap_nhat_nfd_khong_vo_khong_tu_luu: nhật ký quy chủ sửa tay có giá trị và tên cột gõ dấu rời (NFD) → thẻ
    thửa hiện đúng (NFC), không báo nhật ký hỏng; mở thẻ không ghi file."""
    import quy_chu
    cfg = dia_ban_tam
    BD.tao_bo('Sau quy hoạch')
    _ghi_to(cfg, 'sau_quy_hoach', 81, [_thua(1, 0), _thua(2, 10)])
    _gd1_xlsx(cfg)
    p = cfg.BAN_DO_NHAT_KY
    quy_chu.ghi_nhat_ky(p, [{'Mã tờ-thửa': m, 'Cột': 'Tên chủ', 'Mới': v} for m, v in (('81_1', 'Phạm Văn Sắc'), ('81_2', 'B'))])
    wb = openpyxl.load_workbook(p)
    ws = wb[quy_chu.SHEET]
    ws.cell(2, 9, nfd('Phạm Văn Sắc'))
    ws.cell(3, 7, nfd('Tên chủ'))
    wb.save(p)
    truoc = p.read_bytes()
    r = may.get('/api/ban-do/thua', params={'so_to': '81', 'ma': '81_1'})
    assert r.status_code == 200, r.json()
    assert r.json()['o']['chu'] == 'Phạm Văn Sắc' and la_nfc(r.json()['o']['chu'])
    r = may.get('/api/ban-do/thua', params={'so_to': '81', 'ma': '81_2'})
    assert r.status_code == 200 and r.json()['o']['chu'] == 'B'
    assert p.read_bytes() == truoc                                                       # mở thẻ không tự lưu


def test_tong_quan_chi_to_cua_dia_ban_dang_chon(dia_ban_tam, may):
    """Thay test_map_page_chi_thay_to_cua_dia_ban_dang_chon: trang Bản đồ chỉ liệt kê tờ của địa bàn đang chọn; đổi địa bàn là danh
    sách tờ đổi theo, không lẫn tờ của địa bàn khác."""
    cfg = dia_ban_tam
    root, mau = cfg.DATA_ROOT, cfg.MAU_ROOT

    def to_cua(dia_ban, so):
        cfg.dat_dia_ban(dia_ban, root=root, root_mau=mau)
        BD.tao_bo('Sau quy hoạch')
        _ghi_to(cfg, 'sau_quy_hoach', so, [_thua(1, 0)])

    cfg.tao_dia_ban('u', 'q', root=root)
    to_cua('u/q', 82)
    to_cua(DB, 81)                                                              # kết thúc ở t/p — địa bàn của máy chủ
    assert [t['to'] for t in may.get('/api/ban-do/tong-quan').json()['to']] == ['81']
    r = may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'u/q'})
    assert r.status_code == 200 and r.json()['dia_ban'] == 'u/q'
    assert [t['to'] for t in may.get('/api/ban-do/tong-quan').json()['to']] == ['82']
    assert cfg.thu_muc_bo_ban_do('sau_quy_hoach')['DGN'] == root / 'data' / 'u' / 'q' / 'dau_vao' / 'ban_do' / 'sau_quy_hoach'


def test_the_thua_dien_san_chu_buoc_1(hai_bo, may):
    """Thay test_map_card_prefills_owner_from_step1: Bước 1 đã có chủ → ô Chủ sử dụng xác minh điền sẵn tên; chưa có chủ → ô trống;
    mở thẻ không ghi nhật ký."""
    the = may.get('/api/ban-do/thua', params={'so_to': '81', 'ma': '81_1'}).json()
    assert the['chu_b1'] == 'Chủ Giả Một' and the['o']['chu'] == 'Chủ Giả Một' and the['trang_thai'] == 'Có chủ'
    assert may.get('/api/ban-do/thua', params={'so_to': '81', 'ma': '81_2'}).json()['o']['chu'] == ''
    assert not hai_bo.BAN_DO_NHAT_KY.exists()


@pytest.mark.ngoai_goi
def test_ket_qua_doc_nhieu_to_sap_theo_so_to_va_ten_bo_da_doc(hai_bo, may, dv, kich_ban):
    """Thay test_ban_do_tai_len_xong_o_trong_va_ket_qua_sap_theo_to (phần máy chủ): kết quả lần đọc ghi tên bộ ĐÃ ĐỌC (không phải bộ
    chính đang xem); chi tiết tờ tăng dần theo số tờ dù log theo thứ tự đọc xong 11, 4, 15."""
    from api.routers.ban_do import LOAI_DOC, NHAN_DOC
    dong = ['GIAI ĐOẠN 1/2: đọc 3 file DGN', 'GIAI ĐOẠN 2/2: dựng thửa 3 tờ',
            *[f'  [{i}/3] tờ {t} (DC{t}.dgn): level "Level 10", {t} thửa, {t} có số thửa, trùng số không, 1 cảnh báo'
              + (', tờ ghi 14 thửa (thiếu 1 số, 2 số mới, 0 không số, 0 trùng)' if t == 15 else '')
              for i, t in enumerate((11, 4, 15), 1)],
            'XONG: 3/3 tờ ghi vào x']
    ma = ''.join(f'print({json.dumps(x, ensure_ascii=False)})\n' for x in dong)
    dv.viec.chay(LOAI_DOC, NHAN_DOC, kich_ban('doc.py', ma), [], dia_ban=DB,
                 du_lieu={'bo': 'truoc_quy_hoach', 'file': None, 'to_du_kien': []})
    for _ in range(100):
        if not dv.viec.dang_chay():
            break
        time.sleep(0.1)
    d = may.get('/api/quan-tri-ban-do/doc').json()
    assert d['tinh_trang'] == 'xong' and d['cau'].startswith('Bộ "Trước quy hoạch" — Đọc xong'), d.get('cau')
    assert [c['to'] for c in d['chi_tiet']] == [4, 11, 15]
    # 14/11/2026: cột tách độ lệch so với "Tổng số thửa" ghi trên tờ (Thiếu số / Số mới / Không số / Trùng số)
    assert {k: d['chi_tiet'][2][k] for k in ('to_ghi', 'thieu', 'so_moi', 'khong_so', 'trung')} ==         {'to_ghi': 14, 'thieu': 1, 'so_moi': 2, 'khong_so': 0, 'trung': 0}
    assert d['chi_tiet'][0]['thieu'] is None
