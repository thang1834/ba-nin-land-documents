"""Ngữ cảnh địa bàn / thôn của máy chủ giao diện (ContextService — 01-vo-ung-dung.md mục 5.4, 02 D.5–D.9, D.50–D.52).

Địa bàn đang làm vẫn là biến của CẢ tiến trình (config.DIA_BAN + data/cau_hinh.json) — lõi, máy chủ tiếp nhận, script con dựa vào đó.
Chốt an toàn thay cho "Streamlit bỏ cú bấm khi tab khác vừa đổi địa bàn" (lỗi thật T5-101: xóa nhầm bộ bản đồ của địa bàn khác):
- SPA gửi ngữ cảnh nó đang hiển thị trong header `X-GTDD-Dia-Ban` (ASCII) và `X-GTDD-TDP` (mã hóa phần trăm, rỗng = cả xã);
- tuyến dùng phụ thuộc `nc_doc` (đọc: so nếu có header) hoặc `nc_ghi` (ghi / chạy việc: bắt buộc header); lệch → 409 ngu_canh_doi
  với đúng câu cảnh báo của ui/app.py, kèm ngữ cảnh mới; KHÔNG làm gì; trình duyệt không tự gửi lại;
- so và làm trong cùng vùng găng: tuyến giữ khóa ĐỌC suốt lúc chạy, đổi địa bàn / thôn giữ khóa GHI;
- ba cổng của vỏ chạy trước: chế độ kho chưa đăng nhập (401), Gmail chưa được chia sẻ địa bàn (403), chưa chọn địa bàn (409);
- GET không ghi gì: tự chọn địa bàn đầu tiên khi cau_hinh.json chưa ghi là POST /api/ngu-canh/tu-chon do SPA gọi (10-tong-hop T10).
"""

from dataclasses import dataclass, field
from urllib.parse import unquote

from fastapi import Request

import config
from core import paths

from api import dinh_danh
from api.loi import CHUA_CO_DIA_BAN, NGU_CANH_DOI, LoiApi

CA_XA = '(cả xã)'


def cau_chua_co_dia_ban():
    """Câu của cổng "chưa có địa bàn" (bản đủ trang): chọn ở ô Địa bàn làm việc đầu trang; chưa có địa bàn nào thì theo bản — bản quản trị
    tạo ở trang Quản trị địa bàn, bản đóng gói nhận địa bàn kèm gói (config.cau_khai_dia_ban)."""
    return ('Chọn địa bàn ở ô **Địa bàn làm việc** đầu trang; chưa có địa bàn nào thì ' + config.cau_khai_dia_ban('dia_ban') + '. Mỗi địa '
            'bàn là một thư mục data/<tinh>/<phuong>/ gồm dau_vao/ (Excel TDP, PDF quét, bản đồ .dgn) và kết quả từng phiên trong '
            'dot/<mã phiên>/.')


def cau_chua_co_dia_ban_ra_soat(root):
    return (f'Chép thư mục phiên Bước 4 của máy chạy OCR vào `{root}\\data`, giữ nguyên đường dẫn `<tinh>/<phuong>/dot/<mã phiên>/` '
            'như trên máy đó, rồi tải lại trang (F5).')


@dataclass
class NC:
    """Ngữ cảnh một yêu cầu đã qua cổng: địa bàn, thôn ('' = cả xã), bộ đường dẫn của địa bàn chụp lúc so (dd — dict như
    config.can_dia_ban(); None khi tuyến không cần địa bàn), chế độ kho."""
    dia_ban: str | None
    tdp: str
    dd: dict | None = field(default=None, repr=False)
    tren_kho: bool = False


