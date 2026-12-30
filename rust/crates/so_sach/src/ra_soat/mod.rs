//! Bảng rà soát `ra_soat*.xlsx` (scripts/ocr/review.py): hằng số cột, cách đọc / ghi giá trị một ô, màu hàng và ô vàng.
//!
//! Dòng là `loi::gia::Tu` cùng khóa với dict của bản Python ('_id', '_ma_ho_so', chữ cột…).

pub(crate) mod doc;
mod ghi;

use std::sync::LazyLock;

use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::py;
use regex::Regex;
use xlsx::{GiaTri, Luc};

pub use doc::{cac_id, doc, doc_byte};
pub use ghi::{DongCu, Noi, cap_nhat, mo_ghi, noi, sua, tao, xoa, xoa_dong};

use crate::gia::{chu_o, chu_v, luc_ngay};
use crate::{Kq, khong_chac};

pub const SHEET: &str = "Rà soát";
pub const CHUA: &str = "Chưa kiểm";
pub const DA: &str = "Đã kiểm";
pub const LOAI: &str = "Loại bỏ";
pub const TRANG_THAI: [&str; 3] = [CHUA, DA, LOAI];

pub const META: [&str; 10] = [
    "ID dòng",
    "Mã hồ sơ",
    "Trạng thái rà soát",
    "Ghi chú người kiểm",
    "Phân loại C,D,I,J (OCR)",
    "Quan hệ theo tài liệu",
    "Vấn đề tự phát hiện",
    "File GCN",
    "File GT",
    "Trang GCN / GT",
];
/// (khóa dòng, tiêu đề) của các cột thông tin (`_META_DOC`).
pub const META_DOC: [(&str, &str); 6] = [
    ("_phan_loai", "Phân loại C,D,I,J (OCR)"),
    ("_rel", "Quan hệ theo tài liệu"),
    ("_issues", "Vấn đề tự phát hiện"),
    ("_file_gcn", "File GCN"),
    ("_file_gt", "File GT"),
    ("_so_trang", "Trang GCN / GT"),
];
/// (chữ cột báo cáo, tên) — `DATA_COLUMNS`.
pub const COT: [(&str, &str); 31] = [
    ("C", "Số phát hành GCN"),
    ("D", "Ngày cấp GCN"),
    ("E", "Số vào sổ GCN"),
    ("H", "Họ và tên"),
    ("I", "Số định danh / CCCD"),
    ("J", "Ngày sinh"),
    ("K", "Giới tính"),
    ("L", "Địa chỉ thường trú"),
    ("M", "Pháp nhân trên GCN"),
    ("N", "Vai trò pháp nhân"),
    ("O", "Tên người SD hiện tại"),
    ("P", "CCCD người SD hiện tại"),
    ("Q", "Địa chỉ người SD hiện tại (2 cấp)"),
    ("R", "Lý do thay đổi"),
    ("T", "Số tờ ghi trên GCN"),
    ("U", "Số thửa ghi trên GCN"),
    ("V", "Số tờ BĐĐC"),
    ("W", "Số thửa BĐĐC"),
    ("X", "Địa chỉ thửa đất"),
    ("Z", "Loại đất 1"),
    ("AA", "Diện tích 1"),
    ("AB", "Nguồn gốc 1"),
    ("AE", "Loại đất 2"),
    ("AF", "Diện tích 2"),
    ("AG", "Nguồn gốc 2"),
    ("AJ", "Loại đất 3"),
    ("AK", "Diện tích 3"),
    ("AL", "Nguồn gốc 3"),
    ("AY", "Phân loại thửa đất"),
    ("AZ", "Số CMND trên GCN"),
    ("_thoi_han", "Thời hạn trên GCN (ghi chú, không vào báo cáo)"),
];
const COT_NGAY: [&str; 2] = ["D", "J"];
/// J nhập tự do: chữ khác ngày vẫn giữ.
const COT_NGAY_TU_DO: &str = "J";
const COT_SO: [&str; 3] = ["AA", "AF", "AK"];
const COT_CHU: [&str; 9] = ["C", "E", "I", "P", "T", "U", "V", "W", "AZ"];
const COT_CHINH: [&str; 8] = ["C", "D", "H", "I", "J", "T", "U", "AA"];
const REL_DO: [&str; 3] = ["Trên GCN, thiếu GT", "Không đọc được người nào", "Thẻ không đọc được số định danh"];
const REL_XANH: [&str; 4] = [
    "Chủ trên GCN (",
    "Chỉ có GT, chưa thấy tên trên GCN",
    "Đơn ĐKĐĐ và thẻ CCCD lệch",
    "Trên GCN; thẻ GT là người sử dụng hiện tại (O/P/Q)",
];
const VAN_DE_VANG: [&str; 7] = [
    "mờ",
    "viết tay",
    "không đọc được",
    "hai lượt đọc",
    "không chuẩn hóa",
    "không đủ ngày",
    "suy ra từ dòng thôn",
];
pub const VANG: &str = "FFFFFF00";
const HANG_DO: &str = "FFFFC7CE";
const HANG_XANH: &str = "FFC6EFCE";
const HANG_VANG: &str = "FFFFEB9C";
pub const HUONG_DAN: [&str; 16] = [
    "Cột xanh: thông tin nhận dạng dòng và cảnh báo tự động — không sửa (trừ Trạng thái và Ghi chú người kiểm).",
    "Cột vàng: giá trị máy đọc. Đối chiếu với ảnh trang trong ho_so/<Mã hồ sơ>/ (file, trang ghi ở cột File / Trang) và SỬA TRỰC TIẾP vào ô.",
    "Hàng tô đỏ: hồ sơ thiếu GCN/GT, trang chưa OCR được, người không có thẻ GT, hoặc không đọc được thông tin nào của GCN/GT.",
    "Hàng tô xanh lục: GCN và GT không khớp (tên, số giấy tờ cùng loại) hoặc có chuyển nhượng / thừa kế / tặng cho.",
    "Hàng tô vàng nhạt: đã quét được nhưng thiếu trường quan trọng, đọc mờ hoặc chữ viết tay không chắc — xem cột Vấn đề.",
    "Ô tô vàng: trống hoặc đọc mờ. Dòng không có căn cứ (thẻ rác, trang trắng) → Trạng thái = Loại bỏ.",
    "Trạng thái rà soát: Chưa kiểm (mặc định) / Đã kiểm / Loại bỏ. GĐ 5 chỉ xuất bình thường khi mọi dòng đã kiểm.",
    "Thêm dòng mới cho người/thửa máy không đọc được: để trống ID dòng, điền Mã hồ sơ và các cột dữ liệu, đặt Đã kiểm.",
    "Ngày nhập dạng ngày đầy đủ dd/mm/yyyy; J (ngày sinh) chỉ có năm thì ghi năm (1965), chữ khác được giữ nguyên nhưng tính là chưa đủ ngày. \
     Số định danh/mã là chữ (giữ 0 đầu); I: gõ số CCCD, người đã chết ghi Chết.",
    "Ký hiệu đất cũ trên GCN (T, Vườn, RT.S, Lúa, Màu, Ao) đã tự quy đổi sang mã hiện hành (ONT, CLN, RSX, LUC, HNK, NTS): ô Loại đất tô vàng \
     kèm ghi chú ở cột Vấn đề — đối chiếu ảnh, sửa nếu sai (ví dụ Lúa là LUK).",
    "H = tên trên GCN (tên đã đính chính nếu trang Những thay đổi có đính chính). I/J: thẻ GT cùng tên với H → CCCD 12 số / ngày sinh trên GT; \
     không có → số giấy tờ / năm sinh trên GCN; không có → để trống. K theo danh xưng GCN (Ông = Nam, Bà = Nữ); L = địa chỉ thường trú ghi \
     trên GCN. M/N theo dòng tên chủ trên GCN (Hộ gia đình: Chủ hộ, Vợ/Chồng, Thành viên; Cá nhân; Vợ chồng).",
    "Trang Những thay đổi có chuyển nhượng / tặng cho / thừa kế / phân chia…: H–N là NGƯỜI NHẬN ở lần thay đổi cuối (tên, số giấy tờ, năm \
     sinh, danh xưng, địa chỉ ghi trong dòng thay đổi; I/J theo thẻ GT cùng tên nếu có), chủ cũ không lập dòng (tên ở cột Vấn đề). Chỉ \
     chuyển một phần thửa (giảm diện tích / phần còn lại) thì giữ chủ ở trang cấp. Có chuyển quyền thì O/P/Q/R máy để trống.",
    "Không có chuyển quyền mà thẻ GT là của người khác (không thẻ nào khớp chủ trên GCN): H–N theo GCN, O/P/Q là người trên thẻ GT (tên, số \
     CCCD, nơi thường trú đổi sang 2 cấp — không đổi được thì giữ như thẻ, ô Q tô vàng); nhiều chủ / nhiều thẻ ghép theo thứ tự, thẻ thừa \
     ghi ở cột Vấn đề. R máy để trống.",
    "T/U theo GCN (\"—\", \"0\", \"00\", tên thôn, \"Mảnh trích đo\" → để trống); V quy đổi từ T theo bảng của xã, W = U. X giữ địa chỉ như \
     GCN. AB/AG/AL tính theo sổ đỏ (cấp trước 10/12/2009) / sổ hồng và loại đất ở — màu bìa khác thì sửa. AZ = số CMND ghi trên GCN.",
    "Mỗi người trên GCN một dòng × mỗi thửa (GCN đã chuyển quyền: mỗi người nhận một dòng × mỗi thửa); lặp thông tin thửa, không cộng diện \
     tích.",
    "GĐ 5 sẽ ghi vào DoiChieu mọi ô người kiểm sửa khác giá trị máy đọc (cũ → mới) cùng Ghi chú người kiểm.",
];
pub const TAB_BO_QUA: &str = "File bỏ qua - cảnh báo";
pub const TAB_HO_SO: &str = "Hồ sơ";
pub const TAB_HUONG_DAN: &str = "HƯỚNG DẪN";
pub const COT_BO_QUA: [&str; 5] = ["Mã hồ sơ", "Tên file", "Trạng thái", "Lý do", "Cảnh báo"];
pub const KHOA_BO_QUA: [&str; 5] = ["ma_ho_so", "ten_file", "trang_thai", "ly_do", "canh_bao"];

