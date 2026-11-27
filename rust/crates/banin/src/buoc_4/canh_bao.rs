//! Log gọn của Bước 4 (31/10/2026): `gom_canh_bao` (cảnh báo từng file gom theo loại, tối đa 5 ví dụ) và `CanhBaoDonDap` (lỗi trang dồn
//! dập trong 30 trang gần nhất).

use std::collections::VecDeque;
use std::sync::LazyLock;

use cau_hinh::json::repr_chu;
use llm_ocr::QUA_TAI;
use regex::Regex;

/// `VI_DU_TOI_DA`
pub const VI_DU_TOI_DA: usize = 5;

/// `_vi_du(ds, toi_da)`: 'a, b, c (+N)'
pub fn vi_du(ds: &[String], toi_da: usize) -> String {
    let mut s = ds.iter().take(toi_da).cloned().collect::<Vec<_>>().join(", ");
    if ds.len() > toi_da {
        s += &format!(" (+{})", ds.len() - toi_da);
    }
    s
}

struct Loai {
    khoa: &'static str,
    mau: Regex,
    bieu_tuong: &'static str,
    mo_ta: &'static str,
    cach: &'static str,
}

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static LOAI_CANH_BAO: LazyLock<Vec<Loai>> = LazyLock::new(|| {
    let l = |khoa, mau: &str, bieu_tuong, mo_ta, cach| Loai {
        khoa,
        mau: Regex::new(mau).expect("mẫu"),
        bieu_tuong,
        mo_ta,
        cach,
    };
    vec![
        l(
            "khac_nd_sx",
            r"thư mục hồ sơ đã có file cùng tên KHÁC nội dung",
            "⚠",
            "file trùng tên nhưng KHÁC nội dung với file đã có trong thư mục hồ sơ — không ghi đè, file nằm nguyên chỗ",
            "kiểm tra tay: giữ bản đúng, bản kia đổi tên (hậu tố ghi chú, ví dụ \"_2\") hoặc bỏ",
        ),
        l(
            "cung_nd_sx",
            r"đã có file cùng nội dung trong thư mục hồ sơ",
            "⚠",
            "file đã có bản cùng nội dung trong thư mục hồ sơ — để nguyên bản ở ngoài",
            "bỏ bản ở ngoài được",
        ),
        l(
            "khong_pdf",
            r"Không phải PDF",
            "⚠",
            "file không phải PDF — bỏ qua",
            "chỉ PDF (và ảnh JPG/PNG/TIF — tự ghép thành PDF) được OCR",
        ),
        l(
            "anh_khong_ma",
            r"^Ảnh không rõ mã hồ sơ",
            "⚠",
            "ảnh chụp không rõ mã hồ sơ — không ghép, bỏ qua",
            "đặt ảnh vào thư mục <Mã>/ hoặc đặt tên \"<Mã> - GCN 1.jpg\"",
        ),
        l(
            "zip",
            r"ZIP trong thư mục đơn vị",
            "⚠",
            "ZIP trong thư mục đơn vị — không đọc",
            "tải ZIP qua giao diện (tự giải nén vào thư mục đơn vị) hoặc giải nén vào đây",
        ),
        l(
            "khac_nd_luu",
            r"trùng tên nhưng KHÁC nội dung với file đã có",
            "⚠",
            "file trùng tên nhưng KHÁC nội dung với file đã có trong thư mục hồ sơ — lưu thêm thành \"… (2).pdf\"",
            "kiểm tra tay bản nào đúng, đặt \"Loại bỏ\" cho dòng của bản sai",
        ),
        l(
            "bo_trung",
            r"trùng nội dung với file đã có trong",
            "⚠",
            "file trùng nội dung với file đã có — chỉ giữ một bản",
            "",
        ),
        l(
            "cung_ma",
            r"^Có \d+ file cùng mã (?P<ma>.+) loại (?P<loai>\w+):",
            "⚠",
            "hồ sơ có nhiều file cùng loại — giữ đủ, OCR cả",
            "kiểm file nào đúng, bản thừa thì bỏ khỏi thư mục hồ sơ",
        ),
        l(
            "hau_to",
            r"^Tên file có hậu tố ghi chú",
            "⚠",
            "file có hậu tố ghi chú sau tên loại — mã hồ sơ lấy phần trước",
            "kiểm mã hồ sơ đúng",
        ),
        l(
            "nham_tm",
            r"nhưng nằm trong thư mục hồ sơ",
            "⚠",
            "file nằm trong thư mục của hồ sơ khác (mã lấy theo tên file)",
            "chuyển file về đúng thư mục hồ sơ",
        ),
        l(
            "trung_khac_ma",
            r"^Nội dung trùng \(sha256\) với (?P<ds>\[.*\]); khác mã hồ sơ",
            "ℹ",
            "nhóm file trùng nội dung ở các mã hồ sơ khác nhau — không loại (thường một người có nhiều GCN, bình thường)",
            "",
        ),
        l(
            "trung_nd",
            r"^Nội dung trùng \(sha256\) với (?P<ds>\[.*\])",
            "⚠",
            "nhóm file trùng nội dung trong cùng hồ sơ — OCR cả",
            "bản thừa thì bỏ khỏi thư mục hồ sơ",
        ),
    ]
});

