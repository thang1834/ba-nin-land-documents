"""Drive giữ bản gốc của kho tệp máy chủ trung tâm; đĩa máy chủ chỉ là bộ đệm (người dùng chốt 16/11/2026 — docs/may-chu-trung-tam.md
mục 5d, docs/quan-tri-may-chu.md mục 3).

  python -m trung_tam.kho_drive dong-bo [--tran-gb N]
  python -m trung_tam.kho_drive danh-dau-lai
  python -m trung_tam.kho_drive muc-luc [--thu]
  python -m trung_tam.kho_drive ban-giao
  python -m trung_tam.kho_drive doi-ten-he-thong [--thu]
  python -m trung_tam.kho_drive don-dau-chet [--liet-ke] [--sao-luu ĐƯỜNG_DẪN] [--xoa --xac-nhan "XOA <số> DAU CHET"]

`ban-giao`: chép báo cáo Bước 5 vừa xuất trên máy chủ (kèm Thông báo, gói hồ sơ GCN / GT) vào thư mục "Bàn giao tự động — <xã>" trên
Drive (trung_tam/ban_giao_drive.py, timer banin-ban-giao 2 phút / lần).

`muc-luc`: dựng / cập nhật thư mục "Bá Nin — Dữ liệu" trên Drive — lối tắt mang tên thật trỏ vào tệp kho (trung_tam/muc_luc_drive.py,
timer banin-muc-luc 15 phút / lần). `--thu`: chỉ in số mục sẽ thêm / dời / bỏ, không ghi gì lên Drive.

`doi-ten-he-thong`: đổi tên TẠI CHỖ (giữ ID, không đụng gì bên trong) thư mục hệ thống — nơi giữ bản gốc kho tệp + bản sao lưu — từ
"Bá Nin — sao lưu máy chủ" thành "Bá Nin — hệ thống (không sửa)". Chỉ chạy tay, một lần. `--thu`: chỉ in thư mục tìm thấy.

`don-dau-chet`: dấu .drive/ trỏ tới tệp Drive không còn (sha không còn trong kho_tep trên Drive, hay id trong dấu lệch id đang có —
sự cố 12/2026, #1078: dấu chết làm dong-bo tưởng tệp đã lên Drive rồi dọn bản trên đĩa). Mặc định chỉ LIỆT KÊ (chạy thử): không xóa,
không ghi gì, không tạo thư mục trên Drive. Chỉ xóa khi có cả `--xoa` và `--xac-nhan "XOA <số dấu chết> DAU CHET"` khớp số vừa liệt kê;
trước khi xóa sao lưu toàn bộ .drive/ thành .tar.gz và kiểm lại bản sao. Không bao giờ đụng tệp dữ liệu trên đĩa hay tệp trên Drive;
dấu không hợp lệ (tên không phải sha256, id rỗng) chỉ báo, không xóa. Chạy tay khi timer banin-kho-drive đang tắt — quy trình đầy đủ
(dry-run → Walter duyệt → xóa → dong-bo tải lại → kiểm → mới bật timer) ở docs/quan-tri-may-chu.md mục Kho tệp.

`danh-dau-lai`: ghi dấu cho mọi tệp kho đang có trên Drive — dựng lại máy chủ từ bản sao lưu (khôi phục CSDL) thì chạy lệnh này thay vì
tải cả kho về: tệp được tải về dần khi có người mở.

Dùng chung đăng nhập Drive của bản sao lưu (tài khoản kho, phạm vi drive.file — trung_tam/trien_khai/dang_nhap_drive.py) và **chung
thư mục** `<thư mục hệ thống>/kho_tep` của nó: tệp kho chỉ có một bản trên Drive, vừa là bản gốc vừa là bản sao lưu. Tên file
Drive = sha256 nội dung. Thư mục hệ thống nhận ra bằng thuộc tính banin_sao_luu, tên gì cũng được (goc_he_thong); có hai thư mục khớp
thì dừng, báo.

`dong-bo` (timer banin-kho-drive, 2 phút / lần, chạy bằng người dùng banin):
  1. tệp trên đĩa chưa có dấu .drive/…: Drive đã có đúng nội dung (sha256Checksum) thì chỉ ghi dấu, chưa có thì tải lên (6 tệp một
     lúc), Drive nhận đúng sha256 mới ghi dấu — tệp có sẵn từ trước (đã lên Drive qua bản sao lưu đêm) không phải tải lại;
  2. dọn việc đã xong (người dùng chốt 18/11/2026): xóa khỏi đĩa tệp đã có dấu mà không thuộc việc còn dở (tep_can_giu: bản quét chưa
     OCR, PDF hồ sơ còn dòng Chưa kiểm, tiếp nhận / đơn chưa chuyển) và không ai mở trong GIU_GAN_GIAY — không chờ tới trần. Không đọc
     được CSDL thì bỏ bước này lượt đó. Có thư mục .ban_sao (máy quản trị kéo bản sao thứ hai — trien_khai/keo_ban_sao.py) thì tệp
     máy quản trị chưa nhận cũng giữ;
  3. bộ đệm vẫn quá trần (TRUNG_TAM_KHO_TEP_TRAN_GB, mặc định 20 GB): xóa tiếp tệp đã có dấu, kể cả việc còn dở, lâu không dùng nhất
     trước (giờ sửa — KhoTep.mo đặt lại mỗi lần đọc), tới khi còn 90 % trần; tệp vừa dùng trong GIU_GAN_GIAY không xóa.
Tệp chưa có dấu không bao giờ bị xóa. Đọc lại tệp đã xóa → KhoTep.mo tải về từ Drive.
In một dòng JSON tóm tắt; tệp nào lỗi (hay Drive không trả lời) thì để lượt sau, vẫn thoát 0 — lỗi kéo dài thì `banin-van-hanh kiem-tra`
báo (tệp chưa lên Drive quá CHAM_GIO giờ).

Bản Rust của `dong-bo` / `muc-luc` (25/11/2026, mặc định tắt): `BANIN_LENH_RUST` có `kho-drive` (scripts/lenh_rust.py) thì main chạy
`banin-may-chu kho-drive <tham số>` — nhị phân cạnh `banin` của BANIN_LENH_RUST_TEP (cùng bộ Rust /opt/banin/rust/hien_tai), cùng dòng
in, mã thoát, dấu .drive/ và lệnh ghi Drive; bản Rust nhường (mã 75, trước mọi lần ghi) hay thiếu nhị phân thì bản này chạy cả lượt."""

