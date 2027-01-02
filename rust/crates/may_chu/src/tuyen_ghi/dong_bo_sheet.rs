//! Đồng bộ trạng thái đơn + quy chủ CSDL ↔ sheet TDP trên Drive (lát 3 gỡ Python, 24/12/2026):
//! `GET /api/v1/dia-ban/{id}/ban-do/sheet-drive?tdp=` (routers/ban_do.sheet_drive_tdp → sheet_tdp.sheet_drive) và
//! `POST /api/v1/dia-ban/{id}/ban-do/dong-bo-sheet` (routers/ban_do.dong_bo_sheet → dong_bo_tdp, 644 dòng).
//!
//! Cả hai tuyến ở bảng tuyến ghi + `CHI_DICH_DANH`: không tự bật ở production (kể cả `rust ghi *` / `rust *`),
//! chỉ chạy bản Rust khi file công tắc có dòng đích danh từng tuyến — bật sau khi đã đẩy thử sheet thật có kiểm chứng
//! (việc #1290 còn nợ phía Python). Chưa bật thì Python làm như cũ.
//!
//! Cách làm như bản Python từng bước:
//! - `thu`: khóa theo TDP, đọc `modifiedTime`/`md5Checksum`/`capabilities.canEdit`, tải .xlsx tươi, lập kế hoạch
//!   (DB thắng, ô trống chưa mốc / Tên chủ trống không xóa, cột dò theo tiêu đề) với mốc máy chủ, trả diff + `ma_ke_hoach`.
//! - `ghi`: kiểm lại md5 + `ma_ke_hoach`, lệch thì 409; ghi bản tạm + sao lưu, upload thay nội dung cùng file ID
//!   (`uploadType=media`, header `Content-Type` gộp cùng `Authorization` — lỗi hai header #1290/2ZYJX2), tải lại kiểm
//!   chứng ô nguồn + Chi tiết còn công thức lookup, rồi mới lưu mốc + nhật ký hệ thống.
//! - `tu_dong`: kéo sửa tay trên sheet về CSDL theo mốc (Tên chủ chỉ đẩy, không kéo; cả hai cùng sửa thì DB thắng),
//!   rồi đẩy CSDL lên sheet như lượt `ghi`; không đẩy được ô nào thì lưu mốc của lượt kéo.
//! - Ghi .xlsx bằng crate `xlsx` sửa thẳng XML trong gói zip: phần không đụng tới (autoFilter, filter views
//!   `customSheetViews`, `extLst`) giữ nguyên từng byte — không cần khôi phục sau ghi như openpyxl của bản Python.
//! - Drive bằng service account riêng (khóa `BANIN_TDP_DRIVE_KHOA`, mặc định `/etc/banin/tdp_drive.json`): JWT RS256
//!   tự ký ở crate `google` (`TokenDichVu`), HTTPS qua crate `google`; thư mục mốc/sao lưu `BANIN_DONG_BO_TDP_THU_MUC`
//!   (mặc định `/var/lib/banin/dong-bo-tdp`).
//!
//! Khác bản Python: phần gọi Drive chạy SAU commit của giao dịch xác thực (ngoài hạn 15 giây, như tuyến Google Sheet),
//! trong một giao dịch mới giữ tới lúc ghi nhật ký xong — thứ tự đọc CSDL / gọi Drive / áp kéo / đẩy / nhật ký giữ nguyên,
//! chỉ lệnh ghi của xác thực (lần dùng cuối thiết bị, hạn phiên web) đã commit trước, lỗi Drive không rollback hai lệnh đó.
//! Khóa theo TDP chỉ trong tiến trình cửa (bản Python khóa trong tiến trình Python): bật tuyến Rust thì cửa không chuyển
//! yêu cầu này sang Python nữa nên hai khóa không tranh nhau, trừ khi gọi thẳng cổng Python.

use std::collections::{BTreeMap, HashMap};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, OnceLock, PoisonError};

use google::{CauHinh as CauHinhHttps, Goc, Https, Method, NguonToken, TokenDichVu, YeuCau};
use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::py;
use md5::{Digest, Md5};
use sha2::Sha256;
use sqlx::PgConnection;
use xlsx::{GiaTri, So};

use super::quy_chu as qc;
use super::than::{Chu, Than};
use super::tra_v;
use super::{Ghi, TraLoi, dat_ngu_canh};
use crate::json_py::J as JPy;
use crate::loi_api::{Kq, Loi, api};
use crate::ma_yeu_cau;
use crate::tuyen::ban_do::ghi as bdg;
use crate::tuyen::ban_do::json::J;
use crate::tuyen::ban_do::{IN_LAI, TRANG_THAI_DON};
use crate::xac_thuc::Ai;

/// Ánh xạ TDP → file Drive (trung_tam/sheet_tdp.DEFAULT_TDP_FILES — một nguồn ở bản Python; bản Rust chép lại,
/// `tests/test_tai_lieu_khop_ma.py` / kiểm kê tuyến giữ khớp danh sách tuyến, đổi ánh xạ thì sửa cả hai nơi).
const TEP_TDP: [(&str, &str, &str); 4] = [
    ("Ngân Xuân", "1iXdlaLrjHU1CK_aQwtLLWZXFm7dPEC5B", "TDP Ngân Xuân"),
    ("Minh Đức", "14fy2EkkWdFXs0xmfQYq733UiSOk3tOww", "TDP Minh Đức"),
    ("Dục Quang", "185YdS3swuVwnVXUNt5kG3WaH0Zu53R-f", "TDP Dục Quang"),
    ("Như Thiết", "1E7IV45sOH8hAEpmFKC-XL_Kx1_iwrLt2", "TDP Như Thiết"),
];

fn tep_cua(tdp: &str) -> Option<(&'static str, &'static str)> {
    TEP_TDP.iter().find(|(t, _, _)| *t == tdp).map(|(_, id, ten)| (*id, *ten))
}

/// Cột phía CSDL → (cột trên sheet TDP, danh mục giá trị được phép; None = chữ tự do) — dong_bo_tdp.COT_DONG_BO.
const COT_DONG_BO: [(&str, &str, Option<&[&str]>); 3] = [
    ("Trạng thái đơn", "Trạng thái", Some(&TRANG_THAI_DON)),
    ("In lại", "In lại", Some(&IN_LAI)),
    ("Tên chủ", "Thông tin chủ", None),
];
/// Cột được kéo ngược sheet → CSDL: chỉ trạng thái đơn (dong_bo_tdp.COT_KEO).
const COT_KEO: [(&str, &str, &[&str]); 2] = [("Trạng thái đơn", "Trạng thái", &TRANG_THAI_DON), ("In lại", "In lại", &IN_LAI)];
const SHEET_NGUON: [&str; 3] = ["Đất ở", "Đất NN", "Đất khác"];
/// Thứ tự cột sheet trong một dòng nguồn.
const COT_SHEET: [&str; 3] = ["Trạng thái", "In lại", "Thông tin chủ"];

const KHOA_MAC_DINH: &str = "/etc/banin/tdp_drive.json";
const THU_MUC_MAC_DINH: &str = "/var/lib/banin/dong-bo-tdp";
const MIME_XLSX: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const PHAM_VI_DRIVE: &str = "https://www.googleapis.com/auth/drive";
const CHU_TDP: Chu = Chu {
    it: 0,
    nhieu: 200,
    mau: None,
};
const CHU_CHE_DO: Chu = Chu {
    it: 0,
    nhieu: 10,
    mau: None,
};
const CHU_MA_KE_HOACH: Chu = Chu {
    it: 0,
    nhieu: 100,
    mau: None,
};

/// dong_bo_tdp.DongBoLoi → LoiApi(status, 'dong_bo_sheet', cau) của router.
fn loi_db(status: u16, cau: String) -> Loi {
    api(
        StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_GATEWAY),
        "dong_bo_sheet",
        &cau,
        None,
    )
}

// ------------------------------------------------------------------------------------------------------------ chuẩn giá trị
/// dong_bo_tdp.chuan cho chữ: NFC + cắt khoảng trắng (str.strip của Python).
fn chuan_chu(s: &str) -> String {
    py::cat(&py::nfc(s)).to_string()
}

/// dong_bo_tdp.chuan cho giá trị ô: None → '', số thực nguyên → chữ số nguyên, còn lại str(v) rồi NFC + cắt.
fn chuan_o(v: &GiaTri) -> String {
    match v {
        GiaTri::Rong => String::new(),
        GiaTri::Thuc(x) if x.is_finite() && x.fract() == 0.0 && x.abs() < 9.007_199_254_740_992e15 => chuan_chu(&format!("{}", *x as i64)),
        _ => chuan_chu(&v.str()),
    }
}

/// `str(v)` của giá trị JSON phía CSDL (router: `str(g[cot]).strip()`; kéo: `chuan(rec.get(cot))`).
fn str_j(v: Option<&J>) -> Kq<String> {
    Ok(match v {
        None | Some(J::Rong) => String::new(),
        Some(J::Chu(s)) => s.to_string(),
        Some(J::So(n)) => n.to_string(),
        Some(J::Thuc(x)) if x.is_finite() && x.fract() == 0.0 && x.abs() < 9.007_199_254_740_992e15 => {
            format!("{}", *x as i64)
        }
        Some(J::Thuc(x)) => py::repr(*x),
        Some(J::Dung(b)) => if *b { "True" } else { "False" }.to_string(),
        Some(_) => return Err(Loi::Nhuong("giá trị phía CSDL dạng lạ")),
    })
}

fn slug(tdp: &str) -> String {
    loi::chu::khong_dau_gon(tdp).replace(' ', "-")
}

// ------------------------------------------------------------------------------------------------------------ đọc sheet TDP
#[derive(Debug, Clone)]
struct OSheet {
    dia_chi: Option<String>,
    cot_so: u32,
    gia_tri: String,
    cong_thuc: bool,
}

#[derive(Debug, Clone)]
struct DongSheet {
    sheet: &'static str,
    dong: u32,
    /// Theo thứ tự COT_SHEET.
    o: [OSheet; 3],
}

impl DongSheet {
    fn o_cua(&self, cot_sheet: &str) -> &OSheet {
        let i = COT_SHEET.iter().position(|c| *c == cot_sheet).unwrap_or(0);
        &self.o[i]
    }
}

