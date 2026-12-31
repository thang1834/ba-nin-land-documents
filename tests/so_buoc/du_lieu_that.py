"""So hai bản trên DỮ LIỆU THẬT của máy này: chép phần cần của một địa bàn ra thư mục tạm (nguồn chỉ đọc), chạy hai lượt, so, xóa bản chép.
Chỉ in loại lệch + vị trí + số lượng, không in giá trị ô, tên người, mã hồ sơ, dòng log.

  python -X utf8 tests/so_buoc/du_lieu_that.py --data "C:/…/data" --dia-ban bac_ninh/cam_ly --tam <thư mục tạm> --cong-gd3 [--b python]
  python -X utf8 tests/so_buoc/du_lieu_that.py … --phien ddk_vu_xa                    # Bước 5 một phiên, không cập nhật sổ
  python -X utf8 tests/so_buoc/du_lieu_that.py … --lenh "1|--tach-theo-thon|--dot|phien_2026-10-28"

--cong-gd3: cổng GĐ3 — Bước 5 của 11 phiên Cẩm Lý (PHIEN_CAM_LY), từng phiên, --khong-cap-nhat-so. --cong-buoc-1-2: Bước 1 (phân loại từ file
TDP của phiên đã có + file đã xử lý của địa bàn, áp quy chủ, --roi-buoc-2 trên sổ thật; gộp hai file; tách theo thôn / thôn cũ, lọc chủ) và
Bước 2 của mỗi phiên có PHAN_LOAI_DAT.xlsx (lenh_cong_b12). Thư mục --tam nên ngắn (hồ sơ LibreOffice
nằm trong đó, đường dẫn dài quá 140 ký tự thì soffice dừng); --khong-lo: như máy không có LibreOffice (nhanh; Biểu 1 có công thức chưa tính
thì không đọc được, hai bản cùng cảnh báo rồi chạy tiếp)."""

import argparse
import json
import shutil
import sys
from pathlib import Path

import ca_buoc
import so_hai_lenh as S
import so_tep as ST

PHIEN_CAM_LY = ('ocr_an_duc', 'ocr_cho_sa', 'ocr_lien_phong', 'ocr_tam_kieu', 'ocr_trung_tam', 'ocr_vu_xa',
                'ddk_an_duc', 'ddk_cho_sa', 'ddk_tam_kieu', 'ddk_trung_tam', 'ddk_vu_xa')
TEP_DIA_BAN = ('dia_ban.json', 'thon.json', 'ban_giao/so_ban_giao.xlsx', 'thong_bao/so_thong_bao.json', 'ban_do/nhat_ky_quy_chu.xlsx',
               'theo_doi/THEO_DOI_GCN.xlsx', 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', 'bao_cao_ngay/bao_cao_ngay.json')


def chep(data, dia_ban, dich, pdf=False, phien=None):
    """Chép phần Bước 1 / 2 / 5 / báo cáo ngày đọc của một địa bàn sang dich/data (không PDF, không ảnh, không bản sao
    lưu) → số file. phien: chỉ các phiên OCR này (phiên Bước 1 luôn chép); None = mọi phiên."""
    data = Path(data)
    nguon, ra = data / Path(*dia_ban.split('/')), dich / 'data' / Path(*dia_ban.split('/'))
    ds = [data / 'cau_hinh.json', *(nguon / t for t in TEP_DIA_BAN), *(nguon / 'dau_vao' / 'excel').glob('*.*'),
          *(nguon / 'nhap_don').glob('*/*/don.json')]
    for d in (p for p in (nguon / 'dot').iterdir() if p.is_dir()):
        ds += (d / 'phan_loai').glob('*.*')
        if phien is not None and d.name not in phien:
            continue
        ds += [*d.glob('*.json'), *d.glob('*.xlsx'), *(d / 'ho_so').glob('*/*.json'), *(d / 'ho_so').glob('*.json')]
        if pdf:
            ds += (d / 'ho_so').glob('*/*.pdf')
    n = 0
    (ra / 'dau_vao').mkdir(parents=True)
    for p in ds:
        if not p.is_file() or p.name.startswith('~$'):
            continue
        q = dich / 'data' / p.relative_to(data)
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, q)
        n += 1
    return n


def lenh_cong_gd3(dia_ban, phien=PHIEN_CAM_LY):
    return [ca_buoc.Ca(p, [('5', ['--dot', p, '--dia-ban', dia_ban, '--tach-chua-dat', '--khong-cap-nhat-so', '--ke-ca-da-ban-giao'])],
                       dia_ban=dia_ban) for p in phien]