import argparse
import json
import re
import tarfile
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from trung_tam.kho_tep import THU_MUC_DAU, KhoTep

TEN_GOC = 'Bá Nin — hệ thống (không sửa)'       # = van_hanh.TEN_GOC (test_kho_drive kiểm); trước 22/11/2026 'Bá Nin — sao lưu máy chủ'
TEN_KHO = 'kho_tep'
CON_HE_THONG = ('csdl', TEN_KHO)                # hai thư mục con của thư mục hệ thống
VAN_HANH_DA_CAI = Path('/opt/banin/van_hanh/van_hanh.py')       # bản cài riêng của trien_khai/van_hanh.py (cai_van_hanh.sh)
PHAM_VI = ('https://www.googleapis.com/auth/drive.file',)
SO_LUONG = 6
GIU_GAN_GIAY = 24 * 3600
TRAN_GB_MAC_DINH = 20.0
CON_LAI = 0.9                                    # dọn tới khi bộ đệm còn 90 % trần (không dọn lắt nhắt mỗi lượt)
CHAM_GIO = 1                                     # van_hanh.kiem báo khi có tệp nằm trên đĩa quá chừng này giờ mà chưa lên Drive


def tao_drive(tep_token):
    """Hàm → DriveRest trên token tài khoản kho (mỗi lần gọi một phiên HTTP riêng — dùng mỗi luồng một cái). Đọc token lúc gọi, không
    lúc dựng app: token đọc không được chỉ làm hỏng việc tải tệp đã bị dọn, không làm API không chạy được. (Lúc máy chủ API khởi động,
    cau_hinh.py thử đọc tệp token và ghi một khối mức ERROR vào nhật ký khi không đọc được — vẫn không dừng.)"""
    def tao():
        scripts = str(Path(__file__).resolve().parent.parent / 'scripts')     # kho.drive_rest (mã dùng chung với scripts/kho_dang_nhap.py)
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials
        from kho.drive_rest import DriveRest
        info = json.loads(Path(tep_token).read_text(encoding='utf-8'))
        return DriveRest(AuthorizedSession(Credentials.from_authorized_user_info(info, PHAM_VI)))
    return tao


def tao_kho(cau_hinh):
    """KhoTep theo cấu hình (None khi chưa đặt TRUNG_TAM_KHO_TEP); có token Drive thì kho tải được bản gốc từ Drive."""
    if not cau_hinh.kho_tep:
        return None
    return KhoTep(cau_hinh.kho_tep, tao_drive(cau_hinh.kho_drive_token) if cau_hinh.kho_drive_token else None)


class LoiThuMucHeThong(Exception):
    """Thư mục hệ thống trên Drive không như mong đợi (hai thư mục khớp, thư mục con bị đổi tên) — dừng, không đoán, không tạo thêm."""


def _tao_thu_muc(dr, ten, cha=None):
    meta = {'name': ten, 'mimeType': 'application/vnd.google-apps.folder', 'properties': {'banin_sao_luu': '1'}}
    if cha:
        meta['parents'] = [cha]
    return dr.tao(meta, fields='id')['id']