/// dong_bo_tdp.doc_sheet_tdp: chỉ sheet nguồn, tiêu đề dò trong 5 dòng đầu, tờ/thửa lấy cặp đầu tiên (2 cấp).
fn doc_sheet_tdp(noi_dung: &[u8]) -> Kq<BTreeMap<String, Vec<DongSheet>>> {
    let mut so = So::mo(noi_dung.to_vec()).map_err(|_| Loi::Nhuong("file sheet TDP không đọc được như .xlsx"))?;
    let mut out: BTreeMap<String, Vec<DongSheet>> = BTreeMap::new();
    for ten_sheet in SHEET_NGUON {
        let Some(i) = so.vi_tri(ten_sheet) else { continue };
        let (dong_cuoi, cot_cuoi) = {
            let sh = so.sheet(i).map_err(|_| Loi::Nhuong("sheet nguồn không đọc được"))?;
            (sh.dong_cuoi(), sh.cot_cuoi())
        };
        let mut cot: Option<HashMap<&'static str, u32>> = None;
        for r in 1..=dong_cuoi {
            let dong = {
                let sh = so.sheet(i).map_err(|_| Loi::Nhuong("sheet nguồn không đọc được"))?;
                sh.dong(r, cot_cuoi, false)
                    .map_err(|_| Loi::Nhuong("dòng sheet nguồn không đọc được"))?
            };
            if cot.is_none() {
                if r > 5 {
                    break;
                }
                let ten: Vec<String> = dong.iter().map(chuan_o).collect();
                let tim = |c: &str| ten.iter().position(|t| t == c).map(|p| p as u32 + 1);
                if let (Some(tt), Some(il), Some(to), Some(thua)) =
                    (tim("Trạng thái"), tim("In lại"), tim("Số tờ bản đồ"), tim("Số thứ tự thửa đất"))
                {
                    let mut m = HashMap::from([
                        ("Trạng thái", tt),
                        ("In lại", il),
                        ("Số tờ bản đồ", to),
                        ("Số thứ tự thửa đất", thua),
                    ]);
                    if let Some(chu) = tim("Thông tin chủ") {
                        m.insert("Thông tin chủ", chu);
                    }
                    cot = Some(m);
                }
                continue;
            }
            let cot = cot.clone().unwrap_or_default();
            let lay = |c: u32| dong.get(c as usize - 1).cloned().unwrap_or_default();
            let (to, thua) = (chuan_o(&lay(cot["Số tờ bản đồ"])), chuan_o(&lay(cot["Số thứ tự thửa đất"])));
            if to.is_empty() || thua.is_empty() {
                continue;
            }
            let ma = format!("{to}_{thua}");
            let o = COT_SHEET.map(|cot_sheet| match cot.get(cot_sheet) {
                None => OSheet {
                    dia_chi: None,
                    cot_so: 0,
                    gia_tri: String::new(),
                    cong_thuc: false,
                },
                Some(&c) => {
                    let v = lay(c);
                    let cong_thuc = matches!(v, GiaTri::CongThuc(_));
                    OSheet {
                        dia_chi: Some(format!("{}{r}", xlsx::chu_cot(c))),
                        cot_so: c,
                        gia_tri: if cong_thuc { String::new() } else { chuan_o(&v) },
                        cong_thuc,
                    }
                }
            });
            out.entry(ma).or_default().push(DongSheet {
                sheet: ten_sheet,
                dong: r,
                o,
            });
        }
    }
    Ok(out)
}

/// dong_bo_tdp._kiem_chi_tiet_lookup: đếm ô công thức cột Trạng thái/In lại của Chi tiết; không có sheet → None.
fn kiem_chi_tiet_lookup(noi_dung: &[u8]) -> Kq<Option<usize>> {
    let mut so = So::mo(noi_dung.to_vec()).map_err(|_| Loi::Nhuong("file sheet TDP không đọc được như .xlsx"))?;
    let Some(i) = so.vi_tri("Chi tiết") else { return Ok(None) };
    let (dong_cuoi, cot_cuoi) = {
        let sh = so.sheet(i).map_err(|_| Loi::Nhuong("sheet Chi tiết không đọc được"))?;
        (sh.dong_cuoi(), sh.cot_cuoi())
    };
    let mut cot: Option<(u32, u32)> = None;
    let mut dem = 0usize;
    for r in 1..=dong_cuoi {
        let dong = {
            let sh = so.sheet(i).map_err(|_| Loi::Nhuong("sheet Chi tiết không đọc được"))?;
            sh.dong(r, cot_cuoi, false)
                .map_err(|_| Loi::Nhuong("dòng Chi tiết không đọc được"))?
        };
        if cot.is_none() {
            if r > 5 {
                break;
            }
            let ten: Vec<String> = dong.iter().map(chuan_o).collect();
            if let (Some(a), Some(b)) = (ten.iter().position(|t| t == "Trạng thái"), ten.iter().position(|t| t == "In lại")) {
                cot = Some((a as u32 + 1, b as u32 + 1));
            }
            continue;
        }
        let (a, b) = cot.unwrap_or((0, 0));
        for c in [a, b] {
            if matches!(dong.get(c as usize - 1), Some(GiaTri::CongThuc(_))) {
                dem += 1;
            }
        }
    }
    Ok(Some(dem))
}

// ------------------------------------------------------------------------------------------------------------ mốc
/// Mốc đồng bộ {'o': {khoa_moc: giá trị}} giữ thứ tự khóa như dict của Python.
#[derive(Debug, Clone, Default)]
struct Moc(Vec<(String, String)>);

impl Moc {
    fn lay(&self, khoa: &str) -> Option<&str> {
        self.0.iter().find(|(k, _)| k == khoa).map(|(_, v)| v.as_str())
    }

    fn dat(&mut self, khoa: String, gia_tri: String) {
        match self.0.iter_mut().find(|(k, _)| *k == khoa) {
            Some(x) => x.1 = gia_tri,
            None => self.0.push((khoa, gia_tri)),
        }
    }
}

fn khoa_moc(tdp: &str, ma: &str, cot_sheet: &str) -> String {
    format!("{tdp}|{ma}|{cot_sheet}")
}

fn duong_moc(tdp: &str, thu_muc: &Path) -> PathBuf {
    thu_muc.join(format!("moc-{}.json", slug(tdp)))
}

fn doc_moc(tdp: &str, thu_muc: &Path) -> Kq<Option<Moc>> {
    let p = duong_moc(tdp, thu_muc);
    if !p.exists() {
        return Ok(None);
    }
    let chu = std::fs::read_to_string(&p).map_err(|_| Loi::Nhuong("file mốc đồng bộ không đọc được"))?;
    let v: serde_json::Value = serde_json::from_str(&chu).map_err(|_| Loi::Nhuong("file mốc đồng bộ không phải JSON"))?;
    // giữ thứ tự khóa của file: đọc lại bằng cây JSON của json_py (serde_json::Value xếp khóa)
    let cay = JPy::doc(&chu)?;
    let mut moc = Moc::default();
    if let JPy::Dict(ds) = cay.lay("o") {
        for (k, gt) in ds {
            let gt = match gt {
                JPy::Chu(s) => s.clone(),
                _ => return Err(Loi::Nhuong("mốc đồng bộ có giá trị không phải chữ")),
            };
            moc.dat(k.clone(), gt);
        }
    } else if v.get("o").is_some_and(|o| !o.is_null()) {
        return Err(Loi::Nhuong("mốc đồng bộ thiếu dict 'o'"));
    }
    Ok(Some(moc))
}

fn luu_moc(tdp: &str, moc: &Moc, thu_muc: &Path) -> Kq<()> {
    std::fs::create_dir_all(thu_muc).map_err(|_| Loi::Nhuong("không tạo được thư mục mốc đồng bộ"))?;
    // json.dumps(moc, ensure_ascii=False, indent=1) của bản Python
    let mut ra = String::from("{\n \"phien_ban\": 1,\n \"o\": {");
    for (i, (k, v)) in moc.0.iter().enumerate() {
        if i > 0 {
            ra.push(',');
        }
        ra.push_str(&format!("\n  {}: {}", chu_json(k)?, chu_json(v)?));
    }
    if !moc.0.is_empty() {
        ra.push_str("\n }");
    } else {
        ra.push('}');
    }
    ra.push_str("\n}");
    std::fs::write(duong_moc(tdp, thu_muc), ra).map_err(|_| Loi::Nhuong("không ghi được file mốc đồng bộ"))
}

/// Chữ JSON như `json.dumps(s, ensure_ascii=False)`.
fn chu_json(s: &str) -> Kq<String> {
    let mut ra = String::with_capacity(s.len() + 2);
    ra.push('"');
    for c in s.chars() {
        match c {
            '"' => ra.push_str("\\\""),
            '\\' => ra.push_str("\\\\"),
            '\n' => ra.push_str("\\n"),
            '\r' => ra.push_str("\\r"),
            '\t' => ra.push_str("\\t"),
            '\u{8}' => ra.push_str("\\b"),
            '\u{c}' => ra.push_str("\\f"),
            c if (c as u32) < 0x20 => ra.push_str(&format!("\\u{:04x}", c as u32)),
            c => ra.push(c),
        }
    }
    ra.push('"');
    Ok(ra)
}

// ------------------------------------------------------------------------------------------------------------ lập kế hoạch đẩy
#[derive(Debug, Clone)]
struct OGhi {
    tdp: String,
    ma: String,
    cot: &'static str,
    sheet: &'static str,
    dia_chi: String,
    cot_so: u32,
    dong: u32,
    tren_sheet: String,
    phia_csdl: String,
    moc: Option<String>,
    xung_dot: Option<&'static str>,
}

#[derive(Debug, Clone)]
struct BoQua {
    ma: String,
    loai: &'static str,
    ly_do: String,
}

#[derive(Debug, Default)]
struct KeHoachDay {
    se_ghi: Vec<OGhi>,
    bo_qua: Vec<BoQua>,
    giong_nhau: usize,
    moc_de_xuat: Moc,
}

/// Phía CSDL: {(tdp, mã): [(cột CSDL, giá trị) theo thứ tự COT_DONG_BO]} — router phia_csdl().
type PhiaCsdl = BTreeMap<(String, String), Vec<(&'static str, String)>>;

/// dong_bo_tdp.lap_ke_hoach cho đúng một TDP đã có file (sheet_theo_tdp = {tdp: doc_sheet_tdp}).
fn lap_ke_hoach(phia: &PhiaCsdl, tdp_file: &str, sheet: &BTreeMap<String, Vec<DongSheet>>, moc: Option<&Moc>) -> KeHoachDay {
    let moc_o = moc.cloned().unwrap_or_default();
    let mut kh = KeHoachDay {
        moc_de_xuat: moc_o.clone(),
        ..Default::default()
    };
    for ((tdp, ma), o_csdl) in phia {
        let bo = |kh: &mut KeHoachDay, loai: &'static str, ly_do: String| {
            kh.bo_qua.push(BoQua {
                ma: ma.clone(),
                loai,
                ly_do,
            });
        };
        if tdp.is_empty() {
            bo(
                &mut kh,
                "khong_ro_tdp",
                "Phía CSDL không ghi TDP (thửa ngoài danh sách phân loại?) — không biết ghi file nào.".into(),
            );
            continue;
        }
        if tep_cua(tdp).is_none() {
            bo(
                &mut kh,
                "tdp_chua_co_file",
                format!("TDP {tdp} chưa có file sheet trạng thái trong ánh xạ — chưa đồng bộ."),
            );
            continue;
        }
        if tdp != tdp_file {
            bo(
                &mut kh,
                "chua_cung_cap_tep",
                format!("Chưa cung cấp bản sao .xlsx của TDP {tdp} (--tep) để đối chiếu."),
            );
            continue;
        }
        let dong_ds = sheet.get(ma).map(Vec::as_slice).unwrap_or(&[]);
        if dong_ds.is_empty() {
            bo(
                &mut kh,
                "khong_thay_tren_sheet",
                format!("Không thấy thửa {ma} ở sheet nguồn của TDP {tdp}."),
            );
            continue;
        }
        if dong_ds.len() > 1 {
            let noi = dong_ds
                .iter()
                .map(|d| format!("{} dòng {}", d.sheet, d.dong))
                .collect::<Vec<_>>()
                .join(", ");
            bo(
                &mut kh,
                "trung_dong_nguon",
                format!("Thửa {ma} có {} dòng nguồn ({noi}) — không đoán dòng nào.", dong_ds.len()),
            );
            continue;
        }
        let dong = &dong_ds[0];
        for (cot_csdl, cot_sheet, danh_muc) in COT_DONG_BO {
            let Some((_, moi)) = o_csdl.iter().find(|(c, _)| *c == cot_csdl) else {
                continue;
            };
            let o = dong.o_cua(cot_sheet);
            let (cu, khoa) = (&o.gia_tri, khoa_moc(tdp, ma, cot_sheet));
            let moc_cu = moc_o.lay(&khoa).map(str::to_string);
            if o.dia_chi.is_none() {
                bo(
                    &mut kh,
                    "thieu_cot_sheet",
                    format!("Sheet {} không có cột {cot_sheet} — không biết ghi ô nào.", dong.sheet),
                );
            } else if danh_muc.is_some_and(|dm| !dm.contains(&moi.as_str())) {
                bo(
                    &mut kh,
                    "gia_tri_la",
                    format!("Giá trị phía CSDL '{moi}' ngoài danh mục cột {cot_sheet}."),
                );
            } else if o.cong_thuc {
                bo(
                    &mut kh,
                    "o_cong_thuc",
                    format!(
                        "Ô {}!{} là công thức — không ghi đè.",
                        dong.sheet,
                        o.dia_chi.as_deref().unwrap_or_default()
                    ),
                );
            } else if cu == moi {
                kh.giong_nhau += 1;
                kh.moc_de_xuat.dat(khoa, cu.clone());
            } else if moi.is_empty() && (moc_cu.is_none() || cot_csdl == "Tên chủ") {
                bo(
                    &mut kh,
                    "chua_danh_dau",
                    "Phía CSDL trống/chưa quy chủ — giữ giá trị sẵn có trên sheet, không xóa.".into(),
                );
            } else if moi.is_empty() && moc_cu.as_deref() != Some(cu.as_str()) {
                bo(
                    &mut kh,
                    "xung_dot_xoa_trang",
                    format!(
                        "Phía CSDL xóa trắng nhưng ô sheet đã sửa tay từ lần đồng bộ trước (mốc '{}', nay '{cu}') — DB thắng không áp cho lệnh xóa, giữ nguyên xử lý tay.",
                        moc_cu.as_deref().unwrap_or_default()
                    ),
                );
            } else {
                // DB thắng: giá trị đã đánh dấu ghi đè kể cả chưa mốc / đã sửa tay; vẫn đánh dấu xung đột
                let xung_dot = if !cu.is_empty() && moc_cu.is_none() {
                    Some("chua_co_moc")
                } else if moc_cu.is_some() && moc_cu.as_deref() != Some(cu.as_str()) {
                    Some("sua_tay_sau_moc")
                } else {
                    None
                };
                kh.se_ghi.push(OGhi {
                    tdp: tdp.clone(),
                    ma: ma.clone(),
                    cot: cot_sheet,
                    sheet: dong.sheet,
                    dia_chi: o.dia_chi.clone().unwrap_or_default(),
                    cot_so: o.cot_so,
                    dong: dong.dong,
                    tren_sheet: cu.clone(),
                    phia_csdl: moi.clone(),
                    moc: moc_cu,
                    xung_dot,
                });
                kh.moc_de_xuat.dat(khoa, moi.clone());
            }
        }
    }
    kh
}

