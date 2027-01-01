//! `kho_drive muc-luc` (timer banin-muc-luc): thư mục "Bá Nin — Dữ liệu" trên Drive — lối tắt tên thật trỏ vào tệp kho, xếp theo luồng
//! công việc — như `trung_tam/muc_luc_drive.py` (`cay_mong_muon`, `sheet_mong_muon`, `dong_bo_muc_luc`; tài liệu đầy đủ ở đó).
//!
//! Thứ tự lặp giữ đúng thứ tự `dict` của bản Python (thứ tự chèn) vì nó quyết định lối tắt nào được dùng lại cho mục nào.

use std::collections::{HashMap, HashSet};
use std::sync::Mutex;

use cau_hinh::json::{J, Tu};
use futures_util::stream::{self, StreamExt};
use google::NguonToken;
use google::drive::{Drive, MIME_THU_MUC};
use serde_json::{Map, Value, json};
use sha1::{Digest, Sha1};
use sqlx::{PgConnection, Row};

use crate::he_thong::{LoiBuoc, cac_cha, chu};
use crate::kho::Kho;

pub const TEN_GOC: &str = "Bá Nin — Dữ liệu";
pub const TEN_GOC_CU: &str = "Bá Nin — xem theo hồ sơ";
pub const THUOC_TINH: &str = "banin_muc_luc";
pub const KHOA_BANG: &str = "banin_bang_theo_doi";
const MIME_LOI_TAT: &str = "application/vnd.google-apps.shortcut";
const MIME_SHEET: &str = "application/vnd.google-apps.spreadsheet";
const SO_LUONG: usize = 6;
const LOI_TOI_DA: usize = 20;
/// `bao_cao_drive.KHOA_THU_MUC`, `bao_cao_drive.KHOA_DIA_BAN`, `so_theo_doi_sheet.KHOA_DIA_BAN`
const KHOA_THU_MUC_CU: &str = "banin_bao_cao";
const KHOA_SHEET: [&str; 2] = ["banin_bao_cao_ngay", "banin_so_theo_doi"];

const BANG: &str = "0. Bảng theo dõi";
const DAU_VAO: &str = "1. Đầu vào";
const PHAN_LOAI: &str = "2. Phân loại (Bước 1)";
const XU_LY: &str = "3. Hồ sơ đã xử lý";
const BAO_CAO: &str = "4. Báo cáo";
const LUU_TRU: &str = "9. Lưu trữ";
const GCN: &str = "GCN-GT";
const DON: &str = "Đơn ĐKĐĐ";

type Duong = Vec<String>;

/// Dừng lượt: nhường bản Python (chưa ghi gì) hay lỗi in ra `{'loi': [...]}`.
pub enum Dung {
    Nhuong(String),
    Loi(LoiBuoc),
}

impl From<LoiBuoc> for Dung {
    fn from(e: LoiBuoc) -> Self {
        Dung::Loi(e)
    }
}

impl From<google::LoiDrive> for Dung {
    fn from(e: google::LoiDrive) -> Self {
        Dung::Loi(e.into())
    }
}

// ------------------------------------------------------------------------------------------------------------ cây theo CSDL
/// dict (đường dẫn → sha256) giữ thứ tự chèn.
#[derive(Default, Debug)]
pub struct Cay {
    pub ds: Vec<(Duong, String)>,
    chi_so: HashMap<Duong, usize>,
}

impl Cay {
    fn lay(&self, d: &Duong) -> Option<&String> {
        self.chi_so.get(d).map(|&i| &self.ds[i].1)
    }

    fn dat(&mut self, d: Duong, sha: &str) {
        match self.chi_so.get(&d) {
            Some(&i) => self.ds[i].1 = sha.to_string(),
            None => {
                self.chi_so.insert(d.clone(), self.ds.len());
                self.ds.push((d, sha.to_string()));
            }
        }
    }
}

/// `muc_luc_drive._ten`: NFC, '/' '\\' → '-', gộp khoảng trắng; trống → '_'.
pub fn ten(s: &str) -> String {
    let t = loi::py::noi_tu(&loi::py::nfc(s).replace(['/', '\\'], "-"));
    if t.is_empty() { "_".into() } else { t }
}

/// `muc_luc_drive._them`: trùng đường dẫn mà khác tệp → đuôi " (2)", " (3)"…
pub fn them(cay: &mut Cay, duong: &[String], sha: &str) {
    let goc: Duong = duong.iter().map(|k| ten(k)).collect();
    let mut d = goc.clone();
    let mut n = 1;
    while cay.lay(&d).is_some_and(|s| s != sha) {
        n += 1;
        let cuoi = goc.last().cloned().unwrap_or_default();
        let moi = match cuoi.rfind('.') {
            Some(cham) if cham > 0 => format!("{} ({n}){}", &cuoi[..cham], &cuoi[cham..]),
            _ => format!("{cuoi} ({n})"),
        };
        d = goc[..goc.len() - 1].to_vec();
        d.push(moi);
    }
    cay.dat(d, sha);
}

