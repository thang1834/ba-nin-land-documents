"""
Chế độ kho Drive trên giao diện (KHO_BACKEND=drive, kế hoạch §8 — giai đoạn 5):
- ket_noi: Kho + Bang bằng Gmail đang đăng nhập máy này, dùng lại tới khi đăng nhập / đăng xuất;
- danh sách đọc từ kho thay cho data/ trên máy — địa bàn được chia sẻ, Excel TDP, bộ hồ sơ quét, phiên và trạng thái từng bước, bảng
  rà soát — trả đường dẫn "ảo" trong cây data/ (paths.list_* gọi sang đây) nên commands.build_argv đổi chúng thành đối số
  kho:<đường dẫn trong địa bàn> cho bộ chạy như với file thật. Nhớ NHO_GIAY giây; ghi gì bỏ nhớ phần đó (lam_moi(<tiền tố>…), tải
  lên / sửa bộ bản đồ), việc chạy xong bỏ phần việc đó đổi (lam_moi_sau_viec — app.py gọi trước khi vẽ thanh bên), ↻ Đọc lại kho bỏ
  mọi danh sách (doc_lai). Lỗi kho (mất mạng, hết đăng nhập) không làm vỡ trang: danh sách rỗng, câu lỗi lấy bằng loi_gan_nhat();
- bộ chuẩn chấm OCR chuan/bo_chuan.json đã có trên kho chưa (co_bo_chuan) — Bước 4 chấm điểm kiểm ở đây, không kiểm data/chuan/;
- trang Bản đồ: bộ (bo_ban_do.json + thư mục bộ có tờ), tờ bản đồ, file .dgn của bộ, kết quả Bước 1 (PHAN_LOAI_DAT xuất từ Google
  Sheet) trên kho; sửa bo_ban_do.json (thêm bộ, tên / màu, bộ chính) từ bản mới nhất trên kho;
- tải file từ trình duyệt lên kho: Excel TDP vào dau_vao/excel/, hồ sơ quét (PDF rời, thư mục <Mã>/, ZIP giải nén trong bộ nhớ) vào
  thẳng dau_vao/ho_so_quet/<đơn vị>/<Mã>/ (ingest.dich_tai_len), hồ sơ của đơn vị và phần chưa OCR (tinh_trang_don_vi) — tên đã có
  trên kho thì không đè; .dgn vào dau_vao/ban_do/<bộ>/ — cùng tên thì
  thay file cũ (như chế độ máy: tải lại bản đã sửa rồi đọc lại); kho đã dùng ≥ 95 % thì không tải file nào (dung_luong.chan_day);
- tải kết quả về trình duyệt (nút ⬇ Tải về của trang Chạy bước): đọc thẳng vào RAM bằng Kho.doc_bytes, thư mục nén zip trong RAM —
  không ghi đĩa; dòng kết quả của script (in đường dẫn vùng tạm đã xóa) đổi sang đường dẫn trên kho (bo_vung_tam);
- khối Kho Drive ở thanh bên (ve_thanh_ben): đăng nhập / đăng xuất, dung lượng Gmail của mình và của kho, file chờ chuyển sở hữu,
  việc nền máy quản trị, khóa máy này đang giữ, lần chạy chưa đẩy xong lên kho — số liệu nhớ kiểu nền (tom_tat: hết hạn thì trả bản
  cũ ngay, đọc lại ở luồng nền; bốn nhánh đọc song song), không chặn lượt vẽ;
- máy quản trị (la_quan_tri): tạo địa bàn + chia sẻ từ hộp Thêm địa bàn (tao_dia_ban), số liệu / thao tác của trang Quản trị kho
  (quan_tri_tom_tat, quan_tri_quyen, them_nguoi, thu_quyen, don_khoa_het_han) và yêu cầu địa bàn mới của thành viên
  (yeu_cau_dia_ban_cho_quan_tri, lam_yeu_cau_dia_ban, tu_choi_yeu_cau_dia_ban) — đều bằng Kho của tài khoản kho (ket_noi_quan_tri);
- máy thành viên: xin địa bàn mới bằng yêu cầu trên kho (gui_yeu_cau_dia_ban, yeu_cau_dia_ban_cua_toi — kho/yeu_cau.py loại 'dia_ban',
  quản trị làm ở trang Quản trị kho).
"""

import copy
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import unicodedata
import zipfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from fnmatch import fnmatch
from pathlib import Path

from core import paths
from core.tien_trinh import gio_may

config = paths.config
NHO_GIAY = 60                     # danh sách từ kho nhớ trong từng này giây
NHO_NGAN_GIAY = 60                # kết quả Bước 1 của một phiên (cảnh báo ghi đè) — lúc bấm ▶ Chạy trang Chạy bước kiểm lại thẳng kho
NHO_THANH_BEN_GIAY = 30           # số liệu thanh bên (tom_tat): quá hạn thì trả bản cũ, đọc lại ở nền
NHO_LINK_GIAY = 600               # URL "Mở trên Drive" (ID file / thư mục ít đổi; ghi đè giữ ID); chưa có file thì chỉ nhớ NHO_GIAY
CON_PHIEN = ('phan_loai', 'bieu_mau', 'bao_cao')
TOM_TAT = ('tom_tat',)
# Tiền tố khóa của từng phần nhớ (lam_moi(*tiền tố)): ghi gì bỏ phần đó. 'dia_ban', 'quan_tri' (kết nối), 'tdp' / 'bo_ban_do' (nhớ
# theo phiên bản file), 'dau_xong' (dấu đã xong chỉ thêm) và 'yeu_cau_dia_ban' không đổi khi một việc chạy xong.
GIU_KHI_VIEC_XONG = ('dia_ban', 'quan_tri', 'tdp', 'bo_ban_do', 'dau_xong', 'yeu_cau_dia_ban', 'tom_tat')
_nho, _kn, _khoa = {}, {}, threading.Lock()
_the_he = [0]                     # tăng mỗi lần bỏ nhớ
_bo_luc = deque(maxlen=128)       # (thế hệ, hàm chọn khóa) các lần bỏ nhớ gần đây: lần đọc bắt đầu trước đó không ghi đè khi xong
_nen = {}                         # khóa → luồng nền đang đọc lại (một luồng mỗi khóa)
_viec = {'moc': None}             # (id runner, số việc đã xong) lần lam_moi_sau_viec trước
_loi = {'cau': ''}
_dang_nhap = {}                   # 'p': tiến trình kho_dang_nhap.py đang chờ — chung MỌI phiên trình duyệt: F5 / tab mới lúc đang chờ
                                  # Google vẫn thấy "Đang chờ…" và Hủy được (trước 29/10/2026 giữ trong session_state → phiên mới mở thêm
                                  # tiến trình + tab Google, tiến trình cũ mồ côi — rà soát T5-105 / T5-204). Kết quả lần vừa xong thì theo
                                  # phiên đọc nó (session_state DANG_NHAP_KQ): F5 bỏ được câu lỗi, tab khác không thấy (rà soát RV-7)
DANG_NHAP_KQ = 'kho_dang_nhap_kq'


def tren_kho():
    import kho
    return kho.che_do() == 'drive'


def _khop(khoa, tien_to):
    return any(khoa[:len(t)] == t for t in tien_to)


def _bo(chon, giu=False):
    """Bỏ các mục có chon(khóa) — giu=True chỉ đánh dấu hết hạn, giữ giá trị (mục nhớ kiểu nền trả bản cũ, đọc lại ở nền). Ghi lại
    lần bỏ để lần đọc đang dở của các khóa đó (luồng khác, luồng nền) không ghi bản đọc trước lúc bỏ vào nhớ."""
    with _khoa:
        _the_he[0] += 1
        _bo_luc.append((_the_he[0], chon))
        for k in [k for k in _nho if chon(k)]:
            if giu:
                _nho[k] = (0.0,) + _nho[k][1:]
            else:
                del _nho[k]
        _loi['cau'] = ''


def _da_bo_tu(khoa, the_he):
    """(Trong _khoa) khoa đã bị bỏ nhớ sau thế hệ the_he — lịch sử đã trôi quá thì coi như đã bỏ."""
    if _bo_luc and the_he + 1 < _bo_luc[0][0]:
        return True
    return any(g > the_he and chon(khoa) for g, chon in _bo_luc)


def lam_moi(*tien_to):
    """Bỏ nhớ. Không đối số: bỏ hết (đăng nhập / đăng xuất). Có đối số (tuple tiền tố khóa, ví dụ ('con', 't/p/dau_vao/excel'),
    ('tom_tat',)): chỉ bỏ các mục có khóa bắt đầu bằng một tiền tố — ghi gì bỏ phần đó, phần không đổi giữ nguyên (docs/bao-tri.md mục 7,
    mốc 29/10/2026: trước đó mọi lần ghi xóa sạch rồi đọc lại hết, kể cả số liệu thanh bên)."""
    _bo((lambda k: True) if not tien_to else (lambda k: _khop(k, tien_to)))


def het_han(*tien_to):
    """Đánh dấu hết hạn, giữ giá trị: mục nhớ kiểu nền (tom_tat) trả bản cũ ở lượt sau và đọc lại ở luồng nền; mục thường như lam_moi."""
    _bo(lambda k: _khop(k, tien_to), giu=True)


def doc_lai():
    """↻ Đọc lại kho của các trang: bỏ mọi danh sách; số liệu thanh bên chỉ hết hạn (đọc lại ở nền, không chặn lượt vẽ)."""
    _bo(lambda k: k[:1] != TOM_TAT)
    het_han(TOM_TAT)