// ------------------------------------------------------------------------------------------------------------ kế hoạch kéo
#[derive(Debug, Clone)]
struct OKeo {
    ma: String,
    cot_csdl: &'static str,
    cot: &'static str,
    sheet: &'static str,
    dia_chi: Option<String>,
    tren_sheet: String,
    phia_csdl: String,
    moc: Option<String>,
    loai: Option<&'static str>,
    ly_do: Option<String>,
}

#[derive(Debug, Default)]
struct KeHoachKeo {
    se_keo: Vec<OKeo>,
    xung_dot: Vec<OKeo>,
    bo_qua: Vec<OKeo>,
    giong_nhau: usize,
    moc_de_xuat: Moc,
}

/// dong_bo_tdp.ke_hoach_keo_sheet: day_du = {mã: [Trạng thái đơn, In lại]} cho mọi thửa của TDP.
fn ke_hoach_keo(
    tdp: &str,
    day_du: &BTreeMap<String, [String; 2]>,
    sheet: &BTreeMap<String, Vec<DongSheet>>,
    moc: Option<&Moc>,
) -> KeHoachKeo {
    let moc_o = moc.cloned().unwrap_or_default();
    let mut kh = KeHoachKeo {
        moc_de_xuat: moc_o.clone(),
        ..Default::default()
    };
    for (ma, dong_ds) in sheet {
        let Some(csdl_ds) = day_du.get(ma) else { continue };
        if dong_ds.len() > 1 {
            kh.bo_qua.push(OKeo {
                ma: ma.clone(),
                cot_csdl: "",
                cot: "",
                sheet: "",
                dia_chi: None,
                tren_sheet: String::new(),
                phia_csdl: String::new(),
                moc: None,
                loai: Some("trung_dong_nguon"),
                ly_do: Some(format!("Thửa {ma} có {} dòng nguồn trên sheet — không kéo.", dong_ds.len())),
            });
            continue;
        }
        let dong = &dong_ds[0];
        for (i, (cot_csdl, cot_sheet, danh_muc)) in COT_KEO.iter().enumerate() {
            let o = dong.o_cua(cot_sheet);
            let (tren, csdl) = (&o.gia_tri, chuan_chu(&csdl_ds[i]));
            let khoa = khoa_moc(tdp, ma, cot_sheet);
            let moc_cu = moc_o.lay(&khoa).map(str::to_string);
            let chung = OKeo {
                ma: ma.clone(),
                cot_csdl,
                cot: cot_sheet,
                sheet: dong.sheet,
                dia_chi: o.dia_chi.clone(),
                tren_sheet: tren.clone(),
                phia_csdl: csdl.clone(),
                moc: moc_cu.clone(),
                loai: None,
                ly_do: None,
            };
            if o.cong_thuc {
                kh.bo_qua.push(OKeo {
                    loai: Some("o_cong_thuc"),
                    ly_do: Some("Ô sheet là công thức — không kéo.".into()),
                    ..chung
                });
            } else if !danh_muc.contains(&tren.as_str()) {
                kh.bo_qua.push(OKeo {
                    loai: Some("gia_tri_la"),
                    ly_do: Some(format!("Giá trị trên sheet '{tren}' ngoài danh mục cột {cot_sheet} — không kéo.")),
                    ..chung
                });
            } else if tren == &csdl {
                kh.giong_nhau += 1;
                kh.moc_de_xuat.dat(khoa, tren.clone());
            } else if (moc_cu.is_some() && moc_cu.as_deref() != Some(tren.as_str()) && moc_cu.as_deref() == Some(csdl.as_str()))
                || (moc_cu.is_none() && csdl.is_empty())
            {
                kh.moc_de_xuat.dat(khoa, tren.clone());
                kh.se_keo.push(chung);
            } else if moc_cu.is_some() && moc_cu.as_deref() == Some(tren.as_str()) {
                // chỉ CSDL đổi — lượt đẩy lo, mốc cập nhật ở kế hoạch đẩy
            } else {
                kh.xung_dot.push(OKeo {
                    loai: Some("ca_hai_cung_sua"),
                    ly_do: Some("Cả sheet và CSDL cùng đổi khác nhau — DB thắng, giữ giá trị trên web.".into()),
                    ..chung
                });
            }
        }
    }
    kh
}

// ------------------------------------------------------------------------------------------------------------ tóm tắt / mã kế hoạch
fn o_ghi_v(x: &OGhi) -> V {
    let mut t = Tu::default();
    t.dat("tdp", x.tdp.as_str());
    t.dat("ma", x.ma.as_str());
    t.dat("cot", x.cot);
    t.dat("sheet", x.sheet);
    t.dat("dia_chi", x.dia_chi.as_str());
    t.dat("tren_sheet", x.tren_sheet.as_str());
    t.dat("phia_csdl", x.phia_csdl.as_str());
    t.dat("moc", x.moc.as_deref().map_or(V::Rong, V::from));
    if let Some(xd) = x.xung_dot {
        t.dat("xung_dot", xd);
    }
    V::Tu(t)
}

fn o_keo_v(x: &OKeo) -> V {
    let mut t = Tu::default();
    t.dat("ma", x.ma.as_str());
    if x.loai == Some("trung_dong_nguon") && x.cot_csdl.is_empty() {
        // bo_qua trùng dòng nguồn của bản Python chỉ có {ma, loai, ly_do}
        t.dat("loai", x.loai.unwrap_or_default());
        t.dat("ly_do", x.ly_do.as_deref().unwrap_or_default());
        return V::Tu(t);
    }
    t.dat("cot_csdl", x.cot_csdl);
    t.dat("cot", x.cot);
    t.dat("sheet", x.sheet);
    t.dat("dia_chi", x.dia_chi.as_deref().map_or(V::Rong, V::from));
    t.dat("tren_sheet", x.tren_sheet.as_str());
    t.dat("phia_csdl", x.phia_csdl.as_str());
    t.dat("moc", x.moc.as_deref().map_or(V::Rong, V::from));
    if let Some(loai) = x.loai {
        t.dat("loai", loai);
    }
    if let Some(ly_do) = &x.ly_do {
        t.dat("ly_do", ly_do.as_str());
    }
    V::Tu(t)
}

/// dong_bo_tdp._tom_tat (giới hạn 50 chi tiết).
fn tom_tat(t: &mut Tu, kh: &KeHoachDay) {
    t.dat("se_ghi", V::So(kh.se_ghi.len() as i64));
    t.dat("giong_nhau", V::So(kh.giong_nhau as i64));
    t.dat("bo_qua", V::So(kh.bo_qua.len() as i64));
    t.dat("xung_dot", V::So(kh.se_ghi.iter().filter(|x| x.xung_dot.is_some()).count() as i64));
    t.dat("chi_tiet_ghi", V::Ds(kh.se_ghi.iter().take(50).map(o_ghi_v).collect()));
    t.dat(
        "chi_tiet_bo_qua",
        V::Ds(
            kh.bo_qua
                .iter()
                .take(50)
                .map(|x| {
                    let mut b = Tu::default();
                    b.dat("ma", x.ma.as_str());
                    b.dat("loai", x.loai);
                    b.dat("ly_do", x.ly_do.as_str());
                    V::Tu(b)
                })
                .collect(),
        ),
    );
}

/// dong_bo_tdp._ma_ke_hoach: sha256 của json.dumps({tdp, md5, se_ghi}, ensure_ascii=False, sort_keys=True).
fn ma_ke_hoach(tdp: &str, md5_nguon: &str, kh: &KeHoachDay) -> Kq<String> {
    let chu = |s: &str| JPy::Chu(s.to_string());
    let se_ghi = JPy::Ds(
        kh.se_ghi
            .iter()
            .map(|x| {
                let mut cap: Vec<(String, JPy)> = vec![
                    ("cot".into(), chu(x.cot)),
                    ("dia_chi".into(), chu(&x.dia_chi)),
                    ("ma".into(), chu(&x.ma)),
                    ("moc".into(), x.moc.as_deref().map_or(JPy::Trong, chu)),
                    ("phia_csdl".into(), chu(&x.phia_csdl)),
                    ("sheet".into(), chu(x.sheet)),
                    ("tdp".into(), chu(&x.tdp)),
                    ("tren_sheet".into(), chu(&x.tren_sheet)),
                ];
                if let Some(xd) = x.xung_dot {
                    cap.push(("xung_dot".into(), chu(xd)));
                }
                cap.sort_by(|a, b| a.0.cmp(&b.0));
                JPy::Dict(cap)
            })
            .collect(),
    );
    let goc = JPy::Dict(vec![
        ("md5".into(), chu(md5_nguon)),
        ("se_ghi".into(), se_ghi),
        ("tdp".into(), chu(tdp)),
    ]);
    let bam = Sha256::digest(goc.dumps()?.as_bytes());
    Ok(bam.iter().map(|b| format!("{b:02x}")).collect())
}

fn md5_hex(noi_dung: &[u8]) -> String {
    Md5::digest(noi_dung).iter().map(|b| format!("{b:02x}")).collect()
}

