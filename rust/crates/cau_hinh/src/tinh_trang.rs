//! Tình trạng toàn trình của một địa bàn: bước nào đã chạy, số liệu, còn thiếu gì (scripts/tinh_trang.py) → Markdown.

use std::path::{Path, PathBuf};
use std::sync::LazyLock;
use std::time::SystemTime;

use loi::chu::nfc;
use loi::py;
use regex::Regex;

use crate::bang_tinh::{self, O, chu_hoac};
use crate::cau_hinh::CauHinh;
use crate::duong_dan::{self, CuaDiaBan, PHAN_LOAI_FILE, Phien, thu_muc_dot};
use crate::json::J;
use crate::loi::{Kq, tep as loi_tep};
use crate::phien::{la_bang_chinh, la_bang_ra_soat};
use crate::tep::{self, TuDien};

const COT_SO: [&str; 1] = ["Chủ sử dụng xác minh"];
const COT_BAO_CAO: [&str; 10] = ["C", "D", "E", "H", "I", "J", "T", "U", "Z", "AA"];

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static DIEM: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\*\*Đúng (\d+)/(\d+) ô = ([\d.,]+)%\*\*").expect("mẫu viết sẵn"));

fn luc(t: SystemTime) -> String {
    tep::gio_may(t).format("%d/%m/%Y %H:%M").to_string()
}

fn gio_sua(p: &Path) -> Kq<SystemTime> {
    std::fs::metadata(p).and_then(|m| m.modified()).map_err(loi_tep(p))
}

fn luc_sua(p: &Path) -> Kq<String> {
    gio_sua(p).map(luc)
}

/// d[a][b]…; thiếu → None
fn sau<'a>(d: &'a J, duong: &[&str]) -> &'a J {
    duong.iter().try_fold(d, |d, k| d.lay(k)).unwrap_or(&J::Rong)
}

/// Các dòng của một sheet theo tiêu đề dòng 1 (`_sheet_rows`).
struct Bang {
    cot: Vec<String>,
    hang: Vec<Vec<Option<O>>>,
}

impl Bang {
    /// sheet None: sheet đầu tiên; không có sheet → bảng rỗng
    fn doc(p: &Path, sheet: Option<&str>) -> Kq<Bang> {
        let mut wb = bang_tinh::mo(p)?;
        let cac = wb.ten_sheet();
        let ten = sheet
            .map(str::to_string)
            .or_else(|| cac.first().cloned())
            .filter(|t| cac.contains(t));
        let mut b = Bang {
            cot: Vec::new(),
            hang: Vec::new(),
        };
        let Some(ten) = ten else {
            return Ok(b);
        };
        let ws = wb.sheet(&ten)?;
        let max_c = ws.cac_hang().iter().flat_map(|h| &h.1).map(|x| x.0).max().unwrap_or(0);
        b.cot = (1..=max_c)
            .map(|c| ws.o(1, c).map_or_else(String::new, |o| nfc(&o.str())))
            .collect();
        for (r, h) in ws.cac_hang() {
            if *r > 1 && h.iter().any(|x| !x.1.trong()) {
                let mut dong = vec![None; b.cot.len()];
                for (c, v) in h {
                    let v = if let O::Chu(s) = v { O::Chu(nfc(s)) } else { v.clone() };
                    if let Some(x) = dong.get_mut(usize::try_from(*c).unwrap_or(0).wrapping_sub(1)) {
                        *x = Some(v);
                    }
                }
                b.hang.push(dong);
            }
        }
        Ok(b)
    }

    /// Giá trị của cột `ten` ở từng dòng (tên lặp: cột sau; không có cột: None).
    fn cot(&self, ten: &str) -> Vec<Option<&O>> {
        let c = self.cot.iter().rposition(|t| t == ten);
        self.hang.iter().map(|h| h.get(c?)?.as_ref()).collect()
    }
}

/// `_blank`
fn trong(o: Option<&O>) -> bool {
    o.is_none_or(|o| py::cat(&o.str()).is_empty())
}

/// `Counter(str(v or neu))`
fn dem(ds: &[Option<&O>], neu: &str) -> TuDien<usize> {
    let mut ra = TuDien::default();
    for o in ds {
        let s = chu_hoac(*o);
        ra.dem(if s.is_empty() { neu } else { &s });
    }
    ra
}

fn noi_dem(d: &TuDien<usize>) -> String {
    d.cac().iter().map(|(k, v)| format!("{k} {v}")).collect::<Vec<_>>().join(", ")
}