def goc_he_thong(dr):
    """(thư mục hệ thống {id, name} | None, các thư mục con của nó) — cùng cách tìm với van_hanh.goc_he_thong: thư mục mang thuộc tính
    banin_sao_luu không nằm trong thư mục banin_sao_luu nào khác, tên gì cũng được (tên cũ, tên mới, người dùng tự đổi). Có hai →
    LoiThuMucHeThong: không chọn bừa, không tạo thêm."""
    ds = dr.files_list("mimeType = 'application/vnd.google-apps.folder' and trashed = false"
                       " and properties has { key='banin_sao_luu' and value='1' }", fields='id,name,parents', order_by='createdTime')
    cac_id = {f['id'] for f in ds}
    goc = [f for f in ds if not cac_id.intersection(f.get('parents') or ())]
    if len(goc) > 1:
        raise LoiThuMucHeThong('Drive có %d thư mục hệ thống (banin_sao_luu): %s — dừng, không chọn bừa; giữ lại thư mục đang có kho_tep, '
                               'bỏ thư mục kia rồi chạy lại' % (len(goc), '; '.join(f'"{f["name"]}" ({f["id"]})' for f in goc)))
    if not goc:
        return None, []
    return goc[0], [f for f in ds if goc[0]['id'] in (f.get('parents') or ())]


def thu_muc_kho(dr):
    """id thư mục kho_tep trên Drive; chưa có thì tạo. Thư mục con lạ mà không thấy kho_tep (người dùng đổi tên?) → dừng, không tạo."""
    goc, con = goc_he_thong(dr)
    kho = [f for f in con if f['name'] == TEN_KHO]
    if kho:
        return kho[0]['id']
    la = [f['name'] for f in con if f['name'] not in CON_HE_THONG]
    if la:
        raise LoiThuMucHeThong(f'Không thấy thư mục {TEN_KHO} trong "{goc["name"]}" mà có thư mục lạ {la} — đổi lại tên cũ trên Drive; '
                               'không tạo thư mục thứ hai')
    return _tao_thu_muc(dr, TEN_KHO, goc['id'] if goc else _tao_thu_muc(dr, TEN_GOC))


def doi_ten_he_thong(dr, thu=False):
    """Đổi tên tại chỗ thư mục hệ thống thành TEN_GOC → {id, ten_cu, ten_moi, da_doi}. Không có, có hai, hay không chứa kho_tep → dừng."""
    goc, con = goc_he_thong(dr)
    if goc is None:
        raise LoiThuMucHeThong('Drive chưa có thư mục hệ thống nào.')
    if not any(f['name'] == TEN_KHO for f in con):
        raise LoiThuMucHeThong(f'Thư mục "{goc["name"]}" ({goc["id"]}) không có thư mục con {TEN_KHO} — không đổi tên.')
    doi = goc['name'] != TEN_GOC and not thu
    if doi:
        dr.sua(goc['id'], {'name': TEN_GOC}, fields='id')
    return {'id': goc['id'], 'ten_cu': goc['name'], 'ten_moi': TEN_GOC, 'da_doi': doi}


def tep_tren_dia(kho):
    """{sha256: os.stat_result} của mọi tệp trong kho trên đĩa (<2>/<2>/<sha256>; bỏ thư mục dấu, tên tạm, thư mục tải dở)."""
    out = {}
    if not kho.goc.is_dir():
        return out
    for c1 in os.scandir(kho.goc):
        if not c1.is_dir() or c1.name.startswith('.') or len(c1.name) != 2:
            continue
        for c2 in os.scandir(c1.path):
            if not c2.is_dir() or len(c2.name) != 2:
                continue
            for f in os.scandir(c2.path):
                if f.is_file() and len(f.name) == 64 and f.name.startswith(c1.name + c2.name):
                    out[f.name] = f.stat()
    return out


def chua_len(kho, tren_dia):
    return sorted(sha for sha in tren_dia if not kho.dau(sha).is_file())


def dua_len(kho, tao_dr, can, in_ra=print, so_luong=SO_LUONG):
    """Đưa các tệp `can` (sha256, chưa có dấu) lên Drive và ghi dấu → (đã có sẵn trên Drive, vừa tải lên, số byte, [lỗi])."""
    if not can:
        return 0, 0, 0, []
    dr = tao_dr()
    tm = thu_muc_kho(dr)
    tren_drive = {}
    for f in dr.files_list(f"'{tm}' in parents and trashed = false", fields='id,name,sha256Checksum'):
        if f.get('sha256Checksum') == f['name']:
            tren_drive.setdefault(f['name'], f['id'])
    co_san, phai_tai = 0, []
    for sha in can:
        if sha in tren_drive:
            kho.ghi_dau(sha, tren_drive[sha])
            co_san += 1
        else:
            phai_tai.append(sha)
    rieng = threading.local()

    def mot(sha):
        if not hasattr(rieng, 'dr'):
            rieng.dr = tao_dr()
        p = kho.duong(sha)
        try:
            f = rieng.dr.tai_len(p, {'name': sha, 'parents': [tm], 'properties': {'loai': 'kho_tep'}},
                                 mime='application/octet-stream', fields='id,sha256Checksum')
        except FileNotFoundError:
            return 0, None                       # vừa bị xóa (không xảy ra khi chỉ lệnh này dọn) — lượt sau xét lại
        except Exception as e:                   # một tệp lỗi không chặn tệp khác; lượt sau thử lại
            return 0, f'{sha[:12]}…: {e}'
        if f.get('sha256Checksum') != sha:
            return 0, f'{sha[:12]}…: Drive nhận lệch nội dung (tệp trên đĩa hỏng?)'
        kho.ghi_dau(sha, f['id'])
        return p.stat().st_size, None

    tong, loi, xong = 0, [], 0
    with ThreadPoolExecutor(so_luong) as ex:
        for n, l in ex.map(mot, phai_tai):
            tong += n
            if l:
                loi.append(l)
            else:
                xong += 1
            if xong and xong % 200 == 0:
                in_ra(f'kho Drive: {xong}/{len(phai_tai)} tệp, {tong / 1e6:.0f} MB')
    return co_san, xong, tong, loi


