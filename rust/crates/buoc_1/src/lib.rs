//! Phần tính của Bước 1 (`scripts/1_process_land_data.py`): cùng đầu vào thì cùng dòng in, mã thoát, nhật ký phan_loai.json và cùng
//! sổ ra (từng ô, kiểu, gộp, độ rộng, danh sách chọn) với bản Python. Không đọc ghi file: bên gọi đọc xlsx (như `excel_io.load_values`,
//! `da_lam.doc_file`, sổ read_only), đưa vào bảng ô trong bộ nhớ, rồi ghi các `trang::Trang` trả về (crate xlsx). Cấu hình địa bàn
//! (thôn, tờ, thôn cũ) và danh mục loại đất là tham số.
//!
//! Hai chế độ: [`phan_loai::phan_loai`] + [`phan_loai::ket_thuc`] (gộp → lọc → phân loại → sổ PHAN_LOAI_DAT.xlsx) và
//! [`tach::chay_tach`] (--tach-theo-thon / --tach-theo-thon-cu, kể cả --loc-chu). [`cua::goi`] nhận / trả JSON của file ca.
//!
//! Chỗ dễ sai khi làm trùng bản Python (pandas 3.0.6, numpy 2.5.1, openpyxl 3.1.5 — constraints.txt), đã đo và làm theo:
//! - **Kiểu cột suy từ giá trị** (`bang::suy`): int lẫn ô trống → float64 nên 12 thành 12.0 (`str` → '12.0', khóa tờ_thửa vẫn bỏ '.0');
//!   chuỗi lẫn ô trống → dtype str, ô trống thành **nan** chứ không phải None; bool lẫn ô trống → object; ngày lẫn trống → datetime64.
//! - **Ba đường lấy giá trị khác nhau**: `df.loc[nhãn]` trả vô hướng numpy (repr `np.float64(120.5)`, `np.int64(5)`, `np.True_`),
//!   `iterrows()` trả vô hướng Python nhưng dòng chỉ có chuỗi / None / nan bị suy lại thành dtype str (None → nan), `apply(axis=1)` không
//!   suy lại. Câu "Khác biệt" lấy dòng giữ bằng `.loc`, dòng bỏ bằng `iterrows` nên có dạng "Diện tích: np.float64(120.5) ≠ 120.0".
//! - **`str(x or '')`**: nan là truthy nên ô trống của cột chuỗi / số ra 'nan': mã loại đất trống ở cột str thành lý do
//!   'Mã loại đất "nan" không có trong danh mục' (cột object thì 'Trống mã loại đất'); hai dòng trùng cùng trống Tên chủ vẫn có thể ra
//!   khác biệt "None ≠ nan".
//! - **`pd.concat`**: kiểu gộp theo cặp (`bang::kieu_noi`): int + bool → int (True thành 1), float + bool → float nhưng bool + float →
//!   object, cột chỉ có ở một file → int thành float, bool thành object; bảng rỗng vẫn góp kiểu. Cột theo thứ tự file mới rồi cột thêm.
//! - **Bảng rỗng sau một bước lọc làm bản Python chết** (giữ nguyên, ghi ở `phan_loai.rs`): `Series.apply` trên cột rỗng giữ kiểu cột,
//!   mặt nạ không phải bool thì `df[mặt nạ]` thành chọn cột — bảng mất hết cột. Hết dòng trước bước 4 → KeyError '_key' ở bước 5;
//!   mọi dòng là UBND → ValueError (`int('')` khi `_key` là str) hoặc KeyError ở bước 6; mọi dòng đã xử lý mà cột chủ là ngày →
//!   TypeError ở bước 7. File TDP không có dòng dữ liệu nào cũng rơi vào ca đầu.
//! - **Cột "Lý do" của Cần rà soát** đứng trước `_chu` / Loại đất / Có chủ khi dòng rà soát đầu tiên là dòng thiếu khóa / thu hồi lạ
//!   (cột dựng theo thứ tự gặp khóa của các dict dòng).
//! - **Cờ thu hồi ghép từ sheet con**: khóa '' (dòng thiếu tờ / thửa ở sheet con) cũng thành cờ, nên mọi dòng thiếu khóa ở sheet chính
//!   bị coi là thu hồi; map ra float64 (1.0 / nan) khi có dòng không cờ.
//! - **openpyxl**: `merge_cells` biến ô (trừ ô đầu) thành ô gộp — gán giá trị vào ô gộp là AttributeError, cột Số thửa đứng trước Số tờ
//!   là ValueError; vùng gộp nằm gọn trong vùng đã có thì không thêm. Ký tự điều khiển trong chuỗi → IllegalCharacterError. Gán ngày giờ
//!   tự đặt dạng 'yyyy-mm-dd h:mm:ss', pandas đặt lại 'YYYY-MM-DD HH:MM:SS'; time thì pandas ghi thành chuỗi. Ô thiếu pandas ghi ''.
//! - **Thứ tự**: dict Python giữ thứ tự chèn (khóa trùng: vị trí lần đầu, giá trị lần sau) — ở đây là `Vec` cặp; `sorted` chuỗi theo mã
//!   ký tự = theo byte UTF-8. `str.lower()` / `upper()` / `casefold()` dùng bản Unicode của Rust / crate loi.
//! - **Độ rộng cột**: khóa so bằng "chứa" theo thứ tự bảng ('Số tờ bản đồ (3 cấp)' → 12), cột C / D nhân 1,5 sau cùng (kể cả cột địa
//!   chỉ đã tính theo độ dài, tối đa 255 trước khi nhân), cột chưa đặt có mặc định 13.
//!
//! Đầu vào ngoài phạm vi (số nguyên quá 64 bit, số không hữu hạn, tên cột trùng sau khi đánh số, ô kiểu lạ) → `Loi::KhongChac`: dùng bản
//! Python. Lỗi Python thật (traceback) → [`Thoat::Hong`] với tên ngoại lệ, mã 1.