// ------------------------------------------------------------------------------------------------------------ Drive service account
/// DriveServiceAccount của bản Python trên crate `google`: token service account + HTTPS, lỗi như `_goi`.
/// Gốc Google + đường khóa service account: production đọc biến môi trường như bản Python,
/// test truyền máy chủ giả + khóa giả thẳng (không sửa biến môi trường của tiến trình).
#[derive(Clone)]
struct CauHinhDrive {
    goc: Goc,
    duong_khoa: PathBuf,
}

impl CauHinhDrive {
    fn tu_moi_truong() -> Kq<Self> {
        Ok(CauHinhDrive {
            goc: Goc::tu_bien().map_err(|_| Loi::Nhuong("BANIN_GOOGLE_GOC_THU lạ"))?,
            duong_khoa: std::env::var("BANIN_TDP_DRIVE_KHOA").map_or_else(|_| PathBuf::from(KHOA_MAC_DINH), PathBuf::from),
        })
    }
}

struct DriveTdp {
    http: Https,
    token: TokenDichVu,
}

impl DriveTdp {
    fn moi(cau_hinh: &CauHinhDrive) -> Kq<Self> {
        let http = Https::moi(CauHinhHttps {
            goc: cau_hinh.goc.clone(),
            ..CauHinhHttps::default()
        })
        .map_err(|_| Loi::Nhuong("không dựng được HTTPS"))?;
        let token = TokenDichVu::doc(&cau_hinh.duong_khoa, PHAM_VI_DRIVE, http.clone()).map_err(|e| match e {
            google::Loi::Io(_) => loi_db(503, "Máy chủ chưa có khóa service account Drive — chưa đẩy được.".into()),
            _ => Loi::Nhuong("khóa service account Drive sai dạng"),
        })?;
        Ok(DriveTdp { http, token })
    }

    /// `_goi`: gộp header của chỗ gọi (cap_nhat gửi Content-Type) với Authorization thành MỘT bộ header —
    /// truyền hai lần là lỗi #1290 (httpx TypeError, đẩy sheet luôn 500).
    async fn goi(&self, y: YeuCau) -> Kq<google::PhanHoi> {
        let token = self.token.token(None).await.map_err(|e| match e {
            google::Loi::Token(_) => loi_db(
                502,
                "Google từ chối khóa service account Drive — kiểm tra khóa trên máy chủ.".into(),
            ),
            _ => Loi::Nhuong("không lấy được token service account Drive"),
        })?;
        let y = y.header("Authorization", format!("Bearer {token}"));
        let p = self.http.gui(y).await.map_err(|_| Loi::Nhuong("gọi Drive lỗi mạng"))?;
        if p.ma == 401 || p.ma == 403 {
            return Err(loi_db(
                403,
                "Service account không có quyền với file sheet này — chia sẻ file quyền Editor cho service account rồi thử lại.".into(),
            ));
        }
        if p.ma >= 400 {
            return Err(loi_db(502, format!("Drive trả lỗi {} — chưa ghi gì, thử lại sau.", p.ma)));
        }
        Ok(p)
    }

    async fn thong_tin(&self, drive_id: &str) -> Kq<serde_json::Value> {
        let url = format!("{}/drive/v3/files/{drive_id}", self.http.goc().www);
        let y = YeuCau::get(url).query([("fields", "id,name,modifiedTime,md5Checksum,capabilities(canEdit)")]);
        self.goi(y).await?.json().map_err(|_| Loi::Nhuong("Drive trả JSON lạ"))
    }

    async fn tai(&self, drive_id: &str) -> Kq<Vec<u8>> {
        let url = format!("{}/drive/v3/files/{drive_id}", self.http.goc().www);
        let y = YeuCau::get(url).query([("alt", "media")]);
        Ok(self.goi(y).await?.than)
    }

    async fn cap_nhat(&self, drive_id: &str, noi_dung: Vec<u8>) -> Kq<serde_json::Value> {
        let url = format!("{}/upload/drive/v3/files/{drive_id}", self.http.goc().upload);
        let y = YeuCau::moi(Method::PATCH, url)
            .query([("uploadType", "media"), ("fields", "id,modifiedTime,md5Checksum")])
            .than(MIME_XLSX, noi_dung);
        self.goi(y).await?.json().map_err(|_| Loi::Nhuong("Drive trả JSON lạ"))
    }
}

/// Khóa theo TDP trong tiến trình cửa (dong_bo_tdp._khoa_tdp).
fn khoa_tdp(tdp: &str) -> Arc<tokio::sync::Mutex<()>> {
    static BANG: OnceLock<Mutex<HashMap<String, Arc<tokio::sync::Mutex<()>>>>> = OnceLock::new();
    let bang = BANG.get_or_init(|| Mutex::new(HashMap::new()));
    let mut bang = bang.lock().unwrap_or_else(PoisonError::into_inner);
    Arc::clone(bang.entry(tdp.to_string()).or_insert_with(|| Arc::new(tokio::sync::Mutex::new(()))))
}

fn thu_muc_mac_dinh() -> PathBuf {
    std::env::var("BANIN_DONG_BO_TDP_THU_MUC").map_or_else(|_| PathBuf::from(THU_MUC_MAC_DINH), PathBuf::from)
}

/// dong_bo_tdp._ke_hoach_drive: (ten_file, thông tin Drive, nội dung, md5, kế hoạch).
async fn ke_hoach_drive(
    tdp: &str,
    phia: &PhiaCsdl,
    thu_muc: &Path,
    cau_hinh: &CauHinhDrive,
) -> Kq<(&'static str, serde_json::Value, Vec<u8>, String, KeHoachDay)> {
    let Some((drive_id, ten_file)) = tep_cua(tdp) else {
        return Err(loi_db(422, format!("TDP {tdp} chưa có file sheet trên Drive — chưa đẩy được.")));
    };
    let drive = DriveTdp::moi(cau_hinh)?;
    let tt = drive.thong_tin(drive_id).await?;
    let can_edit = tt
        .get("capabilities")
        .and_then(|c| c.get("canEdit"))
        .and_then(serde_json::Value::as_bool);
    if can_edit != Some(true) {
        return Err(loi_db(
            403,
            format!("Service account chưa có quyền sửa file {ten_file} — chia sẻ quyền Editor rồi thử lại."),
        ));
    }
    let noi_dung = drive.tai(drive_id).await?;
    let md5 = md5_hex(&noi_dung);
    if let Some(md5_drive) = tt.get("md5Checksum").and_then(serde_json::Value::as_str)
        && md5_drive != md5
    {
        return Err(loi_db(502, "File tải về không khớp md5 Drive báo — dừng, thử lại.".into()));
    }
    let sheet = doc_sheet_tdp(&noi_dung)?;
    let kh = lap_ke_hoach(phia, tdp, &sheet, doc_moc(tdp, thu_muc)?.as_ref());
    Ok((ten_file, tt, noi_dung, md5, kh))
}

fn chu_json_drive(tt: &serde_json::Value, khoa: &str) -> V {
    tt.get(khoa).and_then(serde_json::Value::as_str).map_or(V::Rong, V::from)
}

/// dong_bo_tdp.thu_day_drive.
async fn thu_day_drive(tdp: &str, phia: &PhiaCsdl, thu_muc: &Path, cau_hinh: &CauHinhDrive) -> Kq<Tu> {
    let khoa = khoa_tdp(tdp);
    let Ok(_giu) = khoa.try_lock() else {
        return Err(loi_db(409, format!("Đang có lượt đẩy sheet {tdp} chạy — đợi xong rồi thử lại.")));
    };
    let (ten_file, tt, _nd, md5, kh) = ke_hoach_drive(tdp, phia, thu_muc, cau_hinh).await?;
    let mut t = Tu::default();
    t.dat("tdp", tdp);
    t.dat("ten_file", ten_file);
    t.dat("modified_time", chu_json_drive(&tt, "modifiedTime"));
    t.dat("md5", md5.as_str());
    t.dat("ma_ke_hoach", ma_ke_hoach(tdp, &md5, &kh)?);
    tom_tat(&mut t, &kh);
    Ok(t)
}

/// dong_bo_tdp.ghi_that trên bản tạm tại máy: kiểm ô còn đúng kế hoạch → sao lưu → ghi ô sheet nguồn
/// (crate xlsx sửa thẳng XML, autoFilter/filter views giữ nguyên) → đọc lại đối chiếu.
/// Trả (nội dung mới, đường sao lưu).
fn ghi_that(tam: &Path, noi_dung: &[u8], se_ghi: &[OGhi], thu_muc_sao_luu: &Path, dau_thoi_gian: &str) -> Kq<(Vec<u8>, PathBuf)> {
    let hien_tai = doc_sheet_tdp(noi_dung)?;
    for x in se_ghi {
        let dong_ds = hien_tai.get(&x.ma).map(Vec::as_slice).unwrap_or(&[]);
        let dung = dong_ds.len() == 1
            && dong_ds[0].sheet == x.sheet
            && dong_ds[0].o_cua(x.cot).dia_chi.as_deref() == Some(x.dia_chi.as_str())
            && dong_ds[0].o_cua(x.cot).gia_tri == x.tren_sheet
            && !dong_ds[0].o_cua(x.cot).cong_thuc;
        if !dung {
            return Err(Loi::Nhuong("ô sheet đã đổi từ lúc lập kế hoạch"));
        }
    }
    std::fs::create_dir_all(thu_muc_sao_luu).map_err(|_| Loi::Nhuong("không tạo được thư mục sao lưu sheet TDP"))?;
    let than_ten = tam.file_stem().and_then(|s| s.to_str()).unwrap_or("sheet-tdp");
    let sao_luu = thu_muc_sao_luu.join(format!("{than_ten}-truoc-d2-{dau_thoi_gian}.xlsx"));
    std::fs::write(&sao_luu, noi_dung).map_err(|_| Loi::Nhuong("không ghi được sao lưu sheet TDP"))?;

    let mut so = So::mo(noi_dung.to_vec()).map_err(|_| Loi::Nhuong("file sheet TDP không đọc được như .xlsx"))?;
    for x in se_ghi {
        let Some(i) = so.vi_tri(x.sheet) else {
            return Err(Loi::Nhuong("sheet nguồn biến mất khi ghi"));
        };
        let (sh, kieu) = so.sua(i).map_err(|_| Loi::Nhuong("sheet nguồn không sửa được"))?;
        // wb[sheet][dia_chi] = phia_csdl or None của openpyxl: chuỗi bắt đầu '=' thành công thức như bản Python
        let v = if x.phia_csdl.is_empty() {
            GiaTri::Rong
        } else {
            GiaTri::tu_chu(&x.phia_csdl).map_err(|_| Loi::Nhuong("giá trị ghi sheet có ký tự Excel không nhận"))?
        };
        sh.dat(kieu, x.dong, x.cot_so, v)
            .map_err(|_| Loi::Nhuong("ô sheet không ghi được (bị gộp?)"))?;
    }
    let moi = so.xong().map_err(|_| Loi::Nhuong("không dựng lại được file sheet TDP sau ghi"))?;
    std::fs::write(tam, &moi).map_err(|_| Loi::Nhuong("không ghi được bản tạm sheet TDP"))?;

    let sau = doc_sheet_tdp(&moi)?;
    let lech = se_ghi
        .iter()
        .filter(|x| sau.get(&x.ma).and_then(|ds| ds.first()).map(|d| d.o_cua(x.cot).gia_tri.as_str()) != Some(x.phia_csdl.as_str()))
        .count();
    if lech > 0 {
        let _ = std::fs::write(tam, noi_dung);
        return Err(Loi::Nhuong("đối chiếu sau ghi sheet TDP lệch"));
    }
    Ok((moi, sao_luu))
}

struct KetQuaGhi {
    than: Tu,
    da_ghi: usize,
    md5_truoc: String,
    md5_sau: String,
    sao_luu: Option<String>,
}