struct DauVao {
    excel: Vec<String>,
    pdf: usize,
    zip: usize,
}

/// File thẳng trong p có đuôi `.xlsx`, xếp theo giờ sửa
fn xlsx_theo_gio(p: &Path, giu: impl Fn(&str) -> bool) -> Kq<Vec<PathBuf>> {
    let mut ds = Vec::new();
    for f in tep::con(p).unwrap_or_default() {
        if f.is_file() && tep::co_duoi(&tep::ten(&f), ".xlsx") && giu(&tep::ten(&f)) {
            ds.push((gio_sua(&f)?, f));
        }
    }
    ds.sort_by_key(|x| x.0);
    Ok(ds.into_iter().map(|x| x.1).collect())
}

fn dau_vao(dd: &CuaDiaBan) -> DauVao {
    let mut excel: Vec<String> = tep::con(&dd.input_excel)
        .unwrap_or_default()
        .iter()
        .filter(|f| f.is_file())
        .map(|f| tep::ten(f))
        .collect();
    // glob '*.xls*'
    excel.retain(|t| {
        if cfg!(windows) {
            t.to_lowercase().contains(".xls")
        } else {
            t.contains(".xls")
        }
    });
    excel.sort();
    let cay = tep::cay(&dd.input_ho_so);
    let co = |duoi: &str| cay.iter().filter(|p| tep::co_duoi(&tep::ten(p), duoi)).count();
    DauVao {
        excel,
        pdf: co(".pdf"),
        zip: co(".zip"),
    }
}

fn cac_dot(dd: &CuaDiaBan) -> Kq<Vec<(String, Phien)>> {
    let mut ten: Vec<String> = tep::con(&dd.dot)
        .unwrap_or_default()
        .iter()
        .filter(|d| d.is_dir())
        .map(|d| tep::ten(d))
        .collect();
    ten.sort_by_cached_key(|t| py::casefold(t));
    ten.into_iter().map(|t| thu_muc_dot(&t, &dd.dot).map(|p| (t, p))).collect()
}

/// Bước 1 của một phiên: (mã phiên, giờ, nội dung phan_loai.json)
fn buoc_1(dots: &[(String, Phien)]) -> Kq<Vec<(String, String, J)>> {
    let mut ra = Vec::new();
    for (ma, td) in dots {
        let f = td.phan_loai.join(PHAN_LOAI_FILE);
        if f.exists() {
            let log = tep::json(&td.phan_loai.join("phan_loai.json")).filter(J::co).unwrap_or_default();
            ra.push((ma.clone(), luc_sua(&f)?, log));
        }
    }
    Ok(ra)
}