pub fn khuc(s: &str) -> String {
    Sha1::digest(s.as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

/// `phan_loai_sheet.khoa`
pub(crate) fn khoa_pl(dot: &str) -> String {
    format!("banin_pl_{}", &khuc(dot)[..16])
}

/// `phan_loai_sheet.ten`
fn ten_pl(ten_xa: &str, dot: &str, tdp: &PhienB1) -> String {
    let goc = format!("Danh sách phân loại — {ten_xa}");
    if dot.is_empty() {
        return goc;
    }
    match tdp.get(dot) {
        None => format!("{goc} — {dot}"),
        Some(t) if tdp.len() > 1 => format!("{goc} — {}", t.as_deref().filter(|x| !x.is_empty()).unwrap_or(dot)),
        Some(_) => goc,
    }
}

/// {phiên Bước 1 mới nhất của một TDP: TDP} của một địa bàn — dict giữ thứ tự chèn.
#[derive(Default, Clone)]
struct PhienB1 {
    ds: Vec<(String, Option<String>)>,
}

impl PhienB1 {
    fn get(&self, p: &str) -> Option<&Option<String>> {
        self.ds.iter().find(|(k, _)| k == p).map(|(_, v)| v)
    }

    fn len(&self) -> usize {
        self.ds.len()
    }

    fn dat(&mut self, p: String, tdp: Option<String>) {
        match self.ds.iter_mut().find(|(k, _)| *k == p) {
            Some(x) => x.1 = tdp,
            None => self.ds.push((p, tdp)),
        }
    }
}

/// Chỗ và tên của các Google Sheet cố định (`sheet_mong_muon`).
#[derive(Default)]
pub struct SheetMongMuon {
    xa: HashMap<i64, String>,
    /// (khóa thuộc tính, id địa bàn) → (tên đúng, mọi tên máy chủ từng đặt)
    ten: HashMap<(String, i64), (String, HashSet<String>)>,
}

pub struct DuLieu {
    pub cay: Cay,
    sheet: SheetMongMuon,
}

fn khong_doc(_: sqlx::Error) -> String {
    "đọc CSDL hỏng / dữ liệu dạng lạ".into()
}

async fn hang(kn: &mut PgConnection, sql: &'static str) -> Result<Vec<sqlx::postgres::PgRow>, String> {
    sqlx::query(sql).fetch_all(&mut *kn).await.map_err(khong_doc)
}

fn s(r: &sqlx::postgres::PgRow, i: usize) -> Result<String, String> {
    r.try_get::<String, _>(i).map_err(khong_doc)
}

fn o(r: &sqlx::postgres::PgRow, i: usize) -> Result<Option<String>, String> {
    r.try_get::<Option<String>, _>(i).map_err(khong_doc)
}

fn n(r: &sqlx::postgres::PgRow, i: usize) -> Result<i64, String> {
    r.try_get::<i64, _>(i).map_err(khong_doc)
}

async fn phien_phan_loai(kn: &mut PgConnection) -> Result<HashMap<i64, PhienB1>, String> {
    let mut out: HashMap<i64, PhienB1> = HashMap::new();
    for r in hang(
        kn,
        "select distinct dia_ban_id::bigint, phien, tdp from phan_loai_thua order by 1, 2, 3",
    )
    .await?
    {
        if let Some(p) = o(&r, 1)?.filter(|p| !p.is_empty()) {
            out.entry(n(&r, 0)?).or_default().dat(p, o(&r, 2)?);
        }
    }
    Ok(out)
}

fn cho_tep_dia_ban(duong: &[String], phien_b1: &PhienB1) -> Duong {
    let v = |x: &[&str]| -> Duong { x.iter().map(|s| s.to_string()).collect() };
    let noi = |dau: Duong, sau: &[String]| -> Duong { dau.into_iter().chain(sau.iter().cloned()).collect() };
    let la_xlsx = |t: &str| t.to_lowercase().ends_with(".xlsx");
    if !duong.iter().any(|k| k.starts_with("_cu_")) {
        let dau2: Vec<&str> = duong.iter().take(2).map(String::as_str).collect();
        if dau2 == ["dau_vao", "excel"] && duong.len() > 2 {
            return noi(v(&[DAU_VAO, "Excel tổ dân phố"]), &duong[2..]);
        }
        if dau2 == ["dau_vao", "ban_do"] && duong.len() > 2 {
            return noi(v(&[DAU_VAO, "Bản đồ địa chính (.dgn)"]), &duong[2..]);
        }
        if duong[0] == "dot"
            && duong.len() > 3
            && duong[2] == "phan_loai"
            && phien_b1.get(&duong[1]).is_some()
            && (if duong.len() == 4 {
                la_xlsx(&duong[3])
            } else {
                duong[3] == cau_hinh::duong_dan::PHAN_LOAI_THEO_THON || duong[3] == cau_hinh::duong_dan::PHAN_LOAI_THEO_THON_CU
            })
        {
            let mut dau = v(&[PHAN_LOAI]);
            if phien_b1.len() > 1 {
                let tdp = phien_b1.get(&duong[1]).cloned().flatten().filter(|t| !t.is_empty());
                dau.push(tdp.unwrap_or_else(|| duong[1].clone()));
            }
            return noi(dau, &duong[3..]);
        }
        if duong[0] == "bao_cao_ngay" && duong.len() == 2 && la_xlsx(&duong[1]) {
            return v(&[BAO_CAO, "Báo cáo ngày", &duong[1]]);
        }
    }
    noi(v(&[LUU_TRU]), duong)
}

fn tach(duong: &str) -> Duong {
    duong.split('/').map(str::to_string).collect()
}

/// Cấp xã của địa bàn từ các cột của câu `bao_cao` — như `sheet::so_theo_doi::xa_cua` / `cap_dia_ban.commune_level`:
/// Địa chỉ 2 cấp của địa bàn (object) → bảng có sẵn (config.ADDRESS_2_LEVEL: chỉ Xã Cẩm Lý) → ''.
fn cap_cua(ma: &str, co_dia_chi_2_cap: bool, xa_moi: Option<&str>) -> &'static str {
    let xa_moi = match (co_dia_chi_2_cap, xa_moi) {
        (true, x) => x.unwrap_or_default(),
        (false, _) if ma == "bac_ninh/cam_ly" => "Xã Cẩm Lý",
        _ => "",
    };
    cau_hinh::khai_bao::cap_dau(xa_moi, &cau_hinh::khai_bao::CAP_XA)
}

/// Tên thư mục báo cáo không phiên theo cấp địa bàn (#1677): "Cả xã" / "Cả phường" / "Cả đặc khu" — xã và chưa biết
/// cấp giữ "Cả xã". Bản Python: `muc_luc_drive.whole_commune_folder`.
fn ten_ca_xa(cap_xa: &str) -> String {
    let w = loi::thon::chu_ca_xa(cap_xa);
    format!("C{}", &w[1..])
}

/// `cay_mong_muon` + `sheet_mong_muon` (cùng câu SQL, mã số đọc qua `::bigint`). Dữ liệu dạng lạ → lý do nhường.
pub async fn doc_csdl(kn: &mut PgConnection) -> Result<DuLieu, String> {
    let mut cay = Cay::default();
    let mut cac_thon: HashMap<i64, Vec<Option<String>>> = HashMap::new();
    for r in hang(
        kn,
        "select dia_ban_id::bigint, ten from thon union select distinct dia_ban_id::bigint, don_vi from ho_so_quet order by 1, 2",
    )
    .await?
    {
        cac_thon.entry(n(&r, 0)?).or_default().push(o(&r, 1)?);
    }
    let mut nho: HashMap<(i64, String), String> = HashMap::new();
    let mut thon_cua = |db_id: i64, phien: &str, don_vi: [Option<String>; 2]| -> Result<String, String> {
        if let Some(t) = nho.get(&(db_id, phien.to_string())) {
            return Ok(t.clone());
        }
        let mut dv = don_vi
            .iter()
            .flatten()
            .find(|d| !loi::py::cat(d).is_empty())
            .map(|d| loi::chu::ten_don_vi(d))
            .unwrap_or_default();
        if dv.is_empty() {
            let ddk = phien.starts_with(cau_hinh::phien::PHIEN_DDK_TIEN_TO);
            dv = phien.to_string();
            for t in cac_thon.get(&db_id).map(Vec::as_slice).unwrap_or_default() {
                let Some(t) = t else {
                    return Err("tên thôn trống trong CSDL".into());
                };
                if !loi::chu::loi_don_vi(t).is_empty() {
                    continue;
                }
                let ma = if ddk {
                    cau_hinh::phien::phien_ddk_cua(t)
                } else {
                    cau_hinh::phien::phien_ocr_cua(t)
                };
                if ma.map_err(|_| "mã phiên của thôn lỗi".to_string())? == phien {
                    dv = t.clone();
                    break;
                }
            }
        }
        nho.insert((db_id, phien.to_string()), dv.clone());
        Ok(dv)
    };

    let mut da_co: HashMap<(String, String), HashSet<String>> = HashMap::new();
    let mut ho_so_cua: HashMap<(String, String), (String, String)> = HashMap::new();
    let mut ten_ma: HashMap<((String, String), String), String> = HashMap::new();
    for r in hang(
        kn,
        "select d.ten_xa, d.id::bigint, p.ma, p.manifest ->> 'don_vi', p.tong_ket ->> 'don_vi', h.ma, x.ten, t.sha256 from ho_so_tep x
          join ho_so h on h.id = x.ho_so_id join phien_ocr p on p.id = h.phien_ocr_id join dia_ban d on d.id = p.dia_ban_id
          join tep t on t.id = x.tep_id order by x.id",
    )
    .await?
    {
        let (xa, db_id, phien, ma, ten_tep, sha) = (s(&r, 0)?, n(&r, 1)?, s(&r, 2)?, s(&r, 5)?, s(&r, 6)?, s(&r, 7)?);
        let thon = thon_cua(db_id, &phien, [o(&r, 3)?, o(&r, 4)?])?;
        if phien.starts_with(cau_hinh::phien::PHIEN_DDK_TIEN_TO) {
            let k = (xa.clone(), loi::ma::khoa_ma_ho_so(&ma));
            let tap = da_co.entry(k.clone()).or_default();
            if tap.contains(&sha) {
                continue;
            }
            tap.insert(sha.clone());
            ho_so_cua.insert((xa.clone(), sha.clone()), k.clone());
            let ma_tm = ten_ma.entry((k, thon.clone())).or_insert(ma).clone();
            them(&mut cay, &[xa, XU_LY.into(), DON.into(), thon, ma_tm, ten_tep], &sha);
        } else {
            them(&mut cay, &[xa, XU_LY.into(), GCN.into(), thon, ma, ten_tep], &sha);
        }
    }
    for r in hang(
        kn,
        "select d.ten_xa, n.thon, n.ma, a.sha256, b.sha256 from don_dkdd n join dia_ban d on d.id = n.dia_ban_id
          left join tep a on a.id = n.tep_don_id left join tep b on b.id = n.tep_cccd_id where n.trang_thai <> 'huy' order by n.id",
    )
    .await?
    {
        let (xa, thon, ma, don, cccd) = (s(&r, 0)?, o(&r, 1)?, s(&r, 2)?, o(&r, 3)?, o(&r, 4)?);
        let k = (xa.clone(), loi::ma::khoa_ma_ho_so(&ma));
        let mut hien = da_co.entry(k.clone()).or_default().clone();
        if let Some(k2) = don.as_ref().and_then(|d| ho_so_cua.get(&(xa.clone(), d.clone())))
            && let Some(tap) = da_co.get(k2)
        {
            hien.extend(tap.iter().cloned());
        }
        for (sha, duoi) in [(don, "GCN"), (cccd, "GT")] {
            let Some(sha) = sha.filter(|x| !x.is_empty() && !hien.contains(x)) else {
                continue;
            };
            let Some(thon) = thon.clone() else {
                return Err("thôn của đơn trống".into());
            };
            da_co.entry(k.clone()).or_default().insert(sha.clone());
            let ma_tm = ten_ma
                .entry((k.clone(), loi::chu::ten_don_vi(&thon)))
                .or_insert_with(|| ma.clone())
                .clone();
            them(
                &mut cay,
                &[xa.clone(), XU_LY.into(), DON.into(), thon, ma_tm, format!("{ma} - {duoi}.pdf")],
                &sha,
            );
        }
    }
    for r in hang(
        kn,
        "select d.ten_xa, q.loai, q.don_vi, q.duong, t.sha256 from ho_so_quet q join dia_ban d on d.id = q.dia_ban_id
          join tep t on t.id = q.tep_id order by q.id",
    )
    .await?
    {
        let (xa, loai, don_vi, duong, sha) = (s(&r, 0)?, o(&r, 1)?, o(&r, 2)?, s(&r, 3)?, s(&r, 4)?);
        let scan = if loai.as_deref() == Some("gcn") {
            "Scan GCN-GT"
        } else {
            "Scan đơn ĐKĐĐ"
        };
        let mut d = vec![xa, DAU_VAO.into(), scan.into(), don_vi.unwrap_or_default()];
        d.extend(tach(&duong));
        them(&mut cay, &d, &sha);
    }
    for r in hang(
        kn,
        "select d.ten_xa, d.id::bigint, p.ma, p.manifest ->> 'don_vi', p.tong_ket ->> 'don_vi', b.ten, t.sha256, d.ma,
                coalesce(jsonb_typeof(d.cau_hinh -> 'dia_chi_2_cap') = 'object', false),
                d.cau_hinh -> 'dia_chi_2_cap' ->> 'xa_moi' from bao_cao b
          join dia_ban d on d.id = b.dia_ban_id left join phien_ocr p on p.id = b.phien_ocr_id join tep t on t.id = b.tep_id order by b.id",
    )
    .await?
    {
        let (xa, db_id, phien, ten_tep, sha) = (s(&r, 0)?, n(&r, 1)?, o(&r, 2)?, s(&r, 5)?, s(&r, 6)?);
        let mut d = vec![xa, BAO_CAO.into()];
        match phien.filter(|p| !p.is_empty()) {
            Some(p) => {
                d.push("Bước 5".into());
                d.push(thon_cua(db_id, &p, [o(&r, 3)?, o(&r, 4)?])?);
            }
            None => {
                let co_dia_chi: bool = r.try_get(8).map_err(khong_doc)?;
                d.push(ten_ca_xa(cap_cua(&s(&r, 7)?, co_dia_chi, o(&r, 9)?.as_deref())));
            }
        }
        d.push(ten_tep);
        them(&mut cay, &d, &sha);
    }
    let phien_b1 = phien_phan_loai(kn).await?;
    let rong = PhienB1::default();
    for r in hang(
        kn,
        "select d.ten_xa, d.id::bigint, f.duong, t.sha256 from tep_dia_ban f join dia_ban d on d.id = f.dia_ban_id join tep t on t.id = f.tep_id
         order by f.id",
    )
    .await?
    {
        let (xa, db_id, duong, sha) = (s(&r, 0)?, n(&r, 1)?, s(&r, 2)?, s(&r, 3)?);
        let mut d = vec![xa];
        d.extend(cho_tep_dia_ban(&tach(&duong), phien_b1.get(&db_id).unwrap_or(&rong)));
        them(&mut cay, &d, &sha);
    }

    // sheet_mong_muon
    let mut xa: HashMap<i64, String> = HashMap::new();
    for r in hang(kn, "select id::bigint, ten_xa from dia_ban").await? {
        xa.insert(n(&r, 0)?, s(&r, 1)?);
    }
    let mut phien: HashSet<(i64, String)> = phien_b1
        .iter()
        .flat_map(|(d, tdp)| tdp.ds.iter().map(|(p, _)| (*d, p.clone())))
        .collect();
    for r in hang(
        kn,
        "select distinct dia_ban_id::bigint, split_part(duong, '/', 2) from tep_dia_ban where duong like 'dot/%/phan_loai/%'",
    )
    .await?
    {
        phien.insert((n(&r, 0)?, s(&r, 1)?));
    }
    let mut ten_sheet = HashMap::new();
    for (d, p) in phien {
        let tdp = phien_b1.get(&d).unwrap_or(&rong);
        let ten_xa = xa.get(&d).ok_or("địa bàn của tệp không có trong dia_ban")?;
        let goc = ten_pl(ten_xa, "", tdp);
        let mut tu_dat: HashSet<String> = HashSet::from([goc.clone(), format!("{goc} — {p}")]);
        for (_, t) in &tdp.ds {
            tu_dat.insert(format!("{goc} — {}", t.as_deref().unwrap_or("None")));
        }
        ten_sheet.insert((khoa_pl(&p), d), (ten_pl(ten_xa, &p, tdp), tu_dat));
    }
    Ok(DuLieu {
        cay,
        sheet: SheetMongMuon { xa, ten: ten_sheet },
    })
}

// ------------------------------------------------------------------------------------------------------------ cây trên Drive
fn cha(f: &Value) -> Option<String> {
    cac_cha(f).into_iter().next()
}

fn thuoc_tinh(f: &Value) -> Map<String, Value> {
    match f.get("properties") {
        Some(Value::Object(m)) => m.clone(),
        _ => Map::new(),
    }
}

fn tt_chu(p: &Map<String, Value>, k: &str) -> Option<String> {
    p.get(k).and_then(Value::as_str).filter(|v| !v.is_empty()).map(str::to_string)
}

/// `khuc_cua`: dấu tên máy chủ đặt cho thư mục.
fn khuc_cua(f: &Value, goc: Option<&str>) -> String {
    let p = thuoc_tinh(f);
    tt_chu(&p, "khuc")
        .or_else(|| if cha(f).as_deref() == goc { tt_chu(&p, "khoa") } else { None })
        .unwrap_or_else(|| khuc(chu(f, "name")))
}

fn dich_cua(f: &Value) -> Option<String> {
    f.get("shortcutDetails")
        .and_then(|d| d.get("targetId"))
        .and_then(Value::as_str)
        .map(str::to_string)
}

/// dict id → file giữ thứ tự chèn, bỏ được phần tử.
#[derive(Default, Clone)]
struct DsFile {
    thu_tu: Vec<String>,
    map: HashMap<String, Value>,
}

impl DsFile {
    fn them(&mut self, f: Value) {
        let id = chu(&f, "id").to_string();
        if self.map.insert(id.clone(), f).is_none() {
            self.thu_tu.push(id);
        }
    }

    fn co(&self, id: &str) -> bool {
        self.map.contains_key(id)
    }

    fn lay(&self, id: &str) -> Option<&Value> {
        self.map.get(id)
    }

    fn bo(&mut self, id: &str) -> Option<Value> {
        self.map.remove(id)
    }

    fn cac(&self) -> impl Iterator<Item = (&String, &Value)> {
        self.thu_tu.iter().filter_map(|i| self.map.get(i).map(|f| (i, f)))
    }
}

/// `_ghep_thu_muc` → {đường dẫn: id thư mục đang có} (đường dẫn rỗng = gốc, có thể None).
fn ghep_thu_muc(
    goc: Option<&str>,
    tm: &DsFile,
    loi_tat: &[(Option<String>, String, Option<String>)],
    la_mong_muon: &[(Duong, String, String)],
    can_tm: &[Duong],
) -> HashMap<Duong, Option<String>> {
    let khuc_tm: HashMap<&String, String> = tm.cac().map(|(i, f)| (i, khuc_cua(f, goc))).collect();
    let mut con_co: HashMap<(Option<String>, String), Vec<String>> = HashMap::new();
    for (i, f) in tm.cac() {
        con_co.entry((cha(f), khuc_tm[i].clone())).or_default().push(i.clone());
    }
    let mut con_can: HashMap<Duong, Vec<Duong>> = HashMap::new();
    for d in can_tm {
        con_can.entry(d[..d.len() - 1].to_vec()).or_default().push(d.clone());
    }

    let mut theo_dich: HashMap<(Option<String>, String), Vec<Option<String>>> = HashMap::new();
    let mut co_trong: HashMap<String, i64> = HashMap::new();
    for (c, t, d) in loi_tat {
        theo_dich.entry((d.clone(), t.clone())).or_default().push(c.clone());
        let mut da_qua: HashSet<String> = HashSet::new();
        let mut c = c.clone();
        while let Some(x) = c.clone().filter(|x| tm.co(x) && !da_qua.contains(x)) {
            da_qua.insert(x.clone());
            *co_trong.entry(x.clone()).or_default() += 1;
            c = tm.lay(&x).and_then(cha);
        }
    }
    let mut phieu: Vec<((Duong, String), i64)> = Vec::new();
    let mut vi_tri_phieu: HashMap<(Duong, String), usize> = HashMap::new();
    for (d, t, dich) in la_mong_muon {
        for e in theo_dich.get(&(Some(dich.clone()), t.clone())).cloned().unwrap_or_default() {
            let (mut dd, mut e) = (d.clone(), e);
            while let Some(x) = e.clone().filter(|x| !dd.is_empty() && tm.co(x)) {
                let k = (dd.clone(), x.clone());
                match vi_tri_phieu.get(&k) {
                    Some(&i) => phieu[i].1 += 1,
                    None => {
                        vi_tri_phieu.insert(k.clone(), phieu.len());
                        phieu.push((k, 1));
                    }
                }
                if dd.last().map(|s| khuc(s)) != khuc_tm.get(&x).cloned() {
                    break;
                }
                dd.pop();
                e = tm.lay(&x).and_then(cha);
            }
        }
    }

    let mut gan: HashMap<Duong, Option<String>> = HashMap::from([(Vec::new(), goc.map(str::to_string))]);
    let mut dung: HashSet<String> = HashSet::new();
    let di_xuong = |d: Duong, gan: &mut HashMap<Duong, Option<String>>, dung: &mut HashSet<String>| {
        let mut cho = vec![d];
        while let Some(p) = cho.pop() {
            for c in con_can.get(&p).cloned().unwrap_or_default() {
                let i = if gan.contains_key(&c) {
                    None
                } else {
                    let cha_p = gan.get(&p).cloned().flatten();
                    let k = (cha_p, khuc(c.last().map(String::as_str).unwrap_or_default()));
                    con_co.get(&k).and_then(|ds| ds.iter().find(|i| !dung.contains(*i)).cloned())
                };
                if let Some(i) = i {
                    gan.insert(c.clone(), Some(i.clone()));
                    dung.insert(i);
                    cho.push(c);
                }
            }
        }
    };
    di_xuong(Vec::new(), &mut gan, &mut dung);
    let mut theo_sau: HashMap<usize, Vec<(i64, Duong, String)>> = HashMap::new();
    for ((d, e), n) in phieu {
        if n * 2 >= co_trong.get(&e).copied().unwrap_or(0) {
            theo_sau.entry(d.len()).or_default().push((-n, d, e));
        }
    }
    let mut cac_sau: Vec<usize> = theo_sau.keys().copied().collect();
    cac_sau.sort_unstable();
    for sau in cac_sau {
        let mut ds = theo_sau.remove(&sau).unwrap_or_default();
        ds.sort();
        for (_, d, e) in ds {
            if !gan.contains_key(&d) && !dung.contains(&e) {
                gan.insert(d.clone(), Some(e.clone()));
                dung.insert(e);
                di_xuong(d, &mut gan, &mut dung);
            }
        }
    }
    gan
}

// ------------------------------------------------------------------------------------------------------------ đồng bộ
#[derive(Default)]
struct Dem {
    thu_muc_moi: i64,
    loi_tat_moi: i64,
    thu_muc_doi: i64,
    loi_tat_doi: i64,
    sheet_doi: i64,
    bo_vao_thung_rac: i64,
    lenh_ghi: i64,
    loi: Vec<String>,
}

impl Dem {
    fn cong(&mut self, loai: &str) {
        match loai {
            "thu_muc_moi" => self.thu_muc_moi += 1,
            "loi_tat_moi" => self.loi_tat_moi += 1,
            "thu_muc_doi" => self.thu_muc_doi += 1,
            "loi_tat_doi" => self.loi_tat_doi += 1,
            "sheet_doi" => self.sheet_doi += 1,
            _ => {}
        }
    }
}

/// Lệnh ghi Drive của một lượt (`ghi` / `doi` của bản Python): đếm, chế độ thử không gọi, nhớ thư mục cha sau mỗi lần dời.
struct Ghi<'a, T: NguonToken> {
    dr: &'a Drive<T>,
    thu: bool,
    dem: Mutex<Dem>,
    cha_that: Mutex<HashMap<String, Option<String>>>,
    so_gia: Mutex<u64>,
}

