//! Một hồ sơ của Bước 4 như `4_ocr_processor.process_ho_so` (engine 'llm'): đọc từng file GCN rồi GT (`trang::read_pdf`, ảnh trang ở thư
//! mục tạm `gtdd_anh_*` xóa khi xong), thống kê trang, đọc trường một lượt (`loi::buoc4::doc_ho_so` — bản Rust đã qua cổng GĐ5),
//! `_loi_note`, rồi ghi `ho_so/<Mã>/<Mã>.json` (`review.sach_sau(extract.to_jsonable(…))`, ghi nguyên tử, indent 1).

use std::borrow::Cow;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::Instant;

use cau_hinh::json::{J, Tu as JTu};
use llm_ocr::{is_quota_error, mo_ta_nguyen_nhan, nguyen_nhan};
use loi::buoc4::{TaiLieu, doc_ho_so};
use loi::gia::{Tu, V};

use super::dia_ban::DiaBanOcr;
use super::khung::MayKhung;
use super::trang::{
    Giam, LLM_CAT_VUNG_VIET_TAY, LLM_MAX_SIDE_GCN, LLM_MAX_SIDE_GT, LLM_MODEL_NHO, LLM_QR_THE, Llm, LoiHoSo, TrangDoc, in_dong, read_pdf,
};

/// Một file của hồ sơ (mục manifest đủ cho việc OCR).
#[derive(Clone, Debug)]
pub struct Tep {
    pub ten_file: String,
    pub duong_dan: String,
    pub sha256: String,
    pub ghi_chu_ten: String,
    pub so_trang: i64,
}

/// `{'GCN': [...], 'GT': [...]}`
#[derive(Clone, Debug, Default)]
pub struct Docs {
    pub gcn: Vec<Tep>,
    pub gt: Vec<Tep>,
}

/// Thống kê trang của một hồ sơ (`stats` của process_ho_so).
#[derive(Clone, Debug, Default)]
pub struct Dem {
    pub so: [i64; 9],
    pub giay: f64,
    /// {nguyên nhân: số trang lỗi} theo thứ tự gặp (Counter)
    pub nguyen_nhan: Vec<(String, i64)>,
}

/// Thứ tự của `TRANG_KEYS`
pub const OK: usize = 0;
pub const LOI: usize = 1;
pub const THIEU: usize = 2;
pub const TEXT_LAYER: usize = 3;
pub const LLM: usize = 4;
pub const TESS: usize = 5;
pub const HET_HAN_MUC: usize = 6;
pub const CHUA_OCR: usize = 7;
/// trang 'chan': loại ảnh không có trong `llm_ocr::LLM_DUOC_GUI` — không gửi model, không tính là chưa OCR
pub const CHAN: usize = 8;

/// Giá trị như `loi::gia::V` mà chuyển được giữa các luồng (V có `Rc` của đối tượng dùng chung): phần dùng chung chép thành bản riêng.
#[derive(Clone, Debug)]
pub enum VS {
    Rong,
    Dung(bool),
    So(i64),
    Thuc(f64),
    Chu(String),
    Ngay(loi::ngay::Ngay),
    Ds(Vec<VS>),
    Bo(Vec<VS>),
    Tu(Vec<(String, VS)>),
}

impl VS {
    pub fn tu_v(v: &V) -> VS {
        match v {
            V::Rong => VS::Rong,
            V::Dung(b) => VS::Dung(*b),
            V::So(n) => VS::So(*n),
            V::Thuc(x) => VS::Thuc(*x),
            V::Chu(s) => VS::Chu(s.clone()),
            V::Ngay(n) => VS::Ngay(*n),
            V::Ds(d) => VS::Ds(d.iter().map(VS::tu_v).collect()),
            V::Bo(d) => VS::Bo(d.iter().map(VS::tu_v).collect()),
            V::Tu(t) => VS::Tu(t.0.iter().map(|(k, x)| (k.to_string(), VS::tu_v(x))).collect()),
            V::Chung(x) => VS::tu_v(x),
        }
    }

    pub fn v(&self) -> V {
        match self {
            VS::Rong => V::Rong,
            VS::Dung(b) => V::Dung(*b),
            VS::So(n) => V::So(*n),
            VS::Thuc(x) => V::Thuc(*x),
            VS::Chu(s) => V::Chu(s.clone()),
            VS::Ngay(n) => V::Ngay(*n),
            VS::Ds(d) => V::Ds(d.iter().map(VS::v).collect()),
            VS::Bo(d) => V::Bo(d.iter().map(VS::v).collect()),
            VS::Tu(t) => V::Tu(Tu(t.iter().map(|(k, x)| (Cow::Owned(k.clone()), x.v())).collect())),
        }
    }
}

