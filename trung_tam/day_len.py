"""python -m trung_tam.day_len <tỉnh>/<xã> --may-chu <địa chỉ> [--phien <mã> …] [--moi-phien] [--ghi-de] [--bo-qua-tep] [--bo-qua-ban-do]
                               [--ho-so-quet <đơn vị> …] [--moi-ho-so-quet] [--don-ddk <thôn> …] [--go-file-khac] [--tep <đường dẫn> …]
                               [--keo-khai-bao | --ghi-de-khai-bao] [--ghi-de-da-lam] [--ghi-de-so-don] [--ghi-de-bao-cao-ngay]
                               [--ghi-de-bo-ban-do] [--luu-tru]
                               [--goc <thư mục>]
       python -m trung_tam.day_len <tỉnh>/<xã> --may-chu <địa chỉ> --keo-ra-soat (--phien <mã> … | --moi-phien) [--goc <thư mục>]
       python -m trung_tam.day_len <tỉnh>/<xã> --kiem-nham-so-thua [--xuat-csv <file checklist.csv>] [--goc <thư mục>]

Chạy ở MÁY QUẢN TRỊ (nơi có thư mục data/): đọc dữ liệu của địa bàn bằng mã dùng chung rồi đẩy lên máy chủ trung tâm qua mạng
(các tuyến /api/v1/nhap/… — trung_tam/routers/nhap.py). Máy chủ không cần thấy file nào của máy này.

Đẩy theo thứ tự: địa bàn + thôn (dia_ban.json, thon.json) → danh sách đã làm (Biểu 1) → sổ bàn giao → sổ theo dõi → sổ đơn của trang
Nhập đơn (nhap_don/ — mọi đơn đã lưu, giữ ngày lưu; PDF đơn + CCCD, ảnh chữ ký / thẻ chỉ tải phần máy chủ chưa có) → bản đồ (bộ, tờ đã
đọc từ .dgn — chỉ tải tờ máy chủ chưa có / đã đổi, theo sha256 —, kết quả Bước 1 mới nhất của từng TDP + nhật ký quy chủ để ghép; trước
đó KÉO quy chủ sửa trên máy chủ về nhật ký + file phân loại của máy này) → từng
phiên: tổng kết Bước 4 (manifest.json, tong_ket.json), hồ sơ (JSON máy đọc + PDF — chỉ tải PDF máy chủ chưa có, theo sha256), các bảng
rà soát, các báo cáo Bước 5 ĐÃ XUẤT của phiên (bao_cao/*.xlsx + file kiểm) → báo cáo gom cả xã đã xuất (bao_cao_ocr/*.xlsx) → mốc chụp
hàng ngày của trang Tiến độ (tien_do/moc_<ngày>.json).
Tệp gốc vào cây tệp của địa bàn trên máy chủ (21/11/2026 — người dùng: "đồng bộ sang drive 1 cách hoàn chỉnh cho mọi thứ tài nguyên chúng
ta có"; kho tệp máy chủ đưa mọi tệp lên Drive tài khoản kho, thư mục "Bá Nin — Dữ liệu" hiện tên thật), mỗi lượt,
chỉ tải tệp máy chủ chưa có: Excel đầu vào (dau_vao/excel/), và khi đẩy bản đồ — file .dgn gốc (dau_vao/ban_do/), tờ đã đọc + nhật ký
quy chủ (ban_do/, bỏ sao_luu/ và raw/), danh sách phân loại của các phiên Bước 1 vừa đẩy (dot/<phiên>/phan_loai/, bỏ sao_luu/ — Google
Sheet "Danh sách phân loại" phủ quy chủ dựng từ file này, trung_tam/phan_loai_sheet.py).
Chạy lại được: địa bàn / hồ sơ không đổi thì máy chủ bỏ qua; sổ và bảng đã có dòng trên máy chủ thì máy chủ từ chối (không đè việc mọi
người đã làm ở đó) trừ khi thêm --ghi-de. Một mục lỗi không dừng các mục sau; cuối cùng in tóm tắt, mã thoát 1 nếu có mục không đẩy được.

Ba thứ cuối để trang Tiến độ của bản web đủ số như bản trên máy (17/11/2026), không cần cờ: báo cáo đã xuất ở máy này vào bảng báo cáo
của máy chủ với giờ xuất của máy (chạy lại không tạo trùng; trùng tên một báo cáo XUẤT TRÊN MÁY CHỦ thì giữ bản máy chủ, in dòng •;
báo cáo đã xóa ở máy này không bị xóa trên máy chủ); báo cáo gom và mốc đẩy ở MỌI lượt, báo cáo của phiên đẩy cùng phiên; mốc chỉ
THÊM ngày máy chủ chưa có (ngày đã có mốc trên máy chủ giữ bản máy chủ).

  --phien A B      chỉ đẩy các phiên này, kèm báo cáo Bước 5 đã xuất của từng phiên (mặc định: không đẩy phiên nào, chỉ địa bàn + các
                   sổ + báo cáo gom cả xã + mốc chụp trang Tiến độ)
  --moi-phien      đẩy mọi phiên có bảng rà soát trong dot/
  --ghi-de         sổ bàn giao / sổ theo dõi / bảng rà soát đã có trên máy chủ: thay bằng bản của máy này
  --bo-qua-tep     không tải PDF (chỉ JSON hồ sơ; ảnh trang của hồ sơ đó chưa xem được trên máy chủ)
  --ho-so-quet A B  đẩy hồ sơ quét CHỜ OCR của các đơn vị (dau_vao/ho_so_quet/<đơn vị>/) — máy thợ chạy Bước 4 từ đó
  --moi-ho-so-quet  như trên cho mọi đơn vị có thư mục trong dau_vao/ho_so_quet/
  --don-ddk A B    đẩy đơn ĐKĐĐ đã ký chờ OCR của các thôn (dau_vao/bieu_mau_da_ky/<thôn>/)
  --go-file-khac   hồ sơ quét: file có trên máy chủ mà máy này không có thì gỡ khỏi máy chủ
  --tep A B        đẩy file / thư mục của địa bàn (đường dẫn trong thư mục địa bàn, vd "dau_vao/excel/TDP X.xlsx") vào cây tệp trên máy
                   chủ — đầu vào của Bước 1 chạy ở máy thợ
  --bo-qua-ban-do  không đẩy bản đồ (đọc lại mọi tờ JSON để băm mất vài chục giây — bỏ khi chỉ cần đẩy phiên); cũng không kéo quy chủ
                   sửa trên máy chủ về
  --keo-khai-bao   trước khi đẩy, lấy khai báo địa bàn đang có trên máy chủ về máy này: tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ vào
                   dia_ban.json (khóa khác giữ nguyên), thôn + tờ + thôn cũ thay cả thon.json; bản cũ chép sang
                   data/_he_thong/sao_luu_khai_bao/
  --ghi-de-khai-bao  khai báo địa bàn đã sửa trên máy chủ: thay bằng bản của máy này (thôn chỉ có trên máy chủ bị xóa)
  --ghi-de-da-lam  danh sách đã làm đã lưu trên máy chủ (ô Tổng hợp thửa đã xử lý của bản web): thay bằng bản của máy này
  --ghi-de-so-don  đơn của sổ đơn sửa cả ở máy này lẫn trên bản web từ lần đẩy trước: thay bằng bản của máy này (đơn đã chuyển vào OCR
                   trên bản web thì vẫn không thay)
  --ghi-de-bao-cao-ngay  file Báo cáo ngày đã sửa ở bản web (đẩy bằng --tep bao_cao_ngay): thay bằng bản của máy này
  --ghi-de-bo-ban-do  bộ bản đồ thêm / sửa / bỏ / đặt chính trên trang Quản trị của bản web: thay bằng danh sách bộ của máy này (bộ chỉ
                   có trên máy chủ bị xóa kèm tờ, bộ đã bỏ trên web mà máy này còn thì tạo lại)
  --luu-tru        thêm một lượt LƯU TRỮ sau các mục trên: băm MỌI file trong thư mục địa bàn của máy này, file nào máy chủ chưa có (bản
                   cũ _cu_…, sao lưu, log, đơn đã ký gốc, tờ raw…) tải lên và ghi vào cây tệp dưới _luu_tru_may/<đường dẫn trên máy>
                   — không đụng chỗ các bước đọc; xem trên Drive ở "Bá Nin — Dữ liệu" → <xã> → 9. Lưu trữ → _luu_tru_may.
                   Băm cả thư mục (~30 GB) mất vài phút
  --kiem-nham-so-thua  DRY-RUN hậu kiểm nhầm số thửa (#1115), CHỈ ĐỌC file của máy này, không cần --may-chu / phiên đăng nhập,
                   không đẩy gì, không sửa CSDL: đối chiếu tờ lớp chính đã đọc từ .dgn với kết quả Bước 1 trên máy (đúng tiêu chí
                   canh_bao_nham_so_thua máy chủ trả sau import) rồi in checklist theo tờ — nguồn .dgn, tờ đang mang lỗi, từng mẫu
                   đang gán sai → số khớp phân loại. Chạy trước khi đọc lại .dgn các tờ trong checklist, chạy lại sau khi đọc lại:
                   còn mẫu / tờ lỗi / không đọc được phân loại thì mã thoát 1, sạch thì 0 rồi mới đẩy thật. Checklist 48 mẫu Việt
                   Yên + Bích Động tờ 100: docs/kiem-nham-so-thua-1115.md
  --xuat-csv FILE  chỉ cùng --kiem-nham-so-thua: ghi thêm checklist trên ra file CSV (ghi đè file cũ, tạo thư mục cha nếu chưa có;
                   utf-8-sig + CRLF mở đúng tiếng Việt trong Excel Windows) — cột địa bàn / bộ / tờ hiện / tờ trong bộ / nguồn .dgn /
                   loại cảnh báo / thửa đang gán / số khớp phân loại / mã tờ-thửa hai phía / diện tích đối chiếu / số mẫu gộp /
                   cảnh báo / lỗi tờ / hành động đọc lại + hai cột trống điền tay khi đọc lại xong; dòng trùng hệt gộp một dòng
                   (cột Số mẫu gộp đếm đủ), sạch thì file chỉ còn dòng tiêu đề. Mã thoát vẫn theo dry-run (còn mẫu 1, sạch 0);
                   không ghi được file thì mã thoát 1. Không có --kiem-nham-so-thua mà có cờ này thì báo lỗi, không đẩy gì
  --so-sanh-csv FILE  chỉ cùng --kiem-nham-so-thua: đối chiếu checklist lượt này với file checklist CSV của lượt dry-run trước
                   (--xuat-csv lần trước, hai cột điền tay bỏ qua khi so) rồi in phần đã hết / còn / mới phát sinh theo trọng số
                   Số mẫu gộp — hậu kiểm sau khi đọc lại .dgn: kỳ vọng đã hết đúng phần đã đọc lại, mới phát sinh xử như mẫu gốc.
                   File cũ không đọc được / không phải checklist thì mã thoát 1; mã thoát còn lại vẫn theo dry-run lượt này
  --goc            thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)
  --keo-ra-soat    CHIỀU NGƯỢC, chỉ kéo về, không đẩy gì (18/11/2026): bảng rà soát đang có trên máy chủ (người kiểm sửa, gộp, Loại bỏ
                   ở bản web) của các phiên --phien / --moi-phien → file bảng của máy này (bảng chính ghi vào file bảng chính đang có,
                   tên nào cũng vậy); bản cũ chép sang dot/<phiên>/sao_luu/truoc_keo_may_chu_<ngày giờ>/; file đang mở trong Excel thì
                   không ghi. Dùng khi báo cáo / Bước 5 / trang Rà soát trên máy cần số mới nhất của bản web. Phần sửa ở máy này từ
                   lần đẩy trước bị thay (còn trong bản sao lưu).

Khai báo địa bàn sửa được ở hai nơi: file của máy này và trang Quản trị của bản web (máy chủ). Lần đổi gần nhất trên máy chủ là do một
người sửa ở đó mà bản của máy này khác (tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ, danh sách thôn, tờ của thôn, thôn cũ) → máy chủ GIỮ bản
của nó, lượt đẩy báo ✗ khai báo địa bàn rồi đẩy tiếp các mục khác; chọn một trong hai cờ trên rồi chạy lại.

Năm thứ khác cũng làm được trên bản web, lượt đẩy không âm thầm thay (17–18/11/2026):
- Danh sách đã làm vừa được một người lưu ở ô Tổng hợp thửa đã xử lý của bản web mà khác bản của máy này → máy chủ giữ bản của nó, báo
  ✗ danh sách đã làm; --ghi-de-da-lam để thay bằng bản của máy này.
- Bước 1: bảng trên máy chủ giữ phiên Bước 1 MỚI NHẤT của từng TDP. TDP vừa chạy Bước 1 ở máy thợ (bản web) sau lần chạy trên máy này
  thì giữ bản máy chủ — lượt đẩy in một dòng • cho biết, không tính là lỗi; chạy lại Bước 1 của TDP đó trên máy này rồi đẩy thì bản
  của máy này (mới hơn) thay.
- Sổ đơn của trang Nhập đơn (18/11/2026): mỗi đơn trên máy một đơn trên máy chủ (đẩy lại không tạo trùng), giữ ngày lưu để cột Theo
  ngày của bản web có đủ các ngày như trên máy; đơn đã ghi vào phiên ddk_<thôn> trên máy là "đã chuyển" (bản web không chuyển OCR lần
  nữa), đơn đã xóa trên máy thành đã hủy. Người làm hiện "Máy quản trị" (sổ trên máy không ghi Gmail người lưu) — chỉ quản trị viên
  thấy. Đơn chỉ đổi trên máy chủ (ký bù, sửa, hủy ở bản web) giữ bản máy chủ, không báo; đơn đổi ở CẢ HAI phía từ lần đẩy trước → báo
  ✗, --ghi-de-so-don để thay bằng bản của máy này. Mã trùng một đơn khác trên máy chủ (làm trên bản web / điện thoại gửi) → báo ✗,
  không gộp.
- File Báo cáo ngày (--tep bao_cao_ngay) vừa được sửa ở tab Báo cáo ngày của bản web mà khác bản của máy này → máy chủ giữ bản của nó,
  báo ✗ Báo cáo ngày, các file khác của lượt --tep vẫn đẩy; --ghi-de-bao-cao-ngay để thay bằng bản của máy này.
- Bộ bản đồ (18/11/2026): bộ thêm / sửa (tên, màu, xã cũ) / bỏ / đặt làm bộ chính ở trang Quản trị → Bộ bản đồ của bản web thì máy chủ
  giữ bản của nó — bộ chỉ có trên máy chủ không bị xóa (tờ máy thợ đọc giữ), bộ sửa trên web không bị đè, bộ đã bỏ trên web không được
  tạo lại (tờ của nó không tải), bộ chính đặt trên web giữ; mỗi chỗ một dòng •, không tính là lỗi. Bộ mới / sửa ở máy này mà bản web
  không đụng vẫn lên như cũ. --ghi-de-bo-ban-do để thay bằng danh sách bộ của máy này. Không kéo bộ từ máy chủ về máy này.

Đăng nhập: dùng phiên của app Bá Nin trên máy này (đăng nhập bằng Gmail quản trị trong app trước — phiên nằm ở Windows Credential
Manager, mục "phien <địa chỉ máy chủ>.BaNin"); hoặc đặt biến môi trường TRUNG_TAM_PHIEN = chuỗi phiên.

Bản Rust (24/11/2026, mặc định tắt): BANIN_LENH_RUST=day-len + BANIN_LENH_RUST_TEP=<nhị phân banin> thì main() chạy `banin day-len` với cùng
tham số (scripts/lenh_rust.py; rust/README.md mục Đẩy dữ liệu lên máy chủ); bản Rust nhường (mã 75) thì bản này chạy cả lượt
(--kiem-nham-so-thua [--xuat-csv …] luôn nhường bản Python này, như --keo-ra-soat — CSV checklist chỉ có ở bản Python vì
dry-run này vốn chỉ đọc file của máy quản trị; bản Rust không nhận dạng cờ --xuat-csv cũng nhường như mọi tham số lạ)."""

