"""Thư mục "Bá Nin — xem theo hồ sơ" trên Drive tài khoản kho: tệp kho mang tên thật, xếp theo xã / loại / phiên / mã hồ sơ (người dùng
chốt 18/11/2026 — docs/quan-tri-may-chu.md mục 3).

Kho tệp trên Drive (`Bá Nin — sao lưu máy chủ/kho_tep`, trung_tam/kho_drive.py) đặt tên tệp = sha256 nội dung; tên thật nằm trong CSDL.
Thư mục này chỉ chứa **lối tắt** (shortcut) mang tên thật trỏ vào tệp kho — không tốn dung lượng, không đổi gì ở kho:

  <xã>/Hồ sơ OCR/<phiên>/<mã hồ sơ>/<tên file>      ho_so_tep
  <xã>/Bản quét/<đơn vị>/<đường dẫn>                 ho_so_quet loại gcn ("Bản quét đơn" cho loại ddk)
  <xã>/Đơn ĐKĐĐ/<thôn>/<mã> - GCN.pdf, <mã> - GT.pdf  don_dkdd chưa hủy
  <xã>/Báo cáo/<phiên | Cả xã>/<tên>                 bao_cao
  <xã>/Tệp địa bàn/<đường dẫn>                       tep_dia_ban

`python -m trung_tam.kho_drive muc-luc` (timer banin-muc-luc, 15 phút / lần) so cây trong CSDL với các mục đã dựng (nhận ra bằng thuộc
tính `banin_muc_luc` + `khoa` = sha1 của đường dẫn): thêm mục thiếu, dựng lại lối tắt trỏ sai tệp, bỏ vào thùng rác mục không còn trong
CSDL. Tệp chưa lên Drive thì để lượt sau. Lượt đầu dựng mọi mục; lượt sau chỉ đổi phần khác."""

import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor

TEN_GOC = 'Bá Nin — xem theo hồ sơ'
THUOC_TINH = 'banin_muc_luc'
MIME_THU_MUC = 'application/vnd.google-apps.folder'
MIME_LOI_TAT = 'application/vnd.google-apps.shortcut'
SO_LUONG = 6
LOI_TOI_DA = 20

_SQL = {
    'ho_so': """
        select d.ten_xa, p.ma, h.ma, x.ten, t.sha256 from ho_so_tep x join ho_so h on h.id = x.ho_so_id
          join phien_ocr p on p.id = h.phien_ocr_id join dia_ban d on d.id = p.dia_ban_id join tep t on t.id = x.tep_id""",
    'quet': """
        select d.ten_xa, q.loai, q.don_vi, q.duong, t.sha256 from ho_so_quet q join dia_ban d on d.id = q.dia_ban_id
          join tep t on t.id = q.tep_id""",
    'don': """
        select d.ten_xa, n.thon, n.ma, a.sha256, b.sha256 from don_dkdd n join dia_ban d on d.id = n.dia_ban_id
          left join tep a on a.id = n.tep_don_id left join tep b on b.id = n.tep_cccd_id where n.trang_thai <> 'huy'""",
    'bao_cao': """
        select d.ten_xa, p.ma, b.ten, t.sha256 from bao_cao b join dia_ban d on d.id = b.dia_ban_id
          left join phien_ocr p on p.id = b.phien_ocr_id join tep t on t.id = b.tep_id""",
    'dia_ban': """
        select d.ten_xa, f.duong, t.sha256 from tep_dia_ban f join dia_ban d on d.id = f.dia_ban_id join tep t on t.id = f.tep_id""",
}


def _ten(s):
    """Một khúc đường dẫn trên Drive: bỏ khoảng trắng thừa; '/' '\\' trong tên không tách khúc."""
    s = ' '.join(str(s or '').replace('/', '-').replace('\\', '-').split())
    return s or '_'


def _them(cay, duong, sha):
    """Thêm (đường dẫn → sha256); hai tệp khác nhau cùng một đường dẫn thì tệp sau mang đuôi " (2)", " (3)"…"""
    duong = tuple(_ten(k) for k in duong)
    goc, n = duong, 1
    while cay.get(duong, sha) != sha:
        n += 1
        ten = goc[-1]
        cham = ten.rfind('.')
        ten = f'{ten[:cham]} ({n}){ten[cham:]}' if cham > 0 else f'{ten} ({n})'
        duong = goc[:-1] + (ten,)
    cay[duong] = sha


def cay_mong_muon(ket_noi):
    """{(xã, loại, …, tên file): sha256} — mọi tệp kho có tên thật trong CSDL."""
    from sqlalchemy import text
    cay = {}
    for xa, phien, ma, ten, sha in ket_noi.execute(text(_SQL['ho_so'])):
        _them(cay, (xa, 'Hồ sơ OCR', phien, ma, ten), sha)
    for xa, loai, don_vi, duong, sha in ket_noi.execute(text(_SQL['quet'])):
        _them(cay, (xa, 'Bản quét' if loai == 'gcn' else 'Bản quét đơn', don_vi, *duong.split('/')), sha)
    for xa, thon, ma, don, cccd in ket_noi.execute(text(_SQL['don'])):
        for sha, duoi in ((don, 'GCN'), (cccd, 'GT')):
            if sha:
                _them(cay, (xa, 'Đơn ĐKĐĐ', thon, f'{ma} - {duoi}.pdf'), sha)
    for xa, phien, ten, sha in ket_noi.execute(text(_SQL['bao_cao'])):
        _them(cay, (xa, 'Báo cáo', phien or 'Cả xã', ten), sha)
    for xa, duong, sha in ket_noi.execute(text(_SQL['dia_ban'])):
        _them(cay, (xa, 'Tệp địa bàn', *duong.split('/')), sha)
    return cay