/// dong_bo_tdp.ghi_day_drive.
async fn ghi_day_drive(tdp: &str, phia: &PhiaCsdl, ma_kh: &str, thu_muc: &Path, cau_hinh: &CauHinhDrive) -> Kq<KetQuaGhi> {
    let khoa = khoa_tdp(tdp);
    let Ok(_giu) = khoa.try_lock() else {
        return Err(loi_db(409, format!("Đang có lượt đẩy sheet {tdp} chạy — đợi xong rồi thử lại.")));
    };
    let (ten_file, _tt, noi_dung, md5, kh) = ke_hoach_drive(tdp, phia, thu_muc, cau_hinh).await?;
    if ma_ke_hoach(tdp, &md5, &kh)? != ma_kh {
        return Err(loi_db(
            409,
            "Sheet hoặc dữ liệu đã đổi từ lúc xem diff — bấm Đẩy lên Drive để xem diff mới rồi xác nhận lại.".into(),
        ));
    }
    if kh.se_ghi.is_empty() {
        let mut t = Tu::default();
        t.dat("tdp", tdp);
        t.dat("da_ghi", V::So(0));
        t.dat("md5_truoc", md5.as_str());
        t.dat("md5_sau", md5.as_str());
        tom_tat(&mut t, &kh);
        t.dat("cau", format!("Sheet {ten_file} đã khớp CSDL — không có ô nào cần ghi."));
        return Ok(KetQuaGhi {
            than: t,
            da_ghi: 0,
            md5_truoc: md5.clone(),
            md5_sau: md5,
            sao_luu: None,
        });
    }
    std::fs::create_dir_all(thu_muc).map_err(|_| Loi::Nhuong("không tạo được thư mục đồng bộ TDP"))?;
    let tam = thu_muc.join(format!("{}-tam.xlsx", slug(tdp)));
    std::fs::write(&tam, &noi_dung).map_err(|_| Loi::Nhuong("không ghi được bản tạm sheet TDP"))?;
    let dau = chrono::Local::now().format("%Y%m%d-%H%M%S").to_string();
    let (moi, sao_luu) = ghi_that(&tam, &noi_dung, &kh.se_ghi, &thu_muc.join("sao-luu"), &dau)?;
    let drive = DriveTdp::moi(cau_hinh)?;
    let (drive_id, _) = tep_cua(tdp).unwrap_or_default();
    let sau = drive.cap_nhat(drive_id, moi).await?;
    let tai_lai = drive.tai(drive_id).await?;
    let md5_sau = md5_hex(&tai_lai);
    let kiem = doc_sheet_tdp(&tai_lai)?;
    let lech = kh
        .se_ghi
        .iter()
        .filter(|x| kiem.get(&x.ma).and_then(|ds| ds.first()).map(|d| d.o_cua(x.cot).gia_tri.as_str()) != Some(x.phia_csdl.as_str()))
        .count();
    if lech > 0 {
        return Err(loi_db(
            502,
            format!("Đã upload nhưng tải lại kiểm chứng lệch {lech} ô — chưa lưu mốc, kiểm tra file trên Drive ngay."),
        ));
    }
    let lookup = kiem_chi_tiet_lookup(&tai_lai)?;
    luu_moc(tdp, &kh.moc_de_xuat, thu_muc)?;
    let md5_sau = sau
        .get("md5Checksum")
        .and_then(serde_json::Value::as_str)
        .map_or(md5_sau, str::to_string);
    let mut t = Tu::default();
    t.dat("tdp", tdp);
    t.dat("da_ghi", V::So(kh.se_ghi.len() as i64));
    t.dat("sao_luu", sao_luu.to_string_lossy().into_owned());
    t.dat("md5_truoc", md5.as_str());
    t.dat("md5_sau", md5_sau.as_str());
    t.dat("modified_time_sau", chu_json_drive(&sau, "modifiedTime"));
    t.dat("o_lookup_chi_tiet", lookup.map_or(V::Rong, |n| V::So(n as i64)));
    tom_tat(&mut t, &kh);
    t.dat(
        "cau",
        format!("Đã đẩy {} ô lên sheet {ten_file} và kiểm chứng đạt.", kh.se_ghi.len()),
    );
    Ok(KetQuaGhi {
        than: t,
        da_ghi: kh.se_ghi.len(),
        md5_truoc: md5,
        md5_sau,
        sao_luu: Some(sao_luu.to_string_lossy().into_owned()),
    })
}

struct KetQuaKeo {
    kh: KeHoachKeo,
}

/// dong_bo_tdp.keo_tu_drive (không khóa theo TDP như bản Python).
async fn keo_tu_drive(tdp: &str, day_du: &BTreeMap<String, [String; 2]>, thu_muc: &Path, cau_hinh: &CauHinhDrive) -> Kq<KetQuaKeo> {
    let Some((drive_id, _ten_file)) = tep_cua(tdp) else {
        return Err(loi_db(422, format!("TDP {tdp} chưa có file sheet trên Drive — chưa đồng bộ được.")));
    };
    let drive = DriveTdp::moi(cau_hinh)?;
    let tt = drive.thong_tin(drive_id).await?;
    let noi_dung = drive.tai(drive_id).await?;
    let md5 = md5_hex(&noi_dung);
    if let Some(md5_drive) = tt.get("md5Checksum").and_then(serde_json::Value::as_str)
        && md5_drive != md5
    {
        return Err(loi_db(502, "File tải về không khớp md5 Drive báo — dừng, thử lại.".into()));
    }
    let sheet = doc_sheet_tdp(&noi_dung)?;
    Ok(KetQuaKeo {
        kh: ke_hoach_keo(tdp, day_du, &sheet, doc_moc(tdp, thu_muc)?.as_ref()),
    })
}

// ------------------------------------------------------------------------------------------------------------ phía CSDL
/// Router phia_csdl(): quy_chu_sua của địa bàn, đúng TDP, các cột đồng bộ có mặt và không null.
async fn phia_csdl(kn: &mut PgConnection, db: i64, tdp: &str) -> Kq<PhiaCsdl> {
    let mut out = PhiaCsdl::new();
    for r in sqlx::query("SELECT ma_to_thua, gia_tri::text AS gt FROM quy_chu_sua WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_all(&mut *kn)
        .await?
    {
        use sqlx::Row;
        let ma: String = r.try_get("ma_to_thua")?;
        let g = crate::tuyen::ban_do::json::doc(r.try_get::<String, _>("gt")?.as_bytes())?;
        if !matches!(g, J::Tu(_)) && !matches!(g, J::Rong) {
            return Err(Loi::Nhuong("quy_chu_sua.gia_tri không phải dict"));
        }
        if py::cat(&str_j(g.lay("TDP"))?) != tdp {
            continue;
        }
        let mut o = Vec::new();
        for (cot, _, _) in COT_DONG_BO {
            if let Some(v) = g.lay(cot)
                && !matches!(v, J::Rong)
            {
                o.push((cot, py::cat(&str_j(Some(v))?).to_string()));
            }
        }
        if !o.is_empty() {
            out.insert((tdp.to_string(), ma), o);
        }
    }
    Ok(out)
}

/// ban_do.ap_dung_keo_sheet: áp ô kéo về CSDL trong giao dịch đang mở.
async fn ap_dung_keo(kn: &mut PgConnection, ai: &Ai, db: i64, tdp: &str, se_keo: &[OKeo]) -> Kq<(Vec<String>, Vec<(String, String)>)> {
    let dl = bdg::du_lieu_ghi(&mut *kn, db, "").await?;
    let mut theo_ma: BTreeMap<&str, Vec<&OKeo>> = BTreeMap::new();
    for x in se_keo {
        theo_ma.entry(x.ma.as_str()).or_default().push(x);
    }
    let (mut da_keo, mut bo_qua) = (Vec::new(), Vec::new());
    for (ma, cac) in theo_ma {
        qc::khoa_thua_kn(&mut *kn, db, ma).await?;
        let rec = dl.gd1.lay(ma).filter(|v| !matches!(v, J::Rong));
        let dung_tdp = rec.is_some_and(|r| bdg::chuan_so_chu(&str_j(r.lay("TDP")).unwrap_or_default()).is_ok_and(|t| t == tdp));
        let Some(rec) = rec.filter(|_| dung_tdp) else {
            bo_qua.push((
                ma.to_string(),
                format!("Thửa không thuộc TDP {tdp} trong danh sách phân loại — không kéo về."),
            ));
            continue;
        };
        let mut truoc: Vec<(String, J)> = Vec::new();
        let mut sau: Vec<(String, J)> = Vec::new();
        for x in &cac {
            let hien = bdg::chuan_so_chu(&str_j(rec.lay(x.cot_csdl))?)?;
            if hien != x.tren_sheet {
                truoc.push((x.cot_csdl.to_string(), J::Chu(hien.into())));
                sau.push((x.cot_csdl.to_string(), J::Chu(x.tren_sheet.as_str().into())));
            }
        }
        if sau.is_empty() {
            continue;
        }
        let noi = [
            ("TDP", J::Chu(tdp.into())),
            ("Phiên", J::Chu(dl.phien_cua(tdp).into())),
            ("Sheet", rec.lay("Sheet nguồn").cloned().unwrap_or_else(|| J::Chu("".into()))),
        ];
        qc::ghi_quy_chu_sua_kn(&mut *kn, ai.nguoi_id, ai.thiet_bi_id, db, ma, noi, &truoc, &sau).await?;
        da_keo.push(ma.to_string());
    }
    Ok((da_keo, bo_qua))
}

// ------------------------------------------------------------------------------------------------------------ tuyến
/// GET /api/v1/dia-ban/{id}/ban-do/sheet-drive?tdp= — #1675: xem → /view, sửa/admin → /edit; chưa ánh xạ → ten_file/url null.
pub async fn sheet_drive(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut t = Than::rong();
    let tdp = form_urlencoded::parse(g.dau.uri.query().unwrap_or_default().as_bytes())
        .filter(|(k, _)| k == "tdp")
        .last()
        .map_or_else(String::new, |(_, v)| v.into_owned());
    if tdp.chars().count() > CHU_TDP.nhieu {
        t.sai("tdp");
    }
    t.xong()?;
    g.dia_ban(db, false).await?;
    let sua_duoc = g.kiem_quyen(db, true).await.is_ok();
    let tdp = py::cat(&tdp).to_string();
    let mut ra = Tu::default();
    ra.dat("tdp", tdp.as_str());
    match tep_cua(&tdp) {
        Some((drive_id, ten_file)) => {
            ra.dat("ten_file", ten_file);
            ra.dat("url", format!("https://docs.google.com/spreadsheets/d/{drive_id}/{}", if sua_duoc { "edit" } else { "view" }));
        }
        None => {
            ra.dat("ten_file", V::Rong);
            ra.dat("url", V::Rong);
        }
    }
    ra.dat("quyen", if sua_duoc { "sua" } else { "xem" });
    ra.dat("sua_duoc", V::Dung(sua_duoc));
    Ok(TraLoi {
        status: StatusCode::OK,
        than: crate::tuyen::ban_do::json::in_ra(&V::Tu(ra))?,
        phat_lai: false,
        huy: false,
        sau: None,
    })
}

struct Lam {
    be: sqlx::postgres::PgPool,
    ai: Ai,
    db: i64,
    tdp: String,
    che_do: String,
    ma_ke_hoach: String,
}

/// POST /api/v1/dia-ban/{id}/ban-do/dong-bo-sheet — {tdp, che_do: thu|ghi|tu_dong, ma_ke_hoach?}, quyền sửa.
pub async fn dong_bo_sheet(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut t = g.than()?;
    let tdp = t.chu("tdp", &CHU_TDP);
    let tdp = t.bat_buoc("tdp", tdp);
    let che_do = t.chu("che_do", &CHU_CHE_DO);
    let che_do = t.bat_buoc("che_do", che_do);
    let ma_kh = t.chu("ma_ke_hoach", &CHU_MA_KE_HOACH);
    let ma_kh = t.mac_dinh("ma_ke_hoach", ma_kh, String::new());
    t.xong()?;
    g.dia_ban(db, false).await?;
    g.kiem_quyen(db, true).await?;
    if !matches!(che_do.as_str(), "thu" | "ghi" | "tu_dong") {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "che_do phải là \"thu\", \"ghi\" hoặc \"tu_dong\".",
            None,
        ));
    }
    let lam = Lam {
        be: g.app.be.clone(),
        ai: Ai {
            nguoi_id: g.ai.nguoi_id,
            email: g.ai.email.clone(),
            ho_ten: g.ai.ho_ten.clone(),
            vai: g.ai.vai.clone(),
            nguoi_phien_ban: g.ai.nguoi_phien_ban,
            thiet_bi_id: g.ai.thiet_bi_id,
        },
        db,
        tdp: py::cat(&tdp).to_string(),
        che_do,
        ma_ke_hoach: ma_kh,
    };
    let ma = ma_yeu_cau::hien_tai();
    Ok(TraLoi {
        status: StatusCode::OK,
        than: Vec::new(),
        phat_lai: false,
        huy: false,
        sau: Some(Box::pin(async move {
            // tác vụ riêng: khách ngắt giữa chừng thì lượt đồng bộ vẫn làm xong (đã có thể upload sheet) và ghi nhật ký
            match tokio::spawn(ma_yeu_cau::trong(ma, lam_dong_bo(lam))).await {
                Ok(kq) => kq,
                Err(_) => Err(Loi::Nhuong("tác vụ đồng bộ sheet TDP dừng ngang")),
            }
        })),
    })
}

