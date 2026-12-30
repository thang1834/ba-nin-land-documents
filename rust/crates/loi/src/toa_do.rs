//! Khớp giá trị ô với khung dòng RapidOCR (`scripts/ocr/toa_do.py`: `gon`, `_khop_dong`, `tim_khung`, phần dòng của `gan_khung`) — Bước 4
//! ghi hộp từng ô vào JSON hồ sơ (docs/ke-hoach-rust.md GĐ5).
//!
//! Vị trí tính theo ký tự như Python. Mẫu `re` dựng lúc chạy của bản Python (số, mã, chữ có biên `\w` / `\d`) viết tay ở đây; từ khóa cột
//! (`TU_KHOA`) chạy bằng [`Mau`]. Chỗ bản Python ném lỗi (IndexError khi đoạn khớp gần dài hơn chuỗi số, `repr` có số mũ, số vô cực) →
//! [`Loi::KhongChac`](crate::Loi): bên gọi chạy bản Python (và nhận đúng lỗi đó).

use std::borrow::Cow;
use std::sync::LazyLock;

use unicode_normalization::UnicodeNormalization;
use unicode_normalization::char::canonical_combining_class;
use unicode_properties::{GeneralCategoryGroup, UnicodeGeneralCategory};

use crate::gia::{Tu, V};
use crate::loi::{Kq, khong_chac};
use crate::mau::Mau;
use crate::py::{self, cac_tu, cat, gia_tri_so, la_d, la_tu};

const COT_NGAY: &[&str] = &["D", "J"];
const COT_SO: &[&str] = &["AA", "AF", "AK"];
const COT_MA: &[&str] = &["C", "E", "I", "P", "AZ"];
const COT_TO_THUA: &[&str] = &["T", "U", "V", "W"];
const COT_LOAI_DAT: &[&str] = &["Z", "AE", "AJ"];
/// `toa_do.NOT_FOUND_COLUMNS`
pub const COT_KHONG_TIM: &[&str] = &["B", "M", "N", "R", "AY"];
const KHONG_TIM_KHAC_TRANG: &[&str] = &["C", "E"];

const TO_BAN_DO: &[&str] = &[r"to\W*b\w*n\W*d\w*", r"to\W*so", r"b\w*n\W*do\W*so"];
const THUA_DAT: &[&str] = &[
    r"th\w*a\W*d\w*t",
    r"thua\W*so",
    r"to\W*b\w*n\W*d\w*",
    r"to\W*so",
    r"b\w*n\W*do\W*so",
];
const TU_KHOA_GOC: &[(&str, &[&str])] = &[
    ("C", &["so phat hanh", "seri"]),
    ("D", &["ngay", "thang"]),
    ("E", &["so vao so", "vao so"]),
    ("H", &["ong ", "ba ", "ho va ten", "ho ten", "full name"]),
    ("I", &["cccd", "cmnd", "dinh danh", "so / no", "so/no", "can cuoc", "no."]),
    ("J", &["ngay sinh", "sinh nam", "nam sinh", "date of birth"]),
    ("K", &["gioi tinh", "sex"]),
    ("L", &["thuong tru", "dia chi", "residence"]),
    ("O", &["bien dong", "chuyen nhuong", "thua ke", "tang cho"]),
    ("P", &["bien dong", "cccd", "cmnd"]),
    ("T", TO_BAN_DO),
    ("V", TO_BAN_DO),
    ("U", THUA_DAT),
    ("W", THUA_DAT),
    ("X", &["dia chi"]),
    ("Z", &["loai dat", "muc dich"]),
    ("AE", &["loai dat", "muc dich"]),
    ("AJ", &["loai dat", "muc dich"]),
    ("AA", &["dien tich"]),
    ("AF", &["dien tich"]),
    ("AK", &["dien tich"]),
    ("AB", &["nguon goc"]),
    ("AG", &["nguon goc"]),
    ("AL", &["nguon goc"]),
    ("AZ", &["cmnd", "cccd"]),
];
const TEN_LOAI_DAT: &[(&str, &str)] = &[
    ("ONT", "o tai nong thon"),
    ("ODT", "o tai do thi"),
    ("CLN", "cay lau nam"),
    ("LUC", "trong lua"),
    ("LUK", "trong lua"),
    ("BHK", "hang nam"),
    ("NTS", "thuy san"),
    ("RSX", "rung san xuat"),
    ("DGT", "giao thong"),
];

/// Từ khóa của từng cột, mẫu đã dịch.
static TU_KHOA: LazyLock<Vec<(&'static str, Vec<Mau>)>> = LazyLock::new(|| {
    TU_KHOA_GOC
        .iter()
        .map(|(c, ds)| (*c, ds.iter().map(|m| Mau::moi(m, "")).collect()))
        .collect()
});

fn tu_khoa(cot: &str) -> &'static [Mau] {
    TU_KHOA.iter().find(|(c, _)| *c == cot).map_or(&[], |(_, ds)| ds.as_slice())
}

/// `gon(s)` (s đã là `str(s or '')`): bỏ dấu (đ → d), chữ thường, gọn khoảng trắng.
pub fn gon(s: &str) -> String {
    let bo: String = s
        .nfd()
        .map(|c| match c {
            'đ' => 'd',
            'Đ' => 'D',
            c => c,
        })
        .filter(|&c| canonical_combining_class(c) == 0)
        .collect();
    cac_tu(&bo.to_lowercase()).collect::<Vec<_>>().join(" ")
}

/// `gon(v)` của một giá trị ô.
fn gon_gia(v: &V) -> Kq<String> {
    Ok(gon(&v.str_hoac()?))
}

