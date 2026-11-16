"""Trang Tiến độ (07-tien-do-bao-cao-hoi-dap-quan-tri.md, phần Tiến độ + "Bổ sung sau soát"). Trang Streamlit tương ứng:
ui/views/9_tien_do.py. Số liệu do lõi ui/core/tien_do.py tính (dùng lại nguyên, tham số hóa theo (địa bàn, root)); tuyến này chỉ chuyển
kết quả sang JSON đã sẵn để hiện: chuỗi ô số / thanh / bảng, giờ theo giờ máy, phần trăm làm tròn như Python, dữ liệu biểu đồ đã xếp
thứ tự và tô màu (đen – trắng – xám) — trình duyệt không tính lại gì. Các hàm đổi kết quả sang khuôn để hiện nằm ở
ui/core/tien_do_hien.py (17/11/2026): máy chủ trung tâm dùng chung cho trang Tiến độ của bản web (trung_tam/routers/tien_do.py).

- Chỉ chế độ máy: cổng riêng của trang chạy TRƯỚC cổng kho của vỏ → 409 chi_che_do_may, không gọi kho, không ghi mốc (07 D.29, B.17).
- Nhớ đệm phía máy chủ khóa theo gốc dữ liệu + địa bàn + TD.dau_vet (mtime sổ, thư mục nguồn, từng phiên — không đọc file).
  ↻ Đọc lại gửi `lam_moi=<mã lượt bấm>`: entry tính với mã đó dùng lại, nên dia-ban + tong-quan + moc của cùng một lượt bấm không tính
  địa bàn lớn hai lần (07 B.16b), và lượt bấm cho số mới ngay (07 mục 4: sửa lỗi ↻ chậm một lượt của Streamlit).
- Một địa bàn tính lỗi — MỌI lỗi, kể cả lỗi lạ (AttributeError / IndexError từ file lạ) — không làm hỏng các địa bàn khác: gom vào
  `loi` từng địa bàn (07 D.52); lỗi ngoài bộ LOI in traceback ra cửa sổ đen. Sau PR #135 lõi tự coi .xlsx hỏng (BadZipFile) khi ĐẾM là
  không có số (ô hiện 0, không cảnh báo); BadZipFile còn lọt tới đây chỉ từ nhật ký quy chủ.
- Mốc chụp: POST /moc (SPA gọi một lần mỗi ngày mỗi phiên trình duyệt — giữ hành vi "phiên mới chụp lại, trong phiên không chụp lại",
  07 A.5, D.27), cho MỌI địa bàn có dữ liệu (07 B.16c); khóa theo tên để hai tab không ghi chồng (07 B.8). GET không ghi gì.
"""

import traceback
import zipfile
from datetime import date

import config
from core import thong_bao
from core import tien_do as TD
from core.tien_do_hien import MAU_XAM, bieu_do, dong_dia_ban, than_dia_ban
from fastapi import APIRouter, Depends, Query

from api import nho_dem
from api.dich_vu import DichVu, dich_vu
from api.loi import LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

CAU_KHO = ('Trang Tiến độ hiện chỉ đọc dữ liệu trên máy (chế độ máy). Chế độ kho Drive chưa hỗ trợ — xem tiến độ trên máy quản trị '
           'hoặc máy đã kéo dữ liệu về.')
LOI = (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile)


def _chi_che_do_may(dv: DichVu = Depends(dich_vu)):
    if dv.kho.tren_kho():
        raise LoiApi(409, 'chi_che_do_may', CAU_KHO)


router = APIRouter(prefix='/api/tien-do', tags=['tien-do'], dependencies=[Depends(_chi_che_do_may)])


