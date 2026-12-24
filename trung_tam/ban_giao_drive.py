"""Bàn giao tự động lên Drive (24/11/2026 — người dùng chốt: MỌI lần xuất báo cáo Bước 5 trên máy chủ; docs/may-chu-trung-tam.md mục 5g).

Mỗi báo cáo máy chủ xuất (bo_chay.luu_bao_cao ghi kiem["drive"] = {"trang_thai": "cho"}) được chép lên Drive tài khoản kho thành một
thư mục mang tên báo cáo, bên trong xếp như Bước 5 trên máy đặt cạnh báo cáo:

  Bàn giao tự động — <xã>/                    thư mục của địa bàn (thuộc tính banin_ban_giao_xa = id địa bàn)
    <tên báo cáo không đuôi>/                  một thư mục mỗi báo cáo (banin_ban_giao_bc = id báo cáo)
      <tên báo cáo>.xlsx
      ThongBao_KetQua_<…>.docx                 khi xuất kèm Thông báo kết quả đăng ký
      <tên báo cáo>_ho_so/<…>                  khi xuất kèm hồ sơ GCN / GT — đúng cây của gói ZIP nút Hồ sơ tải về

Tệp là BẢN CHÉP THẬT (files.copy từ tệp kho trên Drive, chép ở phía Google, máy chủ không tải gì lên): người nhận mở được bằng link của
thư mục chứa, lối tắt thì không. Máy chủ (phạm vi drive.file) chỉ ghi được vào thư mục chính nó tạo, nên không ghi thẳng vào thư mục bàn
giao người dùng tự tạo: người dùng kéo thư mục "Bàn giao tự động — <xã>" vào thư mục bàn giao đã chia sẻ MỘT lần — máy chủ tìm thư mục theo
thuộc tính (dời / đổi tên vẫn thấy), thư mục báo cáo tạo sau đó nằm trong đó và theo quyền chia sẻ của thư mục cha. Mã không đổi quyền
chia sẻ nào.

`python -m trung_tam.kho_drive ban-giao` (timer banin-ban-giao, 2 phút / lần, sau timer banin-kho-drive đưa tệp kho lên Drive): mỗi báo
cáo còn "cho" — tệp nào chưa lên Drive (còn trên đĩa chờ banin-kho-drive) thì để lượt sau; xong hết thì kiem["drive"] = {"trang_thai":
"xong", "id", "so_tep", "co", "xong_luc", "thieu"}. Mỗi mục đã tạo mang banin_ban_giao_bc + banin_khuc (sha1 đường dẫn trong thư mục báo
cáo): lượt bị cắt giữa chừng làm tiếp, không tạo trùng. Tệp không còn ở đâu cả (cả đĩa lẫn Drive) → ghi vào "thieu", không chờ mãi.
Báo cáo xuất trước 24/11/2026 và báo cáo máy quản trị đẩy lên (day_len) không có kiem["drive"] — không đưa."""

import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from sqlalchemy import select

from trung_tam import mo_hinh as M

TEN_GOC = 'Bàn giao tự động — {}'
KHOA_XA = 'banin_ban_giao_xa'
KHOA_BC = 'banin_ban_giao_bc'
KHOA_DUONG = 'banin_khuc'
MIME_THU_MUC = 'application/vnd.google-apps.folder'
CHO, XONG = 'cho', 'xong'
SO_LUONG = 6
SO_THIEU_GIU = 20


def url(id_thu_muc):
    return f'https://drive.google.com/drive/folders/{id_thu_muc}'


def khuc(duong):
    return hashlib.sha1(duong.encode('utf-8'), usedforsecurity=False).hexdigest()  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật


def danh_sach(phien, kho, bc):
    """[(đường dẫn trong thư mục báo cáo, sha256, số byte)]: báo cáo, Thông báo, gói hồ sơ GCN / GT (danh sách bo_chay._cat_ho_so_kem
    cất — đường dẫn như trong ZIP của nút Hồ sơ, bỏ khúc tên thư mục ZIP)."""
    k = bc.kiem or {}
    tep = phien.get(M.Tep, bc.tep_id)
    ds = [(bc.ten, tep.sha256, tep.co)]
    tb = k.get('thong_bao') or {}
    if tb.get('tep_id') and (t := phien.get(M.Tep, tb['tep_id'])) is not None:
        ds.append((tb.get('ten') or 'ThongBao_KetQua.docx', t.sha256, t.co))
    xh = k.get('xuat_ho_so') or {}
    if xh.get('tep_id') and (t := phien.get(M.Tep, xh['tep_id'])) is not None:
        goc = xh.get('ten') or f'{PurePosixPath(bc.ten).stem}_ho_so'
        ds += [(f'{goc}/{d}', s, c) for d, s, c in json.loads(Path(kho.mo(t.sha256)).read_text(encoding='utf-8'))]
    return ds


def ra(drive):
    """kiem["drive"] → phần trả cho trang (GET /dia-ban/{id}/ban-giao-drive) hoặc None (báo cáo không đưa lên Drive)."""
    if not isinstance(drive, dict) or drive.get('trang_thai') not in (CHO, XONG):
        return None
    return {'trang_thai': drive['trang_thai'], 'url': url(drive['id']) if drive.get('id') else None, 'so_tep': drive.get('so_tep'),
            'tong': drive.get('tong'), 'so_thieu': len(drive.get('thieu') or []), 'loi': drive.get('loi') or ''}


