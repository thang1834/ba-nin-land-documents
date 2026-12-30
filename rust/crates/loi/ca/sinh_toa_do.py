"""Sinh ca chuẩn (dữ liệu giả) cho rust/crates/loi/src/toa_do.rs: `toa_do.find_frame` và phần dòng của `gan_khung` (`_gan_o`) chạy bằng bản
Python → ca/toa_do.json; `cargo test -p loi --test toa_do` so bản Rust. Chạy lại khi sửa toa_do.py phần khớp ô:

    python -X utf8 rust/crates/loi/ca/sinh_toa_do.py

Ca: dòng chữ RapidOCR giả (nhãn GCN / thẻ có dấu, không dấu, rơi chữ, số tách nhóm, ngày nhiều dạng), giá trị ô đúng / gần / sai, đủ loại
cột; `_gan_o` với nguồn ô có trang, hộp LLM, `tu_khung`, nguồn không phải dict. Bản Python ném lỗi → {"$loi": tên lớp lỗi}.
"""

import copy
import json
import random
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(GOC / 'scripts'))
from ocr import toa_do  # noqa: E402

R = random.Random(20261124)
HO = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Vũ', 'Đặng', 'Bùi', 'Đỗ', 'Ngô']
DEM = ['Văn', 'Thị', 'Đức', 'Minh', 'Hữu', 'Thu', 'Ngọc', '']
TEN = ['An', 'Bình', 'Cường', 'Dũng', 'Hà', 'Hương', 'Lan', 'Nam', 'Thắng', 'Yến', 'Đông']
THON = ['Thôn Trung Tâm', 'Thôn Vũ Xá', 'TDP Đông', 'Xóm Chợ', 'Thôn Tâm Kiều', 'Thôn An Đức']
NHAN = {
    'C': ['Số phát hành', 'Seri', 'So phat hanh:', ''], 'D': ['ngày', 'Ngày', 'ngay'], 'E': ['Số vào sổ cấp GCN:', 'Vào sổ', 'vao so'],
    'H': ['Ông', 'Bà', 'Họ và tên / Full name:', 'Ho ten'], 'I': ['Số / No.:', 'CCCD', 'Số định danh', 'No.'],
    'J': ['Ngày sinh / Date of birth:', 'Sinh năm', 'Năm sinh'], 'K': ['Giới tính / Sex:', 'Gioi tinh:', 'Sex'],
    'L': ['Nơi thường trú:', 'Địa chỉ:', 'Place of residence'], 'T': ['Tờ bản đồ số:', 'tò bn dò s:', 'To so'],
    'U': ['Thửa đất số:', 'Thưra dt sô', 'thua so'], 'Z': ['Loại đất:', 'Mục đích sử dụng:'], 'AA': ['Diện tích:', 'dien tich'],
    'AE': ['Loại đất', ''], 'X': ['Địa chỉ:'], 'AB': ['Nguồn gốc sử dụng:'], 'O': ['Biến động', 'Chuyển nhượng cho'],
}
LOAI = ['ONT', 'ODT', 'CLN', 'LUC', 'BHK', 'NTS', 'RSX', 'ont']
TEN_LOAI = ['Đất ở tại nông thôn', 'Đất trồng cây lâu năm', 'Đất trồng lúa', 'Đất nuôi trồng thủy sản']


def ten():
    return ' '.join(x for x in (R.choice(HO), R.choice(DEM), R.choice(TEN)) if x)


def hong(s):
    """Chữ RapidOCR: mất dấu / rơi ký tự / thêm ký tự."""
    s = toa_do.compact(s) if R.random() < 0.4 else s
    c = list(s)
    for _ in range(R.choice([0, 0, 0, 1, 2, 3])):
        if not c:
            break
        i = R.randrange(len(c))
        k = R.random()
        if k < 0.4:
            del c[i]
        elif k < 0.7:
            c[i] = R.choice('abcdeilno01358 .,:')
        else:
            c.insert(i, R.choice('abcdeilno01358 .,:'))
    return ''.join(c)


