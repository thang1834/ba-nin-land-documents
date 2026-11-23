//! Hằng của `scripts/2_gcn_tracker.py` (tên sheet, tên cột, danh sách chọn, công thức, hướng dẫn). `tests/hang.rs` so với bản Python.

pub const SOURCE_SHEETS: [(&str, &str); 4] = [
    ("Đất ở - Có chủ", "Đất ở"),
    ("Đất ở - Chưa có chủ", "Đất ở"),
    ("NN - Có chủ", "Đất nông nghiệp"),
    ("NN - Chưa có chủ", "Đất nông nghiệp"),
];
pub const SHEET_DIEN: [&str; 2] = ["Đất UBND", "Đất khác"];
pub const SHEET_OCR: &str = "Hồ sơ OCR";
pub const TRACKER_SHEET: &str = "THEO DÕI";
pub const OCR_SHEET: &str = "HỒ SƠ OCR";
pub const CAC_SHEET_THUA: [&str; 2] = [TRACKER_SHEET, OCR_SHEET];
pub const CONFLICT_SHEET: &str = "Xung đột nguồn";

pub const KHOA: &str = "Mã tờ-thửa";
pub const SOURCE_COLUMNS: [&str; 13] = [
    KHOA,
    "Xã 2 cấp",
    "Xã 3 cấp",
    "Số tờ bản đồ",
    "Số thứ tự thửa đất",
    "Số tờ bản đồ (3 cấp)",
    "Số thứ tự thửa đất (3 cấp)",
    "Loại đất",
    "Mã loại đất",
    "Diện tích",
    "Thông tin chủ",
    "Địa chỉ thửa đất chi tiết",
    "Sheet nguồn",
];
pub const COT_DIEN: [&str; 4] = ["Xã 2 cấp", "Xã 3 cấp", "Số tờ bản đồ (3 cấp)", "Số thứ tự thửa đất (3 cấp)"];
pub const HO_SO_GCN: &str = "Hồ sơ GCN/GT";
pub const PHIEN_GCN: &str = "Phiên GCN/GT";
pub const DON_DKDD: &str = "Đơn ĐKĐĐ";
pub const PHIEN_DKDD: &str = "Phiên ĐKĐĐ";
pub const MANUAL_COLUMNS: [&str; 14] = [
    "Chủ sử dụng xác minh",
    "Xác minh chủ",
    "Tình trạng cấp GCN",
    "Tình trạng giấy",
    "Đã thu CCCD",
    "Đã thu GCN",
    "Lý do chưa thu",
    "Tên file CCCD",
    "Tên file GCN",
    HO_SO_GCN,
    PHIEN_GCN,
    DON_DKDD,
    PHIEN_DKDD,
    "Ghi chú",
];
pub const COT_DA_BO: [&str; 15] = [
    "TDP",
    "Tên loại đất",
    "Tên chủ",
    "Đồng sử dụng",
    "Số CCCD",
    "Ngày sinh",
    "Địa chỉ thường trú",
    "Số điện thoại",
    "Số phát hành GCN",
    "Nguồn/căn cứ",
    "Ngày xác minh",
    "Thời điểm bắt đầu sử dụng",
    "Nguồn gốc sử dụng",
    "Thời hạn đề nghị",
    "Mã hồ sơ",
];
pub const CHECK_COLUMN: &str = "Kiểm tra";
pub const KIEM_TRA_MAU: &str = concat!(
    "=IF(AND({Tình trạng cấp GCN}=\"Chưa cấp\",{Đã thu GCN}<>\"Không áp dụng\"),",
    "\"Chưa cấp GCN → Đã thu GCN phải là Không áp dụng\",",
    "IF(AND({Tình trạng giấy}=\"Báo mất\",{Lý do chưa thu}=\"\"),",
    "\"Báo mất: ghi lý do chưa thu, không đánh Không áp dụng\",",
    "IF(AND({Xác minh chủ}=\"Đã xác minh\",{Chủ sử dụng xác minh}=\"\"),",
    "\"Đã xác minh nhưng trống chủ sử dụng\",\"\")))"
);