def thu_muc_goc(dr, dia_ban_id, ten_xa):
    """id thư mục "Bàn giao tự động — <xã>" — tìm theo thuộc tính (người dùng dời / đổi tên vẫn thấy); chưa có thì tạo ở gốc Drive."""
    co = dr.files_list(f"mimeType = '{MIME_THU_MUC}' and trashed = false and properties has "
                       f"{{ key='{KHOA_XA}' and value='{int(dia_ban_id)}' }}", fields='id', order_by='createdTime')
    if co:
        return co[0]['id']
    return dr.tao({'name': TEN_GOC.format(ten_xa), 'mimeType': MIME_THU_MUC, 'properties': {KHOA_XA: str(int(dia_ban_id))}},
                  fields='id')['id']


def dua_mot(tao_dr, kho, bc_id, dia_ban_id, ten_xa, ten, ds, so_luong=SO_LUONG):
    """Chép các tệp `ds` (danh_sach) của báo cáo bc_id vào thư mục `ten` trên Drive → kiem["drive"] mới."""
    dr = tao_dr()
    co = {}
    for f in dr.files_list(f"trashed = false and properties has {{ key='{KHOA_BC}' and value='{int(bc_id)}' }}",
                           fields='id,properties', order_by='createdTime'):
        co.setdefault((f.get('properties') or {}).get(KHOA_DUONG), f['id'])

    def meta(duong, ten_muc, cha, thu_muc=False):
        return {'name': ten_muc, 'parents': [cha], **({'mimeType': MIME_THU_MUC} if thu_muc else {}),
                'properties': {KHOA_BC: str(int(bc_id)), KHOA_DUONG: khuc(duong)}}

    if khuc('') not in co:
        co[khuc('')] = dr.tao(meta('', ten, thu_muc_goc(dr, dia_ban_id, ten_xa), True), fields='id')['id']
    goc_bc = co[khuc('')]

    def thu_muc(duong):
        """id thư mục ở đường dẫn tương đối `duong` ('' = thư mục báo cáo); thiếu thì tạo, cả thư mục cha."""
        if khuc(duong) not in co:
            cha, _, ten_muc = duong.rpartition('/')
            co[khuc(duong)] = dr.tao(meta(duong, ten_muc, thu_muc(cha), True), fields='id')['id']
        return co[khuc(duong)]

    can, cho, thieu = [], 0, []
    for duong, sha, _ in ds:
        if khuc(duong) in co:
            continue
        nguon = kho.id_drive(sha)
        if nguon is None:
            if kho.co(sha):
                cho += 1                         # còn trên đĩa, timer banin-kho-drive chưa đưa lên: lượt sau
            else:
                thieu.append(duong)
            continue
        cha, _, ten_tep = duong.rpartition('/')
        can.append((duong, nguon, meta(duong, ten_tep, thu_muc(cha))))

    rieng = threading.local()

    def mot(x):
        duong, nguon, m = x
        try:
            if not hasattr(rieng, 'dr'):
                rieng.dr = tao_dr()
            return duong, rieng.dr.sao_chep(nguon, m, fields='id')['id'], None
        except Exception as e:                   # một tệp lỗi không chặn tệp khác; lượt sau thử lại
            return duong, None, f'{duong}: {e}'
    loi = []
    with ThreadPoolExecutor(so_luong) as ex:
        for duong, i, l in ex.map(mot, can):
            if i:
                co[khuc(duong)] = i
            else:
                loi.append(l)
    so_tep = sum(1 for duong, _, _ in ds if khuc(duong) in co)
    if cho or loi:
        return {'trang_thai': CHO, 'id': goc_bc, 'so_tep': so_tep, 'tong': len(ds), 'loi': loi[0] if loi else ''}
    return {'trang_thai': XONG, 'id': goc_bc, 'so_tep': so_tep, 'tong': len(ds), 'co': sum(c for d, _, c in ds if khuc(d) in co),
            'thieu': thieu[:SO_THIEU_GIU], 'xong_luc': datetime.now(timezone.utc).isoformat(timespec='seconds')}


def dong_bo(nha_may, tao_dr, kho, in_ra=print):
    """Đưa mọi báo cáo còn "cho" lên Drive → {'xong': [id], 'cho': [id], 'loi': [câu]}. Đọc CSDL, làm việc với Drive và ghi kết quả
    ở ba chặng riêng: không giữ giao dịch trong lúc chép (gói hồ sơ cả nghìn tệp)."""
    kq = {'xong': [], 'cho': [], 'loi': []}
    with nha_may() as p:
        cac = p.execute(select(M.BaoCao.id).where(M.BaoCao.kiem['drive']['trang_thai'].astext == CHO).order_by(M.BaoCao.id)).scalars().all()
    for bc_id in cac:
        try:
            with nha_may() as p:
                bc = p.get(M.BaoCao, bc_id)
                db = p.get(M.DiaBan, bc.dia_ban_id)
                viec = (bc.dia_ban_id, db.ten_xa, PurePosixPath(bc.ten).stem, danh_sach(p, kho, bc))
            moi, loi = dua_mot(tao_dr, kho, bc_id, *viec), None
        except Exception as e:                   # Drive không trả lời, gói hồ sơ mất khỏi kho…: giữ "cho", ghi câu lỗi, lượt sau thử lại
            loi = f'{type(e).__name__}: {e}'
            kq['loi'].append(f'báo cáo {bc_id}: {loi}')
        with nha_may.begin() as p:
            bc = p.get(M.BaoCao, bc_id)
            if loi is not None:                  # giữ phần đã biết (thư mục, số tệp đã chép) của lượt trước
                moi = {**((bc.kiem or {}).get('drive') or {}), 'trang_thai': CHO, 'loi': loi}
            bc.kiem = {**(bc.kiem or {}), 'drive': moi}
        kq[moi['trang_thai']].append(bc_id)
        if moi['trang_thai'] == XONG:
            in_ra(f'ban giao Drive: báo cáo {bc_id} xong, {moi["so_tep"]} tệp')
    return kq
