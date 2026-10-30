"""
Lớp Kho: đọc/ghi theo ĐƯỜNG DẪN LOGIC (như dưới data/, ví dụ 'bac_ninh/viet_yen/dot/phien01/manifest.json') trong thư mục gốc
GTDD trên Drive của tài khoản kho, bằng tài khoản người đang đăng nhập. Backend là drive_rest.DriveRest (Drive thật) hoặc
kho_gia.DriveGia (bộ nhớ, cho test) — hai lớp cùng tên hàm.

- Dò đường dẫn từng cấp; ở mỗi cấp nhận file con bằng thuộc tính gp (dinh_danh), file chưa có gp (tải thẳng trên web) thì nhận
  theo tên. Trùng (máy khác tạo đua) → bản tạo sớm nhất thắng, bản thừa ghi vào self.trung (Bước 0 mục [3] báo:
  kiem_tra.ban_trung), không tự xóa.
- Điểm vào: người trong nhóm chỉ được chia sẻ thư mục địa bàn <tinh>/<phuong> và thư mục dùng chung (_he_thong, templates,
  chuan), không thấy thư mục gốc lẫn thư mục tỉnh — nên các thư mục đó mang thuộc tính gv = đường dẫn logic của chính nó (địa
  bàn thêm gl = 'dia_ban') và được tìm thẳng bằng thuộc tính, không đi từ gốc xuống.
- Tạo thư mục an toàn khi hai máy tạo cùng lúc: tạo bằng ID dựng sẵn, chờ chỉ mục tìm kiếm, liệt kê lại (chỉ mục chưa kịp có
  thư mục của mình thì vẫn tính nó); thua thì bỏ thư mục rỗng của mình vào thùng rác và dùng thư mục thắng.
- ID thư mục đã nhớ quá NHO_THU_MUC giây (trừ gốc, điểm vào) được kiểm lại cha / thùng rác (một files.get mỗi cấp) trước khi dùng:
  máy khác dời cây (--ghi-de dời ho_so/ vào _cu_/) thì kết nối sống lâu (giao diện, --tham-gia) không đọc / ghi vào cây đã dời.
  quen_thu_muc(p) bắt kiểm lại ngay (dieu_phoi: sau mỗi vòng nhận việc, đầu tổng hợp; nút Làm mới của giao diện chưa gọi).
- Bớt lời gọi (Đợt A hiệu năng, 29/10/2026 — docs/kho-drive.md mục 5.9): Kho mở bằng mo_kho dùng chung bộ nhớ ID (SoNho) với mọi
  Kho cùng gốc + Gmail trong tiến trình; một lượt ghi (LuotDo) nhớ thứ vừa dò không thấy để tạo thẳng, khỏi dò lại; anh_chup liệt
  kê một lượt các thư mục trên đường tới nhiều file (dong_bo.day); thư mục tên ngẫu nhiên (tao_thu_muc ten_duy_nhat) và con của thư
  mục lượt này vừa tạo trong phạm vi độc quyền của bước đang giữ khóa (LuotDo.tao_thang) tạo thẳng, không chờ chỉ mục. Dò nội bộ
  chỉ lấy vài trường (TRUONG_DO, TRUONG_KIEM).
- neu_phien_ban: chỉ ghi/bỏ khi file trên Drive còn đúng phiên bản đã đọc ('moi' = chỉ khi chưa có). Drive không có
  compare-and-swap nên đây là kiểm-rồi-làm, không nguyên tử — chống ghi đè thật sự nhờ khóa thuê (kho/khoa.py, giai đoạn 2).
  Drive tự tăng version vài giây sau khi tạo file dù không ai sửa (modifiedTime giữ nguyên, kiểm 26/10/2026): đừng so phiên bản
  lúc vừa tạo với phiên bản đọc lại sau đó.
- Không có xóa vĩnh viễn: bỏ chỉ bằng vao_thung_rac (chỉ chủ sở hữu file làm được).
"""

import hashlib
import threading
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import config
from kho import dinh_danh as dd
from kho.loi import KhoKhongCo, KhoKhongCoQuyen, KhoLechSha, KhoLoi, KhoLoiHttp, KhoXungDot

CHO_CHI_MUC = 1.5          # giây chờ Drive đưa thư mục vừa tạo vào kết quả tìm kiếm trước khi kiểm trùng
NHO_THU_MUC = 10           # giây tin ID thư mục đã nhớ; quá hạn thì kiểm lại cha / thùng rác trước khi dùng
_dong_ho = time.monotonic
TOI_DA_DOC_BYTES = 64 << 20
LO_CHA = 40                # thư mục cha mỗi truy vấn khi liệt kê cả cây (q ~2 KB)
LO_ID = 20                 # ID dựng sẵn xin Drive một lần (files.generateIds) thay vì một lời gọi cho mỗi file / thư mục mới
THU_MUC_CHUNG = ('_he_thong', 'templates', 'chuan', '_thu_nghiem')   # cấp 1, chia sẻ riêng ngoài các thư mục địa bàn
                                                                     # (_thu_nghiem: dữ liệu giả của kho_thu_song.py)
TRUONG_DO = 'id,name,mimeType,createdTime,properties'   # dò thư mục: chọn bản sớm nhất (createdTime, id), nhận theo tên / gp
TRUONG_KIEM = 'id,parents,trashed'                       # kiểm lại thư mục đã nhớ: máy khác dời / bỏ vào thùng rác chưa
_CHUA_DOC = object()                                     # tai_len(cu=…): bên gọi chưa đọc p — tự đọc


class SoNho:
    """Bộ nhớ đường dẫn logic → ID của Kho. Kho dựng thẳng (test nhiều "máy" trong một tiến trình) có bộ riêng; mo_kho lấy bộ dùng
    chung cho mọi Kho cùng gốc kho + Gmail trong tiến trình (so_nho_chung): bốn kết nối của giao diện, các luồng Bước 4 không dò
    lạnh lại cùng các thư mục. Kiểm lại sau NHO_THU_MUC giây giữ nguyên ở mỗi lần dùng (T3-202); quen_thu_muc / _quen của một Kho
    tác dụng cho cả bộ."""

    def __init__(self, goc_id):
        self.thu_muc = {'': goc_id}            # đường dẫn logic thư mục → ID (thư mục ít đổi; file luôn hỏi lại Drive)
        self.nho_luc = {}                      # đường dẫn logic thư mục → lúc biết / kiểm lại ID (đồng hồ _dong_ho)
        self.ten_hien_thi = {}                 # đường dẫn logic thư mục → tên hiển thị khi tạo ('bac_ninh' → 'Bắc Ninh')
        self.da_biet = {}                      # đường dẫn logic → ID đã gặp/vừa ghi: tìm kiếm của Drive chậm vài giây sau khi tạo
                                               # (Sheet vừa chuyển đổi không tìm thấy ngay, kiểm 26/10) nên đọc lại bằng ID


