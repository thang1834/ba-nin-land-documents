"""Mặt tiền kho Drive cho API (KhoFacade — 10-tong-hop.md mục 3; 01-vo-ung-dung.md mục 3.2, 6, 12 và "Bổ sung sau soát").

Dùng lại ui/core/kho_ui (nhớ đệm chung tiến trình, kết nối theo mốc đăng nhập) nhưng lỗi trả THEO TỪNG YÊU CẦU: kho_ui.ds_dia_ban
nuốt KhoLoi vào một biến lỗi chung tiến trình (_an_toan) — hai yêu cầu song song có thể lấy nhầm câu lỗi của nhau (01 mục 5.3), nên ở
đây gọi thẳng phần đọc và để KhoLoi ném ra (api/loi.py đổi thành 401 / 502 kèm câu của cau_loi).
- `trang_thai()` cho thăm dò định kỳ KHÔNG chạm Drive: chỉ chế độ, file token trên máy, tiến trình đăng nhập đang chờ.
- Đăng nhập Gmail (KhoLoginManager): MỘT tiến trình kho_dang_nhap.py cho cả máy chủ (hai tab bấm gần nhau / F5 không mở thêm — D.26),
  mỗi lần mở có một mã lượt; kết quả (câu lỗi) chỉ tab giữ mã lượt đó hỏi được — tải lại trang là hết (D.76). Hủy ghi cờ ở máy chủ
  thay vì suy từ output rỗng (B14).
- Số liệu khối Kho Drive (tom_tat), giải phóng khóa, đọc lại kho, bỏ nhớ sau khi việc xong (lam_moi_sau_viec — B4: gọi ở đầu mọi
  lời đọc kho của vỏ và trang Quản trị kho, như ui/app.py gọi trước khi vẽ thanh bên).
"""

import re
import sys
import threading
import uuid

from core import kho_ui, thong_bao
from core.tien_trinh import gio_may

from api.loi import CHUA_DANG_NHAP_KHO, DIA_BAN_CHUA_CHIA_SE, KHONG_CO, LOI_KHO, LoiApi

CAU_CHUA_DANG_NHAP = ('Chế độ kho Drive: đăng nhập Gmail của bạn ở thanh bên để làm việc — Google mở trang đăng nhập trong trình duyệt, '
                      'mật khẩu chỉ gõ trên trang của Google.')
CAU_HUY = 'Đăng nhập không xong: đã hủy — bấm "Đăng nhập Google" để làm lại.'
CAU_LOI_CHUONG_TRINH = ('Đăng nhập không xong: lỗi chương trình — bấm "Đăng nhập Google" lại; vẫn lỗi thì gửi phần Chi tiết bên dưới cho '
                        'quản trị.')


_EMAIL = re.compile(r'[^@\s]+@[^@\s]+')
_URL = re.compile(r'https?://\S+')


def _chi_tiet(ra):
    """Output của kho_dang_nhap.py cho mục gập Chi tiết — DANH SÁCH CHO PHÉP: chỉ dòng câu của script (bắt đầu ✓ / ⚠ / ✗, có chữ tiếng
    Việt), không URL (trang đăng nhập Google mang client_id, state), không tên lớp lỗi / dòng mã của khung traceback (ra cửa sổ đen)."""
    out = []
    for d in (ra or '').splitlines():
        s = d.strip()
        if (s[:1] in ('✓', '⚠', '✗') and d == d.lstrip() and thong_bao._co_tieng_viet(s) and not _URL.search(s)
                and '.py' not in s and 'Error' not in s and 'Exception' not in s):
            out.append(s)
    return '\n'.join(out)


def _an(ra):
    """Bản in ra cửa sổ đen / khay.log: bỏ Gmail và URL (trang đăng nhập mang client_id, state)."""
    return _URL.sub('<url>', _EMAIL.sub('<gmail>', ra or ''))