/// Chuỗi theo ký tự.
type Ch = Vec<char>;

fn ky(s: &str) -> Ch {
    s.chars().collect()
}

fn khop_tai(g: &[char], i: usize, mau: &[char]) -> bool {
    g.get(i..i + mau.len()).is_some_and(|x| x == mau)
}

/// `str.find`
fn tim(g: &[char], mau: &[char]) -> Option<usize> {
    (0..=g.len().checked_sub(mau.len())?).find(|&i| khop_tai(g, i, mau))
}

/// Lần khớp đầu của chuỗi `mau` với điều kiện ký tự liền trước (`truoc` → bị cấm) và liền sau (`sau` → bị cấm).
fn tim_bien(g: &[char], mau: &[char], truoc: impl Fn(char) -> bool, sau: impl Fn(char) -> bool) -> Option<(usize, usize)> {
    let het = g.len().checked_sub(mau.len())?;
    (0..=het)
        .find(|&i| {
            khop_tai(g, i, mau) && (i == 0 || g.get(i - 1).is_none_or(|&c| !truoc(c))) && g.get(i + mau.len()).is_none_or(|&c| !sau(c))
        })
        .map(|i| (i, i + mau.len()))
}

/// `(?<!\w)mau(?!\w)`
fn tu_rieng(g: &[char], mau: &[char]) -> Option<(usize, usize)> {
    tim_bien(g, mau, la_tu, la_tu)
}

/// (ngày, tháng, năm) của ô ngày; chỉ năm → (None, None, năm).
type NgayO = (Option<i64>, Option<i64>, i64);

/// Ngày của giá trị ô. `toa_do._date`
fn ngay(v: &V) -> Kq<Option<NgayO>> {
    if let V::Ngay(n) = v.that() {
        return Ok(Some((Some(i64::from(n.ngay)), Some(i64::from(n.thang)), i64::from(n.nam))));
    }
    let s = v.str_hoac()?;
    let c = ky(cat(&s));
    Ok(ngay_iso(&c).or_else(|| ngay_vn(&c)).or_else(|| nam_rieng(&c)))
}

/// Số của các chữ số `\d` (mọi bộ chữ số); None khi có ký tự không phải `\d`.
fn so_cua(c: &[char]) -> Option<i64> {
    c.iter().try_fold(0i64, |v, &k| Some(v * 10 + i64::from(gia_tri_so(k)?)))
}

fn deu_so(c: &[char]) -> bool {
    c.iter().all(|&k| la_d(k))
}

/// Phần sau ngày của `(?:[ T].*)?` rồi hết chuỗi.
fn duoi_iso(c: &[char]) -> bool {
    match c.first() {
        None => true,
        Some(' ' | 'T') => !c.contains(&'\n'),
        Some(_) => false,
    }
}

/// fullmatch `(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T].*)?`
fn ngay_iso(c: &[char]) -> Option<NgayO> {
    let nam = c.get(..4).filter(|x| deu_so(x))?;
    if c.get(4) != Some(&'-') {
        return None;
    }
    let con = c.get(5..)?;
    let gach = (1..=2).find(|&n| con.get(n) == Some(&'-') && con.get(..n).is_some_and(deu_so))?;
    let thang = con.get(..gach)?;
    let sau = con.get(gach + 1..)?;
    for n in [2, 1] {
        if let (Some(ng), Some(duoi)) = (sau.get(..n), sau.get(n..))
            && deu_so(ng)
            && duoi_iso(duoi)
        {
            return Some((Some(so_cua(ng)?), Some(so_cua(thang)?), so_cua(nam)?));
        }
    }
    None
}

/// fullmatch `(\d{1,2})/(\d{1,2})/(\d{4})`
fn ngay_vn(c: &[char]) -> Option<NgayO> {
    let phan: Vec<&[char]> = c.split(|&k| k == '/').collect();
    let [a, b, n] = phan.as_slice() else { return None };
    let dung = |x: &[char], dai: &[usize]| dai.contains(&x.len()) && deu_so(x);
    if !(dung(a, &[1, 2]) && dung(b, &[1, 2]) && dung(n, &[4])) {
        return None;
    }
    Some((Some(so_cua(a)?), Some(so_cua(b)?), so_cua(n)?))
}

/// fullmatch `(18|19|20)\d\d`
fn nam_rieng(c: &[char]) -> Option<NgayO> {
    if c.len() != 4 || !matches!(c.get(..2)?, ['1', '8'] | ['1', '9'] | ['2', '0']) || !deu_so(c.get(2..)?) {
        return None;
    }
    Some((None, None, so_cua(c)?))
}

/// `(?<!\d)0?<so>(?!\d)` (so ≥ 0)
fn so_ngay(g: &[char], so: i64) -> Option<(usize, usize)> {
    let ds = ky(&so.to_string());
    let sau_khong_so = |e: usize| g.get(e).is_none_or(|&c| !la_d(c));
    for i in 0..g.len() {
        if i > 0 && g.get(i - 1).is_some_and(|&c| la_d(c)) {
            continue;
        }
        if g.get(i) == Some(&'0') && khop_tai(g, i + 1, &ds) && sau_khong_so(i + 1 + ds.len()) {
            return Some((i, i + 1 + ds.len()));
        }
        if khop_tai(g, i, &ds) && sau_khong_so(i + ds.len()) {
            return Some((i, i + ds.len()));
        }
    }
    None
}

fn la_cham_phay(c: char) -> bool {
    c == '.' || c == ','
}

