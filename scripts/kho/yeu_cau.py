"""
Yêu cầu gửi máy quản trị: việc người làm không tự làm được vì chỉ chủ sở hữu file (tài khoản kho) mới làm được. Hiện có một loại:
'thung_rac' — bỏ vào thùng rác file đầu ra cũ thuộc người khác mà lần chạy mới không sinh lại (dong_bo.day ghi 'can_kho_bo').
Người làm vẫn di chuyển được file của người khác (đã kiểm F-13 trên Drive thật) nên di chuyển không cần yêu cầu.

  gui(kho, 'thung_rac', [{'id', 'duong_dan'}], lý do)   → _he_thong/yeu_cau/<giờ>_<máy>_<hex>.json
  xu_ly(kho)                                            (token kho) làm mọi yêu cầu, ghi kết quả vào chính file yêu cầu rồi chuyển
                                                         sang _he_thong/yeu_cau/da_xu_ly/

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
from kho.kho import la_dia_ban
from kho.loi import KhoLoi

THU_MUC = '_he_thong/yeu_cau'
DA_XU_LY = f'{THU_MUC}/da_xu_ly'
LOAI = ('thung_rac',)
GK = 'yeu_cau'
_DUOC_BO = re.compile(r'^[^/]+/[^/]+/(dot|theo_doi|ban_do)/')


def gui(kho, loai, muc, ly_do=''):
    if loai not in LOAI:
        raise ValueError(f'Loại yêu cầu không hợp lệ: {loai!r}')
    d = {'loai': loai, 'muc': [{'id': m['id'], 'duong_dan': m['duong_dan']} for m in muc], 'ly_do': ly_do,
         'tu': kho.ai.email, 'may': kho.ai.may, 'job': kho.ai.viec, 'luc': datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}
    ten = f'{datetime.now():%Y%m%d_%H%M%S}_{kho.ai.may}_{secrets.token_hex(2)}.json'
    t = kho.ghi_bytes(f'{THU_MUC}/{ten}', json.dumps(d, ensure_ascii=False, indent=1).encode('utf-8'))
    kho.dr.sua(t.id, {'properties': {'gk': GK}})          # không gom vào đợt chuyển sở hữu: chủ file là bằng chứng người gửi
    return t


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
    """(Token kho) Làm mọi yêu cầu đang chờ. → [{'yeu_cau', 'tu', 'ket_qua': [(đường dẫn, kết quả)]}]."""
    bao_cao = []
    for t, d in cho_xu_ly(kho):
        ket = []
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
        d.update(ket_qua=ket, xu_ly_luc=datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), xu_ly_boi=kho.ai.email)
        kho.ghi_bytes(t.duong_dan, json.dumps(d, ensure_ascii=False, indent=1).encode('utf-8'))
        kho.di_chuyen(t.duong_dan, f'{DA_XU_LY}/{t.duong_dan.rsplit("/", 1)[1]}')
        bao_cao.append({'yeu_cau': t.duong_dan.rsplit('/', 1)[1], 'tu': d.get('tu'), 'ket_qua': ket})
    return bao_cao
