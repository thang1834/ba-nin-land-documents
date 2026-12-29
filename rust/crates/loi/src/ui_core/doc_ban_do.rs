//! Log của lần đọc .dgn (ui/core/ban_do.py: tiến độ, câu đang làm, kết quả, log gọn) và câu lỗi cho người dùng
//! (ui/core/thong_bao.message_from_text, không kèm phần ghi chi tiết ra stderr).

use crate::gia::{Tu, V};
use crate::loi::Kq;
use crate::mau::{Khop, Mau, Van, mau};
use crate::py::{self, cac_dong, cat};
use crate::ui_core::o::{self, int_chu, o as lay_o, o_chu, tu};

// ---------------------------------------------------------------- câu lỗi cho người dùng
const LOI_CHUNG: &str = "lỗi chương trình — chụp màn hình gửi quản trị";
mau!(LOI_PY, r"^[A-Za-z_][\w.]*(?:Error|Exception|Exit)\b:?\s*");
mau!(
    KY_THUAT,
    r"Error|Exception|Errno|HTTP|host=|port=|[Rr]etries|timed out|Timeout|Traceback|https?://|\w\("
);
mau!(
    LENH,
    r"(?:chạy:?\s*)?`?python(?:\.exe)? -X utf8 scripts[\\/][\w./\\-]+\.py(?: --?[\w-]+(?: [^\s\-—;`][^\s—;`]*)?)*`?"
);
mau!(ERRNO, r"\[(?:Errno|WinError) -?\d+\]\s*");
// `(['"])…\1` viết thành hai nhánh: crate regex không có tham chiếu ngược.
mau!(DUONG_DAN, r#"'(?:[A-Za-z]:[\\/]|\\\\|/)[^'"]*'|"(?:[A-Za-z]:[\\/]|\\\\|/)[^'"]*""#);

fn co_tieng_viet(s: &str) -> bool {
    s.chars().any(|c| !c.is_ascii() && la_chu(c))
}

/// `c.isalpha()` của ký tự ngoài ASCII
fn la_chu(c: char) -> bool {
    use unicode_properties::{GeneralCategoryGroup, UnicodeGeneralCategory};
    c.general_category_group() == GeneralCategoryGroup::Letter
}

/// Bỏ cụm trong ngoặc toàn chữ Anh kỹ thuật.
fn bo_ngoac_ky_thuat(s: &str) -> Kq<String> {
    let mut s: Vec<char> = s.chars().collect();
    let mut i = 0;
    while let Some(k) = s.get(i..).and_then(|t| t.iter().position(|&c| c == '(')) {
        i += k;
        let (mut sau, mut j) = (0, s.len() - 1);
        for (k, c) in s.iter().enumerate().skip(i) {
            sau += match c {
                '(' => 1,
                ')' => -1,
                _ => 0,
            };
            if sau == 0 {
                j = k;
                break;
            }
        }
        let trong: String = s.get(i + 1..j).unwrap_or(&[]).iter().collect();
        if !co_tieng_viet(&trong) && KY_THUAT.co(&trong)? {
            let mut dau = i;
            while dau > 0 && s.get(dau - 1).is_some_and(|&c| py::la_trang(c)) {
                dau -= 1;
            }
            s.drain(dau..=j);
            i = dau;
        } else {
            i += 1;
        }
    }
    Ok(s.into_iter().collect())
}

/// `thong_bao.message_from_text`
pub fn cau_chuoi(s: &str) -> Kq<String> {
    let goc = cat(s);
    if goc.is_empty() {
        return Ok(String::new());
    }
    let s = cat(goc.strip_prefix('✗').unwrap_or(goc));
    let s = LENH.thay(s, "nhờ quản trị xử lý")?;
    let s = ERRNO.thay(&s, "")?;
    let s = bo_ngoac_ky_thuat(&s)?;
    let v = Van::moi(s.as_str());
    let dau = LOI_PY.dau_tu(&v, 0)?.map_or(0, |m| m.het(0));
    let s = cat(v.tu(dau));
    if !co_tieng_viet(&DUONG_DAN.thay(s, "")?) {
        return Ok(LOI_CHUNG.to_string());
    }
    Ok(s.to_string())
}

// ---------------------------------------------------------------- tiến độ đọc
/// `ban_do.tien_do_doc`
#[derive(Debug, Clone, Default)]
pub struct TienDo {
    pub giai_doan: i64,
    pub xong: i64,
    pub tong: i64,
    pub dong: String,
    pub to_xong: Vec<String>,
}

impl TienDo {
    pub fn v(&self) -> V {
        let mut d = Tu::default();
        d.dat("giai_doan", self.giai_doan);
        d.dat("xong", self.xong);
        d.dat("tong", self.tong);
        d.dat("dong", self.dong.as_str());
        d.dat("to_xong", self.to_xong.clone());
        V::Tu(d)
    }
}

pub fn tien_do_doc(log: &str) -> Kq<TienDo> {
    let mut t = TienDo::default();
    for ln in cac_dong(log) {
        let s = cat(ln);
        if s.starts_with("GIAI ĐOẠN 1") {
            (t.giai_doan, t.xong, t.tong) = (1, 0, 0);
        } else if s.starts_with("GIAI ĐOẠN 2") {
            (t.giai_doan, t.xong, t.tong) = (2, 0, 0);
        } else if let Some((trong, sau)) = s.strip_prefix('[').and_then(|x| x.split_once(']')) {
            let (a, b) = trong.split_once('/').unwrap_or((trong, ""));
            if py::isdigit(a) && py::isdigit(b) {
                (t.xong, t.tong, t.dong) = (int_chu(a)?, int_chu(b)?, s.to_string());
                if t.giai_doan == 2
                    && !s.contains('✗')
                    && let Some(p) = cat(sau).strip_prefix("tờ ")
                {
                    t.to_xong.push(p.split(' ').next().unwrap_or("").to_string());
                }
            }
        } else if s.starts_with("XONG") {
            t.dong = s.to_string();
        }
    }
    if t.giai_doan == 1 && t.xong != 0 && !t.dong.contains(" — phiên ") {
        t.xong -= 1; // tuần tự: dòng "[i/n]" in ra lúc bắt đầu file i
    }
    Ok(t)
}

mau!(DOC_FILE, r"^\[(\d+)/(\d+)\] \[(.+?)\] tờ (\S+)");
mau!(
    DUNG_TO,
    r#"^(?:\[\d+/\d+\] )?tờ (\S+) \((.+?)\): level "[^"]*", (\d+) thửa, (\d+) có số thửa(?:.*?, (\d+) cảnh báo)?(?:.*?, tờ ghi (\d+) thửa(?: \(thiếu (\d+) số, (\d+) số mới, (\d+) không số, (\d+) trùng\))?)?"#
);
mau!(DUNG_LOI, r"^(?:\[\d+/\d+\] )?✗ tờ (\S+) \((.+?)\): (.+)$");
mau!(XONG, r"^XONG: (\d+)/(\d+) tờ");
mau!(DONG_LOI_PY, r"^[A-Za-z_][\w.]*(Error|Exception|Exit)\b");
mau!(DONG_DEM, r"^\[\d+/\d+\]");

const GOI_Y_LOI: [(&str, &str); 7] = [
    (
        "không đoán được số tờ",
        "đổi tên file cho có số tờ (dc79.dgn), hoặc tải lại riêng file đó và gõ ô Số tờ",
    ),
    (
        "không có đoạn nào làm ranh",
        "mở file trong MicroStation kiểm tra: file trống, chỉ có khung tờ, hoặc nhầm file",
    ),
    ("MicroStation đang mở", ""),
    (
        "không phải Windows",
        "đọc ở máy Windows có MicroStation V8i (tờ đọc xong chép thư mục ban_do/<bộ>/ sang)",
    ),
    ("thiếu thư viện pywin32", ""),
    (
        "MicroStation",
        "kiểm MicroStation V8i trên máy này (mở tay được không, còn giấy phép không) rồi đọc lại",
    ),
    ("Không có file .dgn", "tải file .dgn lên bộ này trước"),
];

/// `ban_do._so_ngan`: nhóm nghìn bằng dấu chấm
pub fn so_ngan(n: i64) -> String {
    let so = n.unsigned_abs().to_string();
    let mut ra = String::new();
    for (i, c) in so.chars().enumerate() {
        if i > 0 && (so.len() - i).is_multiple_of(3) {
            ra.push('.');
        }
        ra.push(c);
    }
    if n < 0 { format!("-{ra}") } else { ra }
}

/// `ban_do.viec_doc`: tham số của việc Đọc bản đồ → (mã bộ, tên file .dgn)
pub fn viec_doc<'a>(argv: &[&'a str]) -> (Option<&'a str>, Option<Vec<&'a str>>) {
    let (mut ma_bo, mut ten, mut i) = (None, None, 0);
    while let Some(&a) = argv.get(i) {
        i += 1;
        match (a, argv.get(i)) {
            ("--bo", Some(x)) => {
                ma_bo = Some(*x);
                i += 1;
            }
            ("--dgn", _) => {
                let ds = argv.get(i..).unwrap_or(&[]).iter().take_while(|x| !x.starts_with("--"));
                let ds: Vec<&str> = ds.map(|x| x.rsplit(['\\', '/', ':']).next().unwrap_or(x)).collect();
                i += ds.len();
                ten = Some(ds);
            }
            _ => {}
        }
    }
    (ma_bo, ten)
}