/// `ALL_COLUMNS` = STT + cột nguồn + cột nhập tay + Kiểm tra (29 cột, A…AC).
pub const ALL_COLUMNS: [&str; 29] = [
    "STT",
    KHOA,
    "Xã 2 cấp",
    "Xã 3 cấp",
    "Số tờ bản đồ",
    "Số thứ tự thửa đất",
    "Số tờ bản đồ (3 cấp)",
    "Số thứ tự thửa đất (3 cấp)",
    "Loại đất",
    "Mã loại đất",
    "Diện tích",
    "Thông tin chủ",
    "Địa chỉ thửa đất chi tiết",
    "Sheet nguồn",
    "Chủ sử dụng xác minh",
    "Xác minh chủ",
    "Tình trạng cấp GCN",
    "Tình trạng giấy",
    "Đã thu CCCD",
    "Đã thu GCN",
    "Lý do chưa thu",
    "Tên file CCCD",
    "Tên file GCN",
    HO_SO_GCN,
    PHIEN_GCN,
    DON_DKDD,
    PHIEN_DKDD,
    "Ghi chú",
    CHECK_COLUMN,
];
pub const COMPARE_SOURCE: [&str; 8] = [
    "Xã 2 cấp",
    "Xã 3 cấp",
    "Số tờ bản đồ (3 cấp)",
    "Số thứ tự thửa đất (3 cấp)",
    "Loại đất",
    "Mã loại đất",
    "Diện tích",
    "Thông tin chủ",
];
pub const DROPDOWNS: [(&str, &[&str]); 5] = [
    ("Xác minh chủ", &["Chưa xác minh", "Đã xác minh"]),
    ("Tình trạng cấp GCN", &["Chưa xác minh", "Đã cấp", "Chưa cấp"]),
    ("Tình trạng giấy", &["Chưa rõ", "Còn giữ", "Báo mất", "Hư hỏng"]),
    ("Đã thu CCCD", &["Chưa", "Đã thu CCCD"]),
    ("Đã thu GCN", &["Chưa", "Đã thu GCN", "Không áp dụng"]),
];
pub const DEFAULTS: [(&str, &str); 5] = [
    ("Xác minh chủ", "Chưa xác minh"),
    ("Tình trạng cấp GCN", "Chưa xác minh"),
    ("Tình trạng giấy", "Chưa rõ"),
    ("Đã thu CCCD", "Chưa"),
    ("Đã thu GCN", "Chưa"),
];
pub const CONFLICT_COLUMNS: [&str; 5] = [KHOA, "Cột", "Giá trị đang theo dõi", "Giá trị nguồn mới", "Ghi chú"];
pub const GUIDE_SHEET: &str = "HƯỚNG DẪN";
pub const GUIDE: [&str; 10] = [
    "Cột xanh: lấy từ kết quả Bước 1, không sửa ở đây. Cột vàng: nhập tay, được giữ nguyên khi chạy lại script.",
    concat!(
        "Xã 2 cấp, Số tờ bản đồ, Số thứ tự thửa đất: theo đơn vị hành chính và bản đồ hiện hành (Mã tờ-thửa); Xã 3 cấp và cột \"(3 cấp)\": ",
        "theo xã cũ."
    ),
    "Xác minh chủ: Chưa xác minh / Đã xác minh. Có thông tin chủ ở BĐĐC không đồng nghĩa đã xác minh.",
    "Tình trạng cấp GCN: Chưa xác minh / Đã cấp / Chưa cấp. Thiếu thông tin chủ không đồng nghĩa chưa cấp GCN.",
    "Tình trạng giấy (chỉ khi Đã cấp): Chưa rõ / Còn giữ / Báo mất / Hư hỏng. GCN bị mất KHÔNG chuyển thành chưa cấp.",
    "Chưa cấp (đã xác minh): Đã thu GCN = Không áp dụng; thu đơn đã ký + CCCD. Báo mất: ghi Lý do chưa thu.",
    concat!(
        "Hồ sơ GCN/GT, Phiên GCN/GT: mã hồ sơ quét GCN + giấy tờ (vd AA 123456) và phiên OCR (ocr_<thôn>) — Bước 5 điền theo tờ/thửa ",
        "BĐĐC sau khi rà soát."
    ),
    concat!(
        "Đơn ĐKĐĐ, Phiên ĐKĐĐ: mã đơn đăng ký chưa có GCN (CHUACOGIAY_<mã xã>_<tờ>_<thửa>) và phiên OCR (ddk_<thôn>) — Bước 5 điền theo ",
        "tờ/thửa trên đơn."
    ),
    concat!(
        "Sheet HỒ SƠ OCR: thửa có hồ sơ GCN/GT mà bảng phân loại Bước 1 không có (thửa đã cấp GCN) — Bước 5 thêm, cùng cột với THEO DÕI, ",
        "Ghi chú ghi khác biệt giữa hồ sơ và sổ."
    ),
    "Cột Kiểm tra: công thức cảnh báo mâu thuẫn, không sửa.",
];
/// Cột vàng giữ dạng chữ (định dạng số "@") khi ghi ô — thứ tự như set của Python không quan trọng: mỗi ô một định dạng.
pub const TEXT_FORMAT_COLS: [&str; 2] = [HO_SO_GCN, DON_DKDD];
pub const SO_COLUMNS: [&str; 6] = [
    "STT",
    "Số tờ bản đồ",
    "Số thứ tự thửa đất",
    "Số tờ bản đồ (3 cấp)",
    "Số thứ tự thửa đất (3 cấp)",
    "Diện tích",
];