def gia_tri(cot):
    """(giá trị ô, chữ in trên trang)."""
    if cot in ('C',):
        v = R.choice(['AB', 'CD', 'BĐ', 'Đ', 'DE']) + f'{R.randrange(10**5, 10**6)}'
        return v, R.choice([v, v[:2] + ' ' + v[2:], v.replace('Đ', 'D')])
    if cot in ('I', 'P', 'AZ'):
        v = f'{R.randrange(10**11, 10**12):012d}' if R.random() < 0.8 else f'{R.randrange(10**8, 10**9)}'
        in_ = ' '.join(v[i:i + 4] for i in range(0, len(v), 4)) if R.random() < 0.3 else v
        return v, in_
    if cot == 'E':
        v = R.choice(['CH', 'CS', 'VP']) + f'{R.randrange(1, 9999):05d}'
        return v, v
    if cot in ('D', 'J'):
        d, m, y = R.randrange(1, 29), R.randrange(1, 13), R.randrange(1950, 2025)
        v = R.choice([f'{y}-{m:02d}-{d:02d}', f'{d:02d}/{m:02d}/{y}', f'{y}', f'{y}-{m}-{d} 00:00:00', f'{d}/{m}/{y}', 'abc', ''])
        in_ = R.choice([f'ngày {d:02d} tháng {m:02d} năm {y}', f'{d:02d}/{m:02d}/{y}', f'{d}.{m}.{y}', f'{y}'])
        return v, in_
    if cot in ('AA', 'AF', 'AK'):
        x = R.choice([R.randrange(30, 2000), round(R.uniform(30, 2000), 1), round(R.uniform(30, 2000), 2)])
        v = R.choice([x, str(x).replace('.', ','), str(x), 'abc', f'{x}e-3' if R.random() < 0.05 else str(x)])
        in_ = R.choice([str(x), str(x).replace('.', ','), f'{x},0' if isinstance(x, int) else str(x) + '0', f'{x} m2'])
        return v, in_
    if cot in ('T', 'U', 'V', 'W'):
        v = str(R.randrange(1, 400)) + R.choice(['', '', 'a'])
        return v, v
    if cot in ('Z', 'AE', 'AJ'):
        v = R.choice(LOAI)
        return v, R.choice([v, R.choice(TEN_LOAI), v + ': ' + str(R.randrange(30, 500))])
    if cot == 'K':
        v = R.choice(['Nam', 'Nữ', 'N'])
        return v, R.choice(['Nam', 'Nữ', 'N', 'Nü'])
    if cot in ('H',):
        v = ten()
        return v, v.upper() if R.random() < 0.5 else v
    if cot in ('L', 'X'):
        v = R.choice(THON) + ', xã Cẩm Lý, tỉnh Bắc Ninh'
        return v, v if R.random() < 0.5 else R.choice(THON)
    if cot in ('AB', 'O'):
        v = R.choice(['Nhà nước giao đất có thu tiền', 'Công nhận QSDĐ', 'Tặng cho', 'ab'])
        return v, v
    return R.choice(['x', 'y z', '12']), 'x'


COT = ['C', 'D', 'E', 'H', 'I', 'J', 'K', 'L', 'T', 'U', 'V', 'W', 'Z', 'AA', 'AE', 'AF', 'X', 'AB', 'O', 'P', 'AZ', 'B', 'Q']


def dong(text, y, x0=None):
    x0 = R.uniform(0.02, 0.6) if x0 is None else x0
    cao = R.uniform(0.01, 0.03)
    return [text, round(x0, 4), round(y, 4), round(min(1.0, x0 + R.uniform(0.05, 0.4)), 4), round(y + cao, 4), round(R.uniform(0.5, 1), 3)]


def khung_trang(cac):
    """Khung một trang chứa các (cột, chữ in) + dòng nhiễu; nhãn cùng dòng hay khung riêng bên trái."""
    ds, y = [], 0.02
    for cot, in_ in cac:
        nhan = R.choice(NHAN.get(cot, ['']))
        k = R.random()
        if k < 0.5:
            ds.append(dong(hong(f'{nhan} {in_}'.strip()), y))
        elif k < 0.8 and nhan:
            x0 = R.uniform(0.02, 0.3)
            a = dong(hong(nhan), y, x0)
            ds.append(a)
            ds.append(dong(hong(in_), y + R.uniform(-0.003, 0.003), min(0.95, a[3] + R.uniform(0, 0.03))))
        else:
            ds.append(dong(hong(in_), y))
        y += R.uniform(0.03, 0.08)
    for _ in range(R.randrange(0, 6)):
        ds.append(dong(hong(R.choice(['CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'GIẤY CHỨNG NHẬN', 'Ghi chú', '12', '2019', 'Nam',
                                      'Việt Nam', 'Lục Nam', 'thửa', '0,0'])), R.uniform(0, 0.95)))
    R.shuffle(ds)
    ds.sort(key=lambda d: (d[2], d[1]))
    return ds


