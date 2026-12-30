//! Sổ bàn giao báo cáo Bước 5 (trung_tam/so_sach.danh_dau / bo_danh_dau): routers/so_sach.py POST / DELETE /dia-ban/{id}/ban-giao và
//! routers/bao_cao.py POST / DELETE /bao-cao/{id}/ban-giao. Ghi sổ của một địa bàn đi lần lượt (khóa tư vấn hai số như `_khoa_so`); dòng
//! cũ của báo cáo xóa rồi thêm lại theo thứ tự `casefold` của mã, hai mã cùng khóa (`config.dossier_code_key`) chỉ lấy mã đầu. Một dòng nhật
//! ký + một sự kiện `ban_giao` (không id đối tượng) như bản Python.
//!
//! Nhường Python: ngày khác `yyyy-mm-dd`, số pydantic tự đổi kiểu, lỗi lồng trong `ho_so`; danh sách hồ sơ lấy từ `kiem` của báo cáo
//! mà bản Python sẽ lỗi khi ghi (giá trị không phải chữ / số nguyên, chữ dài hơn cột, số ngoài int4).

use std::collections::HashSet;

use hyper::StatusCode;
use loi::ma::khoa_ma_ho_so;
use loi::py;
use serde::Serialize;
use sqlx::Row;
use sqlx::types::Json;

use super::than::{Chu, Than};
use super::{Ghi, NhatKy, Rong, TraLoi};
use crate::json_py::{J, ngay_thuong};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::sql_gio_vn;

/// so_sach.KHOA_BAN_GIAO (đã lấy % 2_000_000_000).
const KHOA_BAN_GIAO: i32 = 731_420_002;
/// Độ dài cột của bảng ban_giao (mo_hinh.BanGiao) — cũng là Field(max_length) của HoSoBanGiao.
const DAI_MA: usize = 250;
const DAI_PHIEN: usize = 120;
const DAI_THON: usize = 200;
const DAI_DAU: usize = 40;
const CHU_BAO_CAO: Chu = Chu {
    it: 1,
    nhieu: 500,
    mau: None,
};
const CHU_GHI_CHU: Chu = Chu {
    it: 0,
    nhieu: 1000,
    mau: None,
};

/// Một hồ sơ của lần đánh dấu (`{phien, thon, dong, dau}` của ho_so).
pub(super) struct HoSo {
    ma: String,
    phien: String,
    thon: String,
    dong: Option<i32>,
    dau: String,
}

/// Dòng sổ dạng dict của scripts/ban_giao.py (so_sach.dong_so).
#[derive(Serialize)]
struct DongSo {
    ma: String,
    phien: String,
    thon: String,
    bao_cao: String,
    ngay: String,
    ghi_chu: String,
    dong: String,
    dau: String,
    luc: String,
    may: String,
}

/// Ngày của thân (`date | None`): không gửi / null → None; dạng khác `yyyy-mm-dd` (pydantic còn nhận số, giờ…) → nhường.
pub(super) fn ngay_than(t: &Than, ten: &str) -> Kq<Option<String>> {
    let Some(v) = t.tho_gt(ten) else { return Ok(None) };
    match J::doc(v.get())? {
        J::Trong => Ok(None),
        J::Chu(s) if ngay_thuong(&s).is_some() => Ok(Some(s)),
        _ => Err(Loi::Nhuong("ngày không viết yyyy-mm-dd")),
    }
}

/// Hôm nay (date.today() của tiến trình Python — TZ=Asia/Ho_Chi_Minh ở banin-api.service).
pub(super) async fn hom_nay(g: &mut Ghi<'_>) -> Kq<String> {
    Ok(
        sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()", "YYYY-MM-DD")))
            .fetch_one(&mut *g.kn)
            .await?,
    )
}