def don_bo_dem(kho, tren_dia, tran_byte, giu_gan_giay=GIU_GAN_GIAY, bay_gio=None):
    """Bộ đệm quá trần → xóa tệp đã có dấu, lâu không dùng nhất trước, tới khi còn CON_LAI × trần → (số tệp xóa, số byte xóa, tổng còn)."""
    tong = sum(st.st_size for st in tren_dia.values())
    if tran_byte <= 0 or tong <= tran_byte:
        return 0, 0, tong
    bay_gio = time.time() if bay_gio is None else bay_gio
    dich = tran_byte * CON_LAI
    so, byte = 0, 0
    for sha, st in sorted(tren_dia.items(), key=lambda x: x[1].st_mtime):
        if tong <= dich:
            break
        if bay_gio - st.st_mtime < giu_gan_giay or not kho.dau(sha).is_file():
            continue
        try:
            kho.duong(sha).unlink()
        except FileNotFoundError:
            continue
        tong -= st.st_size
        so += 1
        byte += st.st_size
    return so, byte, tong


def tep_can_giu(ket_noi):
    """{sha256} tệp của việc còn dở — luôn giữ trên đĩa máy chủ để mở nhanh (người dùng chốt 18/11/2026):
    - bản quét GCN chưa OCR: thư mục đầu của đường dẫn (<Mã>/…) chưa thành hồ sơ của phiên OCR nào cùng địa bàn; bản quét đơn (ddk) giữ
      hết — tên thư mục đơn không phải mã hồ sơ, không biết đơn nào đã OCR;
    - PDF của hồ sơ OCR còn dòng "Chưa kiểm" trong bảng rà soát, hay chưa có dòng nào;
    - ảnh hồ sơ tiếp nhận chưa chuyển (mọi trạng thái trừ da_chuyen, huy); tệp của đơn đã lưu chưa chuyển; ảnh của đơn đang mở.
    Tệp còn ở một chỗ cần giữ thì giữ (một nội dung có thể vừa là bản quét vừa là PDF hồ sơ)."""
    from sqlalchemy import text
    return {r[0] for r in ket_noi.execute(text(_SQL_GIU))}


_SQL_GIU = """
select t.sha256 from tep t where t.id in (
  select q.tep_id from ho_so_quet q
   where q.loai <> 'gcn' or not exists (
     select 1 from ho_so h join phien_ocr p on p.id = h.phien_ocr_id
      where p.dia_ban_id = q.dia_ban_id and h.ma = split_part(q.duong, '/', 1))
  union
  select x.tep_id from ho_so_tep x join ho_so h on h.id = x.ho_so_id
   where exists (select 1 from ra_soat_dong r where r.phien_ocr_id = h.phien_ocr_id and r.ma_ho_so = h.ma and r.trang_thai = 'Chưa kiểm')
      or not exists (select 1 from ra_soat_dong r where r.phien_ocr_id = h.phien_ocr_id and r.ma_ho_so = h.ma)
  union
  select g.tep_id from tn_trang g join tn_ho_so s on s.id = g.ho_so_id where s.trang_thai not in ('da_chuyen', 'huy')
  union
  select unnest(array[d.tep_don_id, d.tep_cccd_id, d.tep_chu_ky_id, d.tep_truoc_id, d.tep_sau_id, d.chu_ky_cho_tep_id])
    from don_dkdd d where d.trang_thai = 'da_luu'
  union
  select (a.value ->> 'tep_id')::bigint from don_mo m, jsonb_each(m.anh) a
   where m.dong_luc is null and jsonb_typeof(a.value) = 'object' and a.value ? 'tep_id'
)
"""