fn dau<'v>(m: &Mau, v: &'v Van<'v>) -> Kq<Option<Khop<'v>>> {
    m.dau_tu(v, 0)
}

/// `ban_do.trang_thai_doc`
pub fn trang_thai_doc(log: &str) -> Kq<Tu> {
    let (mut doc, mut con) = (true, "ms");
    for ln in cac_dong(log) {
        let s = cat(ln);
        if s.starts_with("GIAI ĐOẠN 1") {
            (doc, con) = (true, "ms");
        } else if s.starts_with("GIAI ĐOẠN 2") {
            (doc, con) = (false, "");
        } else if s.starts_with("XONG") {
            (doc, con) = (false, "xong");
        } else if s.contains("khởi động MicroStation") {
            con = "ms_mo";
        } else if s.starts_with("MicroStation đã mở file") || s.contains("sẵn sàng (ustation") {
            con = "quet";
        }
    }
    let td = tien_do_doc(log)?;
    #[allow(clippy::cast_precision_loss)]
    let mut ti_le = (td.tong != 0 && td.giai_doan == if doc { 1 } else { 2 }).then(|| td.xong as f64 / td.tong as f64);
    let cau = if doc {
        let v = Van::moi(td.dong.as_str());
        let m = if td.giai_doan == 1 { dau(&DOC_FILE, &v)? } else { None };
        match m {
            Some(m) if td.dong.contains(" — phiên ") => {
                format!("MicroStation đang đọc {} file song song — xong {}/{}", m.chu(2), td.xong, m.chu(2))
            }
            Some(m) if con != "ms_mo" => {
                format!("Đang đọc {} (tờ {}) — file {}/{}", m.chu(3), m.chu(4), m.chu(1), m.chu(2))
            }
            m => {
                let roi = m.map_or(String::new(), |m| format!(" rồi đọc {}", m.chu(3)));
                format!("Đang mở MicroStation ngầm (lần đầu mất khoảng 30 giây)…{roi}")
            }
        }
    } else if con == "xong" {
        ti_le = None;
        "Dựng thửa xong, đang kết thúc…".to_string()
    } else {
        let mut cau = if td.tong != 0 {
            format!("Đang dựng thửa — xong {}/{} tờ", td.xong, td.tong)
        } else {
            "Đang dựng thửa…".to_string()
        };
        if let Some(t) = ket_qua_doc(log)?.to.last() {
            cau += &format!(" · tờ {}: {} thửa", t.to, so_ngan(t.so_thua));
        }
        cau
    };
    let hien = match (con, doc) {
        ("xong", _) => 2,
        (_, true) => 0,
        (_, false) => 1,
    };
    let dai: Vec<String> = ["Đọc (MicroStation)", "Dựng thửa"]
        .iter()
        .enumerate()
        .map(|(j, ten)| {
            let b = match j.cmp(&hien) {
                std::cmp::Ordering::Less => "✓",
                std::cmp::Ordering::Equal => "●",
                std::cmp::Ordering::Greater => "○",
            };
            format!("{b} {ten}")
        })
        .collect();
    let mut ra = Tu::default();
    ra.dat("pha", if doc { "doc" } else { "dung" });
    ra.dat("dai_pha", dai.join(" → "));
    ra.dat("cau", cau);
    ra.dat("ti_le", ti_le);
    Ok(ra)
}