/// so_sach._khoa_so
async fn khoa_so(g: &mut Ghi<'_>, dia_ban_id: i64) -> Kq<()> {
    let b = i32::try_from(dia_ban_id % 2_000_000_000).map_err(|_| Loi::Nhuong("id địa bàn lạ"))?;
    sqlx::query("SELECT pg_advisory_xact_lock($1, $2)")
        .bind(KHOA_BAN_GIAO)
        .bind(b)
        .execute(&mut *g.kn)
        .await?;
    Ok(())
}

/// so_sach._bo: dòng cũ của báo cáo (cũ trước) rồi xóa chúng.
async fn bo(g: &mut Ghi<'_>, dia_ban_id: i64, bao_cao: &str) -> Kq<Vec<DongSo>> {
    let ds = sqlx::query(concat!(
        "SELECT id, ma_ho_so, phien, thon, bao_cao, to_char(ngay, 'YYYY-MM-DD') AS ngay, ghi_chu, coalesce(so_dong::text, '') AS dong, dau, ",
        sql_gio_vn!("tao_luc"),
        " AS luc, may FROM ban_giao WHERE dia_ban_id = $1 AND bao_cao = $2 ORDER BY tao_luc, id"
    ))
    .bind(dia_ban_id)
    .bind(bao_cao)
    .fetch_all(&mut *g.kn)
    .await?;
    let mut id: Vec<i64> = Vec::with_capacity(ds.len());
    let mut cu = Vec::with_capacity(ds.len());
    for r in &ds {
        id.push(r.try_get("id")?);
        cu.push(DongSo {
            ma: r.try_get("ma_ho_so")?,
            phien: r.try_get("phien")?,
            thon: r.try_get("thon")?,
            bao_cao: r.try_get("bao_cao")?,
            ngay: r.try_get("ngay")?,
            ghi_chu: r.try_get("ghi_chu")?,
            dong: r.try_get("dong")?,
            dau: r.try_get("dau")?,
            luc: r.try_get("luc")?,
            may: r.try_get("may")?,
        });
    }
    if !id.is_empty() {
        sqlx::query("DELETE FROM ban_giao WHERE id = ANY($1)")
            .bind(&id)
            .execute(&mut *g.kn)
            .await?;
    }
    Ok(cu)
}

/// dong_bo.phat với doi_tuong_id None.
async fn phat_khong_id<T: Serialize + Sync>(g: &mut Ghi<'_>, dia_ban_id: i64, du_lieu: &T) -> Kq<()> {
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(super::KHOA_SU_KIEN)
        .execute(&mut *g.kn)
        .await?;
    sqlx::query("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) VALUES ($1, 'sua', 'ban_giao', NULL, $2)")
        .bind(dia_ban_id)
        .bind(Json(du_lieu))
        .execute(&mut *g.kn)
        .await?;
    Ok(())
}

#[derive(Serialize)]
struct TomTat<'a> {
    bao_cao: &'a str,
    ngay: &'a str,
    ghi_chu: &'a str,
    so_ho_so: usize,
}

