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
rà soát, các báo cáo Bước 5 ĐÃ XUẤT của phiên (bao_cao/*.xlsx + file kiểm) → báo cáo gom đã xuất (bao_cao_ocr/*.xlsx; nhãn in theo cấp địa bàn: cả xã / cả phường / cả đặc khu, #1677) → mốc chụp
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
                   sổ + báo cáo gom + mốc chụp trang Tiến độ)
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
from trung_tam.kho_tep import hash_file
from trung_tam.quan_tri import PROJECT_ROOT, read_machine_locality

DOSSIER_BATCH = 50                 # số hồ sơ mỗi lần gửi
FORM_BATCH = 100                  # số đơn của sổ đơn mỗi lần gửi
HASH_BATCH = 1000                 # số sha256 mỗi lần hỏi "tệp nào còn thiếu"
TREE_BATCH = 2000                 # số mục cây tệp mỗi lần ghi
STORAGE = '_luu_tru_may/'     # tiền tố cây tệp của lượt --luu-tru
ORIGINAL_SET = ('sao_luu', 'raw')   # thư mục con không đẩy ở phần tệp gốc (bản sao lưu, tờ thô của lần đọc .dgn) — --luu-tru mới đẩy
SHEET_BYTE_BATCH = 16 * 1024 * 1024  # tờ bản đồ: gửi theo lô tới khoảng ngần này byte nén (và tối đa BDT.NHIEU_TO_TOI_DA tờ)
RESPONSE_BODY_CAP = 16 * 1024 * 1024  # #1029: trần thân trả lời JSON đọc vào RAM, như TRAN_THAN bản Rust (day_len/gui.rs) — máy chủ chỉ trả JSON trạng thái vài KB
SESSION_BOUNDARY = 'TRUNG_TAM_PHIEN'


class CannotPush(Exception):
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


def read_cred(target):
    """Chuỗi bí mật mục `dich` (loại Generic, thân UTF-16LE như keyring) trong Windows Credential Manager → None khi không có / không phải
    Windows."""
    if sys.platform != 'win32':
        return None
    import ctypes
    CREDENTIAL, adv = _credential()
    p = ctypes.POINTER(CREDENTIAL)()
    if not adv.CredReadW(target, 1, 0, ctypes.byref(p)):
        return None
    try:
        return ctypes.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize).decode('utf-16-le')
    finally:
        adv.CredFree(p)


def write_cred(target, value, user='BaNin'):
    """Lưu chuỗi bí mật vào Windows Credential Manager (mục Generic `dich`, giữ qua lần đăng nhập Windows) → True khi được."""
    if sys.platform != 'win32':
        return False
    import ctypes
    CREDENTIAL, adv = _credential()
    than = value.encode('utf-16-le')
    buf = (ctypes.c_byte * len(than)).from_buffer_copy(than)
    c = CREDENTIAL(Flags=0, Type=1, TargetName=target, CredentialBlobSize=len(than), CredentialBlob=ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)),
                   Persist=2, UserName=user)
    return bool(adv.CredWriteW(ctypes.byref(c), 0))


def app_session(server):
    """Chuỗi phiên app Bá Nin đã lưu cho máy chủ này trong Windows Credential Manager (vo_app: keyring, đích "phien <máy chủ>.BaNin",
    thân UTF-16LE) — None khi không có / không phải Windows."""
    return read_cred(f'phien {server}.BaNin')


def create_send(server, session_string):
    """→ gui(method, đường, json=None, content=None) → dict phản hồi; lỗi → KhongDayDuoc(câu)."""
    import httpx
    kh = httpx.Client(base_url=server, headers={'Authorization': f'Bearer {session_string}'}, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))

    def gui(method, path, json=None, content=None):
        try:
            # stream (#1029): thân trả lời đọc theo khúc có trần ở reply, không nạp trọn thân phình vào RAM như kh.request
            with kh.stream(method, path, json=json, content=content) as r:
                return reply(r.status_code, r)
        except httpx.HTTPError as e:
            raise CannotPush(f'không tới được máy chủ ({type(e).__name__})') from None
    return gui


class ResponseBodyTooLarge(Exception):
    """Thân trả lời vượt RESPONSE_BODY_CAP (#1029) — dừng đọc ngay, không nạp trọn thân phình vào RAM."""


def read_capped_body(response):
    """Đọc thân trả lời theo khúc, tối đa RESPONSE_BODY_CAP byte thực (#1029): đếm byte nhận được (đã giải nén), không xét
    Content-Length — khai nhỏ / chunked không khai vẫn bị chặn; vượt trần → ResponseBodyTooLarge, phần còn lại không đọc."""
    chunks, total = [], 0
    for chunk in response.iter_bytes(1024 * 1024):
        total += len(chunk)
        if total > RESPONSE_BODY_CAP:
            raise ResponseBodyTooLarge(f'máy chủ trả thân vượt trần {RESPONSE_BODY_CAP // 1024 // 1024} MiB (#1029)')
        chunks.append(chunk)
    return b''.join(chunks)


def reply(ma, r):
    try:
        body = read_capped_body(r)
    except ResponseBodyTooLarge as e:
        raise CannotPush(str(e)) from None
    try:
        than = json.loads(body)
    except ValueError:
        than = {}
    if ma >= 400:
        raise CannotPush((than.get('loi') if isinstance(than, dict) else None) or f'máy chủ trả mã {ma}')
    return than


# ------------------------------------------------------------------------------------------------------------ tệp
def download_missing_file(gui, hash_of, receive, thu):
    """Hỏi máy chủ tệp nào trong bam_cua {sha256: đường dẫn} còn thiếu rồi tải lên phần thiếu → (số tệp đã tải, số byte, có lỗi).
    thu(mục, hàm) chạy hàm, lỗi thì ghi mục hỏng và trả None."""
    already_load = byte_load = 0
    all_hash = list(hash_of)
    for first in range(0, len(all_hash), HASH_BATCH):
        missing = thu(f'{receive} — tệp', lambda: gui('POST', '/api/v1/nhap/tep/thieu', json={'sha256': all_hash[first:first + HASH_BATCH]}))
        if missing is None:
            return already_load, byte_load, True
        for sha256 in missing['thieu']:
            f = hash_of[sha256]
            if thu(f'{receive} — tệp {Path(f).name}', lambda: gui('PUT', f'/api/v1/nhap/tep/{sha256}', content=Path(f).read_bytes())) is None:
                return already_load, byte_load, True
            already_load += 1
            byte_load += Path(f).stat().st_size
    return already_load, byte_load, False


def push_dossier(gui, ocr_session_id, batch, receive, thu, remove_through_file=False, only_code=None, in_ra=print):
    """Hồ sơ của thư mục phiên `dot` (JSON + PDF trong ho_so/<Mã>/) → máy chủ: băm PDF, tải phần máy chủ thiếu, gửi JSON theo lô.
    chi_ma: chỉ các mã này (máy thợ chỉ đẩy hồ sơ Bước 4 vừa ghi). → {'them', 'sua', 'khong_doi', 'tai', 'byte'}, hoặc None khi lỗi."""
    _, review = RS.error()
    _, images = HS._image_core()
    items, error_read = HS.read_dossier_folder(batch)
    for message in error_read:
        in_ra(f'  bỏ qua — {message}')
    batch, hash_of, total = [], {}, {'them': 0, 'sua': 0, 'khong_doi': 0}
    for code_dossier, result, all_pdf in items:
        if only_code is not None and code_dossier not in only_code:
            continue
        file = []
        for f in ([] if remove_through_file else all_pdf):
            sha256, _ = hash_file(f)
            hash_of[sha256] = f
            file.append({'ten': f.name, 'sha256': sha256, 'so_trang': images.page_count(f)})
        batch.append({'ma': code_dossier, 'ket_qua': review.deep_clean(result), 'tep': file})
    already_load, byte_load, error_file = download_missing_file(gui, hash_of, receive, thu)
    if error_file:
        return None
    for first in range(0, len(batch), DOSSIER_BATCH):
        result = thu(f'{receive} — hồ sơ', lambda: gui('PUT', f'/api/v1/nhap/phien-ocr/{ocr_session_id}/ho-so', json={'ho_so': batch[first:first + DOSSIER_BATCH]}))
        if result is None:
            return None
        for k in total:
            total[k] += result[k]
    in_ra(f'✓ {receive}: hồ sơ thêm {total["them"]}, cập nhật {total["sua"]}, không đổi {total["khong_doi"]}; tải {already_load} tệp '
          f'({byte_load / 1e6:.1f} MB)' + (' — không tải PDF (--bo-qua-tep)' if remove_through_file else ''))
    return {**total, 'tai': already_load, 'byte': byte_load}


def check_to_send(check):
    """File kiểm (<tên báo cáo>_kiem.json) của một báo cáo trên máy này → bản gửi máy chủ: đường dẫn của máy chỉ giữ tên file (bảng rà
    soát của báo cáo gom: <phiên>/<tên bảng>) như bo_chay.luu_bao_cao làm với vùng tạm; bỏ thư mục hồ sơ xuất kèm (nằm ở máy này)."""
    def ten(v):
        return PureWindowsPath(str(v)).name                # đọc được cả \ lẫn /
    k = dict(check)
    for key in ('bao_cao', 'mau', 'ra_soat'):
        if isinstance(k.get(key), str):
            k[key] = ten(k[key])
        elif isinstance(k.get(key), list):
            k[key] = [f'{PureWindowsPath(str(x)).parent.name}/{ten(x)}' for x in k[key]]
    if isinstance(k.get('kiem_cong_thuc'), dict):
        k['kiem_cong_thuc'] = {a: ten(b) if a in ('engine', 'ban_tinh_lai') and isinstance(b, str) else b for a, b in k['kiem_cong_thuc'].items()}
    if isinstance(k.get('xuat_ho_so'), dict):
        k['xuat_ho_so'] = {a: b for a, b in k['xuat_ho_so'].items() if a != 'thu_muc'}
    return k


def report_machine(folder, log, session_code=''):
    """Báo cáo Bước 5 đã xuất trong một thư mục của máy này (dot/<phiên>/bao_cao/, hoặc bao_cao_ocr/ của địa bàn khi ma_phien trống) —
    đọc bằng chính hàm của trang Tiến độ trên máy (core/tien_do._reports: bỏ file tạm / _recalc_check; giờ xuất = 'thoi_gian' của file
    kiểm > giờ trong tên file > giờ sửa file) → [(file, mục gửi máy chủ {'phien', 'ten', 'sha256', 'luc', 'kiem', 'cac_phien'})].
    cac_phien (báo cáo gom): mã các phiên đã gom, khóa 'phien' của file kiểm."""
    _, review = RS.error()
    from core import tien_do
    out = []
    for b in tien_do._reports(folder, log):
        f = b['file']
        if b['luc'] is None:                               # file vừa bị xóa / không đọc được giờ
            continue
        check = review.deep_clean(check_to_send(tien_do._json(Path(log) / f'{f.stem}_kiem.json')))
        all = check.get('phien') if not session_code and isinstance(check.get('phien'), list) else []
        out.append((f, {'phien': session_code, 'ten': f.name, 'sha256': hash_file(f)[0], 'luc': b['luc'].isoformat(timespec='seconds'),
                        'kiem': check, 'cac_phien': [str(p) for p in all]}))
    return out


def combined_report_label(cfg, ma, locality_path):
    """Nhãn mục báo cáo gom trong dòng in / danh sách không đẩy được, theo cấp của địa bàn đang đẩy (#1677): 'báo cáo gom cả xã' /
    'báo cáo gom cả phường' / 'báo cáo gom cả đặc khu' — xã và chưa biết cấp giữ câu cũ. Cấp đọc từ dia_ban.json của đúng cây
    đang đẩy (locality_path, --goc) rồi bảng có sẵn trong chương trình (config.commune_level_name); bản Rust:
    day_len::doc_truoc qua loi::thon::chu_ca_xa."""
    return f'báo cáo gom {cfg.whole_commune_owner(cfg.commune_level_name(ma, locality_path))}'


def push_report(gui, db_id, item, receive, thu, in_ra=print):
    """Báo cáo đã xuất trên máy này (muc = bao_cao_may(…)) → kho tệp + bảng bao_cao của máy chủ (PUT /api/v1/nhap/dia-ban/{id}/bao-cao).
    Không có báo cáo nào thì không gọi gì."""
    if not item or download_missing_file(gui, {m['sha256']: f for f, m in item}, receive, thu)[2]:
        return
    result = thu(receive, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/bao-cao', json={'bao_cao': [m for _, m in item]}))
    if result:
        in_ra(f'✓ {receive}: {len(item)} báo cáo đã xuất trên máy này — thêm {result["them"]}, cập nhật {result["sua"]}, không đổi {result["khong_doi"]}')
        for d in result.get('giu_may_chu') or []:
            in_ra(f'• {receive}: {d} trùng tên một báo cáo xuất trên máy chủ — giữ bản của máy chủ')


def list_source(folder):
    """Mọi file trong thư mục nguồn của một đơn vị (bỏ file / thư mục ẩn tên bắt đầu bằng dấu chấm) → {đường dẫn tương đối 'a/b.pdf':
    đường dẫn trên máy}."""
    folder = Path(folder)
    if not folder.is_dir():
        return {}
    return {f.relative_to(folder).as_posix(): f for f in sorted(folder.rglob('*'))
            if f.is_file() and not any(x.startswith('.') for x in f.relative_to(folder).parts)}


def push_scanned_dossier(gui, db_id, root, ma, units, kind='gcn', remove_other=False, in_ra=print):
    """Đẩy thư mục hồ sơ quét chờ OCR của các đơn vị (dau_vao/ho_so_quet/<đơn vị>/, đơn ĐKĐĐ: dau_vao/bieu_mau_da_ky/<thôn>/) lên máy
    chủ → [(mục, câu lỗi)]."""
    cfg, _, _ = SS.error()
    dd = cfg.paths(root, ma)
    root_source = Path(dd['INPUT_SIGNED_FORMS' if kind == 'ddk' else 'INPUT_DOSSIER'])
    broken = []

    def thu(item, function):
        try:
            return function()
        except CannotPush as e:
            broken.append((item, str(e)))
            in_ra(f'✗ {item}: {e}')
            return None
    for unit in units:
        receive = f'hồ sơ quét {unit}' + (' (đơn ĐKĐĐ)' if kind == 'ddk' else '')
        file = list_source(root_source / unit)
        if not file:
            broken.append((receive, 'không có file nào trên máy này'))
            in_ra(f'✗ {receive}: không có file nào trên máy này')
            continue
        hash = {d: hash_file(f)[0] for d, f in file.items()}
        already_load, byte_load, error_file = download_missing_file(gui, {hash[d]: f for d, f in file.items()}, receive, thu)
        if error_file:
            continue
        result = thu(receive, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ho-so-quet', json={
            'loai': kind, 'don_vi': unit, 'tep': [{'duong': d, 'sha256': s} for d, s in hash.items()], 'bo_khac': remove_other}))
        if result:
            in_ra(f'✓ {receive}: {len(file)} file — thêm {result["them"]}, thay {result["thay"]}, giữ {result["giu"]}, gỡ {result["bo"]}; tải {already_load} tệp '
                  f'({byte_load / 1e6:.1f} MB)')
    return broken


def push_file(gui, db_id, root, ma, all_path, in_ra=print, overwrite_report_day=False, bo=(), receive='tệp địa bàn', missing_im=False):
    """Đẩy file của địa bàn vào cây tệp trên máy chủ (đầu vào các bước chạy ở máy thợ — vd dau_vao/excel/<file TDP>.xlsx). cac_duong:
    đường dẫn trong thư mục địa bàn (file, hoặc thư mục: mọi file bên trong, trừ file nằm trong thư mục con tên thuộc `bo`) → [(mục, câu
    lỗi)]. File bao_cao_ngay/ vừa được sửa ở tab Báo cáo ngày của bản web và khác bản của máy này → máy chủ giữ bản của nó (mục 'Báo cáo
    ngày' không đẩy được) trừ khi ghi_de_bao_cao_ngay. thieu_im: đường dẫn không có trên máy thì bỏ qua, không báo (phần tệp gốc)."""
    cfg, _, _ = SS.error()
    folder = Path(cfg.paths(root, ma)['LOCALITY_PATH']).parent
    broken = []

    def thu(item, function):
        try:
            return function()
        except CannotPush as e:
            broken.append((item, str(e)))
            in_ra(f'✗ {item}: {e}')
            return None
    file = {}
    for d in all_path:
        p = folder / d
        if p.is_dir():
            file.update({f'{Path(d).as_posix().rstrip("/")}/{r}': f for r, f in list_source(p).items()
                        if not set(r.split('/')[:-1]) & set(bo)})
        elif p.is_file():
            file[Path(d).as_posix()] = p
        elif not missing_im:
            broken.append((d, 'không có trên máy này'))
            in_ra(f'✗ {d}: không có trên máy này')
    if not file:
        return broken
    hash = {d: hash_file(f)[0] for d, f in file.items()}
    already_load, byte_load, error_file = download_missing_file(gui, {hash[d]: f for d, f in file.items()}, receive, thu)
    if not error_file:
        result = write_tree(gui, db_id, hash, thu, receive, overwrite_report_day)
        if result:
            keep = result.get('giu_may_chu')
            number = len(file) - (len([d for d in file if d.startswith('bao_cao_ngay/')]) if keep else 0)
            in_ra(f'✓ {receive}: {number} file — thêm {result["them"]}, thay {result["thay"]}, giữ {result["giu"]}; tải {already_load} tệp ({byte_load / 1e6:.1f} MB)')
            if keep:
                message = (f'file Báo cáo ngày trên máy chủ vừa được {keep["nguoi"] or "một người"} sửa ở bản web và khác bản của máy này '
                       f'({", ".join(keep["tep"])}) — máy chủ GIỮ bản đang có. Cần bản đó trên máy này thì tải ở tab Báo cáo ngày của bản web '
                       '(nút Tải file báo cáo); chạy lại với --ghi-de-bao-cao-ngay để thay bằng bản của máy này')
                broken.append(('Báo cáo ngày', message))
                in_ra(f'✗ Báo cáo ngày: {message}')
    return broken


def write_tree(gui, db_id, hash, thu, receive, overwrite_report_day=False):
    """Ghi {đường dẫn cây tệp: sha256} vào cây tệp của địa bàn theo lô LO_CAY → kết quả cộng dồn {them, thay, giu, giu_may_chu?} hoặc None
    khi một lô lỗi (thu đã ghi mục hỏng)."""
    items, total = list(hash.items()), {'them': 0, 'thay': 0, 'giu': 0}
    for first in range(0, len(items), TREE_BATCH):
        result = thu(receive, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/tep', json={
            'tep': [{'duong': d, 'sha256': s} for d, s in items[first:first + TREE_BATCH]], 'ghi_de_bao_cao_ngay': overwrite_report_day}))
        if result is None:
            return None
        for k in ('them', 'thay', 'giu'):
            total[k] += result.get(k, 0)
        if result.get('giu_may_chu'):
            total['giu_may_chu'] = result['giu_may_chu']
    return total


def original_file(dd, root, ma, map=True, session_b1=()):
    """Đường dẫn (trong thư mục địa bàn) của phần tệp gốc mỗi lượt đẩy: Excel đầu vào; khi đẩy bản đồ thêm .dgn gốc, thư mục bản đồ, danh
    sách phân loại của các phiên Bước 1 `phien_b1`."""
    cfg, _, _ = SS.error()
    folder = Path(cfg.paths(root, ma)['LOCALITY_PATH']).parent

    def tuong_doi(k):
        return Path(dd[k]).relative_to(folder).as_posix()
    out = [tuong_doi('INPUT_EXCEL')]
    if map:
        out += [tuong_doi('INPUT_MAP'), tuong_doi('MAP_DIR')]
        out += [Path(cfg.batch_folder(p, batch_dir=dd['BATCH_DIR'])['CLASSIFICATION']).relative_to(folder).as_posix() for p in dict.fromkeys(session_b1)]
    return out


def push_storage(gui, db_id, root, ma, in_ra=print):
    """--luu-tru: mọi file trong thư mục địa bàn của máy này mà máy chủ CHƯA có (theo sha256) → tải lên + cây tệp _luu_tru_may/<đường
    dẫn> → [(mục, câu lỗi)]. File máy chủ đã có (ở bất kỳ đâu) không ghi thêm."""
    from concurrent.futures import ThreadPoolExecutor
    cfg, _, _ = SS.error()
    folder = Path(cfg.paths(root, ma)['LOCALITY_PATH']).parent
    broken, receive = [], 'lưu trữ'

    def thu(item, function):
        try:
            return function()
        except CannotPush as e:
            broken.append((item, str(e)))
            in_ra(f'✗ {item}: {e}')
            return None
    file = list_source(folder)
    in_ra(f'  lưu trữ: băm {len(file)} file của {folder} …')
    with ThreadPoolExecutor(8) as ex:
        hash = dict(zip(file, ex.map(lambda f: hash_file(f)[0], file.values())))
    list_hash = sorted(set(hash.values()))
    missing = set()
    for first in range(0, len(list_hash), HASH_BATCH):
        result = thu(receive, lambda: gui('POST', '/api/v1/nhap/tep/thieu', json={'sha256': list_hash[first:first + HASH_BATCH]}))
        if result is None:
            return broken
        missing.update(result['thieu'])
    can = {d: s for d, s in hash.items() if s in missing}
    if not can:
        in_ra(f'✓ lưu trữ: {len(file)} file — máy chủ đã có đủ')
        return broken
    already_load, byte_load, error_file = download_missing_file(gui, {s: file[d] for d, s in can.items()}, receive, thu)
    if not error_file:
        result = write_tree(gui, db_id, {STORAGE + d: s for d, s in can.items()}, thu, receive)
        if result:
            in_ra(f'✓ lưu trữ: {len(can)} / {len(file)} file máy chủ chưa có → {STORAGE} — tải {already_load} tệp ({byte_load / 1e6:.1f} MB)')
    return broken


def clean_machine(dd):
    """Sổ đơn của trang Nhập đơn trên máy này (data/<địa bàn>/nhap_don/<ngày>/<id>/don.json — core/so_don), MỌI đơn kể cả đã xóa →
    [(mục gửi PUT /api/v1/nhap/dia-ban/{id}/don, {sha256: file})]: ngày lưu = thư mục ngày; form như bản web lưu ({than: {mau, du_lieu},
    o_nhap: ô nhập trình duyệt, ngay_don: ngày in trên đơn}); trạng thái: đã xóa → huy, đã ghi vào phiên ddk_<thôn> (khóa 'phien' — lưu
    trên máy ghi thẳng kết quả vào phiên, không OCR lại) → da_chuyen, còn lại da_luu; tệp: "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" trong
    dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (như In cả ngày trên máy) + chu_ky.png / truoc.jpg / sau.jpg của bản ghi; đơn đã xóa không gửi tệp.
    don.json hỏng bỏ qua."""
    cfg = SS.error()[0]                                 # nạp scripts/ + ui/ vào sys.path
    from core import ky_bu as late_signature
    from core import so_don as SD
    from ocr import ingest
    root = Path(dd['FORM_ENTRY_DIR'])
    number = SD.SavedFormStore(root)
    out = []
    for day in sorted(number.days()):
        for t in sorted(p for p in (root / day).iterdir() if p.is_dir() and SD._ID.fullmatch(p.name)):
            try:
                r = json.loads((t / SD.RECORD_FILE).read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not isinstance(r, dict) or r.get('trang_thai') not in (SD.SAVED, SD.DELETED):
                continue
            ma, hamlet = str(r.get('ma') or ''), str(r.get('thon') or '')
            delete = r['trang_thai'] == SD.DELETED
            hash, file = {}, {}
            if not delete:
                try:
                    tm = cfg.dkdd_source_folder(hamlet, dd['INPUT_SIGNED_FORMS']) / ingest.dossier_folder_name(cfg.nfc(ma))
                except ValueError:
                    tm = None
                name = ingest.dossier_folder_name(cfg.nfc(ma)) if tm else ''
                all = {'don': tm / f'{name} - GCN.pdf', 'cccd': tm / f'{name} - GT.pdf'} if tm else {}
                all.update({kind: t / f for kind, f in SD.IMAGE_FILES.items() if kind in (r.get('anh') or [])})
                for kind, f in all.items():
                    if f.is_file():
                        file[kind] = hash_file(f)[0]
                        hash[file[kind]] = f
            sign_make_up = [s.get('luc') for s in r.get('su_kien') or [] if s.get('loai') == 'ky_bu' and s.get('luc')]
            form = {'than': {'mau': r.get('mau') or '', 'du_lieu': r.get('du_lieu') or {}}, 'ngay_don': late_signature.form_date(r).isoformat()}
            if isinstance(r.get('form'), dict):
                form['o_nhap'] = r['form']
            # đơn nhập từ máy khác (khóa nguon_nhap — "đơn dựng ở máy khác", 12/11/2026): giờ lưu là giờ đặt sẵn, không phải giờ thật
            out.append(({'id': r['id'], 'rev': int(r.get('rev') or 0), 'ngay_luu': day, 'tao_luc': str(r.get('tao_luc') or f'{day}T00:00:00'),
                         'gio_ro': bool(r.get('tao_luc')) and not r.get('nguon_nhap'),
                         'ma': ma, 'thon': hamlet, 'ho_ten': str(r.get('ho_ten') or ''), 'mau': str(r.get('mau') or ''),
                         'so_thua': len(r.get('thua') or []),
                         'trang_thai': 'huy' if delete else 'da_chuyen' if r.get('phien') else 'da_luu', 'form': form,
                         'ky_bu_luc': sign_make_up[-1] if sign_make_up else None, 'phien': str(r.get('phien') or ''), 'tep': file}, hash))
    return out


def push_form_ledger(gui, db_id, dd, thu, broken, in_ra=print, overwrite=False):
    """Sổ đơn của trang Nhập đơn trên máy này (don_may) → bảng don_dkdd của máy chủ (PUT /api/v1/nhap/dia-ban/{id}/don): cột Theo ngày
    của trang Nhập đơn trên bản web có đủ các ngày, mở được đơn, In cả ngày như trên máy (18/11/2026). Tải trước tệp máy chủ chưa có, gửi
    theo lô. Đơn sửa cả trên máy lẫn trên bản web từ lần đẩy trước, mã trùng một đơn khác trên máy chủ, mã / thôn sai → mục không đẩy được
    (✗); ghi_de (--ghi-de-so-don) thay đơn sửa cả hai phía bằng bản của máy này. Sổ trống → không gọi gì."""
    items = clean_machine(dd)
    if not items:
        return
    receive = 'sổ đơn (trang Nhập đơn)'
    already_load, byte_load, error_file = download_missing_file(gui, {s: f for _, b in items for s, f in b.items()}, receive, thu)
    if error_file:
        return
    total = {'them': 0, 'sua': 0, 'huy': 0, 'khong_doi': 0, 'bo_qua': 0}
    message = []
    for first in range(0, len(items), FORM_BATCH):
        result = thu(receive, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/don', json={'don': [m for m, _ in items[first:first + FORM_BATCH]], 'ghi_de': overwrite}))
        if result is None:
            return
        for k in total:
            total[k] += result[k]
        for g in result['giu_may_chu']:
            if g['ly_do'] == 'da_chuyen_web':
                message.append(f'đơn {g["ma"]} đã sửa trên máy này nhưng trên máy chủ đã chuyển vào OCR ở bản web — không thay được')
            else:
                message.append(f'đơn {g["ma"]} sửa cả trên máy này lẫn trên bản web ({g["nguoi"] or "một người"}, {g["luc"][:16].replace("T", " ")}) '
                           'từ lần đẩy trước — máy chủ GIỮ bản của nó; chạy lại với --ghi-de-so-don để thay bằng bản của máy này')
        for t in result['trung_ma']:
            place = 'một đơn khác của sổ đơn máy này' if t['tu_may'] else ('đơn điện thoại gửi' if t['nguon'] == 'dien_thoai' else 'đơn lưu trên bản web')
            message.append(f'mã {t["ma"]} đã có {place} trên máy chủ (ngày lưu {t["ngay"]}) — không đẩy, không gộp; xem lại hai đơn rồi hủy một '
                       'đơn trước khi đẩy lại')
        message += [f'đơn {x["ma"]}: {x["cau"]}' for x in result['loi']]
    in_ra(f'✓ {receive}: {len(items)} đơn trên máy này — thêm {total["them"]}, cập nhật {total["sua"]}, hủy {total["huy"]}, không đổi '
          f'{total["khong_doi"]}' + (f', bỏ qua {total["bo_qua"]} đơn đã xóa chưa từng đẩy' if total['bo_qua'] else '')
          + f'; tải {already_load} tệp ({byte_load / 1e6:.1f} MB)')
    for c in message:
        broken.append((receive, c))
        in_ra(f'✗ {receive}: {c}')


def units_with_source(root, ma, kind='gcn'):
    cfg, _, _ = SS.error()
    folder = Path(cfg.paths(root, ma)['INPUT_SIGNED_FORMS' if kind == 'ddk' else 'INPUT_DOSSIER'])
    return sorted(d.name for d in folder.iterdir() if d.is_dir() and not d.name.startswith(('.', '_'))) if folder.is_dir() else []


# ------------------------------------------------------------------------------------------------------------ đẩy
def pull_owner_assignment(gui, root, ma, db_id, thu, broken, in_ra=print):
    """Quy chủ sửa trên máy chủ trung tâm (thẻ thửa trang Bản đồ — bảng quy_chu_sua) → máy này, như quy chủ trên trang Bản đồ của máy:
    thêm dòng vào nhật ký quy chủ (ban_do/nhat_ky_quy_chu.xlsx — BDT.dong_nhat_ky_tu_may_chu, dòng đã có thì bỏ qua) rồi áp vào file
    phân loại Bước 1 của phiên mới nhất từng TDP có dòng mới (quy_chu.ap_dung — chạy lại Bước 1 cũng áp lại từ nhật ký). Chạy trước khi
    đọc nhật ký để đẩy bản đồ, nên lần đẩy này mang luôn các dòng vừa kéo. File đang mở trong Excel / vừa bị ghi → báo, chạy lại sau."""
    _, cfg, paths = BDT.error()
    import quy_chu as QC
    items = thu('quy chủ trên máy chủ', lambda: gui('GET', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/quy-chu-sua'))
    if not items:
        return
    dd = cfg.paths(root, ma)
    p_nk = Path(dd['MAP_JOURNAL'])
    try:
        new = BDT.log_line_from_server(items, QC.read_journal(p_nk))
        if new:
            QC.write_journal(p_nk, new)
    except PermissionError:
        broken.append(('quy chủ trên máy chủ', f'{p_nk.name} đang mở trong Excel'))
        in_ra(f'✗ quy chủ trên máy chủ: {p_nk.name} đang mở trong Excel — đóng Excel rồi chạy lại')
        return
    except (OSError, ValueError) as e:
        broken.append(('quy chủ trên máy chủ', str(e)))
        in_ra(f'✗ quy chủ trên máy chủ: không ghi được nhật ký quy chủ: {e}')
        return
    if not new:
        in_ra(f'✓ quy chủ trên máy chủ: {len(items)} thửa, máy này đã có đủ')
        return
    session_tdp = {cfg.normalize_tdp(t): (t, all[0]) for t, all in paths.list_tdp(include_unassigned=True, dot_dir=dd['BATCH_DIR']).items()}
    so_o, write, error = 0, 0, []
    for k in sorted({cfg.normalize_tdp(d['TDP']) for d in new if d['Sheet'] != QC.OUTSIDE_LIST}):     # thửa ngoài danh sách: chỉ nhật ký
        if k not in session_tdp:
            error.append(f'TDP {k or "(chưa gắn)"} không có phiên Bước 1 trên máy này')
            continue
        tdp, session = session_tdp[k]
        f = cfg.batch_folder(session, dd['BATCH_DIR'])['CLASSIFICATION'] / cfg.CLASSIFICATION_FILE
        try:
            result = QC.apply_use(f, p_nk, tdp)
        except PermissionError:
            error.append(f'{f.name} của phiên {session} đang mở trong Excel')
            continue
        except (OSError, RuntimeError, ValueError) as e:
            error.append(f'{f.name} của phiên {session}: {e}')
            continue
        so_o += result['o']
        write += bool(result['o'])
    in_ra(f'✓ quy chủ trên máy chủ: kéo về {len(new)} ô của {len({d[QC.COLUMN_CODE] for d in new})} thửa vào nhật ký quy chủ, '
          f'ghi {so_o} ô vào {write} file phân loại')
    for message in error:
        broken.append(('quy chủ trên máy chủ', message))
        in_ra(f'✗ quy chủ trên máy chủ: {message} — nhật ký đã có, chạy lại day_len (hoặc chạy lại Bước 1) để ghi vào file phân loại')


def _print_mismatch_warning(warning, in_ra):
    """In hậu kiểm nhầm số thửa (#1115) máy chủ trả kèm lượt import: tối đa 20 dòng đầu, còn lại đếm gộp. Máy chủ bản cũ không trả
    trường này thì không in gì."""
    if not isinstance(warning, dict) or not warning.get('so'):
        return
    in_ra(f'⚠ bản đồ — hậu kiểm nhầm số thửa: {warning["so"]} đa giác so_thua không có trong phân loại nhưng so_khac khớp diện tích '
          '— đọc lại .dgn các tờ dưới đây rồi đẩy lại, không sửa tay CSDL')
    items = warning.get('ds') or []
    for d in items[:20]:
        in_ra(f'• tờ {d["to"]} (bộ {d["bo"]} tờ {d["to_bo"]}): đang gán thửa {d["so_thua"]}, số khớp phân loại + diện tích '
              f'{d["so_khac"]} ({d["dien_tich"]} m²)')
    if warning['so'] > min(len(items), 20):
        in_ra(f'• … còn {warning["so"] - min(len(items), 20)} đa giác nữa (danh sách đầy đủ ở nhật ký day_len trên máy chủ)')


def check_parcel_number_mismatch(root, ma, in_ra=print, export_csv=None, compare_csv=None):
    """--kiem-nham-so-thua (#1115): dry-run hậu kiểm nhầm số thửa trên file của máy này (BDT.kiem_nham_so_thua_may — chỉ đọc, không
    gọi máy chủ, không sửa CSDL) → in checklist đọc lại .dgn theo tờ; xuat_csv (đường dẫn, --xuat-csv) thì ghi thêm checklist đó ra
    file CSV (BDT.checklist_nham_so_thua_csv — ghi đè, tạo thư mục cha; đây là file duy nhất lượt này ghi, đúng chỗ người chạy chỉ
    định). → mã thoát: 1 khi còn mẫu nghi nhầm / tờ lớp chính mang lỗi / không đối chiếu được (thiếu phân loại, tờ hỏng) / không
    ghi được CSV, 0 khi sạch (CSV sạch chỉ còn dòng tiêu đề)."""
    result = BDT.check_parcel_number_mismatch_machine(root, ma)
    in_ra(f'Kiểm nhầm số thửa (dry-run, chỉ đọc máy này — không đẩy, không sửa CSDL): {ma} — {result["so_to_kiem"]} tờ lớp chính, '
          f'{result["so_phan_loai"]} thửa phân loại Bước 1')
    for message in result['loi']:
        in_ra(f'✗ {message}')
    for t in result['theo_to']:
        source = f', nguồn {t["nguon"]}' if t['nguon'] else ''
        error_sheet = f' — tờ đang lỗi: {t["loi_to"]}' if t['loi_to'] else ''
        in_ra(f'☐ tờ {t["to"]} (bộ {t["bo"]} tờ {t["to_bo"]}{source}): {len(t["ds"])} mẫu nghi nhầm{error_sheet} — đọc lại .dgn tờ này')
        for d in t['ds']:
            in_ra(f'  • đang gán thửa {d["so_thua"]}, số khớp phân loại + diện tích {d["so_khac"]} ({d["dien_tich"]} m²)')
    error_csv = ''
    if export_csv:
        file_csv = Path(export_csv)
        try:
            if str(file_csv.parent) not in ('', '.'):
                file_csv.parent.mkdir(parents=True, exist_ok=True)
            with open(file_csv, 'w', encoding='utf-8', newline='') as f:   # newline='': CRLF của CSV không nhân đôi trên Windows
                f.write(BDT.checklist_parcel_number_mismatch_csv(result, ma))
        except OSError as e:
            error_csv = str(e)
            in_ra(f'✗ checklist CSV {file_csv}: không ghi được ({e}) — dry-run vẫn chỉ đọc, chưa đẩy / sửa gì')
        else:
            in_ra(f'✓ checklist CSV: {file_csv} ({len(BDT.mismatch_checklist_row_parcel_number(result, ma))} dòng dữ liệu — '
                  'mở Excel lọc theo tờ mà đọc lại .dgn, điền hai cột cuối khi xong)')
    error_compare = ''
    if compare_csv:
        try:
            old = BDT.read_checklist_parcel_number_mismatch_csv(Path(compare_csv).read_text(encoding='utf-8-sig'))
        except (OSError, ValueError) as e:
            error_compare = str(e)
            in_ra(f'✗ so sánh checklist {compare_csv}: không đọc được ({e}) — dry-run vẫn chỉ đọc, chưa đẩy / sửa gì')
        else:
            ss = BDT.compare_checklist_parcel_number_mismatch(old, BDT.mismatch_checklist_row_parcel_number(result, ma))
            count = {k: sum(n for _, n in v) for k, v in ss.items()}
            in_ra(f"So sánh với checklist lượt trước ({compare_csv}): đã hết {count['het']} mẫu, còn {count['con']} mẫu, "
                  f"mới phát sinh {count['moi']} mẫu (theo trọng số Số mẫu gộp)")
            for receive, key in (('còn', 'con'), ('mới', 'moi')):
                for d, n in ss[key][:20]:
                    in_ra(f"  • {receive} ×{n}: {d['loai_canh_bao']} — tờ {d['to'] or '—'} (bộ {d['bo'] or '—'} tờ {d['to_bo'] or '—'}), "
                          f"đang gán {d['so_thua_dang_gan'] or '—'} → khớp {d['so_khac_khop'] or '—'}")
    if (error_csv or error_compare) and not (result['so'] or result['theo_to'] or result['loi']):
        in_ra('\nXong dry-run: không mẫu nghi nhầm nhưng checklist CSV / so sánh checklist lỗi (dòng ✗ trên) — sửa đường dẫn rồi chạy lại.')
        return 1
    if result['so'] or result['theo_to'] or result['loi']:
        add = f', {len(result["loi"])} chỗ không đối chiếu được' if result['loi'] else ''
        in_ra(f'\nXong dry-run: {result["so"]} mẫu nghi nhầm trên {len(result["theo_to"])} tờ cần đọc lại .dgn{add} — '
              'đọc lại xong chạy lại lệnh này, sạch rồi mới đẩy thật bằng day_len (không sửa tay CSDL).')
        return 1
    in_ra('\nXong dry-run: không mẫu nghi nhầm, không tờ lớp chính nào mang lỗi — đẩy thật bằng day_len được.')
    return 0


def push_map(gui, root, ma, db_id, thu, broken, in_ra=print, overwrite_remove_map=False):
    """Bản đồ: quy chủ sửa trên máy chủ kéo về máy này (keo_quy_chu) → danh sách bộ (kèm tờ đang có — tờ máy này đã bỏ thì máy chủ xóa)
    → hỏi máy chủ tờ nào khác sha256 → tải các tờ đó theo lô → kết quả Bước 1 + nhật ký quy chủ (thay cả bảng). → các phiên Bước 1
    máy chủ đã nhận bản của máy này (TDP máy chủ giữ bản chạy trên đó thì không tính) — phần tệp gốc đẩy danh sách phân loại của chúng."""
    pull_owner_assignment(gui, root, ma, db_id, thu, broken, in_ra)
    bd = BDT.read_machine(root, ma)
    for message in bd['loi']:
        broken.append(('bản đồ', message))
        in_ra(f'✗ bản đồ: {message}')
    if bd['bo']:
        list_remove = [{**{k: v for k, v in b.items() if k != 'to'}, 'to': list(b['to'])} for b in bd['bo']]
        result = thu('bản đồ — bộ', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/bo',
                                             json={'chinh': bd['chinh'], 'bo': list_remove, 'ghi_de': overwrite_remove_map}))
        if result is None:
            return []
        for g in result.get('giu_may_chu') or []:
            in_ra(f'• bản đồ — bộ "{g["ten"]}" ({g["ma"]}) {BDT.KEEP_SET.get(g["ly_do"], g["ly_do"])} — máy chủ giữ bản đang có; '
                  '--ghi-de-bo-ban-do để thay bằng bản của máy này')
        package, by_remove = {}, {}
        for b in bd['bo']:
            for sheet_count, f in b['to'].items():
                try:
                    tj = json.loads(f.read_text(encoding='utf-8'))
                except (OSError, ValueError) as e:
                    broken.append(('bản đồ', f'tờ {sheet_count} ({b["ten"]}) hỏng: {e}'))
                    in_ra(f'✗ bản đồ: tờ {sheet_count} ({b["ten"]}) hỏng — đọc lại tờ ở trang Quản trị, mục Bộ bản đồ')
                    continue
                sha, background = BDT.pack_sheet(tj)
                package[(b['ma'], sheet_count)] = (sha, background, BDT.sheet_root(tj))
                by_remove.setdefault(b['ma'], {})[sheet_count] = sha
        other = thu('bản đồ — tờ', lambda: gui('POST', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/to-khac', json={'theo_bo': by_remove}))
        total = {'them': 0, 'sua': 0, 'khong_doi': 0}
        byte_load = 0
        warning_sheet = {'so': 0, 'ds': []}          # gộp hậu kiểm từng lô tờ; chỉ in khi không đẩy phân loại (bước đó hậu kiểm toàn bộ)
        if other is not None:
            can = [(m, t) for m, items in other['khac'].items() for t in items]
            batch, co_lo = [], 0
            for i, (m, t) in enumerate(can):
                sha, background, root = package[(m, t)]
                batch.append({'bo': m, 'so_to': t, 'sha256': sha, 'noi_dung': base64.b64encode(background).decode('ascii'), 'goc': root})
                co_lo += len(background)
                if co_lo >= SHEET_BYTE_BATCH or len(batch) >= BDT.MAX_MANY_SHEETS or i == len(can) - 1:
                    result = thu('bản đồ — tờ', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/to', json={'to': batch}))
                    if result is None:
                        break
                    for k in total:
                        total[k] += result[k]
                    cb = result.get('canh_bao_nham_so_thua') or {}
                    warning_sheet['so'] += cb.get('so') or 0
                    warning_sheet['ds'] += (cb.get('ds') or [])[:20 - len(warning_sheet['ds'])]
                    byte_load += co_lo
                    batch, co_lo = [], 0
            in_ra(f'✓ bản đồ: {len(bd["bo"])} bộ, {len(package)} tờ — tải {total["them"] + total["sua"]} tờ ({byte_load / 1e6:.1f} MB nén), '
                  f'{len(package) - len(can)} tờ không đổi')
    else:
        warning_sheet = {'so': 0, 'ds': []}
    if bd['phan_loai'] or bd['quy_chu']:
        result = thu('bản đồ — Bước 1', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ban-do/phan-loai',
                                               json={'tdp': bd['phan_loai'], 'quy_chu': bd['quy_chu']}))
        if result:
            in_ra(f'✓ bản đồ — Bước 1: {result["so_thua"]} thửa của {result["so_tdp"]} phiên Bước 1, {result["so_quy_chu"]} thửa quy chủ trên bản đồ')
            for g in result.get('giu_may_chu') or []:
                in_ra(f'• bản đồ — Bước 1: TDP {g["tdp"] or "(chưa gắn)"} giữ bản chạy trên máy chủ (bản web — phiên {g["phien"]}, '
                      f'{g["luc"].replace("T", " ")}) — mới hơn bản của máy này')
            _print_mismatch_warning(result.get('canh_bao_nham_so_thua'), in_ra)
            keep = {g['tdp'] for g in result.get('giu_may_chu') or []}
            return [t['phien'] for t in bd['phan_loai'] if t['tdp'] not in keep]
    _print_mismatch_warning(warning_sheet, in_ra)
    return []


def pull_declaration(gui, root, ma, in_ra=print):
    """--keo-khai-bao: khai báo địa bàn đang có trên máy chủ (sửa ở trang Quản trị của bản web) → file của máy này, bằng chính các hàm ghi
    của config: tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ vào dia_ban.json (các khóa khác của file giữ nguyên); danh sách thôn, tờ của thôn,
    thôn cũ thay cả thon.json. Hai file đang có được chép sang data/_he_thong/sao_luu_khai_bao/<tỉnh>_<xã>_<ngày giờ>/ trước khi ghi.
    Máy chủ không tới được / chưa có địa bàn → KhongDayDuoc; file hỏng, giá trị sai → ValueError (chưa chắc đã ghi hết)."""
    import shutil
    from datetime import datetime
    cfg = SS.error()[0]
    kb = gui('GET', f'/api/v1/nhap/dia-ban?ma={ma}')
    dd = cfg.paths(root, ma)
    f_db, f_hamlet = Path(dd['LOCALITY_PATH']), Path(dd['VILLAGE_PATH'])
    has = [f for f in (f_db, f_hamlet) if f.is_file()]
    if has:
        save = Path(root) / 'data' / '_he_thong' / 'sao_luu_khai_bao' / f'{ma.replace("/", "_")}_{datetime.now():%Y%m%d_%H%M%S}'
        save.mkdir(parents=True, exist_ok=True)
        for f in has:
            shutil.copy2(f, save / f.name)
        in_ra(f'  bản đang có của máy này đã chép sang {save}')
    ch = kb.get('cau_hinh') or {}
    machine = cfg.read_json_for_edit(f_db)                   # dia_ban.json hỏng → dừng ở đây, chưa ghi gì
    cfg.save_name(kb['ten_tinh'], kb['ten_xa'], f_db)
    if kb.get('ma_xa'):
        cfg.save_commune_code(kb['ma_xa'], f_db)
    for key, save in (('dia_chi_2_cap', cfg.save_two_level_address), ('quy_doi_to', cfg.save_sheet_conversion)):
        v = ch.get(key)
        if machine.get(key) != v:                        # chỉ ghi khóa khác máy chủ (khóa giống thì để nguyên như file đang ghi)
            save(v if isinstance(v, dict) else None, f_db)
    hamlet = sorted(kb['thon'], key=lambda t: t.get('thu_tu', 0))
    items = cfg.save_villages([t['ten'] for t in hamlet], village_path=f_hamlet, input_dossier=dd['INPUT_DOSSIER'],
                      sheet_map={t['ten']: t.get('to_ban_do') or [] for t in hamlet}, old_village={t['ten']: t.get('thon_cu') or {} for t in hamlet})
    in_ra(f'✓ khai báo địa bàn {ma}: đã lấy bản của máy chủ về máy này — {kb["ten_xa"]}, {kb["ten_tinh"]}; {len(items)} thôn')


def _count_status(row):
    count = Counter(d.get('_trang_thai') or '' for d in row)
    return ', '.join(f'{k} {n}' for k, n in sorted(count.items())) or 'trống'


def pull_review(gui, root, ma, sessions, in_ra=print):
    """--keo-ra-soat (18/11/2026): bảng rà soát đang có trên máy chủ (người kiểm sửa / gộp ở bản web) → file bảng của máy này, để báo cáo,
    Bước 5 và trang Rà soát trên máy dùng đúng bản mới nhất. Bảng chính ghi vào file bảng chính đang có của phiên (tên nào cũng vậy), bảng
    phụ theo tên. File đang có được chép sang dot/<phiên>/sao_luu/truoc_keo_may_chu_<ngày giờ>/ trước khi ghi; file đang mở trong Excel thì
    không ghi. Chỉ ghi bảng — hồ sơ, manifest, tổng kết của máy này giữ nguyên. → [(mục, câu lỗi)] các mục không kéo được."""
    import shutil
    from datetime import datetime
    cfg = SS.error()[0]
    _, review = RS.error()
    from trung_tam import bo_chay
    broken = []
    db_id = next((d['id'] for d in gui('GET', '/api/v1/dia-ban') if d['ma'] == ma), None)
    if db_id is None:
        in_ra(f'✗ địa bàn {ma}: máy chủ chưa có địa bàn này')
        return [('địa bàn', 'máy chủ chưa có địa bàn này')]
    on_server = {p['ma']: p for p in gui('GET', f'/api/v1/dia-ban/{db_id}/phien-ocr')}
    batch = Path(cfg.paths(root, ma)['BATCH_DIR'])
    time = f'{datetime.now():%Y%m%d_%H%M%S}'
    for session_code in sessions:
        receive = f'phiên {session_code}'
        ocr_session, folder = on_server.get(session_code), batch / session_code
        error = ('máy chủ chưa có phiên này' if ocr_session is None else 'máy chủ chưa có bảng rà soát nào của phiên này' if not ocr_session['bang']
               else 'máy này chưa có thư mục phiên (đồng bộ hồ sơ trước)' if not folder.is_dir() else None)
        if error:
            broken.append((receive, error))
            in_ra(f'✗ {receive}: {error}')
            continue
        in_progress_has = {cfg.table_key(f.name): f for f in cfg.review_tables(folder)}
        for b in ocr_session['bang']:
            item = f'{receive} — bảng {b["ten"]}'
            file = in_progress_has.get(b['ten']) or folder / b['ten']
            temp = file.with_name(f'.keo_{file.name}')
            try:
                if (file.parent / f'~${file.name}').exists():
                    raise CannotPush(f'{file.name} đang mở trong Excel — đóng file rồi chạy lại')
                row = [RS.row_from_json(d) for d in gui('GET', f'/api/v1/nhap/phien-ocr/{ocr_session["id"]}/bang/{b["ten"]}')['dong']]
                old = ''
                if file.is_file():
                    old = f'; máy này trước đó {_count_status(review.read_review(file, full=True))}'
                    save = folder / 'sao_luu' / f'truoc_keo_may_chu_{time}'
                    save.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(file, save / file.name)
                    old += f' (bản cũ chép sang {save})'
                bo_chay.write_table_file(temp, row)
                os.replace(temp, file)
            except (CannotPush, OSError, SystemExit, ValueError, KeyError) as e:
                temp.unlink(missing_ok=True)
                broken.append((item, str(e)))
                in_ra(f'✗ {item}: {e}')
                continue
            in_ra(f'✓ {item} → {file.name}: {len(row)} dòng — {_count_status(row)}{old}')
    return broken


def push(gui, root, ma, sessions=(), overwrite=False, remove_through_file=False, in_ra=print, map=True, overwrite_declare_report=False, overwrite_already_work=False,
        overwrite_number_form=False, overwrite_remove_map=False):
    """Đẩy địa bàn `ma` (và các phiên `cac_phien`) từ thư mục dự án `goc` lên máy chủ qua `gui`. → [(mục, câu lỗi)] các mục không đẩy
    được (rỗng = xong hết). Khai báo địa bàn vừa được sửa trên máy chủ và khác bản của máy này → máy chủ giữ bản của nó (mục 'khai báo
    địa bàn' vào danh sách không đẩy được, các mục sau vẫn đẩy) trừ khi ghi_de_khai_bao; danh sách đã làm vừa được lưu trên máy chủ (ô
    Tổng hợp thửa đã xử lý của bản web) cũng vậy, trừ khi ghi_de_da_lam; đơn của sổ đơn sửa cả ở máy này lẫn trên bản web — trừ khi
    ghi_de_so_don; bộ bản đồ làm trên trang Quản trị của bản web (máy chủ giữ, in dòng •) — trừ khi ghi_de_bo_ban_do."""
    cfg, handover, already_work = SS.error()
    tio, _ = TD.error()
    _, review = RS.error()
    dd = cfg.paths(root, ma)
    broken = []

    def thu(item, function):
        try:
            return function()
        except CannotPush as e:
            broken.append((item, str(e)))
            in_ra(f'✗ {item}: {e}')
            return None

    value, list_hamlet = read_machine_locality(ma, root)
    result = thu('địa bàn', lambda: gui('PUT', '/api/v1/nhap/dia-ban', json={**value, 'thon': list_hamlet, 'ghi_de_khai_bao': overwrite_declare_report}))
    if result is None:
        return broken                                   # không có địa bàn trên máy chủ thì các mục sau không có chỗ ghi
    db_id = result['id']
    keep = result.get('giu_may_chu')
    if keep:
        message = (f'khai báo trên máy chủ vừa được {keep["nguoi"] or "một người"} sửa ở đó và khác bản của máy này ({", ".join(keep["khac"])}) — máy '
               'chủ GIỮ bản đang có. Chạy lại với --keo-khai-bao để lấy bản của máy chủ về máy này, hoặc --ghi-de-khai-bao để thay bằng bản '
               'của máy này')
        broken.append(('khai báo địa bàn', message))
        in_ra(f'✗ khai báo địa bàn {ma}: {message}')
    else:
        in_ra(f'✓ địa bàn {ma}: {({"them": "đã thêm", "sua": "đã cập nhật"}).get(result["dia_ban"], "không đổi")}; thôn thêm {len(result["them"])}, '
              f'sửa {len(result["sua"])}' + (f', xóa {len(result["xoa"])}' if result.get('xoa') else ''))

    try:
        data = already_work.read(dd['LOCALITY_PATH'], dd['INPUT_EXCEL'])
    except already_work.DoneListError as e:
        data = None
        broken.append(('danh sách đã làm', str(e)))
        in_ra(f'✗ danh sách đã làm: {e}')
    if data is not None:
        result = thu('danh sách đã làm', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/da-lam',
                                                json={**SS.done_to_json(data), 'ghi_de': overwrite_already_work}))
        keep = (result or {}).get('giu_may_chu')
        if keep:
            message = (f'danh sách trên máy chủ ({keep["ten"]}) vừa được {keep["nguoi"] or "một người"} lưu ở bản web và khác bản của máy này '
                   f'({data.name}) — máy chủ GIỮ bản đang có. Muốn máy này dùng bản đó: tải file ở trang Chạy bước Excel của bản web về '
                   'dau_vao/excel/ rồi chọn ở ô Tổng hợp thửa đã xử lý; chạy lại với --ghi-de-da-lam để thay bằng bản của máy này')
            broken.append(('danh sách đã làm', message))
            in_ra(f'✗ danh sách đã làm: {message}')
        elif result:
            in_ra(f'✓ danh sách đã làm ({data.name}): {result["so_dong"]} dòng')

    so_bg = handover.ledger_path(dd)
    if so_bg.is_file():
        result = thu('sổ bàn giao', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/ban-giao', json={'dong': handover.read_entries(so_bg), 'ghi_de': overwrite}))
        if result:
            in_ra(f'✓ sổ bàn giao: {result["so_dong"]} dòng')

    number_td = Path(dd['TRACKING_PATH'])
    if number_td.is_file():
        missing, by_tab = [], {}
        for tab in tio.parcel_sheets(number_td):
            by_tab[tab], _ = tio.load(number_td, missing=missing, sheet=tab)
        if missing:
            broken.append(('sổ theo dõi', 'sổ còn cấu trúc cũ — chạy Bước 2 một lần để chuyển rồi đẩy lại'))
            in_ra('✗ sổ theo dõi: sổ còn cấu trúc cũ — chạy Bước 2 một lần để chuyển rồi đẩy lại')
        elif by_tab:
            result = thu('sổ theo dõi', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/so-theo-doi', json={'theo_tab': by_tab, 'ghi_de': overwrite}))
            if result:
                in_ra('✓ sổ theo dõi: ' + ', '.join(f'{n} dòng sheet {t}' for t, n in result['so_dong'].items()))

    push_form_ledger(gui, db_id, dd, thu, broken, in_ra, overwrite=overwrite_number_form)

    session_b1 = push_map(gui, root, ma, db_id, thu, broken, in_ra, overwrite_remove_map) if map else []
    broken += push_file(gui, db_id, root, ma, original_file(dd, root, ma, map, session_b1), in_ra, bo=ORIGINAL_SET, receive='tệp gốc', missing_im=True)

    for session_code in sessions:
        batch = cfg.batch_folder(session_code, batch_dir=dd['BATCH_DIR'])['BATCH']
        receive = f'phiên {session_code}'
        if not batch.is_dir():
            broken.append((receive, 'không có thư mục phiên trên máy này'))
            in_ra(f'✗ {receive}: không có thư mục phiên trên máy này')
            continue
        ocr_session = thu(receive, lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/phien-ocr/{session_code}',
                                  json={'manifest': HS.read_session_json(batch, 'manifest.json'), 'tong_ket': HS.read_session_json(batch, 'tong_ket.json')}))
        if ocr_session is None:
            continue
        # --- hồ sơ: băm PDF, hỏi máy chủ thiếu tệp nào, tải lên phần thiếu, rồi gửi JSON theo lô
        push_dossier(gui, ocr_session['id'], batch, receive, thu, remove_through_file=remove_through_file, in_ra=in_ra)
        # --- bảng rà soát
        for file_table in cfg.review_tables(batch):
            try:
                row = [RS.row_to_json(d) for d in review.read_review(file_table, full=True)]
            except SystemExit as e:
                broken.append((f'{receive} — bảng {file_table.name}', str(e)))
                in_ra(f'✗ {receive} — bảng {file_table.name}: {e}')
                continue
            result = thu(f'{receive} — bảng {file_table.name}', lambda: gui('PUT', f'/api/v1/nhap/phien-ocr/{ocr_session["id"]}/bang/{cfg.table_key(file_table.name)}',
                                                                   json={'dong': row, 'ghi_de': overwrite}))
            if result:
                in_ra(f'✓ {receive} — bảng {file_table.name}: {result["so_dong"]} dòng')
        # --- báo cáo Bước 5 đã xuất của phiên (trang Tiến độ của bản web đếm như bản trên máy)
        td = cfg.batch_folder(session_code, batch_dir=dd['BATCH_DIR'])
        push_report(gui, db_id, report_machine(td['REPORT'], td['LOG'], session_code), f'{receive} — báo cáo Bước 5', thu, in_ra)

    push_report(gui, db_id, report_machine(dd['OCR_REPORT_DIR'], Path(dd['OCR_REPORT_DIR']) / 'log'),
                combined_report_label(cfg, ma, dd['LOCALITY_PATH']), thu, in_ra)
    from core import tien_do                          # ui/ đã trong sys.path (RS.loi ở trên)
    timestamp = tien_do.read_snapshots(dd)
    if timestamp:
        result = thu('mốc chụp trang Tiến độ', lambda: gui('PUT', f'/api/v1/nhap/dia-ban/{db_id}/tien-do-moc',
                                                      json={'moc': {ngay.isoformat(): d for ngay, d in timestamp}}))
        if result:
            in_ra(f'✓ mốc chụp trang Tiến độ: {len(timestamp)} ngày trên máy này — thêm {result["them"]}, máy chủ đã có {result["giu"]}')
    return broken


def sessions_with_table(root, ma):
    cfg, _, _ = SS.error()
    batch = Path(cfg.paths(root, ma)['BATCH_DIR'])
    return sorted(d.name for d in batch.iterdir() if d.is_dir() and cfg.review_tables(d)) if batch.is_dir() else []


def run_rust(argv):
    """BANIN_LENH_RUST có day-len và có nhị phân (scripts/lenh_rust.py): chạy `banin day-len <argv>` → mã thoát; None khi tắt hay lệnh
    Rust nhường (lenh_rust.CODE_YIELD — chưa in / gửi gì, hoặc dừng giữa lượt khi kéo quy chủ về: đẩy lại không tạo trùng) → bản Python
    chạy cả lượt; nhị phân không chạy được (OSError, như thong_bao_kq._export_rust) → một dòng cảnh báo, bản Python chạy."""
    import logging
    import subprocess
    RS.error()                                          # scripts/ vào sys.path
    import lenh_rust
    file = lenh_rust.second_part('day-len')
    if not file:
        return None
    try:
        ma = subprocess.run([file, 'day-len', *argv]).returncode
    except OSError as e:
        logging.getLogger('lenh_rust').warning('không chạy được %s (%s) — chạy bản Python', file, type(e).__name__)
        return None
    return None if ma == lenh_rust.CODE_YIELD else ma


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    ma = run_rust(argv)
    if ma is not None:
        return ma
    p = argparse.ArgumentParser(prog='python -m trung_tam.day_len', description='Đẩy dữ liệu của một địa bàn từ máy này lên máy chủ trung tâm')
    p.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    p.add_argument('--may-chu', help='địa chỉ máy chủ trung tâm, vd https://may-chu.example hoặc http://127.0.0.1:8600 '
                                     '(bắt buộc trừ --kiem-nham-so-thua dry-run chỉ đọc máy này)')
    p.add_argument('--phien', nargs='+', default=[],
                   help='mã các phiên Bước 4 cần đẩy (tên thư mục trong dot/) — kèm báo cáo Bước 5 đã xuất của phiên; báo cáo gom và '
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
                   help=f'sau các mục trên: mọi file trong thư mục địa bàn mà máy chủ chưa có → cây tệp {STORAGE}<đường dẫn> (băm cả thư mục)')
    p.add_argument('--goc', default=str(PROJECT_ROOT), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    a = p.parse_args(argv)
    if a.xuat_csv and not a.kiem_nham_so_thua:
        p.error('--xuat-csv chỉ dùng cùng --kiem-nham-so-thua (checklist CSV đọc lại .dgn #1115) — không đẩy gì')
    if a.so_sanh_csv and not a.kiem_nham_so_thua:
        p.error('--so-sanh-csv chỉ dùng cùng --kiem-nham-so-thua (so sánh checklist đọc lại .dgn #1115) — không đẩy gì')
    if a.kiem_nham_so_thua:
        return check_parcel_number_mismatch(Path(a.goc), a.ma, export_csv=a.xuat_csv, compare_csv=a.so_sanh_csv)
    if not a.may_chu:
        p.error('--may-chu bắt buộc (trừ --kiem-nham-so-thua dry-run chỉ đọc máy này)')
    server = a.may_chu.rstrip('/')
    string = os.environ.get(SESSION_BOUNDARY) or app_session(server)
    if not string:
        raise SystemExit(f'Chưa có phiên đăng nhập cho {server} — mở app Bá Nin, nhập đúng địa chỉ máy chủ này và đăng nhập bằng Gmail '
                         f'quản trị; hoặc đặt biến môi trường {SESSION_BOUNDARY}.')
    root = Path(a.goc)
    sessions = list(dict.fromkeys(a.phien + (sessions_with_table(root, a.ma) if a.moi_phien else [])))
    gui = create_send(server, string)
    if a.keo_ra_soat:
        if not sessions:
            raise SystemExit('--keo-ra-soat cần --phien <mã phiên> … hoặc --moi-phien.')
        try:
            broken = pull_review(gui, root, a.ma, sessions)
        except CannotPush as e:
            print(f'✗ bảng rà soát {a.ma}: không lấy được từ máy chủ: {e}')
            return 1
        print(f'\nXong: {len(broken)} mục không kéo được.' if broken else '\nXong: đã kéo hết.')
        return 1 if broken else 0
    if a.keo_khai_bao:
        try:
            pull_declaration(gui, root, a.ma)
        except (CannotPush, ValueError, OSError) as e:
            print(f'✗ khai báo địa bàn {a.ma}: không lấy được bản của máy chủ về máy này: {e}')
            return 1
    broken = push(gui, root, a.ma, sessions, overwrite=a.ghi_de, remove_through_file=a.bo_qua_tep, map=not a.bo_qua_ban_do, overwrite_declare_report=a.ghi_de_khai_bao,
               overwrite_already_work=a.ghi_de_da_lam, overwrite_number_form=a.ghi_de_so_don, overwrite_remove_map=a.ghi_de_bo_ban_do)
    form_position = list(dict.fromkeys(a.ho_so_quet + (units_with_source(root, a.ma) if a.moi_ho_so_quet else [])))
    if (form_position or a.don_ddk or a.tep or a.luu_tru) and not any(m == 'địa bàn' for m, _ in broken):
        db_id = gui('GET', '/api/v1/dia-ban')
        db_id = next((d['id'] for d in db_id if d['ma'] == a.ma), None)
        if form_position:
            broken += push_scanned_dossier(gui, db_id, root, a.ma, form_position, 'gcn', a.go_file_khac)
        if a.don_ddk:
            broken += push_scanned_dossier(gui, db_id, root, a.ma, a.don_ddk, 'ddk', a.go_file_khac)
        if a.tep:
            broken += push_file(gui, db_id, root, a.ma, a.tep, overwrite_report_day=a.ghi_de_bao_cao_ngay)
        if a.luu_tru:
            broken += push_storage(gui, db_id, root, a.ma)
    print(f'\nXong: {len(broken)} mục không đẩy được.' if broken else '\nXong: đã đẩy hết.')
    return 1 if broken else 0


if __name__ == '__main__':
    sys.exit(main())