/// `\s` của Python (cả U+001C…U+001F).
const S: &str = r"[\s\x1c-\x1f]";

#[allow(clippy::expect_used)] // mẫu viết sẵn, cargo test chạy qua
static SO_KHAC: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"Số giấy tờ trên GCN \((\d+)\) khác GT \((\d+)\)").expect("mẫu viết sẵn"));
#[allow(clippy::expect_used)]
static CHUYEN_QUYEN: LazyLock<Regex> = LazyLock::new(|| {
    let m = r"tang~*cho|thua~*ke|chuyen~*nhuong|chuyen~*quyen|nhan~*chuyen|tai~*san~*rieng|phan~*chia";
    Regex::new(&m.replace('~', S)).expect("mẫu viết sẵn")
});
#[allow(clippy::expect_used)]
static CONG_THUC_MOT_O: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^=\$?([A-Z]{1,3})\$?(\d+)$").expect("mẫu viết sẵn"));

/// `data_header`: 'C · Số phát hành GCN'; cột nội bộ chỉ ghi tên.
pub fn tieu_de(c: &str, ten: &str) -> String {
    if c.starts_with('_') {
        ten.to_string()
    } else {
        format!("{c} · {ten}")
    }
}

/// `_number_format`
pub fn dang_so(c: &str) -> Option<&'static str> {
    if COT_NGAY.contains(&c) {
        Some("dd/mm/yyyy")
    } else if COT_CHU.contains(&c) {
        Some("@")
    } else if COT_SO.contains(&c) {
        Some("0.0")
    } else {
        None
    }
}