/// so_sach.danh_dau → số hồ sơ đã ghi.
pub(super) async fn danh_dau(
    g: &mut Ghi<'_>,
    dia_ban_id: i64,
    bao_cao: &str,
    mut ho_so: Vec<HoSo>,
    ngay: &str,
    ghi_chu: &str,
) -> Kq<usize> {
    #[derive(Serialize)]
    struct SoCu {
        so_ho_so: usize,
    }
    #[derive(Serialize)]
    struct SuKien<'a> {
        #[serde(flatten)]
        tom_tat: &'a TomTat<'a>,
        da_ban_giao: bool,
    }
    khoa_so(g, dia_ban_id).await?;
    let cu = bo(g, dia_ban_id, bao_cao).await?.len();
    let ghi_chu = py::noi_tu(ghi_chu);
    ho_so.sort_by_cached_key(|h| py::casefold(&h.ma)); // sorted(…, key=casefold): ổn định
    let mut da_co = HashSet::new();
    let mut moi = Vec::with_capacity(ho_so.len());
    for h in ho_so {
        let khoa = khoa_ma_ho_so(&h.ma);
        if khoa.is_empty() || !da_co.insert(khoa.clone()) {
            continue;
        }
        if py::dai(&khoa) > DAI_MA {
            return Err(Loi::Nhuong("khóa mã dài hơn cột"));
        }
        moi.push((khoa, h));
    }
    let may: String = sqlx::query_scalar("SELECT ten FROM thiet_bi WHERE id = $1")
        .bind(g.ai.thiet_bi_id)
        .fetch_one(&mut *g.kn)
        .await?;
    let mut cot: [Vec<String>; 5] = Default::default();
    let mut dong: Vec<Option<i32>> = Vec::with_capacity(moi.len());
    for (khoa, h) in &moi {
        for (c, v) in cot.iter_mut().zip([&h.ma, khoa, &h.phien, &h.thon, &h.dau]) {
            c.push(v.clone());
        }
        dong.push(h.dong);
    }
    let [ma, khoa, phien, thon, dau] = &cot;
    sqlx::query(
        "INSERT INTO ban_giao (dia_ban_id, bao_cao, ma_ho_so, khoa_ma, phien, thon, ngay, ghi_chu, so_dong, dau, may, nguoi_dung_id)
         SELECT $1, $2, x.ma, x.khoa, x.phien, x.thon, $3::date, $4, x.dong, x.dau, $5, $6
           FROM unnest($7::text[], $8::text[], $9::text[], $10::text[], $11::int4[], $12::text[]) WITH ORDINALITY
                AS x(ma, khoa, phien, thon, dong, dau, i)
          ORDER BY x.i",
    )
    .bind(dia_ban_id)
    .bind(bao_cao)
    .bind(ngay)
    .bind(&ghi_chu)
    .bind(&may)
    .bind(g.ai.nguoi_id)
    .bind(ma)
    .bind(khoa)
    .bind(phien)
    .bind(thon)
    .bind(&dong)
    .bind(dau)
    .execute(&mut *g.kn)
    .await?;
    let tom_tat = TomTat {
        bao_cao,
        ngay,
        ghi_chu: &ghi_chu,
        so_ho_so: moi.len(),
    };
    g.nhat_ky(NhatKy {
        hanh_dong: "danh_dau",
        doi_tuong: "ban_giao",
        doi_tuong_id: None,
        truoc: (cu > 0).then_some(SoCu { so_ho_so: cu }),
        sau: Some(&tom_tat),
        dia_ban_id: Some(dia_ban_id),
    })
    .await?;
    phat_khong_id(
        g,
        dia_ban_id,
        &SuKien {
            tom_tat: &tom_tat,
            da_ban_giao: true,
        },
    )
    .await?;
    Ok(moi.len())
}

/// so_sach.bo_danh_dau → số hồ sơ đã bỏ.
async fn bo_danh_dau(g: &mut Ghi<'_>, dia_ban_id: i64, bao_cao: &str) -> Kq<usize> {
    #[derive(Serialize)]
    struct Truoc<'a> {
        bao_cao: &'a str,
        dong: &'a [DongSo],
    }
    #[derive(Serialize)]
    struct SuKien<'a> {
        bao_cao: &'a str,
        so_ho_so: usize,
        da_ban_giao: bool,
    }
    khoa_so(g, dia_ban_id).await?;
    let cu = bo(g, dia_ban_id, bao_cao).await?;
    if !cu.is_empty() {
        g.nhat_ky(NhatKy {
            hanh_dong: "bo_danh_dau",
            doi_tuong: "ban_giao",
            doi_tuong_id: None,
            truoc: Some(Truoc { bao_cao, dong: &cu }),
            sau: None::<Rong>,
            dia_ban_id: Some(dia_ban_id),
        })
        .await?;
        let sk = SuKien {
            bao_cao,
            so_ho_so: cu.len(),
            da_ban_giao: false,
        };
        phat_khong_id(g, dia_ban_id, &sk).await?;
    }
    Ok(cu.len())
}

