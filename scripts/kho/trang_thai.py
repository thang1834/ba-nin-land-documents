"""
Bảng TRANG_THAI của địa bàn — Google Sheet <tinh>/<phuong>/TRANG_THAI (kế hoạch §7): mỗi phiên một dòng — Bước 1–5 tới đâu (chữ
ngắn + giờ), số hồ sơ / hồ sơ xong của Bước 4, link bảng rà soát, lần cập nhật cuối (máy, Gmail). Bộ chạy (chay_tren_kho) ghi sau mỗi
bước có mã phiên, lúc còn giữ khóa của bước; tinh_trang.py --dung-lai-chi-muc dựng lại mọi dòng từ dữ liệu trên kho. Chỉ là chỉ mục
để xem nhanh trên web: sự thật vẫn là file trên kho (dấu hoàn tất, tong_ket, các bảng). Mọi cột là cột của máy — người sửa trên web
chỉ bị cảnh báo, lần ghi sau đè lại. Thêm dòng phiên mới trong khóa ngắn '<địa bàn>:trang_thai' (đọc lại bảng trong khóa): hai máy
cùng thêm một phiên không ra hai dòng (rà soát T3-204a, 29/10/2026).
"""

import re
import time
from datetime import datetime

from kho import dieu_phoi, dinh_danh as dd, khoa
from kho.bang import BangRef
from kho.ke_hoach import gia_tri
from kho.kieu import SO, Cot, chuoi
from kho.loi import KhoDangGiu

TEN = 'TRANG_THAI.xlsx'                 # Google Sheet tên TRANG_THAI ngay trong thư mục địa bàn
TAB = 'Trạng thái'
PHIEN_BAN = 1
COT_BUOC = {n: f'Bước {n}' for n in (1, 2, 3, 4, 5)}
COT = [Cot('Mã phiên'), Cot('TDP'), *[Cot(t) for t in COT_BUOC.values()], Cot('Số hồ sơ', SO), Cot('Hồ sơ xong', SO),
       Cot('Bảng rà soát'), Cot('Cập nhật lúc'), Cot('Máy'), Cot('Người')]
KHOA_THEM_TTL = 60          # giây: khóa ngắn '<địa bàn>:trang_thai' khi thêm dòng phiên mới (đọc lại bảng + values.append)
CHO_KHOA_THEM = 75          # giây chờ tối đa máy khác đang thêm dòng (> KHOA_THEM_TTL: khóa của máy treo hết hạn trong lúc chờ)
NGHI_KHOA_THEM = 3          # giây giữa hai lần thử giành khóa


def duong_dan(dia_ban):
    return f'{dia_ban}/{TEN}'


def mo(k, b, dia_ban, cho=None, ngu=time.sleep):
    """BangRef của TRANG_THAI; chưa có thì tạo — hai máy tạo cùng lúc: bản tạo sớm nhất thắng (tạo, chờ chỉ mục, liệt kê — như
    khóa), bản thua vào thùng rác."""
    p = duong_dan(dia_ban)
    t = k.thong_tin(p)
    if t is None:
        moi = k.tao_sheet(p)
        cho = khoa.CHO_CHI_MUC if cho is None else cho
        if cho:
            ngu(cho)
        cha = (k.dr.files_get(moi.id).get('parents') or [''])[0]      # thư mục địa bàn (thong_tin của nó cần thấy cấp tỉnh)
        ds = k.dr.files_list(dd.truy_van_theo_gp(cha, p))
        if moi.id not in {f['id'] for f in ds}:
            ds.append({'id': moi.id, 'createdTime': moi.tao_luc})
        if dd.chon_ban_chinh(ds)[0]['id'] == moi.id:
            t = moi
        else:
            k.dr.vao_thung_rac(moi.id)
            t = k.thong_tin(p)
    ref = BangRef(t.id, TAB)
    b.dam_bao_cau_truc(ref, COT, PHIEN_BAN)
    return ref


def ghi(k, b, dia_ban, theo_phien, truoc=None):
    """Ghi các dòng {mã phiên: {tên cột: giá trị}} (thêm phiên chưa có) một lượt; cột không có trong dict của phiên giữ nguyên. Phiên
    chưa có dòng: giữ khóa ngắn '<địa bàn>:trang_thai' (máy khác đang thêm thì thử lại mỗi NGHI_KHOA_THEM giây, quá CHO_KHOA_THEM giây
    → KhoDangGiu — bộ chạy chỉ cảnh báo), đọc lại bảng trong khóa: máy khác vừa thêm dòng phiên đó thì ghi vào dòng của nó, chưa có mới
    thêm. Bảng đã có hai dòng cùng 'Mã phiên' (bản trước khóa, người thêm tay): ghi vào dòng đầu, cảnh báo dòng thừa (kq.canh_bao) thay
    vì từ chối mãi. truoc: {mã phiên: dòng} đọc (doc) lúc bắt đầu dựng số liệu (tinh_trang --dung-lai-chi-muc) — ô đã đổi từ lúc đó (bộ
    chạy vừa ghi số liệu mới hơn) không bị ảnh chụp cũ đè, báo trong kq.xung_dot. → KetQua của lớp bảng."""
    luc = datetime.now().strftime('%d/%m/%Y %H:%M')
    dong = [{**truong, 'Mã phiên': ma, 'Cập nhật lúc': luc, 'Máy': k.ai.may, 'Người': k.ai.email} for ma, truong in theo_phien.items()]
    cot_ghi = [c.ten for c in COT if c.ten != 'Mã phiên' and any(c.ten in d for d in dong)]
    ky_vong = {d['Mã phiên']: {c: truoc[d['Mã phiên']].get(c) for c in cot_ghi if c in d} for d in dong if d['Mã phiên'] in (truoc or {})}
    ref = mo(k, b, dia_ban)
    kq = b.upsert_theo_khoa(ref, COT, 'Mã phiên', dong, cot_ghi=cot_ghi, ky_vong=ky_vong, trung_ghi_dong_dau=True)
    if not kq.khong_co:
        return kq
    moi = [d for d in dong if chuoi(d['Mã phiên']) in set(kq.khong_co)]
    giu = _gianh_khoa_them(k, dia_ban, [d['Mã phiên'] for d in moi])
    try:
        kq2 = b.upsert_theo_khoa(ref, COT, 'Mã phiên', moi, cot_ghi=cot_ghi, ky_vong=ky_vong, them_moi=True, trung_ghi_dong_dau=True)
    finally:
        khoa.tra_khoa(k, giu)
    for ten in ('ghi', 'them', 'khong_doi', 'xung_dot', 'canh_bao'):
        getattr(kq, ten).extend(getattr(kq2, ten))
    kq.khong_co, kq.dong_them = kq2.khong_co, kq2.dong_them
    return kq