# việc của runner (script sau khi mở gói bộ chạy kho) → phần nhớ việc đó đổi trên kho; việc khác (Đẩy tiếp, lệnh quản trị…) → mọi
# danh sách trừ GIU_KHI_VIEC_XONG
_VIEC_DOI = {
    '0_kiem_tra': (('con',), ('con2',), ('cay',), ('don_vi',)),          # Bước 0 luồng OCR xếp PDF vào <Mã>/ ngay trên kho
    '1_process_land_data': (('phien',), ('buoc1',), ('link',)),
    '2_gcn_tracker': (('con',), ('so_kho',), ('link',)),
    '3_generate_forms': (('phien',), ('link',)),
    '4_ocr_processor': (('phien',), ('con',), ('con2',), ('cay',), ('groups',), ('dieu_phoi',), ('link',), ('don_vi',)),
    'danh_gia_ocr': (('phien',), ('link',)),
    '5_export_ocr_report': (('phien',), ('link',)),
    'xuat_ban_do': (('ban_do',), ('dgn',), ('link',)),
    'bao_cao_ngay': (('bao_cao_ngay',), ('link',)),
}


def lam_moi_sau_viec(runner):
    """Việc của runner vừa xong (số việc đã xong đổi; runner và nhớ chung mọi tab nên một lần cho cả tiến trình): bỏ phần nhớ việc đó
    có thể đã đổi trên kho, số liệu thanh bên hết hạn (đọc lại ở nền). app.py gọi TRƯỚC khi vẽ thanh bên — thanh bên và trang cùng
    thấy danh sách mới ngay lượt đó, không đọc thanh bên hai lần (trước 29/10/2026 mỗi trang tự lam_moi() sau thanh bên, và mỗi phiên
    trình duyệt mới — F5 — lại xóa sạch); các trang gọi lại (không làm gì nếu đã làm) để chạy riêng một trang vẫn đúng.
    → True nếu vừa bỏ nhớ."""
    n = runner.finished_count()
    moc = (id(runner), n)
    with _khoa:
        cu, _viec['moc'] = _viec['moc'], moc
    if cu == moc or not n:
        return False
    from core import tien_trinh
    argv = tien_trinh.mo_goi_kho([str(a) for a in (runner.status().get('argv') or [])])
    doi = _VIEC_DOI.get(Path(argv[0]).stem) if argv else None
    if doi is None:
        _bo(lambda k: k[:1] not in [(x,) for x in GIU_KHI_VIEC_XONG])
    else:
        lam_moi(*doi)
    het_han(TOM_TAT)
    return True


def cho_nen(giay=10):
    """Chờ các luồng nền đang đọc lại xong (test, bộ đo)."""
    with _khoa:
        ds = list(_nen.values())
    for t in ds:
        t.join(giay)


def loi_gan_nhat():
    """Câu lỗi kho của lần đọc danh sách gần nhất ('' nếu không lỗi)."""
    return _loi['cau']


def xoa_loi():
    """Đầu mỗi lượt vẽ trang: lỗi tạm thời của lượt trước không đọng lại."""
    _loi['cau'] = ''


def _ghi_nho(khoa, kq, giay, phien_ban, nen, the_he):
    """Ghi một mục (trừ khi khóa bị bỏ nhớ sau lúc bắt đầu đọc); bỏ các mục thường đã hết hạn (trước 29/10/2026 mục cũ nằm lại tới
    lam_moi(), rà soát T7-204) — mục nhớ kiểu nền giữ bản cũ để trả ngay. giay: số, hoặc hàm(kq) → số."""
    with _khoa:
        if _da_bo_tu(khoa, the_he):
            return
        bay_gio = time.monotonic()
        for k in [k for k, x in _nho.items() if x[0] <= bay_gio and not x[3]]:
            del _nho[k]
        _nho[khoa] = (bay_gio + (giay(kq) if callable(giay) else giay), phien_ban, kq, nen)


def _doc_nen(khoa, ham, giay, phien_ban):
    """Đọc lại khoa ở luồng nền (một luồng mỗi khóa). Lỗi (mất mạng, hết hạn đăng nhập…) → bỏ bản cũ: lượt sau đọc tiền cảnh và báo
    lỗi như khi chưa nhớ."""
    with _khoa:
        if khoa in _nen:
            return
        the_he = _the_he[0]

        def chay():
            try:
                kq = ham()
            except Exception:  # noqa: BLE001 — luồng nền không báo được lên trang
                with _khoa:
                    if not _da_bo_tu(khoa, the_he):
                        _nho.pop(khoa, None)
            else:
                _ghi_nho(khoa, kq, giay, phien_ban, True, the_he)
            finally:
                with _khoa:
                    _nen.pop(khoa, None)
        t = _nen[khoa] = threading.Thread(target=chay, name='kho_ui_nen', daemon=True)
    t.start()


def _nho_tam(khoa, ham, giay=NHO_GIAY, phien_ban=None, nen=False):
    """ham() nhớ giay giây theo khoa (giay: số, hoặc hàm(kq) → số). phien_ban (phiên bản file trên Drive): khác bản đang nhớ thì đọc
    lại và thay mục đó — một mục mỗi file, không phải một mục mỗi phiên bản. nen=True (số liệu thanh bên): quá hạn mà còn bản cũ thì
    trả bản cũ ngay và đọc lại ở luồng nền — chậm tối đa một chu kỳ, không chặn lượt vẽ; chưa có bản nào thì đọc ngay. ham() lỗi thì
    không nhớ gì."""
    with _khoa:
        v, the_he = _nho.get(khoa), _the_he[0]
    if v is not None and v[1] == phien_ban:
        if time.monotonic() < v[0]:
            return v[2]
        if nen:
            _doc_nen(khoa, ham, giay, phien_ban)
            return v[2]
    kq = ham()
    _ghi_nho(khoa, kq, giay, phien_ban, nen, the_he)
    return kq


def nho(khoa, ham, giay=NHO_GIAY):
    """Nhớ ham() giay giây cho một trang (cùng bộ nhớ, bỏ bằng lam_moi(<tiền tố khóa>)) — lời đọc kho lặp mỗi lượt vẽ."""
    return _nho_tam(khoa, ham, giay)


def _an_toan(mac_dinh):
    """Danh sách cho trang: lỗi kho → mac_dinh và ghi câu lỗi (trang hiện một lần) thay vì vỡ trang."""
    def boc(ham):
        def chay(*a, **kw):
            from kho.loi import KhoLoi
            try:
                return ham(*a, **kw)
            except KhoLoi as e:
                _loi['cau'] = str(e)
                return mac_dinh() if callable(mac_dinh) else mac_dinh
        chay.__doc__ = ham.__doc__
        return chay
    return boc


def moc_dang_nhap():
    """Mốc đăng nhập Gmail của máy: mtime file token 'nguoi' (None nếu chưa đăng nhập) — đăng nhập, đăng nhập lại, đăng xuất đều đổi
    mốc. ket_noi và kết nối kho riêng của các trang (Sổ theo dõi, Rà soát OCR, Bản đồ — st.cache_resource) nhớ theo mốc này."""
    from kho import xac_thuc
    tep = xac_thuc.duong_dan_token('nguoi')
    return tep.stat().st_mtime if tep.exists() else None


def ket_noi():
    """(Kho, Bang) bằng Gmail đang đăng nhập máy này; chưa đăng nhập → KhoChuaDangNhap."""
    import kho
    moc = moc_dang_nhap()
    with _khoa:
        if 'kn' in _kn and _kn.get('moc') == moc:
            return _kn['kn']
    kn = kho.mo_kho_bang('nguoi', 'giao_dien')
    with _khoa:
        _kn.update(moc=moc, kn=kn)
    return kn


# ---------------------------------------------------------------- đường dẫn ảo ↔ đường dẫn logic
def logic(p):
    """Đường dẫn trong cây data/ (thật hoặc ảo) → đường dẫn logic trên kho."""
    from kho import dinh_danh as dd
    goc = Path(config.DATA_ROOT) / 'data'
    try:
        rel = Path(p).relative_to(goc)
    except ValueError:
        rel = Path(p).resolve().relative_to(goc.resolve())
    return dd.chuan_duong_dan(rel.as_posix())


def la_thu_muc(p):
    """Đường dẫn ảo trong danh sách nguồn là thư mục (bộ hồ sơ) hay file (Excel, ZIP)."""
    return Path(p).suffix.lower() not in ('.xlsx', '.xls', '.xlsm', '.ods', '.csv', '.zip', '.pdf', '.json')


def _moc(t):
    """Giờ sửa của TepKho → số giây (sắp xếp)."""
    try:
        return datetime.fromisoformat((t.sua_luc or '').replace('Z', '+00:00')).timestamp()
    except ValueError:
        return 0.0


def _con(lg):
    """{tên logic: TepKho} con trực tiếp của thư mục logic lg (nhớ)."""
    from kho import dinh_danh as dd
    k, _ = ket_noi()
    return _nho_tam(('con', lg), lambda: {dd.ten(x.duong_dan): x for x in k.liet_ke(lg)})


def link(lg):
    """URL mở trên Drive của đường dẫn logic (thư mục / Google Sheet / file); không có → None. Nhớ NHO_LINK_GIAY giây (ID ít đổi: ghi
    đè giữ ID) — trước 29/10/2026 mỗi lượt vẽ một lời gọi; chưa có thì chỉ nhớ NHO_GIAY; việc chạy xong bỏ nhớ (kết quả có thể vừa
    được dời vào _cu_ và tạo mới), Tạo bộ đầu tiên bỏ "chưa có" của ban_do/ (_dat_ban_do)."""
    from kho import dinh_danh as dd
    k, _ = ket_noi()

    def doc():
        t = k.thong_tin(lg)
        if t is None:
            return None
        if t.kieu == dd.THU_MUC:
            return f'https://drive.google.com/drive/folders/{t.id}'
        if t.kieu == dd.SHEET:
            return f'https://docs.google.com/spreadsheets/d/{t.id}/edit'
        return f'https://drive.google.com/file/d/{t.id}/view'
    return _nho_tam(('link', lg), doc, giay=lambda url: NHO_LINK_GIAY if url else NHO_GIAY)


