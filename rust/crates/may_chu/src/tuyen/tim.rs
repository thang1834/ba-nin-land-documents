//! routers/tim.py + trung_tam/tim.py: tìm toàn cục của bảng lệnh Ctrl K (GET /dia-ban/{id}/tim?q=) — bốn nhóm Tiếp nhận, Nhập đơn,
//! Rà soát OCR, Sổ theo dõi của một địa bàn. Mỗi nhóm một câu SQL cùng điều kiện, cùng thứ tự với câu SQLAlchemy của bản Python (nhiều từ
//! của kiểu tên: một mảng tham số, `~ ALL` / `NOT EXISTS … unnest` thay cho chuỗi AND — cùng tập dòng); nhóm, nhãn trạng thái, lớp chữ
//! có dấu (`tim.bang_bo_dau`), mẫu dấu rời và đường JSON tờ / thửa lấy nguyên từ Python (`bang_py.rs`). Nhường Python: `q` quá dài / lặp /
//! mã hóa lạ / có NUL, chữ số ngoài ASCII (`\d`, `str.isdigit` của Python), từ của kiểu tên còn chữ ngoài ASCII sau khi bỏ dấu
//! (`str.isalnum` của Python), ngày trước năm 1000.

use std::sync::LazyLock;

use hyper::StatusCode;
use loi::chu::khong_dau;
use loi::ma::khoa_ma_ho_so;
use loi::py::{dai, noi_tu};
use loi::to::make_key;
use regex::Regex;
use serde::Serialize;
use sqlx::postgres::PgRow;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::chung::tra;
use super::ra_soat::ten_phien;
use crate::bang_py::{SO_TAB, TIM_BO_DAU, TIM_DAU_ROI, TIM_DUONG_THUA, TIM_NHOM, TIM_SO_MOI_NHOM, TIM_TT_DON, TIM_TT_TIEP_NHAN};
use crate::loi_api::{Kq, Loi, api};
use crate::xac_thuc::dia_ban_duoc_xem;

/// routers/tim.py `Query('', max_length=100)`
const Q_TOI_DA: usize = 100;

/// tim._TO_THUA (khi đã chắc mọi chữ số là ASCII)
pub(super) static TO_THUA: LazyLock<Option<Regex>> =
    LazyLock::new(|| Regex::new(r"\A(?:to\s*)?([0-9]{1,5}[a-z]?)\s*,?\s*(?:[/_-]|thua)\s*([0-9]{1,5}[a-z]?)\z").ok());

/// tim.doan_kieu
enum Kieu {
    ToThua(String, String),
    /// (khóa mã bỏ khoảng trắng, mã không dấu bỏ khoảng trắng)
    Ma(String, String),
    Ten(Vec<String>),
}

fn doan_kieu(q: &str) -> Kq<(&'static str, Kieu)> {
    let kd = noi_tu(&khong_dau(q));
    if q.chars().chain(kd.chars()).any(|c| !c.is_ascii() && c.is_numeric()) {
        return Err(Loi::Nhuong("chữ số ngoài ASCII"));
    }
    let mau = TO_THUA.as_ref().ok_or(Loi::Nhuong("mẫu tờ–thửa"))?;
    if let Some(m) = mau.captures(&kd) {
        let lay = |i| m.get(i).map_or_else(String::new, |x| x.as_str().to_string());
        return Ok(("to_thua", Kieu::ToThua(lay(1), lay(2))));
    }
    if q.chars().any(|c| c.is_ascii_digit()) {
        return Ok(("ma", Kieu::Ma(khoa_ma_ho_so(q).replace(' ', ""), kd.replace(' ', ""))));
    }
    let tu: Vec<String> = kd.split(' ').filter(|t| !t.is_empty()).map(str::to_string).collect();
    if !tu.iter().all(|t| t.is_ascii()) {
        return Err(Loi::Nhuong("từ còn chữ ngoài ASCII sau khi bỏ dấu"));
    }
    Ok(("ten", Kieu::Ten(tu)))
}

/// tim.mau_tu (từ toàn ASCII)
fn mau_tu(tu: &str) -> String {
    let mut ra = String::new();
    for c in tu.chars() {
        let mut b = [0; 4];
        match tra(TIM_BO_DAU, c.encode_utf8(&mut b)) {
            Some(lop) => {
                ra.push('[');
                ra.push(c);
                ra.push_str(lop);
                ra.push(']');
                ra.push_str(TIM_DAU_ROI);
            }
            None if c.is_ascii_alphanumeric() => ra.push(c),
            None => {
                ra.push('\\');
                ra.push(c);
            }
        }
    }
    ra
}