/// Dòng chuyển giữa luồng → dòng
pub fn dong_v(r: &[(String, VS)]) -> Tu {
    Tu(r.iter().map(|(k, x)| (Cow::Owned(k.clone()), x.v())).collect())
}

/// Kết quả một hồ sơ: dòng (đã có _id…), số vấn đề, thống kê.
pub struct KetQua {
    pub rows: Vec<Vec<(String, VS)>>,
    pub n_issues: usize,
    pub dem: Dem,
}

/// Đếm một trang như vòng `for pr in pages` của process_ho_so / `dem_trang_json`.
pub fn dem_trang(d: &mut [i64; 9], status: &str, engine: &str, error: &str) {
    let i = if status == "ok" {
        OK
    } else if status == "thieu_engine" {
        THIEU
    } else if status == "chan" {
        CHAN
    } else {
        LOI
    };
    d[i] += 1;
    // "qr": thẻ đọc từ mã QR, không gửi model
    if status == "ok" && engine != "text-layer" && engine != "qr" {
        d[if engine.starts_with("tesseract") { TESS } else { LLM }] += 1;
    }
    if engine == "text-layer" {
        d[TEXT_LAYER] += 1;
    }
    if is_quota_error(error) {
        d[HET_HAN_MUC] += 1;
    }
    if status == "loi" {
        d[CHUA_OCR] += 1;
    }
}

/// `chuoi_nguyen_nhan(dem, loi)`: nhiều trang trước (xếp ổn định), bỏ mục 0.
pub fn chuoi_nguyen_nhan(dem: &[(String, i64)], loi: &[(String, Vec<String>)]) -> String {
    let mut ds: Vec<&(String, i64)> = dem.iter().collect();
    ds.sort_by_key(|x| -x.1);
    ds.iter()
        .filter(|x| x.1 != 0)
        .map(|(k, n)| {
            let cac = loi.iter().find(|x| &x.0 == k).map_or(&[][..], |x| &x.1[..]);
            format!("{} {n}", mo_ta_nguyen_nhan(k, cac).unwrap_or_else(|_| k.clone()))
        })
        .collect::<Vec<_>>()
        .join(", ")
}

/// `dong_loi_ho_so(ma, loi, so_trang)`
fn dong_loi_ho_so(ma: &str, loi: &[String], so_trang: usize) -> String {
    let mut theo: Vec<(String, Vec<String>)> = Vec::new();
    for x in loi {
        let k = nguyen_nhan(x).to_string();
        match theo.iter_mut().find(|t| t.0 == k) {
            Some(t) => t.1.push(x.clone()),
            None => theo.push((k, vec![x.clone()])),
        }
    }
    let ly_do = match theo.as_slice() {
        [(k, ds)] => mo_ta_nguyen_nhan(k, ds).unwrap_or_else(|_| k.clone()),
        _ => {
            let dem: Vec<(String, i64)> = theo.iter().map(|(k, v)| (k.clone(), i64::try_from(v.len()).unwrap_or(0))).collect();
            chuoi_nguyen_nhan(&dem, &theo)
        }
    };
    format!("   ✗ {ma}: {}/{so_trang} trang chưa OCR — {ly_do}", loi.len())
}