# ---------------------------------------------------------------- danh sách từ kho (paths.list_* gọi sang)
@_an_toan(list)
def ds_dia_ban():
    """[(địa bàn, sửa được, ID thư mục)] Gmail này được chia sẻ."""
    k, _ = ket_noi()
    return _nho_tam(('dia_ban',), lambda: [(t.duong_dan, t.sua_duoc, t.id) for t in k.liet_ke_dia_ban()])


def _la_tai_khoan_kho(k):
    return bool(k.kho_email) and k.ai.email.casefold() == k.kho_email.casefold()


def la_quan_tri():
    """Máy này làm được việc quản trị kho (tạo địa bàn, chia sẻ, trang Quản trị kho): Gmail đang đăng nhập chính là tài khoản kho, hoặc
    máy đã đăng nhập tài khoản kho (kho_dang_nhap.py --kho — máy quản trị). Bản đóng gói phát cho người dùng không có phần quản trị
    (config.BAN_PHAT_HANH) → luôn False: quản trị làm ở máy chạy mã nguồn."""
    if paths.config.BAN_PHAT_HANH:
        return False
    from kho import xac_thuc
    return _la_tai_khoan_kho(ket_noi()[0]) or xac_thuc.co_token('kho')


def ket_noi_quan_tri():
    """Kho bằng tài khoản kho (máy quản trị): Gmail đang đăng nhập là tài khoản kho thì dùng luôn kết nối đó, không thì mở bằng token kho
    (kho_dang_nhap.py --kho; một lời gọi about, nhớ NHO_GIAY giây — lam_moi() bỏ). Máy không có token kho → KhoChuaDangNhap."""
    import kho
    k = ket_noi()[0]
    if _la_tai_khoan_kho(k):
        return k
    return _nho_tam(('quan_tri',), lambda: kho.mo_kho('kho', 'giao_dien'))


def tao_dia_ban(ten, emails):
    """(Quản trị) Tạo địa bàn 'Tỉnh/Phường' trên kho bằng tài khoản kho — tên có dấu trên Drive, thuộc tính điểm vào như
    kho_chia_se.py --tao — rồi cấp trọn gói (chia_se.them_nguoi, như --them-nguoi) cho từng Gmail. → đường dẫn logic 'tinh/phuong'."""
    from kho import chia_se
    from kho.kho import tach_ten_hien_thi
    sai = [e for e in emails if not chia_se.email_hop_le(e)]
    if sai:
        raise ValueError(f'Gmail không hợp lệ: {", ".join(sai)}')
    kq = ket_noi_quan_tri()
    t = kq.dam_bao_diem_vao(*tach_ten_hien_thi(ten))
    for e in emails:
        if e.casefold() != (kq.kho_email or '').casefold():          # tài khoản kho là chủ sở hữu, không tự cấp cho mình
            chia_se.them_nguoi(kq, e, [t.duong_dan])
    lam_moi(('dia_ban',), ('quan_tri_tom_tat',), ('quan_tri_quyen',))
    return t.duong_dan


def gui_yeu_cau_dia_ban(ten):
    """(Thành viên) Gửi quản trị yêu cầu tạo địa bàn 'Tỉnh/Phường' trên kho và chia sẻ cho Gmail đang đăng nhập — file yêu cầu loại
    'dia_ban' trong _he_thong/yeu_cau/ (kho/yeu_cau.py; người gửi xác thực bằng chủ file trên Drive). Đã có yêu cầu đó của mình đang
    chờ thì không gửi thêm. → nội dung yêu cầu đang chờ (None nếu không đọc lại được). Tên sai dạng → ValueError; không ghi được
    _he_thong (Gmail chưa được chia sẻ kho) → KhoLoi."""
    from kho import yeu_cau
    k, _ = ket_noi()
    ma, _ = yeu_cau.ten_dia_ban(ten)
    cu = next((d for d in yeu_cau_dia_ban_cua_toi() if d.get('ma') == ma), None)
    if cu is None:
        yeu_cau.gui(k, 'dia_ban', [], dia_ban=ten)
        lam_moi(('yeu_cau_dia_ban',), ('yeu_cau_dia_ban_qt',))
        cu = next((d for d in yeu_cau_dia_ban_cua_toi() if d.get('ma') == ma), None)
    return cu


@_an_toan(list)
def yeu_cau_dia_ban_cua_toi():
    """Yêu cầu địa bàn mới của Gmail đang đăng nhập còn chờ quản trị → [nội dung] (nhớ NHO_GIAY giây; lỗi kho → [])."""
    from kho import yeu_cau
    k, _ = ket_noi()
    toi = k.ai.email.casefold()
    return _nho_tam(('yeu_cau_dia_ban',),
                    lambda: [d for _, d in yeu_cau.dang_cho(k, 'dia_ban') if (d.get('tu') or '').casefold() == toi])


def yeu_cau_dia_ban_cho_quan_tri():
    """(Quản trị) Yêu cầu địa bàn mới đang chờ, cũ trước → [(TepKho, nội dung, email người gửi xác thực bằng Drive — None nếu chủ file
    yêu cầu không khớp tên khai, chỉ từ chối được)] (nhớ 30 s)."""
    from kho import yeu_cau
    kq = ket_noi_quan_tri()
    return _nho_tam(('yeu_cau_dia_ban_qt',),
                    lambda: [(t, d, yeu_cau.nguoi_gui_that(kq, t, d)) for t, d in yeu_cau.dang_cho(kq, 'dia_ban')], giay=30)


def lam_yeu_cau_dia_ban(t, d, nguoi_gui):
    """(Quản trị) Làm một yêu cầu địa bàn mới: tạo d['dia_ban'] trên kho và cấp trọn gói cho người gửi đã xác thực (tao_dia_ban — địa
    bàn đã có thì chỉ chia sẻ), rồi ghi 'xong' và chuyển yêu cầu sang da_xu_ly/. Lỗi lúc tạo → KhoLoi, yêu cầu vẫn chờ.
    → (mã địa bàn, đã có từ trước?)."""
    from kho import yeu_cau
    kq = ket_noi_quan_tri()
    ma, _ = yeu_cau.ten_dia_ban(d.get('dia_ban') or '')
    da_co = kq.thong_tin(ma) is not None
    ma = tao_dia_ban(d['dia_ban'], [nguoi_gui])
    yeu_cau.ket_thuc(kq, t, d, 'xong')
    lam_moi(('yeu_cau_dia_ban_qt',), ('quan_tri_tom_tat',))
    return ma, da_co


def tu_choi_yeu_cau_dia_ban(t, d, ly_do=''):
    """(Quản trị) Không làm yêu cầu địa bàn mới: ghi 'tu_choi: …' rồi chuyển sang da_xu_ly/."""
    from kho import yeu_cau
    yeu_cau.ket_thuc(ket_noi_quan_tri(), t, d, 'tu_choi: ' + (ly_do or 'quản trị từ chối'))
    lam_moi(('yeu_cau_dia_ban_qt',), ('quan_tri_tom_tat',))


@_an_toan(list)
def ds_excel():
    """Như paths.list_raw_excel: Excel trong dau_vao/excel/ của địa bàn trên kho (đường dẫn ảo)."""
    from kho import dinh_danh as dd
    if not config.INPUT_EXCEL:
        return []
    return sorted(Path(config.INPUT_EXCEL) / t for t, x in _con(logic(config.INPUT_EXCEL)).items()
                  if x.kieu != dd.THU_MUC and fnmatch(t.lower(), '*.xls*'))


def _la_thu_muc_ho_so(ten, files):
    """Như ingest.la_thu_muc_ho_so cho thư mục trên kho: có PDF và mọi PDF mang mã trùng tên thư mục."""
    from ocr import ingest
    pdfs = [f for f in files if f.lower().endswith('.pdf')]
    return bool(pdfs) and all(ingest.ten_thu_muc_ho_so(ingest.parse_name(f)[0]) == ten for f in pdfs)


@_an_toan(list)
def ds_nguon_ho_so():
    """Như paths.list_incoming_sources: dau_vao/ho_so_quet, các bộ (trừ thư mục của từng hồ sơ) và ZIP trên kho — hai lượt liệt kê."""
    from kho import dinh_danh as dd
    inc = config.INPUT_HO_SO
    if not inc:
        return []
    lg = logic(inc)
    con = _con(lg)
    if not con:
        return []
    k, _ = ket_noi()
    bo = sorted(t for t, x in con.items() if x.kieu == dd.THU_MUC)
    tang2 = _nho_tam(('con2', lg), lambda: k.liet_ke_nhieu([f'{lg}/{t}' for t in bo]))
    out = [Path(inc)]
    out += [Path(inc) / t for t in bo if not _la_thu_muc_ho_so(t, [dd.ten(x.duong_dan) for x in tang2.get(dd.chuan_duong_dan(f'{lg}/{t}'), [])])]
    out += [Path(inc) / t for t, x in sorted(con.items()) if x.kieu != dd.THU_MUC and t.lower().endswith('.zip')]
    return out


@_an_toan(0)
def dem_pdf(nguon):
    """Số PDF trong một nguồn (bộ / cả dau_vao/ho_so_quet) trên kho — một lượt liệt kê mỗi tầng."""
    from kho import dinh_danh as dd
    lg = logic(nguon)
    if lg.lower().endswith('.zip'):
        return 0
    k, _ = ket_noi()
    ds = _nho_tam(('cay', lg), lambda: [x.duong_dan for x in k.liet_ke(lg, de_quy=True) if x.kieu != dd.THU_MUC])
    return sum(1 for p in ds if p.lower().endswith('.pdf'))