/// `.contains(…, autoescape=True)` của SQLAlchemy: ký tự thoát `/`.
pub(super) fn thoat(s: &str) -> String {
    s.replace('/', "//").replace('%', "/%").replace('_', "/_")
}

/// tim._noi
pub(super) fn noi(phan: &[&str]) -> String {
    phan.iter().filter(|p| !p.is_empty()).copied().collect::<Vec<_>>().join(" · ")
}

/// tim._ngay: 'YYYY-MM-DD' → 'DD/MM/YYYY' (strftime %Y không đệm số 0 cho năm trước 1000 → nhường).
pub(super) fn ngay_vn(iso: &str) -> Kq<String> {
    match (iso.get(0..4), iso.get(5..7), iso.get(8..10)) {
        (Some(y), Some(m), Some(d)) if iso.len() == 10 && !y.starts_with('0') => Ok(format!("{d}/{m}/{y}")),
        _ => Err(Loi::Nhuong("ngày dạng lạ")),
    }
}

/// tim._so: bỏ số 0 đầu ("012" ≡ "12").
pub(super) fn so(v: &str) -> String {
    match v.trim_start_matches('0') {
        "" => "0".into(),
        s => s.to_string(),
    }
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
}

#[derive(Serialize)]
struct Nhom {
    ma: &'static str,
    ds: Vec<Muc>,
    con_nua: bool,
}

#[derive(Serialize)]
struct Ra {
    kieu: &'static str,
    nhom: Vec<Nhom>,
}

/// tim._cat: lấy SO_MOI_NHOM + 1 dòng, còn nữa khi được dòng thừa.
fn cat(mut hang: Vec<PgRow>) -> (Vec<PgRow>, bool) {
    let n = usize::try_from(TIM_SO_MOI_NHOM).unwrap_or(usize::MAX);
    let con = hang.len() > n;
    hang.truncate(n);
    (hang, con)
}

// ------------------------------------------------------------------------------------------------------------ từng nhóm
// $1 địa bàn, $2 LIMIT, từ $3 tham số của kiểu truy vấn
const TN_MA: &str = "SELECT id, to_char(ngay, 'YYYY-MM-DD') AS ngay_iso, ma, thon, trang_thai FROM tn_ho_so
  WHERE dia_ban_id = $1 AND trang_thai != 'huy' AND (replace(khoa_ma, ' ', '') LIKE '%' || $3 || '%' ESCAPE '/')
  ORDER BY replace(khoa_ma, ' ', '') = $4 DESC, ngay DESC, id DESC LIMIT $2";

async fn tiep_nhan(kn: &mut PgConnection, db: i64, kieu: &Kieu) -> Kq<(Vec<Muc>, bool)> {
    let Kieu::Ma(khoa, _) = kieu else {
        return Ok((Vec::new(), false));
    };
    let hang = sqlx::query(TN_MA)
        .bind(db)
        .bind(TIM_SO_MOI_NHOM + 1)
        .bind(thoat(khoa))
        .bind(khoa)
        .fetch_all(kn)
        .await?;
    let (hang, con) = cat(hang);
    let mut ds = Vec::new();
    for r in hang {
        let ngay: String = r.try_get("ngay_iso")?;
        let (thon, tt): (String, String) = (r.try_get("thon")?, r.try_get("trang_thai")?);
        let phu = noi(&[&ngay_vn(&ngay)?, &thon, tra(TIM_TT_TIEP_NHAN, &tt).unwrap_or_default()]);
        ds.push(Muc::TiepNhan {
            id: r.try_get("id")?,
            ngay,
            nhan: r.try_get::<Option<String>, _>("ma")?.unwrap_or_default(),
            phu,
        });
    }
    Ok((ds, con))
}

macro_rules! don {
    ($dk:literal, $thu_tu:literal) => {
        concat!(
            "SELECT id, ma, ho_ten, thon, to_char(ngay_luu, 'YYYY-MM-DD') AS ngay_iso, trang_thai FROM don_dkdd
              WHERE dia_ban_id = $1 AND trang_thai != 'huy' AND ",
            $dk,
            " ORDER BY ",
            $thu_tu,
            "ngay_luu DESC, id DESC LIMIT $2"
        )
    };
}