// ---------------------------------------------------------------- kết quả đọc
pub struct ToDoc {
    pub to: String,
    pub file: String,
    pub so_thua: i64,
    pub co_so: i64,
    pub canh_bao: i64,
    pub tong_ghi: Option<i64>,
    /// thiếu, số mới, không số, trùng
    pub lech: [Option<i64>; 4],
    pub loi: String,
}

#[derive(Default)]
pub struct KetQua {
    pub to: Vec<ToDoc>,
    /// (tên, lý do)
    pub loi: Vec<(String, String)>,
    pub ok: Option<i64>,
    pub tong: Option<i64>,
    pub huy: bool,
}

fn so_nhom(m: &Khop, g: usize) -> Kq<Option<i64>> {
    match m.khoang(g) {
        Some((a, b)) if b > a => Ok(Some(int_chu(m.chu(g))?)),
        _ => Ok(None),
    }
}

/// `ban_do.ket_qua_doc`
pub fn ket_qua_doc(log: &str) -> Kq<KetQua> {
    let mut kq = KetQua::default();
    let (mut gd, mut file, mut to_dang, mut traceback) = (0, String::new(), String::new(), false);
    for ln in cac_dong(log) {
        let s = cat(ln);
        let v = Van::moi(s);
        if s.starts_with("GIAI ĐOẠN 1") {
            gd = 1;
        } else if s.starts_with("GIAI ĐOẠN 2") {
            gd = 2;
        } else if let Some(m) = dau(&XONG, &v)? {
            (kq.ok, kq.tong) = (so_nhom(&m, 1)?, so_nhom(&m, 2)?);
        } else if s == "--- đã dừng theo yêu cầu ---" {
            kq.huy = true;
        } else if s.starts_with("Không có file .dgn") {
            kq.loi.push(("Đọc bản đồ".to_string(), s.to_string()));
        } else if s.starts_with("✗ Máy này") {
            kq.loi.push(("Đọc bản đồ".to_string(), v.tu(2).to_string()));
        } else if s.starts_with("Traceback") {
            traceback = true;
        } else if traceback && dau(&DONG_LOI_PY, &v)?.is_some() {
            kq.loi.push(("Lỗi chương trình".to_string(), cau_chuoi(s)?));
        } else if gd == 1
            && let Some(m) = dau(&DOC_FILE, &v)?
        {
            (file, to_dang) = (m.chu(3).to_string(), m.chu(4).to_string());
        } else if gd == 2
            && let Some(m) = dau(&DUNG_TO, &v)?
        {
            let so = |g| so_nhom(&m, g);
            let mut t = ToDoc {
                to: m.chu(1).to_string(),
                file: m.chu(2).to_string(),
                so_thua: so(3)?.unwrap_or(0),
                co_so: so(4)?.unwrap_or(0),
                canh_bao: so(5)?.unwrap_or(0),
                tong_ghi: so(6)?,
                lech: [so(7)?, so(8)?, so(9)?, so(10)?],
                loi: String::new(),
            };
            if let Some((_, l)) = s.split_once('✗') {
                t.loi = cat(l).to_string(); // dựng lại tuần tự: lỗi in cùng dòng
                kq.loi.push((format!("Tờ {} ({})", t.to, t.file), t.loi.clone()));
            }
            kq.to.push(t);
        } else if gd == 2
            && let Some(m) = dau(&DUNG_LOI, &v)?
        {
            kq.loi.push((format!("Tờ {} ({})", m.chu(1), m.chu(2)), m.chu(3).to_string()));
        } else if let Some(l) = s.strip_prefix("✗ ") {
            let ten = match kq.to.last_mut() {
                Some(t) if gd == 2 => {
                    t.loi = l.to_string();
                    format!("Tờ {} ({})", t.to, t.file)
                }
                _ if !file.is_empty() && to_dang != "None" && !to_dang.is_empty() => format!("{file} (tờ {to_dang})"),
                _ if !file.is_empty() => file.clone(),
                _ => "Đọc bản đồ".to_string(),
            };
            kq.loi.push((ten, l.to_string()));
        }
    }
    Ok(kq)
}