def _phien_kho():
    """{mã phiên: {'thu_muc': TepKho, 'tep': {tên: TepKho} con trực tiếp, 'con': {phan_loai|bieu_mau|bao_cao: {tên: TepKho}}}} của
    dot/ trên kho — ba lượt liệt kê cho cả địa bàn (dot/, mọi thư mục phiên, các thư mục con cần xem) thay vì vài lượt mỗi phiên."""
    from kho import dinh_danh as dd
    if not config.DOT_DIR:
        return {}
    k, _ = ket_noi()
    goc = logic(config.DOT_DIR)

    def doc():
        phien = [t for t in k.liet_ke(goc) if t.kieu == dd.THU_MUC]
        t2 = k.liet_ke_nhieu([t.duong_dan for t in phien]) if phien else {}
        can = [f'{p}/{x}' for p, ds in t2.items() for x in CON_PHIEN if any(dd.ten(t.duong_dan) == x and t.kieu == dd.THU_MUC for t in ds)]
        t3 = k.liet_ke_nhieu(can) if can else {}
        return {dd.ten(t.duong_dan): {'thu_muc': t, 'tep': {dd.ten(x.duong_dan): x for x in t2.get(t.duong_dan, [])},
                                       'con': {x: {dd.ten(y.duong_dan): y for y in t3.get(f'{t.duong_dan}/{x}', [])} for x in CON_PHIEN}}
                for t in phien}
    return _nho_tam(('phien', goc), doc)


def _khoa_phien(ma):
    """Mã phiên → khóa trong _phien_kho() (tên thư mục trên kho, NFC như dd.chuan_duong_dan); mã rỗng / không hợp lệ → chính nó."""
    from kho import dinh_danh as dd
    try:
        return dd.chuan_duong_dan(ma)
    except ValueError:
        return str(ma)


def _ten_tep(ten):
    """Tên file người tải lên từ trình duyệt → tên NFC (tên gõ dấu tổ hợp trên máy họ không thành bản trùng với file cùng tên trên kho)."""
    return unicodedata.normalize('NFC', Path(ten).name).strip()


def _tdp(ph):
    """(TDP, suy từ tên file) của phiên từ phan_loai.json trên kho (nhớ theo phiên bản file)."""
    from kho.loi import KhoLoi
    t = ph['con']['phan_loai'].get('phan_loai.json')
    if t is None:
        return '', False
    k, _ = ket_noi()

    def doc():
        try:
            return paths.tdp_tu_log(json.loads(k.dr.doc_noi_dung(t.id)))
        except (KhoLoi, ValueError):
            return '', False
    return _nho_tam(('tdp', t.id), doc, giay=24 * 3600, phien_ban=t.phien_ban)


@_an_toan(list)
def ds_phien():
    """Như paths.list_dot() từ kho: [(mã phiên, {'phan_loai', 'moc_gd1', 'ocr', 'ocr_xong', 'tdp', 'tdp_suy'})], phiên mới đổi trước
    (giờ sửa mới nhất của file ngay trong thư mục phiên — giờ của thư mục trên Drive không đổi khi file bên trong đổi)."""
    pk, out, moi = _phien_kho(), [], {}
    for ma, ph in pk.items():
        pl, tep = ph['con']['phan_loai'].get(config.PHAN_LOAI_FILE), ph['tep']
        tdp, suy = _tdp(ph) if pl else ('', False)
        out.append((ma, {'phan_loai': pl is not None, 'moc_gd1': _moc(pl) if pl else 0.0, 'ocr': 'manifest.json' in tep or 'ho_so' in tep,
                         'ocr_xong': 'tong_ket.json' in tep, 'tdp': tdp, 'tdp_suy': suy}))
        moi[ma] = max([_moc(ph['thu_muc'])] + [_moc(x) for x in tep.values()])
    return sorted(out, key=lambda x: moi[x[0]], reverse=True)


@_an_toan(list)
def ds_ra_soat(ma):
    """Bảng rà soát của phiên trên kho, mới sửa trước — Path(tên) tương đối: commands.build_argv giữ nguyên nên Bước 5 nhận
    --ra-soat <tên bảng> (đọc thẳng Google Sheet, không kéo về)."""
    ph = _phien_kho().get(_khoa_phien(ma)) or {'tep': {}}
    bang = [(t, x) for t, x in ph['tep'].items() if t.startswith('ra_soat') and t.lower().endswith('.xlsx')]
    return [Path(t) for t, _ in sorted(bang, key=lambda b: _moc(b[1]), reverse=True)]


@_an_toan(False)
def co_ket_qua_buoc1(ma):
    """Phiên ma đã có kết quả Bước 1 (PHAN_LOAI_DAT) trên kho — hỏi thẳng kho cho đúng phiên đó (không theo danh sách phiên), nhớ
    NHO_NGAN_GIAY giây (trước 29/10/2026 chỉ 5 s: mỗi lượt vẽ ở Bước 1 thêm 2–4 lời gọi). Việc chạy xong trên máy này bỏ nhớ; máy
    khác vừa chạy Bước 1 phiên đó thì lúc bấm ▶ Chạy trang Chạy bước bỏ nhớ (quen_buoc1) và kiểm lại — cảnh báo ghi đè vẫn hiện trước
    khi chạy."""
    k, _ = ket_noi()
    lg = logic(Path(config.thu_muc_dot(ma)['PHAN_LOAI']) / config.PHAN_LOAI_FILE)
    return _nho_tam(('buoc1', lg), lambda: k.thong_tin(lg) is not None, giay=NHO_NGAN_GIAY)


def quen_buoc1():
    """Bỏ nhớ co_ket_qua_buoc1 (lúc bấm ▶ Chạy Bước 1: kiểm lại thẳng kho trước khi chạy)."""
    lam_moi(('buoc1',))


@_an_toan(None)
def co_bo_chuan():
    """Bộ chuẩn chấm OCR chuan/bo_chuan.json (dùng chung cả kho, bộ chạy kéo về khi chấm điểm) đã có trên kho và Gmail này thấy được.
    Lỗi kho → None (không biết; câu lỗi lấy bằng loi_gan_nhat)."""
    from kho import ke_hoach
    k, _ = ket_noi()
    return _nho_tam(('bo_chuan',), lambda: k.thong_tin(ke_hoach.BO_CHUAN) is not None)


@_an_toan(False)
def co_so_theo_doi():
    from kho import dinh_danh as dd
    if not config.THEO_DOI_PATH:
        return False
    lg = logic(config.THEO_DOI_PATH)
    return dd.ten(lg) in _con(dd.cha(lg))


def trang_thai_phien(ma):
    """Như tien_trinh.trang_thai_dot cho phiên trên kho: {bước: 'xong' | 'dang' | 'chua' | None}."""
    from kho import dinh_danh as dd
    out = {0: None, 1: 'chua', 2: 'xong' if co_so_theo_doi() else 'chua', 3: 'chua', 4: 'chua', 5: 'chua'}
    try:
        ph = _phien_kho().get(_khoa_phien(ma))
    except Exception as e:  # noqa: BLE001 — lỗi kho: thanh bước để trống, câu lỗi hiện ở đầu trang
        _loi['cau'] = str(e)
        ph = None
    if not ph:
        return out
    if config.PHAN_LOAI_FILE in ph['con']['phan_loai']:
        out[1] = 'xong'
    if any(not t.startswith('_') for t in ph['con']['bieu_mau']):
        out[3] = 'xong'
    tep = ph['tep']
    out[4] = 'xong' if 'tong_ket.json' in tep else 'dang' if ('manifest.json' in tep or 'ho_so' in tep) else 'chua'
    if any(t.lower().endswith('.xlsx') and x.kieu == dd.NHI_PHAN for t, x in ph['con']['bao_cao'].items()):
        out[5] = 'xong'
    return out


def dieu_phoi(ma):
    """Bảng điều phối phiên nhiều máy ma (kho/dieu_phoi.bang_dieu_phoi) — manifest nhớ 10 phút, tiến độ nhớ 4 giây, ID dấu đã biết
    hoàn tất nhớ cả ngày (dấu cũ không có thuộc tính ht chỉ đọc nội dung một lần)."""
    from kho import dieu_phoi as dp
    k, _ = ket_noi()
    ph = dp.Phien(config.DIA_BAN, ma)
    groups = _nho_tam(('groups', ph.goc), lambda: dp.doc_manifest(k, ph)[2], giay=600)
    biet_xong = _nho_tam(('dau_xong', ph.goc), set, giay=24 * 3600)
    return _nho_tam(('dieu_phoi', ph.goc), lambda: dp.bang_dieu_phoi(k, ph, groups, biet_xong), giay=4)


# ---------------------------------------------------------------- trang Bản đồ (paths.bo_ban_do / list_ban_do gọi sang)
@_an_toan(lambda: ({'chinh': None, 'bo': {}}, {}))
def ban_do_kho():
    """(cấu hình bộ như config.doc_bo_ban_do, {mã bộ: {số tờ: TepKho}}) từ ban_do/ của địa bàn trên kho — hai lượt liệt kê (ban_do/
    rồi mọi thư mục bộ) và bo_ban_do.json (nhớ theo phiên bản)."""
    from kho import dinh_danh as dd
    if not config.BAN_DO_DIR:
        return {'chinh': None, 'bo': {}}, {}
    k, _ = ket_noi()
    goc = logic(config.BAN_DO_DIR)

    def doc():
        con = {dd.ten(x.duong_dan): x for x in k.liet_ke(goc)}
        bo = [t for t, x in sorted(con.items()) if x.kieu == dd.THU_MUC]
        tang2 = k.liet_ke_nhieu([f'{goc}/{t}' for t in bo]) if bo else {}
        to = {t: {Path(dd.ten(x.duong_dan)).stem: x for x in tang2.get(dd.chuan_duong_dan(f'{goc}/{t}'), [])
                  if x.kieu == dd.NHI_PHAN and dd.ten(x.duong_dan).lower().endswith('.json')} for t in bo}
        return con.get(config.BAN_DO_BO_FILE), {t: ds for t, ds in to.items() if ds}
    f, to = _nho_tam(('ban_do', goc), doc)

    def doc_cau_hinh():
        try:
            return json.loads(k.dr.doc_noi_dung(f.id))
        except ValueError:
            return {}
    d = _nho_tam(('bo_ban_do', f.id), doc_cau_hinh, giay=24 * 3600, phien_ban=f.phien_ban) if f else {}
    return config.bo_ban_do_tu(d, list(to)), to