pub const DA_THU: &str = "Đã thu GCN";
pub const DA_THU_CCCD: &str = "Đã thu CCCD";
pub const TEN_FILE_GCN: &str = "Tên file GCN";
pub const TEN_FILE_CCCD: &str = "Tên file CCCD";

/// `DEFAULTS.get(c, '')`
pub fn mac_dinh(cot: &str) -> &'static str {
    DEFAULTS.iter().find(|x| x.0 == cot).map_or("", |x| x.1)
}

/// Chữ cột Excel của cột thứ i (từ 1): `get_column_letter`.
pub fn chu_cot(mut i: usize) -> String {
    let mut ra = Vec::new();
    while i > 0 {
        let d = (i - 1) % 26;
        ra.push(char::from(b'A' + u8::try_from(d).unwrap_or(0)));
        i = (i - 1) / 26;
    }
    ra.iter().rev().collect()
}

/// `_cong_thuc_dong(mau, r, chu_cot)`: `{Tên cột}` → chữ cột + r. Tên không có trong `chu` → KeyError như Python.
pub fn cong_thuc_dong(mau: &str, r: usize, chu: &dyn Fn(&str) -> Option<String>) -> Result<String, crate::Loi> {
    let mut ra = String::with_capacity(mau.len());
    let mut con = mau;
    while let Some(i) = con.find('{') {
        let (truoc, sau) = con.split_at(i);
        let sau = sau.get(1..).unwrap_or_default();
        match sau.find(['{', '}']) {
            Some(j) if sau.get(j..).is_some_and(|x| x.starts_with('}')) && j > 0 => {
                let ten = sau.get(..j).unwrap_or_default();
                ra.push_str(truoc);
                let c = chu(ten).ok_or_else(|| crate::Loi::KeyError(ten.to_string()))?;
                ra.push_str(&c);
                ra.push_str(&r.to_string());
                con = sau.get(j + 1..).unwrap_or_default();
            }
            _ => {
                ra.push_str(truoc);
                ra.push('{');
                con = sau;
            }
        }
    }
    ra.push_str(con);
    Ok(ra)
}