def lenh_cong_b12(data, dia_ban):
    """Bước 1 + 2 trên địa bàn thật: file vào lấy từ phan_loai.json của phiên đã có (tên file trong dau_vao/excel) và dia_ban.json (da_lam)."""
    db = Path(data) / Path(*dia_ban.split('/'))
    ex = db / 'dau_vao' / 'excel'
    phien = sorted(p.parent.parent.name for p in (db / 'dot').glob('*/phan_loai/PHAN_LOAI_DAT.xlsx'))
    tdp_vao, tdp = [], ''
    for p in phien:
        nk = db / 'dot' / p / 'phan_loai' / 'phan_loai.json'
        if nk.is_file():
            d = json.loads(nk.read_text(encoding='utf-8'))
            tdp = tdp or d.get('tdp') or ''
            tdp_vao += [Path(str(x['file'])).name for x in d.get('doc_file', []) if x.get('file') and (ex / Path(str(x['file'])).name).is_file()]
    tdp_vao = list(dict.fromkeys(tdp_vao))
    da_lam = json.loads((db / 'dia_ban.json').read_text(encoding='utf-8')).get('da_lam') or {}
    dxl = ['--da-xu-ly', f'{{db}}/dau_vao/excel/{da_lam["file"]}', '--da-xu-ly-sheet', da_lam.get('sheet', 'BIEU 01')] if da_lam.get('file') else []
    ds = []
    if tdp_vao:
        moi = f'{{db}}/dau_vao/excel/{tdp_vao[0]}'
        cu = f'{{db}}/dau_vao/excel/{tdp_vao[1] if len(tdp_vao) > 1 else tdp_vao[0]}'
        ds += [('b1_phan_loai_roi_b2', [('1', ['--moi', moi, *dxl, '--dot', 'gd3_b1', '--tdp', tdp, '--roi-buoc-2'])]),
               ('b1_gop_hai_file', [('1', ['--moi', moi, '--cu', cu, '--dot', 'gd3_b1_gop', '--tdp', tdp, '--out-dir', '{goc}/ra', '--log-dir', '{goc}/log'])])]
    for p in phien:
        ds += [(f'b1_tach_thon {p}', [('1', ['--tach-theo-thon', '--dot', p])]),
               (f'b1_tach_thon_cu {p}', [('1', ['--tach-theo-thon-cu', '--dot', p])]),
               (f'b1_tach_thon_co_chu {p}', [('1', ['--tach-theo-thon', '--dot', p, '--loc-chu', 'co_chu'])]),
               (f'b1_tach_thon_cu_can_quy_chu {p}', [('1', ['--tach-theo-thon-cu', '--dot', p, '--loc-chu', 'can_quy_chu'])]),
               (f'b2 {p}', [('2', ['--input', f'{{db}}/dot/{p}/phan_loai/PHAN_LOAI_DAT.xlsx', '--dia-ban', dia_ban])])]
    return [ca_buoc.Ca(ten, lenh, dia_ban=dia_ban) for ten, lenh in ds]


def main(argv=None):
    p = argparse.ArgumentParser(description='So hai bản trên bản sao của một địa bàn thật (không in giá trị)')
    p.add_argument('--data', required=True, help='thư mục data/ nguồn (chỉ đọc)')
    p.add_argument('--dia-ban', required=True, help='tinh/xa')
    p.add_argument('--tam', required=True, help='thư mục tạm chứa bản chép (xóa khi xong)')
    p.add_argument('--cong-gd3', action='store_true', help='Bước 5 của 11 phiên Cẩm Lý')
    p.add_argument('--cong-buoc-1-2', action='store_true', help='Bước 1 (phân loại, gộp, tách theo thôn / thôn cũ) và Bước 2 trên địa bàn')
    p.add_argument('--phien', nargs='*', default=[], help='Bước 5 của các phiên này')
    p.add_argument('--lenh', nargs='*', default=[], help='lệnh khác, dạng "buoc|tham số|…" (buoc: 1, 2, 5, ngay)')
    p.add_argument('--b', choices=('rust', 'python'), default='rust')
    p.add_argument('--khong-lo', action='store_true')
    p.add_argument('--pdf', action='store_true', help='chép cả PDF hồ sơ (cho --xuat-ho-so)')
    p.add_argument('--noi-loi', action='store_true')
    a = p.parse_args(argv)
    phien = [*(PHIEN_CAM_LY if a.cong_gd3 else ()), *a.phien]
    ds = lenh_cong_gd3(a.dia_ban, phien) + (lenh_cong_b12(a.data, a.dia_ban) if a.cong_buoc_1_2 else [])
    ds += [ca_buoc.Ca(f'lệnh {i}', [(x.split('|')[0], x.split('|')[1:])], dia_ban=a.dia_ban) for i, x in enumerate(a.lenh, 1)]
    if not ds:
        p.error('cần --cong-gd3, --cong-buoc-1-2, --phien hoặc --lenh')
    Path(a.tam).mkdir(parents=True, exist_ok=True)
    hong, o = [], 0
    with S.BoSo(tam=a.tam, dung=lambda d: print(f'Chép {chep(a.data, a.dia_ban, d, a.pdf, None if a.lenh else phien)} file', flush=True)) as bo:
        for ca in ds:
            ca.lo = not a.khong_lo
            kq = bo.so(ca, lenh_b=S.lenh_py if a.b == 'python' else S.lenh_rust, noi_loi=a.noi_loi or None)
            o += kq.file_count
            print(f'{"✓" if not kq.lech else "✗"} {ca.ten}: mã thoát A {kq.a.ma} B {kq.b.ma}, {len(kq.a.ra.splitlines())} dòng log, {kq.file_count} file so, '
                  f'{len(ST.cay(kq.a.goc)) - len(bo.truoc)} mục mới; A {kq.a.giay:.0f} s, B {kq.b.giay:.0f} s'
                  + (f', B nhường Python {kq.b.nhuong} lệnh' if kq.b.nhuong else '') + f'; {len(kq.lech)} lệch', flush=True)
            if kq.lech:
                hong.append(ca.ten)
                ST.in_lech(ST.bo_gia_tri(kq.lech), kin=True)
    print(f'{len(ds)} lệnh, {o} file so, {len(hong)} lệnh lệch' + (f': {", ".join(hong)}' if hong else '') + '; đã xóa bản chép')
    return 1 if hong else 0


if __name__ == '__main__':
    sys.exit(main())