class NguCanh:
    def __init__(self, dv):
        self.dv = dv

    # ---- đọc
    def ten(self, dia_ban):
        """'Tỉnh › Phường' có dấu (tên đã nhớ, không có thì bảng chuẩn); không biết tên nào thì mã thư mục."""
        if not dia_ban:
            return ''
        t = config.ten_co_dau(dia_ban, root=self.dv.root)
        return dia_ban if '/'.join(t) == dia_ban else ' › '.join(t)

    @staticmethod
    def co_o_thon():
        return not (config.CHI_RA_SOAT or config.CHI_DOI_TEN)

    def tdp_hien(self):
        return config.chon_tdp(config.DIA_BAN, root=self.dv.root) if config.DIA_BAN and self.co_o_thon() else ''

    def hien_tai(self):
        """Ngữ cảnh máy chủ đang dùng (GET /api/ngu-canh) — không ghi gì."""
        db = config.DIA_BAN or None
        tinh, xa = config.ten_co_dau(db, root=self.dv.root) if db else ('', '')
        return {'dia_ban': db, 'ten_tinh': tinh, 'ten_xa': xa, 'tdp': self.tdp_hien(), 'co_o_thon': self.co_o_thon(),
                'co_o_dia_ban': not config.CHI_DOI_TEN,
                'tieu_de_tab': f'GTDD — {self.ten(db)}' if db else 'GTDD', 'dang_chay': self.dv.viec.dang_chay()}

    def ds_dia_ban(self):
        """(danh sách mã địa bàn, câu lỗi kho) — chế độ máy: thư mục data/<tinh>/<phuong>/dau_vao; chế độ kho: địa bàn được chia sẻ."""
        if self.dv.kho.tren_kho():
            try:
                self.dv.kho.sau_viec(self.dv.viec.runner)          # việc vừa xong: bỏ nhớ phần việc đó đổi (01 B4)
                return [d for d, _, _ in self.dv.kho.ds_dia_ban()], ''
            except Exception as e:                         # noqa: BLE001 — KhoLoi: báo đúng lỗi kho, không nói "chưa chia sẻ"
                from kho.loi import KhoLoi
                if not isinstance(e, KhoLoi):
                    raise
                from core import thong_bao
                return [], thong_bao.cau_loi(e)
        return config.liet_ke_dia_ban(self.dv.root), ''

    def ds_thon(self):
        """(lựa chọn thôn — không gồm cả xã, nguồn): thon.json của địa bàn nếu có, không thì TDP có phiên Bước 1; thôn đang lưu mà
        không còn trong danh sách vẫn nối cuối (01 mục 3.4)."""
        if not config.DIA_BAN:
            return [], ''
        ds, nguon = paths.list_thon(), 'thon_json'
        if not ds:
            ds, nguon = list(paths.list_tdp()), 'buoc_1'
        hien = self.tdp_hien()
        if hien and config.chuan_tdp(hien) not in {config.chuan_tdp(x) for x in ds}:
            ds = [*ds, hien]
        return ds, nguon

    # ---- cổng + so header
    def kiem_cong(self, can_dia_ban=True, can_kho=True):
        kho = self.dv.kho
        tren = kho.tren_kho()
        if can_kho and tren:
            kho.can_dang_nhap()
        if can_dia_ban and not config.DIA_BAN:
            raise LoiApi(409, CHUA_CO_DIA_BAN,
                         cau_chua_co_dia_ban_ra_soat(self.dv.root) if config.CHI_RA_SOAT else cau_chua_co_dia_ban())
        if can_kho and tren and can_dia_ban:
            kho.can_chia_se(config.DIA_BAN)
        return tren

    def so_header(self, headers, bat_buoc):
        """So ngữ cảnh trình duyệt gửi với máy chủ THEO GIÁ TRỊ (tab khác đổi A → B → A không tính là đổi)."""
        h_db = headers.get('x-gtdd-dia-ban')
        h_tdp = headers.get('x-gtdd-tdp')
        if h_db is None:
            if bat_buoc:
                raise dinh_danh.sai('ngu_canh', 'Yêu cầu thiếu ngữ cảnh địa bàn (X-GTDD-Dia-Ban) — tải lại trang (F5) rồi làm lại.')
            return
        hien = config.DIA_BAN or ''
        if h_db != hien:
            cu, moi = self.ten(h_db) or '(chưa chọn)', self.ten(hien) or '(chưa chọn)'
            raise LoiApi(409, NGU_CANH_DOI, f'Địa bàn vừa được đổi ở tab khác: {cu} → {moi}. Trang đã nạp lại theo địa bàn mới — thao tác '
                         'vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần.', loai='dia_ban', ngu_canh=self.hien_tai())
        if h_tdp is None or not self.co_o_thon() or not hien:
            if h_tdp is None and bat_buoc and self.co_o_thon() and hien:
                raise dinh_danh.sai('ngu_canh', 'Yêu cầu thiếu ngữ cảnh thôn (X-GTDD-TDP) — tải lại trang (F5) rồi làm lại.')
            return
        tdp = dinh_danh.nfc(unquote(h_tdp))
        hien_tdp = self.tdp_hien()
        if config.chuan_tdp(tdp) != config.chuan_tdp(hien_tdp):
            raise LoiApi(409, NGU_CANH_DOI, f'Thôn / TDP vừa được đổi ở tab khác: {tdp or CA_XA} → {hien_tdp or CA_XA}. Trang đã nạp lại '
                         'theo thôn mới — thao tác vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần.',
                         loai='tdp', ngu_canh=self.hien_tai())

    def chup(self, tren_kho, can_dia_ban):
        db = config.DIA_BAN or None
        return NC(dia_ban=db, tdp=self.tdp_hien(), dd=config.can_dia_ban() if db and can_dia_ban else None, tren_kho=tren_kho)

    # ---- đổi (giữ khóa GHI; đang chạy việc → 423)
    def doi_dia_ban(self, dia_ban):
        with self.dv.khoa_nc.ghi():
            self.dv.viec.can_ranh()
            ds, loi = self.ds_dia_ban()
            if loi:
                raise LoiApi(502, 'loi_kho', f'Không đọc được danh sách địa bàn trên kho: {loi} — kiểm mạng rồi tải lại trang (F5); hết '
                             'hạn đăng nhập thì bấm "Đăng nhập lại".')
            db = dinh_danh.dia_ban(dia_ban, ds)
            if db != config.DIA_BAN:
                self.dv.cau_hinh.dat_dia_ban(db)
            return self.hien_tai()

    def tu_chon(self):
        """Chưa ghi địa bàn mà danh sách có → chọn địa bàn đầu tiên (như ui/app.py khi cau_hinh.json chưa có). Đã có → giữ."""
        with self.dv.khoa_nc.ghi():
            if not config.DIA_BAN and not config.CHI_DOI_TEN:
                ds, _ = self.ds_dia_ban()
                if ds:
                    self.dv.viec.can_ranh()
                    self.dv.cau_hinh.dat_dia_ban(ds[0])
            return self.hien_tai()

    def doi_tdp(self, headers, tdp):
        with self.dv.khoa_nc.ghi():
            self.dv.viec.can_ranh()
            self.kiem_cong()
            h_db = headers.get('x-gtdd-dia-ban')
            if h_db is not None and h_db != (config.DIA_BAN or ''):
                self.so_header({'x-gtdd-dia-ban': h_db}, True)        # ném 409 với câu địa bàn
            if not self.co_o_thon():
                raise dinh_danh.sai('tdp', 'Bản này không có ô Thôn / TDP.')
            ds, _ = self.ds_thon()
            moi = dinh_danh.thon(tdp, ds)
            if config.chuan_tdp(moi) != config.chuan_tdp(self.tdp_hien()):
                self.dv.cau_hinh.luu_tdp(config.DIA_BAN, moi)
            return self.hien_tai()