/// Phần sau commit: một giao dịch cho đọc CSDL + áp kéo + nhật ký, gọi Drive ở giữa như bản Python giữ phiên.
async fn lam_dong_bo(lam: Lam) -> Kq<(StatusCode, Vec<u8>)> {
    let thu_muc = thu_muc_mac_dinh();
    let cau_hinh = CauHinhDrive::tu_moi_truong()?;
    let mut gd = lam.be.begin().await?;
    dat_ngu_canh(&mut gd, &lam.ai, "tay").await?;
    let kq = lam_trong_giao_dich(&lam, &mut gd, &thu_muc, &cau_hinh).await;
    match kq {
        Ok(than) => {
            gd.commit().await?;
            Ok((StatusCode::OK, than))
        }
        Err(e) => {
            let _ = gd.rollback().await;
            Err(e)
        }
    }
}

async fn lam_trong_giao_dich(lam: &Lam, kn: &mut PgConnection, thu_muc: &Path, cau_hinh: &CauHinhDrive) -> Kq<Vec<u8>> {
    let (tdp, db) = (lam.tdp.as_str(), lam.db);
    let (mut than, da_ghi, da_keo_len, md5_truoc, md5_sau, sao_luu);
    match lam.che_do.as_str() {
        "thu" => {
            let phia = phia_csdl(&mut *kn, db, tdp).await?;
            than = thu_day_drive(tdp, &phia, thu_muc, cau_hinh).await?;
            return tra_v::in_ra(&V::Tu(than)).map(String::into_bytes);
        }
        "ghi" => {
            let phia = phia_csdl(&mut *kn, db, tdp).await?;
            let kq = ghi_day_drive(tdp, &phia, &lam.ma_ke_hoach, thu_muc, cau_hinh).await?;
            (than, da_ghi, md5_truoc, md5_sau, sao_luu) = (kq.than, kq.da_ghi, kq.md5_truoc, kq.md5_sau, kq.sao_luu);
            da_keo_len = 0;
        }
        _ => {
            // tu_dong: kéo trước, đẩy sau (DB thắng khi cả hai cùng sửa)
            let dl = bdg::du_lieu_ghi(&mut *kn, db, "").await?;
            let mut day_du: BTreeMap<String, [String; 2]> = BTreeMap::new();
            for (ma, rec) in dl.gd1.cac() {
                if py::cat(&str_j(rec.lay("TDP"))?) == tdp {
                    day_du.insert(ma.to_string(), [str_j(rec.lay("Trạng thái đơn"))?, str_j(rec.lay("In lại"))?]);
                }
            }
            let keo = keo_tu_drive(tdp, &day_du, thu_muc, cau_hinh).await?;
            let (da_keo, bo_qua_ap) = ap_dung_keo(&mut *kn, &lam.ai, db, tdp, &keo.kh.se_keo).await?;
            let phia = phia_csdl(&mut *kn, db, tdp).await?;
            let thu = thu_day_drive(tdp, &phia, thu_muc, cau_hinh).await?;
            let ma_kh = thu
                .0
                .iter()
                .find(|(k, _)| k.as_ref() == "ma_ke_hoach")
                .and_then(|(_, v)| match v {
                    V::Chu(s) => Some(s.clone()),
                    _ => None,
                })
                .unwrap_or_default();
            let kq = ghi_day_drive(tdp, &phia, &ma_kh, thu_muc, cau_hinh).await?;
            if kq.da_ghi == 0 {
                luu_moc(tdp, &keo.kh.moc_de_xuat, thu_muc)?;
            }
            let cau = format!(
                "Kéo {} thửa từ sheet về, đẩy {} ô lên sheet{}.",
                da_keo.len(),
                kq.da_ghi,
                if keo.kh.xung_dot.is_empty() {
                    String::new()
                } else {
                    format!(", {} ô xung đột giữ giá trị trên web", keo.kh.xung_dot.len())
                }
            );
            than = kq.than;
            tra_v::dat(&mut than, "cau", V::Chu(cau));
            tra_v::dat(&mut than, "da_keo", V::Ds(da_keo.iter().map(|m| V::from(m.as_str())).collect()));
            let mut keo_bo_qua: Vec<V> = bo_qua_ap
                .iter()
                .map(|(ma, ly_do)| {
                    let mut b = Tu::default();
                    b.dat("ma", ma.as_str());
                    b.dat("ly_do", ly_do.as_str());
                    V::Tu(b)
                })
                .collect();
            keo_bo_qua.extend(keo.kh.bo_qua.iter().map(o_keo_v));
            tra_v::dat(&mut than, "keo_bo_qua", V::Ds(keo_bo_qua));
            tra_v::dat(&mut than, "xung_dot_keo", V::Ds(keo.kh.xung_dot.iter().map(o_keo_v).collect()));
            da_ghi = kq.da_ghi;
            da_keo_len = da_keo.len();
            md5_truoc = kq.md5_truoc;
            md5_sau = kq.md5_sau;
            sao_luu = kq.sao_luu;
            // nhật ký kèm da_keo như bản Python
            if da_ghi > 0 || da_keo_len > 0 {
                ghi_nhat_ky(&mut *kn, lam, &md5_truoc, &md5_sau, da_ghi, &da_keo, sao_luu.as_deref()).await?;
            }
            return tra_v::in_ra(&V::Tu(than)).map(String::into_bytes);
        }
    }
    if da_ghi > 0 || da_keo_len > 0 {
        ghi_nhat_ky(&mut *kn, lam, &md5_truoc, &md5_sau, da_ghi, &[], sao_luu.as_deref()).await?;
    }
    tra_v::in_ra(&V::Tu(than)).map(String::into_bytes)
}

/// nhat_ky.ghi(phien, ai, 'sua', 'sheet_tdp_drive', tdp, dia_ban_id, truoc={'md5'}, sau={...}) của router.
async fn ghi_nhat_ky(
    kn: &mut PgConnection,
    lam: &Lam,
    md5_truoc: &str,
    md5_sau: &str,
    da_ghi: usize,
    da_keo: &[String],
    sao_luu: Option<&str>,
) -> Kq<()> {
    let truoc = serde_json::json!({"md5": md5_truoc});
    let sau = serde_json::json!({
        "md5": md5_sau,
        "so_o": da_ghi,
        "da_keo": da_keo,
        "sao_luu": sao_luu,
    });
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES ($1, $2, $3, 'sua', 'sheet_tdp_drive', $4, $5, $6)",
    )
    .bind(lam.ai.nguoi_id)
    .bind(lam.ai.thiet_bi_id)
    .bind(lam.db)
    .bind(&lam.tdp)
    .bind(sqlx::types::Json(truoc))
    .bind(sqlx::types::Json(sau))
    .execute(&mut *kn)
    .await?;
    Ok(())
}

#[cfg(test)]
mod test {
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;

    const HEADER: [&str; 16] = [
        "STT",
        "Tờ thửa",
        "Trạng thái",
        "Xã 2 cấp",
        "Xã 3 cấp",
        "Số tờ bản đồ",
        "Số thứ tự thửa đất",
        "Số tờ bản đồ",
        "Số thứ tự thửa đất",
        "Thông tin chủ",
        "Địa chỉ",
        "Diện tích",
        "Mã loại đất",
        "Mã GCN",
        "Ghi chú",
        "In lại",
    ];

    /// File sheet TDP giả như tests/test_day_drive_tdp.py::_xlsx (Đất NN + Chi tiết lookup + autoFilter).
    fn xlsx_gia(trang_thai: &str, in_lai: &str, chu: &str) -> Vec<u8> {
        let mut so = So::moi("Đất NN").unwrap();
        let ct = so.them_sheet("Chi tiết", None).unwrap();
        for i in [0, ct] {
            let (sh, kieu) = so.sua(i).unwrap();
            for (c, ten) in HEADER.iter().enumerate() {
                sh.dat(kieu, 2, c as u32 + 1, GiaTri::Chu(ten.to_string())).unwrap();
            }
        }
        let (sh, kieu) = so.sua(0).unwrap();
        sh.dat(kieu, 3, 2, GiaTri::Chu("251_10".into())).unwrap();
        if !trang_thai.is_empty() {
            sh.dat(kieu, 3, 3, GiaTri::Chu(trang_thai.into())).unwrap();
        }
        sh.dat(kieu, 3, 6, GiaTri::Nguyen(251)).unwrap();
        sh.dat(kieu, 3, 7, GiaTri::Nguyen(10)).unwrap();
        if !chu.is_empty() {
            sh.dat(kieu, 3, 10, GiaTri::Chu(chu.into())).unwrap();
        }
        if !in_lai.is_empty() {
            sh.dat(kieu, 3, 16, GiaTri::Chu(in_lai.into())).unwrap();
        }
        sh.loc("A2:P3");
        let (sh, kieu) = so.sua(ct).unwrap();
        sh.dat(kieu, 3, 2, GiaTri::Chu("251_10".into())).unwrap();
        sh.dat(kieu, 3, 3, GiaTri::CongThuc("=XLOOKUP(B3,'Đất NN'!B:B,'Đất NN'!C:C)".into()))
            .unwrap();
        sh.dat(kieu, 3, 16, GiaTri::CongThuc("=XLOOKUP(B3,'Đất NN'!B:B,'Đất NN'!P:P)".into()))
            .unwrap();
        so.xong().unwrap()
    }

