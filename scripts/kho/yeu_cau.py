"""
Yêu cầu gửi máy quản trị: việc người làm không tự làm được. Hai loại:
- 'thung_rac' — bỏ vào thùng rác file đầu ra cũ thuộc người khác mà lần chạy mới không sinh lại (dong_bo.day ghi 'can_kho_bo'); chỉ
  chủ sở hữu file (tài khoản kho) làm được nên việc nền (kho_nhan_so_huu.py) tự làm.
- 'dia_ban' (29/10/2026) — thành viên xin địa bàn mới: tạo thư mục <tinh>/<phuong> trên kho và chia sẻ cho Gmail người gửi. Việc nền
  KHÔNG tự làm (tạo địa bàn là việc quản trị quyết): trang Quản trị kho, tab Địa bàn & thành viên, liệt kê và quản trị bấm Tạo và
  chia sẻ (ui/api/routers/quan_tri_kho.py: kho_ui.tao_dia_ban) hoặc Từ chối — cả hai kết thúc bằng ket_thuc().
Người làm vẫn di chuyển được file của người khác (đã kiểm F-13 trên Drive thật) nên di chuyển không cần yêu cầu.

  gui(kho, 'thung_rac', [{'id', 'duong_dan'}], lý do)   → _he_thong/yeu_cau/<giờ>_<máy>_<hex>.json
  gui(kho, 'dia_ban', [], dia_ban='Bắc Ninh/Cẩm Lý')    → cùng chỗ; nội dung có 'dia_ban' (tên có dấu) và 'ma' (bac_ninh/cam_ly)
  dang_cho(kho, loai)                                   yêu cầu chưa làm, lọc theo loại
  xu_ly(kho)                                            (token kho) làm mọi yêu cầu thung_rac, ghi kết quả vào chính file yêu cầu rồi
                                                         chuyển sang _he_thong/yeu_cau/da_xu_ly/; yêu cầu dia_ban chỉ báo, để nguyên
  ket_thuc(kho, t, d, kết quả)                          (token kho) ghi kết quả một yêu cầu rồi chuyển sang da_xu_ly/
                                                         (việc nền ghi có kiểm phiên bản: hai lượt chồng nhau không tạo lại file)

Máy quản trị chỉ làm khi yêu cầu hợp lệ: đường dẫn khai đúng là file có ID đó, nằm trong phần đầu ra của một địa bàn (dot/,
theo_doi/, ban_do/ — không bao giờ dau_vao/, _he_thong/, templates/, chuan/) và người gửi đang có quyền sửa địa bàn đó.
Người gửi KHÔNG lấy từ nội dung file (ai ghi được _he_thong cũng khai được tên người khác) mà từ Drive: chủ sở hữu file yêu
cầu, và người sửa cuối phải chính là người đó (không ai sửa xen vào). Vì thế file yêu cầu mang gk = 'yeu_cau' và không bao giờ
được đề nghị chuyển sở hữu về kho. Bỏ vào thùng rác vẫn khôi phục được trong 30 ngày.
"""

import json
import re
import secrets
from datetime import datetime

from kho import so_huu
from kho.kho import la_dia_ban, tach_ten_hien_thi
from kho.loi import KhoLoi, KhoXungDot

THU_MUC = '_he_thong/yeu_cau'
DA_XU_LY = f'{THU_MUC}/da_xu_ly'
LOAI = ('thung_rac', 'dia_ban')
GK = 'yeu_cau'
_DUOC_BO = re.compile(r'^[^/]+/[^/]+/(dot|theo_doi|ban_do)/')


def ten_dia_ban(ten):
    """Tên địa bàn người dùng gõ → (mã 'bac_ninh/cam_ly', tên hiển thị 'Bắc Ninh/Cẩm Lý'); không phải dạng <tỉnh>/<phường> → ValueError."""
    ma, hien_thi = tach_ten_hien_thi(ten)
    if not la_dia_ban(ma):
        raise ValueError(f'Địa bàn phải có dạng <tỉnh>/<phường>: {ten!r}')
    return ma, hien_thi or ma