# ------------------------------------------------------------------------------------------------ tính + nhớ đệm
def tinh(dv, db, lam_moi=''):
    """TD.tinh có nhớ: khóa gốc dữ liệu + địa bàn; dùng lại khi dấu vết mtime không đổi và (không có lam_moi hoặc entry đã tính cho
    đúng lượt bấm lam_moi này). Lỗi để người gọi bắt."""
    khoa = ('tien_do', str(dv.root), db)
    vet = TD.dau_vet(db, dv.root)
    cu = nho_dem.lay(dv, khoa)                   # handler def chạy trong nhóm luồng: truy cập dv.nho qua khóa (nho_dem)
    if cu and cu[0] == vet and (not lam_moi or cu[1] == lam_moi):
        return cu[2]
    kq = TD.tinh(db, dv.root)                    # tính ngoài khóa
    nho_dem.dat(dv, khoa, (vet, lam_moi, kq))
    return kq


def _cau_loi(db, e):
    if not isinstance(e, LOI):
        traceback.print_exc()                    # lỗi lạ: chi tiết ra cửa sổ đen, trang chỉ nhận câu tiếng Việt
    cau = 'file không phải Excel (.xlsx) hoặc bị hỏng' if isinstance(e, zipfile.BadZipFile) else thong_bao.cau_loi(e)
    return f'Không tính được tiến độ của {db}: {cau}'


def _lam_moi(lam_moi: str = Query('', max_length=40)):
    return lam_moi


