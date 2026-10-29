"""
Chuyển sở hữu file về tài khoản kho. Trong My Drive của Gmail cá nhân, file do người được chia sẻ TẠO thuộc về người đó và trừ
dung lượng của họ; chuyển giữa hai Gmail cá nhân phải qua hai bước, người nhận tự chấp nhận
(https://developers.google.com/workspace/drive/api/guides/transfer-file). Sửa nội dung file có sẵn không đổi chủ — chỉ file/thư
mục MỚI cần chuyển.

  1. de_nghi_chuyen(dr_nguoi, ids, kho_email)  app của người tạo đặt kho làm chủ đề nghị (pendingOwner) — gọi sau mỗi lần đẩy.
  2. nhan_so_huu(dr_kho, kho_email)            máy quản trị (token kho) nhận mọi file đang được đề nghị.
     cho_chuyen(dr_kho, kho_email)             file kho thấy mà chưa thuộc kho, kèm đã được đề nghị chưa (file tải thẳng trên web
                                               thì chưa ai đề nghị — app của người tạo phải đề nghị).
"""

from dataclasses import dataclass, field

from kho.loi import KhoKhongCoQuyen, KhoLoi, KhoLoiHttp

TRUONG_DS_QUYEN = 'id,properties,permissions(id,type,emailAddress,role,pendingOwner)'   # files_list: kèm quyền, khỏi đọc từng file


@dataclass
class KetQuaChuyen:
    xong: list = field(default_factory=list)          # ID đã đề nghị / đã nhận
    bo_qua: list = field(default_factory=list)        # ID không cần làm (đã đề nghị, đã thuộc kho, không phải của mình)
    chua_de_nghi: list = field(default_factory=list)  # (nhận) ID chưa thuộc kho mà chủ chưa đề nghị
    loi: list = field(default_factory=list)           # (ID, lý do)


def _quyen_cua(quyen, email):
    for q in quyen:
        if q.get('type') == 'user' and (q.get('emailAddress') or '').casefold() == email.casefold():
            return q
    return None


def de_nghi_chuyen(dr, ids, kho_email, quyen=None):
    """Người tạo đề nghị kho làm chủ các file/thư mục ids của mình. Lặp lại an toàn (đã đề nghị thì bỏ qua).
    quyen: {ID: danh sách quyền} lấy sẵn trong lượt liệt kê file của mình ("'me' in owners", trường TRUONG_DS_QUYEN) — file có
    trong đó thì bỏ hai lời gọi kiểm chủ và đọc quyền (đo 29/10/2026: hỏi lại từng file 125 file ≈ 7 phút; một lượt liệt kê 2,5 giây)."""
    kq, quyen = KetQuaChuyen(), quyen or {}
    for fid in ids:
        try:
            if fid not in quyen and not dr.files_get(fid, fields='id,ownedByMe').get('ownedByMe'):
                kq.bo_qua.append(fid)
                continue
            q = _quyen_cua(quyen[fid] if fid in quyen else dr.quyen_liet_ke(fid), kho_email)
            if q is not None and q.get('pendingOwner'):
                kq.bo_qua.append(fid)
                continue
            body = {'role': 'writer', 'pendingOwner': True}
            try:
                if q is None:
                    raise KhoLoiHttp(404, 'chưa có quyền riêng')
                dr.quyen_sua(fid, q['id'], body)
            except (KhoLoiHttp, KhoKhongCoQuyen):   # quyền thừa kế từ thư mục kho không sửa trực tiếp được → tạo quyền riêng
                dr.quyen_tao(fid, {'type': 'user', 'emailAddress': kho_email, **body})
            kq.xong.append(fid)
        except KhoLoi as e:
            kq.loi.append((fid, str(e)))
    return kq


def cua_toi_trong_kho(dr, fields='id,name,createdTime,properties'):
    """File/thư mục app đã tạo (thuộc tính gk) mà người đang đăng nhập còn sở hữu. Tìm theo gk chứ không liệt kê cả Drive cá
    nhân của họ (có thể hàng nghìn file riêng)."""
    out = []
    for kieu in ('thu_muc', 'nhi_phan', 'sheet'):
        out += dr.files_list(f"'me' in owners and properties has {{ key='gk' and value='{kieu}' }} and trashed = false", fields=fields)
    return out


def de_nghi_cua_toi(kho):
    """Người làm: đề nghị chuyển mọi thứ app đã tạo mà mình còn sở hữu — gom cả phần lần chạy trước bị ngắt trước khi kịp đề nghị.
    Đã đề nghị rồi thì bỏ qua; người đăng nhập là tài khoản kho thì không cần."""
    if not kho.kho_email or kho.ai.email.casefold() == kho.kho_email.casefold():
        return KetQuaChuyen()
    ds = cua_toi_trong_kho(kho.dr, fields=TRUONG_DS_QUYEN)
    return de_nghi_chuyen(kho.dr, [f['id'] for f in ds], kho.kho_email, quyen=quyen_tu_danh_sach(ds))


def quyen_tu_danh_sach(ds):
    """[file liệt kê kèm trường permissions] → {ID: danh sách quyền} cho de_nghi_chuyen. Drive chỉ trả permissions cho file mình chia
    sẻ được (chủ thì được); file thiếu trường thì de_nghi_chuyen tự đọc quyền như cũ."""
    return {f['id']: f['permissions'] for f in ds if 'permissions' in f}


def cho_chuyen(dr_kho, kho_email):
    """(Token kho) File app tạo (thuộc tính gk) mà chưa thuộc kho: [{'id', 'name', 'chu', 'tao_luc', 'quyen_id' (None = chưa được
    đề nghị)}]. Chỉ xét file app tạo: người ngoài có thể chia sẻ cho tài khoản kho những file không thuộc cây GTDD (gặp thật
    26/10/2026); file tải thẳng trên web vào cây cũng không có gk — người tạo phải tự chuyển trên web."""
    out = []
    ds = []
    for kieu in ('thu_muc', 'nhi_phan', 'sheet'):
        ds += dr_kho.files_list(f"not 'me' in owners and properties has {{ key='gk' and value='{kieu}' }} and trashed = false")
    for f in ds:
        q = _quyen_cua(dr_kho.quyen_liet_ke(f['id']), kho_email)
        out.append({'id': f['id'], 'name': f.get('name'), 'chu': ((f.get('owners') or [{}])[0]).get('emailAddress'),
                    'tao_luc': f.get('createdTime'), 'quyen_id': q['id'] if q and q.get('pendingOwner') else None})
    return out


def nhan_mot(dr_kho, kho_email, file_id):
    """(Token kho) Nhận một file nếu chủ đã đề nghị. → True đã nhận, False chưa được đề nghị."""
    q = _quyen_cua(dr_kho.quyen_liet_ke(file_id), kho_email)
    if q is None or not q.get('pendingOwner'):
        return False
    dr_kho.quyen_sua(file_id, q['id'], {'role': 'owner'}, chuyen_so_huu=True)
    return True


def nhan_so_huu(dr_kho, kho_email):
    """(Token kho) Nhận mọi file đang được đề nghị; file chưa được đề nghị liệt kê trong chua_de_nghi."""
    kq = KetQuaChuyen()
    for f in cho_chuyen(dr_kho, kho_email):
        if f['quyen_id'] is None:
            kq.chua_de_nghi.append(f['id'])
            continue
        try:
            dr_kho.quyen_sua(f['id'], f['quyen_id'], {'role': 'owner'}, chuyen_so_huu=True)
            kq.xong.append(f['id'])
        except KhoLoi as e:
            kq.loi.append((f['id'], str(e)))
    return kq