/// `repr(list[str])` của Python
pub fn repr_ds(ds: &[String]) -> String {
    format!("[{}]", ds.iter().map(|s| repr_chu(s)).collect::<Vec<_>>().join(", "))
}

/// `ast.literal_eval` của danh sách chuỗi do `repr_ds` viết (và mọi chuỗi Python dạng nháy đơn / kép với lối thoát thường gặp); dạng khác
/// → None (bản Python: ValueError / SyntaxError → [tên]).
fn doc_ds(s: &str) -> Option<Vec<String>> {
    let c: Vec<char> = s.chars().collect();
    let mut i = 0;
    let bo_trang = |i: &mut usize| {
        while c.get(*i).is_some_and(|x| x.is_whitespace()) {
            *i += 1;
        }
    };
    bo_trang(&mut i);
    if c.get(i) != Some(&'[') {
        return None;
    }
    i += 1;
    let mut ra = Vec::new();
    loop {
        bo_trang(&mut i);
        match c.get(i) {
            Some(']') => {
                i += 1;
                break;
            }
            Some(&q) if q == '\'' || q == '"' => {
                i += 1;
                let mut t = String::new();
                loop {
                    let x = *c.get(i)?;
                    i += 1;
                    if x == q {
                        break;
                    }
                    if x != '\\' {
                        t.push(x);
                        continue;
                    }
                    let e = *c.get(i)?;
                    i += 1;
                    match e {
                        '\\' | '\'' | '"' => t.push(e),
                        'n' => t.push('\n'),
                        't' => t.push('\t'),
                        'r' => t.push('\r'),
                        'x' | 'u' | 'U' => {
                            let n = match e {
                                'x' => 2,
                                'u' => 4,
                                _ => 8,
                            };
                            let h: String = c.get(i..i + n)?.iter().collect();
                            i += n;
                            t.push(char::from_u32(u32::from_str_radix(&h, 16).ok()?)?);
                        }
                        _ => return None,
                    }
                }
                ra.push(t);
                bo_trang(&mut i);
                match c.get(i) {
                    Some(',') => i += 1,
                    Some(']') => {}
                    _ => return None,
                }
            }
            _ => return None,
        }
    }
    bo_trang(&mut i);
    (i == c.len()).then_some(ra)
}

/// Một mục: (tên file, câu, trạng thái '' | 'bo_qua' | 'loi')
pub type Muc = (String, String, String);