def ds_to(ma_bo):
    """Số tờ đã đọc của bộ ma_bo trên kho, tăng dần."""
    return paths.sap_xep_to(ban_do_kho()[1].get(ma_bo, {}))


def tep_to(so_to, ma_bo):
    """TepKho của tờ so_to thuộc bộ ma_bo trên kho, hoặc None."""
    return ban_do_kho()[1].get(ma_bo, {}).get(str(so_to))


def to_cua_bo(ma_bo):
    """{số tờ: TepKho} của bộ ma_bo trên kho (thuộc tính tờ: nguồn .dgn, số thửa, lỗi, lúc đọc — kho/to_ban_do)."""
    return ban_do_kho()[1].get(ma_bo, {})


@_an_toan(list)
def dgn_kho(ma_bo):
    """[TepKho] file .dgn của bộ ma_bo trên kho (dau_vao/ban_do/<bộ>/), theo tên."""
    from kho import dinh_danh as dd
    k, _ = ket_noi()
    lg = logic(config.thu_muc_bo_ban_do(ma_bo)['DGN'])
    return _nho_tam(('dgn', lg), lambda: [x for x in k.liet_ke(lg)
                                          if x.kieu == dd.NHI_PHAN and dd.ten(x.duong_dan).lower().endswith('.dgn')])


def da_tao_bo(ma_bo):
    """BD.tao_bo vừa thêm bộ ma_bo (mã chưa có trong bo_ban_do.json) trên kho: thư mục .dgn của bộ chỉ có khi tải .dgn đầu tiên lên
    (tai_len_dgn bỏ nhớ phần này) → nhớ danh sách .dgn rỗng, không dò thư mục chưa có (3–4 lời gọi tìm kiếm ngay lượt Tạo bộ). Máy
    khác tải .dgn vào bộ này thì thấy sau tối đa NHO_GIAY giây như mọi danh sách."""
    lg = logic(config.thu_muc_bo_ban_do(ma_bo)['DGN'])
    with _khoa:
        _nho.setdefault(('dgn', lg), (time.monotonic() + NHO_GIAY, None, [], False))


def sua_bo_ban_do(ham):
    """Sửa ban_do/bo_ban_do.json trên kho: đọc bản mới nhất (không dùng bản nhớ), ham(cấu hình) sửa tại chỗ, ghi lại kèm kiểm phiên
    bản — có người ghi xen giữa thì đọc lại và làm lại, nên hai người cùng sửa không đè mất của nhau. Ghi xong đặt thẳng bản vừa ghi
    (file + phiên bản mới) vào nhớ của ban_do_kho thay vì xóa nhớ rồi đọc lại cả cây (trước 29/10/2026: Tạo bộ 40 lời gọi).
    → (cấu hình mới, giá trị ham trả)."""
    from kho.loi import KhoXungDot
    k, _ = ket_noi()
    goc = logic(config.BAN_DO_DIR)
    p = f'{goc}/{config.BAN_DO_BO_FILE}'
    for lan in range(3):
        t = k.thong_tin(p)
        try:
            d = json.loads(k.dr.doc_noi_dung(t.id)) if t else {}
        except ValueError:
            d = {}
        cfg = config.bo_ban_do_tu(d, list(ban_do_kho()[1]))
        kq = ham(cfg)
        try:
            moi = k.ghi_bytes(p, json.dumps(cfg, ensure_ascii=False, indent=2).encode('utf-8'),
                              neu_phien_ban=t.phien_ban if t else 'moi')
            break
        except KhoXungDot:
            if lan == 2:
                raise
    _dat_ban_do(goc, moi, cfg)
    return cfg, kq


def _dat_ban_do(goc, tep, cfg):
    """Cập nhật lạc quan sau khi chính máy này ghi bo_ban_do.json (tep: TepKho vừa ghi): mục ('ban_do', goc) nhận file mới (giữ danh
    sách tờ và hạn nhớ), mục ('bo_ban_do', ID) nhận cấu hình vừa ghi theo phiên bản mới. Lần đọc ban_do/ đang dở (tab khác) không ghi
    bản cũ đè lên (_bo). link(ban_do/) đang nhớ "chưa có" (địa bàn mới: lần ghi này vừa tạo thư mục) thì bỏ — nút "Mở ban_do/ trên
    Drive" hiện ngay (rà soát RV-3 của Đợt A); đã có URL thì giữ (ID thư mục không đổi)."""
    khoa_ds, khoa_cfg, khoa_link = ('ban_do', goc), ('bo_ban_do', tep.id), ('link', goc)
    with _khoa:
        cu = _nho.get(khoa_ds)
        bo_link = khoa_link in _nho and _nho[khoa_link][2] is None
    _bo(lambda k: k in (khoa_ds, khoa_cfg) or (bo_link and k == khoa_link))
    with _khoa:
        if cu is not None:
            _nho[khoa_ds] = (cu[0], cu[1], (tep, cu[2][1]), cu[3])
        _nho[khoa_cfg] = (time.monotonic() + 24 * 3600, tep.phien_ban, copy.deepcopy(cfg), False)


def doc_json(file_id):
    """JSON trên kho (tờ bản đồ…) theo ID vào bộ nhớ — bên gọi nhớ theo (ID, phiên bản)."""
    k, _ = ket_noi()
    return json.loads(k.dr.doc_noi_dung(file_id))


@_an_toan(None)
def tep_phan_loai(ma):
    """TepKho kết quả Bước 1 (PHAN_LOAI_DAT — Google Sheet) của phiên ma trên kho, hoặc None."""
    return (((_phien_kho().get(_khoa_phien(ma)) or {}).get('con') or {}).get('phan_loai') or {}).get(config.PHAN_LOAI_FILE)


def doc_bang(file_id, kieu):
    """Nội dung xlsx của một bảng trên kho vào bộ nhớ: Google Sheet thì xuất ra xlsx (files.export, Drive giới hạn 10 MB), file .xlsx
    thì tải nguyên."""
    from kho import dinh_danh as dd
    k, _ = ket_noi()
    return k.dr.doc_noi_dung(file_id, xuat_mime=dd.MIME_XLSX if kieu == dd.SHEET else None)


# ---------------------------------------------------------------- tải kết quả về trình duyệt
def tai_ve(lg):
    """(tên file, hàm đọc) cho nút ⬇ Tải về kết quả trên kho ở trang Chạy bước. Hàm chỉ chạy khi người dùng bấm và đọc thẳng vào RAM
    bằng Kho.doc_bytes (Google Sheet xuất xlsx), không ghi đĩa. File → chính file đó; thư mục (bieu_mau/, bao_cao/) →
    <phiên>_<thư mục>.zip nén trong RAM mọi file bên dưới, trừ thư mục con '_…' (đơn cũ _cu_<giờ>/, _xlsx_cu/) và bản xem Google
    Sheet <tên>_xem.xlsx của báo cáo. Tên đoán theo đuôi như la_thu_muc nên vẽ nút không phải hỏi kho."""
    from kho import dinh_danh as dd
    if not la_thu_muc(lg):
        return dd.ten(lg), lambda: ket_noi()[0].doc_bytes(lg)

    def nen():
        k, _ = ket_noi()
        bo = io.BytesIO()
        with zipfile.ZipFile(bo, 'w', zipfile.ZIP_DEFLATED) as z:
            for t in k.liet_ke(lg, de_quy=True):
                ten = t.duong_dan[len(lg) + 1:]
                if (t.kieu == dd.THU_MUC or any(x.startswith('_') for x in ten.split('/')[:-1])
                        or (t.kieu == dd.SHEET and ten.endswith('_xem.xlsx'))):
                    continue
                z.writestr(ten, k.doc_bytes(t.duong_dan))
        return bo.getvalue()
    return f'{dd.ten(dd.cha(lg))}_{dd.ten(lg)}.zip', nen


def bo_vung_tam(dong):
    """Dòng log của script chạy qua bộ chạy kho: đường dẫn trong vùng tạm (<gốc vùng tạm>\\<máy>\\<job>\\data\\<tỉnh>\\…, đã xóa sau
    khi đẩy lên) → đường dẫn trên kho như dòng "Kết quả trên kho" của trang Chạy bước; phần còn lại (số đơn, số dòng) giữ nguyên.
    Đường dẫn cắt ở khoảng trắng đầu tiên."""
    from kho import vung_tam
    return re.sub(re.escape(str(vung_tam.goc_vung_tam())) + r'[\\/][^\\/\s]+[\\/]data[\\/](\S+)',
                  lambda m: '`' + m.group(1).replace('\\', '/') + '`', dong, flags=re.IGNORECASE)


# ---------------------------------------------------------------- tải lên từ trình duyệt
def bo_file_tai_len(tep):
    """Bỏ các file vừa tải lên (UploadedFile của st.file_uploader) khỏi bộ nhớ Streamlit khi đã dùng xong: MemoryUploadedFileManager giữ
    bytes tới khi đóng tab — trình duyệt chỉ báo xóa khi bấm ✕, không khi khung tải lên đổi key (rà soát T9-204: ZIP vài trăm MB tải
    nhiều lần trong ngày làm tiến trình Streamlit phình vài GB). Làm như streamlit/elements/widgets/chat.py; API nội bộ nên lỗi thì bỏ qua."""
    try:
        from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager
        from streamlit.runtime.scriptrunner_utils.script_run_context import get_script_run_ctx
        ctx = get_script_run_ctx()
        if ctx is not None and isinstance(ctx.uploaded_file_mgr, MemoryUploadedFileManager):
            for f in tep:
                ctx.uploaded_file_mgr.remove_file(session_id=ctx.session_id, file_id=f.file_id)
    except Exception:
        pass


def _da_co_theo_khoa(k, goc, de_quy=True):
    """{khóa so sánh (dinh_danh.khoa_so_sanh — không phân biệt hoa/thường): đường dẫn trên kho} của file / thư mục dưới goc, một lượt
    liệt kê."""
    from kho import dinh_danh as dd
    return {dd.khoa_so_sanh(x.duong_dan): x.duong_dan for x in k.liet_ke(goc, de_quy=de_quy)}