import argparse
import base64
import json
import os
import sys
from collections import Counter
from pathlib import Path, PureWindowsPath

from trung_tam import ban_do as BDT
from trung_tam import ho_so as HS
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam.kho_tep import bam_file
from trung_tam.quan_tri import GOC_DU_AN, doc_dia_ban_may

LO_HO_SO = 50                 # số hồ sơ mỗi lần gửi
LO_DON = 100                  # số đơn của sổ đơn mỗi lần gửi
LO_BAM = 1000                 # số sha256 mỗi lần hỏi "tệp nào còn thiếu"
LO_CAY = 2000                 # số mục cây tệp mỗi lần ghi
LUU_TRU = '_luu_tru_may/'     # tiền tố cây tệp của lượt --luu-tru
BO_GOC = ('sao_luu', 'raw')   # thư mục con không đẩy ở phần tệp gốc (bản sao lưu, tờ thô của lần đọc .dgn) — --luu-tru mới đẩy
LO_TO_BYTE = 16 * 1024 * 1024  # tờ bản đồ: gửi theo lô tới khoảng ngần này byte nén (và tối đa BDT.NHIEU_TO_TOI_DA tờ)
BIEN_PHIEN = 'TRUNG_TAM_PHIEN'


class KhongDayDuoc(Exception):
    """Một mục không đẩy được — thông điệp là câu máy chủ trả (hoặc câu lỗi mạng)."""


# ------------------------------------------------------------------------------------------------------------ đăng nhập
def _credential():
    import ctypes
    from ctypes import wintypes

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [('Flags', wintypes.DWORD), ('Type', wintypes.DWORD), ('TargetName', wintypes.LPWSTR), ('Comment', wintypes.LPWSTR),
                    ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD), ('CredentialBlob', ctypes.POINTER(ctypes.c_byte)),
                    ('Persist', wintypes.DWORD), ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p),
                    ('TargetAlias', wintypes.LPWSTR), ('UserName', wintypes.LPWSTR)]
    return CREDENTIAL, ctypes.WinDLL('advapi32', use_last_error=True)


def doc_cred(dich):
    """Chuỗi bí mật mục `dich` (loại Generic, thân UTF-16LE như keyring) trong Windows Credential Manager → None khi không có / không phải
    Windows."""
    if sys.platform != 'win32':
        return None
    import ctypes
    CREDENTIAL, adv = _credential()
    p = ctypes.POINTER(CREDENTIAL)()
    if not adv.CredReadW(dich, 1, 0, ctypes.byref(p)):
        return None
    try:
        return ctypes.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize).decode('utf-16-le')
    finally:
        adv.CredFree(p)


def ghi_cred(dich, gia_tri, nguoi='BaNin'):
    """Lưu chuỗi bí mật vào Windows Credential Manager (mục Generic `dich`, giữ qua lần đăng nhập Windows) → True khi được."""
    if sys.platform != 'win32':
        return False
    import ctypes
    CREDENTIAL, adv = _credential()
    than = gia_tri.encode('utf-16-le')
    buf = (ctypes.c_byte * len(than)).from_buffer_copy(than)
    c = CREDENTIAL(Flags=0, Type=1, TargetName=dich, CredentialBlobSize=len(than), CredentialBlob=ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)),
                   Persist=2, UserName=nguoi)
    return bool(adv.CredWriteW(ctypes.byref(c), 0))


def phien_cua_app(may_chu):
    """Chuỗi phiên app Bá Nin đã lưu cho máy chủ này trong Windows Credential Manager (vo_app: keyring, đích "phien <máy chủ>.BaNin",
    thân UTF-16LE) — None khi không có / không phải Windows."""
    return doc_cred(f'phien {may_chu}.BaNin')


def tao_gui(may_chu, chuoi_phien):
    """→ gui(method, đường, json=None, content=None) → dict phản hồi; lỗi → KhongDayDuoc(câu)."""
    import httpx
    kh = httpx.Client(base_url=may_chu, headers={'Authorization': f'Bearer {chuoi_phien}'}, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))

    def gui(method, duong, json=None, content=None):
        try:
            r = kh.request(method, duong, json=json, content=content)
        except httpx.HTTPError as e:
            raise KhongDayDuoc(f'không tới được máy chủ ({type(e).__name__})') from None
        return tra_loi(r.status_code, r)
    return gui


def tra_loi(ma, r):
    try:
        than = r.json()
    except ValueError:
        than = {}
    if ma >= 400:
        raise KhongDayDuoc((than.get('loi') if isinstance(than, dict) else None) or f'máy chủ trả mã {ma}')
    return than


# ------------------------------------------------------------------------------------------------------------ tệp
def tai_tep_thieu(gui, bam_cua, nhan, thu):
    """Hỏi máy chủ tệp nào trong bam_cua {sha256: đường dẫn} còn thiếu rồi tải lên phần thiếu → (số tệp đã tải, số byte, có lỗi).
    thu(mục, hàm) chạy hàm, lỗi thì ghi mục hỏng và trả None."""
    da_tai = byte_tai = 0
    cac_bam = list(bam_cua)
    for dau in range(0, len(cac_bam), LO_BAM):
        thieu = thu(f'{nhan} — tệp', lambda: gui('POST', '/api/v1/nhap/tep/thieu', json={'sha256': cac_bam[dau:dau + LO_BAM]}))
        if thieu is None:
            return da_tai, byte_tai, True
        for sha256 in thieu['thieu']:
            f = bam_cua[sha256]
            if thu(f'{nhan} — tệp {Path(f).name}', lambda: gui('PUT', f'/api/v1/nhap/tep/{sha256}', content=Path(f).read_bytes())) is None:
                return da_tai, byte_tai, True
            da_tai += 1
            byte_tai += Path(f).stat().st_size
    return da_tai, byte_tai, False


