"""Trang Báo cáo ngày — TRANG MẪU của giao diện mới (07-tien-do-bao-cao-hoi-dap-quan-tri.md, phần Báo cáo ngày + "Bổ sung sau soát").

Đủ mẫu hình mọi trang dùng: cổng riêng của trang (chỉ chế độ máy — dừng TRƯỚC cổng kho của vỏ nên 0 lời gọi Drive), ngữ cảnh (nc_doc /
nc_ghi), đọc file + nhớ đệm theo (đường dẫn, mtime, cỡ), lệnh ghi có khóa theo tên (tạo file), chạy việc qua JobService (dừng / log ở
/api/viec), tải file, câu lỗi tiếng Việt, số kiểu Việt (dấu chấm ngăn nghìn, phần trăm làm tròn như Python) tính ở máy chủ.
Nghiệp vụ nằm trọn trong scripts/bao_cao_ngay.py (dùng lại nguyên); file trang Streamlit tương ứng: ui/views/7_bao_cao_ngay.py.
"""

import time
import zipfile
from datetime import datetime

import config
from core import paths, thong_bao, tien_trinh
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from api.dich_vu import DichVu, dich_vu
from api.loi import FILE_HONG, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

NHAN = 'Báo cáo ngày'                   # nhãn việc (JobRunner) — trang khác nhận ra việc của trang này theo nhãn
LOAI = 'bao_cao_ngay'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
LOI_DOC = (ValueError, OSError, zipfile.BadZipFile, KeyError)       # BadZipFile: xlsx hỏng / 0 byte (07 A.7, B.22)
NHO_TINH_GIAY = 600                     # bảng tính thử nhớ 10 phút và theo số việc đã xong (như st.cache_data ttl=600)
COT = {'don': 'Đơn ĐKĐĐ', 'thu_thap': 'Đã thu thập', 'can_quy_chu': 'Cần quy chủ', 'da_quy_chu': 'Đã quy chủ'}
CAU_KHO = ('Trang Báo cáo ngày hiện chỉ đọc dữ liệu trên máy (chế độ máy) — như trang Tiến độ. Chế độ kho Drive chưa hỗ trợ: dùng '
           'trên máy quản trị hoặc máy đã kéo dữ liệu về.')
CAU_CHUA_CO_THON = ('Chưa có thôn / TDP nào trong thon.json của địa bàn — khai danh sách thôn (và tờ bản đồ của từng thôn) ở trang Địa bàn làm '
                    'việc (Sửa danh sách thôn) rồi mở lại trang: file báo cáo sẽ tự tạo theo mẫu.')


def _chi_che_do_may(dv: DichVu = Depends(dich_vu)):
    """Cổng riêng của trang (chạy trước cổng của vỏ): chế độ kho → 409 chi_che_do_may, mọi endpoint, không chạm Drive (07 D.25)."""
    if dv.kho.tren_kho():
        raise LoiApi(409, 'chi_che_do_may', CAU_KHO)


router = APIRouter(prefix='/api/bao-cao-ngay', tags=['bao-cao-ngay'], dependencies=[Depends(_chi_che_do_may)])


def _bc():
    return paths.load_script('bao_cao_ngay.py')


def _nguon(dv, nc):
    return _bc().NguonMay(nc.dia_ban, root=dv.root)


def so(n):
    """Số kiểu Việt: dấu chấm ngăn nghìn."""
    return f'{n:,}'.replace(',', '.')


def ty_le(a, b):
    """'p %' làm tròn như Python (nửa về số chẵn: 13/40 → 32 %); mẫu số 0 → '—' (07 điều chung)."""
    return f'{round(100 * a / b)} %' if b else '—'


def _cau_loi_doc(e):
    if isinstance(e, zipfile.BadZipFile):
        return 'file không phải Excel (.xlsx) hoặc bị hỏng'
    return thong_bao.cau_loi(e)