# ------------------------------------------------------------------------------------------------ tuyến
@router.get('/dia-ban')
def dia_ban(lam_moi: str = Depends(_lam_moi), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Địa bàn đang chọn: tiêu đề, ô số, thanh, tab Quy chủ và tab Hồ sơ OCR. Chưa có kết quả bước nào → co_du_lieu=false kèm câu
    (07 D.53). Tính lỗi → 422 khong_tinh_duoc (SPA hiện tiêu đề "Tiến độ" + bảng mọi địa bàn + cảnh báo, không câu D.53 — 07 D.54)."""
    try:
        kq = tinh(dv, nc.dia_ban, lam_moi)
    except Exception as e:  # noqa: BLE001 — một địa bàn lỗi không thành 500 (07 D.52, D.54)
        raise LoiApi(422, 'khong_tinh_duoc', _cau_loi(nc.dia_ban, e)) from None
    return than_dia_ban(kq, nc.dia_ban)


@router.get('/tong-quan')
def tong_quan(lam_moi: str = Depends(_lam_moi), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bảng Mọi địa bàn trong data/ của gốc đang chạy + các địa bàn tính lỗi (mỗi địa bàn bắt lỗi riêng)."""
    dong, loi = [], []
    for db in config.liet_ke_dia_ban(dv.root):
        try:
            dong.append(dong_dia_ban(tinh(dv, db, lam_moi)))
        except Exception as e:  # noqa: BLE001 — lỗi của một địa bàn thành cảnh báo riêng (07 D.52)
            loi.append({'dia_ban': db, 'cau': _cau_loi(db, e)})
    return {'dong': dong, 'loi': loi}


@router.get('/theo-thoi-gian')
def theo_thoi_gian(ky: str = Query('tuan'), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Tab Theo thời gian (07 D.69–D.71): với `ocr` rồi `bao_cao` (bỏ `phan_loai` — người dùng chốt 09/11/2026): biểu đồ E (cột chồng
    dọc theo kỳ, mọi kỳ tới hôm nay kể cả kỳ trống, chồng theo thôn) + F (cộng dồn); mốc chụp: 0 / 1 / từ 2 mốc (biểu đồ G + bảng tăng
    theo kỳ)."""
    if ky not in TD.KY:
        raise LoiApi(422, 'du_lieu_sai', 'Kỳ phải là tuan hoặc thang.', truong='ky')
    try:
        kq = tinh(dv, nc.dia_ban)
    except Exception as e:  # noqa: BLE001 — một địa bàn lỗi không thành 500 (07 D.52, D.54)
        raise LoiApi(422, 'khong_tinh_duoc', _cau_loi(nc.dia_ban, e)) from None
    su_kien = []
    for loai, (nhan, don_vi) in TD.LOAI_SU_KIEN.items():
        if loai == 'phan_loai':
            continue
        g = TD.gom(kq['su_kien'], loai, ky)
        if not g:
            continue
        su_kien.append({'loai': loai, 'nhan': nhan, 'don_vi': don_vi, 'cong_don_cuoi': g['cong_don'][-1][1],
                        'cot': bieu_do([(r['Kỳ'], r['Thôn'], r['Số']) for r in g['bang']], 'Kỳ', f'{nhan} ({don_vi})', g['ky'],
                                       theo_trang_thai=False),
                        'cong_don': {'truc_so': f'Cộng dồn ({don_vi})', 'thu_tu': g['ky'],
                                     'dong': [{'ky': k, 'so': n} for k, n in g['cong_don']]}})
    moc = TD.doc_moc(TD.duong_dan(nc.dia_ban, dv.root))
    out = {'ky': ky, 'su_kien': su_kien, 'so_moc': len(moc), 'cau_mot_moc': '', 'duong': None, 'chu_thich_ky': '', 'cot_ky': [],
           'bang_ky': [], 'loi_moc': ''}
    try:
        _them_moc(out, moc, ky)
    except Exception as e:  # noqa: BLE001 — mốc lạ dạng ("tong" sai kiểu…): biểu đồ sự kiện vẫn hiện, mốc thành cảnh báo
        if not isinstance(e, LOI):
            traceback.print_exc()
        out.update(so_moc=0, cau_mot_moc='', duong=None, chu_thich_ky='', cot_ky=[], bang_ky=[],
                   loi_moc=f'Không đọc được mốc chụp trong thư mục tien_do/ của địa bàn: {thong_bao.cau_loi(e)}')
    return out


def _them_moc(out, moc, ky):
    if len(moc) == 1:
        n, d = moc[0]
        out['cau_mot_moc'] = (f'Mới có một mốc ({n:%d/%m/%Y}): dòng đã kiểm {d["tong"].get("da_kiem", 0)}, đã thu GCN '
                              f'{d["tong"].get("da_thu_gcn") or 0}, hồ sơ đã OCR {d["tong"].get("da_ocr", 0)}. Từ ngày mai mở trang mới có '
                              'đường theo ngày và bảng tăng theo kỳ.')
    elif moc:
        ch = TD.chuoi_moc(moc, ky)
        chi_so = [nh for _, nh in TD.CHI_SO_MOC]
        out['duong'] = {'chi_so': chi_so, 'mau': MAU_XAM[:len(chi_so)],
                        'dong': [{'ngay': r['Ngày'].isoformat(), 'chi_so': nh, 'so': r[nh]} for r in ch['ngay'] for nh in chi_so]}
        out['chu_thich_ky'] = f'Tăng trong {TD.KY[ky].lower()} (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)'
        out['cot_ky'] = [{'khoa': 'ky', 'nhan': 'Kỳ'}, *({'khoa': k, 'nhan': nh, 'so': True} for k, nh in TD.CHI_SO_MOC)]
        out['bang_ky'] = [{'ky': r['Kỳ'], **{k: r[nh] for k, nh in TD.CHI_SO_MOC}} for r in ch['ky']]


@router.post('/moc')
def moc(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Chụp mốc hôm nay cho MỌI địa bàn có dữ liệu (07 B.16c) — địa bàn trống không sinh thư mục tien_do/ (07 D.26); địa bàn tính lỗi bỏ
    qua; lỗi ghi (ổ chỉ đọc) bỏ qua — chup_moc trả None (07 D.28). Cùng ngày ghi đè. Khóa theo gốc dữ liệu: hai tab không ghi chồng."""
    da_chup = []
    with dv.khoa.giu(f'tien_do:moc:{dv.root}', cho=60):
        for db in config.liet_ke_dia_ban(dv.root):
            try:
                kq = tinh(dv, db)
            except Exception:  # noqa: BLE001 — địa bàn tính lỗi: bỏ qua khi chụp mốc
                continue
            if kq['co_du_lieu'] and TD.chup_moc(kq, dv.root, date.today()):
                da_chup.append(db)
    return {'da_chup': da_chup}