/// Số trong dòng (cột diện tích): `(?<![\d.,])<nguyên>(?:[.,]0+)?(?!\d|[.,]\d)` hay `(?<![\d.,])<a>[.,]<b>0*(?!\d)`.
fn so_dien_tich(g: &[char], x: f64) -> Kq<Option<(usize, usize)>> {
    if !x.is_finite() {
        return khong_chac("số vô cực / nan");
    }
    let truoc_cam = |i: usize| i > 0 && g.get(i - 1).is_some_and(|&c| la_d(c) || la_cham_phay(c));
    let so0 = |j: usize| g.get(j..).map_or(0, |r| r.iter().take_while(|&&c| c == '0').count());
    if x.fract() == 0.0 {
        if x.abs() >= 1e18 {
            return khong_chac("số quá lớn");
        }
        #[allow(clippy::cast_possible_truncation)]
        let nguyen = ky(&(x as i64).to_string());
        let sau_ok = |e: usize| {
            !(g.get(e).is_some_and(|&c| la_d(c)) || (g.get(e).is_some_and(|&c| la_cham_phay(c)) && g.get(e + 1).is_some_and(|&c| la_d(c))))
        };
        for i in 0..g.len() {
            if truoc_cam(i) || !khop_tai(g, i, &nguyen) {
                continue;
            }
            let j = i + nguyen.len();
            if g.get(j).is_some_and(|&c| la_cham_phay(c)) {
                let z = so0(j + 1);
                if let Some(k) = (1..=z).rev().find(|&k| sau_ok(j + 1 + k)) {
                    return Ok(Some((i, j + 1 + k)));
                }
            }
            if sau_ok(j) {
                return Ok(Some((i, j)));
            }
        }
        return Ok(None);
    }
    let r = py::repr(x);
    let (Some((a, b)), false) = (r.split_once('.'), r.contains('e')) else {
        return khong_chac("repr số có số mũ");
    };
    let (a, b) = (ky(a), ky(b));
    for i in 0..g.len() {
        if truoc_cam(i) || !khop_tai(g, i, &a) {
            continue;
        }
        let j = i + a.len();
        if !g.get(j).is_some_and(|&c| la_cham_phay(c)) || !khop_tai(g, j + 1, &b) {
            continue;
        }
        let k = j + 1 + b.len();
        let z = so0(k);
        if let Some(n) = (0..=z).rev().find(|&n| g.get(k + n).is_none_or(|&c| !la_d(c))) {
            return Ok(Some((i, k + n)));
        }
    }
    Ok(None)
}

/// Khoảng cách Levenshtein.
fn khoang_cach(a: &[char], b: &[char]) -> usize {
    if a == b {
        return 0;
    }
    let mut truoc: Vec<usize> = (0..=b.len()).collect();
    for (i, ca) in a.iter().enumerate() {
        let mut nay = Vec::with_capacity(b.len() + 1);
        nay.push(i + 1);
        for (j, cb) in b.iter().enumerate() {
            let lay = |v: &Vec<usize>, k: usize| v.get(k).copied().unwrap_or(usize::MAX);
            let tren = lay(&truoc, j + 1).saturating_add(1);
            let trai = lay(&nay, j).saturating_add(1);
            let cheo = lay(&truoc, j).saturating_add(usize::from(ca != cb));
            nay.push(tren.min(trai).min(cheo));
        }
        truoc = nay;
    }
    truoc.last().copied().unwrap_or(0)
}

fn chua(g: &[char], t: &[char]) -> bool {
    tim(g, t).is_some()
}

/// `_tim_gan(mau, g, sai)`: khớp đúng trước, không thì cửa sổ dài bằng mẫu ±sai gần nhất. Đoạn trả có thể vượt cuối `g` như bản Python.
fn tim_gan(mau: &[char], g: &[char], sai: usize) -> Option<(usize, usize)> {
    if mau.is_empty() {
        return None;
    }
    if let Some(i) = tim(g, mau) {
        return Some((i, i + mau.len()));
    }
    let m = mau.len();
    if sai == 0 || g.len() + sai < m || m > 30 {
        return None;
    }
    let chu: String = mau.iter().collect();
    let tu: Vec<Ch> = cac_tu(&chu).map(ky).collect();
    if tu.len() >= 2 && !tu.iter().any(|t| t.len() >= 3 && chua(g, t)) {
        return None;
    }
    let mut cac_n: Vec<usize> = (m.saturating_sub(sai)..=m + sai).collect();
    cac_n.sort_by_key(|&n| n.abs_diff(m));
    let mut tot: Option<(usize, usize, usize)> = None;
    for n in cac_n {
        if n == 0 {
            continue;
        }
        for i in 0..(g.len() + 1).saturating_sub(n).max(1) {
            let cua = g.get(i..(i + n).min(g.len())).unwrap_or(&[]);
            let d = khoang_cach(mau, cua);
            if d <= sai && tot.is_none_or(|t| d < t.0) {
                tot = Some((d, i, i + n));
            }
        }
    }
    tot.map(|(_, i, e)| (i, e))
}

/// `ch.isdigit() or ch.isalpha()`
fn so_hoac_chu(c: char) -> bool {
    py::isdigit(c.encode_utf8(&mut [0; 4])) || c.general_category_group() == GeneralCategoryGroup::Letter
}