impl KetQua {
    pub fn v(&self) -> V {
        let mot_to = |t: &ToDoc| {
            let mut d = Tu::default();
            d.dat("to", t.to.as_str());
            d.dat("file", t.file.as_str());
            d.dat("so_thua", t.so_thua);
            d.dat("co_so", t.co_so);
            d.dat("canh_bao", t.canh_bao);
            d.dat("tong_ghi", t.tong_ghi);
            for (k, n) in ["thieu", "so_moi", "khong_so", "trung"].into_iter().zip(t.lech) {
                d.dat(k, n);
            }
            d.dat("loi", t.loi.as_str());
            V::Tu(d)
        };
        let mot_loi = |(ten, ly_do): &(String, String)| {
            let goi_y = GOI_Y_LOI.iter().find(|x| ly_do.contains(x.0)).map_or("", |x| x.1);
            let mut d = Tu::default();
            d.dat("ten", ten.as_str());
            d.dat("ly_do", ly_do.as_str());
            d.dat("goi_y", goi_y);
            V::Tu(d)
        };
        let mut d = Tu::default();
        d.dat("to", self.to.iter().map(mot_to).collect::<Vec<V>>());
        d.dat("loi", self.loi.iter().map(mot_loi).collect::<Vec<V>>());
        d.dat("ok", self.ok);
        d.dat("tong", self.tong);
        d.dat("huy", self.huy);
        V::Tu(d)
    }
}