def ket_qua_dang_nhap(ma, ra, huy):
    """(mã thoát, output, đã bấm Hủy) → {'thanh_cong', 'loi', 'chi_tiet'} theo đúng câu của kho_ui.ve_thanh_ben (01 mục 3.2 nhánh 3)."""
    if ma == 0:
        return {'thanh_cong': True, 'loi': '', 'chi_tiet': ''}
    if huy:
        return {'thanh_cong': False, 'loi': CAU_HUY, 'chi_tiet': ''}
    dong = next((x.strip()[1:].strip() for x in reversed((ra or '').splitlines()) if x.strip().startswith('✗')), None)
    if dong:
        return {'thanh_cong': False, 'loi': f'Đăng nhập không xong: {dong}', 'chi_tiet': ''}
    if not (ra or '').strip():
        return {'thanh_cong': False, 'loi': CAU_HUY, 'chi_tiet': ''}
    print('[giao diện mới] đăng nhập Google lỗi:\n' + _an(ra), file=sys.stderr)
    return {'thanh_cong': False, 'loi': CAU_LOI_CHUONG_TRINH, 'chi_tiet': _chi_tiet(ra)}


def _dl(nhan, dl):
    """Thanh dung lượng: {'chu', 'ty_le'} — 'Gmail của bạn: 1.0 GB / 15.0 GB' (thanh không vượt 100 %) hoặc '… (không giới hạn)'."""
    from kho import dung_luong
    if dl.gioi_han:
        return {'chu': f'{nhan}: {dung_luong.gb(dl.da_dung)} / {dung_luong.gb(dl.gioi_han)}', 'ty_le': min(1.0, dl.ty_le)}
    return {'chu': f'{nhan}: {dung_luong.gb(dl.da_dung)} (không giới hạn)', 'ty_le': None}