impl<T: NguonToken> Ghi<'_, T> {
    fn dem_lenh(&self) {
        if let Ok(mut d) = self.dem.lock() {
            d.lenh_ghi += 1;
        }
    }

    fn id_gia(&self) -> String {
        let n = match self.so_gia.lock() {
            Ok(mut g) => {
                *g += 1;
                *g
            }
            Err(_) => 0,
        };
        format!("\u{0}thu{n}")
    }

    async fn tao(&self, meta: Value) -> Result<String, google::LoiDrive> {
        self.dem_lenh();
        if self.thu {
            return Ok(self.id_gia());
        }
        Ok(chu(&self.dr.tao(&meta, "id").await?, "id").to_string())
    }

    async fn sua(&self, id: &str, meta: Value, them: Option<&str>, bo: Option<&str>) -> Result<(), google::LoiDrive> {
        self.dem_lenh();
        if self.thu {
            return Ok(());
        }
        self.dr.sua(id, &meta, them, bo, "id").await.map(|_| ())
    }

    async fn vao_thung_rac(&self, id: &str) -> Result<(), google::LoiDrive> {
        self.dem_lenh();
        if self.thu {
            return Ok(());
        }
        self.dr.vao_thung_rac(id).await.map(|_| ())
    }

    fn cha_cua(&self, id: &str) -> Option<String> {
        self.cha_that.lock().ok().and_then(|m| m.get(id).cloned().flatten())
    }

    /// Dời (đổi thư mục cha) và / hoặc đổi tên tại chỗ.
    async fn doi(&self, f: &Value, cha: &str, meta: Value) -> Result<(), google::LoiDrive> {
        let cac = cac_cha(f);
        let bo_cha: Vec<&str> = cac.iter().map(String::as_str).filter(|p| *p != cha).collect();
        let them = if cac.iter().any(|p| p == cha) { None } else { Some(cha) };
        let bo = bo_cha.join(",");
        self.sua(chu(f, "id"), meta, them, (!bo.is_empty()).then_some(bo.as_str())).await?;
        if let Ok(mut m) = self.cha_that.lock() {
            m.insert(chu(f, "id").to_string(), Some(cha.to_string()));
        }
        Ok(())
    }

    fn ghi_loi(&self, e: google::LoiDrive) {
        if let Ok(mut d) = self.dem.lock()
            && d.loi.len() < LOI_TOI_DA
        {
            d.loi.push(format!("{}: {e}", e.ten()));
        }
    }

    /// `chay`: `ham` trên từng việc, 6 việc một lúc, kết quả theo thứ tự việc; lỗi ghi vào `loi`, việc khác vẫn chạy.
    async fn chay<V, R, F, Fut>(&self, viec: Vec<V>, ham: F) -> Vec<R>
    where
        F: Fn(V) -> Fut,
        Fut: std::future::Future<Output = Result<Option<R>, google::LoiDrive>>,
    {
        let kq: Vec<Result<Option<R>, google::LoiDrive>> = stream::iter(viec).map(ham).buffered(SO_LUONG).collect().await;
        let mut out = Vec::new();
        for k in kq {
            match k {
                Ok(Some(r)) => out.push(r),
                Ok(None) => {}
                Err(e) => self.ghi_loi(e),
            }
        }
        out
    }
}