def _theo_ten_da_co(p, da_co):
    """Kho phân biệt hoa/thường, vùng tạm Windows của bộ chạy thì không: hai tên chỉ khác hoa/thường kéo về sẽ đè nhau (rà soát T7-105,
    trước 29/10/2026 'HS1-GCN.pdf' rồi 'hs1-GCN.pdf' thành hai file). Thư mục chỉ khác hoa/thường với thư mục đã có → dùng đúng tên đã
    có; file chỉ khác hoa/thường với file đã có → từ chối. → (đường dẫn, ghi chú | '')."""
    from kho import dinh_danh as dd
    phan = p.split('/')
    for i in range(1, len(phan)):
        cu = da_co.get(dd.khoa_so_sanh('/'.join(phan[:i])))
        if cu:
            phan[:i] = cu.split('/')
    p = '/'.join(phan)
    cu = da_co.get(dd.khoa_so_sanh(p))
    if cu and cu != p:
        return p, f'đã có {dd.ten(cu)} trên kho (chỉ khác hoa/thường) — dùng đúng tên cũ hoặc đổi tên rồi tải lại'
    return p, ''


def _nho_da_co(p, da_co):
    """Thêm p (và thư mục cha) vào da_co sau khi tải lên: file sau trong cùng lần tải cũng được so."""
    from kho import dinh_danh as dd
    phan = p.split('/')
    for i in range(1, len(phan) + 1):
        da_co.setdefault(dd.khoa_so_sanh('/'.join(phan[:i])), '/'.join(phan[:i]))


def _day(k, ten, nd, p, ghi_de=False):
    """Ghi nd (bytes) lên đường dẫn logic p qua file tạm cùng tên (Drive nhận đúng loại file, không phải octet-stream); không đè trừ
    khi ghi_de (thay nội dung, giữ ID và lịch sử phiên bản)."""
    from kho.loi import KhoXungDot
    with tempfile.TemporaryDirectory(prefix='gtdd_tai_len_') as d:
        f = Path(d) / Path(ten).name
        f.write_bytes(nd)
        try:
            k.tai_len(f, p, neu_phien_ban=None if ghi_de else 'moi')
        except KhoXungDot:
            return 'đã có file cùng tên trên kho — đổi tên rồi tải lại (không đè)'
    return ''


def _chan_kho_day(k, tep):
    """Kho ≥ 95 % (dung_luong.chan_day, cùng câu với bộ chạy) → câu báo, không tải file nào lên (rà soát T3-106, người dùng chốt
    29/10/2026: chặn cả nút tải lên); còn chỗ → ''. tep: [(tên, bytes)] sắp tải (tính cả phần này)."""
    from kho import dung_luong
    chan = dung_luong.chan_day(k, sum(len(nd) for _, nd in tep))
    return f'{chan}; chưa tải file nào lên — quản trị dọn xong thì tải lại' if chan else ''


def tai_len_excel(tep):
    """[(tên, bytes)] → dau_vao/excel/ của địa bàn trên kho. → [(tên, đường dẫn logic | None, ghi chú)]. Kho ≥ 95 % → KhoLoi."""
    from kho.loi import KhoLoi
    k, _ = ket_noi()
    if chan := _chan_kho_day(k, tep):
        raise KhoLoi(chan)
    goc, out = logic(config.INPUT_EXCEL), []
    da_co = _da_co_theo_khoa(k, goc)
    for ten, nd in tep:
        ten = _ten_tep(ten)
        p, ghi_chu = _theo_ten_da_co(f'{goc}/{ten}', da_co)
        ghi_chu = ghi_chu or _day(k, ten, nd, p)
        if not ghi_chu:
            _nho_da_co(p, da_co)
        out.append((ten, None if ghi_chu else p, ghi_chu))
    lam_moi(('con', goc))
    return out


def tai_len_bao_cao_ngay(nd):
    """Mẫu BÁO CÁO HẰNG NGÀY (.xlsx) từ trình duyệt → <địa bàn>/bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx trên kho (đã có thì thay nội dung,
    giữ ID). → ghi chú lỗi hoặc '' (kho ≥ 95 %: câu chặn, không tải)."""
    k, _ = ket_noi()
    ghi_chu = (_chan_kho_day(k, [(config.BAO_CAO_NGAY_FILE, nd)])
               or _day(k, config.BAO_CAO_NGAY_FILE, nd, logic(config.BAO_CAO_NGAY_PATH), ghi_de=True))
    lam_moi(('bao_cao_ngay',), ('link',))
    return ghi_chu


def tai_len_ho_so(don_vi, tep):
    """[(tên, bytes)] → dau_vao/ho_so_quet/<đơn vị>/<Mã>/ trên kho (OCR theo đơn vị, 29/10/2026 — tải thêm bao nhiêu lần cũng vào đây).
    Tên có thể kèm đường dẫn tương đối (tải cả thư mục bằng st.file_uploader(accept_multiple_files="directory"): UploadedFile.name là
    '<thư mục đã chọn>/…/<file>'): PDF tên đúng cú pháp (<Mã> - GCN.pdf / <Mã> - GT.pdf, có hậu tố ghi chú) hay file chỉ tên loại
    (GCN*.pdf / GT*.pdf) trong thư mục <Mã>/ vào thẳng <đơn vị>/<Mã>/<tên đầy đủ> (ingest.dich_tai_len — khỏi sắp xếp lại); ZIP được
    kiểm (ingest.check_zip) và mở trong bộ nhớ, từng PDF bên trong theo cùng quy tắc; tên sai bị từ chối kèm lý do. Thư mục đơn vị /
    hồ sơ chỉ khác hoa/thường với cái đã có → dùng cái đã có; file chỉ khác hoa/thường với file đã có → từ chối (_theo_ten_da_co); đã
    có file cùng tên → không đè (cùng nội dung thì báo đã có). Thư mục đơn vị / hồ sơ dùng chung nhiều lần, nhiều máy: tạo-đua (Kho).
    → [(tên hiện, đường dẫn logic | None, ghi chú)]. Tên đơn vị không hợp lệ → ValueError; kho ≥ 95 % → KhoLoi."""
    import hashlib
    from kho import dinh_danh as dd
    from kho.loi import KhoLoi
    from ocr import ingest
    don_vi = config.ten_don_vi(don_vi)
    if config.loi_don_vi(don_vi):
        raise ValueError(config.loi_don_vi(don_vi))
    k, _ = ket_noi()
    if chan := _chan_kho_day(k, tep):
        raise KhoLoi(chan)
    goc_cha, out = logic(config.INPUT_HO_SO), []
    da_co = _da_co_theo_khoa(k, goc_cha, de_quy=False)   # đơn vị chỉ khác hoa/thường với thư mục đã có → dùng thư mục đã có
    goc = f'{goc_cha}/{dd.ten(da_co.get(dd.khoa_so_sanh(f"{goc_cha}/{dd.chuan_duong_dan(don_vi)}"), don_vi))}'
    ds = k.liet_ke(goc, de_quy=True)
    md5 = {x.duong_dan: x.md5 for x in ds}
    da_co.update({dd.khoa_so_sanh(x.duong_dan): x.duong_dan for x in ds})
    for ten, dich, ly_do, nd in ingest.tep_tai_len(tep):
        if not dich:
            out.append((ten, None, ly_do))
            continue
        try:
            p, ghi_chu = _theo_ten_da_co(dd.chuan_duong_dan(f'{goc}/{dich}'), da_co)
        except ValueError as e:
            out.append((ten, None, f'tên không dùng được trên kho: {e}'))
            continue
        if not ghi_chu and p in md5 and md5[p]:
            ghi_chu = ('đã có file này trên kho (cùng nội dung) — bỏ qua' if md5[p] == hashlib.md5(nd).hexdigest()
                       else 'đã có file cùng tên KHÁC nội dung trên kho — không đè; đổi tên (hậu tố ghi chú, ví dụ "_2") rồi tải lại')
        ghi_chu = ghi_chu or _day(k, dd.ten(p), nd, p)
        if not ghi_chu:
            _nho_da_co(p, da_co)
            md5[p] = hashlib.md5(nd).hexdigest()         # file sau trong cùng lần tải trùng đích: báo cùng / khác nội dung như trên
        out.append((ten, None if ghi_chu else p, ghi_chu))
    lam_moi(('con', goc_cha), ('con2', goc_cha), ('cay',), ('don_vi',))
    return out


@_an_toan(None)
def tinh_trang_don_vi(don_vi):
    """Như config.tinh_trang_don_vi cho đơn vị trên kho: hồ sơ trong dau_vao/ho_so_quet/<đơn vị>/ và phần chưa OCR (đối chiếu mọi phiên
    — config.ho_so_da_ocr, vài lượt liệt kê theo lô), nhớ NHO_GIAY giây; tải lên / việc chạy xong bỏ nhớ. Lỗi kho → None."""
    k, _ = ket_noi()
    don_vi = config.ten_don_vi(don_vi)
    return _nho_tam(('don_vi', config.DIA_BAN, don_vi), lambda: config.tinh_trang_don_vi(don_vi, kho=k))


def tai_len_dgn(ma_bo, tep, tien_do=None):
    """[(tên, bytes)] → dau_vao/ban_do/<bộ>/ trên kho; cùng tên thì thay file cũ. tien_do(i, n, tên) gọi trước khi tải file thứ i (từ 0).
    → [(tên, đường dẫn logic | None, ghi chú)]. Kho ≥ 95 % → KhoLoi."""
    from kho.loi import KhoLoi
    k, _ = ket_noi()
    if chan := _chan_kho_day(k, tep):
        raise KhoLoi(chan)
    goc, out = logic(config.thu_muc_bo_ban_do(ma_bo)['DGN']), []
    da_co = _da_co_theo_khoa(k, goc)
    for i, (ten, nd) in enumerate(tep):
        ten = _ten_tep(ten)
        if tien_do:
            tien_do(i, len(tep), ten)
        if not ten.lower().endswith('.dgn'):
            out.append((ten, None, 'chỉ nhận file .dgn'))
            continue
        p, ghi_chu = _theo_ten_da_co(f'{goc}/{ten}', da_co)
        ghi_chu = ghi_chu or _day(k, ten, nd, p, ghi_de=True)
        if not ghi_chu:
            _nho_da_co(p, da_co)
        out.append((ten, None if ghi_chu else p, ghi_chu))
    lam_moi(('dgn', goc))
    return out