def chay(f, *a):
    try:
        return f(*a)
    except Exception as e:  # noqa: BLE001
        return {'$loi': type(e).__name__}


def ca_tim():
    ra = []
    for _ in range(4000):
        cot = R.choice(COT)
        v, in_ = gia_tri(cot)
        cac = [(cot, in_)] + [(c, gia_tri(c)[1]) for c in R.sample(COT, R.randrange(0, 6))]
        kh = khung_trang(cac) if R.random() < 0.97 else []
        if R.random() < 0.3:                                  # giá trị khác chữ in
            v = gia_tri(cot)[0]
        ra.append([cot, v, kh, chay(toa_do.find_frame, cot, v, kh)])
    return ra


def ca_gan():
    ra = []
    for _ in range(600):
        trang, cot_cua = {}, {}
        for i in range(R.randrange(1, 5)):
            loai = R.choice(['GCN', 'GT'])
            f = f'{loai}_{R.randrange(3)}.pdf'
            p = R.randrange(1, 4)
            cac = [(c, gia_tri(c)[1]) for c in R.sample(COT, R.randrange(2, 9))]
            trang[(f, p)] = (loai, khung_trang(cac))
            for c, in_ in cac:
                cot_cua.setdefault(c, []).append((f, p, in_))
        rows = []
        for _ in range(R.randrange(1, 4)):
            r = {}
            for c in R.sample(COT, R.randrange(3, 12)):
                v = gia_tri(c)[0]
                if c in cot_cua and R.random() < 0.6:
                    v = gia_tri(c)[0] if R.random() < 0.2 else cot_cua[c][0][2]
                r[c] = v
            r['_id'] = 'X#1'
            k = R.random()
            if k < 0.85:
                src = {}
                for c in list(r):
                    if c.startswith('_') or R.random() < 0.4:
                        continue
                    t = R.choice(list(trang)) if R.random() < 0.8 else ('khac.pdf', 1)
                    s = R.choice([
                        {'file': t[0], 'page': t[1], 'conf': None},
                        {'file': t[0], 'page': t[1], 'bbox': [0.1, 0.1, 0.2, 0.2]},
                        {'file': t[0], 'page': t[1], 'bbox': [0.1, 0.1, 0.2], 'tu_khung': True},
                        {'file': t[0], 'page': t[1], 'bbox': [0.1, 0.2, 0.3, 0.4], 'hop': 'llm'},
                        {'file': t[0], 'page': t[1], 'bbox': [0.1, 0.2, 1.3, 0.4], 'hop': 'llm'},
                        {'file': '', 'page': None}, 'khong phai dict', {'file': t[0], 'page': 0},
                    ])
                    src[c] = s
                r['_fields_src'] = src
            elif k < 0.92:
                r['_fields_src'] = 'x'
            rows.append(r)
        cot_bo = sorted(toa_do.NOT_FOUND_COLUMNS) if R.random() < 0.9 else ['C']
        vao = [copy.deepcopy(rows), [[list(k), list(v)] for k, v in trang.items()], cot_bo]
        try:
            toa_do._assign_cells.__wrapped__(rows, trang, set(cot_bo)) if hasattr(toa_do._assign_cells, '__wrapped__') else \
                toa_do._assign_cells(rows, trang, set(cot_bo))
            kq = [r.get('_fields_src') for r in rows]
        except Exception as e:  # noqa: BLE001
            kq = {'$loi': type(e).__name__}
        ra.append([*vao, kq])
    return ra


def main():
    out = Path(__file__).with_name('toa_do.json')
    out.write_text(json.dumps({'tim_khung': ca_tim(), 'gan_o': ca_gan()}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'→ {out} ({out.stat().st_size // 1024} KB)')


if __name__ == '__main__':
    main()