def gui(kho, loai, muc, ly_do='', dia_ban=''):
    if loai not in LOAI:
        raise ValueError(f'Loại yêu cầu không hợp lệ: {loai!r}')
    d = {'loai': loai, 'muc': [{'id': m['id'], 'duong_dan': m['duong_dan']} for m in muc], 'ly_do': ly_do,
         'tu': kho.ai.email, 'may': kho.ai.may, 'job': kho.ai.viec, 'luc': datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}
    if loai == 'dia_ban':
        ma, hien_thi = ten_dia_ban(dia_ban)
        d.update(dia_ban=hien_thi, ma=ma)
    ten = f'{datetime.now():%Y%m%d_%H%M%S}_{kho.ai.may}_{secrets.token_hex(2)}.json'
    # gk=yeu_cau ngay trong lời gọi tạo file (không qua gk=nhi_phan): không bao giờ lọt vào đợt chuyển sở hữu — chủ file là bằng chứng
    return kho.ghi_bytes(f'{THU_MUC}/{ten}', json.dumps(d, ensure_ascii=False, indent=1).encode('utf-8'), thuoc_tinh={'gk': GK})


def nguoi_gui_that(kho, t, d):
    """Email người gửi xác thực bằng Drive (chủ file yêu cầu, và là người sửa cuối), hoặc None nếu không khớp trường 'tu'."""
    f = kho.dr.files_get(t.id, fields='id,owners(emailAddress),lastModifyingUser(emailAddress)')
    chu = ((f.get('owners') or [{}])[0].get('emailAddress') or '').casefold()
    sua_cuoi = ((f.get('lastModifyingUser') or {}).get('emailAddress') or '').casefold()
    if not chu or chu != sua_cuoi or chu != (d.get('tu') or '').casefold():
        return None
    return chu


def cho_xu_ly(kho):
    """[(TepKho, nội dung)] các yêu cầu chưa làm (file .json ngay trong _he_thong/yeu_cau/), cũ trước."""
    out = []
    for t in kho.liet_ke(THU_MUC):
        if t.kieu != 'thu_muc' and t.duong_dan.endswith('.json'):
            try:
                out.append((t, json.loads(kho.doc_bytes(t.duong_dan).decode('utf-8'))))
            except (KhoLoi, ValueError):
                out.append((t, {'loai': '?', 'muc': []}))
    return sorted(out, key=lambda x: x[0].duong_dan)


def dang_cho(kho, loai=None):
    """Như cho_xu_ly, lọc theo loại ('thung_rac' / 'dia_ban'; None = mọi loại)."""
    return [(t, d) for t, d in cho_xu_ly(kho) if loai is None or d.get('loai') == loai]


def ket_thuc(kho, t, d, ket_qua, neu_phien_ban=None):
    """(Token kho) Ghi kết quả vào chính file yêu cầu (thung_rac: [(đường dẫn, kết quả)]; dia_ban: 'xong' | 'tu_choi: …') rồi chuyển
    sang da_xu_ly/. neu_phien_ban (việc nền: phiên bản đọc ngay trước khi làm): lượt khác vừa ghi / dời yêu cầu này → KhoXungDot,
    không tạo lại file ở chỗ cũ."""
    d.update(ket_qua=ket_qua, xu_ly_luc=datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), xu_ly_boi=kho.ai.email)
    kho.ghi_bytes(t.duong_dan, json.dumps(d, ensure_ascii=False, indent=1).encode('utf-8'), neu_phien_ban=neu_phien_ban)
    kho.di_chuyen(t.duong_dan, f'{DA_XU_LY}/{t.duong_dan.rsplit("/", 1)[1]}')


def _nguoi_gui_sua_duoc(kho, email, p):
    db = '/'.join(p.split('/')[:2])
    t = kho.thong_tin(db) if la_dia_ban(db) else None
    if t is None:
        return False
    return any((q.get('emailAddress') or '').casefold() == (email or '').casefold() and q.get('role') in ('writer', 'owner')
               for q in kho.dr.quyen_liet_ke(t.id))