# ---------------------------------------------------------------- "Sẵn sàng?" của trang Chạy bước
def readiness(stage, luong=None):
    """Như commands.readiness nhưng xét trên kho: đăng nhập, quyền với địa bàn, đầu vào / phiên trên kho → [(đạt, thông điệp)]."""
    from kho.loi import KhoLoi
    try:
        k, _ = ket_noi()
    except KhoLoi as e:
        return [(False, f'Chưa đăng nhập kho Drive — bấm "Đăng nhập Google" ở thanh bên ({e})')]
    out = [(True, f'Kho Drive: đăng nhập {k.ai.email}')]
    quyen = {d: sua for d, sua, _ in ds_dia_ban()}
    if config.DIA_BAN not in quyen:
        out.append((False, f'Gmail này chưa được chia sẻ địa bàn {config.DIA_BAN} — nhờ quản trị cấp quyền'))
    elif not quyen[config.DIA_BAN]:
        out.append((False, f'Chỉ có quyền xem địa bàn {config.DIA_BAN} — không chạy bước được'))
    if stage == 1 or (stage == 0 and luong != 'ocr'):
        raw = ds_excel()
        out.append((bool(raw), f'Excel trên kho (dau_vao/excel): {len(raw)} file' if raw else 'Chưa có Excel trong dau_vao/excel/ trên kho — tải lên ở ô bên trái'))
    runs = [m for m, i in ds_phien() if i['phan_loai']]
    if stage == 2:
        out.append((bool(runs), f'Kết quả Bước 1 mới nhất: mã phiên {runs[0]}' if runs else 'Chưa chạy Bước 1 lần nào'))
        out.append((True, 'Sổ theo dõi đã có trên kho → sẽ cập nhật, giữ dữ liệu nhập tay' if co_so_theo_doi() else 'Chưa có sổ → sẽ tạo mới'))
    if stage == 3:
        out.append((co_so_theo_doi(), 'Có sổ theo dõi trên kho' if co_so_theo_doi() else 'Chưa có sổ theo dõi (chạy Bước 2)'))
    if stage == 4 or (stage == 0 and luong == 'ocr'):
        n_pdf = dem_pdf(config.INPUT_HO_SO) if config.INPUT_HO_SO else 0
        out.append((n_pdf > 0 or len(ds_nguon_ho_so()) > 1, f'{n_pdf} PDF trên kho (dau_vao/ho_so_quet)' if n_pdf
                    else 'Chưa có PDF/ZIP trong dau_vao/ho_so_quet/ trên kho — tải lên ở ô bên trái'))
        from core import commands
        out.append(commands.dong_model_ocr())
    if stage == 4:
        out.append((True, 'Bộ chuẩn để chấm trên kho: chuan/bo_chuan.json' if co_bo_chuan()
                    else 'Chưa có bộ chuẩn chuan/bo_chuan.json trên kho (chỉ cần khi chấm điểm)'))
    if stage == 5:
        done = [m for m, i in ds_phien() if i['ocr_xong']]
        out.append((bool(done), f'Phiên OCR đã tổng hợp xong: {", ".join(done[:3])}' if done else 'Chưa có phiên OCR (Bước 4) nào xong'))
    return out


# ---------------------------------------------------------------- thanh bên
def tom_tat():
    """Số liệu khối Kho Drive ở thanh bên: Gmail, dung lượng của mình và của kho (bản ghi máy quản trị — 'kho_hong' True khi bản ghi có
    mà không đọc được), file của mình chờ kho nhận sở hữu, khóa máy này đang giữ; cộng lần chạy chưa đẩy xong trên máy (vùng tạm, đọc
    mỗi lượt) — trừ lần chạy còn sống (VungTam.dang_song: đang chạy từ giao diện hay ở dòng lệnh, ví dụ Bước 4 --tham-gia) vì chưa
    phải dở dang (rà soát T4-210). Nhớ kiểu nền NHO_THANH_BEN_GIAY giây: quá hạn thì trả bản cũ ngay và đọc lại ở luồng nền (số liệu
    chậm tối đa một chu kỳ), chỉ lần đầu (chưa có bản nào) đọc ngay; bốn nhánh độc lập (about · bản ghi dung lượng kho · file chờ
    chuyển · khóa) đọc song song trên kết nối dùng chung (trước 29/10/2026: 9 lời gọi tuần tự chặn mọi trang mỗi 30 s)."""
    from kho import dung_luong, khoa, so_huu, vung_tam
    from kho.loi import KhoLoi
    k, _ = ket_noi()

    def ban_ghi_kho():
        try:
            dl_kho = dung_luong.doc_ban_ghi_kho(k)
            return dl_kho, dl_kho is not None and dung_luong.ban_ghi_cu(dl_kho), False
        except dung_luong.BanGhiHong:      # bản ghi lạ dạng (máy quản trị chạy bản mã khác, sửa tay, file cụt): báo, không vỡ thanh bên
            return None, False, True
        except KhoLoi:
            return None, False, False

    def doc():
        ten = ('kho_ui_nen_' if threading.current_thread().name.startswith('kho_ui_nen') else 'kho_ui_') + 'song_song'
        with ThreadPoolExecutor(max_workers=4, thread_name_prefix=ten) as ex:
            ca_nhan, bg = ex.submit(dung_luong.doc, k.dr), ex.submit(ban_ghi_kho)
            cho, kh = ex.submit(so_huu.cua_toi_trong_kho, k.dr, fields='id'), ex.submit(khoa.khoa_cua_may, k)
            dl_kho, kho_cu, hong = bg.result()
            return {'ca_nhan': ca_nhan.result(), 'kho': dl_kho, 'kho_cu': kho_cu, 'kho_hong': hong,
                    'cho_chuyen': len(cho.result()), 'khoa': kh.result()}
    out = dict(_nho_tam(('tom_tat', k.ai.email), doc, giay=NHO_THANH_BEN_GIAY, nen=True))
    out['email'], out['vung_tam'] = k.ai.email, [v for v in vung_tam.con_sot() if not v.dang_song()]
    return out


def _mo_dang_nhap():
    """Chạy kho_dang_nhap.py (mở trang đăng nhập Google trong trình duyệt của máy này, chờ người dùng xong) ở tiến trình riêng."""
    return subprocess.Popen([paths.PYTHON, '-X', 'utf8', str(paths.SCRIPTS / 'kho_dang_nhap.py')], cwd=str(paths.ROOT),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                            env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})


def _bat_dau_dang_nhap():
    """Bấm Đăng nhập Google / Đăng nhập lại: mở tiến trình đăng nhập nếu chưa có tiến trình nào đang chờ (hai tab bấm gần nhau chỉ
    mở một)."""
    import streamlit as st
    with _khoa:
        p = _dang_nhap.get('p')
        if p is None or p.poll() is not None:
            _dang_nhap['p'] = _mo_dang_nhap()
    st.session_state.pop(DANG_NHAP_KQ, None)


def thanh_dung_luong(st, nhan, dl):
    """Thanh dung lượng (progress) hoặc một dòng khi không giới hạn — thanh bên và trang Quản trị kho."""
    from kho import dung_luong
    if dl.gioi_han:
        st.progress(min(1.0, dl.ty_le), text=f'{nhan}: {dung_luong.gb(dl.da_dung)} / {dung_luong.gb(dl.gioi_han)}')
    else:
        st.caption(f'{nhan}: {dung_luong.gb(dl.da_dung)} (không giới hạn)')