/// `nam_sinh` với giá trị ô / Python: năm trơn 1800–2100 → chuỗi năm, khác → ''.
fn nam_sinh_so(x: f64) -> String {
    if x.fract() == 0.0 && (1800.0..=2100.0).contains(&x) {
        format!("{x:.0}")
    } else {
        String::new()
    }
}

fn nam_sinh_v(v: &V) -> String {
    match v.that() {
        #[allow(clippy::cast_precision_loss)]
        V::So(n) => nam_sinh_so(*n as f64),
        V::Thuc(x) => nam_sinh_so(*x),
        V::Chu(s) => py::cat(loi::ngay::nam_sinh(s)).to_string(),
        _ => String::new(),
    }
}

fn nam_sinh_o(g: &GiaTri) -> String {
    match g {
        #[allow(clippy::cast_precision_loss)]
        GiaTri::Nguyen(n) => nam_sinh_so(*n as f64),
        GiaTri::Thuc(x) => nam_sinh_so(*x),
        GiaTri::Chu(s) | GiaTri::Loi(s) => py::cat(loi::ngay::nam_sinh(s)).to_string(),
        _ => String::new(),
    }
}

/// `float(v)` của giá trị Python; None = lỗi.
fn so_thuc_v(v: &V) -> Option<f64> {
    match v.that() {
        V::Dung(b) => Some(f64::from(u8::from(*b))),
        #[allow(clippy::cast_precision_loss)]
        V::So(n) => Some(*n as f64),
        V::Thuc(x) => Some(*x),
        V::Chu(s) => py::float(s),
        _ => None,
    }
}