/// Chữ bỏ ký tự điều khiển openpyxl từ chối (`review.sach`)
pub fn sach(s: &str) -> String {
    s.chars()
        .filter(|c| !matches!(*c, '\u{0}'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}'))
        .collect()
}

/// `sach_sau(to_jsonable(v))` → JSON
pub fn json_tu_v(v: &V) -> J {
    match v {
        V::Rong => J::Rong,
        V::Dung(b) => J::Dung(*b),
        V::So(n) => J::Nguyen(*n),
        V::Thuc(x) => J::Thuc(*x),
        V::Chu(s) => J::Chu(sach(s)),
        V::Ngay(n) => J::Chu(n.iso()),
        V::Ds(d) | V::Bo(d) => J::Ds(d.iter().map(json_tu_v).collect()),
        V::Tu(t) => J::Tu(JTu(t.0.iter().map(|(k, x)| (k.to_string(), json_tu_v(x))).collect())),
        V::Chung(x) => json_tu_v(x),
    }
}

/// `_loi_note(documents, rows, issues, theo_don_vi)`
fn loi_note(bad: &[(String, i64, String)], chan: &[String], rows: &mut [V], issues: &mut Vec<String>, theo_don_vi: bool) {
    // loại ảnh không được gửi model (LLM_DUOC_GUI): không phải "Chưa OCR xong", OCR mới không gửi lại
    if !chan.is_empty() {
        let msg = format!(
            "KHÔNG GỬI MODEL (loại ảnh không có trong config.LLM_DUOC_GUI): {} — đọc ảnh và nhập tay",
            chan.join(", ")
        );
        issues.push(msg.clone());
        for r in rows.iter_mut() {
            them_van_de(r, &msg);
        }
    }
    if bad.is_empty() {
        return;
    }
    let quota: Vec<String> = bad
        .iter()
        .filter(|b| is_quota_error(&b.2))
        .map(|(f, n, _)| format!("{f} trang {n}"))
        .collect();
    let other: Vec<String> = bad
        .iter()
        .filter(|b| !is_quota_error(&b.2))
        .map(|(f, n, e)| format!("{f} trang {n} ({})", e.chars().take(60).collect::<String>()))
        .collect();
    let cach = if theo_don_vi {
        format!(
            "bấm OCR mới lần nữa{} — cả hồ sơ được OCR lại vào phiên này, dòng này (còn Chưa kiểm) tự đặt Loại bỏ",
            if quota.is_empty() { "" } else { " khi hạn mức mở lại" }
        )
    } else {
        "chạy lại hồ sơ này với mã phiên mới".to_string()
    };
    let mut msg = "CHƯA OCR XONG: ".to_string();
    if !quota.is_empty() {
        msg += &format!("9router hết hạn mức ở {}; ", quota.join(", "));
    }
    if !other.is_empty() {
        msg += &format!("không đọc được {}; ", other.join(", "));
    }
    msg += &cach;
    issues.push(msg.clone());
    for r in rows.iter_mut() {
        them_van_de(r, &msg);
        if let V::Tu(t) = r {
            t.dat("_phan_loai", "Chưa OCR xong");
        }
    }
}

/// `r['_issues'].append(msg)` của một dòng
fn them_van_de(r: &mut V, msg: &str) {
    if let V::Chung(x) = r {
        *r = (**x).clone();
    }
    let V::Tu(t) = r else { return };
    match t.0.iter_mut().find(|(k, _)| k == "_issues") {
        Some((_, v)) => {
            if let V::Chung(x) = v {
                *v = (**x).clone();
            }
            if let V::Ds(d) = v {
                d.push(V::Chu(msg.to_string()));
            }
        }
        None => t.0.push((Cow::Borrowed("_issues"), V::Ds(vec![V::Chu(msg.to_string())]))),
    }
}

/// Thư mục tạm của hồ sơ trong thư mục tạm hệ thống (`tempfile.TemporaryDirectory(prefix='gtdd_anh_')`), xóa khi rơi khỏi phạm vi.
struct Tam(PathBuf);

impl Tam {
    fn tao(goc: &Path) -> Result<Tam, LoiHoSo> {
        let luc = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_nanos());
        for n in 0..100u32 {
            let p = goc.join(format!("gtdd_anh_{:x}{:x}{n}", std::process::id(), luc));
            if std::fs::create_dir(&p).is_ok() {
                return Ok(Tam(p));
            }
        }
        Err(LoiHoSo("FileExistsError".into(), "không tạo được thư mục tạm".into()))
    }
}

impl Drop for Tam {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Phần chung của một lượt cho mọi hồ sơ.
pub struct Chung<'a> {
    pub llm: &'a Llm,
    pub dia_ban: &'a DiaBanOcr,
    pub thu_muc_tam: &'a Path,
    pub nam_nay: i64,
    /// máy đọc RapidOCR của lượt (dải cắt viết tay — `trang::LLM_CAT_VUNG_VIET_TAY`)
    pub may: Option<&'a MayKhung>,
}