/// `ban_do.tom_tat_ket_qua` → (câu, mức)
pub fn tom_tat_ket_qua(kq: &Tu, ma_thoat: &V) -> Kq<(String, &'static str)> {
    let to = lay_o(kq, "to")?.ds()?;
    let so_loi = lay_o(kq, "loi")?.ds()?.len();
    let cong = |k: &str| {
        let mut n = 0;
        for t in to {
            n = o::cong_so(n, o::nguyen(lay_o(tu(t)?, k)?)?)?;
        }
        Ok::<i64, crate::loi::Loi>(n)
    };
    let mut thua = format!("{} thửa ({} có số)", so_ngan(cong("so_thua")?), so_ngan(cong("co_so")?));
    let mut co_canh_bao = false;
    for t in to {
        co_canh_bao = co_canh_bao || lay_o(tu(t)?, "canh_bao")?.co();
    }
    if co_canh_bao {
        thua += &format!(", {} cảnh báo", so_ngan(cong("canh_bao")?));
    }
    let tong = lay_o(kq, "tong")?;
    let tong = if tong.rong() { o::so_dem(to.len()) } else { tong.clone() };
    let huy = lay_o(kq, "huy")?.co();
    let mut cau = match to {
        _ if huy && to.is_empty() => "Đã hủy".to_string(),
        _ if huy => format!("Đã hủy — {} tờ dựng xong trước đó vẫn giữ", to.len()),
        [] if ma_thoat.co() && so_loi == 0 => "Không đọc được tờ nào — xem Log".to_string(),
        [] => "Không đọc được tờ nào".to_string(),
        [t] if tong.bang(&V::So(1))? => format!("Đọc xong tờ {}: {thua}", o_chu(tu(t)?, "to")?),
        _ => format!("Đọc xong {}/{} tờ: {thua}", to.len(), tong.str()?),
    };
    if so_loi > 0 {
        cau += &format!(" · {so_loi} lỗi (xem bên dưới)");
    }
    let muc = if to.is_empty() && !huy {
        "error"
    } else if so_loi > 0 || ma_thoat.co() || huy {
        "warning"
    } else {
        "success"
    };
    Ok((cau, muc))
}

/// `ban_do.log_gon`
pub fn log_gon(log: &str) -> Kq<String> {
    let mut ra = Vec::new();
    for ln in cac_dong(log) {
        let s = cat(ln);
        let moc = ["GIAI ĐOẠN", "XONG", "---", "Traceback", "Không có file"]
            .iter()
            .any(|d| s.starts_with(d));
        let v = Van::moi(s);
        if moc
            || dau(&DONG_DEM, &v)?.is_some()
            || s.contains(['✗', '⚠'])
            || s.contains("khởi động MicroStation")
            || dau(&DONG_LOI_PY, &v)?.is_some()
        {
            ra.push(ln);
        }
    }
    Ok(ra.join("\n"))
}

/// Chữ của ô log: None → ''.
pub fn chu_log(v: &V) -> Kq<&str> {
    if v.co() { o::chi_chu(v) } else { Ok("") }
}
