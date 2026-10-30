"""
Kéo / đẩy / kiểm giữa kho Drive và vùng tạm của một job (kho/vung_tam.py). Mọi bước ghi vào _kho/trang_thai.json sau từng file
nên máy treo giữa chừng thì chạy lại tiếp được, không tải trùng, không tạo file trùng.

  keo(kho, vt, [đường dẫn logic…])   tải file / cả thư mục về vt.data; ghi bản gốc (ID, phiên bản, sha256) của từng file
  ghi_goc(kho, vt, phạm vi)           chỉ ghi bản gốc đầu ra cũ (không tải) để chạy lại thì ghi đè đúng chỗ
  thay_doi(vt, phạm vi)               file mới / đã sửa / đã mất trong phạm vi đẩy, so với bản gốc
  day(kho, vt, phạm vi)               đẩy theo quy tắc ba bên (B = lúc kéo, L = vùng tạm, R = kho bây giờ):
        L sửa, R = B   → ghi đè có kiểm phiên bản      L sửa, R ≠ B → đẩy bản <tên>.xung_dot_<máy>_<giờ><đuôi>, không đè
        (file nhị phân: R khác phiên bản nhưng cùng sha256 với B — Drive tự tăng version vài giây sau khi tạo — vẫn tính là R = B)
        L mới, R chưa có → tạo                         L mới, R đã có cùng sha → nhận luôn; khác → bản xung đột
        L mất, R = B   → bỏ vào thùng rác (chỉ chủ sở hữu bỏ được; không được thì ghi lại để máy quản trị làm)
  kiem(kho, vt)                       mọi file đã đẩy còn trên kho, file nhị phân khớp sha256 → pha 'kiem_xong' (mới được xóa);
                                      file Drive đã trả sha256 khớp lúc tải lên trong lượt vừa đẩy thì không đọc lại (chỉ Sheet,
                                      bản _xem, file đẩy ở lần chạy trước)
  de_nghi_so_huu(kho, vt)             đề nghị kho nhận các file/thư mục job này tạo (thuộc tính gj = job)

Bảng (.xlsx) kéo về từ Google Sheet được đẩy trở lại thành Sheet (thay toàn bộ nội dung — chỉ dùng cho bảng do máy sinh, dưới
khóa); bảng mới tạo trong job đẩy như file nhị phân cho tới khi lớp Sheets (giai đoạn 3) phân loại.
"""

from datetime import datetime
from fnmatch import fnmatch
from pathlib import Path

from kho import chuyen_doi, dinh_danh as dd
from kho import so_huu
from kho.drive_rest import sha256_tep
from kho.kho import LuotDo
from kho.loi import KhoKhongCo, KhoKhongCoQuyen, KhoLoi

_BO_QUA = ('~$',)                                     # file khóa của Word/Excel đang mở
_DUOI_BO_QUA = ('.part', '.tmp', '.pid')              # .pid: PID MicroStation ngầm (xuat_ban_do), chỉ có nghĩa trên máy đang chạy


def _bo_qua(f):
    return f.name.startswith(_BO_QUA) or f.name.endswith(_DUOI_BO_QUA)