/// `gom_canh_bao(muc)`
pub fn gom_canh_bao(muc: &[Muc]) -> Vec<String> {
    let mut nhom: Vec<(&'static str, Vec<(String, String)>)> = Vec::new(); // loại → [(khóa mục, ví dụ)]
    let mut khac: Vec<(String, Vec<String>)> = Vec::new();
    for (ten, cau, tt) in muc {
        let mut thay = false;
        for l in LOAI_CANH_BAO.iter() {
            let Some(g) = l.mau.captures(cau) else { continue };
            let (k, vd) = match l.khoa {
                "cung_ma" => {
                    let (ma, loai) = (g.name("ma").map_or("", |x| x.as_str()), g.name("loai").map_or("", |x| x.as_str()));
                    (format!("{ma}\u{0}{loai}"), format!("{ma} ({loai})"))
                }
                "trung_khac_ma" | "trung_nd" => {
                    let mut ds: Vec<String> = match doc_ds(g.name("ds").map_or("", |x| x.as_str())) {
                        Some(mut d) => {
                            d.push(ten.clone());
                            d
                        }
                        None => vec![ten.clone()],
                    };
                    ds.sort();
                    ds.dedup();
                    (ds.join("\u{0}"), ds.join(" = "))
                }
                _ => (ten.clone(), ten.clone()),
            };
            let i = match nhom.iter().position(|x| x.0 == l.khoa) {
                Some(i) => i,
                None => {
                    nhom.push((l.khoa, Vec::new()));
                    nhom.len() - 1
                }
            };
            if let Some(n) = nhom.get_mut(i)
                && !n.1.iter().any(|x| x.0 == k)
            {
                n.1.push((k, vd));
            }
            thay = true;
            break;
        }
        if !thay {
            let nhan = match tt.as_str() {
                "bo_qua" => format!("file bỏ qua — {cau}"),
                "loi" => format!("file lỗi — {cau}"),
                _ => format!("file — {cau}"),
            };
            let i = match khac.iter().position(|x| x.0 == nhan) {
                Some(i) => i,
                None => {
                    khac.push((nhan, Vec::new()));
                    khac.len() - 1
                }
            };
            if let Some(n) = khac.get_mut(i)
                && !n.1.contains(ten)
            {
                n.1.push(ten.clone());
            }
        }
    }
    let mut out = Vec::new();
    for l in LOAI_CANH_BAO.iter() {
        if let Some((_, ds)) = nhom.iter().find(|x| x.0 == l.khoa) {
            let vd: Vec<String> = ds.iter().map(|x| x.1.clone()).collect();
            let mut s = format!("   {} {} {}: {}", l.bieu_tuong, vd.len(), l.mo_ta, vi_du(&vd, VI_DU_TOI_DA));
            if !l.cach.is_empty() {
                s += &format!(" — {}", l.cach);
            }
            out.push(s);
        }
    }
    for (nhan, ds) in &khac {
        out.push(format!("   ⚠ {} {nhan}: {}", ds.len(), vi_du(ds, VI_DU_TOI_DA)));
    }
    out
}

/// `CanhBaoDonDap`
pub struct CanhBaoDonDap {
    trang: VecDeque<String>,
    lan_cuoi: Vec<(&'static str, usize)>,
    pub dung: bool,
    theo_don_vi: bool,
}

const CUA_SO: usize = 30;
const NHAC_LAI: usize = 50;

impl CanhBaoDonDap {
    pub fn moi(theo_don_vi: bool) -> Self {
        CanhBaoDonDap {
            trang: VecDeque::new(),
            lan_cuoi: Vec::new(),
            dung: false,
            theo_don_vi,
        }
    }

    fn day(&mut self, x: &str) {
        if self.trang.len() == CUA_SO {
            self.trang.pop_front();
        }
        self.trang.push_back(x.to_string());
    }

    /// `them(i, trang_ok, nguyen_nhan)` → dòng ✗ cần in
    pub fn them(&mut self, i: usize, trang_ok: i64, nguyen_nhan: &[(String, i64)]) -> Option<String> {
        for _ in 0..trang_ok {
            self.day("ok");
        }
        for (k, n) in nguyen_nhan {
            let x = if QUA_TAI.contains(&k.as_str()) { "qua_tai" } else { k.as_str() };
            let x = x.to_string();
            for _ in 0..*n {
                self.day(&x);
            }
        }
        if self.trang.len() < CUA_SO {
            return None;
        }
        let n = self.trang.len();
        for ho in ["tai_khoan_9router", "qua_tai"] {
            let dem = self.trang.iter().filter(|x| *x == ho).count();
            let cu = self.lan_cuoi.iter().find(|x| x.0 == ho).map(|x| x.1);
            // dem < NGUONG * len (0,8 × 30 = 24)
            if (dem as f64) < 0.8 * n as f64 || cu.is_some_and(|c| i - c < NHAC_LAI) {
                continue;
            }
            match self.lan_cuoi.iter_mut().find(|x| x.0 == ho) {
                Some(x) => x.1 = i,
                None => self.lan_cuoi.push((ho, i)),
            }
            let lai = if self.theo_don_vi {
                "bấm OCR mới lần nữa: hồ sơ chưa OCR / chưa OCR xong sẽ được OCR lại"
            } else {
                "chạy lại các hồ sơ bị ảnh hưởng với mã phiên mới"
            };
            if ho == "tai_khoan_9router" {
                self.dung = true;
                return Some(format!(
                    "   ✗ Tài khoản trong 9router mất đăng nhập: {dem}/{n} trang gần nhất bị từ chối xác thực — ngừng nhận hồ sơ mới (hồ sơ đang chạy làm nốt). Mở dashboard 9router (http://localhost:20128/dashboard) đăng nhập lại tài khoản đó (tên ở dòng ✗ của hồ sơ), rồi {lai}"
                ));
            }
            return Some(format!(
                "   ✗ 9router đang lỗi / quá tải: {dem}/{n} trang gần nhất lỗi máy chủ (HTTP 5xx) / hết giờ chờ — bấm ⏹ Dừng, giảm \"Hồ sơ xử lý song song\" (ví dụ 4), kiểm dashboard 9router (http://localhost:20128/dashboard), rồi {lai}. Không dừng thì Bước 4 vẫn chạy tiếp"
            ));
        }
        None
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn doc_lai_repr() {
        let ds = vec!["a'b.pdf".to_string(), "c\"d\\e\n.pdf".to_string(), "Đức.pdf".into()];
        assert_eq!(doc_ds(&repr_ds(&ds)), Some(ds));
        assert_eq!(doc_ds("[]"), Some(vec![]));
        assert_eq!(doc_ds("[1]"), None);
    }

    #[test]
    fn gom_theo_loai() {
        let m = |t: &str, c: &str| (t.to_string(), c.to_string(), String::new());
        let out = gom_canh_bao(&[
            m("a.pdf", "Nội dung trùng (sha256) với ['b.pdf']"),
            m("b.pdf", "Nội dung trùng (sha256) với ['a.pdf']"),
            m("x.pdf", "lạ"),
        ]);
        assert_eq!(
            out[0],
            "   ⚠ 1 nhóm file trùng nội dung trong cùng hồ sơ — OCR cả: a.pdf = b.pdf — bản thừa thì bỏ khỏi thư mục hồ sơ"
        );
        assert_eq!(out[1], "   ⚠ 1 file — lạ: x.pdf");
    }
}
