"""API tab Báo cáo ngày của trang Tiến độ (trang mẫu; router tien_do_bao_cao_ngay) — danh sách kiểm 07 "Bổ sung sau soát" mục D, nhãn [BCN] và [Chung]; tương đương
tests/test_ui_pages.py::test_trang_bao_cao_ngay_cap_nhat_qua_runner_va_lan_gan_nhat, test_giao_dien_kho.py::…che_do_kho…, test_rs_ban_do
(T2-205b, T2-207, T2-302)."""

import json
from datetime import date

import openpyxl
import pytest

import bao_cao_ngay as BCN
import config
from test_bao_cao_ngay import THUA, _phan_loai_gia, _so_gia, _thon_gia

URL = '/api/bao-cao-ngay'


@pytest.fixture
def co_thon(dia_ban_tam):
    cfg = dia_ban_tam
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA)
    _thon_gia(cfg, ['Bích Động', 'Tự'])
    return cfg


def _goi_start(dv, monkeypatch):
    goi = []
    monkeypatch.setattr(dv.viec.runner, 'start', lambda nhan, script, args, extra_env=None: goi.append((nhan, script, args, extra_env)))
    return goi


def test_chua_co_thon_khong_tao_file(dia_ban_tam, may):
    d = may.get(f'{URL}/trang-thai').json()
    assert d['thon'] == [] and not d['co_file'] and not d['loi_thon']
    r = may.post(f'{URL}/tao-file')
    assert r.status_code == 422 and r.json()['ma'] == 'chua_co_thon' and r.json()['loi'].startswith('Chưa có thôn / TDP nào trong thon.json')
    assert not dia_ban_tam.BAO_CAO_NGAY_PATH.exists()                                             # D.21


def test_tao_file_theo_mau_mot_lan(co_thon, may):
    cfg = co_thon
    d = may.get(f'{URL}/trang-thai').json()
    assert d['thon'] == ['Bích Động', 'Tự'] and not d['co_file'] and d['tep'] == 'data/t/p/bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx'
    assert not cfg.BAO_CAO_NGAY_PATH.exists()                                                     # GET không ghi gì
    r = may.post(f'{URL}/tao-file')
    assert r.status_code == 200 and r.json()['cau'].startswith('Đã tạo file báo cáo theo mẫu BÁO CÁO HẰNG NGÀY: 2 thôn / TDP (Bích Động, Tự)')
    assert openpyxl.load_workbook(cfg.BAO_CAO_NGAY_PATH, read_only=True).sheetnames == [BCN.SHEET_TONG, 'Bích Động', 'Tự']     # D.22
    mtime = cfg.BAO_CAO_NGAY_PATH.stat().st_mtime_ns
    r = may.post(f'{URL}/tao-file')                                                               # tab thứ hai / mở lại: không ghi đè
    assert r.status_code == 409 and r.json()['ma'] == 'da_co' and cfg.BAO_CAO_NGAY_PATH.stat().st_mtime_ns == mtime     # D.23
    d = may.get(f'{URL}/trang-thai').json()
    assert d['co_file'] and d['tom_tat'] is None and not d['loi_tom_tat'] and len(d['sua_luc']) == 16    # dd/mm/yyyy HH:MM (D.77)


def test_tong_hop_va_so_lieu_tinh_thu(co_thon, may):
    may.post(f'{URL}/tao-file')
    th = may.get(f'{URL}/tong-hop').json()
    assert [o['nhan'] for o in th['o_so']] == ['Mục tiêu (tổng số thửa)', 'Đã thu thập', 'Đơn ĐKĐĐ', 'Cần quy chủ', 'Đã quy chủ',
                                               'Còn cần quy chủ']
    assert th['o_so'][0]['gia_tri'] == '4' and th['o_so'][1]['phu'] == '0 % mục tiêu' and th['o_so'][4]['phu'] == '— cần quy chủ'
    assert [r['thon'] for r in th['bang']] == ['Bích Động', 'Tự', 'TỔNG CỘNG'] and th['chua_co_dong_ngay']
    assert th['bang'][0]['tong'] == 4 and th['bang'][1]['tong'] is None and 'theo_thon' not in th    # bảng theo ngày từng thôn đã bỏ
    sl = may.get(f'{URL}/so-lieu-hien-tai').json()
    assert [(r['thon'], r['can_quy_chu']) for r in sl['dong']] == [('Bích Động', 3)] and sl['bo_qua'] == ['Tự']     # 1_2, 1_3, 1_4
    r = may.get(f'{URL}/tai-file')
    assert r.status_code == 200 and r.content[:2] == b'PK' and 'BAO_CAO_HANG_NGAY.xlsx' in r.headers['content-disposition']


