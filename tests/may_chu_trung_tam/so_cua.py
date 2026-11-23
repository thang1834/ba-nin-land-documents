"""So cửa Rust (rust/crates/may_chu) với máy chủ Python: gọi cùng yêu cầu vào hai địa chỉ, so mã trả lời, header đáng kể và thân (JSON so
đúng kiểu số / chuỗi / null, thứ tự khóa không tính trừ chỗ thứ tự là dữ liệu: `thon_cu`). Chỉ in tuyến và chỗ lệch, không in giá trị — dùng
được với dữ liệu thật.

    python -X utf8 tests/may_chu_trung_tam/so_cua.py --python http://127.0.0.1:8601 --rust http://127.0.0.1:8600 --phien <file> [--lan 3]

<file>: chuỗi phiên đăng nhập, một dòng. Tự lấy địa bàn / việc qua API rồi gọi mọi tuyến đã chuyển và các dạng tham số lạ. Thoát 1 khi có
chỗ lệch. Test dùng: test_cua_rust.py."""

import argparse
import json
import sys
from pathlib import Path

import httpx

# header khác nhau vì mỗi bản tự viết JSON / tự ghi giờ, hoặc chỉ cửa mới có
BO_HEADER = {'date', 'server', 'content-length', 'connection', 'keep-alive', 'transfer-encoding', 'x-banin-cua'}
CUNG_HOST = {'Host': 'so-cua.test'}                  # Python ghi Host vào Location: hai bên phải nhận cùng một tên
KHOA_CO_THU_TU = {'thon_cu'}


def cac_tuyen(dia_ban, viec):
    """Đường dẫn + truy vấn của mọi tuyến đã chuyển, kèm dạng lạ mà cửa phải nhường Python."""
    ds = ['/api/v1/web/ban', '/api/v1/web/cau-hinh', '/api/v1/toi', '/api/v1/quan-tri/nguoi-dung', '/api/v1/quan-tri/thiet-bi',
          '/api/v1/quan-tri/thiet-bi?nguoi_dung_id=1', '/api/v1/quan-tri/thiet-bi?nguoi_dung_id=', '/api/v1/quan-tri/thiet-bi?nguoi_dung_id=x',
          '/api/v1/dia-ban', '/api/v1/dia-ban?x=1&x=2',
          '/api/v1/nhat-ky', '/api/v1/nhat-ky?gioi_han=3', '/api/v1/nhat-ky?gioi_han=0', '/api/v1/nhat-ky?gioi_han=501',
          '/api/v1/nhat-ky?doi_tuong=viec&gioi_han=500', '/api/v1/nhat-ky?doi_tuong=', '/api/v1/nhat-ky?doi_tuong=%C4%91%C6%A1n+k%C3%BD',
          '/api/v1/nhat-ky?tu_luc=2020-01-01&den_luc=2099-01-01T00:00:00%2B07:00&gioi_han=5', '/api/v1/nhat-ky?truoc_id=999999999&nguoi_dung_id=1',
          '/api/v1/nhat-ky?hanh_dong=sua&nguon=tay', '/api/v1/nhat-ky?hanh_dong=&nguon=khac', '/api/v1/nhat-ky?luot=khong-co', '/api/v1/nhat-ky?luot=',
          '/api/v1/nhat-ky?tim=', '/api/v1/nhat-ky?tim=hs1%23', '/api/v1/nhat-ky?tim=%25', '/api/v1/nhat-ky?tim=_', '/api/v1/nhat-ky?tim=V%E1%BA%A4I&gioi_han=9',
          '/api/v1/nhat-ky?tim=a&tim=b', '/api/v1/nhat-ky/loc']
    for i in [*dia_ban, 0, 999999999]:
        ds += [f'/api/v1/dia-ban/{i}/thon', f'/api/v1/dia-ban/{i}/phien-ocr', f'/api/v1/dia-ban/{i}/ban-giao/ho-so',
               f'/api/v1/dia-ban/{i}/ban-giao/ho-so?bao_cao=dot/a/b%C3%A1o%20c%C3%A1o.xlsx', f'/api/v1/dia-ban/{i}/ban-giao/ho-so?bao_cao=',
               f'/api/v1/dia-ban/{i}/viec', f'/api/v1/dia-ban/{i}/viec?gon=true&gioi_han=200', f'/api/v1/dia-ban/{i}/viec?trang_thai=xong',
               f'/api/v1/dia-ban/{i}/viec?trang_thai=&gioi_han=0&gon=0', f'/api/v1/dia-ban/{i}/viec?trang_thai=sai', f'/api/v1/dia-ban/{i}/viec?gon=yes',
               f'/api/v1/dia-ban/{i}/viec?gioi_han=-3', f'/api/v1/dia-ban/{i}/viec?gioi_han=1&gioi_han=2', f'/api/v1/dia-ban/{i}/viec?gioi_han=abc']
    ds += [f'/api/v1/viec/{i}' for i in [*viec, 0, 999999999, 'nhan', '%31', '-1', '+1', '1.0', '99999999999999999999']]
    ds += cac_tuyen_ban_do(dia_ban)
    ds += ['/api/v1/dia-ban/x/thon', '/api/v1/toi/', '/api/v1/khong-co', '/api/v1/suc-khoe']
    return ds