def day_ho_so(gui, phien_ocr_id, dot, nhan, thu, bo_qua_tep=False, chi_ma=None, in_ra=print):
    """Hồ sơ của thư mục phiên `dot` (JSON + PDF trong ho_so/<Mã>/) → máy chủ: băm PDF, tải phần máy chủ thiếu, gửi JSON theo lô.
    chi_ma: chỉ các mã này (máy thợ chỉ đẩy hồ sơ Bước 4 vừa ghi). → {'them', 'sua', 'khong_doi', 'tai', 'byte'}, hoặc None khi lỗi."""
    _, review = RS.loi()
    _, images = HS._image_core()
    ds, loi_doc = HS.doc_thu_muc_ho_so(dot)
    for cau in loi_doc:
        in_ra(f'  bỏ qua — {cau}')
    lo, bam_cua, tong = [], {}, {'them': 0, 'sua': 0, 'khong_doi': 0}
    for ma_hs, ket_qua, cac_pdf in ds:
        if chi_ma is not None and ma_hs not in chi_ma:
            continue
        tep = []
        for f in ([] if bo_qua_tep else cac_pdf):
            sha256, _ = bam_file(f)
            bam_cua[sha256] = f
            tep.append({'ten': f.name, 'sha256': sha256, 'so_trang': images.page_count(f)})
        lo.append({'ma': ma_hs, 'ket_qua': review.deep_clean(ket_qua), 'tep': tep})
    da_tai, byte_tai, loi_tep = tai_tep_thieu(gui, bam_cua, nhan, thu)
    if loi_tep:
        return None
    for dau in range(0, len(lo), LO_HO_SO):
        kq = thu(f'{nhan} — hồ sơ', lambda: gui('PUT', f'/api/v1/nhap/phien-ocr/{phien_ocr_id}/ho-so', json={'ho_so': lo[dau:dau + LO_HO_SO]}))
        if kq is None:
            return None
        for k in tong:
            tong[k] += kq[k]
    in_ra(f'✓ {nhan}: hồ sơ thêm {tong["them"]}, cập nhật {tong["sua"]}, không đổi {tong["khong_doi"]}; tải {da_tai} tệp '
          f'({byte_tai / 1e6:.1f} MB)' + (' — không tải PDF (--bo-qua-tep)' if bo_qua_tep else ''))
    return {**tong, 'tai': da_tai, 'byte': byte_tai}


def kiem_de_gui(kiem):
    """File kiểm (<tên báo cáo>_kiem.json) của một báo cáo trên máy này → bản gửi máy chủ: đường dẫn của máy chỉ giữ tên file (bảng rà
    soát của báo cáo gom: <phiên>/<tên bảng>) như bo_chay.luu_bao_cao làm với vùng tạm; bỏ thư mục hồ sơ xuất kèm (nằm ở máy này)."""
    def ten(v):
        return PureWindowsPath(str(v)).name                # đọc được cả \ lẫn /
    k = dict(kiem)
    for khoa in ('bao_cao', 'mau', 'ra_soat'):
        if isinstance(k.get(khoa), str):
            k[khoa] = ten(k[khoa])
        elif isinstance(k.get(khoa), list):
            k[khoa] = [f'{PureWindowsPath(str(x)).parent.name}/{ten(x)}' for x in k[khoa]]
    if isinstance(k.get('kiem_cong_thuc'), dict):
        k['kiem_cong_thuc'] = {a: ten(b) if a in ('engine', 'ban_tinh_lai') and isinstance(b, str) else b for a, b in k['kiem_cong_thuc'].items()}
    if isinstance(k.get('xuat_ho_so'), dict):
        k['xuat_ho_so'] = {a: b for a, b in k['xuat_ho_so'].items() if a != 'thu_muc'}
    return k


def bao_cao_may(thu_muc, log, ma_phien=''):
    """Báo cáo Bước 5 đã xuất trong một thư mục của máy này (dot/<phiên>/bao_cao/, hoặc bao_cao_ocr/ của địa bàn khi ma_phien trống) —
    đọc bằng chính hàm của trang Tiến độ trên máy (core/tien_do._reports: bỏ file tạm / _recalc_check; giờ xuất = 'thoi_gian' của file
    kiểm > giờ trong tên file > giờ sửa file) → [(file, mục gửi máy chủ {'phien', 'ten', 'sha256', 'luc', 'kiem', 'cac_phien'})].
    cac_phien (báo cáo gom): mã các phiên đã gom, khóa 'phien' của file kiểm."""
    _, review = RS.loi()
    from core import tien_do
    out = []
    for b in tien_do._reports(thu_muc, log):
        f = b['file']
        if b['luc'] is None:                               # file vừa bị xóa / không đọc được giờ
            continue
        kiem = review.deep_clean(kiem_de_gui(tien_do._json(Path(log) / f'{f.stem}_kiem.json')))
        cac = kiem.get('phien') if not ma_phien and isinstance(kiem.get('phien'), list) else []
        out.append((f, {'phien': ma_phien, 'ten': f.name, 'sha256': bam_file(f)[0], 'luc': b['luc'].isoformat(timespec='seconds'),
                        'kiem': kiem, 'cac_phien': [str(p) for p in cac]}))
    return out


def day_bao_cao(gui, db_id, muc, nhan, thu, in_ra=print):
    """Báo cáo đã xuất trên máy này (muc = bao_cao_may(…)) → kho tệp + bảng bao_cao của máy chủ (PUT /api/v1/nhap/dia-ban/{id}/bao-cao).
    Không có báo cáo nào thì không gọi gì."""
    if not muc or tai_tep_thieu(gui, {m['sha256']: f for f, m in muc}, nhan, thu)[2]:
        return
    kq = thu(nhan, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/bao-cao', json={'bao_cao': [m for _, m in muc]}))
    if kq:
        in_ra(f'✓ {nhan}: {len(muc)} báo cáo đã xuất trên máy này — thêm {kq["them"]}, cập nhật {kq["sua"]}, không đổi {kq["khong_doi"]}')
        for d in kq.get('giu_may_chu') or []:
            in_ra(f'• {nhan}: {d} trùng tên một báo cáo xuất trên máy chủ — giữ bản của máy chủ')


def liet_ke_nguon(thu_muc):
    """Mọi file trong thư mục nguồn của một đơn vị (bỏ file / thư mục ẩn tên bắt đầu bằng dấu chấm) → {đường dẫn tương đối 'a/b.pdf':
    đường dẫn trên máy}."""
    thu_muc = Path(thu_muc)
    if not thu_muc.is_dir():
        return {}
    return {f.relative_to(thu_muc).as_posix(): f for f in sorted(thu_muc.rglob('*'))
            if f.is_file() and not any(x.startswith('.') for x in f.relative_to(thu_muc).parts)}


def day_ho_so_quet(gui, db_id, goc, ma, cac_don_vi, loai='gcn', bo_khac=False, in_ra=print):
    """Đẩy thư mục hồ sơ quét chờ OCR của các đơn vị (dau_vao/ho_so_quet/<đơn vị>/, đơn ĐKĐĐ: dau_vao/bieu_mau_da_ky/<thôn>/) lên máy
    chủ → [(mục, câu lỗi)]."""
    cfg, _, _ = SS.loi()
    dd = cfg.paths(goc, ma)
    goc_nguon = Path(dd['INPUT_SIGNED_FORMS' if loai == 'ddk' else 'INPUT_DOSSIER'])
    hong = []

    def thu(muc, ham):
        try:
            return ham()
        except KhongDayDuoc as e:
            hong.append((muc, str(e)))
            in_ra(f'✗ {muc}: {e}')
            return None
    for dv in cac_don_vi:
        nhan = f'hồ sơ quét {dv}' + (' (đơn ĐKĐĐ)' if loai == 'ddk' else '')
        tep = liet_ke_nguon(goc_nguon / dv)
        if not tep:
            hong.append((nhan, 'không có file nào trên máy này'))
            in_ra(f'✗ {nhan}: không có file nào trên máy này')
            continue
        bam = {d: bam_file(f)[0] for d, f in tep.items()}
        da_tai, byte_tai, loi_tep = tai_tep_thieu(gui, {bam[d]: f for d, f in tep.items()}, nhan, thu)
        if loi_tep:
            continue
        kq = thu(nhan, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ho-so-quet', json={
            'loai': loai, 'don_vi': dv, 'tep': [{'duong': d, 'sha256': s} for d, s in bam.items()], 'bo_khac': bo_khac}))
        if kq:
            in_ra(f'✓ {nhan}: {len(tep)} file — thêm {kq["them"]}, thay {kq["thay"]}, giữ {kq["giu"]}, gỡ {kq["bo"]}; tải {da_tai} tệp '
                  f'({byte_tai / 1e6:.1f} MB)')
    return hong


def day_tep(gui, db_id, goc, ma, cac_duong, in_ra=print, ghi_de_bao_cao_ngay=False, bo=(), nhan='tệp địa bàn', thieu_im=False):
    """Đẩy file của địa bàn vào cây tệp trên máy chủ (đầu vào các bước chạy ở máy thợ — vd dau_vao/excel/<file TDP>.xlsx). cac_duong:
    đường dẫn trong thư mục địa bàn (file, hoặc thư mục: mọi file bên trong, trừ file nằm trong thư mục con tên thuộc `bo`) → [(mục, câu
    lỗi)]. File bao_cao_ngay/ vừa được sửa ở tab Báo cáo ngày của bản web và khác bản của máy này → máy chủ giữ bản của nó (mục 'Báo cáo
    ngày' không đẩy được) trừ khi ghi_de_bao_cao_ngay. thieu_im: đường dẫn không có trên máy thì bỏ qua, không báo (phần tệp gốc)."""
    cfg, _, _ = SS.loi()
    thu_muc = Path(cfg.paths(goc, ma)['LOCALITY_PATH']).parent
    hong = []

    def thu(muc, ham):
        try:
            return ham()
        except KhongDayDuoc as e:
            hong.append((muc, str(e)))
            in_ra(f'✗ {muc}: {e}')
            return None
    tep = {}
    for d in cac_duong:
        p = thu_muc / d
        if p.is_dir():
            tep.update({f'{Path(d).as_posix().rstrip("/")}/{r}': f for r, f in liet_ke_nguon(p).items()
                        if not set(r.split('/')[:-1]) & set(bo)})
        elif p.is_file():
            tep[Path(d).as_posix()] = p
        elif not thieu_im:
            hong.append((d, 'không có trên máy này'))
            in_ra(f'✗ {d}: không có trên máy này')
    if not tep:
        return hong
    bam = {d: bam_file(f)[0] for d, f in tep.items()}
    da_tai, byte_tai, loi_tep = tai_tep_thieu(gui, {bam[d]: f for d, f in tep.items()}, nhan, thu)
    if not loi_tep:
        kq = ghi_cay(gui, db_id, bam, thu, nhan, ghi_de_bao_cao_ngay)
        if kq:
            giu = kq.get('giu_may_chu')
            so = len(tep) - (len([d for d in tep if d.startswith('bao_cao_ngay/')]) if giu else 0)
            in_ra(f'✓ {nhan}: {so} file — thêm {kq["them"]}, thay {kq["thay"]}, giữ {kq["giu"]}; tải {da_tai} tệp ({byte_tai / 1e6:.1f} MB)')
            if giu:
                cau = (f'file Báo cáo ngày trên máy chủ vừa được {giu["nguoi"] or "một người"} sửa ở bản web và khác bản của máy này '
                       f'({", ".join(giu["tep"])}) — máy chủ GIỮ bản đang có. Cần bản đó trên máy này thì tải ở tab Báo cáo ngày của bản web '
                       '(nút Tải file báo cáo); chạy lại với --ghi-de-bao-cao-ngay để thay bằng bản của máy này')
                hong.append(('Báo cáo ngày', cau))
                in_ra(f'✗ Báo cáo ngày: {cau}')
    return hong