/// `_khop_dong(cot, v, g)` → đoạn khớp trong g.
fn khop_dong(cot: &str, v: &V, g: &[char]) -> Kq<Option<(usize, usize)>> {
    if COT_NGAY.contains(&cot) {
        let Some((ng, th, nam)) = ngay(v)? else { return Ok(None) };
        let Some(m_nam) = tim_bien(g, &ky(&nam.to_string()), la_d, la_d) else {
            return Ok(None);
        };
        let (Some(ng), Some(th)) = (ng, th) else { return Ok(Some(m_nam)) };
        let (Some(a), Some(b)) = (so_ngay(g, ng), so_ngay(g, th)) else {
            return Ok(None);
        };
        return Ok(Some((a.0.min(b.0).min(m_nam.0), a.1.max(b.1).max(m_nam.1))));
    }
    if COT_SO.contains(&cot) {
        let Some(x) = py::float(&v.str()?.replace(',', ".")) else {
            return Ok(None);
        };
        return so_dien_tich(g, x);
    }
    let gv = ky(&gon_gia(v)?);
    if gv.is_empty() {
        return Ok(None);
    }
    if COT_TO_THUA.contains(&cot) {
        return Ok(tim_bien(g, &gv, |c| la_tu(c) || la_cham_phay(c), la_tu));
    }
    if COT_MA.contains(&cot) {
        let mau: Ch = gv.iter().copied().filter(|&c| la_tu(c)).collect();
        if mau.len() < 4 {
            return Ok(tu_rieng(g, &mau));
        }
        let (so, vi): (Ch, Vec<usize>) = g.iter().enumerate().filter(|(_, c)| so_hoac_chu(**c)).map(|(i, c)| (*c, i)).unzip();
        let Some((a, b)) = tim_gan(&mau, &so, usize::from(mau.len() >= 10)) else {
            return Ok(None);
        };
        let (Some(&dau), Some(&cuoi)) = (vi.get(a), b.checked_sub(1).and_then(|i| vi.get(i))) else {
            return khong_chac("đoạn khớp vượt chuỗi số (IndexError của bản Python)");
        };
        return Ok(Some((dau, cuoi + 1)));
    }
    if COT_LOAI_DAT.contains(&cot) {
        let ma = cat(&v.str()?).to_uppercase();
        if let Some((_, ten)) = TEN_LOAI_DAT.iter().find(|(k, _)| *k == ma)
            && let Some(i) = tim(g, &ky(ten))
        {
            return Ok(Some((i, i + ten.chars().count())));
        }
        let az = |c: char| c.is_ascii_lowercase();
        return Ok(tim_bien(g, &gv, az, az));
    }
    if cot == "K" {
        return Ok(gioi_tinh(g).filter(|(a, b)| {
            let m: Ch = g.get(*a..*b).unwrap_or(&[]).to_vec();
            m == gv || m == ['n'] || m == ['n', 'a', 'm'] || m == ['n', 'u']
        }));
    }
    if gv.len() <= 2 {
        return Ok(tu_rieng(g, &gv));
    }
    let sai = if gv.len() >= 12 { 2 } else { usize::from(gv.len() >= 6) };
    if let Some(kq) = tim_gan(&gv, g, sai) {
        return Ok(Some(kq));
    }
    let gv_chu: String = gv.iter().collect();
    let tu: Vec<Ch> = cac_tu(&gv_chu).map(ky).filter(|t| t.len() >= 2).collect();
    let co: Vec<(usize, usize)> = tu.iter().filter_map(|t| tu_rieng(g, t)).collect();
    if tu.len() >= 2 && co.len() >= 2.max((6 * tu.len()).div_ceil(10)) {
        let dau = co.iter().map(|x| x.0).min().unwrap_or(0);
        let cuoi = co.iter().map(|x| x.1).max().unwrap_or(0);
        return Ok(Some((dau, cuoi)));
    }
    Ok(None)
}

/// Nhóm 1 của `(?:gioi tinh|sex)[^:]*:\s*(n\w*)` (lần khớp đầu).
fn gioi_tinh(g: &[char]) -> Option<(usize, usize)> {
    let (gt, sex) = (ky("gioi tinh"), ky("sex"));
    for i in 0..g.len() {
        let j = if khop_tai(g, i, &gt) {
            i + gt.len()
        } else if khop_tai(g, i, &sex) {
            i + sex.len()
        } else {
            continue;
        };
        let Some(hai_cham) = g.get(j..).and_then(|r| r.iter().position(|&c| c == ':')) else {
            continue;
        };
        let mut p = j + hai_cham + 1;
        while g.get(p).is_some_and(|&c| py::la_trang(c)) {
            p += 1;
        }
        if g.get(p) != Some(&'n') {
            continue;
        }
        let mut q = p + 1;
        while g.get(q).is_some_and(|&c| la_tu(c)) {
            q += 1;
        }
        return Some((p, q));
    }
    None
}

fn co_tu_khoa(ds: &[Mau], g: &str) -> Kq<bool> {
    for m in ds {
        if m.co(g)? {
            return Ok(true);
        }
    }
    Ok(false)
}

/// Một khung dòng: [chữ, x0, y0, x1, y1, điểm].
struct Dong<'a> {
    g: Ch,
    g_chu: String,
    x0: f64,
    y0: f64,
    x1: f64,
    y1: f64,
    goc: &'a [V],
}

fn so_thuc(v: &V) -> Kq<f64> {
    match v.that() {
        V::Thuc(x) => Ok(*x),
        #[allow(clippy::cast_precision_loss)]
        V::So(n) if n.unsigned_abs() < 1 << 53 => Ok(*n as f64),
        _ => khong_chac("tọa độ khung không phải số"),
    }
}

