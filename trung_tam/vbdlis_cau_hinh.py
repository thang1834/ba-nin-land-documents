"""Cấu hình VBDLIS theo địa bàn (GĐ C — kế hoạch tích hợp VBDLIS, Giai đoạn 1, 07/12/2026).

Một nguồn cấu hình cho cả ba: extension, skill và exporter (Giai đoạn 2) đều đọc cùng một cấu hình này, thay vì hard-code
từng xã như `tools/vbdlis-dien-nhanh/extension/panel.js` (`XA_DEF`) trước đây. Cấu hình sống trong cột `dia_ban.cau_hinh_vbdlis`
(JSONB, migration `20261207_8a88e8244fb0_vbdlis_cau_hinh_dia_ban.py` + sqlx `0006_vbdlis_cau_hinh_dia_ban.sql`); đọc qua
`GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh`, sửa qua `PUT /api/v1/quan-tri-dia-ban/vbdlis/cau-hinh` (chỉ quản trị viên, có nhật ký).

Quy ước:
- `phien_ban_cau_hinh` do máy chủ tự tăng mỗi lần sửa (PUT ghi đè giá trị gửi lên) — exporter / extension biết cấu hình đã đổi.
- `ngay_kiem_lai` là ngày kiểm lại lần cuối trên trang VBDLIS thật của xã đó (DOC-TRUOC §4); chưa kiểm thì để trống.
- Giá trị chưa xác minh được để `None` (không bịa số liệu) và ghi rõ trong `ghi_chu_kiem_lai`.
"""

from datetime import date

from pydantic import BaseModel, Field, field_validator

RECEIPT_NUMBER_MODES = ('thua_dau', 'noi_moi_thua')      # thua_dau: chỉ thửa đầu; noi_moi_thua: nối mọi thửa
OWNER_TYPES = ('ho_gia_dinh_chu_ho', 'ca_nhan')
RESIDENTIAL_LAND_USE_MODES = ('giu_ont', 'doi_odt')                      # giu_ont: giữ nguyên ONT; doi_odt: ONT / ONT+CLN → ODT


class Origin(BaseModel):
    """Nguồn gốc đất theo loại: đất nông nghiệp / đất ở (mã VBDLIS hoặc chữ đầy đủ, tùy xã)."""

    model_config = {'extra': 'forbid'}
    dat_nn: str | None = None
    dat_o: str | None = None


class Term(BaseModel):
    """Thời hạn sử dụng đất theo loại: đất nông nghiệp / đất ở."""

    model_config = {'extra': 'forbid'}
    dat_nn: str | None = None
    dat_o: str | None = None


class ReceiptNumber(BaseModel):
    """Mẫu số biên nhận: `{ma_dvhc}`, `{to}`, `{thua}` được thay bằng giá trị thật; `che_do` nói lấy thửa đầu hay nối mọi thửa."""

    model_config = {'extra': 'forbid'}
    mau: str | None = None
    che_do: str | None = Field(default=None, pattern='^(thua_dau|noi_moi_thua)$')


class VbdlisConfig(BaseModel):
    """Một cấu hình VBDLIS của một địa bàn. Mọi trường đều cho phép trống (None) để xã chưa kiểm lại hết vẫn lưu được mẫu
    chờ kiểm — riêng `ten` nên có để trang quản trị nhận ra xã."""

    model_config = {'extra': 'forbid'}
    ma_dvhc: str | None = Field(default=None, pattern=r'^\d{5}$')
    ma_vbdlis: str | None = None                 # giá trị ô Phường/Xã trên VBDLIS (mã như '7519' hoặc tên như ở Việt Yên)
    ten: str | None = None
    quy_trinh: str | None = None
    dieu_kien: str | None = None                 # điều kiện cấp giấy
    nguon_goc: Origin = Origin()
    thoi_han: Term = Term()
    so_bien_nhan: ReceiptNumber = ReceiptNumber()
    kieu_chu: str | None = Field(default=None, pattern='^(ho_gia_dinh_chu_ho|ca_nhan)$')
    mdsd_dat_o: str | None = Field(default=None, pattern='^(giu_ont|doi_odt)$')
    ghi_chu_kiem_lai: list[str] = []
    phien_ban_cau_hinh: int = Field(default=1, ge=0)
    ngay_kiem_lai: str | None = Field(default=None, pattern=r'^\d{4}-\d{2}-\d{2}$')

    @field_validator('ngay_kiem_lai')
    @classmethod
    def _real_date(cls, value):
        if value is not None:
            date.fromisoformat(value)               # '2026-13-99' khớp mẫu nhưng không phải ngày thật
        return value


