"""Mặt tiền kho Drive cho API (KhoFacade — 10-tong-hop.md mục 3; 01-vo-ung-dung.md mục 6).

Dùng lại ui/core/kho_ui (nhớ đệm chung tiến trình, kết nối theo mốc đăng nhập) nhưng lỗi trả THEO TỪNG YÊU CẦU: kho_ui.ds_dia_ban
nuốt KhoLoi vào một biến lỗi chung tiến trình (_an_toan) — hai yêu cầu song song có thể lấy nhầm câu lỗi của nhau (01 mục 5.3), nên ở
đây gọi thẳng phần đọc và để KhoLoi ném ra (api/loi.py đổi thành 401 / 502 kèm câu của cau_loi).
`trang_thai()` cho thăm dò định kỳ KHÔNG chạm Drive: chỉ chế độ, file token trên máy, tiến trình đăng nhập đang chờ.
Đăng nhập / đăng xuất, khối số liệu thanh bên, Quản trị kho: phiên C1 thêm vào đây.
"""

from core import kho_ui

from api.loi import CHUA_DANG_NHAP_KHO, DIA_BAN_CHUA_CHIA_SE, LoiApi

CAU_CHUA_DANG_NHAP = ('Chế độ kho Drive: đăng nhập Gmail của bạn ở thanh bên để làm việc — Google mở trang đăng nhập trong trình duyệt, '
                      'mật khẩu chỉ gõ trên trang của Google.')


class KhoFacade:
    def tren_kho(self):
        return kho_ui.tren_kho()

    def trang_thai(self):
        """{che_do, da_dang_nhap, dang_cho_dang_nhap} — không gọi mạng."""
        from kho import xac_thuc
        tren = self.tren_kho()
        p = kho_ui._dang_nhap.get('p')
        return {'che_do': 'drive' if tren else 'local',
                'da_dang_nhap': bool(tren and xac_thuc.co_token('nguoi')),
                'dang_cho_dang_nhap': bool(tren and p is not None and p.poll() is None)}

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
                         'bàn khác ở thanh bên, hoặc nhờ quản trị cấp quyền rồi tải lại trang.')