def ghi_cay(gui, db_id, bam, thu, nhan, ghi_de_bao_cao_ngay=False):
    """Ghi {đường dẫn cây tệp: sha256} vào cây tệp của địa bàn theo lô LO_CAY → kết quả cộng dồn {them, thay, giu, giu_may_chu?} hoặc None
    khi một lô lỗi (thu đã ghi mục hỏng)."""
    ds, tong = list(bam.items()), {'them': 0, 'thay': 0, 'giu': 0}
    for dau in range(0, len(ds), LO_CAY):
        kq = thu(nhan, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/tep', json={
            'tep': [{'duong': d, 'sha256': s} for d, s in ds[dau:dau + LO_CAY]], 'ghi_de_bao_cao_ngay': ghi_de_bao_cao_ngay}))
        if kq is None:
            return None
        for k in ('them', 'thay', 'giu'):
            tong[k] += kq.get(k, 0)
        if kq.get('giu_may_chu'):
            tong['giu_may_chu'] = kq['giu_may_chu']
    return tong


def tep_goc(dd, goc, ma, ban_do=True, phien_b1=()):
    """Đường dẫn (trong thư mục địa bàn) của phần tệp gốc mỗi lượt đẩy: Excel đầu vào; khi đẩy bản đồ thêm .dgn gốc, thư mục bản đồ, danh
    sách phân loại của các phiên Bước 1 `phien_b1`."""
    cfg, _, _ = SS.loi()
    thu_muc = Path(cfg.paths(goc, ma)['LOCALITY_PATH']).parent

    def tuong_doi(k):
        return Path(dd[k]).relative_to(thu_muc).as_posix()
    out = [tuong_doi('INPUT_EXCEL')]
    if ban_do:
        out += [tuong_doi('INPUT_MAP'), tuong_doi('MAP_DIR')]
        out += [Path(cfg.batch_folder(p, batch_dir=dd['BATCH_DIR'])['CLASSIFICATION']).relative_to(thu_muc).as_posix() for p in dict.fromkeys(phien_b1)]
    return out


def day_luu_tru(gui, db_id, goc, ma, in_ra=print):
    """--luu-tru: mọi file trong thư mục địa bàn của máy này mà máy chủ CHƯA có (theo sha256) → tải lên + cây tệp _luu_tru_may/<đường
    dẫn> → [(mục, câu lỗi)]. File máy chủ đã có (ở bất kỳ đâu) không ghi thêm."""
    from concurrent.futures import ThreadPoolExecutor
    cfg, _, _ = SS.loi()
    thu_muc = Path(cfg.paths(goc, ma)['LOCALITY_PATH']).parent
    hong, nhan = [], 'lưu trữ'

    def thu(muc, ham):
        try:
            return ham()
        except KhongDayDuoc as e:
            hong.append((muc, str(e)))
            in_ra(f'✗ {muc}: {e}')
            return None
    tep = liet_ke_nguon(thu_muc)
    in_ra(f'  lưu trữ: băm {len(tep)} file của {thu_muc} …')
    with ThreadPoolExecutor(8) as ex:
        bam = dict(zip(tep, ex.map(lambda f: bam_file(f)[0], tep.values())))
    ds_bam = sorted(set(bam.values()))
    thieu = set()
    for dau in range(0, len(ds_bam), LO_BAM):
        kq = thu(nhan, lambda: gui('POST', '/api/v1/nhap/tep/thieu', json={'sha256': ds_bam[dau:dau + LO_BAM]}))
        if kq is None:
            return hong
        thieu.update(kq['thieu'])
    can = {d: s for d, s in bam.items() if s in thieu}
    if not can:
        in_ra(f'✓ lưu trữ: {len(tep)} file — máy chủ đã có đủ')
        return hong
    da_tai, byte_tai, loi_tep = tai_tep_thieu(gui, {s: tep[d] for d, s in can.items()}, nhan, thu)
    if not loi_tep:
        kq = ghi_cay(gui, db_id, {LUU_TRU + d: s for d, s in can.items()}, thu, nhan)
        if kq:
            in_ra(f'✓ lưu trữ: {len(can)} / {len(tep)} file máy chủ chưa có → {LUU_TRU} — tải {da_tai} tệp ({byte_tai / 1e6:.1f} MB)')
    return hong