#[derive(Serialize)]
struct DaDanhDau<'a> {
    bao_cao: &'a str,
    ngay: &'a str,
    so_ho_so: usize,
}

#[derive(Serialize)]
struct DaBo<'a> {
    bao_cao: &'a str,
    so_ho_so: usize,
}

/// Địa bàn có không (404) và quyền sửa (403) — so_sach._quyen.
async fn quyen_dia_ban(g: &mut Ghi<'_>, id: i64) -> Kq<()> {
    let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM dia_ban WHERE id = $1)")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    if !co {
        return Err(khong_co("Không có địa bàn này."));
    }
    g.kiem_quyen(id, true).await
}

/// Chữ của mô hình HoSoBanGiao: không gửi → ''; chữ đúng độ dài → chữ; kiểu khác / null / quá dài → lỗi lồng (nhường).
fn chu_con(h: &J, khoa: &str, dai: usize) -> Kq<String> {
    match h.lay(khoa) {
        _ if !h.co(khoa) => Ok(String::new()),
        J::Chu(s) if py::dai(s) <= dai && !s.contains('\0') => Ok(s.clone()),
        _ => Err(Loi::Nhuong("lỗi lồng trong ho_so")),
    }
}

/// `ho_so: dict[str, HoSoBanGiao] = Field(min_length=1)` — dict của json.loads (khóa lặp: giá trị sau, chỗ của lần đầu).
fn ho_so_than(t: &mut Than) -> Kq<Vec<HoSo>> {
    let Some(v) = t.tho_gt("ho_so") else {
        t.sai("ho_so");
        return Ok(Vec::new());
    };
    let J::Dict(cap) = J::doc(v.get())? else {
        t.sai("ho_so"); // null, mảng, chữ, số: dict_type
        return Ok(Vec::new());
    };
    let mut gom: Vec<(String, J)> = Vec::with_capacity(cap.len());
    for (k, x) in cap {
        match gom.iter_mut().find(|c| c.0 == k) {
            Some(c) => c.1 = x,
            None => gom.push((k, x)),
        }
    }
    if gom.is_empty() {
        t.sai("ho_so");
        return Ok(Vec::new());
    }
    gom.into_iter()
        .map(|(ma, h)| {
            if !h.la_dict() || ma.contains('\0') {
                return Err(Loi::Nhuong("lỗi lồng trong ho_so"));
            }
            let dong = match h.lay("dong") {
                J::Trong => None,
                J::So(s) if !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()) => {
                    Some(s.parse::<i32>().map_err(|_| Loi::Nhuong("số dòng ngoài int4"))?)
                }
                _ => return Err(Loi::Nhuong("lỗi lồng trong ho_so")),
            };
            Ok(HoSo {
                phien: chu_con(&h, "phien", DAI_PHIEN)?,
                thon: chu_con(&h, "thon", DAI_THON)?,
                dau: chu_con(&h, "dau", DAI_DAU)?,
                dong,
                ma,
            })
        })
        .collect()
}

/// POST /api/v1/dia-ban/{id}/ban-giao {bao_cao, ngay?, ghi_chu?, ho_so} — quyền sửa.
pub async fn danh_dau_dia_ban(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let bao_cao = t.chu("bao_cao", &CHU_BAO_CAO);
    let bao_cao = t.bat_buoc("bao_cao", bao_cao);
    let ngay = ngay_than(&t, "ngay")?;
    let ghi_chu = t.chu("ghi_chu", &CHU_GHI_CHU);
    let ghi_chu = t.mac_dinh("ghi_chu", ghi_chu, String::new());
    let ho_so = ho_so_than(&mut t)?;
    t.xong()?;
    quyen_dia_ban(g, id).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    if ho_so.iter().any(|h| py::cat(&h.ma).is_empty() || py::dai(&h.ma) > DAI_MA) {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Mã hồ sơ trong danh sách bàn giao phải có 1–250 ký tự.",
            Some(("truong", "ho_so".into())),
        ));
    }
    let ngay = match ngay {
        Some(n) => n,
        None => hom_nay(g).await?,
    };
    let n = danh_dau(g, id, &bao_cao, ho_so, &ngay, &ghi_chu).await?;
    let ra = DaDanhDau {
        bao_cao: &bao_cao,
        ngay: &ngay,
        so_ho_so: n,
    };
    g.tra_lap(&lap, StatusCode::OK, &ra).await
}