_SO_NHO_CHUNG = {}                             # (gốc kho, Gmail) → SoNho dùng chung trong tiến trình
_KHOA_SO_NHO = threading.Lock()


def so_nho_chung(goc_id, email):
    """SoNho dùng chung của (gốc kho, Gmail) trong tiến trình — ID thư mục chỉ đúng với tài khoản đã thấy nó."""
    with _KHOA_SO_NHO:
        return _SO_NHO_CHUNG.setdefault((goc_id, (email or '').casefold()), SoNho(goc_id))


class LuotDo:
    """Điều MỘT lượt ghi vừa biết, để khỏi hỏi lại Drive: một lời gọi tai_len / tao_sheet / sao_chep / di_chuyen, hoặc cả lượt đẩy
    của dong_bo.day (đang giữ khóa của bước).
      khong_co    đường dẫn vừa dò / vừa liệt kê thư mục cha mà không thấy → file: chưa có; thư mục: tạo thẳng theo giao thức
                  tạo-đua (tạo, chờ chỉ mục, liệt kê, sớm nhất thắng) — khỏi dò lại 2–3 truy vấn ngay sau lần dò trước
      da_liet_ke  thư mục vừa liệt kê con (anh_chup): file trong đó mà không thấy là chưa có
      vua_tao     thư mục chính lượt này tạo (thắng tạo-đua hoặc tạo thẳng)
      tao_thang   phạm vi chỉ bước đang giữ khóa này tạo thư mục (ke_hoach.KeHoach.doc_quyen): thư mục con của một thư mục trong
                  vua_tao nằm trong phạm vi được tạo thẳng — không chờ chỉ mục, không liệt kê kiểm trùng: máy khác muốn tạo đúng
                  thư mục con đó phải cùng giữ khóa của bước. Thư mục gốc của phạm vi (cha nằm ngoài) vẫn tạo-đua."""

    def __init__(self, tao_thang=()):
        self.khong_co, self.da_liet_ke, self.vua_tao = set(), set(), set()
        self.tao_thang = tuple(dd.chuan_duong_dan(x) for x in tao_thang)

    def tao_thang_duoc(self, p):
        cha = dd.cha(p)
        return cha in self.vua_tao and any(cha == x or cha.startswith(x + '/') for x in self.tao_thang)

    def chua_co(self, p):
        """File p (chưa từng ghi trong lượt — file lượt này ghi đã có ID đã biết) chắc chưa có theo điều lượt này vừa biết: vừa dò
        không thấy; thư mục cha do chính lượt này tạo (thắng tạo-đua: lúc tạo còn rỗng — thua thì thư mục của máy khác, dò như cũ);
        hoặc thư mục cha vừa liệt kê mà không có p — trừ tên logic '.xlsx' (Google Sheet tạo tay trên web, không có thuộc tính gn,
        liệt kê ra tên không đuôi): dò theo tên như cũ."""
        cha = dd.cha(p)
        if p in self.khong_co or cha in self.vua_tao:
            return True
        return cha in self.da_liet_ke and dd.ten_tren_drive(p, dd.SHEET) == dd.ten(p)


def la_dia_ban(p):
    phan = p.split('/')
    return len(phan) == 2 and phan[0] not in THU_MUC_CHUNG and not phan[0].startswith('_')


def la_diem_vao(p):
    """Thư mục được chia sẻ riêng cho người trong nhóm: địa bàn <tinh>/<phuong> hoặc thư mục dùng chung cấp 1."""
    return la_dia_ban(p) or p in THU_MUC_CHUNG


def tach_ten_hien_thi(s):
    """Tên người dùng gõ → (đường dẫn logic, tên hiển thị trên Drive hoặc None). 'Bắc Ninh/Cẩm Lý' → ('bac_ninh/cam_ly',
    'Bắc Ninh/Cẩm Lý'); 'bac_ninh/cam_ly' và thư mục dùng chung ('_he_thong'…) giữ nguyên, không có tên hiển thị riêng."""
    s = dd.chuan_duong_dan(s)
    if s in THU_MUC_CHUNG:
        return s, None
    logic = [config.chuan_hoa_ten(x) for x in s.split('/')]
    if not all(logic):
        raise ValueError(f'Tên thư mục không đổi được sang tên không dấu: {s!r}')
    logic = '/'.join(logic)
    return (logic, None) if logic == s else (logic, s)


@dataclass(frozen=True)
class NguoiLam:
    """Ai đang làm: tên máy, Gmail đang đăng nhập, mã job (nếu đang chạy một bước)."""
    may: str
    email: str
    viec: str | None = None


@dataclass(frozen=True)
class TepKho:
    duong_dan: str
    id: str
    kieu: str                  # dinh_danh.THU_MUC | NHI_PHAN | SHEET
    ten_drive: str
    kich_thuoc: int | None
    sha256: str | None         # chỉ file nhị phân
    md5: str | None
    phien_ban: int             # Drive `version`, tăng mỗi lần đổi
    sua_luc: str
    tao_luc: str
    thuoc_tinh: dict
    chu: str                   # Gmail chủ sở hữu
    cua_kho: bool              # đã thuộc tài khoản kho
    sua_duoc: bool             # người đang đăng nhập sửa được


def _sha256(nguon):
    if isinstance(nguon, (bytes, bytearray)):
        return hashlib.sha256(nguon).hexdigest()
    from kho.drive_rest import sha256_tep
    return sha256_tep(nguon)


def _ma_phien(p):
    phan = p.split('/')
    for i, x in enumerate(phan[:-1]):
        if x == 'dot':
            return phan[i + 1]
    return None