def don_may(dd):
    """Sổ đơn của trang Nhập đơn trên máy này (data/<địa bàn>/nhap_don/<ngày>/<id>/don.json — core/so_don), MỌI đơn kể cả đã xóa →
    [(mục gửi PUT /api/v1/nhap/dia-ban/{id}/don, {sha256: file})]: ngày lưu = thư mục ngày; form như bản web lưu ({than: {mau, du_lieu},
    o_nhap: ô nhập trình duyệt, ngay_don: ngày in trên đơn}); trạng thái: đã xóa → huy, đã ghi vào phiên ddk_<thôn> (khóa 'phien' — lưu
    trên máy ghi thẳng kết quả vào phiên, không OCR lại) → da_chuyen, còn lại da_luu; tệp: "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" trong
    dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (như In cả ngày trên máy) + chu_ky.png / truoc.jpg / sau.jpg của bản ghi; đơn đã xóa không gửi tệp.
    don.json hỏng bỏ qua."""
    cfg = SS.loi()[0]                                 # nạp scripts/ + ui/ vào sys.path
    from core import ky_bu as late_signature
    from core import so_don as SD
    from ocr import ingest
    goc = Path(dd['FORM_ENTRY_DIR'])
    so = SD.SavedFormStore(goc)
    out = []
    for ngay in sorted(so.days()):
        for t in sorted(p for p in (goc / ngay).iterdir() if p.is_dir() and SD._ID.fullmatch(p.name)):
            try:
                r = json.loads((t / SD.RECORD_FILE).read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not isinstance(r, dict) or r.get('trang_thai') not in (SD.SAVED, SD.DELETED):
                continue
            ma, thon = str(r.get('ma') or ''), str(r.get('thon') or '')
            xoa = r['trang_thai'] == SD.DELETED
            bam, tep = {}, {}
            if not xoa:
                try:
                    tm = cfg.dkdd_source_folder(thon, dd['INPUT_SIGNED_FORMS']) / ingest.dossier_folder_name(cfg.nfc(ma))
                except ValueError:
                    tm = None
                ten = ingest.dossier_folder_name(cfg.nfc(ma)) if tm else ''
                cac = {'don': tm / f'{ten} - GCN.pdf', 'cccd': tm / f'{ten} - GT.pdf'} if tm else {}
                cac.update({loai: t / f for loai, f in SD.IMAGE_FILES.items() if loai in (r.get('anh') or [])})
                for loai, f in cac.items():
                    if f.is_file():
                        tep[loai] = bam_file(f)[0]
                        bam[tep[loai]] = f
            ky_bu = [s.get('luc') for s in r.get('su_kien') or [] if s.get('loai') == 'ky_bu' and s.get('luc')]
            form = {'than': {'mau': r.get('mau') or '', 'du_lieu': r.get('du_lieu') or {}}, 'ngay_don': late_signature.form_date(r).isoformat()}
            if isinstance(r.get('form'), dict):
                form['o_nhap'] = r['form']
            # đơn nhập từ máy khác (khóa nguon_nhap — "đơn dựng ở máy khác", 12/11/2026): giờ lưu là giờ đặt sẵn, không phải giờ thật
            out.append(({'id': r['id'], 'rev': int(r.get('rev') or 0), 'ngay_luu': ngay, 'tao_luc': str(r.get('tao_luc') or f'{ngay}T00:00:00'),
                         'gio_ro': bool(r.get('tao_luc')) and not r.get('nguon_nhap'),
                         'ma': ma, 'thon': thon, 'ho_ten': str(r.get('ho_ten') or ''), 'mau': str(r.get('mau') or ''),
                         'so_thua': len(r.get('thua') or []),
                         'trang_thai': 'huy' if xoa else 'da_chuyen' if r.get('phien') else 'da_luu', 'form': form,
                         'ky_bu_luc': ky_bu[-1] if ky_bu else None, 'phien': str(r.get('phien') or ''), 'tep': tep}, bam))
    return out


def day_so_don(gui, db_id, dd, thu, hong, in_ra=print, ghi_de=False):
    """Sổ đơn của trang Nhập đơn trên máy này (don_may) → bảng don_dkdd của máy chủ (PUT /api/v1/nhap/dia-ban/{id}/don): cột Theo ngày
    của trang Nhập đơn trên bản web có đủ các ngày, mở được đơn, In cả ngày như trên máy (18/11/2026). Tải trước tệp máy chủ chưa có, gửi
    theo lô. Đơn sửa cả trên máy lẫn trên bản web từ lần đẩy trước, mã trùng một đơn khác trên máy chủ, mã / thôn sai → mục không đẩy được
    (✗); ghi_de (--ghi-de-so-don) thay đơn sửa cả hai phía bằng bản của máy này. Sổ trống → không gọi gì."""
    ds = don_may(dd)
    if not ds:
        return
    nhan = 'sổ đơn (trang Nhập đơn)'
    da_tai, byte_tai, loi_tep = tai_tep_thieu(gui, {s: f for _, b in ds for s, f in b.items()}, nhan, thu)
    if loi_tep:
        return
    tong = {'them': 0, 'sua': 0, 'huy': 0, 'khong_doi': 0, 'bo_qua': 0}
    cau = []
    for dau in range(0, len(ds), LO_DON):
        kq = thu(nhan, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/don', json={'don': [m for m, _ in ds[dau:dau + LO_DON]], 'ghi_de': ghi_de}))
        if kq is None:
            return
        for k in tong:
            tong[k] += kq[k]
        for g in kq['giu_may_chu']:
            if g['ly_do'] == 'da_chuyen_web':
                cau.append(f'đơn {g["ma"]} đã sửa trên máy này nhưng trên máy chủ đã chuyển vào OCR ở bản web — không thay được')
            else:
                cau.append(f'đơn {g["ma"]} sửa cả trên máy này lẫn trên bản web ({g["nguoi"] or "một người"}, {g["luc"][:16].replace("T", " ")}) '
                           'từ lần đẩy trước — máy chủ GIỮ bản của nó; chạy lại với --ghi-de-so-don để thay bằng bản của máy này')
        for t in kq['trung_ma']:
            noi = 'một đơn khác của sổ đơn máy này' if t['tu_may'] else ('đơn điện thoại gửi' if t['nguon'] == 'dien_thoai' else 'đơn lưu trên bản web')
            cau.append(f'mã {t["ma"]} đã có {noi} trên máy chủ (ngày lưu {t["ngay"]}) — không đẩy, không gộp; xem lại hai đơn rồi hủy một '
                       'đơn trước khi đẩy lại')
        cau += [f'đơn {x["ma"]}: {x["cau"]}' for x in kq['loi']]
    in_ra(f'✓ {nhan}: {len(ds)} đơn trên máy này — thêm {tong["them"]}, cập nhật {tong["sua"]}, hủy {tong["huy"]}, không đổi '
          f'{tong["khong_doi"]}' + (f', bỏ qua {tong["bo_qua"]} đơn đã xóa chưa từng đẩy' if tong['bo_qua'] else '')
          + f'; tải {da_tai} tệp ({byte_tai / 1e6:.1f} MB)')
    for c in cau:
        hong.append((nhan, c))
        in_ra(f'✗ {nhan}: {c}')


def cac_don_vi_co_nguon(goc, ma, loai='gcn'):
    cfg, _, _ = SS.loi()
    thu_muc = Path(cfg.paths(goc, ma)['INPUT_SIGNED_FORMS' if loai == 'ddk' else 'INPUT_DOSSIER'])
    return sorted(d.name for d in thu_muc.iterdir() if d.is_dir() and not d.name.startswith(('.', '_'))) if thu_muc.is_dir() else []


# ------------------------------------------------------------------------------------------------------------ đẩy
def keo_quy_chu(gui, goc, ma, db_id, thu, hong, in_ra=print):
    """Quy chủ sửa trên máy chủ trung tâm (thẻ thửa trang Bản đồ — bảng quy_chu_sua) → máy này, như quy chủ trên trang Bản đồ của máy:
    thêm dòng vào nhật ký quy chủ (ban_do/nhat_ky_quy_chu.xlsx — BDT.dong_nhat_ky_tu_may_chu, dòng đã có thì bỏ qua) rồi áp vào file
    phân loại Bước 1 của phiên mới nhất từng TDP có dòng mới (quy_chu.ap_dung — chạy lại Bước 1 cũng áp lại từ nhật ký). Chạy trước khi
    đọc nhật ký để đẩy bản đồ, nên lần đẩy này mang luôn các dòng vừa kéo. File đang mở trong Excel / vừa bị ghi → báo, chạy lại sau."""
    _, cfg, paths = BDT.loi()
    import quy_chu as QC
    ds = thu('quy chủ trên máy chủ', lambda: gui('GET', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/quy-chu-sua'))
    if not ds:
        return
    dd = cfg.paths(goc, ma)
    p_nk = Path(dd['MAP_JOURNAL'])
    try:
        moi = BDT.dong_nhat_ky_tu_may_chu(ds, QC.read_journal(p_nk))
        if moi:
            QC.write_journal(p_nk, moi)
    except PermissionError:
        hong.append(('quy chủ trên máy chủ', f'{p_nk.name} đang mở trong Excel'))
        in_ra(f'✗ quy chủ trên máy chủ: {p_nk.name} đang mở trong Excel — đóng Excel rồi chạy lại')
        return
    except (OSError, ValueError) as e:
        hong.append(('quy chủ trên máy chủ', str(e)))
        in_ra(f'✗ quy chủ trên máy chủ: không ghi được nhật ký quy chủ: {e}')
        return
    if not moi:
        in_ra(f'✓ quy chủ trên máy chủ: {len(ds)} thửa, máy này đã có đủ')
        return
    phien_tdp = {cfg.normalize_tdp(t): (t, cac[0]) for t, cac in paths.list_tdp(include_unassigned=True, dot_dir=dd['BATCH_DIR']).items()}
    so_o, ghi, loi = 0, 0, []
    for k in sorted({cfg.normalize_tdp(d['TDP']) for d in moi if d['Sheet'] != QC.OUTSIDE_LIST}):     # thửa ngoài danh sách: chỉ nhật ký
        if k not in phien_tdp:
            loi.append(f'TDP {k or "(chưa gắn)"} không có phiên Bước 1 trên máy này')
            continue
        tdp, phien = phien_tdp[k]
        f = cfg.batch_folder(phien, dd['BATCH_DIR'])['CLASSIFICATION'] / cfg.CLASSIFICATION_FILE
        try:
            kq = QC.apply_use(f, p_nk, tdp)
        except PermissionError:
            loi.append(f'{f.name} của phiên {phien} đang mở trong Excel')
            continue
        except (OSError, RuntimeError, ValueError) as e:
            loi.append(f'{f.name} của phiên {phien}: {e}')
            continue
        so_o += kq['o']
        ghi += bool(kq['o'])
    in_ra(f'✓ quy chủ trên máy chủ: kéo về {len(moi)} ô của {len({d[QC.COLUMN_CODE] for d in moi})} thửa vào nhật ký quy chủ, '
          f'ghi {so_o} ô vào {ghi} file phân loại')
    for cau in loi:
        hong.append(('quy chủ trên máy chủ', cau))
        in_ra(f'✗ quy chủ trên máy chủ: {cau} — nhật ký đã có, chạy lại day_len (hoặc chạy lại Bước 1) để ghi vào file phân loại')


def _in_canh_bao_nham(canh_bao, in_ra):
    """In hậu kiểm nhầm số thửa (#1115) máy chủ trả kèm lượt import: tối đa 20 dòng đầu, còn lại đếm gộp. Máy chủ bản cũ không trả
    trường này thì không in gì."""
    if not isinstance(canh_bao, dict) or not canh_bao.get('so'):
        return
    in_ra(f'⚠ bản đồ — hậu kiểm nhầm số thửa: {canh_bao["so"]} đa giác so_thua không có trong phân loại nhưng so_khac khớp diện tích '
          '— đọc lại .dgn các tờ dưới đây rồi đẩy lại, không sửa tay CSDL')
    ds = canh_bao.get('ds') or []
    for d in ds[:20]:
        in_ra(f'• tờ {d["to"]} (bộ {d["bo"]} tờ {d["to_bo"]}): đang gán thửa {d["so_thua"]}, số khớp phân loại + diện tích '
              f'{d["so_khac"]} ({d["dien_tich"]} m²)')
    if canh_bao['so'] > min(len(ds), 20):
        in_ra(f'• … còn {canh_bao["so"] - min(len(ds), 20)} đa giác nữa (danh sách đầy đủ ở nhật ký day_len trên máy chủ)')


def kiem_nham_so_thua(goc, ma, in_ra=print, xuat_csv=None, so_sanh_csv=None):
    """--kiem-nham-so-thua (#1115): dry-run hậu kiểm nhầm số thửa trên file của máy này (BDT.kiem_nham_so_thua_may — chỉ đọc, không
    gọi máy chủ, không sửa CSDL) → in checklist đọc lại .dgn theo tờ; xuat_csv (đường dẫn, --xuat-csv) thì ghi thêm checklist đó ra
    file CSV (BDT.checklist_nham_so_thua_csv — ghi đè, tạo thư mục cha; đây là file duy nhất lượt này ghi, đúng chỗ người chạy chỉ
    định). → mã thoát: 1 khi còn mẫu nghi nhầm / tờ lớp chính mang lỗi / không đối chiếu được (thiếu phân loại, tờ hỏng) / không
    ghi được CSV, 0 khi sạch (CSV sạch chỉ còn dòng tiêu đề)."""
    kq = BDT.kiem_nham_so_thua_may(goc, ma)
    in_ra(f'Kiểm nhầm số thửa (dry-run, chỉ đọc máy này — không đẩy, không sửa CSDL): {ma} — {kq["so_to_kiem"]} tờ lớp chính, '
          f'{kq["so_phan_loai"]} thửa phân loại Bước 1')
    for cau in kq['loi']:
        in_ra(f'✗ {cau}')
    for t in kq['theo_to']:
        nguon = f', nguồn {t["nguon"]}' if t['nguon'] else ''
        loi_to = f' — tờ đang lỗi: {t["loi_to"]}' if t['loi_to'] else ''
        in_ra(f'☐ tờ {t["to"]} (bộ {t["bo"]} tờ {t["to_bo"]}{nguon}): {len(t["ds"])} mẫu nghi nhầm{loi_to} — đọc lại .dgn tờ này')
        for d in t['ds']:
            in_ra(f'  • đang gán thửa {d["so_thua"]}, số khớp phân loại + diện tích {d["so_khac"]} ({d["dien_tich"]} m²)')
    loi_csv = ''
    if xuat_csv:
        tep_csv = Path(xuat_csv)
        try:
            if str(tep_csv.parent) not in ('', '.'):
                tep_csv.parent.mkdir(parents=True, exist_ok=True)
            with open(tep_csv, 'w', encoding='utf-8', newline='') as f:   # newline='': CRLF của CSV không nhân đôi trên Windows
                f.write(BDT.checklist_nham_so_thua_csv(kq, ma))
        except OSError as e:
            loi_csv = str(e)
            in_ra(f'✗ checklist CSV {tep_csv}: không ghi được ({e}) — dry-run vẫn chỉ đọc, chưa đẩy / sửa gì')
        else:
            in_ra(f'✓ checklist CSV: {tep_csv} ({len(BDT.dong_checklist_nham_so_thua(kq, ma))} dòng dữ liệu — '
                  'mở Excel lọc theo tờ mà đọc lại .dgn, điền hai cột cuối khi xong)')
    loi_so_sanh = ''
    if so_sanh_csv:
        try:
            cu = BDT.doc_checklist_nham_so_thua_csv(Path(so_sanh_csv).read_text(encoding='utf-8-sig'))
        except (OSError, ValueError) as e:
            loi_so_sanh = str(e)
            in_ra(f'✗ so sánh checklist {so_sanh_csv}: không đọc được ({e}) — dry-run vẫn chỉ đọc, chưa đẩy / sửa gì')
        else:
            ss = BDT.so_sanh_checklist_nham_so_thua(cu, BDT.dong_checklist_nham_so_thua(kq, ma))
            dem = {k: sum(n for _, n in v) for k, v in ss.items()}
            in_ra(f"So sánh với checklist lượt trước ({so_sanh_csv}): đã hết {dem['het']} mẫu, còn {dem['con']} mẫu, "
                  f"mới phát sinh {dem['moi']} mẫu (theo trọng số Số mẫu gộp)")
            for nhan, khoa in (('còn', 'con'), ('mới', 'moi')):
                for d, n in ss[khoa][:20]:
                    in_ra(f"  • {nhan} ×{n}: {d['loai_canh_bao']} — tờ {d['to'] or '—'} (bộ {d['bo'] or '—'} tờ {d['to_bo'] or '—'}), "
                          f"đang gán {d['so_thua_dang_gan'] or '—'} → khớp {d['so_khac_khop'] or '—'}")
    if (loi_csv or loi_so_sanh) and not (kq['so'] or kq['theo_to'] or kq['loi']):
        in_ra('\nXong dry-run: không mẫu nghi nhầm nhưng checklist CSV / so sánh checklist lỗi (dòng ✗ trên) — sửa đường dẫn rồi chạy lại.')
        return 1
    if kq['so'] or kq['theo_to'] or kq['loi']:
        them = f', {len(kq["loi"])} chỗ không đối chiếu được' if kq['loi'] else ''
        in_ra(f'\nXong dry-run: {kq["so"]} mẫu nghi nhầm trên {len(kq["theo_to"])} tờ cần đọc lại .dgn{them} — '
              'đọc lại xong chạy lại lệnh này, sạch rồi mới đẩy thật bằng day_len (không sửa tay CSDL).')
        return 1
    in_ra('\nXong dry-run: không mẫu nghi nhầm, không tờ lớp chính nào mang lỗi — đẩy thật bằng day_len được.')
    return 0


def day_ban_do(gui, goc, ma, db_id, thu, hong, in_ra=print, ghi_de_bo_ban_do=False):
    """Bản đồ: quy chủ sửa trên máy chủ kéo về máy này (keo_quy_chu) → danh sách bộ (kèm tờ đang có — tờ máy này đã bỏ thì máy chủ xóa)
    → hỏi máy chủ tờ nào khác sha256 → tải các tờ đó theo lô → kết quả Bước 1 + nhật ký quy chủ (thay cả bảng). → các phiên Bước 1
    máy chủ đã nhận bản của máy này (TDP máy chủ giữ bản chạy trên đó thì không tính) — phần tệp gốc đẩy danh sách phân loại của chúng."""
    keo_quy_chu(gui, goc, ma, db_id, thu, hong, in_ra)
    bd = BDT.doc_may(goc, ma)
    for cau in bd['loi']:
        hong.append(('bản đồ', cau))
        in_ra(f'✗ bản đồ: {cau}')
    if bd['bo']:
        ds_bo = [{**{k: v for k, v in b.items() if k != 'to'}, 'to': list(b['to'])} for b in bd['bo']]
        kq = thu('bản đồ — bộ', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/bo',
                                             json={'chinh': bd['chinh'], 'bo': ds_bo, 'ghi_de': ghi_de_bo_ban_do}))
        if kq is None:
            return []
        for g in kq.get('giu_may_chu') or []:
            in_ra(f'• bản đồ — bộ "{g["ten"]}" ({g["ma"]}) {BDT.GIU_BO.get(g["ly_do"], g["ly_do"])} — máy chủ giữ bản đang có; '
                  '--ghi-de-bo-ban-do để thay bằng bản của máy này')
        goi, theo_bo = {}, {}
        for b in bd['bo']:
            for so_to, f in b['to'].items():
                try:
                    tj = json.loads(f.read_text(encoding='utf-8'))
                except (OSError, ValueError) as e:
                    hong.append(('bản đồ', f'tờ {so_to} ({b["ten"]}) hỏng: {e}'))
                    in_ra(f'✗ bản đồ: tờ {so_to} ({b["ten"]}) hỏng — đọc lại tờ ở trang Quản trị, mục Bộ bản đồ')
                    continue
                sha, nen = BDT.dong_goi_to(tj)
                goi[(b['ma'], so_to)] = (sha, nen, BDT.goc_to(tj))
                theo_bo.setdefault(b['ma'], {})[so_to] = sha
        khac = thu('bản đồ — tờ', lambda: gui('POST', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/to-khac', json={'theo_bo': theo_bo}))
        tong = {'them': 0, 'sua': 0, 'khong_doi': 0}
        byte_tai = 0
        canh_bao_to = {'so': 0, 'ds': []}          # gộp hậu kiểm từng lô tờ; chỉ in khi không đẩy phân loại (bước đó hậu kiểm toàn bộ)
        if khac is not None:
            can = [(m, t) for m, ds in khac['khac'].items() for t in ds]
            lo, co_lo = [], 0
            for i, (m, t) in enumerate(can):
                sha, nen, goc = goi[(m, t)]
                lo.append({'bo': m, 'so_to': t, 'sha256': sha, 'noi_dung': base64.b64encode(nen).decode('ascii'), 'goc': goc})
                co_lo += len(nen)
                if co_lo >= LO_TO_BYTE or len(lo) >= BDT.NHIEU_TO_TOI_DA or i == len(can) - 1:
                    kq = thu('bản đồ — tờ', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/to', json={'to': lo}))
                    if kq is None:
                        break
                    for k in tong:
                        tong[k] += kq[k]
                    cb = kq.get('canh_bao_nham_so_thua') or {}
                    canh_bao_to['so'] += cb.get('so') or 0
                    canh_bao_to['ds'] += (cb.get('ds') or [])[:20 - len(canh_bao_to['ds'])]
                    byte_tai += co_lo
                    lo, co_lo = [], 0
            in_ra(f'✓ bản đồ: {len(bd["bo"])} bộ, {len(goi)} tờ — tải {tong["them"] + tong["sua"]} tờ ({byte_tai / 1e6:.1f} MB nén), '
                  f'{len(goi) - len(can)} tờ không đổi')
    else:
        canh_bao_to = {'so': 0, 'ds': []}
    if bd['phan_loai'] or bd['quy_chu']:
        kq = thu('bản đồ — Bước 1', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/phan-loai',
                                               json={'tdp': bd['phan_loai'], 'quy_chu': bd['quy_chu']}))
        if kq:
            in_ra(f'✓ bản đồ — Bước 1: {kq["so_thua"]} thửa của {kq["so_tdp"]} phiên Bước 1, {kq["so_quy_chu"]} thửa quy chủ trên bản đồ')
            for g in kq.get('giu_may_chu') or []:
                in_ra(f'• bản đồ — Bước 1: TDP {g["tdp"] or "(chưa gắn)"} giữ bản chạy trên máy chủ (bản web — phiên {g["phien"]}, '
                      f'{g["luc"].replace("T", " ")}) — mới hơn bản của máy này')
            _in_canh_bao_nham(kq.get('canh_bao_nham_so_thua'), in_ra)
            giu = {g['tdp'] for g in kq.get('giu_may_chu') or []}
            return [t['phien'] for t in bd['phan_loai'] if t['tdp'] not in giu]
    _in_canh_bao_nham(canh_bao_to, in_ra)
    return []


def keo_khai_bao(gui, goc, ma, in_ra=print):
    """--keo-khai-bao: khai báo địa bàn đang có trên máy chủ (sửa ở trang Quản trị của bản web) → file của máy này, bằng chính các hàm ghi
    của config: tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ vào dia_ban.json (các khóa khác của file giữ nguyên); danh sách thôn, tờ của thôn,
    thôn cũ thay cả thon.json. Hai file đang có được chép sang data/_he_thong/sao_luu_khai_bao/<tỉnh>_<xã>_<ngày giờ>/ trước khi ghi.
    Máy chủ không tới được / chưa có địa bàn → KhongDayDuoc; file hỏng, giá trị sai → ValueError (chưa chắc đã ghi hết)."""
    import shutil
    from datetime import datetime
    cfg = SS.loi()[0]
    kb = gui('GET', f'/api/v1/nhap/dia-ban?ma={ma}')
    dd = cfg.paths(goc, ma)
    f_db, f_thon = Path(dd['LOCALITY_PATH']), Path(dd['VILLAGE_PATH'])
    co = [f for f in (f_db, f_thon) if f.is_file()]
    if co:
        luu = Path(goc) / 'data' / '_he_thong' / 'sao_luu_khai_bao' / f'{ma.replace("/", "_")}_{datetime.now():%Y%m%d_%H%M%S}'
        luu.mkdir(parents=True, exist_ok=True)
        for f in co:
            shutil.copy2(f, luu / f.name)
        in_ra(f'  bản đang có của máy này đã chép sang {luu}')
    ch = kb.get('cau_hinh') or {}
    may = cfg.read_json_for_edit(f_db)                   # dia_ban.json hỏng → dừng ở đây, chưa ghi gì
    cfg.save_name(kb['ten_tinh'], kb['ten_xa'], f_db)
    if kb.get('ma_xa'):
        cfg.save_commune_code(kb['ma_xa'], f_db)
    for khoa, luu in (('dia_chi_2_cap', cfg.save_two_level_address), ('quy_doi_to', cfg.save_sheet_conversion)):
        v = ch.get(khoa)
        if may.get(khoa) != v:                        # chỉ ghi khóa khác máy chủ (khóa giống thì để nguyên như file đang ghi)
            luu(v if isinstance(v, dict) else None, f_db)
    thon = sorted(kb['thon'], key=lambda t: t.get('thu_tu', 0))
    ds = cfg.save_villages([t['ten'] for t in thon], village_path=f_thon, input_dossier=dd['INPUT_DOSSIER'],
                      sheet_map={t['ten']: t.get('to_ban_do') or [] for t in thon}, old_village={t['ten']: t.get('thon_cu') or {} for t in thon})
    in_ra(f'✓ khai báo địa bàn {ma}: đã lấy bản của máy chủ về máy này — {kb["ten_xa"]}, {kb["ten_tinh"]}; {len(ds)} thôn')


def _dem_trang_thai(dong):
    dem = Counter(d.get('_trang_thai') or '' for d in dong)
    return ', '.join(f'{k} {n}' for k, n in sorted(dem.items())) or 'trống'


def keo_ra_soat(gui, goc, ma, cac_phien, in_ra=print):
    """--keo-ra-soat (18/11/2026): bảng rà soát đang có trên máy chủ (người kiểm sửa / gộp ở bản web) → file bảng của máy này, để báo cáo,
    Bước 5 và trang Rà soát trên máy dùng đúng bản mới nhất. Bảng chính ghi vào file bảng chính đang có của phiên (tên nào cũng vậy), bảng
    phụ theo tên. File đang có được chép sang dot/<phiên>/sao_luu/truoc_keo_may_chu_<ngày giờ>/ trước khi ghi; file đang mở trong Excel thì
    không ghi. Chỉ ghi bảng — hồ sơ, manifest, tổng kết của máy này giữ nguyên. → [(mục, câu lỗi)] các mục không kéo được."""
    import shutil
    from datetime import datetime
    cfg = SS.loi()[0]
    _, review = RS.loi()
    from trung_tam import bo_chay
    hong = []
    db_id = next((d['id'] for d in gui('GET', '/api/v1/dia-ban') if d['ma'] == ma), None)
    if db_id is None:
        in_ra(f'✗ địa bàn {ma}: máy chủ chưa có địa bàn này')
        return [('địa bàn', 'máy chủ chưa có địa bàn này')]
    tren_may_chu = {p['ma']: p for p in gui('GET', f'/api/v1/dia-ban/{db_id}/phien-ocr')}
    dot = Path(cfg.paths(goc, ma)['BATCH_DIR'])
    luc = f'{datetime.now():%Y%m%d_%H%M%S}'
    for ma_phien in cac_phien:
        nhan = f'phiên {ma_phien}'
        po, thu_muc = tren_may_chu.get(ma_phien), dot / ma_phien
        loi = ('máy chủ chưa có phiên này' if po is None else 'máy chủ chưa có bảng rà soát nào của phiên này' if not po['bang']
               else 'máy này chưa có thư mục phiên (đồng bộ hồ sơ trước)' if not thu_muc.is_dir() else None)
        if loi:
            hong.append((nhan, loi))
            in_ra(f'✗ {nhan}: {loi}')
            continue
        dang_co = {cfg.table_key(f.name): f for f in cfg.review_tables(thu_muc)}
        for b in po['bang']:
            muc = f'{nhan} — bảng {b["ten"]}'
            tep = dang_co.get(b['ten']) or thu_muc / b['ten']
            tam = tep.with_name(f'.keo_{tep.name}')
            try:
                if (tep.parent / f'~${tep.name}').exists():
                    raise KhongDayDuoc(f'{tep.name} đang mở trong Excel — đóng file rồi chạy lại')
                dong = [RS.dong_tu_json(d) for d in gui('GET', f'/api/v1/nhap/phien-ocr/{po["id"]}/bang/{b["ten"]}')['dong']]
                cu = ''
                if tep.is_file():
                    cu = f'; máy này trước đó {_dem_trang_thai(review.read_review(tep, full=True))}'
                    luu = thu_muc / 'sao_luu' / f'truoc_keo_may_chu_{luc}'
                    luu.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(tep, luu / tep.name)
                    cu += f' (bản cũ chép sang {luu})'
                bo_chay.ghi_tep_bang(tam, dong)
                os.replace(tam, tep)
            except (KhongDayDuoc, OSError, SystemExit, ValueError, KeyError) as e:
                tam.unlink(missing_ok=True)
                hong.append((muc, str(e)))
                in_ra(f'✗ {muc}: {e}')
                continue
            in_ra(f'✓ {muc} → {tep.name}: {len(dong)} dòng — {_dem_trang_thai(dong)}{cu}')
    return hong


def day(gui, goc, ma, cac_phien=(), ghi_de=False, bo_qua_tep=False, in_ra=print, ban_do=True, ghi_de_khai_bao=False, ghi_de_da_lam=False,
        ghi_de_so_don=False, ghi_de_bo_ban_do=False):
    """Đẩy địa bàn `ma` (và các phiên `cac_phien`) từ thư mục dự án `goc` lên máy chủ qua `gui`. → [(mục, câu lỗi)] các mục không đẩy
    được (rỗng = xong hết). Khai báo địa bàn vừa được sửa trên máy chủ và khác bản của máy này → máy chủ giữ bản của nó (mục 'khai báo
    địa bàn' vào danh sách không đẩy được, các mục sau vẫn đẩy) trừ khi ghi_de_khai_bao; danh sách đã làm vừa được lưu trên máy chủ (ô
    Tổng hợp thửa đã xử lý của bản web) cũng vậy, trừ khi ghi_de_da_lam; đơn của sổ đơn sửa cả ở máy này lẫn trên bản web — trừ khi
    ghi_de_so_don; bộ bản đồ làm trên trang Quản trị của bản web (máy chủ giữ, in dòng •) — trừ khi ghi_de_bo_ban_do."""
    cfg, ban_giao, da_lam = SS.loi()
    tio, _ = TD.loi()
    _, review = RS.loi()
    dd = cfg.paths(goc, ma)
    hong = []

    def thu(muc, ham):
        try:
            return ham()
        except KhongDayDuoc as e:
            hong.append((muc, str(e)))
            in_ra(f'✗ {muc}: {e}')
            return None

    gia_tri, ds_thon = doc_dia_ban_may(ma, goc)
    kq = thu('địa bàn', lambda: gui('PUT', '/api/v1/nhap/dia-ban', json={**gia_tri, 'thon': ds_thon, 'ghi_de_khai_bao': ghi_de_khai_bao}))
    if kq is None:
        return hong                                   # không có địa bàn trên máy chủ thì các mục sau không có chỗ ghi
    db_id = kq['id']
    giu = kq.get('giu_may_chu')
    if giu:
        cau = (f'khai báo trên máy chủ vừa được {giu["nguoi"] or "một người"} sửa ở đó và khác bản của máy này ({", ".join(giu["khac"])}) — máy '
               'chủ GIỮ bản đang có. Chạy lại với --keo-khai-bao để lấy bản của máy chủ về máy này, hoặc --ghi-de-khai-bao để thay bằng bản '
               'của máy này')
        hong.append(('khai báo địa bàn', cau))
        in_ra(f'✗ khai báo địa bàn {ma}: {cau}')
    else:
        in_ra(f'✓ địa bàn {ma}: {({"them": "đã thêm", "sua": "đã cập nhật"}).get(kq["dia_ban"], "không đổi")}; thôn thêm {len(kq["them"])}, '
              f'sửa {len(kq["sua"])}' + (f', xóa {len(kq["xoa"])}' if kq.get('xoa') else ''))

    try:
        dl = da_lam.read(dd['LOCALITY_PATH'], dd['INPUT_EXCEL'])
    except da_lam.DaLamLoi as e:
        dl = None
        hong.append(('danh sách đã làm', str(e)))
        in_ra(f'✗ danh sách đã làm: {e}')
    if dl is not None:
        kq = thu('danh sách đã làm', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/da-lam',
                                                json={**SS.da_lam_ra_json(dl), 'ghi_de': ghi_de_da_lam}))
        giu = (kq or {}).get('giu_may_chu')
        if giu:
            cau = (f'danh sách trên máy chủ ({giu["ten"]}) vừa được {giu["nguoi"] or "một người"} lưu ở bản web và khác bản của máy này '
                   f'({dl.ten}) — máy chủ GIỮ bản đang có. Muốn máy này dùng bản đó: tải file ở trang Chạy bước Excel của bản web về '
                   'dau_vao/excel/ rồi chọn ở ô Tổng hợp thửa đã xử lý; chạy lại với --ghi-de-da-lam để thay bằng bản của máy này')
            hong.append(('danh sách đã làm', cau))
            in_ra(f'✗ danh sách đã làm: {cau}')
        elif kq:
            in_ra(f'✓ danh sách đã làm ({dl.ten}): {kq["so_dong"]} dòng')

    so_bg = ban_giao.ledger_path(dd)
    if so_bg.is_file():
        kq = thu('sổ bàn giao', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ban-giao', json={'dong': ban_giao.read_entries(so_bg), 'ghi_de': ghi_de}))
        if kq:
            in_ra(f'✓ sổ bàn giao: {kq["so_dong"]} dòng')

    so_td = Path(dd['TRACKING_PATH'])
    if so_td.is_file():
        thieu, theo_tab = [], {}
        for tab in tio.parcel_sheets(so_td):
            theo_tab[tab], _ = tio.load(so_td, missing=thieu, sheet=tab)
        if thieu:
            hong.append(('sổ theo dõi', 'sổ còn cấu trúc cũ — chạy Bước 2 một lần để chuyển rồi đẩy lại'))
            in_ra('✗ sổ theo dõi: sổ còn cấu trúc cũ — chạy Bước 2 một lần để chuyển rồi đẩy lại')
        elif theo_tab:
            kq = thu('sổ theo dõi', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/so-theo-doi', json={'theo_tab': theo_tab, 'ghi_de': ghi_de}))
            if kq:
                in_ra('✓ sổ theo dõi: ' + ', '.join(f'{n} dòng sheet {t}' for t, n in kq['so_dong'].items()))

    day_so_don(gui, db_id, dd, thu, hong, in_ra, ghi_de=ghi_de_so_don)

    phien_b1 = day_ban_do(gui, goc, ma, db_id, thu, hong, in_ra, ghi_de_bo_ban_do) if ban_do else []
    hong += day_tep(gui, db_id, goc, ma, tep_goc(dd, goc, ma, ban_do, phien_b1), in_ra, bo=BO_GOC, nhan='tệp gốc', thieu_im=True)

    for ma_phien in cac_phien:
        dot = cfg.batch_folder(ma_phien, batch_dir=dd['BATCH_DIR'])['BATCH']
        nhan = f'phiên {ma_phien}'
        if not dot.is_dir():
            hong.append((nhan, 'không có thư mục phiên trên máy này'))
            in_ra(f'✗ {nhan}: không có thư mục phiên trên máy này')
            continue
        po = thu(nhan, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/phien-ocr/{ma_phien}',
                                  json={'manifest': HS.doc_json_phien(dot, 'manifest.json'), 'tong_ket': HS.doc_json_phien(dot, 'tong_ket.json')}))
        if po is None:
            continue
        # --- hồ sơ: băm PDF, hỏi máy chủ thiếu tệp nào, tải lên phần thiếu, rồi gửi JSON theo lô
        day_ho_so(gui, po['id'], dot, nhan, thu, bo_qua_tep=bo_qua_tep, in_ra=in_ra)
        # --- bảng rà soát
        for tep_bang in cfg.review_tables(dot):
            try:
                dong = [RS.dong_ra_json(d) for d in review.read_review(tep_bang, full=True)]
            except SystemExit as e:
                hong.append((f'{nhan} — bảng {tep_bang.name}', str(e)))
                in_ra(f'✗ {nhan} — bảng {tep_bang.name}: {e}')
                continue
            kq = thu(f'{nhan} — bảng {tep_bang.name}', lambda: gui('PUT', f'/api/v1/nhap/phien-ocr/{po["id"]}/bang/{cfg.table_key(tep_bang.name)}',
                                                                   json={'dong': dong, 'ghi_de': ghi_de}))
            if kq:
                in_ra(f'✓ {nhan} — bảng {tep_bang.name}: {kq["so_dong"]} dòng')
        # --- báo cáo Bước 5 đã xuất của phiên (trang Tiến độ của bản web đếm như bản trên máy)
        td = cfg.batch_folder(ma_phien, batch_dir=dd['BATCH_DIR'])
        day_bao_cao(gui, db_id, bao_cao_may(td['REPORT'], td['LOG'], ma_phien), f'{nhan} — báo cáo Bước 5', thu, in_ra)

    day_bao_cao(gui, db_id, bao_cao_may(dd['OCR_REPORT_DIR'], Path(dd['OCR_REPORT_DIR']) / 'log'), 'báo cáo gom cả xã', thu, in_ra)
    from core import tien_do                          # ui/ đã trong sys.path (RS.loi ở trên)
    moc = tien_do.read_snapshots(dd)
    if moc:
        kq = thu('mốc chụp trang Tiến độ', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/tien-do-moc',
                                                      json={'moc': {ngay.isoformat(): d for ngay, d in moc}}))
        if kq:
            in_ra(f'✓ mốc chụp trang Tiến độ: {len(moc)} ngày trên máy này — thêm {kq["them"]}, máy chủ đã có {kq["giu"]}')
    return hong


def cac_phien_co_bang(goc, ma):
    cfg, _, _ = SS.loi()
    dot = Path(cfg.paths(goc, ma)['BATCH_DIR'])
    return sorted(d.name for d in dot.iterdir() if d.is_dir() and cfg.review_tables(d)) if dot.is_dir() else []


def chay_rust(argv):
    """BANIN_LENH_RUST có day-len và có nhị phân (scripts/lenh_rust.py): chạy `banin day-len <argv>` → mã thoát; None khi tắt hay lệnh
    Rust nhường (lenh_rust.CODE_YIELD — chưa in / gửi gì, hoặc dừng giữa lượt khi kéo quy chủ về: đẩy lại không tạo trùng) → bản Python
    chạy cả lượt; nhị phân không chạy được (OSError, như thong_bao_kq._export_rust) → một dòng cảnh báo, bản Python chạy."""
    import logging
    import subprocess
    RS.loi()                                          # scripts/ vào sys.path
    import lenh_rust
    tep = lenh_rust.second_part('day-len')
    if not tep:
        return None
    try:
        ma = subprocess.run([tep, 'day-len', *argv]).returncode
    except OSError as e:
        logging.getLogger('lenh_rust').warning('không chạy được %s (%s) — chạy bản Python', tep, type(e).__name__)
        return None
    return None if ma == lenh_rust.CODE_YIELD else ma


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    ma = chay_rust(argv)
    if ma is not None:
        return ma
    p = argparse.ArgumentParser(prog='python -m trung_tam.day_len', description='Đẩy dữ liệu của một địa bàn từ máy này lên máy chủ trung tâm')
    p.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    p.add_argument('--may-chu', help='địa chỉ máy chủ trung tâm, vd https://may-chu.example hoặc http://127.0.0.1:8600 '
                                     '(bắt buộc trừ --kiem-nham-so-thua dry-run chỉ đọc máy này)')
    p.add_argument('--phien', nargs='+', default=[],
                   help='mã các phiên Bước 4 cần đẩy (tên thư mục trong dot/) — kèm báo cáo Bước 5 đã xuất của phiên; báo cáo gom cả xã và '
                        'mốc chụp trang Tiến độ đẩy ở mọi lượt')
    p.add_argument('--moi-phien', action='store_true', help='đẩy mọi phiên có bảng rà soát')
    p.add_argument('--ghi-de', action='store_true', help='sổ / bảng đã có trên máy chủ: thay bằng bản của máy này')
    p.add_argument('--bo-qua-tep', action='store_true', help='không tải PDF hồ sơ (chỉ JSON)')
    p.add_argument('--ho-so-quet', nargs='+', default=[], metavar='ĐƠN VỊ',
                   help='đẩy thư mục hồ sơ quét chờ OCR của các đơn vị này (dau_vao/ho_so_quet/<đơn vị>/) — máy thợ OCR từ đó')
    p.add_argument('--moi-ho-so-quet', action='store_true', help='đẩy hồ sơ quét của mọi đơn vị có thư mục trong dau_vao/ho_so_quet/')
    p.add_argument('--don-ddk', nargs='+', default=[], metavar='THÔN',
                   help='đẩy thư mục đơn ĐKĐĐ đã ký chờ OCR của các thôn này (dau_vao/bieu_mau_da_ky/<thôn>/)')
    p.add_argument('--tep', nargs='+', default=[], metavar='ĐƯỜNG DẪN',
                   help='đẩy file / thư mục của địa bàn vào cây tệp trên máy chủ (đường dẫn trong thư mục địa bàn, vd "dau_vao/excel/TDP X.xlsx") '
                        '— đầu vào của Bước 1 chạy trên máy chủ (bản web)')
    p.add_argument('--go-file-khac', action='store_true',
                   help='hồ sơ quét: file có trên máy chủ mà máy này không có thì gỡ khỏi máy chủ (đẩy lại cả thư mục)')
    p.add_argument('--bo-qua-ban-do', action='store_true', help='không đẩy bản đồ (bộ, tờ, Bước 1 để ghép)')
    kb = p.add_mutually_exclusive_group()
    kb.add_argument('--keo-khai-bao', action='store_true',
                    help='trước khi đẩy: lấy khai báo địa bàn đang có trên máy chủ (tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ, thôn, tờ, thôn cũ) '
                         'về dia_ban.json / thon.json của máy này')
    kb.add_argument('--ghi-de-khai-bao', action='store_true',
                    help='khai báo địa bàn đã sửa trên máy chủ: thay bằng bản của máy này (thôn chỉ có trên máy chủ bị xóa)')
    p.add_argument('--ghi-de-da-lam', action='store_true',
                   help='danh sách đã làm đã lưu trên máy chủ (ô Tổng hợp thửa đã xử lý của bản web): thay bằng bản của máy này')
    p.add_argument('--ghi-de-so-don', action='store_true',
                   help='đơn của sổ đơn (trang Nhập đơn) sửa cả ở máy này lẫn trên bản web từ lần đẩy trước: thay bằng bản của máy này')
    p.add_argument('--ghi-de-bo-ban-do', action='store_true',
                   help='bộ bản đồ thêm / sửa / bỏ / đặt chính trên trang Quản trị của bản web: thay bằng danh sách bộ của máy này '
                        '(bộ chỉ có trên máy chủ bị xóa)')
    p.add_argument('--ghi-de-bao-cao-ngay', action='store_true',
                   help='file Báo cáo ngày đã sửa ở bản web (đẩy bằng --tep bao_cao_ngay): thay bằng bản của máy này')
    p.add_argument('--keo-ra-soat', action='store_true',
                   help='CHỈ KÉO VỀ, không đẩy gì: bảng rà soát đang có trên máy chủ (sửa ở bản web) của các phiên --phien / --moi-phien → '
                        'file bảng của máy này (bản cũ chép sang dot/<phiên>/sao_luu/truoc_keo_may_chu_<ngày giờ>/)')
    p.add_argument('--kiem-nham-so-thua', action='store_true',
                   help='DRY-RUN hậu kiểm nhầm số thửa (#1115): chỉ đọc tờ bản đồ + Bước 1 của máy này, in checklist tờ phải đọc lại '
                        '.dgn; không cần --may-chu / phiên, không đẩy, không sửa CSDL; còn mẫu/tờ lỗi → mã thoát 1')
    p.add_argument('--xuat-csv', metavar='FILE',
                   help='chỉ cùng --kiem-nham-so-thua: ghi thêm checklist đọc lại .dgn ra file CSV này (ghi đè, utf-8-sig mở Excel '
                        'Windows; cột tờ/thửa/cảnh báo/hành động đọc lại + hai cột điền tay) — mã thoát vẫn theo dry-run')
    p.add_argument('--so-sanh-csv', metavar='FILE',
                   help='chỉ cùng --kiem-nham-so-thua: đối chiếu checklist lượt này với checklist CSV lượt dry-run trước '
                        '(--xuat-csv lần trước) — in đã hết / còn / mới phát sinh theo trọng số Số mẫu gộp, hậu kiểm sau đọc lại .dgn')
    p.add_argument('--luu-tru', action='store_true',
                   help=f'sau các mục trên: mọi file trong thư mục địa bàn mà máy chủ chưa có → cây tệp {LUU_TRU}<đường dẫn> (băm cả thư mục)')
    p.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    a = p.parse_args(argv)
    if a.xuat_csv and not a.kiem_nham_so_thua:
        p.error('--xuat-csv chỉ dùng cùng --kiem-nham-so-thua (checklist CSV đọc lại .dgn #1115) — không đẩy gì')
    if a.so_sanh_csv and not a.kiem_nham_so_thua:
        p.error('--so-sanh-csv chỉ dùng cùng --kiem-nham-so-thua (so sánh checklist đọc lại .dgn #1115) — không đẩy gì')
    if a.kiem_nham_so_thua:
        return kiem_nham_so_thua(Path(a.goc), a.ma, xuat_csv=a.xuat_csv, so_sanh_csv=a.so_sanh_csv)
    if not a.may_chu:
        p.error('--may-chu bắt buộc (trừ --kiem-nham-so-thua dry-run chỉ đọc máy này)')
    may_chu = a.may_chu.rstrip('/')
    chuoi = os.environ.get(BIEN_PHIEN) or phien_cua_app(may_chu)
    if not chuoi:
        raise SystemExit(f'Chưa có phiên đăng nhập cho {may_chu} — mở app Bá Nin, nhập đúng địa chỉ máy chủ này và đăng nhập bằng Gmail '
                         f'quản trị; hoặc đặt biến môi trường {BIEN_PHIEN}.')
    goc = Path(a.goc)
    cac_phien = list(dict.fromkeys(a.phien + (cac_phien_co_bang(goc, a.ma) if a.moi_phien else [])))
    gui = tao_gui(may_chu, chuoi)
    if a.keo_ra_soat:
        if not cac_phien:
            raise SystemExit('--keo-ra-soat cần --phien <mã phiên> … hoặc --moi-phien.')
        try:
            hong = keo_ra_soat(gui, goc, a.ma, cac_phien)
        except KhongDayDuoc as e:
            print(f'✗ bảng rà soát {a.ma}: không lấy được từ máy chủ: {e}')
            return 1
        print(f'\nXong: {len(hong)} mục không kéo được.' if hong else '\nXong: đã kéo hết.')
        return 1 if hong else 0
    if a.keo_khai_bao:
        try:
            keo_khai_bao(gui, goc, a.ma)
        except (KhongDayDuoc, ValueError, OSError) as e:
            print(f'✗ khai báo địa bàn {a.ma}: không lấy được bản của máy chủ về máy này: {e}')
            return 1
    hong = day(gui, goc, a.ma, cac_phien, ghi_de=a.ghi_de, bo_qua_tep=a.bo_qua_tep, ban_do=not a.bo_qua_ban_do, ghi_de_khai_bao=a.ghi_de_khai_bao,
               ghi_de_da_lam=a.ghi_de_da_lam, ghi_de_so_don=a.ghi_de_so_don, ghi_de_bo_ban_do=a.ghi_de_bo_ban_do)
    don_vi = list(dict.fromkeys(a.ho_so_quet + (cac_don_vi_co_nguon(goc, a.ma) if a.moi_ho_so_quet else [])))
    if (don_vi or a.don_ddk or a.tep or a.luu_tru) and not any(m == 'địa bàn' for m, _ in hong):
        db_id = gui('GET', '/api/v1/dia-ban')
        db_id = next((d['id'] for d in db_id if d['ma'] == a.ma), None)
        if don_vi:
            hong += day_ho_so_quet(gui, db_id, goc, a.ma, don_vi, 'gcn', a.go_file_khac)
        if a.don_ddk:
            hong += day_ho_so_quet(gui, db_id, goc, a.ma, a.don_ddk, 'ddk', a.go_file_khac)
        if a.tep:
            hong += day_tep(gui, db_id, goc, a.ma, a.tep, ghi_de_bao_cao_ngay=a.ghi_de_bao_cao_ngay)
        if a.luu_tru:
            hong += day_luu_tru(gui, db_id, goc, a.ma)
    print(f'\nXong: {len(hong)} mục không đẩy được.' if hong else '\nXong: đã đẩy hết.')
    return 1 if hong else 0


if __name__ == '__main__':
    sys.exit(main())