async fn nhap_don(kn: &mut PgConnection, db: i64, kieu: &Kieu) -> Kq<(Vec<Muc>, bool)> {
    let hang = match kieu {
        Kieu::Ma(khoa, _) => sqlx::query(don!(
            "(replace(khoa_ma, ' ', '') LIKE '%' || $3 || '%' ESCAPE '/')",
            "replace(khoa_ma, ' ', '') = $4 DESC, "
        ))
        .bind(db)
        .bind(TIM_SO_MOI_NHOM + 1)
        .bind(thoat(khoa))
        .bind(khoa),
        Kieu::Ten(tu) => sqlx::query(don!("ho_ten ~ ALL($3::text[])", ""))
            .bind(db)
            .bind(TIM_SO_MOI_NHOM + 1)
            .bind(tu.iter().map(|t| mau_tu(t)).collect::<Vec<_>>()),
        Kieu::ToThua(to, thua) => {
            let duong = TIM_DUONG_THUA
                .strip_prefix('\'')
                .and_then(|s| s.strip_suffix("'::jsonpath"))
                .ok_or(Loi::Nhuong("đường JSON tờ / thửa dạng lạ"))?;
            let so_hay_chu = |s: &str| match s.parse::<i64>() {
                Ok(n) if s.bytes().all(|b| b.is_ascii_digit()) => serde_json::Value::from(n),
                _ => serde_json::Value::from(s),
            };
            let bien = serde_json::json!({"t": to, "n": thua, "tn": so_hay_chu(to), "nn": so_hay_chu(thua)});
            sqlx::query(don!("jsonb_path_exists(form, $4::jsonpath, $3::jsonb)", ""))
                .bind(db)
                .bind(TIM_SO_MOI_NHOM + 1)
                .bind(bien.to_string())
                .bind(duong)
        }
    }
    .fetch_all(kn)
    .await?;
    let (hang, con) = cat(hang);
    let mut ds = Vec::new();
    for r in hang {
        let (ma, ho_ten, thon, tt): (String, String, String, String) =
            (r.try_get("ma")?, r.try_get("ho_ten")?, r.try_get("thon")?, r.try_get("trang_thai")?);
        let ngay = ngay_vn(r.try_get("ngay_iso")?)?;
        let ma_phu = if ho_ten.is_empty() { "" } else { ma.as_str() };
        let phu = noi(&[ma_phu, &thon, &ngay, tra(TIM_TT_DON, &tt).unwrap_or_default()]);
        ds.push(Muc::Don {
            id: r.try_get("id")?,
            nhan: if ho_ten.is_empty() { ma } else { ho_ten },
            phu,
        });
    }
    Ok((ds, con))
}

macro_rules! ra_soat {
    ($dk:expr, $thu_tu:literal) => {
        concat!(
            "SELECT d.ma_dong, d.bang, d.ma_ho_so, d.trang_thai, d.gia_tri ->> 'H' AS h, d.gia_tri ->> 'O' AS o, p.ma AS phien,
                    p.manifest ->> 'don_vi' AS don_vi
               FROM ra_soat_dong d JOIN phien_ocr p ON p.id = d.phien_ocr_id WHERE p.dia_ban_id = $1 AND ",
            $dk,
            " ORDER BY ",
            $thu_tu,
            "p.id DESC, d.id LIMIT $2"
        )
    };
}

/// tim._so_sql của một ô
macro_rules! so_o {
    ($o:literal) => {
        concat!("lower(ltrim(btrim(d.gia_tri ->> '", $o, "'), '0'))")
    };
}

