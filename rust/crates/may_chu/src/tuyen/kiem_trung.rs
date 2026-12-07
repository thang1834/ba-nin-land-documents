//! routers/kiem_trung.py + trung_tam/kiem_trung.py: kiểm trùng xuyên trang — một mã GCN / tờ–thửa / số CCCD → những nơi CÙNG địa bàn đã có
//! đúng khóa đó (Tiếp nhận, Nhập đơn, Rà soát OCR, Sổ theo dõi, Đã làm). GET ?ma=&to_thua= ở đây (tuyến đọc); POST thân JSON (có `cccd` thì
//! ghi một dòng nhật ký `tim_cccd`) ở `tuyen_ghi/kiem_trung.rs` — cả hai gọi [`tra_cuu`].
//!
//! Mỗi nhóm, mỗi loại khóa một câu SQL cùng điều kiện, cùng thứ tự với câu SQLAlchemy của bản Python (khớp ĐỦ khóa, không khớp một phần);
//! giao dịch đặt `statement_timeout` = `HAN_TRUY_VAN` như `SET LOCAL` của bản Python — câu quá hạn thì nhường Python (nó trả 503 `qua_tai`).
//! Nhường Python: tham số lặp / không phải số thường / quá dài (FastAPI trả 422), chữ số ngoài ASCII trong mã / tờ–thửa (`\d`,
//! `str.isdigit` của Python), số CCCD có chữ ngoài ASCII, ngày trước năm 1000.

use hyper::StatusCode;
use loi::chu::khong_dau;
use loi::ma::khoa_ma_ho_so;
use loi::py::{dai, noi_tu};
use loi::to::{khoa_to_thua, make_key};
use serde::Serialize;
use sqlx::postgres::PgRow;
use sqlx::{Connection, PgConnection, Row};

use super::YeuCau;
use super::chung::tra;
use super::ra_soat::ten_phien;
use super::tim::{TO_THUA, ngay_vn, noi, so, thoat};
use crate::bang_py::{KT_HAN_TRUY_VAN, KT_KHOA_CCCD, KT_NHOM, SO_TAB, TIM_DUONG_THUA, TIM_SO_MOI_NHOM, TIM_TT_DON, TIM_TT_TIEP_NHAN};
use crate::loi_api::{Kq, Loi, api};
use crate::xac_thuc::dia_ban_duoc_xem;

/// Field(max_length) của tham số / thân (routers/kiem_trung.py).
pub(crate) const MA_TOI_DA: usize = 100;
pub(crate) const TO_THUA_TOI_DA: usize = 40;
pub(crate) const CCCD_TOI_DA: usize = 40;

/// Khóa đã chuẩn hóa (kiem_trung.chuan_khoa); thứ tự trường = thứ tự khóa của dict bản Python.
#[derive(Serialize, Default)]
pub(crate) struct Khoa {
    #[serde(skip_serializing_if = "Option::is_none")]
    ma: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    to_thua: Option<(String, String)>,
    #[serde(skip_serializing_if = "Option::is_none")]
    cccd: Option<String>,
}

