"""API tab Báo cáo ngày của trang Tiến độ (trang mẫu; router tien_do_bao_cao_ngay) — danh sách kiểm 07 "Bổ sung sau soát" mục D, nhãn [BCN] và [Chung]; tương đương
tests/test_ui_pages.py::test_trang_bao_cao_ngay_cap_nhat_qua_runner_va_lan_gan_nhat, test_giao_dien_kho.py::…che_do_kho…, test_rs_ban_do
(T2-205b, T2-207, T2-302)."""

import json
from datetime import date

import openpyxl
import pytest

import bao_cao_ngay as BCN
import config
from test_bao_cao_ngay import THUA, _phan_loai_gia, _ra_soat_gia, _so_gia, _thon_gia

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
    assert d['thon'] == ['Bích Động', 'Tự'] and not d['co_file'] and d['tep'] == 'data/t/p/bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx' and d['chu_thon'] == 'Thôn / TDP'
    assert not cfg.BAO_CAO_NGAY_PATH.exists()                                                     # GET không ghi gì
    r = may.post(f'{URL}/tao-file')
    assert r.status_code == 200 and r.json()['cau'].startswith('Đã tạo file báo cáo theo mẫu BÁO CÁO CÔNG VIỆC: 2 thôn / TDP (Bích Động, Tự)')
    assert openpyxl.load_workbook(cfg.BAO_CAO_NGAY_PATH, read_only=True).sheetnames == [BCN.SHEET_TONG, 'Bích Động', 'Tự',     # D.22
                                                                                        BCN.SHEET_THON_CU, BCN.SHEET_QUY_DOI]
    mtime = cfg.BAO_CAO_NGAY_PATH.stat().st_mtime_ns
    r = may.post(f'{URL}/tao-file')                                                               # tab thứ hai / mở lại: không ghi đè
    assert r.status_code == 409 and r.json()['ma'] == 'da_co' and cfg.BAO_CAO_NGAY_PATH.stat().st_mtime_ns == mtime     # D.23
    d = may.get(f'{URL}/trang-thai').json()
    assert d['co_file'] and d['tom_tat'] is None and not d['loi_tom_tat'] and len(d['sua_luc']) == 16    # dd/mm/yyyy HH:MM (D.77)