def don_da_xong(kho, tren_dia, giu, giu_gan_giay=GIU_GAN_GIAY, bay_gio=None):
    """Xóa khỏi đĩa tệp đã lên Drive mà không thuộc việc còn dở (`giu` — tep_can_giu) và không ai mở trong `giu_gan_giay` →
    (số tệp xóa, số byte xóa, {sha256: stat} còn lại). Không phụ thuộc trần: hồ sơ đã kiểm xong rời đĩa ngay khi hết hạn giữ gần.
    Máy quản trị đã kéo bản sao thứ hai (thư mục .ban_sao — KT-7): tệp máy quản trị chưa nhận cũng giữ, tới lượt kéo đêm sau."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    cho_keo = kho.giu_cho_ban_sao()
    con, so, byte = {}, 0, 0
    for sha, st in tren_dia.items():
        if (sha in giu or bay_gio - st.st_mtime < giu_gan_giay or not kho.dau(sha).is_file()
                or (cho_keo and not kho.da_keo(sha))):
            con[sha] = st
            continue
        try:
            kho.duong(sha).unlink()
        except FileNotFoundError:
            continue
        so += 1
        byte += st.st_size
    return so, byte, con


def dong_bo(kho, tao_dr, tran_byte, giu=None, in_ra=print):
    """giu: {sha256} của việc còn dở (tep_can_giu) — có thì dọn mọi tệp đã xong trước, rồi mới xét trần; None (không đọc được CSDL) thì
    chỉ dọn theo trần như trước."""
    bat_dau = time.monotonic()
    tren_dia = tep_tren_dia(kho)
    can = chua_len(kho, tren_dia)
    co_san, tai_len, so_byte, loi = dua_len(kho, tao_dr, can, in_ra)
    tren_dia = tep_tren_dia(kho)
    xoa_xong, byte_xong = 0, 0
    if giu is not None:
        xoa_xong, byte_xong, tren_dia = don_da_xong(kho, tren_dia, giu)
    xoa, byte_xoa, con = don_bo_dem(kho, tren_dia, tran_byte)
    kq = {'tren_dia': len(tren_dia) - xoa, 'byte_tren_dia': con, 'chua_len': len(can), 'co_san_tren_drive': co_san, 'tai_len': tai_len,
          'byte_tai_len': so_byte, 'can_giu': None if giu is None else len(giu.intersection(tren_dia)),
          'xoa_da_xong': xoa_xong, 'byte_xoa_da_xong': byte_xong, 'xoa_khoi_dia': xoa, 'byte_xoa': byte_xoa, 'loi': loi,
          'giay': round(time.monotonic() - bat_dau, 1)}
    return kq


_SHA256 = re.compile(r'^[0-9a-f]{64}$')


def dau_tren_dia(kho):
    """({sha256: id Drive ghi trong dấu}, [đường dẫn dấu không hợp lệ]) — quét .drive/<2>/<2>/<sha256>. Dấu không hợp lệ: tên không
    phải sha256 đúng tiền tố thư mục, hay nội dung (id) rỗng / không đọc được; chỉ báo, không bao giờ tự xóa."""
    goc = kho.goc / THU_MUC_DAU
    dau, hong = {}, []
    if not goc.is_dir():
        return dau, hong
    for c1 in sorted(os.scandir(goc), key=lambda e: e.name):
        if not c1.is_dir():
            hong.append(c1.path)
            continue
        for c2 in sorted(os.scandir(c1.path), key=lambda e: e.name):
            if not c2.is_dir():
                hong.append(c2.path)
                continue
            for f in sorted(os.scandir(c2.path), key=lambda e: e.name):
                if not f.is_file() or not _SHA256.match(f.name) or not f.name.startswith(c1.name + c2.name):
                    hong.append(f.path)
                    continue
                try:
                    id_drive = Path(f.path).read_text(encoding='ascii').strip()
                except (OSError, UnicodeDecodeError):
                    id_drive = ''
                if id_drive:
                    dau[f.name] = id_drive
                else:
                    hong.append(f.path)
    return dau, hong


def _thu_muc_kho_chi_doc(dr):
    """id thư mục kho_tep trên Drive, CHỈ ĐỌC: chưa có thư mục hệ thống / kho_tep thì dừng báo — không tạo (khác thu_muc_kho).
    don-dau-chet dựa vào liệt kê này để kết luận dấu chết; tạo thư mục trống rồi kết luận mọi dấu đều chết là xóa nhầm."""
    goc, con = goc_he_thong(dr)
    if goc is None:
        raise LoiThuMucHeThong('Drive chưa có thư mục hệ thống nào — không kết luận được dấu chết; dừng, không xóa gì.')
    kho = [f for f in con if f['name'] == TEN_KHO]
    if not kho:
        raise LoiThuMucHeThong(f'Thư mục hệ thống "{goc["name"]}" không có thư mục con {TEN_KHO} — không kết luận được dấu chết; '
                               'dừng, không xóa gì, không tạo thư mục.')
    return kho[0]['id']


def _sao_luu_dau(kho, dich, so_dau):
    """Nén toàn bộ .drive/ thành .tar.gz ở `dich` (chưa tồn tại) rồi mở lại đếm tệp dấu trong bản sao; lệch → xóa bản sao dở, dừng.
    Ghi qua tệp tạm cùng thư mục rồi đổi tên, để bản sao dở không trông như bản sao xong."""
    dich = Path(dich)
    if dich.exists():
        raise LoiThuMucHeThong(f'Đường dẫn sao lưu {dich} đã tồn tại — không ghi đè; chọn đường dẫn khác.')
    dich.parent.mkdir(parents=True, exist_ok=True)
    tam = dich.with_name(dich.name + '.tam')
    try:
        with tarfile.open(tam, 'w:gz') as tar:
            tar.add(kho.goc / THU_MUC_DAU, arcname=THU_MUC_DAU)
        with tarfile.open(tam, 'r:gz') as tar:
            trong_ban_sao = sum(1 for m in tar.getmembers() if m.isfile())
        if trong_ban_sao < so_dau:
            raise LoiThuMucHeThong(f'Bản sao .drive/ chỉ có {trong_ban_sao} tệp, ít hơn {so_dau} dấu hợp lệ — dừng, không xóa gì.')
        os.replace(tam, dich)
    except BaseException:
        tam.unlink(missing_ok=True)
        raise
    return dich


def don_dau_chet(kho, tao_dr, xoa=False, xac_nhan='', sao_luu=None, bay_gio=None):
    """Liệt kê (mặc định) hay xóa dấu .drive/ chết: sha không còn trong kho_tep trên Drive (tên = sha256 = sha256Checksum), hay id
    trong dấu lệch id của tệp đang có trên Drive (mở tệp theo id cũ sẽ hỏng; xóa dấu để dong-bo ghi lại / tải lại).

    Chỉ xóa khi xoa=True VÀ xac_nhan == 'XOA <số dấu chết> DAU CHET' đúng số của lượt liệt kê này; trước khi xóa sao lưu toàn bộ
    .drive/ (sao_luu, mặc định <gốc kho>/.drive-sao-luu-<ngày giờ>.tar.gz) và kiểm bản sao. Liệt kê Drive rỗng mà vẫn có dấu →
    dừng (nghi sai tài khoản / thư mục / phạm vi token) thay vì kết luận mọi dấu đều chết. Không đụng tệp dữ liệu, không ghi Drive.
    Trả dict tóm tắt kèm danh_sach_dau_chet (sha, xếp thứ tự) và cau_xac_nhan cần gõ nếu muốn xóa."""
    dr = tao_dr()
    tm = _thu_muc_kho_chi_doc(dr)
    tren_drive = {}
    for f in dr.files_list(f"'{tm}' in parents and trashed = false", fields='id,name,sha256Checksum'):
        if f.get('sha256Checksum') == f['name'] and _SHA256.match(f['name'] or ''):
            tren_drive.setdefault(f['name'], f['id'])
    dau, hong = dau_tren_dia(kho)
    if dau and not tren_drive:
        raise LoiThuMucHeThong(f'Thư mục {TEN_KHO} trên Drive liệt kê được 0 tệp mà đĩa có {len(dau)} dấu — nghi sai tài khoản / '
                               'thư mục / phạm vi token; dừng, không xóa gì.')
    chet = sorted(sha for sha, id_dau in dau.items() if tren_drive.get(sha) != id_dau)
    lech_id = [sha for sha in chet if sha in tren_drive]
    tren_dia = tep_tren_dia(kho)
    kq = {'che_do': 'xoa' if xoa else 'thu', 'tong_dau': len(dau), 'dau_khong_hop_le': len(hong),
          'tep_tren_drive': len(tren_drive), 'dau_song': len(dau) - len(chet), 'dau_chet': len(chet),
          'dau_chet_lech_id': len(lech_id),
          'dau_chet_con_tep_tren_dia': sum(1 for sha in chet if sha in tren_dia),
          'dau_chet_chi_con_dau': sum(1 for sha in chet if sha not in tren_dia),
          'danh_sach_dau_chet': chet, 'cau_xac_nhan': f'XOA {len(chet)} DAU CHET',
          'sao_luu': None, 'da_xoa': 0}
    if not xoa:
        if sao_luu:                                     # chạy thử vẫn sao lưu được khi chỉ rõ đường dẫn; mặc định không ghi gì
            kq['sao_luu'] = str(_sao_luu_dau(kho, sao_luu, len(dau)))
        return kq
    if xac_nhan != kq['cau_xac_nhan']:
        raise LoiThuMucHeThong(f'Chưa xóa gì: --xac-nhan phải đúng "{kq["cau_xac_nhan"]}" (số dấu chết của lượt này); '
                               'chạy không --xoa trước để liệt kê rồi mới quyết.')
    if not chet:
        return kq
    if sao_luu is None:
        luc = time.strftime('%Y%m%d-%H%M%S', time.localtime(bay_gio))
        sao_luu = kho.goc / f'{THU_MUC_DAU}-sao-luu-{luc}.tar.gz'
    kq['sao_luu'] = str(_sao_luu_dau(kho, sao_luu, len(dau)))
    for sha in chet:
        # quét lại từng dấu ngay trước khi xóa: dấu vừa được ghi lại (id đổi) từ lúc liệt kê thì để yên, lượt sau xét lại
        if kho.id_drive(sha) != dau[sha]:
            continue
        try:
            kho.dau(sha).unlink()
            kq['da_xoa'] += 1
        except FileNotFoundError:
            pass
    return kq



def danh_dau_lai(kho, tao_dr):
    """Ghi dấu cho mọi tệp kho có trên Drive (tên = sha256 = sha256Checksum) → (số tệp trên Drive, số dấu mới ghi)."""
    dr = tao_dr()
    tm = thu_muc_kho(dr)
    tong, moi = 0, 0
    for f in dr.files_list(f"'{tm}' in parents and trashed = false", fields='id,name,sha256Checksum'):
        if f.get('sha256Checksum') != f['name']:
            continue
        tong += 1
        if kho.id_drive(f['name']) is None:
            kho.ghi_dau(f['name'], f['id'])
            moi += 1
    return tong, moi


def chay_rust(argv, lenh='kho-drive'):
    """BANIN_LENH_RUST có `lenh` (kho-drive; drive-sheet — lượt nền Sheet sổ theo dõi / phân loại) và có nhị phân: chạy
    `banin-may-chu kho-drive <argv>` → mã thoát; None khi tắt, thiếu nhị phân, không chạy được hay bản Rust nhường (lenh_rust.MA_NHUONG)
    — bản Python chạy cả lượt."""
    scripts = str(Path(__file__).resolve().parent.parent / 'scripts')
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import logging
    import subprocess

    import lenh_rust
    tep = lenh_rust.nhi_phan(lenh)
    if not tep:
        return None
    cua = Path(tep).with_name('banin-may-chu' + ('.exe' if os.name == 'nt' else ''))
    if not cua.is_file():
        logging.getLogger('lenh_rust').warning('BANIN_LENH_RUST bật %s nhưng không có %s — chạy bản Python', lenh, cua)
        return None
    try:
        ma = subprocess.run([str(cua), 'kho-drive', *argv]).returncode
    except OSError as e:
        logging.getLogger('lenh_rust').warning('không chạy được %s (%s) — chạy bản Python', cua, type(e).__name__)
        return None
    return None if ma == lenh_rust.MA_NHUONG else ma


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] in (['dong-bo'], ['muc-luc']) and (ma := chay_rust(argv)) is not None:
        return ma
    p = argparse.ArgumentParser(prog='python -m trung_tam.kho_drive', description='Kho tệp: bản gốc trên Drive, đĩa là bộ đệm')
    sub = p.add_subparsers(dest='lenh', required=True)
    d = sub.add_parser('dong-bo', help='đưa tệp mới lên Drive, dọn tệp của việc đã xong, dọn bộ đệm quá trần')
    d.add_argument('--tran-gb', type=float, help=f'trần bộ đệm (GB) — mặc định TRUNG_TAM_KHO_TEP_TRAN_GB, {TRAN_GB_MAC_DINH:g}')
    sub.add_parser('danh-dau-lai', help='ghi dấu cho mọi tệp kho đang có trên Drive (sau khi dựng lại máy chủ)')
    m = sub.add_parser('muc-luc', help='dựng / cập nhật thư mục "Bá Nin — Dữ liệu" (lối tắt tên thật) trên Drive')
    m.add_argument('--thu', action='store_true', help='chỉ in số mục sẽ thêm / dời / bỏ, không ghi gì lên Drive')
    sub.add_parser('ban-giao', help='chép báo cáo Bước 5 vừa xuất vào thư mục "Bàn giao tự động — <xã>" trên Drive')
    h = sub.add_parser('doi-ten-he-thong', help=f'đổi tên thư mục hệ thống trên Drive thành "{TEN_GOC}" (chạy tay, một lần)')
    h.add_argument('--thu', action='store_true', help='chỉ in thư mục hệ thống tìm thấy, không đổi tên')
    c = sub.add_parser('don-dau-chet', help='liệt kê dấu .drive/ chết (mặc định chỉ liệt kê); xóa chỉ khi --xoa kèm --xac-nhan đúng số')
    c.add_argument('--liet-ke', action='store_true', help='in kèm danh sách đầy đủ sha của dấu chết (mặc định chỉ in 20 sha đầu)')
    c.add_argument('--sao-luu', metavar='ĐƯỜNG_DẪN', help='đường dẫn .tar.gz sao lưu toàn bộ .drive/ (xóa thật: bắt buộc có bản sao, '
                                                          'không chỉ định thì đặt cạnh gốc kho; chạy thử: chỉ sao lưu khi có cờ này)')
    c.add_argument('--xoa', action='store_true', help='xóa thật dấu chết sau khi sao lưu .drive/ — phải kèm --xac-nhan')
    c.add_argument('--xac-nhan', default='', metavar='"XOA <số> DAU CHET"',
                   help='câu xác nhận đúng số dấu chết của lượt liệt kê, vd "XOA 19499 DAU CHET"')
    a = p.parse_args(argv)
    from trung_tam.cau_hinh import CauHinh
    ch = CauHinh.tu_moi_truong()
    if not ch.kho_tep:
        raise SystemExit('Chưa đặt TRUNG_TAM_KHO_TEP.')
    if not ch.kho_drive_token:
        raise SystemExit('Chưa đặt TRUNG_TAM_KHO_DRIVE_TOKEN (token Drive của tài khoản kho) — kho tệp chỉ ở trên đĩa.')
    kho = KhoTep(ch.kho_tep)
    tao_dr = tao_drive(ch.kho_drive_token)
    if a.lenh == 'don-dau-chet':
        try:
            kq = don_dau_chet(kho, tao_dr, xoa=a.xoa, xac_nhan=a.xac_nhan, sao_luu=a.sao_luu)
        except LoiThuMucHeThong as e:
            raise SystemExit(str(e)) from None
        if not a.liet_ke:
            kq['danh_sach_dau_chet'] = kq['danh_sach_dau_chet'][:20]
        print(json.dumps(kq, ensure_ascii=False), flush=True)
        return 0
    if a.lenh == 'danh-dau-lai':
        tong, moi = danh_dau_lai(kho, tao_dr)
        print(json.dumps({'tren_drive': tong, 'dau_moi': moi}, ensure_ascii=False), flush=True)
        return 0
    if a.lenh == 'doi-ten-he-thong':
        if not a.thu and VAN_HANH_DA_CAI.is_file() and TEN_GOC not in VAN_HANH_DA_CAI.read_text(encoding='utf-8'):
            raise SystemExit(f'{VAN_HANH_DA_CAI} là bản cũ: chỉ tìm thư mục theo tên cũ, đổi tên bây giờ thì lượt sao lưu kế tiếp tạo thư mục '
                             'thứ hai. Chạy cai_van_hanh.sh của bản đang chạy rồi đổi tên.')
        try:
            kq = doi_ten_he_thong(tao_dr(), a.thu)
        except LoiThuMucHeThong as e:
            raise SystemExit(str(e)) from None
        print(json.dumps(kq, ensure_ascii=False), flush=True)
        return 0
    if a.lenh == 'muc-luc':
        from trung_tam import muc_luc_drive as ML
        from trung_tam.csdl import tao_engine
        engine = tao_engine(ch.db_url)
        try:
            with engine.connect() as kn:
                cay, sheet = ML.cay_mong_muon(kn), ML.sheet_mong_muon(kn)
        finally:
            engine.dispose()
        try:
            kq = ML.dong_bo_muc_luc(tao_dr, kho, cay, sheet, thu=a.thu)
        except Exception as e:                   # Drive không trả lời: lượt sau làm lại
            kq = {'loi': [f'{type(e).__name__}: {e}']}
        print(json.dumps(kq, ensure_ascii=False), flush=True)
        return 0
    if a.lenh == 'ban-giao':
        from trung_tam import ban_giao_drive as BGD
        from trung_tam.csdl import tao_engine, tao_nha_may
        engine = tao_engine(ch.db_url)
        try:
            kq = BGD.dong_bo(tao_nha_may(engine), tao_dr, KhoTep(ch.kho_tep, tao_dr), in_ra=lambda s: print(s, flush=True))
        except Exception as e:                   # CSDL không trả lời…: lượt sau làm lại
            kq = {'loi': [f'{type(e).__name__}: {e}']}
        finally:
            engine.dispose()
        print(json.dumps(kq, ensure_ascii=False), flush=True)
        return 0
    tran = (a.tran_gb if a.tran_gb is not None else ch.kho_tep_tran_gb) * 1e9
    giu, loi_csdl = None, []
    try:
        from trung_tam.csdl import tao_engine
        engine = tao_engine(ch.db_url)
        try:
            with engine.connect() as kn:
                giu = tep_can_giu(kn)
        finally:
            engine.dispose()
    except Exception as e:                       # CSDL không trả lời: lượt này chỉ dọn theo trần (không bao giờ xóa nhầm việc còn dở)
        loi_csdl = [f'CSDL: {type(e).__name__}: {e}']
    try:
        kq = dong_bo(kho, tao_dr, tran, giu, in_ra=lambda s: print(s, flush=True))
        kq['loi'] = loi_csdl + kq['loi']
    except Exception as e:                       # Drive không trả lời…: lượt sau thử lại, kiem-tra báo nếu kéo dài
        kq = {'loi': loi_csdl + [f'{type(e).__name__}: {e}']}
    print(json.dumps(kq, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