def khoa(duong):
    return hashlib.sha1('/'.join(duong).encode('utf-8')).hexdigest()


def _goc(dr):
    q = (f"name = '{TEN_GOC}' and mimeType = '{MIME_THU_MUC}' and trashed = false"
         f" and properties has {{ key='{THUOC_TINH}' and value='goc' }}")
    co = dr.files_list(q, fields='id,createdTime', order_by='createdTime')
    if co:
        return co[0]['id']
    return dr.tao({'name': TEN_GOC, 'mimeType': MIME_THU_MUC, 'properties': {THUOC_TINH: 'goc'}}, fields='id')['id']


def dong_bo_muc_luc(tao_dr, kho, cay, so_luong=SO_LUONG):
    """Đưa thư mục xem theo hồ sơ về đúng `cay` (cay_mong_muon) → dict số liệu. kho: KhoTep (id file Drive của từng sha256 qua dấu)."""
    dr = tao_dr()
    goc = _goc(dr)
    co = dr.files_list(f"properties has {{ key='{THUOC_TINH}' and value='1' }} and trashed = false",
                       fields='id,name,mimeType,parents,properties,shortcutDetails')
    da_co_tm, da_co_lt, thua = {}, {}, []
    for f in co:
        k = (f.get('properties') or {}).get('khoa')
        noi = da_co_tm if f.get('mimeType') == MIME_THU_MUC else da_co_lt
        if k in noi:
            thua.append(f)                       # trùng (lượt trước đứt giữa chừng)
        else:
            noi[k] = f

    dich, chua_len = {}, 0
    for duong, sha in cay.items():
        fid = kho.id_drive(sha)
        if fid:
            dich[duong] = fid
        else:
            chua_len += 1
    can_tm = {duong[:i] for duong in dich for i in range(1, len(duong))}

    rieng = threading.local()
    loi = []

    def drv():
        if not hasattr(rieng, 'dr'):
            rieng.dr = tao_dr()
        return rieng.dr

    def chay(ham, viec):
        xong = 0
        with ThreadPoolExecutor(so_luong) as ex:
            for kq in ex.map(ham, viec):
                if isinstance(kq, Exception):
                    if len(loi) < LOI_TOI_DA:
                        loi.append(f'{type(kq).__name__}: {kq}')
                else:
                    xong += 1
        return xong

    # thư mục: từng tầng một (thư mục cha phải có trước)
    thu_muc = {(): goc}
    tm_moi = 0
    for sau in sorted({len(d) for d in can_tm}):
        lop = sorted(d for d in can_tm if len(d) == sau and d[:-1] in thu_muc)

        def mot_tm(d):
            try:
                f = da_co_tm.get(khoa(d))
                if f and thu_muc[d[:-1]] in (f.get('parents') or ()):
                    return d, f['id'], 0
                if f:                            # nằm sai chỗ (thư mục cha vừa dựng lại) — bỏ, dựng mới đúng chỗ
                    drv().vao_thung_rac(f['id'])
                f = drv().tao({'name': d[-1], 'mimeType': MIME_THU_MUC, 'parents': [thu_muc[d[:-1]]],
                               'properties': {THUOC_TINH: '1', 'khoa': khoa(d)}}, fields='id')
                return d, f['id'], 1
            except Exception as e:
                return e

        with ThreadPoolExecutor(so_luong) as ex:
            for kq in ex.map(mot_tm, lop):
                if isinstance(kq, Exception):
                    if len(loi) < LOI_TOI_DA:
                        loi.append(f'{type(kq).__name__}: {kq}')
                    continue
                thu_muc[kq[0]] = kq[1]
                tm_moi += kq[2]

    # lối tắt
    viec = []
    for duong, fid in dich.items():
        f = da_co_lt.get(khoa(duong))
        if f and (f.get('shortcutDetails') or {}).get('targetId') == fid and thu_muc.get(duong[:-1]) in (f.get('parents') or ()):
            continue
        if duong[:-1] in thu_muc:
            viec.append((duong, fid, f))

    def mot_lt(v):
        duong, fid, cu = v
        try:
            if cu:
                drv().vao_thung_rac(cu['id'])
            drv().tao({'name': duong[-1], 'mimeType': MIME_LOI_TAT, 'parents': [thu_muc[duong[:-1]]],
                       'shortcutDetails': {'targetId': fid}, 'properties': {THUOC_TINH: '1', 'khoa': khoa(duong)}}, fields='id')
            return True
        except Exception as e:
            return e

    lt_moi = chay(mot_lt, viec)

    # bỏ mục không còn trong CSDL (lối tắt trước, rồi thư mục)
    khoa_lt = {khoa(d) for d in dich}
    khoa_tm = {khoa(d) for d in can_tm}
    thua += [f for k, f in da_co_lt.items() if k not in khoa_lt]
    thua += [f for k, f in da_co_tm.items() if k not in khoa_tm]

    def bo(f):
        try:
            drv().vao_thung_rac(f['id'])
            return True
        except Exception as e:
            return e

    da_bo = chay(bo, thua)
    return {'muc': len(cay), 'chua_len_drive': chua_len, 'thu_muc_moi': tm_moi, 'loi_tat_moi': lt_moi, 'bo_vao_thung_rac': da_bo,
            'loi': loi}