fn meta_thu_muc(ten_tm: &str, cha: &str, them: &[(String, String)]) -> Value {
    let mut p = Map::new();
    p.insert(THUOC_TINH.into(), "1".into());
    p.insert("khuc".into(), khuc(ten_tm).into());
    for (k, v) in them {
        p.insert(k.clone(), v.clone().into());
    }
    json!({"name": ten_tm, "mimeType": MIME_THU_MUC, "parents": [cha], "properties": p})
}

/// Một Sheet: (file, id địa bàn được dời về Bảng theo dõi | None, tên mới | None).
type SheetCo = (Value, Option<i64>, Option<String>);

async fn cac_sheet<T: NguonToken>(dr: &Drive<T>, sheet: &SheetMongMuon, duoc_doi: &HashSet<Option<String>>) -> Result<Vec<SheetCo>, Dung> {
    let mut out = Vec::new();
    for f in dr
        .files_list(
            &format!("mimeType = '{MIME_SHEET}' and trashed = false"),
            "id,name,parents,properties",
            Some("createdTime"),
        )
        .await?
    {
        let p = thuoc_tinh(&f);
        let khop: Vec<(&String, &str)> = p
            .iter()
            .filter_map(|(k, v)| v.as_str().map(|v| (k, v)))
            .filter(|(k, v)| loi::py::isdigit(v) && (KHOA_SHEET.contains(&k.as_str()) || k.starts_with("banin_pl_")))
            .collect();
        if khop.len() > 1 || khop.iter().any(|(_, v)| !v.bytes().all(|b| b.is_ascii_digit())) {
            return Err(Dung::Nhuong("Sheet mang nhiều thuộc tính địa bàn / số dạng lạ".into()));
        }
        let (k, v) = khop.first().map_or((String::new(), "0"), |(k, v)| ((*k).clone(), *v));
        let db = v.parse::<i64>().ok().filter(|d| sheet.xa.contains_key(d));
        let (dung, tu_dat) = match db.and_then(|d| sheet.ten.get(&(k, d))) {
            Some((d, t)) => (Some(d.clone()), t.clone()),
            None => (None, HashSet::new()),
        };
        let c = cha(&f);
        let db_doi = if c.is_none() || duoc_doi.contains(&c) { db } else { None };
        let ten_f = chu(&f, "name").to_string();
        let ten_moi = dung.filter(|d| tu_dat.contains(&ten_f) && ten_f != *d);
        out.push((f, db_doi, ten_moi));
    }
    Ok(out)
}