/// x0 / x1 phải là float: `round(max(x0, …), 4)` với x0 nguyên trả số nguyên ở bản Python
fn thuc(v: &V) -> Kq<f64> {
    match v.that() {
        V::Thuc(x) => Ok(*x),
        _ => khong_chac("tọa độ khung không phải float"),
    }
}

fn cac_dong(khung: &V) -> Kq<Vec<Dong<'_>>> {
    let ds = match khung.that() {
        V::Ds(d) | V::Bo(d) => d,
        _ => return khong_chac("khung không phải danh sách"),
    };
    ds.iter()
        .map(|d| {
            let (V::Ds(x) | V::Bo(x)) = d.that() else {
                return khong_chac("dòng khung không phải danh sách");
            };
            let [t, x0, y0, x1, y1, _] = x.as_slice() else {
                return khong_chac("dòng khung không đủ 6 phần");
            };
            let g_chu = gon(&t.str_hoac()?);
            Ok(Dong {
                g: ky(&g_chu),
                g_chu,
                x0: thuc(x0)?,
                y0: so_thuc(y0)?,
                x1: thuc(x1)?,
                y1: so_thuc(y1)?,
                goc: x,
            })
        })
        .collect()
}

/// `_cung_dong(a, b)`
fn cung_dong(a: &Dong<'_>, b: &Dong<'_>) -> bool {
    let cao = py_min(a.y1 - a.y0, b.y1 - b.y0);
    cao > 0.0 && py_min(a.y1, b.y1) - py_max(a.y0, b.y0) >= 0.5 * cao
}

/// `max(a, b)` của Python
fn py_max(a: f64, b: f64) -> f64 {
    if b > a { b } else { a }
}

/// `min(a, b)` của Python
fn py_min(a: f64, b: f64) -> f64 {
    if b < a { b } else { a }
}

/// `tim_khung(cot, gia_tri, khung)` trên các dòng đã đọc.
fn tim_khung_dong(cot: &str, v: &V, khung: &[Dong<'_>]) -> Kq<Option<V>> {
    if v.trong() || khung.is_empty() {
        return Ok(None);
    }
    let tk = tu_khoa(cot);
    let can = COT_TO_THUA.contains(&cot) || cot == "K";
    let mut tot: Option<(u8, usize, (usize, usize))> = None;
    for (i, d) in khung.iter().enumerate() {
        let Some(kq) = khop_dong(cot, v, &d.g)? else { continue };
        let mut diem = if co_tu_khoa(tk, &d.g_chu)? { 2 } else { 0 };
        if diem == 0 && !tk.is_empty() {
            for (j, k) in khung.iter().enumerate() {
                if j != i && k.x1 <= d.x0 + 0.02 && cung_dong(k, d) && co_tu_khoa(tk, &k.g_chu)? {
                    diem = 1;
                    break;
                }
            }
        }
        if can && diem == 0 {
            continue;
        }
        if tot.is_none_or(|t| diem > t.0) {
            tot = Some((diem, i, kq));
        }
    }
    let Some((_, i, (dau, cuoi))) = tot else { return Ok(None) };
    let Some(d) = khung.get(i) else { return Ok(None) };
    #[allow(clippy::cast_precision_loss)]
    let (n, dau, cuoi) = (d.g.len().max(1) as f64, dau as f64, cuoi as f64);
    let rong = (d.x1 - d.x0) / n;
    let (y0, y1) = (d.goc.get(2).cloned().unwrap_or_default(), d.goc.get(4).cloned().unwrap_or_default());
    Ok(Some(V::Ds(vec![
        V::Thuc(py::lam_tron(py_max(d.x0, d.x0 + (dau - 0.5) * rong), 4)),
        y0,
        V::Thuc(py::lam_tron(py_min(d.x1, d.x0 + (cuoi + 0.5) * rong), 4)),
        y1,
    ])))
}

/// `toa_do.find_frame(cot, gia_tri, khung)` → hộp [x0, y0, x1, y1] (0–1) hoặc None.
pub fn tim_khung(cot: &str, v: &V, khung: &V) -> Kq<Option<V>> {
    if v.trong() || !khung.co() {
        return Ok(None);
    }
    tim_khung_dong(cot, v, &cac_dong(khung)?)
}

/// `_hop_le(b)`
fn hop_le(b: Option<&V>) -> bool {
    let Some(V::Ds(x) | V::Bo(x)) = b.map(V::that) else { return false };
    x.len() == 4
        && x.iter().all(|v| match v.that() {
            V::Dung(_) => true,
            V::So(n) => (0..=1).contains(n),
            V::Thuc(f) => (0.0..=1.0).contains(f),
            _ => false,
        })
}

/// Một trang đã có khung: (file, trang) → (loại, các dòng).
pub struct TrangKhung<'a> {
    pub file: &'a V,
    pub page: &'a V,
    pub loai: &'a V,
    pub khung: &'a V,
}

fn cung_khoa(a: (&V, &V), b: (&V, &V)) -> Kq<bool> {
    Ok(a.0.bang(b.0)? && a.1.bang(b.1)?)
}

/// `d[k] = v` với khóa chuỗi bất kỳ: khóa đã có giữ chỗ.
fn dat(t: &mut Tu, k: &str, v: V) {
    match t.0.iter_mut().find(|(x, _)| x == k) {
        Some((_, cu)) => *cu = v,
        None => t.0.push((Cow::Owned(k.to_string()), v)),
    }
}