def test_cap_nhat_dung_lenh_dung_dia_ban(co_thon, may, dv, monkeypatch):
    may.post(f'{URL}/tao-file')
    goi = _goi_start(dv, monkeypatch)
    r = may.post(f'{URL}/cap-nhat')
    assert r.status_code == 202
    assert goi == [('Báo cáo ngày', 'bao_cao_ngay.py', ['--dia-ban', 't/p'],
                    {'GTDD_DATA_ROOT': str(co_thon.DATA_ROOT), 'GTDD_DIA_BAN': 't/p'})]                 # D.19: không --khong-tinh-lai


def test_viec_bao_cao_ngay_tro_ve_trang_tien_do(co_thon, may, dv, kich_ban):
    """Báo cáo ngày là tab của trang Tiến độ (11/11/2026): không còn trong danh sách trang; trang Chạy bước thấy việc Báo cáo ngày đang
    chạy thì trỏ về trang Tiến độ."""
    assert 'bao_cao_ngay' not in [t['ma'] for t in may.get('/api/he-thong/khoi-dong').json()['trang']]
    dv.viec.chay('bao_cao_ngay', 'Báo cáo ngày', kich_ban('bao_cao_ngay.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        k = may.get('/api/luong-excel/ket-qua').json()
        assert k['loai'] == 'khong_phai_buoc' and k['dang_chay'] and k['trang'] == 'tien_do'
    finally:
        dv.viec.runner.stop()


def test_cap_nhat_khi_dang_co_viec_423(co_thon, may, dv, kich_ban):
    may.post(f'{URL}/tao-file')
    dv.viec.chay('thu', 'Đọc bản đồ', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        r = may.post(f'{URL}/cap-nhat')
        assert r.status_code == 423 and r.json() == {'loi': 'Đang chạy: Đọc bản đồ. Dừng việc đó hoặc chờ xong.', 'ma': 'dang_chay_viec'}
        assert may.get(f'{URL}/tong-hop').status_code == 200                                     # các khối đọc vẫn hiện
    finally:
        dv.viec.runner.stop()


def test_lan_cap_nhat_gan_nhat_ba_trang_thai(co_thon, may, monkeypatch):
    cfg = co_thon
    may.post(f'{URL}/tao-file')
    _so_gia(cfg.THEO_DOI_PATH, [('1_1', 'HS1', 'Đã nộp')])
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    assert BCN.main(['--dia-ban', 't/p', '--khong-tinh-lai']) == 0                                 # như một lần ▶ Cập nhật hôm nay xong
    d = may.get(f'{URL}/trang-thai').json()['tom_tat']
    assert d['ngay'] == date.today().strftime('%d/%m/%Y') and d['bo_qua'] == ['Tự']
    assert d['dong'][0]['thon'] == 'Bích Động' and d['dong'][0]['dong'] == 7 and d['dong'][0]['can_quy_chu_tang'] == 3
    th = may.get(f'{URL}/tong-hop').json()
    assert not th['chua_co_dong_ngay'] and th['bang'][0]['can_quy_chu'] == 3
    assert th['bang'][0]['ngay_cuoi'] == date.today().strftime('%d/%m/%Y')
    f = cfg.BAO_CAO_NGAY_DIR / BCN.TEN_TOM_TAT
    tt = json.loads(f.read_text(encoding='utf-8'))
    tt['tinh_lai'] = {'engine': 'soffice', 'loi': ['Bích Động!G7: #REF!']}
    f.write_text(json.dumps(tt, ensure_ascii=False), encoding='utf-8')
    assert may.get(f'{URL}/trang-thai').json()['tom_tat']['cong_thuc_loi'] == ['Bích Động!G7: #REF!']
    tt['tinh_lai'] = {'engine': None, 'loi': ['không chạy được LibreOffice']}                         # 07 B.19: không phải "công thức lỗi"
    f.write_text(json.dumps(tt, ensure_ascii=False), encoding='utf-8')
    d = may.get(f'{URL}/trang-thai').json()['tom_tat']
    assert d['cong_thuc_loi'] == [] and d['khong_tinh_thu'] == ['không chạy được LibreOffice']
    f.write_text('{"cụt', encoding='utf-8')                                                          # hỏng: không nói "chưa cập nhật"
    d = may.get(f'{URL}/trang-thai').json()
    assert d['tom_tat'] is None and d['loi_tom_tat'].startswith('Không đọc được bao_cao_ngay.json (file cụt / hỏng)')
    assert 'Error' not in d['loi_tom_tat']                                                           # 07 A.1: không lộ tên lớp lỗi


def test_file_bao_cao_hong_va_nhat_ky_hong(co_thon, may):
    cfg = co_thon
    may.post(f'{URL}/tao-file')
    cfg.BAN_DO_NHAT_KY.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.active.title = 'KHAC'
    wb.save(cfg.BAN_DO_NHAT_KY)
    r = may.get(f'{URL}/so-lieu-hien-tai', params={'lam_moi': 1})
    assert r.status_code == 422 and r.json()['loi'].startswith('Không tính được:') and 'NHAT KY' in r.json()['loi']   # D.39
    assert may.get(f'{URL}/tong-hop').status_code == 200                                           # khối khác vẫn hiện
    cfg.BAO_CAO_NGAY_PATH.write_bytes(b'')                                                          # 0 byte → BadZipFile (07 A.7)
    r = may.get(f'{URL}/tong-hop')
    assert r.status_code == 422 and r.json()['ma'] == 'file_hong'
    assert 'xóa file để tạo lại theo mẫu' in r.json()['loi'] and 'BadZipFile' not in r.json()['loi']     # D.38
    assert may.get(f'{URL}/trang-thai').status_code == 200


def test_che_do_kho_moi_endpoint_tu_choi_khong_cham_kho(may, dv, monkeypatch):
    """07 D.25: chế độ kho chỉ lời nhắc, mọi endpoint từ chối, 0 lời gọi Drive (cổng trang chạy trước cổng kho của vỏ)."""
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)

    def cam(*a, **k):
        raise AssertionError('không được gọi kho')
    monkeypatch.setattr(dv.kho, 'ds_dia_ban', cam)
    monkeypatch.setattr(dv.kho, 'trang_thai', cam)
    for m, u in (('get', 'trang-thai'), ('get', 'tong-hop'), ('get', 'so-lieu-hien-tai'), ('get', 'tai-file'), ('post', 'tao-file'),
                 ('post', 'cap-nhat')):
        r = getattr(may, m)(f'{URL}/{u}')
        assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may' and r.json()['loi'].startswith('Báo cáo ngày hiện chỉ đọc'), u


def test_ngu_canh_lech_va_thieu(co_thon, may, may_khac):
    """[Chung] D.31: tab đang xem địa bàn A không chạy được thao tác lên địa bàn B; D.30: lệnh ghi phải mang ngữ cảnh."""
    cfg = co_thon
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    assert may.post(f'{URL}/tao-file').status_code == 200
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    for m, u in (('post', 'cap-nhat'), ('post', 'tao-file'), ('get', 'tong-hop')):
        r = getattr(may_khac, m)(f'{URL}/{u}')
        assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi', u
    r = may.c.post(f'{URL}/cap-nhat', headers={'X-GTDD': '1'})
    assert r.status_code == 422 and r.json()['truong'] == 'ngu_canh'
    assert not (cfg.DATA_ROOT / 'data' / 'bac_ninh' / 'cam_ly' / 'bao_cao_ngay').exists()


def test_chua_chon_dia_ban(dia_ban_tam, may):
    dia_ban_tam.dat_dia_ban(None, root=dia_ban_tam.DATA_ROOT, root_mau=dia_ban_tam.MAU_ROOT)
    r = may.c.get(f'{URL}/trang-thai')
    assert r.status_code == 409 and r.json()['ma'] == 'chua_co_dia_ban'                            # D.34