def test_bao_cao_truoc_va_sau_cap_nhat(co_thon, may, monkeypatch):
    """GET /bao-cao: file vừa tạo → mọi số 0, ô nhập tay None, chua_cap_nhat; sau một lượt cập nhật → sáu dòng loại đất của thôn có số
    (thu thập theo thửa trên hồ sơ của bảng rà soát, hoàn thiện theo dòng Đã kiểm), dòng tổng và bảng TỔNG HỢP cộng như công thức của file;
    Tổng phân khai = thửa của danh sách phân loại thuộc thôn (17/11/2026, không cần nhập tay) kèm dòng ghi chú; hai bảng tờ bản đồ
    thôn cũ / quy đổi tờ có từ lúc tạo file."""
    cfg = co_thon
    may.post(f'{URL}/tao-file')
    bc = may.get(f'{URL}/bao-cao').json()
    assert bc['chua_cap_nhat'] and bc['ky'] == '' and bc['ghi_chu'] == '' and 'thieu_phan_khai' not in bc
    assert [r['thon'] for r in bc['tong_hop']] == ['Bích Động', 'Tự'] and bc['tong_hop'][0]['tong_phan_khai'] == 0
    assert [b['ten'] for b in bc['bang_phu']] == ['Tờ bản đồ thôn cũ', 'Quy đổi tờ bản đồ'] and bc['bang_phu'][0]['chu_thich'].endswith(
        'Địa bàn chưa khai thôn cũ gộp vào thôn.')
    assert bc['bang_phu'][0]['cot'][0] == {'khoa': 'c0', 'nhan': 'Thôn / TDP'} and len(bc['bang_phu'][0]['cot']) == 6
    assert bc['bang_phu'][0]['dong'] == [{'c0': t, 'c1': '(chưa khai)', 'c2': '(chưa khai)', 'c3': '', 'c4': '', 'c5': ''} for t in ('Bích Động', 'Tự')]
    assert bc['bang_phu'][1]['dong'] == [{'c0': '(chưa khai)', 'c1': '', 'c2': '', 'c3': '', 'c4': ''}]
    assert [d['nhan'] for d in bc['thon'][0]['dong']] == ['Đất ở có chủ', 'Đất ở không chủ', 'Đất NN có chủ', 'Đất NN không chủ',
                                                         'Đất khác có chủ', 'Đất khác không có chủ', 'Chưa khớp danh sách phân khai']
    assert bc['thon'][0]['dong'][6]['ma'] == 'ngoai' and bc['thon'][0]['dong'][6]['con'] is None    # ngoài phân khai: không có Còn lại
    assert bc['tong_hop'][0]['ngoai'] == bc['tong_cong']['ngoai'] == dict.fromkeys(('thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don',
                                                                                    'giao_gcn', 'giao_don'), 0)
    assert bc['thon'][0]['dong'][0] == {'ma': 'o_co', 'nhan': 'Đất ở có chủ', 'tong': 0, 'thu_gcn': 0, 'hoan_gcn': 0, 'thu_don': 0,
                                        'hoan_don': 0, 'giao_gcn': None, 'giao_don': None, 'con': 0, 'ngay': '', 'giao_tu': [False, False]}
    _thon_gia(cfg, ['Bích Động', 'Tự'], {'Bích Động': ['1']})
    don = 'CHUACOGIAY_07519_1_1'
    _ra_soat_gia(cfg, 'ocr_bich_dong', [('HS1', 'Đã kiểm', 'AB 1', '', '', '1', '1'), ('HS3', '', 'AB 3', '', '', '1', '3'),
                                        (don, '', don, '1', '1', '', ''),
                                        ('HS8', 'Đã kiểm', 'AB 8', '', '', '1', '88'), ('HS9', '', 'AB 9', '', '', '1', '99')])     # ngoài danh sách
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    assert BCN.main(['--dia-ban', 't/p', '--khong-tinh-lai']) == 0
    bc = may.get(f'{URL}/bao-cao').json()
    hom_nay = date.today().strftime('%d/%m/%Y')
    d = {x['ma']: x for x in bc['thon'][0]['dong']}
    assert (d['o_co']['tong'], d['o_co']['thu_gcn'], d['o_co']['hoan_gcn'], d['o_co']['thu_don'], d['o_co']['ngay']) == (1, 1, 1, 1, hom_nay)
    assert (d['nn_khong']['tong'], d['nn_khong']['thu_gcn'], d['nn_khong']['hoan_gcn'], d['nn_khong']['ngay']) == (1, 1, 0, hom_nay)
    assert (d['o_khong']['tong'], d['khac_co']['tong'], d['khac_khong']['tong'], d['o_khong']['ngay']) == (1, 1, 0, '')
    # 17/11/2026: thửa trên hồ sơ không có trong danh sách (HS8, HS9) tách ở dòng Chưa khớp danh sách phân khai / khối `ngoai`
    assert (d['ngoai']['tong'], d['ngoai']['thu_gcn'], d['ngoai']['hoan_gcn'], d['ngoai']['con'], d['ngoai']['ngay']) == (0, 2, 1, None, hom_nay)
    assert bc['thon'][0]['tong'] == {'tong': 4, 'thu_gcn': 4, 'hoan_gcn': 2, 'thu_don': 1, 'hoan_don': 0, 'giao_gcn': 0, 'giao_don': 0, 'con': 4}
    assert not bc['chua_cap_nhat'] and bc['tong_hop'][0]['thu_gcn'] == 2 and bc['tong_cong']['hoan_gcn'] == 1      # trong danh sách
    assert bc['tong_hop'][0]['ngoai'] == bc['tong_cong']['ngoai'] == {'thu_gcn': 2, 'hoan_gcn': 1, 'thu_don': 0, 'hoan_don': 0,
                                                                     'giao_gcn': 0, 'giao_don': 0}
    assert bc['ky'] == f'đến {hom_nay}'                                                           # kỳ chưa nhập tay: lượt chạy tự ghi
    assert bc['tong_hop'][0]['tong_phan_khai'] == 4 and bc['tong_hop'][0]['con'] == 4 and bc['tong_hop'][0]['phan_khai_2026'] is None
    assert bc['tong_cong']['tong_phan_khai'] == 4 and bc['thon'][1]['tong']['tong'] == 0           # thôn Tự chưa có thửa Bước 1
    assert bc['ghi_chu'].startswith('Tổng phân khai 2026-2027 là số thửa của danh sách phân loại (Bước 1) chia theo thôn')
    assert ('Danh sách có 4 thửa. 2 thửa trên hồ sơ đã thu chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài phân '
            'khai: 2 thửa có số thửa không có trên tờ đó của danh sách. Các thửa này tính riêng') in bc['ghi_chu']       # HS8, HS9: tờ 1 có, thửa 88 / 99 không
    assert bc['bang_phu'][0]['dong'][0]['c1'] == '1'                                              # tờ của Bích Động đã khai
    r = may.get(f'{URL}/tai-file')
    assert r.status_code == 200 and r.content[:2] == b'PK' and 'BAO_CAO_CONG_VIEC.xlsx' in r.headers['content-disposition']