def cac_tuyen_ban_do(dia_ban):
    """Tuyến đọc của trang Bản đồ (routers/ban_do.py): đủ ở địa bàn đầu (bộ, tờ 2 cấp, so sánh, TDP, lỗi 422 / 409), vài tuyến ở các địa
    bàn còn lại (không có bộ, một bộ, không có quyền, không có)."""
    tdp1, tdp2 = 'TDP%20M%E1%BB%99t', 'tdp%20%20hai'                    # 'TDP Một', 'tdp  hai' (chuan_tdp khớp 'TDP Hai')
    day = ['tong-quan', 'tong-quan?x=1', 'to?so_to=1', 'to?so_to=%201%20&bo_phu=sau_qh', 'to?so_to=1&bo_phu=cam_ly', 'to?so_to=1&bo_phu=%20',
           'to?so_to=1&bo_phu=khong', 'to?so_to=99', 'to?so_to=10&bo_phu=sau_qh', 'to?so_to=A1', 'to?so_to=2', 'to', 'to?so_to=' + '1' * 31,
           f'to?so_to=1&tdp={tdp1}', f'to?so_to=1&tdp={tdp2}', 'to?so_to=1&tdp=kh%C3%B4ng', 'to?so_to=1&cach=la', 'to?so_to=1&so_to=2',
           'to?so_to=130&cach=hai_cap', 'to?so_to=130&cach=hai_cap&bo_phu=vu_xa', 'to?so_to=131&cach=hai_cap', 'to?so_to=177&cach=hai_cap',
           'to?so_to=1&cach=hai_cap&bo_phu=sau_qh', 'to?so_to=1&cach=hai_cap&tdp=' + tdp1, 'to?so_to=A1&cach=hai_cap', 'to?so_to=2&cach=hai_cap',
           'nhieu-to?so_to=1,2,10', 'nhieu-to?so_to=1,2,10', f'nhieu-to?so_to=%201,,2%20&tdp={tdp2}', 'nhieu-to?so_to=1,99', 'nhieu-to?so_to=',
           'nhieu-to?so_to=' + ','.join(['1'] * 41), 'nhieu-to?so_to=1,130,131,177,A1,2&cach=hai_cap', 'nhieu-to?so_to=131&cach=hai_cap',
           'nhieu-to?so_to=1&cach=x', 'nhieu-to', 'can-quy-chu', 'can-quy-chu?cach=hai_cap', f'can-quy-chu?tdp={tdp1}', 'can-quy-chu?cach=la',
           'tim-chu?q=nguyen', 'tim-chu?q=', 'tim-chu?q=%20', 'tim-chu?q=%C4%90%E1%BB%93NG', 'tim-chu?q=ngoai%20tam', 'tim-chu?q=quy%20chu',
           'tim-chu', 'tim-chu?q=' + 'a' * 101, 'thua?so_to=1&ma=1_1', 'thua?so_to=1&ma=%201_2%20', f'thua?so_to=1&ma=1_2&tdp={tdp2}',
           f'thua?so_to=1&ma=1_7&tdp={tdp2}', 'thua?so_to=1&ma=1_8', 'thua?so_to=1&ma=1_99', 'thua?so_to=1&ma=', 'thua?so_to=2&ma=2_9',
           'thua?so_to=130&ma=130_1&cach=hai_cap', 'thua?so_to=177&ma=177_1&cach=hai_cap', 'thua?so_to=1&ma=1_3&cach=la', 'thua?so_to=1',
           'thua?so_to=99&ma=99_1', 'dien-thoai', 'dien-thoai?cach=', 'dien-thoai?cach=&bo=sau_qh', 'dien-thoai?cach=hai_cap',
           'dien-thoai?cach=hai_cap&bo=vu_xa', 'dien-thoai?bo=khong', 'dien-thoai?cach=la', 'dien-thoai/to?so_to=1,130,A1',
           'dien-thoai/to?so_to=1,2&cach=', 'dien-thoai/to?so_to=1&cach=&bo=sau_qh', 'dien-thoai/to?so_to=999', 'dien-thoai/to?so_to=131',
           'dien-thoai/to']
    it = ['tong-quan', 'to?so_to=1', 'to?so_to=3', 'nhieu-to?so_to=3', 'can-quy-chu', 'tim-chu?q=a', 'thua?so_to=3&ma=3_1',
          'dien-thoai', 'dien-thoai/to?so_to=3', 'dien-thoai?cach=hai_cap']
    ds = [f'/api/v1/dia-ban/{dia_ban[0]}/ban-do/{d}' for d in day] if dia_ban else []
    return ds + [f'/api/v1/dia-ban/{i}/ban-do/{d}' for i in [*dia_ban[1:], 999999999] for d in it]