/// `_cell_value`: giá trị dòng → giá trị ghi vào ô (None: ô trống).
pub fn gia_tri_ghi(c: &str, v: &V) -> Kq<GiaTri> {
    let v = v.that();
    if v.trong() {
        return Ok(GiaTri::Rong);
    }
    if COT_NGAY.contains(&c) {
        if let V::Ngay(n) = v {
            return Ok(luc_ngay(*n));
        }
        let mut s = nam_sinh_v(v);
        if s.is_empty() && c == COT_NGAY_TU_DO {
            s = chu_v(v)?;
        }
        return Ok(if s.is_empty() { GiaTri::Rong } else { GiaTri::Chu(s) });
    }
    if COT_SO.contains(&c) {
        return match so_thuc_v(v) {
            Some(x) if x.is_finite() => Ok(GiaTri::Thuc(x)),
            Some(_) => khong_chac("số không hữu hạn"),
            None => Ok(GiaTri::Rong),
        };
    }
    Ok(GiaTri::Chu(v.str()?))
}

/// `float(v)` của giá trị ô; None = lỗi.
fn so_thuc_o(g: &GiaTri) -> Option<f64> {
    match g {
        GiaTri::Dung(b) => Some(f64::from(u8::from(*b))),
        #[allow(clippy::cast_precision_loss)]
        GiaTri::Nguyen(n) => Some(*n as f64),
        GiaTri::Thuc(x) => Some(*x),
        GiaTri::Chu(s) | GiaTri::Loi(s) => py::float(s),
        _ => None,
    }
}

/// `_norm_read`: giá trị ô (data_only) → giá trị dòng đọc ra.
pub fn gia_tri_doc(c: &str, g: &GiaTri) -> Kq<V> {
    if *g == GiaTri::Rong {
        return Ok(V::from(""));
    }
    if COT_NGAY.contains(&c) {
        match g {
            GiaTri::Luc(Luc::NgayGio(n)) => return Ok(V::Ngay(n.ngay)),
            GiaTri::Luc(Luc::Ngay(n)) => return Ok(V::Ngay(*n)),
            _ => {}
        }
        let nam = nam_sinh_o(g);
        if !nam.is_empty() || c != COT_NGAY_TU_DO {
            return Ok(V::Chu(nam));
        }
        // validate.to_date(v): str(v or '')
        let co = !matches!(g, GiaTri::Dung(false) | GiaTri::Nguyen(0) | GiaTri::Luc(Luc::Khoang(0)))
            && !matches!(g, GiaTri::Thuc(x) if *x == 0.0);
        let s = if co { crate::gia::str_o(g)? } else { String::new() };
        if let Some(n) = loi::ngay::ngay(&s) {
            return Ok(V::Ngay(n));
        }
        return Ok(V::Chu(chu_o(g)?));
    }
    if COT_SO.contains(&c) {
        return Ok(so_thuc_o(g).map_or_else(|| V::from(""), V::Thuc));
    }
    let s = chu_o(g)?;
    if COT_CHU.contains(&c)
        && let Some(t) = s.strip_suffix(".0")
        && py::isdigit(t)
    {
        return Ok(V::Chu(t.to_string()));
    }
    Ok(V::Chu(s))
}