class KhoFacade:
    def __init__(self):
        self._khoa = threading.Lock()
        self._lan = ''                    # mã lượt đăng nhập của tiến trình đang chờ (hoặc vừa xong)
        self._huy = False
        self._kq = {}                     # mã lượt → kết quả (giữ vài lượt gần nhất)

    def tren_kho(self):
        return kho_ui.tren_kho()

    # ---------------------------------------------------------------- trạng thái + cổng
    def _dang_cho(self):
        p = kho_ui._dang_nhap.get('p')
        return p is not None and p.poll() is None

    def trang_thai(self):
        """{che_do, da_dang_nhap, dang_cho_dang_nhap} — không gọi mạng."""
        from kho import xac_thuc
        tren = self.tren_kho()
        return {'che_do': 'drive' if tren else 'local',
                'da_dang_nhap': bool(tren and xac_thuc.co_token('nguoi')),
                'dang_cho_dang_nhap': bool(tren and self._dang_cho())}

    def can_dang_nhap(self):
        """Cổng 1 của vỏ: chế độ kho mà chưa đăng nhập / đang chờ đăng nhập → 401 (câu nguyên văn ui/app.py:630-633)."""
        tt = self.trang_thai()
        if tt['che_do'] == 'drive' and (not tt['da_dang_nhap'] or tt['dang_cho_dang_nhap']):
            raise LoiApi(401, CHUA_DANG_NHAP_KHO, CAU_CHUA_DANG_NHAP)

    def ds_dia_ban(self):
        """[(địa bàn, sửa được, ID thư mục)] Gmail này được chia sẻ — nhớ chung với kho_ui (khóa ('dia_ban',)); lỗi kho ném ra."""
        k, _ = kho_ui.ket_noi()
        return kho_ui._nho_tam(('dia_ban',), lambda: [(t.duong_dan, t.sua_duoc, t.id) for t in k.liet_ke_dia_ban()])

    def can_chia_se(self, dia_ban):
        """Cổng 2: địa bàn đang làm phải nằm trong danh sách được chia sẻ (đọc kho lỗi → 502 với câu lỗi, không nói 'chưa chia sẻ')."""
        if dia_ban not in [d for d, _, _ in self.ds_dia_ban()]:
            raise LoiApi(403, DIA_BAN_CHUA_CHIA_SE,
                         f'Gmail này chưa được chia sẻ địa bàn {dia_ban} trên kho (vừa đổi Gmail, hoặc quản trị vừa thu quyền) — chọn địa '
                         'bàn khác ở ô Địa bàn làm việc đầu trang, hoặc nhờ quản trị cấp quyền rồi tải lại trang.')

    @staticmethod
    def sau_viec(runner):
        """Việc vừa xong → bỏ nhớ phần việc đó đổi trên kho (một lần cho cả máy chủ — kho_ui tự nhớ mốc). Chỉ chế độ kho."""
        if kho_ui.tren_kho():
            kho_ui.lam_moi_sau_viec(runner)

    # ---------------------------------------------------------------- đăng nhập / đăng xuất Gmail
    def _thu_ket_qua(self):
        """(Trong _khoa) tiến trình đăng nhập vừa thoát → đọc output một lần, cất kết quả theo mã lượt, bỏ hết nhớ (kết nối mới)."""
        p = kho_ui._dang_nhap.get('p')
        if p is None or p.poll() is None:
            return
        try:
            ra = (p.communicate(timeout=5)[0] or '').strip()
        except Exception:  # noqa: BLE001 — đã thoát, chỉ là đọc nốt output
            ra = ''
        kho_ui._dang_nhap.pop('p', None)
        self._kq[self._lan] = ket_qua_dang_nhap(p.returncode, ra, self._huy)
        for k in list(self._kq)[:-10]:
            self._kq.pop(k, None)
        kho_ui.lam_moi()

    def dang_nhap(self, tai_khoan_kho=False):
        """Bấm Đăng nhập Google / Đăng nhập lại: mở kho_dang_nhap.py nếu chưa có tiến trình nào đang chờ → {'lan'} (đang chờ thì trả
        lượt đó — không mở tiến trình thứ hai). tai_khoan_kho=True (13/11/2026): đăng nhập TÀI KHOẢN KHO của máy quản trị — nút ở nhóm
        Kho Drive của trang Quản trị; cùng một hàng chờ với đăng nhập Gmail riêng (cả máy chủ chỉ một tiến trình đăng nhập)."""
        with self._khoa:
            if self._dang_cho():
                return {'lan': self._lan, 'moi': False}
            self._thu_ket_qua()
            self._lan, self._huy = uuid.uuid4().hex[:12], False
            kho_ui._dang_nhap['p'] = kho_ui._mo_dang_nhap(kho=True) if tai_khoan_kho else kho_ui._mo_dang_nhap()
            return {'lan': self._lan, 'moi': True}

    def ket_qua(self, lan):
        """{xong, thanh_cong, loi, chi_tiet} của một lượt; lượt lạ / đã trôi → 404 (tải lại trang là hết câu lỗi)."""
        with self._khoa:
            self._thu_ket_qua()
            if lan == self._lan and self._dang_cho():
                return {'xong': False, 'thanh_cong': False, 'loi': '', 'chi_tiet': ''}
            kq = self._kq.get(lan)
        if kq is None:
            raise LoiApi(404, KHONG_CO, 'Không còn kết quả của lần đăng nhập này — xem khối Kho Drive ở thanh bên.')
        return {'xong': True, **kq}

    def huy_dang_nhap(self):
        """Hủy đăng nhập (tab nào cũng hủy được): ghi cờ đã hủy rồi giết tiến trình."""
        with self._khoa:
            p = kho_ui._dang_nhap.get('p')
            if p is None or p.poll() is not None:
                return {'da_huy': False}
            self._huy = True
            p.kill()
        return {'da_huy': True}

    def dang_xuat(self):
        from kho import xac_thuc
        xac_thuc.dang_xuat('nguoi')
        kho_ui.lam_moi()
        return self.trang_thai()

    # ---------------------------------------------------------------- khối Kho Drive
    def tom_tat(self, dia_ban, runner):
        """Số liệu khối Kho Drive (01 mục 3.2 nhánh 6, B15): mọi câu dựng ở đây. Đọc lỗi → 502 'Kho Drive: …' (khối báo + Đăng nhập lại)."""
        from kho import dung_luong
        from kho.loi import KhoLoi
        self.sau_viec(runner)
        try:
            tt = kho_ui.tom_tat()
        except KhoLoi as e:
            raise LoiApi(502, LOI_KHO, f'Kho Drive: {thong_bao.cau_loi(e)}') from None
        out = {'email': tt['email'], 'ca_nhan': _dl('Gmail của bạn', tt['ca_nhan']), 'kho': None, 'canh_bao': [], 'chu_thich': [],
               'khoa': [{'ten': x.ten, 'het_han': gio_may(x.het_han) or x.het_han} for x in tt['khoa']],
               'chay_do': len(tt['vung_tam']), 'drive_url': ''}
        if tt.get('kho_hong'):
            out['canh_bao'].append({'muc': 'warning', 'cau': f'Bản ghi dung lượng kho ({dung_luong.BAN_GHI_KHO}) không đọc được (máy quản '
                                    'trị chạy bản mã khác máy này, hoặc file bị sửa tay) — báo quản trị ghi lại; các việc khác vẫn làm bình '
                                    'thường.'})
        elif tt['kho'] is None:
            out['chu_thich'].append('Chưa có số liệu dung lượng kho (máy quản trị chưa chạy việc nền).')
        else:
            out['kho'] = _dl('Kho', tt['kho'])
            muc, cau = dung_luong.danh_gia_kho(tt['kho'])
            if muc != dung_luong.OK:
                out['canh_bao'].append({'muc': 'error' if muc == dung_luong.ERR else 'warning', 'cau': cau})
            if tt['kho_cu']:
                out['canh_bao'].append({'muc': 'warning', 'cau': f'Việc nền kho không cập nhật từ {gio_may(tt["kho"].luc) or tt["kho"].luc} '
                                        '— báo quản trị (file mới chưa về kho).'})
        if tt['cho_chuyen']:
            out['chu_thich'].append(f'{tt["cho_chuyen"]} file của bạn chờ kho nhận sở hữu (việc nền máy quản trị nhận 10 phút/lần).')
        if out['chay_do']:
            out['cau_chay_do'] = f'{out["chay_do"]} lần chạy trên máy này chưa đẩy xong kết quả lên kho.'
        if dia_ban:
            try:
                fid = {d: i for d, _, i in self.ds_dia_ban()}.get(dia_ban)
            except KhoLoi:
                fid = None
            if fid:
                out['drive_url'] = f'https://drive.google.com/drive/folders/{fid}'
        return out

    def giai_phong_khoa(self):
        """Giải phóng khóa của máy này (giữ khóa của lần chạy còn sống) → {'da_bo', 'con_giu', 'cau'}; lỗi kho → 502 câu riêng."""
        from kho import khoa
        from kho.loi import KhoLoi
        try:
            so = khoa.giai_phong_cua_may(kho_ui.ket_noi()[0])
            con = len(khoa.khoa_cua_may(kho_ui.ket_noi()[0]))
        except KhoLoi as e:
            kho_ui.lam_moi(kho_ui.TOM_TAT)
            raise LoiApi(502, LOI_KHO, f'Không giải phóng được khóa: {thong_bao.cau_loi(e)} — kiểm mạng rồi bấm lại (khóa không bỏ được tự '
                         'hết sau 10 phút).') from None
        kho_ui.lam_moi(kho_ui.TOM_TAT)
        return {'da_bo': so, 'con_giu': con,
                'cau': f'Đã giải phóng {so} khóa' + (f'; giữ {con} khóa của lần chạy đang chạy trên máy này' if con else '')}

    @staticmethod
    def chay_do():
        """Số lần chạy trên máy chưa đẩy xong (vùng tạm còn sót, trừ lần còn sống) — đọc đĩa, không gọi Drive."""
        from kho import vung_tam
        return len([v for v in vung_tam.con_sot() if not v.dang_song()])

    @staticmethod
    def doc_lai():
        kho_ui.doc_lai()

    @staticmethod
    def email():
        return kho_ui.ket_noi()[0].ai.email

    @staticmethod
    def la_quan_tri():
        return kho_ui.la_quan_tri()