def _phu_thuoc(ghi, can_dia_ban=True, can_kho=True, giu_khoa=True):
    def phu_thuoc(request: Request):
        dv = request.app.state.dv
        nc = dv.ngu_canh
        dv.khoa_nc.mo_doc()
        giu = True
        try:
            tren = nc.kiem_cong(can_dia_ban=can_dia_ban, can_kho=can_kho)
            nc.so_header(request.headers, bat_buoc=ghi)
            snap = nc.chup(tren, can_dia_ban)
            if not giu_khoa:                     # tuyến dài: so + chụp xong là nhả, đổi địa bàn ở tab khác không phải chờ nó
                giu = False
                dv.khoa_nc.nha_doc()
            yield snap
        finally:
            if giu:
                dv.khoa_nc.nha_doc()
    return phu_thuoc


def nc_doc(can_dia_ban=True, can_kho=True, giu_khoa=True):
    """Phụ thuộc cho tuyến ĐỌC: ba cổng; so header nếu trình duyệt gửi (SPA luôn gửi) → NC; giữ khóa đọc tới hết yêu cầu.
    giu_khoa=False: chỉ giữ khóa lúc so header + chụp ngữ cảnh rồi nhả ngay — cho tuyến chạy lâu (xuất PDF chờ Edge tới 90 s) chỉ làm
    việc trên bản chụp `NC`, không đọc `config.DIA_BAN` nữa (mẫu `doi_ten_gcn._cong_kho`)."""
    return _phu_thuoc(False, can_dia_ban, can_kho, giu_khoa)


def nc_ghi(can_dia_ban=True, can_kho=True):
    """Phụ thuộc cho tuyến GHI / CHẠY VIỆC: như nc_doc nhưng bắt buộc header ngữ cảnh (thiếu → 422)."""
    return _phu_thuoc(True, can_dia_ban, can_kho)