async fn ra_soat(kn: &mut PgConnection, db: i64, kieu: &Kieu) -> Kq<(Vec<Muc>, bool)> {
    let hang = match kieu {
        Kieu::Ma(khoa, _) => sqlx::query(ra_soat!(
            "(replace(lower(d.ma_ho_so), ' ', '') LIKE '%' || $3 || '%' ESCAPE '/'
              OR replace(lower(d.gia_tri ->> 'C'), ' ', '') LIKE '%' || $3 || '%' ESCAPE '/')",
            "replace(lower(d.ma_ho_so), ' ', '') = $4 DESC, "
        ))
        .bind(db)
        .bind(TIM_SO_MOI_NHOM + 1)
        .bind(thoat(khoa))
        .bind(khoa),
        Kieu::Ten(tu) => sqlx::query(ra_soat!("concat(d.gia_tri ->> 'H', ' ', d.gia_tri ->> 'O') ~ ALL($3::text[])", ""))
            .bind(db)
            .bind(TIM_SO_MOI_NHOM + 1)
            .bind(tu.iter().map(|t| mau_tu(t)).collect::<Vec<_>>()),
        Kieu::ToThua(to, thua) => sqlx::query(ra_soat!(
            concat!(
                "(",
                so_o!("V"),
                " = $3 AND ",
                so_o!("W"),
                " = $4 OR ",
                so_o!("T"),
                " = $3 AND ",
                so_o!("U"),
                " = $4)"
            ),
            ""
        ))
        .bind(db)
        .bind(TIM_SO_MOI_NHOM + 1)
        .bind(so(to))
        .bind(so(thua)),
    }
    .fetch_all(kn)
    .await?;
    let (hang, con) = cat(hang);
    let mut ds = Vec::new();
    for r in hang {
        let (ma_ho_so, tt, phien): (String, String, String) = (r.try_get("ma_ho_so")?, r.try_get("trang_thai")?, r.try_get("phien")?);
        let co = |c: &str| -> Kq<Option<String>> { Ok(r.try_get::<Option<String>, _>(c)?.filter(|s| !s.is_empty())) };
        let nhan = co("h")?.or(co("o")?).unwrap_or_else(|| ma_ho_so.clone());
        let ten = ten_phien(&phien, &r.try_get::<Option<String>, _>("don_vi")?.unwrap_or_default());
        ds.push(Muc::RaSoat {
            phu: noi(&[&ma_ho_so, &ten, &tt]),
            bang: r.try_get("bang")?,
            dong: r.try_get("ma_dong")?,
            phien,
            nhan,
        });
    }
    Ok((ds, con))
}

macro_rules! so_theo_doi {
    ($dk:literal) => {
        concat!(
            "SELECT tab, ma_to_thua, gia_tri ->> 'Số tờ bản đồ' AS so_to, gia_tri ->> 'Số thứ tự thửa đất' AS so_thua,
                    gia_tri ->> 'Chủ sử dụng xác minh' AS xm, gia_tri ->> 'Thông tin chủ' AS chu
               FROM theo_doi_thua WHERE dia_ban_id = $1 AND ",
            $dk,
            " ORDER BY tab DESC, thu_tu, id LIMIT $2"
        )
    };
}

async fn so_theo_doi(kn: &mut PgConnection, db: i64, kieu: &Kieu) -> Kq<(Vec<Muc>, bool)> {
    let hang = match kieu {
        Kieu::ToThua(to, thua) => {
            let khoa = make_key(to, thua);
            if khoa.is_empty() {
                return Ok((Vec::new(), false));
            }
            sqlx::query(so_theo_doi!("ma_to_thua = $3"))
                .bind(db)
                .bind(TIM_SO_MOI_NHOM + 1)
                .bind(khoa)
        }
        Kieu::Ma(_, gon) => sqlx::query(so_theo_doi!("replace(khoa_tim, ' ', '') LIKE '%' || $3 || '%' ESCAPE '/'"))
            .bind(db)
            .bind(TIM_SO_MOI_NHOM + 1)
            .bind(thoat(gon)),
        Kieu::Ten(tu) => sqlx::query(so_theo_doi!(
            "NOT EXISTS (SELECT 1 FROM unnest($3::text[]) AS t(tu) WHERE NOT (khoa_tim LIKE '%' || t.tu || '%' ESCAPE '/'))"
        ))
        .bind(db)
        .bind(TIM_SO_MOI_NHOM + 1)
        .bind(tu.iter().map(|t| thoat(t)).collect::<Vec<_>>()),
    }
    .fetch_all(kn)
    .await?;
    let (hang, con) = cat(hang);
    let mut ds = Vec::new();
    for r in hang {
        let (tab, ma_to_thua): (String, String) = (r.try_get("tab")?, r.try_get("ma_to_thua")?);
        let co = |c: &str| -> Kq<Option<String>> { Ok(r.try_get::<Option<String>, _>(c)?.filter(|s| !s.is_empty())) };
        let nhan = match (co("so_to")?, co("so_thua")?) {
            (Some(to), Some(thua)) => format!("Tờ {to} thửa {thua}"),
            _ => ma_to_thua.clone(),
        };
        let chu = co("xm")?.or(co("chu")?).unwrap_or_default();
        let phu = noi(&[&chu, tra(SO_TAB, &tab).unwrap_or(&tab)]);
        ds.push(Muc::So {
            tab,
            ma_to_thua,
            nhan,
            phu,
        });
    }
    Ok((ds, con))
}