def keo(kho, vt, cac_duong_dan, bat_buoc=True, mau=None, de_quy=True):
    """Tải các đường dẫn logic (file hoặc thư mục) về vùng tạm. bat_buoc=False: thiếu trên kho thì bỏ qua (đầu ra chưa có).
    mau: trong thư mục chỉ kéo file có tên khớp mẫu (ví dụ '*.json' — không kéo ảnh trang). de_quy=False: chỉ file nằm ngay trong
    thư mục (tờ bản đồ, không kéo raw/)."""
    vt.ghi_trang_thai(pha='keo')
    goc = dict(vt.trang_thai().get('goc') or {})
    for p in cac_duong_dan:
        t = kho.thong_tin(p)
        if t is None:
            if bat_buoc:
                raise KhoKhongCo(f'Không có trên kho: {p}')
            continue
        ds = [x for x in kho.liet_ke(t.duong_dan, de_quy=de_quy) if x.kieu != dd.THU_MUC] if t.kieu == dd.THU_MUC else [t]
        if mau:
            ds = [x for x in ds if fnmatch(dd.ten(x.duong_dan), mau)]
        trung = {}
        for x in ds:
            trung.setdefault(dd.khoa_so_sanh(x.duong_dan), []).append(x.duong_dan)
        trung = [v for v in trung.values() if len(v) > 1]
        if trung:        # vùng tạm Windows không phân biệt hoa/thường: kéo về thì bản sau đè bản trước, không ai hay (rà soát T7-105)
            raise KhoLoi('Trên kho có file chỉ khác hoa/thường, kéo về máy sẽ đè nhau: ' + '; '.join(' và '.join(v) for v in trung[:5])
                         + ' — đổi tên hoặc bỏ bớt trên Drive rồi chạy lại')
        if t.kieu == dd.THU_MUC:
            vt.cuc_bo(t.duong_dan).mkdir(parents=True, exist_ok=True)
        for x in ds:
            dich = vt.cuc_bo(x.duong_dan)
            cu = goc.get(x.duong_dan)
            if cu and cu['id'] == x.id and cu['phien_ban'] == x.phien_ban and dich.is_file() and sha256_tep(dich) == cu['sha256']:
                continue                                      # đã kéo ở lần chạy trước (chạy tiếp sau khi máy treo)
            x = kho.tai_ve(x.duong_dan, dich, t=x)            # theo ID + sha256 vừa liệt kê, khỏi đọc lại từng file (29/10/2026);
            goc[x.duong_dan] = {'id': x.id, 'kieu': x.kieu, 'phien_ban': x.phien_ban, 'sha256': sha256_tep(dich)}   # x: bản đã tải
            vt.ghi_nhat_ky('keo', p=x.duong_dan, id=x.id, phien_ban=x.phien_ban)
            vt.ghi_trang_thai(goc=goc)
    vt.ghi_trang_thai(pha='keo_xong', goc=goc)
    return goc


def ghi_goc(kho, vt, pham_vi):
    """Ghi bản gốc (ID, phiên bản) của file đã có trên kho trong phạm vi đẩy mà KHÔNG tải về: chạy lại một bước thì file đầu
    ra mới ghi đè đúng file cũ (kiểm phiên bản) thay vì thành bản xung đột; file cũ không sinh lại thì để nguyên trên kho."""
    goc = dict(vt.trang_thai().get('goc') or {})
    for pv in pham_vi:
        t = kho.thong_tin(pv)
        if t is None:
            continue
        for x in ([y for y in kho.liet_ke(t.duong_dan, de_quy=True) if y.kieu != dd.THU_MUC] if t.kieu == dd.THU_MUC else [t]):
            goc.setdefault(x.duong_dan, {'id': x.id, 'kieu': x.kieu, 'phien_ban': x.phien_ban, 'sha256': None, 'khong_tai': True})
    vt.ghi_trang_thai(goc=goc)
    return goc


def _trong_pham_vi(p, pham_vi):
    return any(p == pv or p.startswith(pv.rstrip('/') + '/') for pv in pham_vi)


def thay_doi(vt, pham_vi):
    """[(đường dẫn logic, 'moi' | 'sua' | 'mat')] trong các phạm vi đẩy (đường dẫn logic thư mục hoặc file), xếp theo tên."""
    pham_vi = [dd.chuan_duong_dan(x) for x in pham_vi]
    goc = vt.trang_thai().get('goc') or {}
    out, thay = [], set()
    for pv in pham_vi:
        f0 = vt.cuc_bo(pv)
        files = [f0] if f0.is_file() else sorted(x for x in f0.rglob('*') if x.is_file()) if f0.is_dir() else []
        for f in files:
            if _bo_qua(f):
                continue
            p = vt.logic(f)
            thay.add(p)
            if p not in goc:
                out.append((p, 'moi'))
            elif sha256_tep(f) != goc[p]['sha256']:
                out.append((p, 'sua'))
    out += [(p, 'mat') for p in goc if p not in thay and _trong_pham_vi(p, pham_vi) and not goc[p].get('khong_tai')
            and not vt.cuc_bo(p).exists()]
    return sorted(out)


def _ban_xung_dot(kho, p):
    ten = Path(dd.ten(p))
    return f'{dd.cha(p)}/{ten.stem}.xung_dot_{kho.ai.may}_{datetime.now():%Y%m%d_%H%M%S}{ten.suffix}'.lstrip('/')