def test_nhap_tay_phan_khai_ban_giao_va_ky_theo_doi(co_thon, may, dv, kich_ban):
    """PUT /nhap-tay ghi phân khai + số đã bàn giao VPĐK của một thôn vào file (bảng TỔNG HỢP và dòng tổng tính lại như công thức —
    Phân khai 2026 / 2027 nhập tay không còn cộng vào Tổng phân khai, 17/11/2026);
    PUT /ky-theo-doi ghi ô A2; số âm / loại đất lạ / thôn lạ → 422; lượt ▶ Cập nhật hôm nay đang chạy → 423; chưa có file → 404."""
    cfg = co_thon
    than = {'thon': 'Bích Động', 'phan_khai_2026': 10, 'phan_khai_2027': None,
            'ban_giao': {'o_co': {'giao_gcn': 2, 'giao_don': 1}, 'ngoai': {'giao_gcn': 4, 'giao_don': None},
                         **{ma: {} for ma in ('o_khong', 'nn_co', 'nn_khong', 'khac_co', 'khac_khong')}}}     # đủ bảy dòng như trang gửi
    assert may.put(f'{URL}/nhap-tay', json=than).status_code == 404
    may.post(f'{URL}/tao-file')
    r = may.put(f'{URL}/nhap-tay', json=than)
    assert r.status_code == 200 and r.json()['cau'] == 'Đã lưu số nhập tay của Bích Động.'
    assert may.put(f'{URL}/ky-theo-doi', json={'ky': ' 05/11–30/11/2026 '}).status_code == 200
    wb = openpyxl.load_workbook(cfg.BAO_CAO_NGAY_PATH)
    assert (wb[BCN.SHEET_TONG]['C6'].value, wb[BCN.SHEET_TONG]['D6'].value, wb[BCN.SHEET_TONG]['A2'].value) == (10, None, 'Kỳ theo dõi: 05/11–30/11/2026')
    assert (wb['Bích Động']['H7'].value, wb['Bích Động']['I7'].value, wb['Bích Động']['K7'].value.date()) == (2, 1, date.today())
    bc = may.get(f'{URL}/bao-cao').json()
    assert bc['ky'] == '05/11–30/11/2026'
    assert bc['tong_hop'][0] == {'stt': 1, 'thon': 'Bích Động', 'phan_khai_2026': 10, 'phan_khai_2027': None, 'tong_phan_khai': 0,
                                 'thu_gcn': 0, 'hoan_gcn': 0, 'thu_don': 0, 'hoan_don': 0, 'giao_gcn': 2, 'giao_don': 1, 'con': -3,
                                 'ngoai': {'thu_gcn': 0, 'hoan_gcn': 0, 'thu_don': 0, 'hoan_don': 0, 'giao_gcn': 4, 'giao_don': 0}}
    assert wb['Bích Động']['H13'].value == 4 and bc['thon'][0]['tong']['giao_gcn'] == 6            # bàn giao ngoài danh sách: dòng 13, không trừ vào Còn lại
    assert bc['tong_cong']['phan_khai_2026'] == 10 and bc['tong_cong']['tong_phan_khai'] == 0
    assert bc['tong_cong']['con'] == -3 and bc['thon'][0]['tong']['con'] == -3
    assert bc['thon'][0]['dong'][0]['con'] == -3 and bc['thon'][0]['dong'][0]['ngay'] == date.today().strftime('%d/%m/%Y')
    for sai in ({**than, 'phan_khai_2026': -1}, {**than, 'ban_giao': {'o_co': {'giao_gcn': 1.5}}}, {**than, 'thon': ''}):
        assert may.put(f'{URL}/nhap-tay', json=sai).status_code == 422
    r = may.put(f'{URL}/nhap-tay', json={**than, 'ban_giao': {'dat_la': {}}})
    assert r.status_code == 422 and r.json()['loi'] == 'Loại đất không có trong mẫu: dat_la'
    r = may.put(f'{URL}/nhap-tay', json={**than, 'thon': 'Thôn Lạ'})
    assert r.status_code == 422 and 'không có trong file báo cáo' in r.json()['loi']
    dv.viec.chay('bao_cao_ngay', 'Báo cáo ngày', kich_ban('bao_cao_ngay.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        r = may.put(f'{URL}/nhap-tay', json=than)
        assert r.status_code == 423 and r.json()['loi'] == 'Đang cập nhật báo cáo — chờ xong rồi lưu lại.'
    finally:
        dv.viec.runner.stop()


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
        assert may.get(f'{URL}/bao-cao').status_code == 200                                      # các khối đọc vẫn hiện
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
    assert d['canh_bao'] == [] and set(d) == {'luc', 'ngay', 'may', 'email', 'bo_qua', 'canh_bao', 'cong_thuc_loi', 'khong_tinh_thu'}
    f = cfg.BAO_CAO_NGAY_DIR / BCN.TEN_TOM_TAT
    tt = json.loads(f.read_text(encoding='utf-8'))
    tt['tinh_lai'] = {'engine': 'soffice', 'loi': ['Bích Động!J7: #REF!']}
    f.write_text(json.dumps(tt, ensure_ascii=False), encoding='utf-8')
    assert may.get(f'{URL}/trang-thai').json()['tom_tat']['cong_thuc_loi'] == ['Bích Động!J7: #REF!']
    tt['tinh_lai'] = {'engine': None, 'loi': ['không chạy được LibreOffice']}                         # 07 B.19: không phải "công thức lỗi"
    f.write_text(json.dumps(tt, ensure_ascii=False), encoding='utf-8')
    d = may.get(f'{URL}/trang-thai').json()['tom_tat']
    assert d['cong_thuc_loi'] == [] and d['khong_tinh_thu'] == ['không chạy được LibreOffice']
    f.write_text('{"cụt', encoding='utf-8')                                                          # hỏng: không nói "chưa cập nhật"
    d = may.get(f'{URL}/trang-thai').json()
    assert d['tom_tat'] is None and d['loi_tom_tat'].startswith('Không đọc được bao_cao_ngay.json (file cụt / hỏng)')
    assert 'Error' not in d['loi_tom_tat']                                                           # 07 A.1: không lộ tên lớp lỗi


def test_file_bao_cao_hong(co_thon, may):
    cfg = co_thon
    may.post(f'{URL}/tao-file')
    wb = openpyxl.Workbook()                                                                        # file của mẫu khác: không có sheet TỔNG HỢP
    wb.save(cfg.BAO_CAO_NGAY_PATH)
    r = may.get(f'{URL}/bao-cao')
    assert r.status_code == 422 and 'không có sheet TỔNG HỢP' in r.json()['loi']
    assert may.put(f'{URL}/ky-theo-doi', json={'ky': 'x'}).status_code == 422
    cfg.BAO_CAO_NGAY_PATH.write_bytes(b'')                                                          # 0 byte → BadZipFile (07 A.7)
    r = may.get(f'{URL}/bao-cao')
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
    for m, u in (('get', 'trang-thai'), ('get', 'bao-cao'), ('get', 'tai-file'), ('post', 'tao-file'), ('post', 'cap-nhat'),
                 ('put', 'nhap-tay'), ('put', 'ky-theo-doi')):
        r = getattr(may, m)(f'{URL}/{u}', **({'json': {'thon': 'X', 'ky': ''}} if m == 'put' else {}))
        assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may' and r.json()['loi'].startswith('Báo cáo ngày hiện chỉ đọc'), u


def test_ngu_canh_lech_va_thieu(co_thon, may, may_khac):
    """[Chung] D.31: tab đang xem địa bàn A không chạy được thao tác lên địa bàn B; D.30: lệnh ghi phải mang ngữ cảnh."""
    cfg = co_thon
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    assert may.post(f'{URL}/tao-file').status_code == 200
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    for m, u in (('post', 'cap-nhat'), ('post', 'tao-file'), ('get', 'bao-cao')):
        r = getattr(may_khac, m)(f'{URL}/{u}')
        assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi', u
    r = may.c.post(f'{URL}/cap-nhat', headers={'X-GTDD': '1'})
    assert r.status_code == 422 and r.json()['truong'] == 'ngu_canh'
    assert not (cfg.DATA_ROOT / 'data' / 'bac_ninh' / 'cam_ly' / 'bao_cao_ngay').exists()


def test_chua_chon_dia_ban(dia_ban_tam, may):
    dia_ban_tam.dat_dia_ban(None, root=dia_ban_tam.DATA_ROOT, root_mau=dia_ban_tam.MAU_ROOT)
    r = may.c.get(f'{URL}/trang-thai')
    assert r.status_code == 409 and r.json()['ma'] == 'chua_co_dia_ban'                            # D.34
