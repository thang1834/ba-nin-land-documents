"""Ca so thêm của lượt kiểm chéo Bước 4 `--chi-tao-ra-soat` (25/11/2026): kiểu ô lạ trong JSON hồ sơ (danh sách, dict, bool, số nguyên
CCCD / GCN, số quá 64 bit, NFD, ký tự điều khiển), `_issues` / `_id` dạng lạ, ngày biên, khóa lạ, hồ sơ không dòng, tong_ket.json viết
lại có số thực / số lớn / NaN / khóa trùng / dấu thoát, manifest `don_vi` dạng lạ, mã NFD, tham số viết tắt / `--x=y` / sai kiểu.
Nạp ở cuối ca_buoc.py (dùng chung `them`)."""

import json
import unicodedata

import du_lieu_gia as D
from ca_buoc import B4, json_hs, noi, them, thay_json, trang, xa

CD = 'ocr_cau_da'          # phiên theo đơn vị (manifest đủ paths, có total_result.json)
MC = 'mau_cu'              # phiên không theo đơn vị
HS = 'CC 300001'


def nfd(s):
    return unicodedata.normalize('NFD', s)


def dong(**kw):
    """Sửa dòng đầu của hồ sơ CC 300001."""
    return json_hs(CD, HS, lambda hs: hs['rows'][0].update(kw))


def them_dong(*ds):
    """Thêm dòng (dict) vào hồ sơ CC 300001 — mỗi dòng chép dòng đầu rồi sửa."""
    def f(hs):
        for d in ds:
            r = dict(hs['rows'][0])
            r.pop('_id', None)
            r.update(d)
            hs['rows'].append(r)
    return json_hs(CD, HS, f)


def tk_raw(phien, chu):
    """Ghi thẳng nội dung tong_ket.json (JSON mà json.dump không viết ra được: NaN, khóa trùng, dấu thoát)."""
    def f(db):
        (db / 'dot' / phien / 'tong_ket.json').write_text(chu, encoding='utf-8')
    return f


def mf_sua(phien, f):
    def g(db):
        p = db / 'dot' / phien / 'manifest.json'
        mf = json.loads(p.read_text(encoding='utf-8'))
        f(mf)
        D.write_json(p, mf)
    return g


CHUA_XONG = json_hs(CD, HS, trang(('ok', 'llm', ''), ('loi', 'llm', 'HTTP 503')))     # → ho_so_chua_xong {CC 300001: 1}: viết lại total_result
B = B4 + CD

# ---------------------------------------------------------------- ô của dòng
them('kc_b4_nfd', B, chuan_bi=xa(dong(H=nfd('NGUYỄN VĂN Ể'), L=nfd('Thôn Cầu Đá'), _issues=[nfd('Ngày cấp viết tay'), 'x'],
                                         _phan_loai=nfd('Đủ C, D, I, J'), _ma_ho_so=nfd('CC 300001'), C=nfd('CC 3ạ0001'))))
them('kc_b4_kieu_o', B, chuan_bi=xa(dong(H=['A', 'B'], K=True, T=5, U=5.0, I=1080000001, E=0, AB=None, AA='12,5', AF=-0.0, AK=1e20, Z={'x': 1},
                                            X=1e-07, W=False, V=0.1)))
them('kc_b4_so_lon', B, chuan_bi=xa(dong(I=12345678901234567890)))
them('kc_b4_dieu_khien', B, chuan_bi=xa(dong(H='A\x00B\x1fC\x7fD E', L='=SUM(A1)', X='\t lề \n', AB='@x')))
them('kc_b4_issues_chu', B, chuan_bi=xa(dong(_issues='abc')))
them('kc_b4_issues_trung', B, chuan_bi=xa(dong(_issues=['a', 'b', 'a', ''])))
them('kc_b4_issues_rong', B, chuan_bi=xa(dong(_issues=None)))
them('kc_b4_issues_so', B, chuan_bi=xa(dong(_issues=[1, 2])))
them('kc_b4_id_la', B, chuan_bi=xa(them_dong({'_id': 5}, {'_id': None}, {'_id': ''}, {'_id': 'tay#3'}, {})))
them('kc_b4_ngay_bien', B, chuan_bi=xa(them_dong({'D': '2020-02-29', 'J': '1900-02-29'}, {'D': '0001-01-01', 'J': '9999-12-31'},
                                                  {'D': ' 2020-01-01', 'J': '2020-01-01 '}, {'D': 20200101, 'J': '1980'},
                                                  {'D': '2020-1-1', 'J': '2020/01/01'}, {'D': '2020-01-01T08:00:00', 'J': '0000-01-01'})))