def _khop(p, mau):
    return any(fnmatch(p, m) for m in mau)


def _ban_xem(p):
    return f'{dd.cha(p)}/{Path(dd.ten(p)).stem}_xem.xlsx'


def day(kho, vt, pham_vi, sheet=(), xem=(), chuan_hoa=None, thuoc_tinh=None, tao_thang=()):
    """Đẩy thay đổi trong phạm vi lên kho (quy tắc ba bên ở đầu file). → {đường dẫn: kết quả}; ghi vào trang_thai['da_day'].
    sheet: mẫu đường dẫn đẩy thành Google Sheet (bảng loại B) — file nhị phân cùng đường dẫn đẩy trước khi có quy tắc này được dời
    vào <thư mục>/_xlsx_cu/ rồi tạo Sheet mới. xem: mẫu đẩy như file nhị phân VÀ thêm Google Sheet <tên>_xem để xem (báo cáo nộp).
    chuan_hoa(file_id): chạy sau mỗi lần đẩy thành Sheet (kho/chuyen_doi.chuan_hoa); lỗi chỉ ghi cảnh báo, không dừng đẩy. Tên trên
    Drive của Sheet theo kho/chuyen_doi.ten_hien_thi (kết quả Bước 1: '<phường/xã> phân loại đất').
    thuoc_tinh(đường dẫn logic, file trên máy) → thuộc tính thêm ghi cùng lần tải file nhị phân (tờ bản đồ: kho/to_ban_do) hoặc None.
    tao_thang: phạm vi độc quyền của bước đang giữ khóa (ke_hoach.KeHoach.doc_quyen) — thư mục con của thư mục lượt đẩy này vừa tạo
    được tạo thẳng, không chờ chỉ mục (kho.LuotDo).
    R (bản trên kho bây giờ) lấy từ MỘT lượt liệt kê các thư mục trên đường tới mọi file cần đẩy (Kho.anh_chup, đang giữ khóa của
    bước) thay cho dò từng file: file mới không dò (trước 29/10/2026 dò hai lần, 4–6 truy vấn mỗi file); file đã có vẫn đọc lại theo
    ID ngay trước khi quyết (một files.get — rào phiên bản ba bên) và Kho.tai_len nhận đúng bản đó (cu=), khỏi đọc lần nữa. Thư mục
    cha vắng trong lượt liệt kê được tạo-đua trước khi quyết file đầu tiên trong đó: thua (thư mục máy khác vừa tạo) thì file vẫn dò."""
    st = vt.trang_thai()
    goc = st.get('goc') or {}
    # da_kiem chỉ đúng trong lượt vừa tải lên: kết quả đẩy của lần chạy trước (Đẩy tiếp sau khi bị ngắt, có khi cách vài ngày — ai đó
    # có thể đã bỏ thư mục vào thùng rác) bỏ cờ để kiem đọc lại (rà soát RV-1)
    da_day = {p: {k: v for k, v in kq.items() if k != 'da_kiem'} for p, kq in (st.get('da_day') or {}).items()}
    vt.ghi_trang_thai(pha='day', da_day=da_day)
    viec = [(p, loai) for p, loai in thay_doi(vt, pham_vi) if not (da_day.get(p) or {}).get('xong')]   # xong: đẩy ở lần chạy trước
    luot = LuotDo(tao_thang)
    if viec:
        kho.anh_chup(pham_vi, {p for p, _ in viec} | {_ban_xem(p) for p, _ in viec if _khop(p, xem)}, luot)
    for p, loai in viec:
        # sắp ghi p: thư mục cha vắng trong lượt liệt kê được tạo (tạo-đua) trước khi quyết — thua thì dò p trong thư mục máy khác (RV-3)
        b, r, f = goc.get(p), kho.thong_tin(p, luot=luot, tao_cha=loai != 'mat'), vt.cuc_bo(p)
        kq = {'loai': loai}
        if loai == 'mat':
            if r is None:
                kq['hanh_dong'] = 'da_mat'
            elif b and r.phien_ban == b['phien_ban']:
                try:
                    kho.vao_thung_rac(p, neu_phien_ban=b['phien_ban'])
                    kq['hanh_dong'] = 'thung_rac'
                except KhoKhongCoQuyen:
                    kq['hanh_dong'] = 'can_kho_bo'            # file của người khác: máy quản trị bỏ (giai đoạn 2, yeu_cau/)
            else:
                kq['hanh_dong'] = 'giu_vi_kho_da_doi'
        else:
            kieu = dd.SHEET if (b and b['kieu'] == dd.SHEET) or _khop(p, sheet) else dd.NHI_PHAN
            sha = sha256_tep(f)
            dich, neu = p, None
            if r is not None and kieu == dd.SHEET and r.kieu == dd.NHI_PHAN and (b is None or r.phien_ban == b['phien_ban']):
                cu = f'{dd.cha(p)}/_xlsx_cu/{Path(dd.ten(p)).stem}_{datetime.now():%Y%m%d_%H%M%S}.xlsx'
                kho.di_chuyen(p, cu, neu_phien_ban=r.phien_ban)     # bảng đẩy dạng xlsx trước khi có quy tắc: giữ lại, tạo Sheet mới
                kq['xlsx_cu'], r, b = cu, None, None
            if r is None:
                kq['hanh_dong'] = 'tao' if b is None else 'tao_lai'
                neu = 'moi'
            elif b is None:
                if r.kieu == dd.NHI_PHAN and r.sha256 == sha:
                    kq['hanh_dong'] = 'trung_noi_dung'
                elif r.kieu == kieu == dd.SHEET and (r.thuoc_tinh or {}).get('gj') == vt.job:
                    kq['hanh_dong'], neu = 'cap_nhat', r.phien_ban    # Sheet chính job này vừa tạo (bị ngắt trước khi ghi kết quả)
                else:
                    kq['hanh_dong'], dich, kieu, neu = 'xung_dot', _ban_xung_dot(kho, p), dd.NHI_PHAN, 'moi'
            elif r.phien_ban == b['phien_ban']:
                kq['hanh_dong'], neu = 'cap_nhat', b['phien_ban']
            elif r.kieu == dd.NHI_PHAN and b.get('sha256') and (r.sha256 or '').lower() == b['sha256']:
                kq['hanh_dong'], neu = 'cap_nhat', r.phien_ban    # nội dung kho chưa đổi: Drive tự tăng version sau khi tạo
            else:
                kq['hanh_dong'], dich, kieu, neu = 'xung_dot', _ban_xung_dot(kho, p), dd.NHI_PHAN, 'moi'
            them = thuoc_tinh(p, f) if thuoc_tinh is not None and kieu == dd.NHI_PHAN else None
            if kq['hanh_dong'] == 'trung_noi_dung':
                t = r
            else:
                t = kho.tai_len(f, dich, kieu=kieu, neu_phien_ban=neu, thuoc_tinh=them, luot=luot,
                                cu=r if dich == p else kho.thong_tin(dich, luot=luot),
                                ten_hien_thi=chuyen_doi.ten_hien_thi(p, f) if kieu == dd.SHEET else None)
            kq.update(dich=dich, id=t.id, kieu=t.kieu, sha256=sha if t.kieu == dd.NHI_PHAN else None)
            if t.kieu == dd.NHI_PHAN and (t.sha256 or '').lower() == sha:
                kq['da_kiem'] = True      # Drive trả sha256 khớp lúc tải lên / bản trùng nội dung vừa đọc: kiem() khỏi đọc lại
            if t.kieu == dd.SHEET and dich == p:
                _chuan_hoa(chuan_hoa, t.id, kq)
            if _khop(p, xem) and kq['hanh_dong'] != 'xung_dot':
                px = _ban_xem(p)
                tx = kho.tai_len(f, px, kieu=dd.SHEET, luot=luot, cu=kho.thong_tin(px, luot=luot))
                kq['xem'] = {'dich': tx.duong_dan, 'id': tx.id}
                _chuan_hoa(chuan_hoa, tx.id, kq)
        kq['xong'] = True
        da_day[p] = kq
        vt.ghi_nhat_ky('day', p=p, ket_qua={k: v for k, v in kq.items() if k != 'xong'})
        vt.ghi_trang_thai(da_day=da_day)
    return da_day