    fn phia_gia(cac: &[(&'static str, &str)]) -> PhiaCsdl {
        BTreeMap::from([(
            ("Ngân Xuân".to_string(), "251_10".to_string()),
            cac.iter().map(|(c, v)| (*c, v.to_string())).collect(),
        )])
    }

    fn thu_muc_gia(ten: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("banin-dong-bo-sheet-{ten}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    #[derive(Clone, Default)]
    struct YeuCauGhi {
        phuong_thuc: String,
        duong: String,
        header: Vec<(String, String)>,
        than: Vec<u8>,
    }

    /// Khóa theo TDP là static toàn tiến trình: test Drive cùng TDP phải nối tiếp,
    /// không thì lượt thu của test này đụng khóa lượt ghi của test kia (409).
    static KHOA_TEST: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());

    struct DriveGia {
        noi_dung: Arc<Mutex<Vec<u8>>>,
        can_edit: Arc<Mutex<bool>>,
        da_upload: Arc<Mutex<usize>>,
        yeu_cau: Arc<Mutex<Vec<YeuCauGhi>>>,
        cau_hinh: CauHinhDrive,
        thu_muc: PathBuf,
    }

    /// Máy chủ Google giả trên 127.0.0.1 (token + Drive v3 + upload media) và khóa service account giả
    /// dựng lúc chạy test — không Drive thật, không khóa thật, không dữ liệu thật.
    fn drive_gia(ten: &str, noi_dung: Vec<u8>) -> DriveGia {
        use base64::Engine;
        let thu_muc = thu_muc_gia(ten);
        // khóa RSA giả
        let khoa = graviola::signing::rsa::SigningKey::generate(graviola::signing::rsa::KeySize::Rsa2048).unwrap();
        let mut dem = vec![0u8; 8192];
        let der = khoa.to_pkcs8_der(&mut dem).unwrap().to_vec();
        let b64 = base64::engine::general_purpose::STANDARD.encode(&der);
        let mut pem = String::from("-----BEGIN PRIVATE KEY-----\n");
        for khuc in b64.as_bytes().chunks(64) {
            pem.push_str(std::str::from_utf8(khuc).unwrap());
            pem.push('\n');
        }
        pem.push_str("-----END PRIVATE KEY-----\n");
        let tep_khoa = thu_muc.join("khoa-gia.json");
        std::fs::write(
            &tep_khoa,
            serde_json::json!({"client_email": "sa@du-an-gia.iam.gserviceaccount.com", "private_key": pem}).to_string(),
        )
        .unwrap();

        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let cong = listener.local_addr().unwrap().port();
        let goc = format!("http://127.0.0.1:{cong}");
        let gia = DriveGia {
            noi_dung: Arc::new(Mutex::new(noi_dung)),
            can_edit: Arc::new(Mutex::new(true)),
            da_upload: Arc::new(Mutex::new(0)),
            yeu_cau: Arc::new(Mutex::new(Vec::new())),
            cau_hinh: CauHinhDrive {
                goc: Goc::mot_cho(&goc),
                duong_khoa: tep_khoa,
            },
            thu_muc,
        };
        let (nd, ce, up, yc) = (
            Arc::clone(&gia.noi_dung),
            Arc::clone(&gia.can_edit),
            Arc::clone(&gia.da_upload),
            Arc::clone(&gia.yeu_cau),
        );
        std::thread::spawn(move || {
            for luong in listener.incoming() {
                let Ok(mut luong) = luong else { continue };
                let (nd, ce, up, yc) = (Arc::clone(&nd), Arc::clone(&ce), Arc::clone(&up), Arc::clone(&yc));
                std::thread::spawn(move || {
                    let mut dem = Vec::new();
                    let mut khuc = [0u8; 8192];
                    let dau_than = loop {
                        match luong.read(&mut khuc) {
                            Ok(0) | Err(_) => return,
                            Ok(n) => dem.extend_from_slice(&khuc[..n]),
                        }
                        if let Some(i) = dem.windows(4).position(|w| w == b"\r\n\r\n") {
                            break i + 4;
                        }
                    };
                    let dau = String::from_utf8_lossy(&dem[..dau_than]).into_owned();
                    let mut dong = dau.lines();
                    let dong_dau = dong.next().unwrap_or_default().to_string();
                    let mut phan = dong_dau.split_whitespace();
                    let phuong_thuc = phan.next().unwrap_or_default().to_string();
                    let duong = phan.next().unwrap_or_default().to_string();
                    let header: Vec<(String, String)> = dong
                        .filter_map(|d| d.split_once(':'))
                        .map(|(k, v)| (k.trim().to_ascii_lowercase(), v.trim().to_string()))
                        .collect();
                    let dai: usize = header
                        .iter()
                        .find(|(k, _)| k == "content-length")
                        .and_then(|(_, v)| v.parse().ok())
                        .unwrap_or(0);
                    while dem.len() < dau_than + dai {
                        match luong.read(&mut khuc) {
                            Ok(0) | Err(_) => break,
                            Ok(n) => dem.extend_from_slice(&khuc[..n]),
                        }
                    }
                    let than = dem[dau_than..(dau_than + dai).min(dem.len())].to_vec();
                    yc.lock().unwrap().push(YeuCauGhi {
                        phuong_thuc: phuong_thuc.clone(),
                        duong: duong.clone(),
                        header,
                        than: than.clone(),
                    });
                    let (ma, kieu, tra): (u16, &str, Vec<u8>) = if duong.starts_with("/token") {
                        (
                            200,
                            "application/json",
                            br#"{"access_token":"token-gia","expires_in":3600}"#.to_vec(),
                        )
                    } else if phuong_thuc == "PATCH" && duong.starts_with("/upload/drive/v3/files/") {
                        *nd.lock().unwrap() = than;
                        *up.lock().unwrap() += 1;
                        let md5 = md5_hex(&nd.lock().unwrap());
                        (
                            200,
                            "application/json",
                            format!(r#"{{"modifiedTime":"2026-12-15T14:05:00Z","md5Checksum":"{md5}"}}"#).into_bytes(),
                        )
                    } else if duong.contains("alt=media") {
                        (200, MIME_XLSX, nd.lock().unwrap().clone())
                    } else if duong.starts_with("/drive/v3/files/") {
                        let md5 = md5_hex(&nd.lock().unwrap());
                        let can = *ce.lock().unwrap();
                        (
                            200,
                            "application/json",
                            format!(
                                r#"{{"modifiedTime":"2026-12-15T14:00:00Z","md5Checksum":"{md5}","capabilities":{{"canEdit":{can}}}}}"#
                            )
                            .into_bytes(),
                        )
                    } else {
                        (404, "application/json", b"{}".to_vec())
                    };
                    let tra_loi = format!(
                        "HTTP/1.1 {ma} OK\r\nContent-Type: {kieu}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                        tra.len()
                    );
                    let _ = luong.write_all(tra_loi.as_bytes());
                    let _ = luong.write_all(&tra);
                });
            }
        });
        gia
    }

    fn lay_v<'a>(t: &'a Tu, khoa: &str) -> &'a V {
        t.0.iter().find(|(k, _)| k.as_ref() == khoa).map(|(_, v)| v).unwrap()
    }

    fn so_v(t: &Tu, khoa: &str) -> i64 {
        match lay_v(t, khoa) {
            V::So(n) => *n,
            v => panic!("{khoa} không phải số: {v:?}"),
        }
    }

    fn chu_v<'a>(t: &'a Tu, khoa: &str) -> &'a str {
        match lay_v(t, khoa) {
            V::Chu(s) => s,
            v => panic!("{khoa} không phải chữ: {v:?}"),
        }
    }

    #[tokio::test]
    async fn thu_chi_doc_va_tra_diff_kem_ma_ke_hoach() {
        let _khoa_test = KHOA_TEST.lock().await;
        let gia = drive_gia("thu", xlsx_gia("", "", ""));
        let phia = phia_gia(&[("Trạng thái đơn", "đã thu đơn"), ("In lại", "đã in")]);
        let kq = thu_day_drive("Ngân Xuân", &phia, &gia.thu_muc, &gia.cau_hinh).await.unwrap();
        assert_eq!(so_v(&kq, "se_ghi"), 2);
        assert!(matches!(lay_v(&kq, "ma_ke_hoach"), V::Chu(s) if s.len() == 64));
        assert_eq!(*gia.da_upload.lock().unwrap(), 0);
        let V::Ds(chi_tiet) = lay_v(&kq, "chi_tiet_ghi") else {
            panic!("chi_tiet_ghi")
        };
        let cot: Vec<(&str, &str)> = chi_tiet
            .iter()
            .map(|x| {
                let V::Tu(t) = x else { panic!("ô ghi") };
                (chu_v(t, "cot"), chu_v(t, "phia_csdl"))
            })
            .collect();
        assert_eq!(cot, [("Trạng thái", "đã thu đơn"), ("In lại", "đã in")]);
    }

    #[tokio::test]
    async fn ghi_upload_kiem_chung_luu_moc_sao_luu_va_giu_autofilter() {
        let _khoa_test = KHOA_TEST.lock().await;
        let gia = drive_gia("ghi", xlsx_gia("", "", ""));
        let phia = phia_gia(&[("Trạng thái đơn", "đã thu đơn"), ("In lại", "đã in")]);
        let thu = thu_day_drive("Ngân Xuân", &phia, &gia.thu_muc, &gia.cau_hinh).await.unwrap();
        let V::Chu(ma_kh) = lay_v(&thu, "ma_ke_hoach") else {
            panic!("ma_ke_hoach")
        };
        let kq = ghi_day_drive("Ngân Xuân", &phia, ma_kh, &gia.thu_muc, &gia.cau_hinh).await.unwrap();
        assert_eq!(kq.da_ghi, 2);
        assert_eq!(*gia.da_upload.lock().unwrap(), 1);
        assert_ne!(kq.md5_truoc, kq.md5_sau);
        assert_eq!(so_v(&kq.than, "o_lookup_chi_tiet"), 2);
        let moc = doc_moc("Ngân Xuân", &gia.thu_muc).unwrap().unwrap();
        assert_eq!(moc.lay("Ngân Xuân|251_10|Trạng thái"), Some("đã thu đơn"));
        assert!(gia.thu_muc.join("sao-luu").read_dir().unwrap().next().is_some());
        let sheet = doc_sheet_tdp(&gia.noi_dung.lock().unwrap()).unwrap();
        assert_eq!(sheet["251_10"][0].o_cua("Trạng thái").gia_tri, "đã thu đơn");
        // autoFilter của sheet nguồn còn nguyên sau ghi (sửa thẳng XML, không qua openpyxl)
        let mut so = So::mo(gia.noi_dung.lock().unwrap().clone()).unwrap();
        let sh = so.sheet(0).unwrap();
        assert_eq!(sh.khoi("autoFilter").and_then(|t| t.lay("ref")), Some("A2:P3"));
        // ca hai header #1290: PATCH upload mang đúng một Authorization + đúng một Content-Type xlsx
        let yeu_cau = gia.yeu_cau.lock().unwrap();
        let patch: Vec<&YeuCauGhi> = yeu_cau.iter().filter(|y| y.phuong_thuc == "PATCH").collect();
        assert_eq!(patch.len(), 1);
        let dem = |ten: &str| patch[0].header.iter().filter(|(k, _)| k == ten).count();
        assert_eq!(dem("authorization"), 1);
        assert_eq!(dem("content-type"), 1);
        assert!(patch[0].header.iter().any(|(k, v)| k == "authorization" && v == "Bearer token-gia"));
        assert!(patch[0].header.iter().any(|(k, v)| k == "content-type" && v == MIME_XLSX));
        assert!(patch[0].duong.contains("uploadType=media"));
        // đổi JWT: form grant_type jwt-bearer + assertion 3 đoạn
        let token_req = yeu_cau.iter().find(|y| y.duong.starts_with("/token")).unwrap();
        let than = String::from_utf8_lossy(&token_req.than);
        assert!(
            than.contains("grant_type=urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Ajwt-bearer"),
            "{than}"
        );
        assert!(than.contains("assertion="));
    }

