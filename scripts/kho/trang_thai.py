"""
Bảng TRANG_THAI của địa bàn — Google Sheet <tinh>/<phuong>/TRANG_THAI (kế hoạch §7): mỗi phiên một dòng — Bước 1–5 tới đâu (chữ
ngắn + giờ), số hồ sơ / hồ sơ xong của Bước 4, link bảng rà soát, lần cập nhật cuối (máy, Gmail). Bộ chạy (chay_tren_kho) ghi sau mỗi
bước có mã phiên, lúc còn giữ khóa của bước; tinh_trang.py --dung-lai-chi-muc dựng lại mọi dòng từ dữ liệu trên kho. Chỉ là chỉ mục
để xem nhanh trên web: sự thật vẫn là file trên kho (dấu hoàn tất, tong_ket, các bảng). Mọi cột là cột của máy — người sửa trên web
chỉ bị cảnh báo, lần ghi sau đè lại.
"""

import re
import time
from datetime import datetime

from kho import dieu_phoi, dinh_danh as dd, khoa
from kho.bang import BangRef
from kho.ke_hoach import gia_tri
from kho.kieu import SO, Cot

TEN = 'TRANG_THAI.xlsx'                 # Google Sheet tên TRANG_THAI ngay trong thư mục địa bàn
TAB = 'Trạng thái'
PHIEN_BAN = 1
COT_BUOC = {n: f'Bước {n}' for n in (1, 2, 3, 4, 5)}
COT = [Cot('Mã phiên'), Cot('TDP'), *[Cot(t) for t in COT_BUOC.values()], Cot('Số hồ sơ', SO), Cot('Hồ sơ xong', SO),
       Cot('Bảng rà soát'), Cot('Cập nhật lúc'), Cot('Máy'), Cot('Người')]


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
    """Ghi các dòng {mã phiên: {tên cột: giá trị}} (thêm phiên chưa có) một lượt; cột không có trong dict của phiên giữ nguyên. Hai máy
    cùng thêm dòng một phiên mới (hai dòng cùng 'Mã phiên'): ghi vào dòng đầu, cảnh báo dòng thừa (kq.canh_bao) thay vì từ chối mãi.
    truoc: {mã phiên: dòng} đọc (doc) lúc bắt đầu dựng số liệu (tinh_trang --dung-lai-chi-muc) — ô đã đổi từ lúc đó (bộ chạy vừa ghi
    số liệu mới hơn) không bị ảnh chụp cũ đè, báo trong kq.xung_dot. → KetQua của lớp bảng."""
    luc = datetime.now().strftime('%d/%m/%Y %H:%M')
    dong = [{**truong, 'Mã phiên': ma, 'Cập nhật lúc': luc, 'Máy': k.ai.may, 'Người': k.ai.email} for ma, truong in theo_phien.items()]
    cot_ghi = [c.ten for c in COT if c.ten != 'Mã phiên' and any(c.ten in d for d in dong)]
    ky_vong = {d['Mã phiên']: {c: truoc[d['Mã phiên']].get(c) for c in cot_ghi if c in d} for d in dong if d['Mã phiên'] in (truoc or {})}
    return b.upsert_theo_khoa(mo(k, b, dia_ban), COT, 'Mã phiên', dong, cot_ghi=cot_ghi, ky_vong=ky_vong, them_moi=True,
                              trung_ghi_dong_dau=True)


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