# --------------------------------------------------------------------------- mẫu gieo sẵn (theo ma_xa)
# Cẩm Lý: đúng giá trị hard-code của panel.js XA_DEF.np + SKILL.md §0 + README của bộ tool (chính các giá trị đó ghi rõ là lấy
# theo flow Nghĩa Phương, chưa kiểm lại trên trang VBDLIS thật của Cẩm Lý — xem ghi_chu_kiem_lai).
CAM_LY_TEMPLATE = {
    'ma_dvhc': '07519',
    'ma_vbdlis': '7519',
    'ten': 'Xã Cẩm Lý',
    'quy_trinh': 'BNI_XA_KH2959_DK_KCG',
    'dieu_kien': '3',
    'nguon_goc': {'dat_nn': '3', 'dat_o': '2'},
    'thoi_han': {'dat_nn': 'năm 2076', 'dat_o': 'Lâu dài'},
    'so_bien_nhan': {'mau': 'KH2959.{ma_dvhc}.{to}.{thua}', 'che_do': 'thua_dau'},
    'kieu_chu': 'ho_gia_dinh_chu_ho',
    'mdsd_dat_o': 'giu_ont',
    'ghi_chu_kiem_lai': ['Các giá trị lấy theo flow Nghĩa Phương (panel.js XA_DEF.np) — chưa kiểm lại trên trang VBDLIS thật của Cẩm Lý (DOC-TRUOC §4).'],
    'phien_ban_cau_hinh': 1,
    'ngay_kiem_lai': None,
}

# Việt Yên: đúng XA_DEF.vy của panel.js (thoi_han '50 năm', nguồn gốc chữ đầy đủ, ONT → ODT) + mã ĐVHC 07777 theo QĐ 19/2025/QĐ-TTg.
# Số biên nhận nối mọi thửa chỉ có trong ghi chú panel.js (npData) và ví dụ tên file — chưa có code mẫu nối nhiều thửa.
VIET_YEN_TEMPLATE = {
    'ma_dvhc': '07777',
    'ma_vbdlis': 'Phường Việt Yên (Phường Bích Động - Thị xã Việt Yên cũ)',
    'ten': 'Phường Việt Yên',
    'quy_trinh': 'XA_KH2959',
    'dieu_kien': 'Chưa đủ điều kiện cấp giấy',
    'nguon_goc': {'dat_nn': 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất',
                  'dat_o': 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất'},
    'thoi_han': {'dat_nn': '50 năm', 'dat_o': 'Lâu dài'},
    'so_bien_nhan': {'mau': 'KH2959.{ma_dvhc}.{to}.{thua}', 'che_do': 'noi_moi_thua'},
    'kieu_chu': 'ca_nhan',
    'mdsd_dat_o': 'doi_odt',
    'ghi_chu_kiem_lai': ['Số biên nhận nối mọi thửa — chỉ có trong ghi chú panel.js (npData) và ví dụ tên file, chưa có code mẫu nối nhiều thửa; kiểm lại dạng nối chính xác trên VBDLIS thật.',
                         'Mã ĐVHC 07777 theo QĐ 19/2025/QĐ-TTg (phường Việt Yên).'],
    'phien_ban_cau_hinh': 1,
    'ngay_kiem_lai': None,
}

# Nghĩa Phương: flow gốc của bản Cẩm Lý, nhưng trong repo KHÔNG có một giá trị nào của riêng Nghĩa Phương (không mã ĐVHC, không ô
# Phường/Xã, không quy trình, không nguồn gốc / thời hạn) — chỉ có tên flow. Mẫu này KHÔNG gieo vào CSDL (không biết mã ĐVHC để
# gắn vào dòng dia_ban nào); quản trị viên điền sau khi kiểm lại trên VBDLIS thật rồi lưu bằng PUT.
NGHIA_PHUONG_TEMPLATE = {
    'ma_dvhc': None,
    'ma_vbdlis': None,
    'ten': 'Nghĩa Phương',
    'quy_trinh': None,
    'dieu_kien': None,
    'nguon_goc': {'dat_nn': None, 'dat_o': None},
    'thoi_han': {'dat_nn': None, 'dat_o': None},
    'so_bien_nhan': {'mau': None, 'che_do': None},
    'kieu_chu': None,
    'mdsd_dat_o': None,
    'ghi_chu_kiem_lai': ['Chưa biết mã ĐVHC — cần kiểm lại trên VBDLIS thật.',
                         'Quy trình, điều kiện, nguồn gốc, thời hạn, mẫu số biên nhận, kiểu chủ, MĐSD đất ở đều chưa xác minh được — không có trong repo; kiểm lại trên VBDLIS thật trước khi dùng.'],
    'phien_ban_cau_hinh': 1,
    'ngay_kiem_lai': None,
}

# Mẫu gieo được vào CSDL (khóa theo ma_xa — migration gieo đúng hai dòng này).
TEMPLATE_BY_COMMUNE_CODE = {'07519': CAM_LY_TEMPLATE, '07777': VIET_YEN_TEMPLATE}


def config_out(locality):
    """Trả lời của GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh: cấu hình đang lưu trong CSDL (không qua mặc định hard-code)."""
    return {'dia_ban_id': locality.id, 'ma': locality.ma, 'ma_xa': locality.ma_xa, 'cau_hinh': locality.cau_hinh_vbdlis or {}}