/// `dong_bo_muc_luc` → dict số liệu.
pub async fn dong_bo_muc_luc<T: NguonToken>(dr: &Drive<T>, kho: &Kho, du_lieu: &DuLieu, thu: bool) -> Result<Tu, Dung> {
    let (cay, sheet) = (&du_lieu.cay, &du_lieu.sheet);
    let mut dich: Vec<(Duong, String)> = Vec::new();
    for (d, sha) in &cay.ds {
        if !crate::kho::la_sha(sha) {
            return Err(Dung::Nhuong("sha256 trong CSDL dạng lạ".into()));
        }
        match kho.id_drive(sha) {
            Ok(Some(id)) => dich.push((d.clone(), id)),
            Ok(None) => {}
            Err(_) => return Err(Dung::Nhuong("dấu Drive đọc hỏng".into())),
        }
    }
    let ket_qua = |dem: Dem| {
        let mut kq = Tu::default();
        kq.dat("muc", cay.ds.len());
        kq.dat("chua_len_drive", cay.ds.len() - dich.len());
        kq.dat("thu_muc_moi", dem.thu_muc_moi);
        kq.dat("loi_tat_moi", dem.loi_tat_moi);
        kq.dat("thu_muc_doi", dem.thu_muc_doi);
        kq.dat("loi_tat_doi", dem.loi_tat_doi);
        kq.dat("sheet_doi", dem.sheet_doi);
        kq.dat("bo_vao_thung_rac", dem.bo_vao_thung_rac);
        kq.dat("lenh_ghi", dem.lenh_ghi);
        kq.dat("loi", J::Ds(dem.loi.into_iter().map(J::Chu).collect()));
        if thu {
            kq.dat("thu", true);
        }
        kq
    };
    if !cay.ds.is_empty() && dich.is_empty() {
        let dem = Dem {
            loi: vec!["chưa tệp nào có dấu đã lên Drive (dựng lại máy chủ thì chạy danh-dau-lai trước) — không đổi gì".into()],
            ..Dem::default()
        };
        return Ok(ket_qua(dem));
    }

    // ---- đang có gì
    let g = dr
        .files_list(
            &format!("mimeType = '{MIME_THU_MUC}' and trashed = false and properties has {{ key='{THUOC_TINH}' and value='goc' }}"),
            "id,name",
            Some("createdTime"),
        )
        .await?
        .into_iter()
        .next();
    let goc_cu: Option<String> = g.as_ref().map(|g| chu(g, "id").to_string());
    let co = dr
        .files_list(
            &format!("properties has {{ key='{THUOC_TINH}' and value='1' }} and trashed = false"),
            "id,name,mimeType,parents,properties,shortcutDetails",
            Some("createdTime"),
        )
        .await?;
    let (mut tm, mut lt) = (DsFile::default(), DsFile::default());
    for f in &co {
        match chu(f, "mimeType") {
            MIME_THU_MUC => tm.them(f.clone()),
            MIME_LOI_TAT => lt.them(f.clone()),
            _ => {}
        }
    }
    let tm_cu: Vec<String> = dr
        .files_list(
            &format!("mimeType = '{MIME_THU_MUC}' and trashed = false and properties has {{ key='{KHOA_THU_MUC_CU}' and value='1' }}"),
            "id",
            None,
        )
        .await?
        .iter()
        .map(|f| chu(f, "id").to_string())
        .collect();
    let mut duoc_doi: HashSet<Option<String>> = HashSet::from([goc_cu.clone()]);
    duoc_doi.extend(tm.thu_tu.iter().cloned().map(Some));
    duoc_doi.extend(tm_cu.into_iter().map(Some));
    let sheets = cac_sheet(dr, sheet, &duoc_doi).await?;

    // ---- cần có gì, dùng lại thư mục nào
    let cho_sheet = |db: i64| -> Duong { vec![ten(sheet.xa.get(&db).map(String::as_str).unwrap_or_default()), BANG.into()] };
    let mut bang: HashMap<Duong, i64> = HashMap::new();
    for (_, db, _) in &sheets {
        if let Some(db) = db {
            bang.insert(cho_sheet(*db), *db);
        }
    }
    let mut can: HashSet<Duong> = HashSet::new();
    for (d, _) in &dich {
        for i in 1..d.len() {
            can.insert(d[..i].to_vec());
        }
    }
    for d in bang.keys() {
        for i in [1, 2] {
            can.insert(d[..i].to_vec());
        }
    }
    let mut can_tm: Vec<Duong> = can.into_iter().collect();
    can_tm.sort_by(|a, b| (a.len(), a).cmp(&(b.len(), b)));
    let mut cha_that: HashMap<String, Option<String>> = HashMap::new();
    for f in co.iter().chain(sheets.iter().map(|s| &s.0)) {
        cha_that.insert(chu(f, "id").to_string(), cha(f));
    }
    let mut loi_tat: Vec<(Option<String>, String, Option<String>)> =
        lt.cac().map(|(_, f)| (cha(f), chu(f, "name").to_string(), dich_cua(f))).collect();
    loi_tat.extend(
        sheets
            .iter()
            .map(|(f, _, _)| (cha(f), String::new(), Some(chu(f, "id").to_string()))),
    );
    let mut la_mong_muon: Vec<(Duong, String, String)> = dich
        .iter()
        .map(|(d, fid)| (d[..d.len() - 1].to_vec(), d[d.len() - 1].clone(), fid.clone()))
        .collect();
    la_mong_muon.extend(
        sheets
            .iter()
            .filter_map(|(f, db, _)| db.map(|db| (cho_sheet(db), String::new(), chu(f, "id").to_string()))),
    );
    let gan = ghep_thu_muc(goc_cu.as_deref(), &tm, &loi_tat, &la_mong_muon, &can_tm);

    // ---- ghi
    let gh = Ghi {
        dr,
        thu,
        dem: Mutex::new(Dem::default()),
        cha_that: Mutex::new(cha_that),
        so_gia: Mutex::new(0),
    };
    let goc = match (&g, &goc_cu) {
        (Some(g), Some(id)) => {
            if chu(g, "name") == TEN_GOC_CU {
                gh.sua(id, json!({"name": TEN_GOC}), None, None).await?;
            }
            id.clone()
        }
        _ => {
            gh.tao(json!({"name": TEN_GOC, "mimeType": MIME_THU_MUC, "properties": {THUOC_TINH: "goc"}}))
                .await?
        }
    };
    let mut thu_muc: HashMap<Duong, String> = HashMap::from([(Vec::new(), goc)]);
    let mut cac_sau: Vec<usize> = can_tm.iter().map(Vec::len).collect();
    cac_sau.dedup();
    for sau in cac_sau {
        let viec: Vec<Duong> = can_tm
            .iter()
            .filter(|d| d.len() == sau && thu_muc.contains_key(&d[..d.len() - 1]))
            .cloned()
            .collect();
        let (tm_r, thu_muc_r, gan_r, bang_r, gh_r) = (&tm, &thu_muc, &gan, &bang, &gh);
        let goc_cu_r = goc_cu.as_deref();
        let xong = gh
            .chay(viec, |d: Duong| async move {
                let cha_moi = thu_muc_r[&d[..d.len() - 1]].clone();
                let ten_tm = d[d.len() - 1].clone();
                let them: Vec<(String, String)> = bang_r
                    .get(&d)
                    .map(|db| vec![(KHOA_BANG.to_string(), db.to_string())])
                    .unwrap_or_default();
                let Some(i) = gan_r.get(&d).cloned().flatten() else {
                    let id = gh_r.tao(meta_thu_muc(&ten_tm, &cha_moi, &them)).await?;
                    return Ok(Some((d, id, Some("thu_muc_moi"))));
                };
                let Some(f) = tm_r.lay(&i) else {
                    return Ok(Some((d, i, None)));
                };
                let khac_ten = khuc_cua(f, goc_cu_r) != khuc(&ten_tm);
                let p = thuoc_tinh(f);
                let thieu = them.iter().any(|(k, v)| p.get(k).and_then(Value::as_str) != Some(v.as_str()));
                if gh_r.cha_cua(&i).as_deref() == Some(cha_moi.as_str()) && !khac_ten && !thieu {
                    return Ok(Some((d, i, None)));
                }
                let mut tt = Map::new();
                tt.insert("khuc".into(), khuc(&ten_tm).into());
                for (k, v) in &them {
                    tt.insert(k.clone(), v.clone().into());
                }
                let mut meta = Map::new();
                if khac_ten {
                    meta.insert("name".into(), ten_tm.clone().into());
                }
                meta.insert("properties".into(), Value::Object(tt));
                gh_r.doi(f, &cha_moi, Value::Object(meta)).await?;
                Ok(Some((d, i, Some("thu_muc_doi"))))
            })
            .await;
        for (d, i, loai) in xong {
            thu_muc.insert(d, i);
            if let Some(l) = loai
                && let Ok(mut dm) = gh.dem.lock()
            {
                dm.cong(l);
            }
        }
    }

    // lối tắt: đúng chỗ sẵn → cùng thư mục khác tên → nằm chỗ khác (cùng tên trước) → tạo mới
    let mut con_lai = lt.clone();
    let mut viec: Vec<(Duong, String, Option<Value>)> = Vec::new();
    let mut cho: Vec<(Duong, String)> = dich.clone();
    let khong = "\u{0}khong-co".to_string();
    let chua_gan = "\u{0}chua-gan".to_string();
    for lan in 0..4 {
        let khoa = |c: &str, d: &str, t: &str| -> Vec<String> {
            match lan {
                0 => vec![c.into(), d.into(), t.into()],
                1 => vec![c.into(), d.into()],
                2 => vec![d.into(), t.into()],
                _ => vec![d.into()],
            }
        };
        let mut theo: HashMap<Vec<String>, std::collections::VecDeque<String>> = HashMap::new();
        for (i, f) in con_lai.cac() {
            let c = cha(f).unwrap_or_else(|| khong.clone());
            let d = dich_cua(f).unwrap_or_else(|| khong.clone());
            theo.entry(khoa(&c, &d, chu(f, "name"))).or_default().push_back(i.clone());
        }
        let mut sau = Vec::new();
        for (duong, fid) in cho {
            let c = gan
                .get(&duong[..duong.len() - 1])
                .map(|x| x.clone().unwrap_or_else(|| khong.clone()))
                .unwrap_or_else(|| chua_gan.clone());
            let Some(i) = theo.get_mut(&khoa(&c, &fid, &duong[duong.len() - 1])).and_then(|q| q.pop_front()) else {
                sau.push((duong, fid));
                continue;
            };
            let f = con_lai.bo(&i);
            if lan > 0 {
                viec.push((duong, fid, f));
            }
        }
        cho = sau;
    }
    viec.extend(cho.into_iter().map(|(d, fid)| (d, fid, None)));

    let (thu_muc_r, gh_r) = (&thu_muc, &gh);
    let mut loai_xong = gh
        .chay(viec, |(duong, fid, f): (Duong, String, Option<Value>)| async move {
            let Some(cha_moi) = thu_muc_r.get(&duong[..duong.len() - 1]).cloned() else {
                return Ok(None);
            };
            let ten_lt = duong[duong.len() - 1].clone();
            if let Some(f) = f {
                let meta = if chu(&f, "name") != ten_lt {
                    json!({"name": ten_lt})
                } else {
                    json!({})
                };
                gh_r.doi(&f, &cha_moi, meta).await?;
                return Ok(Some("loi_tat_doi"));
            }
            gh_r.tao(json!({"name": ten_lt, "mimeType": MIME_LOI_TAT, "parents": [cha_moi],
                            "shortcutDetails": {"targetId": fid}, "properties": {THUOC_TINH: "1"}}))
                .await?;
            Ok(Some("loi_tat_moi"))
        })
        .await;
    let cho_sheet_r = &cho_sheet;
    loai_xong.extend(
        gh.chay(sheets.clone(), |(f, db, ten_moi): SheetCo| async move {
            let id = chu(&f, "id").to_string();
            let hien = gh_r.cha_cua(&id);
            let cha_moi = match db {
                None => hien.clone(),
                Some(db) => thu_muc_r.get(&cho_sheet_r(db)).cloned(),
            };
            let Some(cha_moi) = cha_moi else { return Ok(None) };
            if hien.as_deref() == Some(cha_moi.as_str()) && ten_moi.is_none() {
                return Ok(None);
            }
            let meta = match ten_moi {
                Some(t) => json!({"name": t}),
                None => json!({}),
            };
            gh_r.doi(&f, &cha_moi, meta).await?;
            Ok(Some("sheet_doi"))
        })
        .await,
    );
    if let Ok(mut dm) = gh.dem.lock() {
        for l in loai_xong {
            dm.cong(l);
        }
    }

    // bỏ: thư mục / lối tắt không còn cần; thư mục còn thứ phải giữ bên trong thì để lại
    let cha_that = gh.cha_that.lock().map(|m| m.clone()).unwrap_or_default();
    let mut giu: HashSet<String> = HashSet::new();
    let dau_giu = gan
        .values()
        .cloned()
        .chain(lt.thu_tu.iter().filter(|i| !con_lai.co(i)).cloned().map(Some))
        .chain(sheets.iter().map(|(f, _, _)| Some(chu(f, "id").to_string())));
    for i in dau_giu {
        let mut i = i;
        while let Some(x) = i.filter(|x| !giu.contains(x)) {
            giu.insert(x.clone());
            i = cha_that.get(&x).cloned().flatten();
        }
    }
    let bo_tm: HashSet<String> = tm.thu_tu.iter().filter(|i| !giu.contains(*i)).cloned().collect();
    let bo_lt: HashSet<String> = con_lai.cac().map(|(i, _)| i.clone()).collect();
    let trong_bo_tm = |i: &str| cha_that.get(i).cloned().flatten().is_some_and(|c| bo_tm.contains(&c));
    let mut bo: Vec<String> = bo_lt.iter().chain(bo_tm.iter()).filter(|i| !trong_bo_tm(i)).cloned().collect();
    bo.sort();
    let da_bo: HashSet<String> = gh
        .chay(bo, |i: String| async move {
            gh_r.vao_thung_rac(&i).await?;
            Ok(Some(i))
        })
        .await
        .into_iter()
        .collect();
    let mut so_bo = 0;
    for i in bo_tm.iter().chain(bo_lt.iter()) {
        let mut k = Some(i.clone());
        while let Some(x) = k.clone().filter(|x| !da_bo.contains(x)) {
            k = if trong_bo_tm(&x) {
                cha_that.get(&x).cloned().flatten()
            } else {
                None
            };
        }
        so_bo += i64::from(k.is_some());
    }
    let mut dem = gh.dem.into_inner().unwrap_or_default();
    dem.bo_vao_thung_rac += so_bo;
    Ok(ket_qua(dem))
}