def _chuan_hoa(ham, file_id, kq):
    if ham is None:
        return
    try:
        kq['chuan_hoa'] = ham(file_id)
    except KhoLoi as e:
        kq['canh_bao'] = f'chưa chuẩn hóa được Google Sheet {file_id}: {e}'


def kiem(kho, vt):
    """Mọi file đã đẩy còn trên kho, file nhị phân khớp sha256 với bản trên máy → pha 'kiem_xong'. Sai → pha 'loi', KhoLoi.
    File nhị phân mà Drive đã trả sha256 khớp ngay lúc tải lên TRONG LƯỢT ĐẨY VỪA CHẠY (kết quả đẩy có da_kiem — Kho.tai_len ném
    KhoLoi khi lệch; day bỏ cờ của file đẩy ở lần chạy trước, Đẩy tiếp thì đọc lại hết phần đó) không đọc lại (29/10/2026: trước đó
    một files.get mỗi file); chỉ đọc lại Google Sheet, bản _xem, file lúc tải lên Drive không trả sha256 và file của lần chạy trước.
    Hệ quả: file bị bỏ vào thùng rác / sửa trên web giữa lúc đẩy file đó và lúc kiểm cùng lượt (vài giây tới vài phút với lượt đẩy
    dài) không còn bị bắt ở đây (lần chạy sau quy tắc ba bên vẫn thấy kho đã đổi)."""
    vt.ghi_trang_thai(pha='kiem')
    loi = []
    for p, kq in (vt.trang_thai().get('da_day') or {}).items():
        for fid, sha in ((None if kq.get('da_kiem') else kq.get('id'), kq.get('sha256')), ((kq.get('xem') or {}).get('id'), None)):
            if not fid:
                continue
            try:
                f = kho.dr.files_get(fid)
            except KhoLoi as e:
                loi.append(f'{p}: {e}')
                continue
            if f.get('trashed'):
                loi.append(f'{p}: đã vào thùng rác trên kho')
            elif sha and (f.get('sha256Checksum') or '').lower() != sha:
                loi.append(f'{p}: sha256 trên kho lệch bản trên máy')
    if loi:
        vt.ghi_trang_thai(pha='loi', loi_kiem=loi)
        raise KhoLoi('Kiểm trên kho không khớp — giữ vùng tạm để đẩy lại: ' + '; '.join(loi[:5]))
    vt.ghi_trang_thai(pha='kiem_xong')
    vt.ghi_nhat_ky('kiem_xong', so_file=len(vt.trang_thai().get('da_day') or {}))