# ------------------------------------------------------------------------------------------------ trạng thái
@router.get('/trang-thai')
def trang_thai(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Mở trang: danh sách thôn, có file chưa, file sửa lúc nào, lần cập nhật gần nhất (bao_cao_ngay.json — ba trạng thái: chưa có /
    hỏng / có). Không ghi gì: file chưa có thì SPA gọi POST /tao-file."""
    ng = _nguon(dv, nc)
    out = {'dia_ban': nc.dia_ban, 'thon': [], 'loi_thon': '', 'co_file': False, 'tep': ng.mo_ta(), 'ten_file': config.BAO_CAO_NGAY_FILE,
           'sua_luc': '', 'tom_tat': None, 'loi_tom_tat': ''}
    try:
        out['thon'] = ng.danh_sach_thon()
    except LOI_DOC as e:
        out['loi_thon'] = f'Không đọc được file báo cáo: {_cau_loi_doc(e)}'
    out['co_file'] = ng.co_bao_cao()
    if out['co_file']:
        out['sua_luc'] = datetime.fromtimestamp(ng.tep.stat().st_mtime).strftime('%d/%m/%Y %H:%M')
    try:
        tt = ng.doc_tom_tat()
    except LOI_DOC:                          # file có mà hỏng: không nói "Chưa cập nhật lần nào" (T2-207); không lộ tên lớp lỗi (07 A.1)
        out['loi_tom_tat'] = (f'Không đọc được {_bc().TEN_TOM_TAT} (file cụt / hỏng) — bảng lần cập nhật gần nhất không hiện; bấm '
                              '**▶ Cập nhật hôm nay** để ghi lại.')
        tt = None
    if tt:
        tinh_lai = tt.get('tinh_lai') or {}
        loi_ct = list(tinh_lai.get('loi') or [])[:5]
        out['tom_tat'] = {
            'luc': tien_trinh.gio_may(tt.get('luc')), 'ngay': tien_trinh.gio_may(tt.get('ngay'), '%d/%m/%Y'),
            'may': tt.get('may', ''), 'email': tt.get('email', ''),
            'dong': [{'thon': ten, 'dong': r.get('dong'), **{f'{k}_tang': (r.get('tang') or {}).get(k, 0) for k in COT},
                      **{f'{k}_luy_ke': (r.get('luy_ke') or {}).get(k, 0) for k in COT}} for ten, r in (tt.get('tdp') or {}).items()],
            'bo_qua': list(tt.get('bo_qua') or []), 'canh_bao': list(tt.get('canh_bao') or []),
            # LibreOffice không chạy được (engine None) không phải "công thức lỗi" (07 B.19): tách thành cảnh báo riêng
            'cong_thuc_loi': loi_ct if tinh_lai.get('engine') else [],
            'khong_tinh_thu': loi_ct if not tinh_lai.get('engine') else [],
        }
    return out


@router.post('/tao-file')
def tao_file(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Có thôn mà chưa có file → dựng file theo mẫu (SPA tự gọi khi mở trang — giữ "mở trang là có file"). Hai tab cùng gọi: khóa theo
    tên, bên sau thấy file đã có → 409 da_co (SPA coi như xong). Chưa có thôn → 422, không tạo gì. Tạo cả khi việc khác đang chạy (07 B.27)."""
    ng = _nguon(dv, nc)
    with dv.khoa.giu(f'{LOAI}:tao:{dv.root}:{nc.dia_ban}', cho=60):
        if ng.co_bao_cao():
            raise LoiApi(409, 'da_co', 'File báo cáo đã có.')
        try:
            thon = ng.danh_sach_thon()
        except LOI_DOC as e:
            raise LoiApi(422, FILE_HONG, f'Không đọc được file báo cáo: {_cau_loi_doc(e)}') from None
        if not thon:
            raise LoiApi(422, 'chua_co_thon', CAU_CHUA_CO_THON)
        try:
            ng.tao_bao_cao(thon)
        except LOI_DOC as e:
            raise LoiApi(422, 'khong_tao_duoc', f'Không tạo được file báo cáo: {_cau_loi_doc(e)}') from None
    return {'thon': thon, 'cau': f'Đã tạo file báo cáo theo mẫu BÁO CÁO HẰNG NGÀY: {len(thon)} thôn / TDP ({", ".join(thon)}). Bấm '
                                  '**▶ Cập nhật hôm nay** để ghi dòng đầu tiên.'}


# ------------------------------------------------------------------------------------------------ đọc file
def _doc_tong_hop(dv, ng):
    st = ng.tep.stat()
    khoa = ('bcn_tong_hop', str(ng.tep), st.st_mtime_ns, st.st_size)
    th = dv.nho.get(khoa)
    if th is None:
        th = _bc().doc_tong_hop(ng.doc_bao_cao())
        for k in [k for k in list(dv.nho) if k[0] == 'bcn_tong_hop']:      # list(): luồng khác có thể thêm khóa cùng lúc
            dv.nho.pop(k, None)
        dv.nho[khoa] = th
    return th                                       # biến cục bộ: luồng khác bỏ khóa ngay sau đó cũng không KeyError


@router.get('/tong-hop')
def tong_hop(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Báo cáo tổng (lũy kế đến dòng ngày cuối) + bảng theo ngày của từng thôn (mới nhất trên cùng, lũy kế cộng dồn như SUMIF của file —
    openpyxl không tính công thức). Mục tiêu = ô B3, trống thì tổng C4 các thôn. File hỏng → 422 câu nêu cách xử lý (07 D.38)."""
    ng = _nguon(dv, nc)
    if not ng.co_bao_cao():
        raise LoiApi(404, 'chua_co_file', 'Chưa có file báo cáo.')
    try:
        th = _doc_tong_hop(dv, ng)
    except LOI_DOC as e:
        raise LoiApi(422, FILE_HONG, f'Không đọc được file báo cáo ({_cau_loi_doc(e)}) — file hỏng hoặc đang được ghi: xóa file để tạo '
                     'lại theo mẫu, hoặc tải lại trang (F5).') from None
    tong = {k: sum(r[k] for r in th['thon']) for k in list(COT) + ['khong_su_dung']}
    tong['tong'] = sum(r['tong'] or 0 for r in th['thon'])
    tong['con'] = max(0, tong['can_quy_chu'] - tong['da_quy_chu'])
    muc_tieu = th['muc_tieu'] or tong['tong']
    o_so = [{'nhan': 'Mục tiêu (tổng số thửa)', 'gia_tri': so(muc_tieu) if muc_tieu else '—', 'phu': ''},
            {'nhan': 'Đã thu thập', 'gia_tri': so(tong['thu_thap']), 'phu': ty_le(tong['thu_thap'], muc_tieu) + ' mục tiêu'},
            {'nhan': 'Đơn ĐKĐĐ', 'gia_tri': so(tong['don']), 'phu': ''},
            {'nhan': 'Cần quy chủ', 'gia_tri': so(tong['can_quy_chu']), 'phu': ''},
            {'nhan': 'Đã quy chủ', 'gia_tri': so(tong['da_quy_chu']), 'phu': ty_le(tong['da_quy_chu'], tong['can_quy_chu']) + ' cần quy chủ'},
            {'nhan': 'Còn cần quy chủ', 'gia_tri': so(tong['con']), 'phu': ''}]
    bang = [{'stt': i, 'thon': r['thon'], 'tong': r['tong'], 'thu_thap': r['thu_thap'], 'don': r['don'], 'can_quy_chu': r['can_quy_chu'],
             'da_quy_chu': r['da_quy_chu'], 'khong_su_dung': r['khong_su_dung'], 'con': max(0, r['can_quy_chu'] - r['da_quy_chu']),
             'ty_le_thu_thap': ty_le(r['thu_thap'], r['tong'] or 0), 'ty_le_quy_chu': ty_le(r['da_quy_chu'], r['can_quy_chu']),
             'ngay_cuoi': r['ngay'][-1][0].strftime('%d/%m/%Y') if r['ngay'] else ''} for i, r in enumerate(th['thon'], 1)]
    bang.append({'stt': None, 'thon': 'TỔNG CỘNG', 'tong': tong['tong'] or None, 'thu_thap': tong['thu_thap'], 'don': tong['don'],
                 'can_quy_chu': tong['can_quy_chu'], 'da_quy_chu': tong['da_quy_chu'], 'khong_su_dung': tong['khong_su_dung'],
                 'con': tong['con'], 'ty_le_thu_thap': ty_le(tong['thu_thap'], tong['tong']),
                 'ty_le_quy_chu': ty_le(tong['da_quy_chu'], tong['can_quy_chu']), 'ngay_cuoi': ''})
    theo_thon = []
    for r in th['thon']:
        luy = {k: 0 for k in list(COT) + ['khong_su_dung']}
        dong = []
        for ngay, don, thu, can, da, ksd in r['ngay']:
            for k, v in zip(luy, (don, thu, can, da, ksd)):
                luy[k] += v
            dong.append({'ngay': ngay.strftime('%d/%m/%Y'), 'don': don, 'thu_thap': thu, 'can_quy_chu': can, 'da_quy_chu': da,
                         'khong_su_dung': ksd, 'lk_don': luy['don'], 'lk_thu_thap': luy['thu_thap'], 'lk_can_quy_chu': luy['can_quy_chu'],
                         'lk_da_quy_chu': luy['da_quy_chu'], 'con': max(0, luy['can_quy_chu'] - luy['da_quy_chu'])})
        theo_thon.append({'thon': r['thon'], 'so_dong': len(dong), 'tong_c4': str(r['tong']) if r['tong'] is not None else 'chưa điền',
                          'ngay': dong[::-1]})
    return {'o_so': o_so, 'bang': bang, 'theo_thon': theo_thon, 'chua_co_dong_ngay': not any(r['ngay'] for r in th['thon'])}


@router.get('/tai-file')
def tai_file(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """⬇ Tải file báo cáo: tên cố định BAO_CAO_HANG_NGAY.xlsx, nội dung đọc lúc bấm (07 D.80)."""
    ng = _nguon(dv, nc)
    if not ng.co_bao_cao():
        raise LoiApi(404, 'chua_co_file', 'Chưa có file báo cáo.')
    return Response(ng.doc_bao_cao(), media_type=MIME_XLSX,
                    headers={'Content-Disposition': f'attachment; filename="{config.BAO_CAO_NGAY_FILE}"'})


@router.get('/so-lieu-hien-tai')
def so_lieu_hien_tai(lam_moi: bool = Query(False), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Số liệu hôm nay theo thôn, tính thử (chưa ghi file): nhớ 10 phút và theo số việc đã xong; lam_moi=1 (↻ Tính lại) tính lại ngay.
    Khóa nhớ gồm gốc dữ liệu + địa bàn (không rò số giữa hai cây / hai địa bàn trùng mã — 07 test T8-210)."""
    ng = _nguon(dv, nc)
    if not ng.co_bao_cao():
        raise LoiApi(404, 'chua_co_file', 'Chưa có file báo cáo.')
    khoa = ('bcn_so_lieu', str(dv.root), nc.dia_ban, dv.viec.runner.finished_count())
    luc, sl = dv.nho.get(khoa, (0.0, None))
    if lam_moi or sl is None or time.monotonic() - luc > NHO_TINH_GIAY:
        try:
            sl = _bc().so_lieu_hien_tai(ng)
        except LOI_DOC as e:
            raise LoiApi(422, 'khong_tinh_duoc', f'Không tính được: {_cau_loi_doc(e)}') from None
        for k in [k for k in list(dv.nho) if k[0] == 'bcn_so_lieu']:
            dv.nho.pop(k, None)
        dv.nho[khoa] = (time.monotonic(), sl)
    return {'dong': [{'thon': ten, 'tong': s['tong'], **{k: s[k] for k in COT}, 'con': max(0, s['can_quy_chu'] - s['da_quy_chu'])}
                     for ten, s in sl['tdp'].items()],
            'bo_qua': list(sl['bo_qua']), 'canh_bao': list(sl['canh_bao'])}


# ------------------------------------------------------------------------------------------------ chạy việc
@router.post('/cap-nhat', status_code=202)
def cap_nhat(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """▶ Cập nhật hôm nay: chạy scripts/bao_cao_ngay.py --dia-ban <địa bàn của ngữ cảnh> (không --khong-tinh-lai), nhãn 'Báo cáo ngày'.
    Đang có việc → 423 'Đang chạy: …'. Theo dõi / dừng / log ở /api/viec/* (07 D.19, D.33, D.35)."""
    return dv.viec.chay(LOAI, NHAN, 'bao_cao_ngay.py', ['--dia-ban', nc.dia_ban], dia_ban=nc.dia_ban)