def _bo_mot(kho, m, nguoi_gui):
    p, fid = m.get('duong_dan') or '', m.get('id') or ''
    if not _DUOC_BO.match(p):
        return 'tu_choi: chỉ bỏ đầu ra trong dot/, theo_doi/, ban_do/ của một địa bàn'
    t = kho.thong_tin(p)
    if t is None:
        return 'da_khong_con'
    if t.id != fid:
        return 'tu_choi: đường dẫn không khớp ID'
    if not _nguoi_gui_sua_duoc(kho, nguoi_gui, p):
        return f'tu_choi: {nguoi_gui} không có quyền sửa địa bàn'
    if not t.cua_kho:
        so_huu.nhan_mot(kho.dr, kho.kho_email, fid)       # còn thuộc người tạo mà đã được đề nghị thì nhận trước
    kho.vao_thung_rac(p)
    return 'xong'


def xu_ly(kho):
    """(Token kho) Làm mọi yêu cầu thung_rac đang chờ; yêu cầu dia_ban để nguyên cho quản trị, chỉ đưa vào báo cáo với 'cho_quan_tri'.
    Hai lượt chồng nhau (lịch 10 phút + ▶ Chạy ngay): yêu cầu lượt kia đã làm (không còn ở chỗ cũ / đã đổi) thì bỏ qua. Lỗi Drive khi
    ghi kết quả / dời một yêu cầu chỉ ghi vào báo cáo ('loi: …'), các yêu cầu sau vẫn làm.
    → [{'yeu_cau', 'tu', 'ket_qua': [(đường dẫn, kết quả)]} | {'yeu_cau', 'tu', 'ket_qua': [], 'cho_quan_tri': True, 'dia_ban'}]."""
    bao_cao = []
    for t, d in cho_xu_ly(kho):
        ten = t.duong_dan.rsplit('/', 1)[1]
        if d.get('loai') == 'dia_ban':
            bao_cao.append({'yeu_cau': ten, 'tu': d.get('tu'), 'ket_qua': [], 'cho_quan_tri': True, 'dia_ban': d.get('dia_ban')})
            continue
        try:
            hien = kho.thong_tin(t.duong_dan)
        except KhoLoi as e:
            bao_cao.append({'yeu_cau': ten, 'tu': d.get('tu'), 'ket_qua': [(t.duong_dan, f'loi: {e}')]})
            continue
        if hien is None or hien.id != t.id:
            continue                                        # lượt khác vừa làm xong và dời yêu cầu này
        t = hien
        ket = []
        try:
            if d.get('xu_ly_boi') and isinstance(d.get('ket_qua'), list):     # lượt trước đã ghi kết quả nhưng chưa dời được
                ket = [tuple(x) for x in d['ket_qua']]
                kho.di_chuyen(t.duong_dan, f'{DA_XU_LY}/{ten}')
                bao_cao.append({'yeu_cau': ten, 'tu': d.get('tu'), 'ket_qua': ket})
                continue
            nguoi_gui = nguoi_gui_that(kho, t, d)
            for m in d.get('muc') or []:
                try:
                    if nguoi_gui is None:
                        kq = 'tu_choi: người gửi khai trong yêu cầu không khớp chủ / người sửa cuối của file yêu cầu trên Drive'
                    elif d.get('loai') != 'thung_rac':
                        kq = 'tu_choi: loại yêu cầu lạ'
                    else:
                        kq = _bo_mot(kho, m, nguoi_gui)
                except KhoLoi as e:
                    kq = f'loi: {e}'
                ket.append((m.get('duong_dan'), kq))
            ket_thuc(kho, t, d, ket, neu_phien_ban=t.phien_ban)
        except KhoXungDot as e:
            ket = [(t.duong_dan, f'bo_qua: lượt khác vừa ghi / dời yêu cầu này — để lượt sau ({e})')]
        except KhoLoi as e:
            ket = ket + [(t.duong_dan, f'loi: ghi kết quả / dời yêu cầu không được — lượt sau làm lại ({e})')]
        bao_cao.append({'yeu_cau': ten, 'tu': d.get('tu'), 'ket_qua': ket})
    return bao_cao