pub mod bang;
pub mod cua;
pub mod doc;
pub mod gia;
pub mod j;
pub mod phan_loai;
pub mod tach;
pub mod trang;
pub mod xuat;

pub use loi::{Kq, Loi};

pub const COL_TO: &str = "Số tờ bản đồ";
pub const COL_THUA: &str = "Số thứ tự thửa đất";
pub const COL_TO_3: &str = "Số tờ bản đồ (3 cấp)";
pub const COL_THUA_3: &str = "Số thứ tự thửa đất (3 cấp)";
pub const COL_CHU: &str = "Thông tin chủ";
pub const COL_TEN_CHU: &str = "Tên chủ";
pub const COL_DIA_CHI: &str = "Địa chỉ thửa đất chi tiết";
pub const COL_DIEN_TICH: &str = "Diện tích";
pub const COL_MA: &str = "Mã loại đất";
pub const COL_THU_HOI: &str = "Đã thu hồi";
pub const COL_NGUON: &str = "Nguồn";
pub const COL_TDP: &str = "TDP";
/// config.TU_KHOA_UBND
pub const TU_KHOA_UBND: &str = "UBND";
pub const DA_XU_LY_SHEET_DEFAULT: &str = "BIEU 01";

/// Lệnh dừng như script: `Loi` = `raise SystemExit(câu)` (câu ra stderr, mã 1); `Hong` = bản Python chết bằng ngoại lệ (tên loại, mã 1).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Thoat {
    Loi(String),
    Hong(&'static str),
}

/// stdout của lệnh (mỗi `print` một dòng).
#[derive(Debug, Clone, Default)]
pub struct Ra {
    pub chu: String,
}

impl Ra {
    pub fn in_(&mut self, dong: &str) {
        self.chu.push_str(dong);
        self.chu.push('\n');
    }
}

/// Danh mục loại đất {mã: tên} (`land_names` của script: mục A của land-classification-codes.json + BHK, RSN).
#[derive(Debug, Clone, Default)]
pub struct DanhMuc(pub Vec<(String, String)>);

impl DanhMuc {
    pub fn ten(&self, ma: &str) -> Option<&str> {
        self.0.iter().find(|(k, _)| k == ma).map(|(_, v)| v.as_str())
    }
}

/// Kiểm tham số của main() sau argparse: câu `parser.error` (mã 2), None là được.
pub fn kiem_tham_so(co_moi: bool, tach: bool, roi_buoc_2: bool, loc_chu_tat_ca: bool) -> Option<&'static str> {
    if roi_buoc_2 && tach {
        return Some("--roi-buoc-2 chỉ dùng ở chế độ phân loại (không cùng --tach-theo-thon / --tach-theo-thon-cu)");
    }
    if !co_moi && !tach {
        return Some("cần --moi (file TDP mới), hoặc --tach-theo-thon / --tach-theo-thon-cu để tách kết quả đã có theo thôn");
    }
    if !loc_chu_tat_ca && !tach {
        return Some("--loc-chu chỉ dùng cùng --tach-theo-thon / --tach-theo-thon-cu");
    }
    None
}