struct Buoc2 {
    luc: String,
    so_thua: usize,
    xac_minh: TuDien<usize>,
    cap_gcn: TuDien<usize>,
    thieu: Vec<(&'static str, usize)>,
    du: usize,
    xung_dot: usize,
}

fn buoc_2(dd: &CuaDiaBan) -> Kq<Option<Buoc2>> {
    let f = &dd.theo_doi;
    if !f.exists() {
        return Ok(None);
    }
    let b = Bang::doc(f, Some("THEO DÕI"))?;
    let (xm, gcn) = (b.cot("Xác minh chủ"), b.cot("Tình trạng cấp GCN"));
    let can: Vec<Vec<Option<&O>>> = COT_SO.iter().map(|c| b.cot(c)).collect();
    let la = |o: Option<&O>, s: &str| matches!(o, Some(O::Chu(x)) if x == s);
    let du = (0..b.hang.len()).filter(|&i| {
        la(xm.get(i).copied().flatten(), "Đã xác minh")
            && la(gcn.get(i).copied().flatten(), "Chưa cấp")
            && can.iter().all(|c| !trong(c.get(i).copied().flatten()))
    });
    Ok(Some(Buoc2 {
        luc: luc_sua(f)?,
        so_thua: b.hang.len(),
        xac_minh: dem(&xm, "trống"),
        cap_gcn: dem(&gcn, "trống"),
        thieu: COT_SO
            .iter()
            .zip(&can)
            .map(|(c, v)| (*c, v.iter().filter(|o| trong(**o)).count()))
            .collect(),
        du: du.count(),
        xung_dot: Bang::doc(f, Some("Xung đột nguồn"))?.hang.len(),
    }))
}

struct Buoc4 {
    ma: String,
    luc: String,
    /// None: chưa có tong_ket.json
    tong_ket: Option<J>,
    ra_soat: Option<PathBuf>,
    trang_thai: TuDien<usize>,
    thieu: Vec<(&'static str, usize)>,
    bo_qua: usize,
    danh_gia: Option<String>,
}

fn buoc_4(dots: &[(String, Phien)]) -> Kq<Vec<Buoc4>> {
    let mut ra = Vec::new();
    for (ma, td) in dots {
        if !(td.manifest.exists() || td.tong_ket.exists() || td.ho_so.exists()) {
            continue;
        }
        let tong_ket = tep::json(&td.tong_ket);
        let luc = luc_sua(if tong_ket.as_ref().is_some_and(J::co) {
            &td.tong_ket
        } else {
            &td.dot
        })?;
        let mut b = Buoc4 {
            ma: ma.clone(),
            luc,
            tong_ket,
            ra_soat: xlsx_theo_gio(&td.dot, la_bang_ra_soat)?.pop(),
            trang_thai: TuDien::default(),
            thieu: Vec::new(),
            bo_qua: 0,
            danh_gia: None,
        };
        if let Some(f) = &b.ra_soat {
            let bang = Bang::doc(f, Some("Rà soát"))?;
            let tt = bang.cot("Trạng thái rà soát");
            b.trang_thai = dem(&tt, "Chưa kiểm");
            let bo = |i: usize| matches!(tt.get(i), Some(Some(O::Chu(s))) if s == "Loại bỏ");
            for k in COT_BAO_CAO {
                if let Some(cot) = bang.cot.iter().find(|h| h.starts_with(&format!("{k} ·"))) {
                    let n = bang.cot(cot).iter().enumerate().filter(|(i, o)| !bo(*i) && trong(**o)).count();
                    b.thieu.push((k, n));
                }
            }
            let m = tep::json(&td.manifest).unwrap_or_default();
            let cac = m.lay("files").and_then(J::ds).unwrap_or_default();
            b.bo_qua = cac.iter().filter(|f| f.lay("trang_thai").and_then(J::chu) != Some("ok")).count();
        }
        if let Ok(dg) = std::fs::read_to_string(td.danh_gia.join(format!("{ma}.md"))) {
            b.danh_gia = Some(
                DIEM.captures(&dg)
                    .map_or_else(|| "có file".to_string(), |m| format!("{}/{} ô ({}%)", &m[1], &m[2], &m[3])),
            );
        }
        ra.push(b);
    }
    Ok(ra)
}

struct Buoc5 {
    ma: String,
    ten: String,
    luc: String,
    dat: bool,
    loi: String,
}

fn buoc_5(dots: &[(String, Phien)]) -> Kq<Vec<Buoc5>> {
    let mut ra = Vec::new();
    for (ma, td) in dots {
        let Some(f) = xlsx_theo_gio(&td.bao_cao, |_| true)?.pop() else {
            continue;
        };
        let ten = tep::ten(&f);
        let kiem = |t: String| tep::json(&td.log.join(t)).filter(J::co);
        let k = kiem(format!("{}_kiem.json", tep::than(&ten))).or_else(|| kiem("kiem_bao_cao.json".to_string()));
        let k = k.unwrap_or_default();
        let kc = sau(&k, &["kiem_cong_thuc"]);
        let loi: Vec<String> = kc.lay("loi").and_then(J::ds).unwrap_or_default().iter().map(J::str).collect();
        ra.push(Buoc5 {
            ma: ma.clone(),
            luc: luc_sua(&f)?,
            ten,
            dat: sau(kc, &["dat"]).co(),
            loi: loi.join("; "),
        });
    }
    Ok(ra)
}

/// n ký tự đầu
fn cat_dau(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}

/// `build(root, dia_ban)`
pub fn dung(c: &CauHinh, root: &Path, dia_ban: Option<&str>) -> Kq<String> {
    let dia_ban = match dia_ban.filter(|d| !d.is_empty()) {
        Some(d) => Some(d.to_string()),
        None => c.chon_dia_ban(root)?.filter(|d| !d.is_empty()),
    };
    let mut l = vec![format!("# Tình trạng xử lý — {}", luc(SystemTime::now()))];
    let mo_ta = format!("Thư mục dự án: `{}`", tep::chu(root));
    let Some(dia_ban) = dia_ban else {
        let co = c.liet_ke_dia_ban(root);
        let cau = if co.is_empty() {
            "Chưa có địa bàn nào: tạo ở trang Quản trị của giao diện — nút \"Thêm xã / phường\" ở mục Xã / phường \
             (data/<tinh>/<phuong>/dau_vao/)."
                .to_string()
        } else {
            format!(
                "Địa bàn đã có: {} — chọn ở ô Địa bàn làm việc đầu trang của giao diện hoặc --dia-ban.",
                co.join(", ")
            )
        };
        l.push(format!("{mo_ta} — **chưa chọn địa bàn**. {cau}"));
        return Ok(l.join("\n"));
    };
    let dd = duong_dan::cua_dia_ban(root, &dia_ban)?;
    let inp = dau_vao(&dd);
    let dots = cac_dot(&dd)?;
    let (s1, s2, s4, s5) = (buoc_1(&dots)?, buoc_2(&dd)?, buoc_4(&dots)?, buoc_5(&dots)?);
    let tuong_doi = dd.dir.strip_prefix(root).unwrap_or(&dd.dir);
    l.push(format!("{mo_ta} — địa bàn `{dia_ban}` (`{}`)", tep::chu(tuong_doi)));
    l.push(String::new());
    l.push("## Đầu vào".to_string());
    let excel = if inp.excel.is_empty() {
        " — **chưa có**".to_string()
    } else {
        format!(" — {}", inp.excel.join(", "))
    };
    l.push(format!("- Excel trong `dau_vao/excel`: {} file{excel}", inp.excel.len()));
    let co_quet = inp.pdf > 0 || inp.zip > 0;
    let chua = if co_quet { "" } else { " — **chưa có**" };
    l.push(format!(
        "- Hồ sơ quét trong `dau_vao/ho_so_quet`: {} PDF, {} ZIP{chua}",
        inp.pdf, inp.zip
    ));
    for d in [
        "",
        "## Luồng Excel đất đai",
        "",
        "| Bước | Trạng thái | Số liệu | Còn thiếu |",
        "|---|---|---|---|",
    ] {
        l.push(d.to_string());
    }
    l.push(dong_buoc_1(&s1));
    l.push(dong_buoc_2(s2.as_ref()));
    l.push(String::new());
    l.push(format!("**Bước tiếp theo (luồng Excel):** {}", tiep_excel(&inp, &s1, s2.as_ref())));
    for d in ["", "## Luồng hồ sơ quét", ""] {
        l.push(d.to_string());
    }
    if s4.is_empty() {
        let can = if co_quet {
            format!("Có {} PDF, {} ZIP sẵn sàng", inp.pdf, inp.zip)
        } else {
            "Cần PDF/ZIP trong `dau_vao/ho_so_quet`".to_string()
        };
        l.push("| Bước | Trạng thái | Số liệu | Còn thiếu |".to_string());
        l.push("|---|---|---|---|".to_string());
        l.push(format!("| Bước 4 OCR | **Chưa chạy** | — | {can} |"));
        l.push("| Bước 5 Báo cáo | **Chưa chạy** | — | Cần phiên Bước 4 đã rà soát |".to_string());
    } else {
        l.push("| Phiên | Bước 4 OCR | Rà soát | Thiếu theo cột (dòng chưa loại bỏ) | Bước 5 Báo cáo |".to_string());
        l.push("|---|---|---|---|---|".to_string());
        l.extend(s4.iter().map(|b| dong_phien(b, s5.iter().rev().find(|r| r.ma == b.ma))));
    }
    l.push(String::new());
    l.push(format!("**Bước tiếp theo (luồng hồ sơ quét):** {}", tiep_ocr(&inp, &s4, &s5)));
    l.push(String::new());
    l.push("---".to_string());
    l.push(
        "Chú thích: \"Đủ C, D, I, J\" = có đủ số phát hành, ngày cấp, CCCD, ngày sinh — chưa phải xác nhận đúng pháp lý. Mọi giá trị OCR phải \
         được người kiểm đối chiếu ảnh trước khi xuất báo cáo chính thức."
            .to_string(),
    );
    Ok(l.join("\n"))
}

fn dong_buoc_1(s1: &[(String, String, J)]) -> String {
    let Some(((ma, luc, log), truoc)) = s1.split_last() else {
        return "| Bước 1 Phân loại | **Chưa chạy** | — | Cần Excel trong `dau_vao/excel` |".to_string();
    };
    let o = |d: &[&str]| sau(log, d).str();
    let pl = sau(log, &["buoc", "phan_loai"]).tu().map(|t| &t.0[..]).unwrap_or_default();
    let pl: Vec<String> = pl
        .iter()
        .map(|(k, v)| {
            let x = |k: &str| v.lay(k).unwrap_or(&J::Rong).str();
            format!("{k} {} (có chủ {}, chưa {})", x("tong"), x("co_chu"), x("chua_co_chu"))
        })
        .collect();
    let khac: Vec<&str> = truoc.iter().map(|x| x.0.as_str()).collect();
    let khac = if khac.is_empty() {
        String::new()
    } else {
        format!(", phiên khác: {}", khac.join(", "))
    };
    format!(
        "| Bước 1 Phân loại | Đã chạy — phiên `{ma}` ({luc}){khac} | Sau gộp {} → thu hồi −{}, UBND −{}, đã xử lý −{} → TỔNG HỢP **{}**; {} | \
         Cần rà soát: **{}** thửa (sheet `Cần rà soát`: mã đất ghép / thiếu khóa) |",
        o(&["buoc", "gop", "sau_gop"]),
        o(&["buoc", "thu_hoi", "loai"]),
        o(&["buoc", "ubnd", "tach"]),
        o(&["buoc", "da_xu_ly", "loai"]),
        o(&["ket_qua", "tong_hop"]),
        pl.join(", "),
        o(&["ket_qua", "can_ra_soat"]),
    )
}

fn dong_buoc_2(s2: Option<&Buoc2>) -> String {
    let Some(b) = s2 else {
        return "| Bước 2 Sổ theo dõi | **Chưa tạo** | — | Cần kết quả Bước 1 |".to_string();
    };
    let thieu: Vec<String> = b.thieu.iter().map(|(c, n)| format!("{c}: {n}")).collect();
    format!(
        "| Bước 2 Sổ theo dõi | Đã tạo ({}), {} thửa; xung đột nguồn {} | Xác minh chủ: {}; Cấp GCN: {}; đủ điều kiện làm đơn **{}** | Trống — {} |",
        b.luc,
        b.so_thua,
        b.xung_dot,
        noi_dem(&b.xac_minh),
        noi_dem(&b.cap_gcn),
        b.du,
        thieu.join(", ")
    )
}

fn dong_phien(b: &Buoc4, r5: Option<&Buoc5>) -> String {
    let ocr = match &b.tong_ket {
        None => "đang chạy / dở dang (chưa có tong_ket.json)".to_string(),
        Some(tk) => {
            let o = |k: &str| tk.lay(k).unwrap_or(&J::Rong).str();
            let co = |k: &str| tk.lay(k).is_some_and(J::co);
            let mut s = format!("{} hồ sơ, {} trang LLM", o("ho_so"), o("trang_ok"));
            if co("trang_tesseract") {
                s += &format!(" (Tesseract {})", o("trang_tesseract"));
            }
            if co("trang_chua_ocr") {
                s += &format!(", **chưa OCR {} trang**", o("trang_chua_ocr"));
            }
            s += &format!(", {} dòng, đủ C/D/I/J {}", o("dong_sau_tach"), o("du_CDIJ"));
            if b.bo_qua > 0 {
                s += &format!(", bỏ qua {} file", b.bo_qua);
            }
            if let Some(d) = &b.danh_gia {
                s += &format!(", chấm theo bộ chuẩn: {d}");
            }
            s
        }
    };
    let (rs, thieu) = match &b.ra_soat {
        Some(f) => {
            let thieu: Vec<String> = b.thieu.iter().filter(|x| x.1 > 0).map(|(k, v)| format!("{k} {v}")).collect();
            let thieu = if thieu.is_empty() { "không".to_string() } else { thieu.join(", ") };
            (format!("`{}`: {}", tep::ten(f), noi_dem(&b.trang_thai)), thieu)
        }
        None => ("chưa có bảng".to_string(), "—".to_string()),
    };
    let bc = match r5 {
        None => "chưa xuất".to_string(),
        Some(r) if r.dat => format!("`{}` ({}): **ĐẠT**", r.ten, r.luc),
        Some(r) => format!("`{}` ({}): **CHƯA ĐẠT** — {}", r.ten, r.luc, cat_dau(&r.loi, 120)),
    };
    format!("| `{}` ({}) | {ocr} | {rs} | {thieu} | {bc} |", b.ma, b.luc)
}

fn tiep_excel(inp: &DauVao, s1: &[(String, String, J)], s2: Option<&Buoc2>) -> String {
    if inp.excel.is_empty() {
        return "Đặt Excel của tổ vào `dau_vao/excel/` của địa bàn rồi `python -X utf8 scripts/0_kiem_tra.py --luong excel --moi ...` và Bước 1."
            .to_string();
    }
    let Some((run, ..)) = s1.last() else {
        return "Chạy Bước 1: `python -X utf8 scripts/1_process_land_data.py --moi \"<dau_vao/excel/TDP mới>.xlsx\" [--cu ...] [--da-xu-ly ...] \
                --dot <mã phiên> --roi-buoc-2` (kèm Bước 2 — sổ theo dõi)."
            .to_string();
    };
    let Some(s2) = s2 else {
        return format!("Chạy Bước 2: `python -X utf8 scripts/2_gcn_tracker.py --input \"<dot/{run}/phan_loai/PHAN_LOAI_DAT.xlsx>\"`.");
    };
    let n = |k: &str| s2.xac_minh.lay(k).copied().unwrap_or(0);
    format!(
        "Nhập sổ theo dõi (trang Sổ theo dõi): còn {} thửa chưa xác minh chủ. Đơn đăng ký làm từng người ở trang Nhập đơn đăng ký; đơn ký xong \
         lưu vào `dau_vao/bieu_mau_da_ky/`.",
        n("Chưa xác minh") + n("trống")
    )
}

fn tiep_ocr(inp: &DauVao, s4: &[Buoc4], s5: &[Buoc5]) -> String {
    if inp.pdf == 0 && inp.zip == 0 {
        return "Đặt PDF/ZIP (tên `<Số GCN>-GCN.pdf`, `<Số GCN>-GT.pdf`) vào `dau_vao/ho_so_quet/<bộ>/` của địa bàn.".to_string();
    }
    if s4.is_empty() {
        return "Kiểm rồi chạy Bước 4: `python -X utf8 scripts/0_kiem_tra.py --luong ocr --incoming \"<dau_vao/ho_so_quet/bộ>\" --dot <mã \
                phiên>` → `python -X utf8 scripts/4_ocr_processor.py --source \"<dau_vao/ho_so_quet/bộ>\" --dot <mã phiên> --engine llm \
                --workers 4` (cần NINE_ROUTER_API_KEY trong cửa sổ chạy)."
            .to_string();
    }
    let mot = |b: &Buoc4| {
        let ma = &b.ma;
        if b.tong_ket.is_none() {
            return format!("`{ma}`: Bước 4 chưa xong (chờ chạy xong hoặc chạy lại với mã phiên mới).");
        }
        let chua = b.trang_thai.lay("Chưa kiểm").copied().unwrap_or(0);
        if let Some(f) = b.ra_soat.as_ref().filter(|_| chua > 0) {
            let thieu: Vec<String> = b
                .thieu
                .iter()
                .filter(|(k, v)| *v > 0 && ["C", "D", "I", "J"].contains(k))
                .map(|(k, v)| format!("{k} {v}"))
                .collect();
            let thieu = if thieu.is_empty() { "không".to_string() } else { thieu.join(", ") };
            let ten = tep::ten(f);
            let rs = if la_bang_chinh(&ten) {
                String::new()
            } else {
                format!(" --ra-soat \"{}\"", tep::chu(f))
            };
            return format!(
                "`{ma}`: rà soát {chua} dòng \"Chưa kiểm\" trong `{ten}` (thiếu C/D/I/J: {thieu}), rồi `python -X utf8 \
                 scripts/5_export_ocr_report.py --dot {ma}{rs}`."
            );
        }
        match s5.iter().rev().find(|r| r.ma == *ma) {
            None => format!("`{ma}`: đã rà soát xong — chạy Bước 5: `python -X utf8 scripts/5_export_ocr_report.py --dot {ma}`."),
            Some(r) if !r.dat => format!("`{ma}`: báo cáo CHƯA ĐẠT ({}) — sửa rồi chạy lại Bước 5.", cat_dau(&r.loi, 100)),
            Some(r) => format!("`{ma}`: báo cáo đạt — bàn giao `{}`, cập nhật sổ theo dõi.", r.ten),
        }
    };
    s4.iter().map(mot).collect::<Vec<_>>().join(" ")
}