/// Cột quan trọng của dòng: dòng đơn ĐKĐĐ không có D.
fn cot_chinh(r: &Tu) -> Kq<Vec<&'static str>> {
    let don = loi::quy_tac::la_dong_ddk(r)?;
    Ok(COT_CHINH.iter().copied().filter(|c| !don || *c != "D").collect())
}

fn trong(r: &Tu, k: &str) -> bool {
    r.lay(k).is_none_or(V::trong)
}

/// `str(r.get(k) or '')`
fn chu_khoa(r: &Tu, k: &str) -> Kq<String> {
    Ok(r.lay(k).map(V::str_hoac).transpose()?.unwrap_or_default())
}

/// `r.get('_issues', [])` — danh sách chữ.
fn van_de(r: &Tu) -> Kq<Vec<&str>> {
    match r.lay("_issues").map(V::that) {
        None => Ok(Vec::new()),
        Some(V::Ds(d) | V::Bo(d)) => d
            .iter()
            .map(|x| x.chu().map_or_else(|| khong_chac("vấn đề không phải chữ"), Ok))
            .collect(),
        Some(_) => khong_chac("vấn đề không phải danh sách"),
    }
}

/// `_low_conf`
fn tin_thap(r: &Tu, c: &str) -> Kq<bool> {
    let f = match r.lay("_fields_src").map(V::that) {
        None => return Ok(false),
        Some(f @ V::Tu(_)) => f,
        Some(f) if !f.co() => return Ok(false),
        Some(_) => return khong_chac("_fields_src không phải dict"),
    };
    let src = match f.lay(c).map(V::that) {
        None => return Ok(false),
        Some(s @ V::Tu(_)) => s,
        Some(s) if !s.co() => return Ok(false),
        Some(_) => return khong_chac("nguồn ô không phải dict"),
    };
    Ok(match src.lay("conf").map(V::that) {
        None => false,
        Some(V::So(n)) => *n < 70,
        Some(V::Thuc(x)) => *x < 70.0,
        Some(V::Dung(_)) => true,
        Some(_) => return khong_chac("độ tin cậy lạ"),
    })
}

/// `o_vang`: cột tô vàng của một dòng Bước 4.
pub fn o_vang(r: &Tu) -> Kq<Vec<&'static str>> {
    let bat_buoc = loi::quy_tac::cot_bat_buoc(r)?;
    let chinh = cot_chinh(r)?;
    let mut ra = Vec::new();
    for (c, _) in COT {
        let thieu = bat_buoc.contains(&c) && (trong(r, c) || (c == "J" && !matches!(r.lay("J").map(V::that), Some(V::Ngay(_)))));
        let rong = gia_tri_ghi(c, r.lay(c).unwrap_or(&V::Rong))? == GiaTri::Rong && chinh.contains(&c);
        if rong || tin_thap(r, c)? || thieu {
            ra.push(c);
        }
    }
    Ok(ra)
}