class Kho:
    def __init__(self, dr, goc_id, kho_email, ai, cho_chi_muc=CHO_CHI_MUC, ngu=time.sleep, so_nho=None):
        self.dr, self.goc_id, self.kho_email, self.ai = dr, goc_id, kho_email, ai
        self.cho_chi_muc, self.ngu = cho_chi_muc, ngu
        so_nho = so_nho if so_nho is not None else SoNho(goc_id)        # mo_kho: bộ dùng chung trong tiến trình (so_nho_chung)
        self._thu_muc, self._nho_luc = so_nho.thu_muc, so_nho.nho_luc   # ý nghĩa từng bộ: SoNho
        self._ten_hien_thi, self._da_biet = so_nho.ten_hien_thi, so_nho.da_biet
        self.trung = []                        # [(đường dẫn, [ID bản thừa])] gặp khi dò
        self._id_san = []                      # ID dựng sẵn chưa dùng (LO_ID một lần)

    # ---- nội bộ ----
    def _id_moi(self):
        """ID dựng sẵn cho file / thư mục mới, lấy từ lô xin trước (tải lên hàng nghìn file nhỏ đỡ một lời gọi mỗi file). Kho của giao
        diện dùng chung mọi phiên trình duyệt (luồng): lấy thẳng bằng pop() (nguyên tử), hết lô thì xin lô mới — trước 29/10/2026 kiểm
        rồi mới pop, hai tab cùng lấy ID cuối thì tab sau 'IndexError: pop from empty list' (rà soát T7-205)."""
        try:
            return self._id_san.pop()
        except IndexError:
            self._id_san = list(self.dr.generate_ids(LO_ID))
            return self._id_san.pop()

    def _tep(self, p, f):
        if not f.get('trashed'):
            self._da_biet[p] = f['id']
        owners = f.get('owners') or [{}]
        chu = owners[0].get('emailAddress') or ''
        return TepKho(duong_dan=p, id=f['id'], kieu=dd.kieu_tu_mime(f.get('mimeType')), ten_drive=f.get('name') or '',
                      kich_thuoc=int(f['size']) if f.get('size') not in (None, '') else None,
                      sha256=f.get('sha256Checksum'), md5=f.get('md5Checksum'), phien_ban=int(f.get('version') or 0),
                      sua_luc=f.get('modifiedTime') or '', tao_luc=f.get('createdTime') or '',
                      thuoc_tinh=dict(f.get('properties') or {}), chu=chu,
                      cua_kho=chu.casefold() == (self.kho_email or '').casefold(),
                      sua_duoc=bool((f.get('capabilities') or {}).get('canEdit')))

    def _thuoc_tinh(self, p, kieu):
        tt = dd.thuoc_tinh(p, kieu, ma_phien=_ma_phien(p), may=self.ai.may, viec=self.ai.viec,
                           luc=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
        ten_logic = dd.ten(p)
        if len(ten_logic.encode('utf-8')) + 2 <= dd.TOI_DA_THUOC_TINH:
            tt['gn'] = ten_logic               # tên logic (Sheet 'ra_soat' ↔ 'ra_soat.xlsx') để liệt kê ra đúng đường dẫn
        if kieu == dd.THU_MUC and la_diem_vao(p):
            tt['gv'] = dd.cat_byte(p, dd.TOI_DA_THUOC_TINH - 2)
            if la_dia_ban(p):
                tt['gl'] = 'dia_ban'
        return tt

    def _tim_diem_vao(self, p):
        q = (f"properties has {{ key='gv' and value='{dd.thoat_truy_van(p)}' }} and mimeType = '{dd.MIME_THU_MUC}' "
             'and trashed = false')
        chinh, thua = dd.chon_ban_chinh(self.dr.files_list(q, fields=TRUONG_DO))
        if thua:
            self.trung.append((p, [f['id'] for f in thua]))
        return chinh

    def _ten_logic(self, f):
        """Tên logic của file trên kho (thuộc tính gn, không có thì tên Drive) dạng NFC — file tải tay lên web có thể mang tên gõ dấu rời."""
        return unicodedata.normalize('NFC', (f.get('properties') or {}).get('gn') or f.get('name') or '')

    def _tim_con(self, cha_id, p, truong=None):
        """File/thư mục con có đường dẫn logic p ngay dưới cha_id, hoặc None. truong: chỉ lấy các trường này (dò thư mục: TRUONG_DO);
        None = đủ trường của TepKho."""
        kw = {'fields': truong} if truong else {}
        ds = self.dr.files_list(dd.truy_van_theo_gp(cha_id, p), **kw)
        if not ds:                                       # chưa có gp: tải thẳng trên web → nhận theo tên
            # Hỏi cả tên dạng NFC lẫn NFD: file đặt tên bằng dấu tổ hợp trên web vẫn được nhận, không bị tải lại thành bản trùng;
            # một file không nhận hai lần nếu Drive coi hai dạng là một
            ten_ung_vien = {unicodedata.normalize(dang, t) for t in (dd.ten(p), dd.ten_tren_drive(p, dd.SHEET)) for dang in ('NFC', 'NFD')}
            da_thay = set()
            for t in sorted(ten_ung_vien):
                q = f"'{dd.thoat_truy_van(cha_id)}' in parents and name = '{dd.thoat_truy_van(t)}' and trashed = false"
                for f in self.dr.files_list(q, **kw):
                    if 'gp' not in (f.get('properties') or {}) and f['id'] not in da_thay:
                        da_thay.add(f['id'])
                        ds.append(f)
        if not ds and len(p.split('/')) <= 2 and config.chuan_hoa_ten(dd.ten(p)) == dd.ten(p):
            # Thư mục tỉnh/phường tạo tay trên web mang tên có dấu ("Bắc Ninh", "Cẩm Lý") ↔ tên logic không dấu (bac_ninh, cam_ly)
            q = f"'{dd.thoat_truy_van(cha_id)}' in parents and mimeType = '{dd.MIME_THU_MUC}' and trashed = false"
            ds = [f for f in self.dr.files_list(q, **kw) if 'gp' not in (f.get('properties') or {})
                  and config.chuan_hoa_ten(f.get('name') or '') == dd.ten(p)]
        chinh, thua = dd.chon_ban_chinh(ds)
        if thua:
            self.trung.append((p, [f['id'] for f in thua]))
        return chinh

    def _nho(self, p, fid):
        self._thu_muc[p] = fid
        self._nho_luc[p] = _dong_ho()

    def _con_dung_cho(self, fid, cha_id):
        """Thư mục fid còn ngay dưới cha_id và chưa vào thùng rác (máy khác chưa dời / bỏ) — một files.get (chỉ cha + thùng rác)."""
        try:
            f = self.dr.files_get(fid, fields=TRUONG_KIEM)
        except (KhoLoiHttp, KhoKhongCoQuyen):
            return False
        return bool(f) and not f.get('trashed') and cha_id in (f.get('parents') or [])

    def _id_thu_muc(self, p, tao=False, luot=None):
        """ID thư mục logic p ('' = gốc); chưa có → None, hoặc tạo cả chuỗi nếu tao=True. ID đã nhớ quá NHO_THU_MUC giây (trừ gốc,
        điểm vào) được kiểm lại cha / thùng rác trước khi dùng; sai (máy khác dời / bỏ) thì quên p và mọi thứ bên dưới rồi dò lại.
        luot (LuotDo): thư mục vừa dò không thấy trong lượt thì tạo thẳng (vẫn tạo-đua), khỏi dò lại; ghi lại thứ dò không thấy."""
        p = dd.chuan_duong_dan(p) if p else ''
        fid = self._thu_muc.get(p)                       # get: Kho / SoNho dùng chung nhiều luồng, kiểm-rồi-lấy có thể KeyError
        if fid is not None:
            if not p or la_diem_vao(p) or _dong_ho() - self._nho_luc.get(p, float('-inf')) < NHO_THU_MUC:
                return fid
            cha_id = self._id_thu_muc(dd.cha(p))
            if cha_id is not None and self._con_dung_cho(fid, cha_id):
                self._nho_luc[p] = _dong_ho()
                return fid
            self._quen(p)
        if luot is not None and p in luot.khong_co:      # vừa dò / liệt kê không thấy trong lượt này: khỏi dò lại
            if not tao:
                return None
            f = self._tao_thu_muc_dua(self._id_thu_muc(dd.cha(p), tao, luot), p, luot)
            self._nho(p, f['id'])
            return f['id']
        if la_diem_vao(p):
            f = self._tim_diem_vao(p)
            if f is not None:
                self._nho(p, f['id'])
                return f['id']
        cha_id = self._id_thu_muc(dd.cha(p), tao, luot)
        if cha_id is None:
            if luot is not None:
                luot.khong_co.add(p)
            return None
        f = self._tim_con(cha_id, p, TRUONG_DO)
        if f is None:
            if luot is not None:
                luot.khong_co.add(p)
            if not tao:
                return None
            f = self._tao_thu_muc_dua(cha_id, p, luot)
        elif dd.kieu_tu_mime(f.get('mimeType')) != dd.THU_MUC:
            raise KhoXungDot(f'"{p}" trên kho là file, không phải thư mục')
        self._nho(p, f['id'])
        return f['id']

    def _tao_thu_muc_dua(self, cha_id, p, luot=None):
        """Tạo thư mục p dưới cha_id an toàn khi máy khác tạo cùng lúc: tạo bằng ID dựng sẵn, chờ chỉ mục, liệt kê theo gp, bản sớm
        nhất thắng (bản của mình chưa vào chỉ mục vẫn được tính), thua thì bỏ bản của mình. luot.tao_thang_duoc(p) (con của thư mục
        lượt này vừa tạo, trong phạm vi độc quyền của bước đang giữ khóa) → tạo thẳng, không chờ, không liệt kê."""
        ten, tt = self._ten_hien_thi.get(p, dd.ten(p)), self._thuoc_tinh(p, dd.THU_MUC)
        if luot is not None and luot.tao_thang_duoc(p):
            f = self.dr.tao_thu_muc(ten, cha_id, tt, file_id=self._id_moi(), fields=TRUONG_DO)
            luot.vua_tao.add(p)
            return f
        moi = self.dr.tao_thu_muc(ten, cha_id, tt, file_id=self._id_moi(), fields=TRUONG_DO)
        if self.cho_chi_muc:
            self.ngu(self.cho_chi_muc)
        ds = self.dr.files_list(dd.truy_van_theo_gp(cha_id, p), fields=TRUONG_DO)
        if moi['id'] not in {f['id'] for f in ds}:       # chỉ mục chưa kịp có thư mục của mình: vẫn tính nó
            ds.append(moi)
        chinh, _ = dd.chon_ban_chinh(ds)
        if chinh['id'] != moi['id']:
            self.dr.vao_thung_rac(moi['id'])            # thư mục của mình vừa tạo, còn rỗng
        elif luot is not None:
            luot.vua_tao.add(p)                         # chỉ khi mình thắng: thua là có máy khác đang tạo trong cây này
        return chinh

    def nho_thu_muc(self, khac):
        """Nhận các ID thư mục Kho khac đã biết (luồng khác của cùng việc vừa liệt kê / tạo): tìm kiếm của Drive chậm vài giây sau khi
        tạo, tự dò lại có thể không thấy thư mục vừa tạo rồi tạo trùng."""
        self._thu_muc.update(khac._thu_muc)
        self._nho_luc.update(khac._nho_luc)

    def biet_thu_muc(self, p):
        """Đã nhớ ID thư mục logic p (vừa liệt kê / tạo) — không gọi Drive."""
        return (dd.chuan_duong_dan(p) if p else '') in self._thu_muc

    def quen_thu_muc(self, p=''):
        """Bắt kiểm lại (cha / thùng rác) mọi ID thư mục đã nhớ dưới p ('' = cả kho) ở lần dùng sau, không chờ hết NHO_THU_MUC — bên
        gọi biết máy khác có thể vừa dời cây (--tham-gia sau mỗi vòng nhận việc, tổng hợp phiên; kho_ui.lam_moi — nút Làm mới của
        giao diện — chưa gọi, kết nối giao diện chờ hết NHO_THU_MUC). Không quên ID: dò lại bằng tìm kiếm có thể chưa thấy thư mục
        vừa tạo."""
        p = dd.chuan_duong_dan(p) if p else ''
        for k in [k for k in list(self._nho_luc) if not p or k == p or k.startswith(p + '/')]:   # list(): luồng khác đang thêm
            self._nho_luc.pop(k, None)

    def _quen(self, p):
        """Bỏ ID đã nhớ của p và mọi thứ bên dưới (sau khi di chuyển / bỏ vào thùng rác)."""
        for nho in (self._thu_muc, self._da_biet, self._nho_luc):
            for k in [k for k in list(nho) if k and (k == p or k.startswith(p + '/'))]:
                nho.pop(k, None)

    def _bat_buoc(self, p):
        t = self.thong_tin(p)
        if t is None:
            raise KhoKhongCo(f'Không có trong kho: {p}')
        return t

    @staticmethod
    def _kiem_phien_ban(p, t, neu_phien_ban):
        if neu_phien_ban == 'moi' and t is not None:
            raise KhoXungDot(f'{p} đã có trên kho (phiên bản {t.phien_ban}) — không ghi đè')
        if isinstance(neu_phien_ban, int) and (t is None or t.phien_ban != neu_phien_ban):
            raise KhoXungDot(f'{p} trên kho đã đổi (phiên bản {t.phien_ban if t else "không còn"}, lúc đọc là {neu_phien_ban}) '
                             '— người/máy khác vừa ghi; đọc lại rồi làm lại')

    # ---- đọc ----
    def thong_tin(self, p, luot=None, tao_cha=False):
        """TepKho của đường dẫn logic p, hoặc None. ID đã biết → đọc lại theo ID (files.get). luot (LuotDo, nội bộ: tai_len,
        dong_bo.day): file lượt này vừa biết chắc chưa có (dò không thấy, thư mục cha vừa liệt kê không có) → None, khỏi dò lại.
        tao_cha (nội bộ: dong_bo.day ngay trước khi ghi p): thư mục cha chưa có thì tạo trước (tạo-đua) rồi mới quyết — thua tạo-đua
        thì thư mục là của máy khác và p được dò trong đó, không coi là chưa có (rà soát RV-3); thắng thì p chắc chưa có, không dò."""
        p = dd.chuan_duong_dan(p)
        cha_id = self._id_thu_muc(dd.cha(p), tao=tao_cha, luot=luot)
        if cha_id is None:
            return None
        fid = self._da_biet.get(p)
        if fid:                                          # đọc lại bằng ID: không phụ thuộc độ trễ tìm kiếm, còn rẻ hơn tìm
            try:
                f = self.dr.files_get(fid)
            except (KhoLoiHttp, KhoKhongCoQuyen):
                f = None
            if f and not f.get('trashed') and cha_id in (f.get('parents') or []):
                return self._tep(p, f)
            self._da_biet.pop(p, None)
        elif luot is not None and luot.chua_co(p):
            return None
        f = self._tim_con(cha_id, p)
        if f is None and luot is not None:
            luot.khong_co.add(p)
        return self._tep(p, f) if f else None

    def ton_tai(self, p):
        return self.thong_tin(p) is not None

    def liet_ke_dia_ban(self):
        """Địa bàn người đang đăng nhập được chia sẻ (TepKho thư mục, duong_dan = 'tinh/phuong', sua_duoc = có quyền sửa)."""
        q = f"properties has {{ key='gl' and value='dia_ban' }} and mimeType = '{dd.MIME_THU_MUC}' and trashed = false"
        nhom = {}
        for f in self.dr.files_list(q):
            nhom.setdefault((f.get('properties') or {}).get('gv'), []).append(f)
        out = []
        for p, ds in sorted((k, v) for k, v in nhom.items() if k):
            chinh, _ = dd.chon_ban_chinh(ds)
            self._nho(p, chinh['id'])
            out.append(self._tep(p, chinh))
        return out

    def _con_theo_lo(self, cac_cha):
        """[(đường dẫn logic thư mục, ID)] → {thư mục: [TepKho con theo tên]} — mỗi LO_CHA thư mục một truy vấn ('a' in parents
        or 'b' in parents …); nhớ ID các thư mục con."""
        con = {}
        for i in range(0, len(cac_cha), LO_CHA):
            lo = {id_: p for p, id_ in cac_cha[i:i + LO_CHA]}
            q = ' or '.join(f"'{dd.thoat_truy_van(x)}' in parents" for x in lo)
            nhom = {}
            for f in self.dr.files_list(f'({q}) and trashed = false' if len(lo) > 1 else f'{q} and trashed = false'):
                cha = next((x for x in f.get('parents') or [] if x in lo), None)
                if cha is not None:
                    nhom.setdefault(cha, {}).setdefault(self._ten_logic(f), []).append(f)
            for id_, p_cha in lo.items():
                con[p_cha] = []
                for ten_logic, ds in sorted(nhom.get(id_, {}).items()):
                    p = f'{p_cha}/{ten_logic}' if p_cha else ten_logic
                    chinh, thua = dd.chon_ban_chinh(ds)
                    if thua:
                        self.trung.append((p, [f['id'] for f in thua]))
                    t = self._tep(p, chinh)
                    con[p_cha].append(t)
                    if t.kieu == dd.THU_MUC:
                        self._nho(p, t.id)
        return con

    def liet_ke_nhieu(self, cac_thu_muc):
        """Con trực tiếp của nhiều thư mục logic một lượt (mỗi LO_CHA thư mục một truy vấn; thư mục vừa liệt kê qua thư mục cha thì
        không dò lại ID) → {thư mục: [TepKho con theo tên]}; thư mục không có trên kho → []."""
        cac = [dd.chuan_duong_dan(p) for p in cac_thu_muc]
        con = self._con_theo_lo([(p, i) for p in cac if (i := self._id_thu_muc(p)) is not None])
        return {p: con.get(p, []) for p in cac}

    def liet_ke(self, thu_muc='', de_quy=False):
        """File/thư mục con của thu_muc (đường dẫn logic, sắp theo tên); de_quy=True đi hết cây con (con của mỗi thư mục ngay sau
        nó) — mỗi tầng một truy vấn cho tối đa LO_CHA thư mục ('a' in parents or 'b' in parents …) thay vì một truy vấn mỗi thư
        mục: cây hồ sơ quét, ho_so/ của phiên có hàng trăm thư mục."""
        goc = dd.chuan_duong_dan(thu_muc) if thu_muc else ''
        cha_id = self._id_thu_muc(goc)
        if cha_id is None:
            return []
        con, tang = {}, [(goc, cha_id)]                     # con: thư mục → [TepKho con theo tên]
        while tang:
            moi = self._con_theo_lo(tang)
            con.update(moi)
            tang = [(t.duong_dan, t.id) for ds in moi.values() for t in ds if t.kieu == dd.THU_MUC] if de_quy else []
        out = []

        def tra(p):
            for t in con.get(p, []):
                out.append(t)
                if de_quy and t.kieu == dd.THU_MUC:
                    tra(t.duong_dan)
        tra(goc)
        return out

    def anh_chup(self, cac_goc, cac_tep, luot):
        """Bản trên kho bây giờ của nhiều file một lượt (dong_bo.day trước khi đẩy), thay cho dò từng file (2–3 truy vấn tìm kiếm mỗi
        file mới, mà trước 29/10/2026 dò hai lần): từ mỗi thư mục gốc trong cac_goc liệt kê xuống theo tầng, chỉ vào thư mục nằm trên
        đường tới cac_tep, mỗi tầng ≤ LO_CHA thư mục một truy vấn. Gốc là file thì đọc thẳng (thong_tin). → {đường dẫn: TepKho} mọi
        file / thư mục gặp trên đường (file nhớ ID: thong_tin sau đó đọc lại theo ID). Ghi vào luot: thư mục đã liệt kê
        (luot.da_liet_ke — file trong đó không thấy là chưa có, như dò: tìm kiếm của Drive chậm vài giây sau khi tạo) và thư mục trên
        đường mà không có (luot.khong_co — đẩy thì tạo thẳng, khỏi dò lại)."""
        thay = {}
        tep = {dd.chuan_duong_dan(p) for p in cac_tep}
        for goc in sorted({dd.chuan_duong_dan(g) for g in cac_goc}):
            if goc in tep:
                t = self.thong_tin(goc, luot=luot)
                if t is not None:
                    thay[goc] = t
            con_can = {}                                     # thư mục cần liệt kê → các thư mục con của nó cũng cần
            for p in tep:
                if not p.startswith(goc + '/'):
                    continue
                x = dd.cha(p)
                con_can.setdefault(x, set())
                while x != goc:
                    cha = dd.cha(x)
                    if x in con_can.setdefault(cha, set()):
                        break
                    con_can[cha].add(x)
                    x = cha
            if not con_can:
                continue
            id_goc = self._id_thu_muc(goc, luot=luot)
            tang = [(goc, id_goc)] if id_goc is not None else []
            while tang:
                tiep = []
                for p_cha, ds in self._con_theo_lo(tang).items():
                    luot.da_liet_ke.add(p_cha)
                    for t in ds:
                        thay[t.duong_dan] = t
                        if t.kieu == dd.THU_MUC and t.duong_dan in con_can:
                            tiep.append((t.duong_dan, t.id))
                tang = tiep
            # gốc không có: _id_thu_muc đã ghi vào luot.khong_co; thư mục trên đường mà không gặp (cha không có, hoặc cha vừa liệt
            # kê không có) cũng chưa có — gặp nhưng là file thì để nguyên: đẩy vào đó sẽ báo KhoXungDot như dò
            luot.khong_co.update(x for x in con_can if x != goc and x not in thay)
        return thay

    def doc_bytes(self, p, toi_da=TOI_DA_DOC_BYTES):
        """Nội dung vào bộ nhớ (JSON nhỏ, ảnh xem rà soát) — không ghi đĩa. Sheet → bytes xlsx."""
        t = self._bat_buoc(p)
        if t.kieu == dd.THU_MUC:
            raise KhoLoi(f'{p} là thư mục')
        if t.kich_thuoc is not None and t.kich_thuoc > toi_da:
            raise KhoLoi(f'{p} nặng {t.kich_thuoc / 1e6:.1f} MB, quá {toi_da / 1e6:.0f} MB để đọc vào bộ nhớ — dùng tai_ve')
        return self.dr.doc_noi_dung(t.id, xuat_mime=dd.MIME_XLSX if t.kieu == dd.SHEET else None)

    def tai_ve(self, p, dich, t=None):
        """Tải về dich (Sheet → xlsx), kiểm sha256 với Drive. Trả TepKho của đúng bản đã tải. t: TepKho của p bên gọi vừa liệt kê
        (dong_bo.keo) — tải theo ID và sha256 của nó, khỏi đọc lại; lệch sha256 (file bị thay nội dung sau lúc liệt kê) thì đọc lại
        theo đường dẫn một lần rồi tải bản hiện tại (rà soát RV-2), vẫn lệch → KhoLechSha. Bên gọi ghi bản gốc theo TepKho trả về."""
        tu_liet_ke, t = t is not None, t or self._bat_buoc(p)
        if t.kieu == dd.THU_MUC:
            raise KhoLoi(f'{p} là thư mục — tải từng file (liet_ke)')
        try:
            self.dr.tai_ve(t.id, Path(dich), sha256_mong_doi=t.sha256, xuat_mime=dd.MIME_XLSX if t.kieu == dd.SHEET else None)
        except KhoLechSha:
            if not tu_liet_ke:
                raise
            t = self._bat_buoc(p)                         # như trước 29/10/2026: đọc theo ID đã biết (files.get), tải đúng bản hiện tại
            self.dr.tai_ve(t.id, Path(dich), sha256_mong_doi=t.sha256, xuat_mime=dd.MIME_XLSX if t.kieu == dd.SHEET else None)
        return t

    # ---- ghi ----
    def tao_thu_muc(self, p, ten_duy_nhat=False):
        """Thư mục p (tạo cả chuỗi nếu chưa có). ten_duy_nhat=True: tên cuối của p có phần ngẫu nhiên do bên gọi sinh (dieu_phoi:
        _tam/<Mã>__<hex>) nên không máy nào khác tạo được — tạo thẳng, không dò, không chờ chỉ mục, không liệt kê kiểm trùng; thư
        mục cha vẫn dò / tạo-đua như thường."""
        p = dd.chuan_duong_dan(p)
        if ten_duy_nhat:
            f = self.dr.tao_thu_muc(self._ten_hien_thi.get(p, dd.ten(p)), self._id_thu_muc(dd.cha(p), tao=True),
                                    self._thuoc_tinh(p, dd.THU_MUC), file_id=self._id_moi())
            self._nho(p, f['id'])
            return self._tep(p, f)
        fid = self._id_thu_muc(p, tao=True)
        return self._tep(p, self.dr.files_get(fid))       # đọc theo ID vừa có: không dò lại (tìm kiếm chậm sau khi tạo)

    def dam_bao_diem_vao(self, p, ten_hien_thi=None):
        """(Quản trị) Tạo thư mục địa bàn / thư mục dùng chung nếu chưa có và gắn đủ thuộc tính điểm vào — thư mục tạo tay trên
        web thiếu các thuộc tính này nên người được chia sẻ không tìm thấy. Thư mục tạo tay tên có dấu ("Bắc Ninh/Cẩm Lý") được
        nhận làm bac_ninh/cam_ly và giữ nguyên tên hiển thị; thư mục tỉnh bên trên cũng được gắn thuộc tính.
        ten_hien_thi ('Bắc Ninh/Cẩm Lý', cùng số cấp với p): tên trên Drive khi tạo mới, thư mục đã có tên khác thì đổi theo."""
        p = dd.chuan_duong_dan(p)
        if not la_diem_vao(p):
            raise KhoLoi(f'{p} không phải thư mục địa bàn <tinh>/<phuong> hay thư mục dùng chung {THU_MUC_CHUNG}')
        phan = p.split('/')
        hien = dd.chuan_duong_dan(ten_hien_thi).split('/') if ten_hien_thi else [None] * len(phan)
        if len(hien) != len(phan):
            raise ValueError(f'Tên hiển thị {ten_hien_thi!r} phải cùng số cấp với {p}')
        for i, ten in enumerate(hien):
            if ten:
                self._ten_hien_thi['/'.join(phan[:i + 1])] = ten
        t = self.tao_thu_muc(p)
        if dd.cha(p):
            self._gan_thuoc_tinh_thieu(dd.cha(p), self.thong_tin(dd.cha(p)), hien[-2])
        return self._gan_thuoc_tinh_thieu(p, t, hien[-1])

    def _gan_thuoc_tinh_thieu(self, p, t, ten=None):
        meta = {}
        thieu = {k: v for k, v in self._thuoc_tinh(p, dd.THU_MUC).items()
                 if k in ('gp', 'gk', 'gn', 'gv', 'gl') and t.thuoc_tinh.get(k) != v}
        if thieu:
            meta['properties'] = thieu
        if ten and t.ten_drive != ten:
            meta['name'] = ten                       # danh tính nằm ở thuộc tính nên đổi tên hiển thị không ảnh hưởng gì
        return self._tep(p, self.dr.sua(t.id, meta)) if meta else t

    def tai_len(self, nguon, p, *, kieu=dd.NHI_PHAN, neu_phien_ban=None, tien_do=None, thuoc_tinh=None, biet_chua_co=False,
                cu=_CHUA_DOC, luot=None, ten_hien_thi=None):
        """Đưa nguon (đường dẫn file hoặc bytes) lên đường dẫn logic p: chưa có thì tạo (kèm thư mục cha), có thì thay nội dung
        (giữ ID, quyền, lịch sử phiên bản). kieu=SHEET: xlsx được Drive chuyển thành Google Sheet tên không đuôi .xlsx.
        File nhị phân được kiểm sha256 ngay khi Drive trả về. thuoc_tinh: thuộc tính thêm (ngắn) ghi cùng lần tải, đọc lại được qua
        truy vấn liệt kê mà không tải nội dung. biet_chua_co: bên gọi vừa liệt kê thư mục cha và không thấy p (chuyển dữ liệu, kết
        quả vào _tam/ tên ngẫu nhiên) — bỏ bước dò p, mất 2–3 truy vấn tìm kiếm cho mỗi file mới; ai tạo p xen giữa thì thành hai file
        cùng tên (dò sau chọn bản sớm nhất). cu: TepKho của p bên gọi VỪA đọc (dong_bo.day: đọc lại theo ID ngay trước khi quyết theo
        quy tắc ba bên) — kiểm neu_phien_ban trên bản đó, khỏi đọc lại; None = như biet_chua_co. luot (LuotDo): lượt ghi của bên gọi
        (dong_bo.day cả lượt đẩy); không có thì mỗi lời gọi một lượt — dò p không thấy thì tạo thư mục cha thẳng, khỏi dò lại.
        ten_hien_thi: tên trên Drive khác tên mặc định (dd.ten_tren_drive — kết quả Bước 1: kho/chuyen_doi.ten_hien_thi). Tạo mới thì
        đặt tên đó; file đã có chỉ đổi khi tên trên Drive còn là tên mặc định — tên người dùng tự đặt trên web giữ nguyên (thay nội
        dung không gửi name). File vẫn nhận ra bằng thuộc tính gp / gn nên tên hiển thị khác tên logic không ảnh hưởng gì."""
        if kieu not in (dd.NHI_PHAN, dd.SHEET):
            raise ValueError(f'tai_len chỉ cho file nhị phân hoặc Sheet, nhận {kieu!r}')
        p = dd.chuan_duong_dan(p)
        luot = luot if luot is not None else LuotDo()
        if biet_chua_co:
            cu = None
        elif cu is _CHUA_DOC:
            cu = self.thong_tin(p, luot=luot)
        self._kiem_phien_ban(p, cu, neu_phien_ban)
        if cu is not None and cu.kieu != kieu:
            raise KhoXungDot(f'{p} trên kho là {cu.kieu}, không ghi đè bằng {kieu}')
        sha = _sha256(nguon) if kieu == dd.NHI_PHAN else None
        mime = None
        if kieu == dd.SHEET:                               # Drive chuyển cả .xls, .ods, .csv thành Sheet — báo đúng loại file gốc
            mime = dd.MIME_NGUON_BANG.get(Path(str(nguon)).suffix.lower() if not isinstance(nguon, (bytes, bytearray)) else '',
                                          dd.MIME_XLSX)
        tt = {**self._thuoc_tinh(p, kieu), **(thuoc_tinh or {})}
        if cu is not None:
            meta = {'properties': tt}
            if ten_hien_thi and unicodedata.normalize('NFC', cu.ten_drive) in (dd.ten(p), dd.ten_tren_drive(p, kieu)):
                meta['name'] = ten_hien_thi              # tên còn mặc định: đổi một lần
            f = self.dr.tai_len(nguon, meta, file_id=cu.id, mime=mime, tien_do=tien_do)
        else:
            meta = {'name': ten_hien_thi or dd.ten_tren_drive(p, kieu), 'parents': [self._id_thu_muc(dd.cha(p), tao=True, luot=luot)],
                    'properties': tt}
            if kieu == dd.SHEET:
                meta['mimeType'] = dd.MIME_SHEET      # Google Sheet không nhận ID dựng sẵn (generatedIdNotSupported, kiểm 26/10)
            else:
                meta['id'] = self._id_moi()
            f = self.dr.tai_len(nguon, meta, mime=mime, tien_do=tien_do)
        t = self._tep(p, f)
        if sha and t.sha256 and t.sha256.lower() != sha:
            raise KhoLoi(f'Drive nhận {p} lệch sha256 so với bản gửi — tải lên lại')
        return t

    def ghi_bytes(self, p, b, *, neu_phien_ban=None, thuoc_tinh=None):
        return self.tai_len(bytes(b), p, neu_phien_ban=neu_phien_ban, thuoc_tinh=thuoc_tinh)

    def tao_sheet(self, p):
        """Google Sheet rỗng ở đường dẫn logic p (lớp bảng điền cấu trúc sau)."""
        p, luot = dd.chuan_duong_dan(p), LuotDo()
        self._kiem_phien_ban(p, self.thong_tin(p, luot=luot), 'moi')
        f = self.dr.tao({'name': dd.ten_tren_drive(p, dd.SHEET), 'mimeType': dd.MIME_SHEET,      # Sheet: không ID dựng sẵn
                         'parents': [self._id_thu_muc(dd.cha(p), tao=True, luot=luot)], 'properties': self._thuoc_tinh(p, dd.SHEET)})
        return self._tep(p, f)

    def di_chuyen(self, cu, moi, *, neu_phien_ban=None):
        """Đổi chỗ/đổi tên giữ nguyên ID (một lời gọi, kể cả cả thư mục với mọi file con)."""
        cu, moi, luot = dd.chuan_duong_dan(cu), dd.chuan_duong_dan(moi), LuotDo()
        t = self._bat_buoc(cu)
        self._kiem_phien_ban(cu, t, neu_phien_ban)
        if self.thong_tin(moi, luot=luot) is not None:
            raise KhoXungDot(f'Đã có {moi} trên kho — không di chuyển đè')
        cha_cu, cha_moi = self._id_thu_muc(dd.cha(cu)), self._id_thu_muc(dd.cha(moi), tao=True, luot=luot)
        meta = {}
        if dd.ten(cu) != dd.ten(moi):
            tt = self._thuoc_tinh(moi, t.kieu)
            meta = {'name': dd.ten_tren_drive(moi, t.kieu), 'properties': {'gp': tt['gp'], 'gn': tt.get('gn')}}
        f = self.dr.sua(t.id, meta, add_parents=cha_moi if cha_moi != cha_cu else None,
                        remove_parents=cha_cu if cha_moi != cha_cu else None)
        self._quen(cu)
        return self._tep(moi, f)

    def don_vao(self, thu_muc_nguon, thu_muc_dich, ten=None):
        """Dời file con của thu_muc_nguon vào thu_muc_dich, giữ tên và ID — hai lượt liệt kê + một lời gọi mỗi file (di_chuyen dò lại
        đường dẫn từng file). ten: chỉ các tên này. Tên đã có ở đích thì không dời (không sinh bản trùng tên).
        → {tên: TepKho ở đích} của mọi tên cần (dời được hoặc đã có sẵn ở đích); nguồn không còn thì chỉ trả phần đã có ở đích."""
        nguon, dich = dd.chuan_duong_dan(thu_muc_nguon), dd.chuan_duong_dan(thu_muc_dich)
        out = {dd.ten(x.duong_dan): x for x in self.liet_ke(dich) if ten is None or dd.ten(x.duong_dan) in ten}
        id_nguon = self._id_thu_muc(nguon)
        if id_nguon is None:
            return out
        id_dich = self._id_thu_muc(dich, tao=True)
        for x in self.liet_ke(nguon):
            t = dd.ten(x.duong_dan)
            if x.kieu == dd.THU_MUC or t in out or (ten is not None and t not in ten):
                continue
            f = self.dr.sua(x.id, add_parents=id_dich, remove_parents=id_nguon)
            self._quen(x.duong_dan)
            out[t] = self._tep(f'{dich}/{t}', f)
        return out

    def sao_chep(self, nguon, dich):
        """Bản sao file (không sao được thư mục — Drive không hỗ trợ); bản sao thuộc người đang đăng nhập."""
        nguon, dich, luot = dd.chuan_duong_dan(nguon), dd.chuan_duong_dan(dich), LuotDo()
        t = self._bat_buoc(nguon)
        if t.kieu == dd.THU_MUC:
            raise KhoLoi(f'{nguon} là thư mục — Drive không sao chép thư mục')
        self._kiem_phien_ban(dich, self.thong_tin(dich, luot=luot), 'moi')
        f = self.dr.sao_chep(t.id, {'name': dd.ten_tren_drive(dich, t.kieu),
                                    'parents': [self._id_thu_muc(dd.cha(dich), tao=True, luot=luot)],
                                    'properties': self._thuoc_tinh(dich, t.kieu)})
        return self._tep(dich, f)

    def vao_thung_rac(self, p, *, neu_phien_ban=None):
        """Cách bỏ DUY NHẤT (khôi phục được 30 ngày; chỉ chủ sở hữu file làm được). Trả TepKho trước khi bỏ."""
        p = dd.chuan_duong_dan(p)
        t = self._bat_buoc(p)
        self._kiem_phien_ban(p, t, neu_phien_ban)
        self.dr.vao_thung_rac(t.id)
        self._quen(p)
        return t

    def khoi_phuc(self, file_id, p):
        """Lấy lại từ thùng rác về chỗ cũ (đường dẫn logic p lấy từ nhật ký lúc bỏ)."""
        return self._tep(dd.chuan_duong_dan(p), self.dr.khoi_phuc(file_id))

    def dung_luong(self):
        from kho.dung_luong import doc
        return doc(self.dr)