pub async fn tim(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let q = tv.chu("q")?.unwrap_or_default();
    if dai(q) > Q_TOI_DA || q.contains(['\u{fffd}', '\0']) {
        return Err(Loi::Nhuong("q quá dài / mã hóa lạ / có NUL"));
    }
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let chu = noi_tu(q);
    if dai(&chu) < 2 {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Gõ ít nhất 2 ký tự để tìm.",
            Some(("truong", "q".into())),
        ));
    }
    let (kieu, ts) = doan_kieu(&chu)?;
    // kiểu tên mà không còn từ nào (chỉ gõ dấu tổ hợp): mọi nhóm rỗng, như bản Python
    let khong_tu = matches!(&ts, Kieu::Ten(t) if t.is_empty());
    let mut nhom = Vec::new();
    for &ma in TIM_NHOM {
        let (ds, con_nua) = if khong_tu {
            (Vec::new(), false)
        } else {
            match ma {
                "tiep_nhan" => tiep_nhan(&mut kn, id, &ts).await?,
                "nhap_don" => nhap_don(&mut kn, id, &ts).await?,
                "ra_soat_ocr" => ra_soat(&mut kn, id, &ts).await?,
                "so_theo_doi" => so_theo_doi(&mut kn, id, &ts).await?,
                _ => return Err(Loi::Nhuong("nhóm tìm chưa có bản Rust")),
            }
        };
        nhom.push(Nhom { ma, ds, con_nua });
    }
    kn.tra(&Ra { kieu, nhom }).await
}

#[cfg(test)]
mod test {
    use super::*;

    fn kieu(q: &str) -> (&'static str, Vec<String>) {
        match doan_kieu(q) {
            Ok((k, Kieu::ToThua(a, b))) => (k, vec![a, b]),
            Ok((k, Kieu::Ma(a, b))) => (k, vec![a, b]),
            Ok((k, Kieu::Ten(t))) => (k, t),
            Err(_) => ("nhuong", Vec::new()),
        }
    }

    #[test]
    fn doan_kieu_nhu_python() {
        for q in [
            "12/45",
            "tờ 12 thửa 45",
            "TO 12 THUA 45",
            "12-45",
            "12_45",
            "12 , - 45",
            "tờ12thửa45",
        ] {
            assert_eq!(kieu(q), ("to_thua", vec!["12".into(), "45".into()]), "{q}");
        }
        assert_eq!(kieu("012a/7b"), ("to_thua", vec!["012a".into(), "7b".into()]));
        assert_eq!(kieu("CS 30%_/0012"), ("ma", vec!["cs30%_0012".into(), "cs30%_/0012".into()]));
        assert_eq!(kieu("123456/12"), ("ma", vec!["12345612".into(), "123456/12".into()]));
        assert_eq!(kieu("Nguyễn  Đức"), ("ten", vec!["nguyen".into(), "duc".into()]));
        assert_eq!(kieu("\u{301}\u{301}"), ("ten", vec![]));
        for q in ["AB ²", "١٢/٣", "Ølsen ab", "日本"] {
            assert_eq!(kieu(q).0, "nhuong", "{q}");
        }
    }

    #[test]
    fn mau_va_thoat_nhu_python() {
        // TIM.mau_tu('d.%_(\\-x1') của bản Python
        let d = "[dDĎďĐđḊḋḌḍḎḏḐḑḒḓ][\\u0300-\\u036f]*";
        let x = "[xXẊẋẌẍ][\\u0300-\\u036f]*";
        assert_eq!(mau_tu("d.%_(\\-x1"), format!("{d}\\.\\%\\_\\(\\\\\\-{x}1"));
        assert_eq!(thoat("a/%_b"), "a///%/_b");
        assert_eq!(noi(&["", "a", "", "b"]), "a · b");
        assert_eq!(so("012"), "12");
        assert_eq!(so("000"), "0");
        assert_eq!(so("0a"), "a");
        assert_eq!(ngay_vn("2026-11-20").ok(), Some("20/11/2026".into()));
        assert!(ngay_vn("0999-01-01").is_err());
    }
}