def _chuan(v, khoa=None):
    """Giá trị JSON để so: kèm kiểu (1 khác 1.0 khác true), dict thường so không kể thứ tự."""
    if isinstance(v, dict):
        muc = [(k, _chuan(x, k)) for k, x in v.items()]
        return 'dict', tuple(muc if khoa in KHOA_CO_THU_TU else sorted(muc, key=lambda m: m[0]))
    if isinstance(v, list):
        return 'list', tuple(_chuan(x) for x in v)
    return type(v).__name__, v


def cho_lech(a, b, duong='$', khoa=None):
    if _chuan(a, khoa) == _chuan(b, khoa):
        return []
    if isinstance(a, dict) and isinstance(b, dict) and set(a) == set(b) and khoa not in KHOA_CO_THU_TU:
        return [x for k in a for x in cho_lech(a[k], b[k], f'{duong}.{k}', k)]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in cho_lech(p, q, f'{duong}[{i}]')]
    return [f'{duong} ({type(a).__name__} / {type(b).__name__})']


def so(tl_py, tl_rs):
    """Chỗ lệch của hai trả lời httpx → danh sách câu ([] = trùng)."""
    lech = [f'mã {tl_py.status_code} / {tl_rs.status_code}'] if tl_py.status_code != tl_rs.status_code else []
    if tl_py.status_code == tl_rs.status_code == 500 and 'x-banin-cua' not in tl_rs.headers:
        return []                                    # lỗi không lường trước của Python, cửa chuyển nguyên: mã lỗi ngẫu nhiên mỗi lần
    h = [{k: v for k, v in t.headers.multi_items() if k not in BO_HEADER} for t in (tl_py, tl_rs)]
    lech += [f'header {k}' for k in sorted(set(h[0]) | set(h[1])) if h[0].get(k) != h[1].get(k)]
    try:
        a, b = json.loads(tl_py.content), json.loads(tl_rs.content)
    except ValueError:
        return lech + (['thân'] if tl_py.content != tl_rs.content else [])
    return lech + cho_lech(a, b)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--python', required=True)
    p.add_argument('--rust', required=True)
    p.add_argument('--phien', required=True, help='file chứa chuỗi phiên')
    p.add_argument('--lan', type=int, default=1)
    a = p.parse_args(argv)
    dau = {**CUNG_HOST, 'Authorization': 'Bearer ' + Path(a.phien).read_text('utf-8').strip()}
    hong = n = cua = 0
    with httpx.Client(base_url=a.python, headers=dau, timeout=60) as py, httpx.Client(base_url=a.rust, headers=dau, timeout=60) as rs:
        db = [x['id'] for x in py.get('/api/v1/dia-ban').raise_for_status().json()]
        viec = [v['id'] for i in db for v in py.get(f'/api/v1/dia-ban/{i}/viec?gon=true&gioi_han=20').json()]
        for _ in range(a.lan):
            for d in cac_tuyen(db, viec):
                x, y = py.get(d), rs.get(d)
                n += 1
                cua += y.headers.get('x-banin-cua') == 'rust'
                if lech := so(x, y):
                    hong += 1
                    print(d.partition('?')[0], '·', ', '.join(lech[:8]))
    print(f'{n} yêu cầu, {cua} do bản Rust trả lời, {hong} lệch')
    return 1 if hong else 0


if __name__ == '__main__':
    sys.exit(main())