/// Phần dòng của `toa_do.assign_frames`: `_fields_src` mới của từng dòng (cùng thứ tự khóa với bản Python sửa tại chỗ). `trang`: các mục của
/// dict `trang` theo thứ tự chèn (khóa không trùng); `cot_bo`: cột không tìm.
pub fn gan_o(rows: &[V], trang: &[TrangKhung<'_>], cot_bo: &[String]) -> Kq<Vec<V>> {
    let mut dong = Vec::with_capacity(trang.len());
    for t in trang {
        dong.push(cac_dong(t.khung)?);
    }
    let la_gt = |t: &TrangKhung<'_>| matches!(t.loai.that(), V::Chu(s) if s == "GT");
    let gcn: Vec<usize> = (0..trang.len()).filter(|&i| trang.get(i).is_some_and(|t| !la_gt(t))).collect();
    let gt: Vec<usize> = (0..trang.len()).filter(|&i| trang.get(i).is_some_and(la_gt)).collect();
    let thu_tu_gcn: Vec<usize> = gcn.iter().chain(&gt).copied().collect();
    let thu_tu_gt: Vec<usize> = gt.iter().chain(&gcn).copied().collect();
    let tim_trang = |f: &V, p: &V| -> Kq<Option<usize>> {
        if [f, p].iter().any(|x| matches!(x.that(), V::Ds(_) | V::Tu(_))) {
            return khong_chac("khóa trang không băm được");
        }
        for (i, t) in trang.iter().enumerate() {
            if cung_khoa((f, p), (t.file, t.page))? {
                return Ok(Some(i));
            }
        }
        Ok(None)
    };
    let mut ra = Vec::with_capacity(rows.len());
    for r in rows {
        let V::Tu(r) = r.that() else {
            return khong_chac("dòng không phải dict");
        };
        let mut src = match r.lay("_fields_src").map(V::that) {
            Some(V::Tu(t)) => t.clone(),
            _ => Tu::default(),
        };
        let mut the: Option<usize> = None;
        let thu_tu = r.0.iter().filter(|(k, _)| k == "I").chain(r.0.iter().filter(|(k, _)| k != "I"));
        for (c, v) in thu_tu {
            let c: &str = c;
            if c.starts_with('_') || cot_bo.iter().any(|x| x == c) || v.trong() {
                continue;
            }
            let s = match src.lay(c).map(V::that) {
                Some(V::Tu(t)) => Some(t.clone()),
                _ => None,
            };
            if let Some(s) = &s
                && matches!(s.lay("hop").map(V::that), Some(V::Chu(h)) if h == "llm")
                && hop_le(s.lay("bbox"))
            {
                continue;
            }
            if let Some(mut s) = s.clone()
                && s.lay("file").is_some_and(V::co)
                && s.lay("page").is_some_and(V::co)
                && !s.lay("tu_khung").is_some_and(V::co)
            {
                let (f, p) = (
                    s.lay("file").cloned().unwrap_or_default(),
                    s.lay("page").cloned().unwrap_or_default(),
                );
                let hop = match tim_trang(&f, &p)? {
                    Some(i) => tim_khung_dong(c, v, dong.get(i).map_or(&[], Vec::as_slice))?,
                    None if hop_le(s.lay("bbox")) => s.lay("bbox").cloned(),
                    None => None,
                };
                s.dat("bbox", V::from(hop));
                dat(&mut src, c, V::Tu(s));
                continue;
            }
            if KHONG_TIM_KHAC_TRANG.contains(&c) {
                continue;
            }
            let rieng = if ["I", "J", "K", "L"].contains(&c) {
                &thu_tu_gt
            } else {
                &thu_tu_gcn
            };
            let mut thay = false;
            for &k in the.iter().chain(rieng) {
                let (Some(t), Some(d)) = (trang.get(k), dong.get(k)) else {
                    continue;
                };
                if let Some(b) = tim_khung_dong(c, v, d)? {
                    let moi = crate::gia::tu! { "file" => t.file.clone(), "page" => t.page.clone(), "bbox" => b, "conf" => V::Rong, "tu_khung" => true };
                    dat(&mut src, c, moi);
                    if c == "I" {
                        the = Some(k);
                    }
                    thay = true;
                    break;
                }
            }
            if !thay && s.as_ref().is_some_and(|s| s.lay("tu_khung").is_some_and(V::co)) {
                src.0.retain(|(k, _)| k != c);
            }
        }
        ra.push(V::Tu(src));
    }
    Ok(ra)
}

/// CN-8: cột đối chiếu giá trị đọc với khung RapidOCR — ô chép thẳng từ giấy. Bỏ cột suy ra (V / W quy đổi tờ, Q địa chỉ 2 cấp, AB /
/// AG / AL nguồn gốc đã chuẩn hóa) và cột không tìm (`COT_KHONG_TIM`).
pub const COT_DOI_CHIEU: &[&str] = &[
    "C", "D", "E", "H", "I", "J", "K", "L", "O", "P", "T", "U", "X", "Z", "AA", "AE", "AF", "AJ", "AK", "AZ",
];

/// Bỏ các số 0 đầu.
fn bo_0(c: &[char]) -> &[char] {
    let n = c.iter().take_while(|&&k| k == '0').count();
    c.get(n..).unwrap_or(&[])
}

/// Số nguyên `so` (toàn chữ số) đứng riêng trong `g` — trước không phải chữ / số / dấu chấm phẩy, sau không phải chữ / số — so sau khi
/// bỏ số 0 đầu cả hai bên: tờ / thửa "07" ↔ "7" trên giấy.
fn so_rieng(g: &[char], so: &[char]) -> bool {
    let so = bo_0(so);
    let mut i = 0;
    while i < g.len() {
        let n = g.get(i..).map_or(0, |r| r.iter().take_while(|&&c| la_d(c)).count());
        if n == 0 {
            i += 1;
            continue;
        }
        let dau_ok = i == 0 || g.get(i - 1).is_none_or(|&c| !(la_tu(c) || la_cham_phay(c)));
        let cuoi_ok = g.get(i + n).is_none_or(|&c| !la_tu(c));
        if dau_ok && cuoi_ok && g.get(i..i + n).is_some_and(|x| bo_0(x) == so) {
            return true;
        }
        i += n;
    }
    false
}

/// Ô mã định danh (C, E, I, P, AZ) có phải mã thật không: không có chữ số nào ("Chết" ở ô I, "-", "?", chỉ ký hiệu) → không đối chiếu.
fn la_ma_that(v: &V) -> Kq<bool> {
    Ok(gon_gia(v)?.chars().any(la_d))
}

/// Ô `cot` = `v` có trên dòng `g` không. Mã định danh (C, E, I, P, AZ) phải khớp tuyệt đối (chữ / số liền nhau, không cho sai ký tự
/// như `_tim_gan`); số tờ / thửa (T, U) toàn chữ số so bỏ số 0 đầu ([`so_rieng`]); ngày (D, J), diện tích đã khớp đúng số ở
/// [`khop_dong`]; cột chữ như [`khop_dong`] (cho sai vài ký tự, đủ phần lớn các từ).
fn khop_dong_chat(cot: &str, v: &V, g: &[char]) -> Kq<bool> {
    if matches!(cot, "T" | "U") {
        let gv = ky(&gon_gia(v)?);
        if !gv.is_empty() && deu_so(&gv) {
            return Ok(so_rieng(g, &gv));
        }
    }
    if COT_MA.contains(&cot) {
        let mau: Ch = gon_gia(v)?.chars().filter(|&c| la_tu(c)).collect();
        if mau.len() < 4 {
            return Ok(tu_rieng(g, &mau).is_some());
        }
        let so: Ch = g.iter().copied().filter(|&c| so_hoac_chu(c)).collect();
        return Ok(tim(&so, &mau).is_some());
    }
    Ok(khop_dong(cot, v, g)?.is_some())
}

/// CN-8: các cột của dòng `r` (trong [`COT_DOI_CHIEU`], có giá trị) mà giá trị đã đọc không thấy trên dòng khung RapidOCR nào của
/// `cac_khung` (khung các trang của hồ sơ, dạng `pages[].khung`). Không có dòng khung nào → không kết luận (danh sách rỗng). Ô mã
/// không phải mã thật ([`la_ma_that`]: "Chết", "-", "?") không đối chiếu.
pub fn cot_can_xem(r: &Tu, cac_khung: &[&V]) -> Kq<Vec<&'static str>> {
    let mut dong = Vec::new();
    for k in cac_khung {
        dong.extend(cac_dong(k)?);
    }
    if dong.is_empty() {
        return Ok(Vec::new());
    }
    let mut ra = Vec::new();
    for &c in COT_DOI_CHIEU {
        let Some(v) = r.lay(c) else { continue };
        if v.trong() || (COT_MA.contains(&c) && !la_ma_that(v)?) {
            continue;
        }
        let mut thay = false;
        for d in &dong {
            if khop_dong_chat(c, v, &d.g)? {
                thay = true;
                break;
            }
        }
        if !thay {
            ra.push(c);
        }
    }
    Ok(ra)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(t: &str, x0: f64, y0: f64, x1: f64, y1: f64) -> V {
        V::Ds(vec![V::from(t), V::Thuc(x0), V::Thuc(y0), V::Thuc(x1), V::Thuc(y1), V::Thuc(0.9)])
    }

    #[test]
    fn gon_bo_dau() {
        assert_eq!(gon("  Nguyễn   Văn\tĐức "), "nguyen van duc");
    }

    #[test]
    fn tim_ngay_va_so() {
        let g = ky("ngay 05 thang 3 nam 2019");
        assert_eq!(khop_dong("D", &V::from("2019-03-05"), &g).ok().flatten(), Some((5, 24)));
        let g = ky("dien tich: 1234,50 m2");
        assert_eq!(khop_dong("AA", &V::Thuc(1234.5), &g).ok().flatten(), Some((11, 18)));
        assert_eq!(khop_dong("AA", &V::So(1234), &ky("1234,00 m")).ok().flatten(), Some((0, 7)));
    }

    #[test]
    fn tim_ma_gan_dung() {
        let g = ky("so 0123 4567 8901");
        assert_eq!(khop_dong("I", &V::from("012345678901"), &g).ok().flatten(), Some((3, 17)));
        assert_eq!(khop_dong("I", &V::from("012345678909"), &g).ok().flatten(), Some((3, 17)));
    }

    #[test]
    fn can_xem_dinh_danh_chat_chu_noi() {
        let khung = V::Ds(vec![
            d("Số CCCD: 0123 4567 8901", 0.1, 0.1, 0.5, 0.15),
            d("Họ và tên: NGUYEN VAN AN", 0.1, 0.2, 0.5, 0.25),
            d("Ngày sinh: 05/03/1960", 0.1, 0.3, 0.5, 0.35),
            d("Thửa đất số: 12, tờ bản đồ số: 7", 0.1, 0.4, 0.5, 0.45),
        ]);
        let dong = |i: &str, h: &str, j: &str| {
            let v = crate::gia::tu! { "I" => V::from(i), "H" => V::from(h), "J" => V::from(j), "U" => V::from("12"), "V" => V::from("99"), "_rel" => V::from("x") };
            let V::Tu(t) = v else { panic!("tu! không ra dict") };
            t
        };
        // đúng hết; V (quy đổi tờ) không đối chiếu
        let r = dong("012345678901", "Nguyễn Văn An", "1960-03-05");
        assert_eq!(cot_can_xem(&r, &[&khung]).ok(), Some(vec![]));
        // định danh sai một chữ số → cần xem (khop_dong vẫn cho qua); họ tên sai một chữ vẫn qua; ngày sai năm → cần xem
        let r = dong("012345678909", "Nguyễn Văn Anh", "1961-03-05");
        assert!(
            khop_dong("I", &V::from("012345678909"), &ky(&gon("Số CCCD: 0123 4567 8901")))
                .ok()
                .flatten()
                .is_some()
        );
        assert_eq!(cot_can_xem(&r, &[&khung]).ok(), Some(vec!["I", "J"]));
        // không có khung: không kết luận
        assert_eq!(cot_can_xem(&r, &[]).ok(), Some(vec![]));
        assert_eq!(cot_can_xem(&r, &[&V::Ds(vec![])]).ok(), Some(vec![]));
    }

    /// Dòng (cột, giá trị) → `Tu`.
    fn dong_tu(o: &[(&'static str, V)]) -> Tu {
        Tu(o.iter().map(|(k, v)| (std::borrow::Cow::Borrowed(*k), v.clone())).collect())
    }

    #[test]
    fn can_xem_bo_qua_o_ma_khong_phai_ma() {
        let khung = V::Ds(vec![d("Họ và tên: LÊ VĂN BÌNH", 0.1, 0.1, 0.5, 0.15)]);
        // "Chết" ở ô I (Rà soát OCR cho chọn), "-" / "?" / chỉ ký hiệu / chỉ chữ ở các ô mã khác: không phải mã → không báo
        let r = dong_tu(&[
            ("H", V::from("Lê Văn Bình")),
            ("I", V::from("Chết")),
            ("C", V::from("-")),
            ("E", V::from("?")),
            ("P", V::from("--/--")),
            ("AZ", V::from("không có")),
        ]);
        assert_eq!(cot_can_xem(&r, &[&khung]).ok(), Some(vec![]));
        // mã thật không có trên giấy vẫn báo
        let r = dong_tu(&[("I", V::from("Chết")), ("C", V::from("CS 123456"))]);
        assert_eq!(cot_can_xem(&r, &[&khung]).ok(), Some(vec!["C"]));
    }

    #[test]
    fn can_xem_so_0_dau_ngay_dien_tich_o_trong() {
        let khung = V::Ds(vec![
            d("Thửa đất số: 07, tờ bản đồ số: 7", 0.1, 0.1, 0.5, 0.15),
            d("Ngày sinh: 5/3/1960", 0.1, 0.2, 0.5, 0.25),
            d("Cấp ngày 2019-03-05", 0.1, 0.3, 0.5, 0.35),
            d("Diện tích: 120.5 m2, đất ở 300,0 m2, 45,25 m2", 0.1, 0.4, 0.5, 0.45),
        ]);
        let xem = |o: &[(&'static str, V)]| cot_can_xem(&dong_tu(o), &[&khung]).ok();
        // tờ / thửa: "07" ↔ "7" cả hai chiều; số khác thì báo (17 không khớp 7, 0 đầu không làm 70 thành 7)
        assert_eq!(xem(&[("T", V::from("07")), ("U", V::from("7"))]), Some(vec![]));
        assert_eq!(xem(&[("T", V::So(7)), ("U", V::from("007"))]), Some(vec![]));
        assert_eq!(xem(&[("T", V::from("17")), ("U", V::from("70"))]), Some(vec!["T", "U"]));
        // ngày: giá trị dd/mm/yyyy hay ISO đều khớp giấy ghi kiểu kia
        assert_eq!(xem(&[("J", V::from("05/03/1960")), ("D", V::from("05/03/2019"))]), Some(vec![]));
        assert_eq!(xem(&[("J", V::from("1960-03-05")), ("D", V::from("2019-3-5"))]), Some(vec![]));
        assert_eq!(xem(&[("J", V::from("06/03/1960"))]), Some(vec!["J"]));
        // diện tích: dấu phẩy / chấm thập phân, số nguyên ↔ "300,0"
        assert_eq!(
            xem(&[("AA", V::from("120,5")), ("AF", V::from("300")), ("AK", V::Thuc(45.25))]),
            Some(vec![])
        );
        assert_eq!(xem(&[("AA", V::from("120,6")), ("AF", V::from("30"))]), Some(vec!["AA", "AF"]));
        // ô trống phía LLM: không báo; có giá trị mà giấy không có: báo
        assert_eq!(xem(&[("H", V::from("")), ("I", V::Rong), ("AA", V::from(""))]), Some(vec![]));
        assert_eq!(xem(&[("H", V::from("Lê Văn Bình"))]), Some(vec!["H"]));
    }

    #[test]
    fn hop_theo_tu_khoa() {
        let khung = V::Ds(vec![d("Thửa đất số: 12", 0.1, 0.2, 0.3, 0.25), d("12", 0.5, 0.5, 0.6, 0.55)]);
        let b = tim_khung("U", &V::from("12"), &khung).ok().flatten();
        let Some(V::Ds(b)) = b else { panic!("không thấy hộp") };
        assert!(matches!(b.first(), Some(V::Thuc(x)) if (*x - 0.2667).abs() < 1e-9));
    }
}