/// `process_ho_so(ma, docs, ho_so_dir, out_dir, skip_ocr=False, engine='llm', id_dau, theo_don_vi)`. `so_llm`: sổ đếm lời gọi model
/// của hồ sơ do nơi gọi mở (`_dem_llm` của bản Python) — có lời gọi thì ghi vào JSON hồ sơ ('llm'); hồ sơ lỗi giữa chừng thì nơi gọi
/// vẫn còn sổ để cộng vào tổng lượt.
#[allow(clippy::too_many_arguments)]
pub fn process_ho_so(
    ch: &Chung<'_>,
    ma: &str,
    docs: &Docs,
    ho_so_dir: &Path,
    out_dir: &Path,
    id_dau: i64,
    theo_don_vi: bool,
    so_llm: &Mutex<JTu>,
) -> Result<KetQua, LoiHoSo> {
    let t_start = Instant::now();
    let mut dem = Dem::default();
    let pages_dir = out_dir.join("ho_so").join(loi::ma::ten_thu_muc_ho_so(ma));
    std::fs::create_dir_all(&pages_dir).map_err(|e| LoiHoSo("OSError".into(), e.to_string()))?;
    let tong: i64 = docs.gcn.iter().chain(&docs.gt).map(|e| e.so_trang).sum();
    in_dong(&format!(
        "   · {ma}: {tong} trang cần đọc ({} file GCN, {} file GT)",
        docs.gcn.len(),
        docs.gt.len()
    ));
    let mut documents: Vec<J> = Vec::new();
    let mut tai_lieu: Vec<TaiLieu> = Vec::new();
    let mut loi_trang: Vec<String> = Vec::new();
    let mut bad: Vec<(String, i64, String)> = Vec::new();
    let mut chan: Vec<String> = Vec::new();
    let mut so_trang_gt = 0usize;
    let mut so_trang = 0usize;
    {
        let tam = Tam::tao(ch.thu_muc_tam)?;
        for (loai, e) in docs.gcn.iter().map(|e| ("GCN", e)).chain(docs.gt.iter().map(|e| ("GT", e))) {
            let pages: Vec<TrangDoc> = read_pdf(
                ch.llm,
                &ho_so_dir.join(&e.duong_dan),
                &tam.0,
                loai == "GCN",
                Some(if loai == "GT" { LLM_MAX_SIDE_GT } else { LLM_MAX_SIDE_GCN }).filter(|v| *v != 0),
                loai == "GT" && LLM_QR_THE,
                Giam {
                    doc_nho: loai == "GT",
                    model_nho: LLM_MODEL_NHO,
                    cat_vung: LLM_CAT_VUNG_VIET_TAY,
                    nam_nay: ch.nam_nay,
                    may: ch.may,
                    loai_anh: if loai == "GT" { "gt" } else { "gcn" },
                },
                so_llm,
            )?;
            let mut ds_trang = Vec::new();
            for p in &pages {
                dem_trang(&mut dem.so, &p.pr.status, &p.pr.engine, &p.pr.error);
                if p.pr.status == "loi" {
                    loi_trang.push(p.pr.error.clone());
                }
                if p.pr.status == "chan" {
                    chan.push(format!("{} trang {}", e.ten_file, p.pr.page));
                } else if p.pr.status != "ok" {
                    bad.push((e.ten_file.clone(), p.pr.page, p.pr.error.clone()));
                }
                let ten_anh = Path::new(&p.pr.image)
                    .file_name()
                    .map(|x| x.to_string_lossy().into_owned())
                    .unwrap_or_default();
                let mut t = JTu::default();
                t.dat("page", J::Nguyen(p.pr.page));
                t.dat("image", sach(&ten_anh));
                t.dat("engine", sach(&p.pr.engine));
                t.dat("status", sach(&p.pr.status));
                t.dat("rotation", J::Nguyen(p.rotation));
                t.dat("mean_conf", json_tu_v(&p.pr.mean_conf));
                t.dat("error", sach(&p.pr.error));
                t.dat("text", sach(&p.pr.text));
                t.dat("text_alt", J::Rong);
                t.dat(
                    "text_focus",
                    if p.pr.text_focus.is_empty() {
                        J::Rong
                    } else {
                        J::Chu(sach(&p.pr.text_focus))
                    },
                );
                ds_trang.push(J::Tu(t));
            }
            let mut d = JTu::default();
            d.dat("file", sach(&e.ten_file));
            d.dat("loai", loai);
            d.dat("sha256", sach(&e.sha256));
            d.dat("ghi_chu_ten", sach(&e.ghi_chu_ten));
            d.dat("pages", J::Ds(ds_trang));
            documents.push(J::Tu(d));
            so_trang += pages.len();
            if loai == "GT" {
                so_trang_gt += pages.len();
            }
            tai_lieu.push(TaiLieu {
                gt: loai == "GT",
                file: e.ten_file.clone(),
                trang: pages.into_iter().map(|p| p.pr).collect(),
            });
        }
    }
    let ds = |x: &[Tep]| V::Ds(x.iter().map(|e| V::Chu(e.ten_file.clone())).collect());
    let files = V::Tu(Tu(vec![
        (Cow::Borrowed("GCN"), ds(&docs.gcn)),
        (Cow::Borrowed("GT"), ds(&docs.gt)),
        (Cow::Borrowed("_gt_pages"), V::So(i64::try_from(so_trang_gt).unwrap_or(0))),
    ]));
    let hs = ch
        .dia_ban
        .voi(|db| doc_ho_so(ma, &tai_lieu, &files, id_dau, true, ch.nam_nay, db))
        .map_err(|e| match e {
            loi::Loi::GiaTri(c) => LoiHoSo("ValueError".into(), c),
            loi::Loi::KhongChac(c) => LoiHoSo("KhongChac".into(), format!("đọc trường bản Rust chưa chắc ({c})")),
        })?;
    if !loi_trang.is_empty() {
        in_dong(&dong_loi_ho_so(ma, &loi_trang, so_trang));
        for x in &loi_trang {
            let k = nguyen_nhan(x).to_string();
            match dem.nguyen_nhan.iter_mut().find(|t| t.0 == k) {
                Some(t) => t.1 += 1,
                None => dem.nguyen_nhan.push((k, 1)),
            }
        }
    }
    let mut rows = hs.rows;
    let mut issues = hs.issues;
    loi_note(&bad, &chan, &mut rows, &mut issues, theo_don_vi);
    dem.giay = (t_start.elapsed().as_secs_f64() * 10.0).round() / 10.0;
    // thứ tự khóa như dict của process_ho_so: ma_ho_so, documents, people, certificate, rows, issues, [id_dau], gt_orphans, [llm]
    let mut j = JTu::default();
    j.dat("ma_ho_so", sach(ma));
    j.dat("documents", J::Ds(documents));
    j.dat("people", J::Ds(hs.nguoi.iter().map(json_tu_v).collect()));
    j.dat("certificate", hs.cert.as_ref().map_or(J::Rong, json_tu_v));
    j.dat("rows", J::Ds(rows.iter().map(json_tu_v).collect()));
    j.dat("issues", J::Ds(issues.iter().map(|s| J::Chu(sach(s))).collect()));
    if id_dau != 1 {
        j.dat("id_dau", J::Nguyen(id_dau));
    }
    j.dat("gt_orphans", J::Ds(hs.le.iter().map(json_tu_v).collect()));
    let llm = so_llm.lock().map(|s| s.clone()).unwrap_or_default();
    if !llm.0.is_empty() {
        j.dat("llm", J::Tu(llm));
    }
    let p = pages_dir.join(format!("{}.json", cau_hinh::nguon::safe_stem(ma)));
    cau_hinh::tep::ghi_json(&p, &J::Tu(j), 1).map_err(|e| LoiHoSo("OSError".into(), e.to_string()))?;
    let mut ra = Vec::new();
    for r in rows {
        let VS::Tu(t) = VS::tu_v(&r) else {
            return Err(LoiHoSo("KhongChac".into(), "dòng không phải dict".into()));
        };
        ra.push(t);
    }
    Ok(KetQua {
        rows: ra,
        n_issues: issues.len(),
        dem,
    })
}

#[cfg(test)]
mod test {
    use super::*;

    /// Trang 'chan' (loại ảnh không được gửi model): đếm riêng, không vào trang lỗi / chưa OCR; ghi chú hồ sơ không phải "Chưa OCR xong".
    #[test]
    fn trang_chan_khong_phai_chua_ocr() {
        let mut d = [0i64; 9];
        dem_trang(
            &mut d,
            "chan",
            "none",
            "chặn gửi model: loại ảnh 'gcn' không có trong config.LLM_DUOC_GUI",
        );
        assert_eq!(d, [0, 0, 0, 0, 0, 0, 0, 0, 1]);
        let mut issues = Vec::new();
        loi_note(&[], &["HS - GCN.pdf trang 1".to_string()], &mut [], &mut issues, true);
        assert_eq!(
            issues,
            ["KHÔNG GỬI MODEL (loại ảnh không có trong config.LLM_DUOC_GUI): HS - GCN.pdf trang 1 — đọc ảnh và nhập tay"]
        );
    }
}