/// DELETE /api/v1/dia-ban/{id}/ban-giao?bao_cao=… — quyền sửa.
pub async fn bo_danh_dau_dia_ban(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = Than::rong();
    let bao_cao = chu_truy_van(g, "bao_cao", &mut t)?;
    t.xong()?;
    quyen_dia_ban(g, id).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let n = bo_danh_dau(g, id, &bao_cao).await?;
    g.tra_lap(
        &lap,
        StatusCode::OK,
        &DaBo {
            bao_cao: &bao_cao,
            so_ho_so: n,
        },
    )
    .await
}

/// Tham số truy vấn kiểu str bắt buộc (FastAPI lấy giá trị cuối khi lặp; parse_qsl như form_urlencoded: `+` là dấu cách, byte UTF-8 hỏng
/// thay bằng U+FFFD). Thiếu → lỗi 422 của trường; có NUL (PostgreSQL từ chối) → nhường.
fn chu_truy_van(g: &Ghi<'_>, ten: &'static str, t: &mut Than) -> Kq<String> {
    let gt = form_urlencoded::parse(g.dau.uri.query().unwrap_or_default().as_bytes())
        .filter(|(k, _)| k == ten)
        .last()
        .map(|(_, v)| v.into_owned());
    match gt {
        None => {
            t.sai(ten);
            Ok(String::new())
        }
        Some(v) if v.contains('\0') => Err(Loi::Nhuong("tham số có NUL")),
        Some(v) => Ok(v),
    }
}

/// routers/bao_cao._require_report: báo cáo (404) + quyền sửa ở địa bàn của nó → (địa bàn, duong_dan).
async fn bao_cao_sua(g: &mut Ghi<'_>, id: i64) -> Kq<(i64, String)> {
    let r = sqlx::query("SELECT dia_ban_id, duong_dan FROM bao_cao WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(r) = r else {
        return Err(khong_co("Không có báo cáo này."));
    };
    let dia_ban: i64 = r.try_get("dia_ban_id")?;
    g.kiem_quyen(dia_ban, true).await?;
    Ok((dia_ban, r.try_get("duong_dan")?))
}

/// `h.get(khoa) or ''` của dict hồ sơ trong `kiem` (không qua pydantic): chữ đúng độ dài cột; kiểu khác mà đúng (bản Python ghi số vào cột
/// chữ — lỗi), chữ quá dài → nhường.
fn chu_kiem(h: &J, khoa: &str, dai: usize) -> Kq<String> {
    match h.lay(khoa) {
        v if !v.dung() => Ok(String::new()),
        J::Chu(s) if py::dai(s) <= dai => Ok(s.clone()),
        _ => Err(Loi::Nhuong("hồ sơ trong kiem dạng lạ")),
    }
}