def de_nghi_so_huu(kho, vt):
    """Đề nghị tài khoản kho nhận mọi file/thư mục job này tạo mà người đang đăng nhập còn sở hữu (thuộc tính gj = job, cộng các
    ID vừa đẩy phòng khi chỉ mục tìm kiếm chưa kịp có). Người đăng nhập chính là kho thì không cần."""
    if not kho.kho_email or kho.ai.email.casefold() == kho.kho_email.casefold():
        return so_huu.KetQuaChuyen()
    q = f"'me' in owners and properties has {{ key='gj' and value='{dd.thoat_truy_van(vt.job)}' }} and trashed = false"
    ds = [f for f in kho.dr.files_list(q, fields=so_huu.TRUONG_DS_QUYEN)     # kèm quyền: khỏi đọc quyền từng file
          if (f.get('properties') or {}).get('gk') in (dd.THU_MUC, dd.NHI_PHAN, dd.SHEET)]   # trừ file khóa, file yêu cầu (chủ file là bằng chứng người gửi)
    ids = {f['id'] for f in ds}
    ids |= {kq['id'] for kq in (vt.trang_thai().get('da_day') or {}).values() if kq.get('id')}
    ids |= {kq['xem']['id'] for kq in (vt.trang_thai().get('da_day') or {}).values() if kq.get('xem')}
    kq = so_huu.de_nghi_chuyen(kho.dr, sorted(ids), kho.kho_email, quyen=so_huu.quyen_tu_danh_sach(ds))
    vt.ghi_nhat_ky('de_nghi_so_huu', so=len(kq.xong), bo_qua=len(kq.bo_qua), loi=len(kq.loi))
    return kq