/// `phan_loai_sheet.ten` với {phiên: TDP} dạng danh sách cặp.
pub(crate) fn ten_pl_pub(ten_xa: &str, dot: &str, tdp: &[(String, Option<String>)]) -> String {
    ten_pl(ten_xa, dot, &PhienB1 { ds: tdp.to_vec() })
}

/// Dùng ở `sheet` (`thu_muc_bang`).
pub(crate) fn khuc_cua_pub(f: &Value, goc: Option<&str>) -> String {
    khuc_cua(f, goc)
}

pub(crate) fn meta_thu_muc_pub(ten_tm: &str, cha: &str, them: &[(String, String)]) -> Value {
    meta_thu_muc(ten_tm, cha, them)
}

/// `_tim_goc`: thư mục gốc nhận ra bằng thuộc tính.
pub(crate) async fn tim_goc<T: NguonToken>(dr: &Drive<T>) -> Result<Option<Value>, google::LoiDrive> {
    Ok(dr
        .files_list(
            &format!("mimeType = '{MIME_THU_MUC}' and trashed = false and properties has {{ key='{THUOC_TINH}' and value='goc' }}"),
            "id,name",
            Some("createdTime"),
        )
        .await?
        .into_iter()
        .next())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(s: &str) -> Duong {
        s.split('/').map(String::from).collect()
    }

    #[test]
    fn them_trung_ten_va_ky_tu_la() {
        let mut cay = Cay::default();
        them(
            &mut cay,
            &d("Xã/Đơn ĐKĐĐ/Thôn  A /X/1 - GCN.pdf").into_iter().collect::<Vec<_>>(),
            "a",
        );
        // "X/1 - GCN.pdf" là MỘT khúc ở bản Python: dựng tay
        let mut cay = Cay::default();
        let k = |x: &str| vec!["Xã".to_string(), "Đơn ĐKĐĐ".into(), x.into(), "X/1 - GCN.pdf".into()];
        them(&mut cay, &k("Thôn  A "), "a");
        them(&mut cay, &k("Thôn A"), "b");
        them(&mut cay, &k("Thôn A"), "a");
        let ds: Vec<(String, String)> = cay.ds.iter().map(|(d, s)| (d.join("|"), s.clone())).collect();
        assert_eq!(
            ds,
            vec![
                ("Xã|Đơn ĐKĐĐ|Thôn A|X-1 - GCN.pdf".to_string(), "a".to_string()),
                ("Xã|Đơn ĐKĐĐ|Thôn A|X-1 - GCN (2).pdf".to_string(), "b".to_string()),
            ]
        );
        assert_eq!(ten(""), "_");
        assert_eq!(ten("  a  b "), "a b");
    }

    #[test]
    fn ten_sheet_phan_loai() {
        let mut tdp = PhienB1::default();
        assert_eq!(ten_pl("X", "", &tdp), "Danh sách phân loại — X");
        assert_eq!(ten_pl("X", "p1", &tdp), "Danh sách phân loại — X — p1");
        tdp.dat("p1".into(), Some("TDP A".into()));
        assert_eq!(ten_pl("X", "p1", &tdp), "Danh sách phân loại — X");
        tdp.dat("p2".into(), None);
        assert_eq!(ten_pl("X", "p1", &tdp), "Danh sách phân loại — X — TDP A");
        assert_eq!(ten_pl("X", "p2", &tdp), "Danh sách phân loại — X — p2");
        assert_eq!(khoa_pl("p1").len(), "banin_pl_".len() + 16);
    }

    #[test]
    fn cho_tep_dia_ban_nhu_python() {
        let mut b1 = PhienB1::default();
        b1.dat("p_moi".into(), Some("TDP A".into()));
        let c = |x: &str| cho_tep_dia_ban(&d(x), &b1).join("/");
        assert_eq!(c("dau_vao/excel/TDP A.xlsx"), "1. Đầu vào/Excel tổ dân phố/TDP A.xlsx");
        assert_eq!(
            c("dau_vao/ban_do/_cu_1/bo_x/to 1.dgn"),
            "9. Lưu trữ/dau_vao/ban_do/_cu_1/bo_x/to 1.dgn"
        );
        assert_eq!(
            c("dot/p_moi/phan_loai/PHAN_LOAI_DAT.xlsx"),
            "2. Phân loại (Bước 1)/PHAN_LOAI_DAT.xlsx"
        );
        assert_eq!(
            c("dot/p_moi/phan_loai/phan_loai.json"),
            "9. Lưu trữ/dot/p_moi/phan_loai/phan_loai.json"
        );
        assert_eq!(c("dot/p_moi/phan_loai/theo_thon/a.xlsx"), "2. Phân loại (Bước 1)/theo_thon/a.xlsx");
        assert_eq!(c("bao_cao_ngay/BAO_CAO.XLSX"), "4. Báo cáo/Báo cáo ngày/BAO_CAO.XLSX");
    }

    /// #1677: thư mục báo cáo không phiên theo cấp như bản Python — xã / chưa biết giữ "Cả xã".
    #[test]
    fn ten_ca_xa_theo_cap_nhu_python() {
        let ds = ["Xã", "Phường", "Đặc khu", ""];
        assert_eq!(ds.map(ten_ca_xa), ["Cả xã", "Cả phường", "Cả đặc khu", "Cả xã"]);
        // cấp từ Địa chỉ 2 cấp của địa bàn; không có object thì bảng có sẵn (chỉ Cẩm Lý), còn lại chưa biết
        assert_eq!(cap_cua("tinh_t/phuong_q", true, Some("Phường Q")), "Phường");
        assert_eq!(cap_cua("tinh_t/dac_khu_k", true, Some("Đặc khu K")), "Đặc khu");
        assert_eq!(cap_cua("tinh_t/xa_x", true, Some("Xã X")), "Xã");
        assert_eq!(cap_cua("tinh_t/xa_x", true, None), "");
        assert_eq!(cap_cua("bac_ninh/cam_ly", false, None), "Xã");
        assert_eq!(cap_cua("tinh_t/phuong_q", false, None), "");
    }

    /// #1677 cổng đổi tên: thư mục "Cả xã" đang chứa đúng các lối tắt cần có ở "Cả phường" thì được ghép cho đường
    /// dẫn mới (đổi tên tại chỗ ở `dong_bo_muc_luc`, giữ ID + lối tắt bên trong) thay vì tạo thư mục mới.
    #[test]
    fn ghep_thu_muc_doi_ten_ca_xa_thanh_ca_phuong() {
        let tm_json = |id: &str, ten_tm: &str, cha_id: &str| {
            json!({"id": id, "name": ten_tm, "mimeType": MIME_THU_MUC, "parents": [cha_id],
                   "properties": {THUOC_TINH: "1", "khuc": khuc(ten_tm)}})
        };
        let mut tm = DsFile::default();
        tm.them(tm_json("xa", "Phường Q", "goc"));
        tm.them(tm_json("bc", BAO_CAO, "xa"));
        tm.them(tm_json("ca", "Cả xã", "bc"));
        let can = vec![
            d("Phường Q"),
            d(&format!("Phường Q/{BAO_CAO}")),
            d(&format!("Phường Q/{BAO_CAO}/Cả phường")),
        ];
        let gan = ghep_thu_muc(
            Some("goc"),
            &tm,
            &[(Some("ca".into()), "Gom.xlsx".into(), Some("drive_gom".into()))],
            &[(can[2].clone(), "Gom.xlsx".into(), "drive_gom".into())],
            &can,
        );
        assert_eq!(gan.get(&can[2]).cloned().flatten().as_deref(), Some("ca"));
    }
}