them('kc_b4_khoa_la', B, chuan_bi=xa(dong(_x='lạ', ZZ='cột lạ', _thoi_han='Lâu dài', _fields_src={'H': {'conf': 10}, 'I': {'conf': 99}})))
them('kc_b4_khong_dong', B, chuan_bi=xa(json_hs(CD, HS, lambda hs: hs.__setitem__('rows', []))))
them('kc_b4_dong_rong', B, chuan_bi=xa(json_hs(CD, HS, lambda hs: hs.__setitem__('rows', [{}, {'_id': 'x'}]))))
them('kc_b4_rows_chu_rong', B, chuan_bi=xa(json_hs(CD, HS, lambda hs: hs.__setitem__('rows', ''))))
them('kc_b4_ma_so', B, chuan_bi=xa(json_hs(CD, HS, lambda hs: hs.__setitem__('ma_ho_so', 300001))))

# ---------------------------------------------------------------- tong_ket.json viết lại (phiên theo đơn vị, ho_so_chua_xong đổi)
SO_THUC = ('{"batch_id": "ocr_cau_da", "f1": 1e-05, "f2": 1e16, "f3": 123456789.123456789, "f4": -0.0, "f5": 0.30000000000000004, '
           '"lon": 1180591620717411303424, "e": "\\u0000\\u001f\\u007f\\u2028\\"\\\\/", "emoji": "\\ud83d\\ude00", "nfd": "Ca\\u0300", '
           '"ds": [1, 2.5, true, null, {"a": []}, {}], "f6": 1E+2, "f7": 5e-324, "f8": 1.7976931348623157e308, "f9": 1e400}')
them('kc_b4_tk_so_thuc', B, chuan_bi=xa(noi(CHUA_XONG, tk_raw(CD, SO_THUC))))
them('kc_b4_tk_nan', B, chuan_bi=xa(noi(CHUA_XONG, tk_raw(CD, '{"a": NaN, "b": Infinity, "c": -Infinity}'))))
them('kc_b4_tk_khoa_trung', B, chuan_bi=xa(noi(CHUA_XONG, tk_raw(CD, '{"ho_so_chua_xong": {"X": 1}, "ho_so_chua_xong": {"CC 300001": 1}, "a": 1}'))))
them('kc_b4_tk_khoa_trung_doi', B, chuan_bi=xa(noi(CHUA_XONG, tk_raw(CD, '{"ho_so_chua_xong": {"CC 300001": 1}, "ho_so_chua_xong": {"X": 1}}'))))
them('kc_b4_tk_cx_dung', B, chuan_bi=xa(noi(CHUA_XONG, tk_raw(CD, '{"ho_so_chua_xong": {"CC 300001": true}}'))))
them('kc_b4_tk_cx_rong', B, chuan_bi=xa(tk_raw(CD, '{"ho_so_chua_xong": {}, "x": 1}')))
them('kc_b4_tk_cx_so', B, chuan_bi=xa(tk_raw(CD, '{"ho_so_chua_xong": 0, "x": 1}')))
them('kc_b4_tk_cx_chu', B, chuan_bi=xa(tk_raw(CD, '{"ho_so_chua_xong": "a"}')))
them('kc_b4_tk_null', B, chuan_bi=xa(tk_raw(CD, 'null')))
them('kc_b4_tk_rong', B, chuan_bi=xa(tk_raw(CD, '')))
them('kc_b4_tk_bom', B, chuan_bi=xa(noi(CHUA_XONG, lambda db: (db / 'dot' / CD / 'tong_ket.json').write_bytes(b'\xef\xbb\xbf{"a": 1}'))))
them('kc_b4_tk_surrogate_le', B, chuan_bi=xa(noi(CHUA_XONG, tk_raw(CD, '{"a": "\\ud800"}'))))
them('kc_b4_tk_long_sau', B, chuan_bi=xa(noi(CHUA_XONG, tk_raw(CD, '{"a": ' + '[' * 100000 + ']' * 100000 + '}'))))
them('kc_b4_tk_thu_muc', B, chuan_bi=xa(lambda db: ((db / 'dot' / CD / 'tong_ket.json').unlink(), (db / 'dot' / CD / 'tong_ket.json').mkdir())))
them('kc_b4_dung_tk_nhieu_trang', B, chuan_bi=xa(noi(lambda db: (db / 'dot' / CD / 'tong_ket.json').unlink(),
                                                     json_hs(CD, HS, trang(('ok', 'llm', ''), ('loi', 'llm', '429 quota exceeded'),
                                                                           ('loi', 'tesseract-x', 'RESOURCE_EXHAUSTED'), ('ok', 'tesseract', ''))))))