    #[tokio::test]
    async fn sheet_doi_sau_luot_thu_thi_dung_khong_ghi() {
        let _khoa_test = KHOA_TEST.lock().await;
        let gia = drive_gia("doi", xlsx_gia("", "", ""));
        let phia = phia_gia(&[("Trạng thái đơn", "đã thu đơn"), ("In lại", "đã in")]);
        let thu = thu_day_drive("Ngân Xuân", &phia, &gia.thu_muc, &gia.cau_hinh).await.unwrap();
        let V::Chu(ma_kh) = lay_v(&thu, "ma_ke_hoach").clone() else {
            panic!("ma_ke_hoach")
        };
        *gia.noi_dung.lock().unwrap() = xlsx_gia("bán", "", "");
        let loi = ghi_day_drive("Ngân Xuân", &phia, &ma_kh, &gia.thu_muc, &gia.cau_hinh)
            .await
            .err()
            .unwrap();
        assert!(matches!(loi, Loi::Api { status, .. } if status == StatusCode::CONFLICT));
        assert_eq!(*gia.da_upload.lock().unwrap(), 0);
        assert!(!gia.thu_muc.join("moc-ngan-xuan.json").exists());
    }

    #[tokio::test]
    async fn khong_quyen_sua_tdp_chua_anh_xa_va_khoa_tdp() {
        let _khoa_test = KHOA_TEST.lock().await;
        let gia = drive_gia("quyen", xlsx_gia("", "", ""));
        *gia.can_edit.lock().unwrap() = false;
        let phia = phia_gia(&[("Trạng thái đơn", "đã thu đơn")]);
        let loi = thu_day_drive("Ngân Xuân", &phia, &gia.thu_muc, &gia.cau_hinh).await.err().unwrap();
        assert!(matches!(loi, Loi::Api { status, .. } if status == StatusCode::FORBIDDEN));
        let loi = thu_day_drive("Đức Liễn", &PhiaCsdl::new(), &gia.thu_muc, &gia.cau_hinh)
            .await
            .err()
            .unwrap();
        assert!(matches!(loi, Loi::Api { status, .. } if status == StatusCode::UNPROCESSABLE_ENTITY));
        let khoa = khoa_tdp("Ngân Xuân");
        let _giu = khoa.lock().await;
        let loi = thu_day_drive("Ngân Xuân", &phia, &gia.thu_muc, &gia.cau_hinh).await.err().unwrap();
        assert!(matches!(loi, Loi::Api { status, .. } if status == StatusCode::CONFLICT));
    }

    #[tokio::test]
    async fn khong_co_o_nao_can_ghi_thi_khong_upload() {
        let _khoa_test = KHOA_TEST.lock().await;
        let gia = drive_gia("khop", xlsx_gia("đã thu đơn", "đã in", ""));
        let phia = phia_gia(&[("Trạng thái đơn", "đã thu đơn"), ("In lại", "đã in")]);
        let thu = thu_day_drive("Ngân Xuân", &phia, &gia.thu_muc, &gia.cau_hinh).await.unwrap();
        assert_eq!(so_v(&thu, "se_ghi"), 0);
        assert_eq!(so_v(&thu, "giong_nhau"), 2);
        let V::Chu(ma_kh) = lay_v(&thu, "ma_ke_hoach").clone() else {
            panic!("ma_ke_hoach")
        };
        let kq = ghi_day_drive("Ngân Xuân", &phia, &ma_kh, &gia.thu_muc, &gia.cau_hinh).await.unwrap();
        assert_eq!(kq.da_ghi, 0);
        assert_eq!(*gia.da_upload.lock().unwrap(), 0);
    }

    #[test]
    fn keo_sheet_sua_tay_ve_csdl_theo_moc() {
        let sheet = doc_sheet_tdp(&xlsx_gia("đã thu đơn", "chưa in", "")).unwrap();
        let day_du = BTreeMap::from([("251_10".to_string(), [String::new(), String::new()])]);
        let mut moc = Moc::default();
        moc.dat("Ngân Xuân|251_10|Trạng thái".into(), String::new());
        moc.dat("Ngân Xuân|251_10|In lại".into(), String::new());
        let kh = ke_hoach_keo("Ngân Xuân", &day_du, &sheet, Some(&moc));
        let keo: Vec<(&str, &str)> = kh.se_keo.iter().map(|x| (x.cot_csdl, x.tren_sheet.as_str())).collect();
        assert_eq!(keo, [("Trạng thái đơn", "đã thu đơn"), ("In lại", "chưa in")]);
        assert!(kh.xung_dot.is_empty());
    }

    #[test]
    fn keo_chua_moc_va_xung_dot_db_thang() {
        let sheet = doc_sheet_tdp(&xlsx_gia("đã thu đơn", "", "")).unwrap();
        let day_du = BTreeMap::from([("251_10".to_string(), [String::new(), String::new()])]);
        let kh = ke_hoach_keo("Ngân Xuân", &day_du, &sheet, None);
        assert_eq!(kh.se_keo.len(), 1);
        let day_du2 = BTreeMap::from([("251_10".to_string(), ["bán".to_string(), String::new()])]);
        let kh2 = ke_hoach_keo("Ngân Xuân", &day_du2, &sheet, None);
        assert!(kh2.se_keo.is_empty() && kh2.xung_dot.len() == 1);
        // cả hai cùng sửa khác nhau → xung đột; CSDL đổi, sheet nguyên mốc → không kéo
        let sheet3 = doc_sheet_tdp(&xlsx_gia("đã thu hồi", "", "")).unwrap();
        let mut moc = Moc::default();
        moc.dat("Ngân Xuân|251_10|Trạng thái".into(), "đã kiểm, chưa ký".into());
        let day_du3 = BTreeMap::from([("251_10".to_string(), ["đã thu đơn".to_string(), String::new()])]);
        let kh3 = ke_hoach_keo("Ngân Xuân", &day_du3, &sheet3, Some(&moc));
        assert!(kh3.se_keo.is_empty() && kh3.xung_dot.len() == 1);
        let sheet4 = doc_sheet_tdp(&xlsx_gia("đã kiểm, chưa ký", "", "")).unwrap();
        let kh4 = ke_hoach_keo("Ngân Xuân", &day_du3, &sheet4, Some(&moc));
        assert!(kh4.se_keo.is_empty() && kh4.xung_dot.is_empty());
    }

    #[tokio::test]
    async fn day_ten_chu_db_len_cot_thong_tin_chu() {
        let _khoa_test = KHOA_TEST.lock().await;
        let gia = drive_gia("ten-chu", xlsx_gia("", "", "Chủ Ghi Cũ"));
        let phia = phia_gia(&[("Tên chủ", "Nguyễn Văn Quy Chủ")]);
        let thu = thu_day_drive("Ngân Xuân", &phia, &gia.thu_muc, &gia.cau_hinh).await.unwrap();
        let V::Ds(chi_tiet) = lay_v(&thu, "chi_tiet_ghi") else {
            panic!("chi_tiet_ghi")
        };
        assert_eq!(chi_tiet.len(), 1);
        let V::Tu(o) = &chi_tiet[0] else { panic!("ô ghi") };
        assert_eq!(chu_v(o, "cot"), "Thông tin chủ");
        assert_eq!(chu_v(o, "tren_sheet"), "Chủ Ghi Cũ");
        assert_eq!(chu_v(o, "xung_dot"), "chua_co_moc");
        let V::Chu(ma_kh) = lay_v(&thu, "ma_ke_hoach").clone() else {
            panic!("ma_ke_hoach")
        };
        let kq = ghi_day_drive("Ngân Xuân", &phia, &ma_kh, &gia.thu_muc, &gia.cau_hinh).await.unwrap();
        assert_eq!(kq.da_ghi, 1);
        let sheet = doc_sheet_tdp(&gia.noi_dung.lock().unwrap()).unwrap();
        assert_eq!(sheet["251_10"][0].o_cua("Thông tin chủ").gia_tri, "Nguyễn Văn Quy Chủ");
        let moc = doc_moc("Ngân Xuân", &gia.thu_muc).unwrap().unwrap();
        assert_eq!(moc.lay("Ngân Xuân|251_10|Thông tin chủ"), Some("Nguyễn Văn Quy Chủ"));
    }

    #[test]
    fn ten_chu_trong_khong_xoa_va_khong_keo_ten_chu() {
        let sheet = doc_sheet_tdp(&xlsx_gia("đã thu đơn", "", "Chủ Ghi Cũ")).unwrap();
        let phia = phia_gia(&[("Tên chủ", "")]);
        let kh = lap_ke_hoach(&phia, "Ngân Xuân", &sheet, None);
        assert!(kh.se_ghi.is_empty());
        assert_eq!(kh.bo_qua.iter().map(|x| x.loai).collect::<Vec<_>>(), ["chua_danh_dau"]);
        let day_du = BTreeMap::from([("251_10".to_string(), [String::new(), String::new()])]);
        let keo = ke_hoach_keo("Ngân Xuân", &day_du, &sheet, None);
        assert_eq!(keo.se_keo.iter().map(|x| x.cot_csdl).collect::<Vec<_>>(), ["Trạng thái đơn"]);
        // thửa thiếu / trùng dòng nguồn: bỏ qua, không đoán
        let phia2 = phia_gia(&[("Tên chủ", "Nguyễn Văn Quy Chủ")]);
        let kh2 = lap_ke_hoach(&phia2, "Ngân Xuân", &BTreeMap::new(), None);
        assert_eq!(kh2.bo_qua[0].loai, "khong_thay_tren_sheet");
        let dong = sheet["251_10"][0].clone();
        let trung = BTreeMap::from([("251_10".to_string(), vec![dong.clone(), DongSheet { dong: 4, ..dong }])]);
        let kh3 = lap_ke_hoach(&phia2, "Ngân Xuân", &trung, None);
        assert_eq!(kh3.bo_qua[0].loai, "trung_dong_nguon");
    }

    #[test]
    fn ma_ke_hoach_khop_json_dumps_sort_keys_cua_python() {
        // chuỗi gốc viết tay đúng json.dumps(..., ensure_ascii=False, sort_keys=True) của bản Python
        let mut kh = KeHoachDay::default();
        kh.se_ghi.push(OGhi {
            tdp: "Ngân Xuân".into(),
            ma: "251_10".into(),
            cot: "Trạng thái",
            sheet: "Đất NN",
            dia_chi: "C3".into(),
            cot_so: 3,
            dong: 3,
            tren_sheet: String::new(),
            phia_csdl: "đã thu đơn".into(),
            moc: None,
            xung_dot: None,
        });
        let goc = "{\"md5\": \"abc\", \"se_ghi\": [{\"cot\": \"Trạng thái\", \"dia_chi\": \"C3\", \"ma\": \"251_10\", \
                   \"moc\": null, \"phia_csdl\": \"đã thu đơn\", \"sheet\": \"Đất NN\", \"tdp\": \"Ngân Xuân\", \
                   \"tren_sheet\": \"\"}], \"tdp\": \"Ngân Xuân\"}";
        let mong_doi: String = Sha256::digest(goc.as_bytes()).iter().map(|b| format!("{b:02x}")).collect();
        assert_eq!(ma_ke_hoach("Ngân Xuân", "abc", &kh).unwrap(), mong_doi);
    }

    #[test]
    fn anh_xa_sheet_drive_va_slug_moc() {
        assert_eq!(tep_cua("Ngân Xuân").map(|x| x.1), Some("TDP Ngân Xuân"));
        assert_eq!(tep_cua("Mỏ Thổ"), None); // file của Walter, hệ thống không ghi (26/12/2026)
        assert_eq!(tep_cua("Đức Liễn"), None);
        assert_eq!(tep_cua(""), None);
        assert_eq!(slug("Mỏ Thổ"), "mo-tho");
        assert_eq!(slug("Ngân Xuân"), "ngan-xuan");
        assert_eq!(duong_moc("Ngân Xuân", Path::new("/x")).file_name().unwrap(), "moc-ngan-xuan.json");
    }
}