def _gianh_khoa_them(k, dia_ban, ma_phien):
    """Khóa ngắn '<địa bàn>:trang_thai' để thêm dòng phiên mới (rà soát T3-204a: hai máy cùng thấy chưa có dòng rồi cùng values.append
    ra hai dòng cùng 'Mã phiên'; dự án không tự xóa dòng thừa nên chặn từ trước). Máy khác đang giữ → thử lại tới CHO_KHOA_THEM giây."""
    ten, het = f'{dia_ban}:trang_thai', time.monotonic() + CHO_KHOA_THEM
    while (giu := khoa.gianh_khoa(k, ten, KHOA_THEM_TTL, khoa.CHO_CHI_MUC)) is None:
        if time.monotonic() >= het:
            ai = ', '.join(f'{x.email} ({x.may})' for x in khoa.xem_khoa(k, ten)) or 'máy khác'
            raise KhoDangGiu(f'{ai} đang thêm dòng vào bảng TRANG_THAI quá {CHO_KHOA_THEM} giây — chưa thêm dòng phiên '
                             f'{", ".join(map(str, ma_phien))}; lần ghi sau (bước kế tiếp hoặc tinh_trang.py --dung-lai-chi-muc) sẽ thêm')
        time.sleep(NGHI_KHOA_THEM)
    return giu


def doc(k, b, dia_ban):
    """{mã phiên: dòng} của TRANG_THAI (chưa có bảng → {})."""
    t = k.thong_tin(duong_dan(dia_ban))
    if t is None:
        return {}
    return {str(r['Mã phiên']): r for r in b.doc(BangRef(t.id, TAB), COT) if r.get('Mã phiên')}


def buoc4(tt):
    """Cột của Bước 4 từ dieu_phoi.tom_tat → (chữ ngắn, {cột số liệu})."""
    if tt['tong_ket'] is not None:
        chu = f'tổng hợp, thiếu {len(tt["thieu"])}' if tt['thieu'] else 'xong'
    elif tt['tiep_nhan']:
        chu = f'OCR {tt["ho_so_xong"]}/{tt["so_ho_so"]}' if tt['ho_so_xong'] else 'đã tiếp nhận'
    else:
        chu = ''
    so = {'Số hồ sơ': tt['so_ho_so'], 'Hồ sơ xong': tt['ho_so_xong']} if tt['tiep_nhan'] else {}
    if tt['ra_soat'] is not None:
        so['Bảng rà soát'] = f'https://docs.google.com/spreadsheets/d/{tt["ra_soat"].id}/edit'
    return chu, so


def phien_tu_tham_so(tham_so):
    """Mã phiên trong đối số kho:dot/<mã>/… (Bước 2 nhận --input kho:dot/<mã>/phan_loai/PHAN_LOAI_DAT.xlsx, không có --dot)."""
    for a in tham_so:
        m = re.search(r'(?:^|[=:])dot/([^/]+)/', str(a))
        if m:
            return m[1]
    return None


def sau_buoc(k, b, dia_ban, ma_phien, buoc, ma_thoat, tham_so=()):
    """Bộ chạy gọi sau một bước có mã phiên (còn giữ khóa của bước): cột Bước <n> = chữ ngắn + giờ (lỗi kèm mã thoát), Bước 4 thêm
    số hồ sơ / hồ sơ xong / bảng rà soát đọc từ kho, Bước 1 thêm TDP (--tdp). Cột Bước 4 theo dữ liệu trên kho (lần chạy lỗi — ví dụ
    --ghi-de bị từ chối — không làm phiên đã xong thành "lỗi", chỉ ghi thêm). → KetQua."""
    truong, chu = {}, 'xong'
    if buoc == 4:
        chu, truong = buoc4(dieu_phoi.tom_tat(k, dieu_phoi.Phien(dia_ban, ma_phien)))
        chu = chu or 'chưa có kết quả'
    if buoc == 1 and gia_tri(tham_so, '--tdp'):
        truong['TDP'] = gia_tri(tham_so, '--tdp')
    if ma_thoat:
        chu = f'{chu}, lần chạy cuối lỗi (mã {ma_thoat})' if buoc == 4 else f'lỗi (mã {ma_thoat})'
    truong[COT_BUOC[buoc]] = f'{chu} {datetime.now():%d/%m %H:%M}'
    return ghi(k, b, dia_ban, {ma_phien: truong})