# ---------------------------------------------------------------- manifest
them('kc_b4_mf_don_vi_so', B, chuan_bi=xa(noi(CHUA_XONG, mf_sua(CD, lambda mf: mf.__setitem__('don_vi', 5)))))
them('kc_b4_mf_don_vi_rong', B, chuan_bi=xa(noi(CHUA_XONG, mf_sua(CD, lambda mf: mf.__setitem__('don_vi', '')))))
them('kc_b4_mf_don_vi_cach', B, chuan_bi=xa(noi(CHUA_XONG, mf_sua(CD, lambda mf: mf.__setitem__('don_vi', '  ')))))
them('kc_b4_mf_loai_thuong', B, chuan_bi=xa(mf_sua(CD, lambda mf: mf['files'].extend([
    {'ten_file': 'y.pdf', 'ma_ho_so': 'EE 1', 'loai': 'gcn', 'trang_thai': 'ok', 'duong_dan': 'y'},
    {'ten_file': 'z.pdf', 'ma_ho_so': 'EE 2', 'loai': 'GCN', 'trang_thai': 'OK', 'duong_dan': 'z', 'canh_bao': []},
    {'ten_file': 'w.pdf', 'ma_ho_so': nfd('CC 3ạ0001'), 'loai': 'GT', 'trang_thai': 'ok', 'duong_dan': 'w', 'canh_bao': ['c1', nfd('cảnh')]},
    {'ten_file': 'v.pdf', 'ma_ho_so': HS, 'loai': 'GT', 'trang_thai': 'ok', 'duong_dan': 'v', 'sha256': 'x', 'so_trang': 3, 'la': 1}]))))
them('kc_b4_mf_ho_so_loi_nfd', B, chuan_bi=xa(noi(
    mf_sua(CD, lambda mf: mf['files'].append({'ten_file': 'q.pdf', 'ma_ho_so': 'CC Ấ1', 'loai': 'GCN', 'trang_thai': 'ok', 'duong_dan': 'q'})),
    thay_json(f'dot/{CD}/tong_ket.json', ho_so_loi={nfd('CC Ấ1'): 'lỗi NFD', 'CC Ấ1': 'lỗi NFC'}))))
them('kc_b4_mf_ho_so_loi_so', B, chuan_bi=xa(noi(
    mf_sua(CD, lambda mf: mf['files'].append({'ten_file': 'q.pdf', 'ma_ho_so': 'CC 9', 'loai': 'GCN', 'trang_thai': 'ok', 'duong_dan': 'q'})),
    thay_json(f'dot/{CD}/tong_ket.json', ho_so_loi={'CC 9': 5}))))

# ---------------------------------------------------------------- tham số
them('kc_b4_viet_tat', f'4|--chi|--ph|{CD}')
them('kc_b4_viet_tat_bang', f'4|--chi-tao|--dot={CD}|--wo=2|--eng=llm')
them('kc_b4_batch_run', f'4|--chi-tao-ra-soat|--batch|{MC}', f'4|--chi-tao-ra-soat|--ru|{CD}')
them('kc_b4_co_gia_tri', f'4|--chi-tao-ra-soat={CD}|--dot|{CD}')
them('kc_b4_mo_ho', f'4|--chi-tao-ra-soat|--d|{CD}')
them('kc_b4_mo_ho_toa', f'{B}|--toa')
them('kc_b4_workers_chu', f'{B}|--workers|abc')
them('kc_b4_workers_cach', f'{B}|--workers| 3 ')
them('kc_b4_workers_gach', f'{B}|--workers|1_0')
them('kc_b4_workers_am', f'{B}|--workers|-2')
them('kc_b4_workers_unicode', f'{B}|--workers|٣')
them('kc_b4_ocr_lai_trong', f'{B}|--ocr-lai')
them('kc_b4_engine_sai', f'{B}|--engine|x')
them('kc_b4_la', f'{B}|--xyz')
them('kc_b4_vi_tri', f'{B}|thua')
them('kc_b4_dot_hai_lan', f'4|--chi-tao-ra-soat|--dot|khong_co|--phien|{CD}')
them('kc_b4_source', f'{B}|--source|khong_co|--khong-sap-xep|--ke-ca-da-lam|--skip-ocr')
them('kc_b4_phan_tich_va_chi', f'{B}|--phan-tich-lai')
them('kc_b4_don_vi_rong', '4|--don-vi||--chi-tao-ra-soat')
them('kc_b4_don_vi_va_dot', f'4|--don-vi|Cầu Đá|--dot|{MC}|--chi-tao-ra-soat')
them('kc_b4_ddk_don_vi_khong_phien', '4|--don-vi|Cầu Đá|--loai|ddk|--chi-tao-ra-soat')
them('kc_b4_dia_ban_sai', f'{B}|--dia-ban|khong/co')
them('kc_b4_dot_gach', '4|--chi-tao-ra-soat|--dot|-x')