def ve_thanh_ben(runner):
    """Khối Kho Drive ở thanh bên (chỉ chế độ kho). → True nếu đã đăng nhập và đọc được kho (các trang làm việc được)."""
    import streamlit as st
    from kho import dung_luong, khoa, xac_thuc
    from kho.loi import KhoLoi
    st.markdown('**☁ Kho Drive**')
    dn = _dang_nhap.get('p')
    if dn is not None:
        if dn.poll() is None:
            st.info('Đang chờ bạn đăng nhập Google trong cửa sổ trình duyệt vừa mở…')

            @st.fragment(run_every=2)
            def _cho():
                if dn.poll() is not None:
                    st.rerun()
                if st.button('Hủy đăng nhập', key='kho_huy_dang_nhap'):
                    dn.kill()
                    st.rerun()
            _cho()
            return False
        with _khoa:                                   # tab khác có thể đang làm đúng việc này — chỉ một phiên đọc kết quả
            if _dang_nhap.get('p') is dn:
                ra = (dn.communicate()[0] or '').strip()
                _dang_nhap.pop('p')
                st.session_state[DANG_NHAP_KQ] = (dn.returncode, ra)    # cả output: dòng '✗ …' hoặc Chi tiết khi lỗi chương trình
        lam_moi()
    ma, ra = st.session_state.get(DANG_NHAP_KQ) or (None, '')
    if ma not in (None, 0):
        # Câu cho người vận hành là dòng '✗ …' của kho_dang_nhap.py; không có (lỗi Python lúc khởi động script) thì không in dòng
        # traceback tiếng Anh mà nói lỗi chương trình, toàn bộ output gập trong Chi tiết
        dong = next((x.strip()[1:].strip() for x in reversed(ra.splitlines()) if x.strip().startswith('✗')), None)
        if dong:
            st.error(f'Đăng nhập không xong: {dong}')
        elif not ra:
            st.error('Đăng nhập không xong: đã hủy — bấm "Đăng nhập Google" để làm lại.')
        else:
            st.error('Đăng nhập không xong: lỗi chương trình — bấm "Đăng nhập Google" lại; vẫn lỗi thì gửi phần Chi tiết bên dưới cho '
                     'quản trị.')
            with st.expander('Chi tiết'):
                st.code(ra, language=None)
    if not xac_thuc.co_token('nguoi'):
        st.warning('Máy này chưa đăng nhập Gmail của bạn.')
        if st.button('Đăng nhập Google', type='primary', key='kho_dang_nhap_nut', width='stretch',
                     help='Mở trang đăng nhập Google trong trình duyệt; mật khẩu chỉ gõ trên trang của Google'):
            _bat_dau_dang_nhap()
            st.rerun()
        return False
    try:
        tt = tom_tat()
    except KhoLoi as e:
        st.error(f'Kho Drive: {e}')
        if st.button('Đăng nhập lại', key='kho_dang_nhap_lai', width='stretch', help='Đăng nhập hết hạn (app đang ở chế độ thử: 7 ngày)'):
            _bat_dau_dang_nhap()
            st.rerun()
        return False
    c1, c2 = st.columns([5, 1], vertical_alignment='center')
    c1.caption(f'Gmail: **{tt["email"]}**')
    if c2.button('', icon=':material/logout:', key='kho_dang_xuat', disabled=runner.is_running(),
                 help='Đăng xuất — bỏ đăng nhập Gmail này trên máy này'):
        xac_thuc.dang_xuat('nguoi')
        lam_moi()
        st.rerun()
    thanh_dung_luong(st, 'Gmail của bạn', tt['ca_nhan'])
    if tt.get('kho_hong'):
        st.warning(f'Bản ghi dung lượng kho ({dung_luong.BAN_GHI_KHO}) không đọc được (máy quản trị chạy bản mã khác máy này, hoặc '
                   'file bị sửa tay) — báo quản trị ghi lại; các việc khác vẫn làm bình thường.')
    elif tt['kho'] is None:
        st.caption('Chưa có số liệu dung lượng kho (máy quản trị chưa chạy việc nền).')
    else:
        thanh_dung_luong(st, 'Kho', tt['kho'])
        muc, cau = dung_luong.danh_gia_kho(tt['kho'])
        if muc != dung_luong.OK:
            (st.error if muc == dung_luong.ERR else st.warning)(cau)
        if tt['kho_cu']:
            st.warning(f'Việc nền kho không cập nhật từ {gio_may(tt["kho"].luc) or tt["kho"].luc} — báo quản trị (file mới chưa về kho).')
    if tt['cho_chuyen']:
        st.caption(f'{tt["cho_chuyen"]} file của bạn chờ kho nhận sở hữu (việc nền máy quản trị nhận 10 phút/lần).')
    if tt['khoa']:
        with st.expander(f'Khóa máy này đang giữ ({len(tt["khoa"])})'):
            for x in tt['khoa']:
                st.caption(f'`{x.ten}` — hết hạn {gio_may(x.het_han) or x.het_han}')      # giờ Drive (UTC) → giờ máy
            if st.button('Giải phóng khóa của máy này', key='kho_giai_phong', disabled=runner.is_running(),
                         help='Sau khi bấm Dừng hoặc máy treo: bỏ khóa để người khác làm được ngay, khỏi chờ 10 phút'):
                try:
                    so = khoa.giai_phong_cua_may(ket_noi()[0])
                    con = len(khoa.khoa_cua_may(ket_noi()[0]))   # khóa của lần chạy còn sống trên máy này (dòng lệnh) được giữ lại
                except KhoLoi as e:                              # mất mạng / hết hạn đăng nhập giữa chừng: có thể đã bỏ được một phần
                    lam_moi(TOM_TAT)
                    st.error(f'Không giải phóng được khóa: {e} — kiểm mạng rồi bấm lại (khóa không bỏ được tự hết sau 10 phút).')
                else:
                    lam_moi(TOM_TAT)                             # lượt sau đọc ngay (không bản cũ): khóa vừa bỏ không hiện lại
                    st.toast(f'Đã giải phóng {so} khóa' + (f'; giữ {con} khóa của lần chạy đang chạy trên máy này' if con else ''),
                             icon='🔓')
                    st.rerun()
    if tt['vung_tam']:
        st.warning(f'{len(tt["vung_tam"])} lần chạy trên máy này chưa đẩy xong kết quả lên kho.')
        if st.button('⬆ Đẩy tiếp lên kho', key='kho_tiep_tuc', disabled=runner.is_running(), width='stretch'):
            from core import commands
            try:
                runner.start('Đẩy tiếp kết quả lên kho', 'chay_tren_kho.py', ['--tiep-tuc'], extra_env=commands.moi_truong_chay())
            except RuntimeError as e:                            # tab khác vừa chạy việc: câu 'Đang chạy: …' phải còn trên màn hình
                st.error(str(e))
            else:
                st.rerun()
    db = {d: i for d, _, i in ds_dia_ban()}.get(config.DIA_BAN)
    if db:
        st.link_button('Mở địa bàn trên Drive', f'https://drive.google.com/drive/folders/{db}', width='stretch')
    return True


# ---------------------------------------------------------------- trang Quản trị kho (chỉ máy quản trị, Kho của tài khoản kho)
def quan_tri_tom_tat():
    """Số liệu trang Quản trị kho (nhớ 30 s): 'email' tài khoản kho; 'dia_ban' mọi địa bàn trên kho (TepKho); 'cho_chuyen' file app tạo
    của mọi người chưa thuộc kho (so_huu.cho_chuyen); 'dung_luong' tài khoản kho đo trực tiếp; 'ban_ghi' _he_thong/dung_luong.json việc
    nền ghi lần cuối (None nếu chưa); 'siet_khoa_den' mốc siết khóa tiêu đề Sheet trong _he_thong/viec_nen.json; 'khoa' mọi khóa trên kho
    [(Khoa, còn hạn)]; 'yeu_cau_dia_ban' yêu cầu địa bàn mới đang chờ (yeu_cau_dia_ban_cho_quan_tri)."""
    import kho_nhan_so_huu as vn
    from kho import dung_luong, khoa, so_huu
    from kho.loi import KhoLoi
    kq = ket_noi_quan_tri()

    def doc():
        try:
            tt = json.loads(kq.doc_bytes(vn.TRANG_THAI)) if kq.thong_tin(vn.TRANG_THAI) else {}
        except (KhoLoi, ValueError):
            tt = {}
        try:
            ban_ghi = dung_luong.doc_ban_ghi_kho(kq)
        except (KhoLoi, ValueError, TypeError):
            ban_ghi = None
        return {'email': kq.ai.email, 'dia_ban': kq.liet_ke_dia_ban(), 'cho_chuyen': so_huu.cho_chuyen(kq.dr, kq.kho_email),
                'dung_luong': dung_luong.doc(kq.dr), 'ban_ghi': ban_ghi, 'siet_khoa_den': tt.get('siet_khoa_den'),
                'khoa': khoa.liet_ke_khoa(kq), 'yeu_cau_dia_ban': yeu_cau_dia_ban_cho_quan_tri()}
    return _nho_tam(('quan_tri_tom_tat',), doc, giay=30)


def quan_tri_quyen(dia_ban):
    """Ai có quyền gì với thư mục địa bàn trên kho (chia_se.liet_ke_quyen, nhớ 30 s) → [{'email', 'vai', 'loai', 'cho_nhan'}]."""
    from kho import chia_se
    kq = ket_noi_quan_tri()
    return _nho_tam(('quan_tri_quyen', dia_ban), lambda: chia_se.liet_ke_quyen(kq, dia_ban), giay=30)


def them_nguoi(dia_ban, email):
    """(Quản trị) Cấp trọn gói cho một Gmail trên địa bàn như kho_chia_se.py --them-nguoi: sửa địa bàn và _he_thong, xem templates và
    chuan → [(thư mục, vai)]. Email sai → ValueError; thư mục chung chưa có trên kho → KhoKhongCo."""
    from kho import chia_se
    goi = chia_se.them_nguoi(ket_noi_quan_tri(), email, [dia_ban])
    lam_moi(('quan_tri_quyen',), ('quan_tri_tom_tat',), ('dia_ban',))
    return goi


def thu_quyen(dia_ban, email, ca_chung=False):
    """(Quản trị) Bỏ quyền của email trên địa bàn (chia_se.thu_quyen); ca_chung=True bỏ cả ở các thư mục chung của gói người làm
    (_he_thong, templates, chuan — người nghỉ hẳn). → [(thư mục, có quyền riêng để bỏ)]; thư mục chung chưa có trên kho tính False."""
    from kho import chia_se
    from kho.loi import KhoKhongCo
    kq = ket_noi_quan_tri()
    out = [(dia_ban, chia_se.thu_quyen(kq, dia_ban, email))]
    if ca_chung:
        for p, _ in chia_se.GOI_NGUOI_LAM:
            try:
                out.append((p, chia_se.thu_quyen(kq, p, email)))
            except KhoKhongCo:
                out.append((p, False))
    lam_moi(('quan_tri_quyen',), ('quan_tri_tom_tat',), ('dia_ban',))
    return out


def don_khoa_het_han():
    """(Quản trị) Bỏ vào thùng rác các file khóa đã hết hạn mà tài khoản kho — và Gmail đang đăng nhập máy này, nếu khác — sở hữu
    (khoa.don_khoa_cua_minh, như bước dọn của việc nền nhưng không chờ 1 ngày). Khóa hết hạn của người khác chỉ máy họ bỏ được.
    → số khóa đã bỏ."""
    from kho import khoa
    k, kq = ket_noi()[0], ket_noi_quan_tri()
    so = khoa.don_khoa_cua_minh(kq)
    if kq is not k:
        so += khoa.don_khoa_cua_minh(k)
    lam_moi(('quan_tri_tom_tat',), TOM_TAT)
    return so