/// `(bc.kiem or {}).get('ho_so') or {}` → hồ sơ (thứ tự khóa của JSONB, như psycopg đọc).
fn ho_so_kiem(kiem: &J) -> Kq<Vec<HoSo>> {
    let ho_so = kiem
        .dict_hay_trong()?
        .iter()
        .find(|(k, _)| k == "ho_so")
        .map_or(&J::Trong, |(_, v)| v);
    if !ho_so.dung() {
        return Ok(Vec::new());
    }
    let J::Dict(cap) = ho_so else {
        return Err(Loi::Nhuong("ho_so của kiem không phải dict"));
    };
    cap.iter()
        .map(|(ma, h)| {
            if !h.la_dict() {
                return Err(Loi::Nhuong("hồ sơ trong kiem dạng lạ"));
            }
            let dong = match h.lay("dong") {
                J::Trong => None,
                J::So(s) if s.bytes().enumerate().all(|(i, b)| b.is_ascii_digit() || (i == 0 && b == b'-')) => {
                    Some(s.parse::<i32>().map_err(|_| Loi::Nhuong("số dòng ngoài int4"))?)
                }
                _ => return Err(Loi::Nhuong("hồ sơ trong kiem dạng lạ")),
            };
            if py::dai(ma) > DAI_MA {
                return Err(Loi::Nhuong("mã hồ sơ dài hơn cột"));
            }
            Ok(HoSo {
                ma: ma.clone(),
                phien: chu_kiem(h, "phien", DAI_PHIEN)?,
                thon: chu_kiem(h, "thon", DAI_THON)?,
                dong,
                dau: chu_kiem(h, "dau", DAI_DAU)?,
            })
        })
        .collect()
}

/// POST /api/v1/bao-cao/{id}/ban-giao {ngay?, ghi_chu?} — quyền sửa; danh sách hồ sơ lấy từ báo cáo.
pub async fn danh_dau_bao_cao(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ngay = ngay_than(&t, "ngay")?;
    let ghi_chu = t.chu("ghi_chu", &CHU_GHI_CHU);
    let ghi_chu = t.mac_dinh("ghi_chu", ghi_chu, String::new());
    t.xong()?;
    let (dia_ban, duong_dan) = bao_cao_sua(g, id).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let kiem: Option<String> = sqlx::query_scalar("SELECT kiem::text FROM bao_cao WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let ho_so = ho_so_kiem(&kiem.as_deref().map_or(Ok(J::Trong), J::doc)?)?;
    if ho_so.is_empty() {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Báo cáo này không có hồ sơ nào trong BIEU 01 nên không có gì để bàn giao.",
            None,
        ));
    }
    let ngay = match ngay {
        Some(n) => n,
        None => hom_nay(g).await?,
    };
    let n = danh_dau(g, dia_ban, &duong_dan, ho_so, &ngay, &ghi_chu).await?;
    let ra = DaDanhDau {
        bao_cao: &duong_dan,
        ngay: &ngay,
        so_ho_so: n,
    };
    g.tra_lap(&lap, StatusCode::OK, &ra).await
}

/// DELETE /api/v1/bao-cao/{id}/ban-giao — quyền sửa.
pub async fn bo_danh_dau_bao_cao(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let (dia_ban, duong_dan) = bao_cao_sua(g, id).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let n = bo_danh_dau(g, dia_ban, &duong_dan).await?;
    g.tra_lap(
        &lap,
        StatusCode::OK,
        &DaBo {
            bao_cao: &duong_dan,
            so_ho_so: n,
        },
    )
    .await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn ho_so_cua_kiem_nhu_python() {
        let kiem = J::doc(r#"{"ho_so": {"B": {"phien": "p", "dong": 3}, "a": {"thon": "", "dong": null, "dau": 0}}}"#).unwrap();
        let ds = ho_so_kiem(&kiem).unwrap();
        assert_eq!(ds.len(), 2);
        assert_eq!((ds[0].ma.as_str(), ds[0].phien.as_str(), ds[0].dong), ("B", "p", Some(3)));
        assert_eq!((ds[1].dau.as_str(), ds[1].dong), ("", None));
        assert!(ho_so_kiem(&J::doc(r#"{"ho_so": {}}"#).unwrap()).unwrap().is_empty());
        assert!(ho_so_kiem(&J::doc(r#"{"ho_so": [1]}"#).unwrap()).is_err());
        assert!(ho_so_kiem(&J::doc(r#"{"ho_so": {"a": {"phien": 5}}}"#).unwrap()).is_err());
        assert!(ho_so_kiem(&J::doc(r#"{"ho_so": {"a": {"dong": 1.5}}}"#).unwrap()).is_err());
        assert!(ho_so_kiem(&J::doc("[]").unwrap()).is_err());
    }
}