/// `_khong_khop_hoac_chuyen_quyen`
fn lech_hay_chuyen(r: &Tu) -> Kq<bool> {
    let rel = chu_khoa(r, "_rel")?;
    if REL_XANH.iter().any(|x| rel.starts_with(x)) || rel.contains("số gần giống") {
        return Ok(true);
    }
    for i in van_de(r)? {
        let khac = SO_KHAC.captures(i).is_some_and(|m| py::dai(&m[1]) == py::dai(&m[2]));
        if khac || i.contains("số giấy tờ ở phần biến động") || CHUYEN_QUYEN.is_match(&loi::chu::fold(i)) {
            return Ok(true);
        }
    }
    Ok(CHUYEN_QUYEN.is_match(&loi::chu::fold(&chu_khoa(r, "AB")?)))
}

/// `muc_canh_bao` → màu nền cả hàng (None: không tô).
pub fn mau_hang(r: &Tu) -> Kq<Option<&'static str>> {
    let rong: Vec<&str> = cot_chinh(r)?.into_iter().filter(|c| trong(r, c)).collect();
    let rel = chu_khoa(r, "_rel")?;
    let co = |k| r.lay(k).is_some_and(V::co);
    let hang_do = r.lay("_phan_loai").and_then(V::chu) == Some("Chưa OCR xong")
        || !co("_file_gcn")
        || !co("_file_gt")
        || REL_DO.iter().any(|x| rel.starts_with(x))
        || ["C", "T", "U"].iter().all(|c| rong.contains(c))
        || ["H", "I", "J"].iter().all(|c| rong.contains(c));
    if hang_do {
        return Ok(Some(HANG_DO));
    }
    if lech_hay_chuyen(r)? {
        return Ok(Some(HANG_XANH));
    }
    if !rong.is_empty() {
        return Ok(Some(HANG_VANG));
    }
    for (c, _) in COT {
        if tin_thap(r, c)? {
            return Ok(Some(HANG_VANG));
        }
    }
    if van_de(r)?.iter().any(|i| VAN_DE_VANG.iter().any(|k| i.contains(k))) {
        return Ok(Some(HANG_VANG));
    }
    Ok(None)
}

/// `da_ra_soat`: dòng đã có người kiểm đụng tới. `may`: dòng máy đọc lúc OCR (None: không còn để so → coi là đã rà soát).
pub fn da_ra_soat(trang_thai: &str, ghi_chu: &str, gia_tri: &Tu, may: Option<&Tu>) -> Kq<bool> {
    let Some(may) = may else { return Ok(true) };
    let tt = if trang_thai.is_empty() { CHUA } else { trang_thai };
    if tt != CHUA || !ghi_chu.is_empty() {
        return Ok(true);
    }
    for (c, _) in COT {
        let ghi = match gia_tri_ghi(c, may.lay(c).unwrap_or(&V::Rong))? {
            GiaTri::Chu(s) => GiaTri::Chu(xlsx::sach(&s)),
            g => g,
        };
        let a = gia_tri_doc(c, &ghi)?;
        let b = gia_tri.lay(c).cloned().unwrap_or_else(|| V::from(""));
        let bang = match (&a, &b) {
            (V::Thuc(x), V::Thuc(y)) => (x - y).abs() < 1e-9 || x == y,
            _ => a.bang(&b)?,
        };
        if !bang {
            return Ok(true);
        }
    }
    Ok(false)
}

/// `id_cho_loi`: ID dòng chờ của hồ sơ lỗi khi OCR theo đơn vị.
pub fn id_cho_loi(ma: &str) -> String {
    format!("{ma}#0")
}

/// Công thức `=B59` / `=$B$59` → (dòng, cột) ô nó trỏ; không phải dạng đó → None.
fn o_tro(f: &str) -> Kq<Option<(u32, u32)>> {
    let Some(m) = CONG_THUC_MOT_O.captures(py::cat(f)) else {
        return Ok(None);
    };
    match (m[2].parse::<u32>(), xlsx::so_cot(&m[1])) {
        (Ok(h), Some(c)) if (1..=1_048_576).contains(&h) => Ok(Some((h, c))),
        _ => khong_chac("công thức trỏ ô lạ"),
    }
}

/// Ngày (cho test).
pub fn ngay(nam: i64, thang: i64, ngay: i64) -> Option<V> {
    Ngay::moi(nam, thang, ngay).map(V::Ngay)
}