fn khoa_sai(truong: &str, cau: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

/// Chữ số ngoài ASCII (`\d` / `str.isdigit` của Python khác crate regex, khoa_ma_ho_so) → nhường.
fn so_la(s: &str) -> bool {
    s.chars().any(|c| !c.is_ascii() && c.is_numeric())
}

/// kiem_trung.chuan_khoa: chuỗi gửi lên (trống = không hỏi) → khóa; khóa không dùng được → 422 kèm tên tham số.
pub(crate) fn chuan_khoa(ma: &str, to_thua: &str, cccd: &str) -> Kq<Khoa> {
    let mut khoa = Khoa::default();
    let ma = noi_tu(ma);
    if so_la(&ma) || so_la(&khong_dau(&ma)) {
        return Err(Loi::Nhuong("chữ số ngoài ASCII trong mã"));
    }
    if !ma.is_empty() {
        let k = khoa_ma_ho_so(&ma).replace(' ', "");
        if k.is_empty() {
            return Err(khoa_sai("ma", "Mã hồ sơ không đọc được."));
        }
        khoa.ma = Some(k);
    }
    let tt = noi_tu(to_thua);
    if !tt.is_empty() {
        let kd = noi_tu(&khong_dau(&tt));
        if so_la(&tt) || so_la(&kd) {
            return Err(Loi::Nhuong("chữ số ngoài ASCII trong tờ–thửa"));
        }
        let mau = TO_THUA.as_ref().ok_or(Loi::Nhuong("mẫu tờ–thửa"))?;
        let Some(m) = mau.captures(&kd) else {
            return Err(khoa_sai("to_thua", "Tờ–thửa gõ dạng 12/45."));
        };
        let lay = |i| m.get(i).map_or_else(String::new, |x| x.as_str().to_string());
        khoa.to_thua = Some((lay(1), lay(2)));
    }
    if !cccd.is_ascii() {
        return Err(Loi::Nhuong("số CCCD có chữ ngoài ASCII"));
    }
    // re.sub(r'[\s.\-]', '', cccd): \s của Python gồm cả \x1c–\x1f
    let so_cccd: String = cccd
        .chars()
        .filter(|c| !matches!(c, ' ' | '\t' | '\n' | '\r' | '\x0b' | '\x0c' | '\x1c'..='\x1f' | '.' | '-'))
        .collect();
    if !so_cccd.is_empty() {
        if !(so_cccd.len() == 9 || so_cccd.len() == 12) || !so_cccd.bytes().all(|b| b.is_ascii_digit()) {
            return Err(khoa_sai("cccd", "Số CCCD phải đủ 12 số (CMND 9 số)."));
        }
        khoa.cccd = Some(so_cccd);
    }
    if khoa.ma.is_none() && khoa.to_thua.is_none() && khoa.cccd.is_none() {
        return Err(khoa_sai("ma", "Cho ít nhất một trong mã hồ sơ, tờ–thửa, số CCCD."));
    }
    Ok(khoa)
}

/// kiem_trung.che_cccd
fn che_cccd(so: &str) -> String {
    format!(
        "{}{}",
        "*".repeat(so.len().saturating_sub(4)),
        so.get(so.len().saturating_sub(4)..).unwrap_or_default()
    )
}

#[derive(Serialize)]
#[serde(untagged)]
enum Muc {
    TiepNhan {
        id: i64,
        ngay: String,
        nhan: String,
        phu: String,
    },
    Don {
        id: i64,
        nhan: String,
        phu: String,
    },
    RaSoat {
        phien: String,
        bang: String,
        dong: String,
        nhan: String,
        phu: String,
    },
    So {
        tab: String,
        ma_to_thua: String,
        nhan: String,
        phu: String,
    },
    DaLam {
        dong: i64,
        nhan: String,
        phu: String,
    },
}

#[derive(Serialize)]
struct MucKhop {
    #[serde(flatten)]
    muc: Muc,
    khop: Vec<&'static str>,
}

#[derive(Serialize)]
struct Nhom {
    ma: &'static str,
    ds: Vec<MucKhop>,
    con_nua: bool,
}

#[derive(Serialize)]
pub(crate) struct Ra {
    khoa: Khoa,
    nhom: Vec<Nhom>,
}

/// Kết quả của một loại khóa: (khóa dòng để gộp, mục).
type Hang = Vec<(String, Muc)>;

/// kiem_trung._gop: gộp các loại khóa theo thứ tự gặp → (tối đa SO_MOI_NHOM mục, còn nữa).
fn gop(kq: Vec<(&'static str, Hang)>) -> (Vec<MucKhop>, bool) {
    let mut khoa: Vec<String> = Vec::new();
    let mut ds: Vec<MucKhop> = Vec::new();
    for (kieu, hang) in kq {
        for (k, muc) in hang {
            match khoa.iter().position(|x| *x == k) {
                Some(i) => ds[i].khop.push(kieu),
                None => {
                    khoa.push(k);
                    ds.push(MucKhop { muc, khop: vec![kieu] });
                }
            }
        }
    }
    let n = usize::try_from(TIM_SO_MOI_NHOM).unwrap_or(usize::MAX);
    let con = ds.len() > n;
    ds.truncate(n);
    (ds, con)
}

fn chu_hay_rong(r: &PgRow, c: &str) -> Kq<String> {
    Ok(r.try_get::<Option<String>, _>(c)?.unwrap_or_default())
}

// ------------------------------------------------------------------------------------------------------------ từng nhóm
// $1 địa bàn, $2 LIMIT
const TN: &str = "SELECT id, to_char(ngay, 'YYYY-MM-DD') AS ngay_iso, ma, thon, trang_thai FROM tn_ho_so
  WHERE dia_ban_id = $1 AND trang_thai != 'huy' AND replace(khoa_ma, ' ', '') = $3 AND ($4::bigint IS NULL OR id != $4)
  ORDER BY ngay DESC, id DESC LIMIT $2";

async fn tiep_nhan(kn: &mut PgConnection, db: i64, khoa: &Khoa, bo_qua: Option<i64>) -> Kq<Vec<(&'static str, Hang)>> {
    let Some(ma) = &khoa.ma else { return Ok(Vec::new()) };
    let mut hang = Hang::new();
    for r in sqlx::query(TN)
        .bind(db)
        .bind(TIM_SO_MOI_NHOM + 1)
        .bind(ma)
        .bind(bo_qua)
        .fetch_all(kn)
        .await?
    {
        let id: i64 = r.try_get("id")?;
        let ngay: String = r.try_get("ngay_iso")?;
        let tt: String = r.try_get("trang_thai")?;
        let phu = noi(&[
            &ngay_vn(&ngay)?,
            &chu_hay_rong(&r, "thon")?,
            tra(TIM_TT_TIEP_NHAN, &tt).unwrap_or_default(),
        ]);
        let nhan = chu_hay_rong(&r, "ma")?;
        hang.push((id.to_string(), Muc::TiepNhan { id, ngay, nhan, phu }));
    }
    Ok(vec![("ma", hang)])
}

macro_rules! don {
    ($dk:literal) => {
        concat!(
            "SELECT id, ma, ho_ten, thon, to_char(ngay_luu, 'YYYY-MM-DD') AS ngay_iso, trang_thai FROM don_dkdd
              WHERE dia_ban_id = $1 AND trang_thai != 'huy' AND ",
            $dk,
            " AND ($3::bigint IS NULL OR id != $3) ORDER BY ngay_luu DESC, id DESC LIMIT $2"
        )
    };
}

/// Mẫu like_regex của số CCCD trên đơn (ký tự thoát như chuỗi Python: `\\s` trong chữ jsonpath).
fn mau_cccd(so: &str) -> String {
    let giua: Vec<String> = so.chars().map(String::from).collect();
    format!("^\\\\s*{}\\\\s*$", giua.join("[\\\\s.-]*"))
}

async fn nhap_don(kn: &mut PgConnection, db: i64, khoa: &Khoa, bo_qua: Option<i64>) -> Kq<Vec<(&'static str, Hang)>> {
    let mut kq = Vec::new();
    for kieu in ["ma", "to_thua", "cccd"] {
        let q = match kieu {
            "ma" => {
                let Some(ma) = &khoa.ma else { continue };
                sqlx::query(don!("replace(khoa_ma, ' ', '') = $4"))
                    .bind(db)
                    .bind(TIM_SO_MOI_NHOM + 1)
                    .bind(bo_qua)
                    .bind(ma)
            }
            "to_thua" => {
                let Some((to, thua)) = &khoa.to_thua else { continue };
                let duong = TIM_DUONG_THUA
                    .strip_prefix('\'')
                    .and_then(|s| s.strip_suffix("'::jsonpath"))
                    .ok_or(Loi::Nhuong("đường JSON tờ / thửa dạng lạ"))?;
                let so_hay_chu = |s: &str| match s.parse::<i64>() {
                    Ok(n) if s.bytes().all(|b| b.is_ascii_digit()) => serde_json::Value::from(n),
                    _ => serde_json::Value::from(s),
                };
                let bien = serde_json::json!({"t": to, "n": thua, "tn": so_hay_chu(to), "nn": so_hay_chu(thua)});
                sqlx::query(don!("jsonb_path_exists(form, $5::jsonpath, $4::jsonb)"))
                    .bind(db)
                    .bind(TIM_SO_MOI_NHOM + 1)
                    .bind(bo_qua)
                    .bind(bien.to_string())
                    .bind(duong)
            }
            _ => {
                let Some(cccd) = &khoa.cccd else { continue };
                let mau = mau_cccd(cccd);
                let [k1, k2] = KT_KHOA_CCCD else {
                    return Err(Loi::Nhuong("khóa CCCD của đơn đã đổi"));
                };
                sqlx::query(don!(
                    "(jsonb_path_exists(form, $4::jsonpath) OR jsonb_path_exists(form, $5::jsonpath) OR jsonb_path_exists(form, $6::jsonpath))"
                ))
                .bind(db)
                .bind(TIM_SO_MOI_NHOM + 1)
                .bind(bo_qua)
                .bind(format!("$.**.{k1} ? (@ like_regex \"{mau}\")"))
                .bind(format!("$.**.{k2} ? (@ like_regex \"{mau}\")"))
                .bind(format!("$.cccd.so ? (@ like_regex \"{mau}\")"))
            }
        };
        let mut hang = Hang::new();
        for r in q.fetch_all(&mut *kn).await? {
            let id: i64 = r.try_get("id")?;
            let (ma, ho_ten, thon, tt): (String, String, String, String) =
                (r.try_get("ma")?, r.try_get("ho_ten")?, r.try_get("thon")?, r.try_get("trang_thai")?);
            let ngay = ngay_vn(r.try_get("ngay_iso")?)?;
            let ma_phu = if ho_ten.is_empty() { "" } else { ma.as_str() };
            let phu = noi(&[ma_phu, &thon, &ngay, tra(TIM_TT_DON, &tt).unwrap_or_default()]);
            let nhan = if ho_ten.is_empty() { ma } else { ho_ten };
            hang.push((id.to_string(), Muc::Don { id, nhan, phu }));
        }
        kq.push((kieu, hang));
    }
    Ok(kq)
}

macro_rules! ra_soat {
    ($dk:expr) => {
        concat!(
            "SELECT d.ma_dong, d.bang, d.ma_ho_so, d.trang_thai, d.gia_tri ->> 'H' AS h, d.gia_tri ->> 'O' AS o, p.ma AS phien,
                    p.manifest ->> 'don_vi' AS don_vi
               FROM ra_soat_dong d JOIN phien_ocr p ON p.id = d.phien_ocr_id
              WHERE p.dia_ban_id = $1 AND d.trang_thai != 'Loại bỏ' AND ",
            $dk,
            " ORDER BY p.id DESC, d.id LIMIT $2"
        )
    };
}

/// tim._so_sql của một ô
macro_rules! so_o {
    ($o:literal) => {
        concat!("lower(ltrim(btrim(d.gia_tri ->> '", $o, "'), '0'))")
    };
}

async fn ra_soat(kn: &mut PgConnection, db: i64, khoa: &Khoa) -> Kq<Vec<(&'static str, Hang)>> {
    let mut kq = Vec::new();
    for kieu in ["ma", "to_thua", "cccd"] {
        let q = match kieu {
            "ma" => {
                let Some(ma) = &khoa.ma else { continue };
                sqlx::query(ra_soat!(
                    "(replace(lower(d.ma_ho_so), ' ', '') = $3 OR replace(lower(d.gia_tri ->> 'C'), ' ', '') = $3)"
                ))
                .bind(db)
                .bind(TIM_SO_MOI_NHOM + 1)
                .bind(ma)
            }
            "to_thua" => {
                let Some((to, thua)) = &khoa.to_thua else { continue };
                sqlx::query(ra_soat!(concat!(
                    "(",
                    so_o!("V"),
                    " = $3 AND ",
                    so_o!("W"),
                    " = $4 OR ",
                    so_o!("T"),
                    " = $3 AND ",
                    so_o!("U"),
                    " = $4)"
                )))
                .bind(db)
                .bind(TIM_SO_MOI_NHOM + 1)
                .bind(so(to))
                .bind(so(thua))
            }
            _ => {
                let Some(cccd) = &khoa.cccd else { continue };
                sqlx::query(ra_soat!(
                    "(length(d.gia_tri ->> 'I') <= 30 AND regexp_replace(d.gia_tri ->> 'I', '[^0-9]', '', 'g') = $3
                      OR (d.gia_tri ->> 'I') ~ $4)"
                ))
                .bind(db)
                .bind(TIM_SO_MOI_NHOM + 1)
                .bind(cccd)
                .bind(format!("(^|[^0-9]){cccd}([^0-9]|$)"))
            }
        };
        let mut hang = Hang::new();
        for r in q.fetch_all(&mut *kn).await? {
            let (ma_ho_so, tt, phien, bang, dong): (String, String, String, String, String) = (
                r.try_get("ma_ho_so")?,
                r.try_get("trang_thai")?,
                r.try_get("phien")?,
                r.try_get("bang")?,
                r.try_get("ma_dong")?,
            );
            let co = |c: &str| -> Kq<Option<String>> { Ok(r.try_get::<Option<String>, _>(c)?.filter(|s| !s.is_empty())) };
            let nhan = co("h")?.or(co("o")?).unwrap_or_else(|| ma_ho_so.clone());
            let ten = ten_phien(&phien, &chu_hay_rong(&r, "don_vi")?);
            let k = format!("{phien}\0{bang}\0{dong}");
            hang.push((
                k,
                Muc::RaSoat {
                    phu: noi(&[&ma_ho_so, &ten, &tt]),
                    phien,
                    bang,
                    dong,
                    nhan,
                },
            ));
        }
        kq.push((kieu, hang));
    }
    Ok(kq)
}

macro_rules! so_theo_doi {
    ($dk:expr) => {
        concat!(
            "SELECT tab, ma_to_thua, gia_tri ->> 'Số tờ bản đồ' AS so_to, gia_tri ->> 'Số thứ tự thửa đất' AS so_thua,
                    gia_tri ->> 'Chủ sử dụng xác minh' AS xm, gia_tri ->> 'Thông tin chủ' AS chu
               FROM theo_doi_thua WHERE dia_ban_id = $1 AND ",
            $dk,
            " ORDER BY tab DESC, thu_tu, id LIMIT $2"
        )
    };
}

/// Một ô sổ có thể ghi nhiều mã (ngăn bằng dấu phẩy / chấm phẩy / xuống dòng): tách từng mã, bỏ khoảng trắng, so đủ ($4 mã, $5 / $6 mẫu).
macro_rules! ma_trong {
    ($cot:literal) => {
        concat!(
            "$4 = ANY (regexp_split_to_array(regexp_replace(regexp_replace(lower(gia_tri ->> '",
            $cot,
            "'), $5, ',', 'g'), $6, '', 'g'), ','))"
        )
    };
}

async fn so_theo_doi(kn: &mut PgConnection, db: i64, khoa: &Khoa) -> Kq<Vec<(&'static str, Hang)>> {
    let mut kq = Vec::new();
    for kieu in ["ma", "to_thua"] {
        let q = match kieu {
            "ma" => {
                let Some(ma) = &khoa.ma else { continue };
                sqlx::query(so_theo_doi!(concat!(
                    "(replace(khoa_tim, ' ', '') LIKE '%' || $3 || '%' ESCAPE '/') AND (",
                    ma_trong!("Hồ sơ GCN/GT"),
                    " OR ",
                    ma_trong!("Đơn ĐKĐĐ"),
                    ")"
                )))
                .bind(db)
                .bind(TIM_SO_MOI_NHOM + 1)
                .bind(thoat(ma))
                .bind(ma)
                .bind("[\\n\\r;]+")
                .bind("[ \\t]")
            }
            _ => {
                let Some((to, thua)) = &khoa.to_thua else { continue };
                let k = make_key(to, thua);
                if k.is_empty() {
                    continue;
                }
                sqlx::query(so_theo_doi!("ma_to_thua = $3"))
                    .bind(db)
                    .bind(TIM_SO_MOI_NHOM + 1)
                    .bind(k)
            }
        };
        let mut hang = Hang::new();
        for r in q.fetch_all(&mut *kn).await? {
            let (tab, ma_to_thua): (String, String) = (r.try_get("tab")?, r.try_get("ma_to_thua")?);
            let co = |c: &str| -> Kq<Option<String>> { Ok(r.try_get::<Option<String>, _>(c)?.filter(|s| !s.is_empty())) };
            let nhan = match (co("so_to")?, co("so_thua")?) {
                (Some(to), Some(thua)) => format!("Tờ {to} thửa {thua}"),
                _ => ma_to_thua.clone(),
            };
            let chu = co("xm")?.or(co("chu")?).unwrap_or_default();
            let phu = noi(&[&chu, tra(SO_TAB, &tab).unwrap_or(&tab)]);
            let k = format!("{tab}\0{ma_to_thua}");
            hang.push((
                k,
                Muc::So {
                    tab,
                    ma_to_thua,
                    nhan,
                    phu,
                },
            ));
        }
        kq.push((kieu, hang));
    }
    Ok(kq)
}

macro_rules! da_lam {
    ($dk:literal) => {
        concat!(
            "SELECT dong, ma, to_thua, chu FROM da_lam_dong WHERE dia_ban_id = $1 AND ",
            $dk,
            " ORDER BY dong LIMIT $2"
        )
    };
}

async fn da_lam(kn: &mut PgConnection, db: i64, khoa: &Khoa) -> Kq<Vec<(&'static str, Hang)>> {
    let mut kq = Vec::new();
    for kieu in ["ma", "to_thua"] {
        let q = match kieu {
            "ma" => {
                let Some(ma) = &khoa.ma else { continue };
                sqlx::query(da_lam!("replace(khoa_ma, ' ', '') = $3"))
                    .bind(db)
                    .bind(TIM_SO_MOI_NHOM + 1)
                    .bind(ma)
            }
            _ => {
                let Some((to, thua)) = &khoa.to_thua else { continue };
                let k = khoa_to_thua(to, thua); // da_lam.khoa_to_thua
                if k.is_empty() {
                    continue;
                }
                sqlx::query(da_lam!("to_thua = $3")).bind(db).bind(TIM_SO_MOI_NHOM + 1).bind(k)
            }
        };
        let mut hang = Hang::new();
        for r in q.fetch_all(&mut *kn).await? {
            let dong: i32 = r.try_get("dong")?;
            let ma: String = r.try_get("ma")?;
            let to_thua = chu_hay_rong(&r, "to_thua")?;
            let nhan = if ma.is_empty() { to_thua } else { ma };
            let phu = noi(&[&chu_hay_rong(&r, "chu")?, &format!("dòng {dong}")]);
            hang.push((
                dong.to_string(),
                Muc::DaLam {
                    dong: dong.into(),
                    nhan,
                    phu,
                },
            ));
        }
        kq.push((kieu, hang));
    }
    Ok(kq)
}

/// kiem_trung.kiem_trung (phần đọc) → (trả lời, số kết quả). `kn` phải đang trong giao dịch: hạn câu đặt như `SET LOCAL`.
pub(crate) async fn tra_cuu(
    kn: &mut PgConnection,
    db: i64,
    mut khoa: Khoa,
    bo_qua_don: Option<i64>,
    bo_qua_tn: Option<i64>,
) -> Kq<(Ra, usize)> {
    sqlx::query("SELECT set_config('statement_timeout', $1, true)")
        .bind(KT_HAN_TRUY_VAN)
        .execute(&mut *kn)
        .await?;
    let mut nhom = Vec::new();
    for &ma in KT_NHOM {
        let kq = match ma {
            "tiep_nhan" => tiep_nhan(kn, db, &khoa, bo_qua_tn).await?,
            "nhap_don" => nhap_don(kn, db, &khoa, bo_qua_don).await?,
            "ra_soat_ocr" => ra_soat(kn, db, &khoa).await?,
            "so_theo_doi" => so_theo_doi(kn, db, &khoa).await?,
            "da_lam" => da_lam(kn, db, &khoa).await?,
            _ => return Err(Loi::Nhuong("nhóm kiểm trùng chưa có bản Rust")),
        };
        let (ds, con_nua) = gop(kq);
        nhom.push(Nhom { ma, ds, con_nua });
    }
    let so_kq = nhom.iter().map(|n| n.ds.len()).sum();
    khoa.cccd = khoa.cccd.as_deref().map(che_cccd);
    Ok((Ra { khoa, nhom }, so_kq))
}

impl Ra {
    /// Số CCCD đã che (khi hỏi theo CCCD).
    pub(crate) fn cccd_che(&self) -> Option<&str> {
        self.khoa.cccd.as_deref()
    }
}

/// Tham số `int | None = Query(None, ge=1)`: số thường ≥ 1; dạng khác (FastAPI 422 hay tự đổi kiểu) → nhường.
fn so_bo_qua(v: Option<i64>) -> Kq<Option<i64>> {
    match v {
        Some(n) if n < 1 => Err(Loi::Nhuong("bo_qua dưới 1")),
        v => Ok(v),
    }
}

/// GET /api/v1/dia-ban/{id}/kiem-trung?ma=&to_thua=&bo_qua_don=&bo_qua_tn= — quyền xem; `cccd` trong địa chỉ → 422.
pub async fn kiem_trung(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    let tv = yc.truy_van();
    let ma = tv.chu("ma")?.unwrap_or_default();
    let to_thua = tv.chu("to_thua")?.unwrap_or_default();
    if dai(ma) > MA_TOI_DA || dai(to_thua) > TO_THUA_TOI_DA || ma.contains(['\0', '\u{fffd}']) || to_thua.contains(['\0', '\u{fffd}']) {
        return Err(Loi::Nhuong("tham số quá dài / có NUL / mã hóa lạ"));
    }
    let bo_qua_don = so_bo_qua(tv.so("bo_qua_don")?)?;
    let bo_qua_tn = so_bo_qua(tv.so("bo_qua_tn")?)?;
    if tv.co("cccd") {
        return Err(khoa_sai("cccd", "Số CCCD gửi trong thân yêu cầu POST, không để trong địa chỉ."));
    }
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let khoa = chuan_khoa(ma, to_thua, "")?;
    let mut gd = Connection::begin(&mut *kn).await?;
    let (ra, _) = tra_cuu(&mut gd, id, khoa, bo_qua_don, bo_qua_tn).await?;
    gd.rollback().await?;
    kn.tra(&ra).await
}

#[cfg(test)]
mod test {
    use super::*;

    fn khoa(ma: &str, to_thua: &str, cccd: &str) -> String {
        match chuan_khoa(ma, to_thua, cccd) {
            Ok(k) => serde_json::to_string(&k).unwrap_or_default(),
            Err(Loi::Nhuong(_)) => "nhuong".into(),
            Err(_) => "422".into(),
        }
    }

    #[test]
    fn chuan_khoa_nhu_python() {
        assert_eq!(khoa(" CS  300012 ", "", ""), r#"{"ma":"cs300012"}"#);
        assert_eq!(khoa("", "tờ 12 thửa 045", ""), r#"{"to_thua":["12","045"]}"#);
        assert_eq!(khoa("", "", "001.234 567-890"), r#"{"cccd":"001234567890"}"#);
        assert_eq!(khoa("", "", " 123456789\x1c"), r#"{"cccd":"123456789"}"#);
        assert_eq!(
            khoa("a", "12/45", "123456789"),
            r#"{"ma":"a","to_thua":["12","45"],"cccd":"123456789"}"#
        );
        for (m, t, c) in [
            ("", "", ""),
            ("  ", " ", " .-"),
            ("", "12", ""),
            ("", "", "1234567890"),
            ("", "", "12345678a"),
        ] {
            assert_eq!(khoa(m, t, c), "422", "{m:?} {t:?} {c:?}");
        }
        for (m, t, c) in [("AB ²", "", ""), ("", "١٢/٣", ""), ("", "", "１２３４５６７８９")] {
            assert_eq!(khoa(m, t, c), "nhuong", "{m:?} {t:?} {c:?}");
        }
        assert_eq!(che_cccd("001234567890"), "********7890");
        assert_eq!(che_cccd("123456789"), "*****6789");
        assert_eq!(mau_cccd("12"), "^\\\\s*1[\\\\s.-]*2\\\\s*$");
    }
}
