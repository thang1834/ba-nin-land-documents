//! routers/viec.py — sáu tuyến ghi của hàng đợi việc (trung_tam/viec.py): người dùng tạo / hủy; máy làm việc ("thợ") nhận việc
//! (`FOR UPDATE SKIP LOCKED`, số lần nhận là "số rào", hạn thuê), gia hạn, báo xong / lỗi. Mỗi chuyển trạng thái phát sự kiện `viec` trong
//! cùng giao dịch, cùng thứ tự lệnh ghi như bản Python (sự kiện trước, nhật ký sau). Cột JSONB gán None ghi JSON null khi cột đang có giá
//! trị, giữ nguyên khi đang trống (thuộc tính không đổi thì SQLAlchemy không ghi) — `NULL_JSON`.

use hyper::StatusCode;
use serde::Serialize;
use serde_json::value::RawValue;

use super::than::{CHU_TU_DO, Chu, Co, Than, mau};
use super::{Ghi, NhatKy, TraLoi, tra, vi_pham_rang_buoc, xung_dot};
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::sql_gio;
use crate::tuyen::viec::{MOT, Viec, chon, ra_viec};

mau!(MAU_LOAI, r"^[a-z0-9_]{1,40}$");

/// viec.SO_LAN_TOI_DA
pub(super) const SO_LAN_TOI_DA: i32 = 3;
/// viec.GIAY_THUE_MAC_DINH; GIAY_THUE = Field(ge=30, le=3600)
const GIAY_THUE: (i64, i64, i64) = (300, 30, 3600);
/// viec.CHI_MAY_CHU
const CHI_MAY_CHU: &[&str] = &["buoc_1"];
const DANG_MO: [&str; 2] = ["cho", "dang_lam"];
const LO: (i64, i64) = (i64::MIN, i64::MAX);

const CHU_LOAI: Chu = Chu {
    mau: Some(&MAU_LOAI),
    ..CHU_TU_DO
};
const CHU_KHOA_TRUNG: Chu = Chu {
    it: 1,
    nhieu: 200,
    mau: None,
};
const CHU_THONG_BAO: Chu = Chu {
    it: 0,
    nhieu: 500,
    mau: None,
};
const CHU_LOI: Chu = Chu {
    it: 1,
    nhieu: 1000,
    mau: None,
};

/// Biểu thức SQL: cột JSONB gán None qua ORM (JSON null nếu đang có giá trị, trống thì để trống).
macro_rules! null_json {
    ($cot:literal) => {
        concat!($cot, " = CASE WHEN ", $cot, " IS NULL THEN NULL ELSE 'null'::jsonb END")
    };
}

/// Việc đọc lại sau khi ghi, tham_so / ket_qua viết gọn như JSONResponse của dict Python đọc từ JSONB (`","` / `":"`, số thực theo repr)
/// — thân trả lời (cả `hien_tai` của 409) trùng từng byte; sự kiện, nhật ký, phản hồi đã lưu qua JSONB nên khoảng trắng không đổi gì.
pub(super) async fn doc_viec(g: &mut Ghi<'_>, id: i64) -> Kq<Viec> {
    let r = sqlx::query(MOT).bind(id).fetch_one(&mut *g.kn).await?;
    chuan(ra_viec(&r)?)
}

fn chuan(mut v: Viec) -> Kq<Viec> {
    v.tham_so = chuan_json(v.tham_so.take())?;
    v.ket_qua = chuan_json(v.ket_qua.take())?;
    Ok(v)
}

fn chuan_json(v: Option<Box<RawValue>>) -> Kq<Option<Box<RawValue>>> {
    v.map(|r| RawValue::from_string(super::than_gon(r.get())?).map_err(|_| Loi::Nhuong("JSON đọc lại hỏng")))
        .transpose()
}

/// nhat_ky.anh(v, routers/viec.COT_NHAT_KY)
#[derive(Serialize)]
struct AnhViec<'a> {
    loai: &'a str,
    phien_ocr_id: Option<i64>,
    khoa_trung: Option<&'a str>,
    tham_so: Option<&'a RawValue>,
    trang_thai: &'a str,
    thiet_bi_nhan_id: Option<i64>,
    so_lan_nhan: i32,
    loi: Option<&'a str>,
}

/// routers/viec._ghi: nhật ký của việc.
async fn ghi_nhat_ky(g: &mut Ghi<'_>, hanh_dong: &str, v: &Viec) -> Kq<()> {
    let sau = AnhViec {
        loai: &v.loai,
        phien_ocr_id: v.phien_ocr_id,
        khoa_trung: v.khoa_trung.as_deref(),
        tham_so: v.tham_so.as_deref(),
        trang_thai: &v.trang_thai,
        thiet_bi_nhan_id: v.thiet_bi_nhan_id,
        so_lan_nhan: v.lan_nhan,
        loi: v.loi.as_deref(),
    };
    g.nhat_ky(NhatKy {
        hanh_dong,
        doi_tuong: "viec",
        doi_tuong_id: Some(v.id.to_string()),
        truoc: None::<super::Rong>,
        sau: Some(sau),
        dia_ban_id: Some(v.dia_ban_id),
    })
    .await
}

/// viec._phat sau khi ghi: đọc lại rồi phát sự kiện `viec`.
pub(super) async fn phat_viec(g: &mut Ghi<'_>, id: i64, loai: &str) -> Kq<Viec> {
    let v = doc_viec(g, id).await?;
    g.phat(loai, "viec", v.id, v.dia_ban_id, &v).await?;
    Ok(v)
}

/// int có ràng buộc ge / le: ngoài khoảng → lỗi của trường (pydantic greater_than_equal / less_than_equal).
pub(super) fn so_khoang(t: &mut Than, ten: &'static str, nho: i64, lon: i64) -> Co<i64> {
    match t.so(ten, LO.0, LO.1) {
        Co::Gt(x) if !(nho..=lon).contains(&x) => {
            t.sai(ten);
            Co::Loi
        }
        co => co,
    }
}

/// `bool(ts.get(khoa))` — dict JSON giữ khóa lặp như văn bản: giá trị sau thắng (dict của json.loads).
fn dung(ts: &J, khoa: &str) -> bool {
    ts.dict().iter().rev().find(|(k, _)| k == khoa).is_some_and(|(_, v)| v.dung())
}

/// may_tho.dung_llm
fn dung_llm(loai: &str, ts: &J) -> bool {
    match loai {
        "ocr" => !dung(ts, "chi_tao_ra_soat") && (dung(ts, "don_vi") || dung(ts, "thon")),
        "doi_ten_doc" => dung(ts, "llm"),
        _ => false,
    }
}

// ------------------------------------------------------------------------------------------------------------ người dùng
/// POST /api/v1/dia-ban/{id}/viec {loai, tham_so?, phien_ocr_id?, khoa_trung?} — quyền sửa; 201.
pub async fn tao(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let loai = t.chu("loai", &CHU_LOAI);
    let loai = t.bat_buoc("loai", loai);
    let tham_so = t.dict_py("tham_so");
    let tham_so = t.mac_dinh("tham_so", tham_so, "{}".to_string());
    let phien_ocr_id = t.so("phien_ocr_id", LO.0, LO.1);
    let phien_ocr_id = Than::hay_rong(phien_ocr_id).flatten();
    let khoa_trung = t.chu("khoa_trung", &CHU_KHOA_TRUNG);
    let khoa_trung = Than::hay_rong(khoa_trung).flatten();
    t.xong()?;
    let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM dia_ban WHERE id = $1)")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    if !co {
        return Err(khong_co("Không có địa bàn này."));
    }
    g.kiem_quyen(id, true).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    if let Some(po) = phien_ocr_id {
        let cua: Option<i64> = sqlx::query_scalar("SELECT dia_ban_id FROM phien_ocr WHERE id = $1")
            .bind(po)
            .fetch_optional(&mut *g.kn)
            .await?;
        if cua != Some(id) {
            return Err(api(
                StatusCode::UNPROCESSABLE_ENTITY,
                "du_lieu_sai",
                "Phiên OCR này không thuộc địa bàn.",
                Some(("truong", "phien_ocr_id".into())),
            ));
        }
    }
    let ts = J::doc(&tham_so)?;
    if (dung_llm(&loai, &ts) || ts.dict().iter().any(|(k, _)| k == "may_tho_cua" || k == "duong_dan")) && !g.ai.la_admin() {
        return Err(api(
            StatusCode::FORBIDDEN,
            "chi_quan_tri_llm",
            "Chạy OCR (gọi model OCR qua 9router) chỉ quản trị viên xếp được — nhờ quản trị viên chạy.",
            None,
        ));
    }
    // viec.tao: thêm trong SAVEPOINT (begin_nested) — trùng khoa_trung đang mở thì trả 409 da_co kèm việc đó
    sqlx::query("SAVEPOINT viec_tao").execute(&mut *g.kn).await?;
    let them = sqlx::query_scalar::<_, i64>(
        "INSERT INTO viec (dia_ban_id, loai, tham_so, phien_ocr_id, khoa_trung, nguoi_tao_id, khong_truoc)
         VALUES ($1, $2, $3::jsonb, $4, $5, $6, NULL) RETURNING id",
    )
    .bind(id)
    .bind(&loai)
    .bind(&tham_so)
    .bind(phien_ocr_id)
    .bind(khoa_trung.as_deref())
    .bind(g.ai.nguoi_id)
    .fetch_one(&mut *g.kn)
    .await;
    let viec_id = match them {
        Ok(v) => v,
        Err(e) if vi_pham_rang_buoc(&e) && khoa_trung.is_some() => {
            sqlx::query("ROLLBACK TO SAVEPOINT viec_tao").execute(&mut *g.kn).await?;
            let cu = sqlx::query(chon!(
                "ket_qua",
                "dia_ban_id = $1 AND khoa_trung = $2 AND trang_thai IN ('cho', 'dang_lam')"
            ))
            .bind(id)
            .bind(khoa_trung.as_deref())
            .fetch_optional(&mut *g.kn)
            .await?;
            let Some(cu) = cu else { return Err(e.into()) };
            let cau = "Việc này đang chờ hoặc đang chạy rồi — chờ nó xong (hoặc hủy nó) rồi tạo lại.";
            return xung_dot("da_co", cau, &chuan(ra_viec(&cu)?)?);
        }
        Err(e) => return Err(e.into()),
    };
    sqlx::query("RELEASE SAVEPOINT viec_tao").execute(&mut *g.kn).await?;
    let v = phat_viec(g, viec_id, "them").await?;
    ghi_nhat_ky(g, "them", &v).await?;
    g.tra_lap(&lap, StatusCode::CREATED, &v).await
}

/// POST /api/v1/viec/{id}/huy — quyền sửa ở địa bàn của việc; việc đã kết thúc → 409.
pub async fn huy(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let dia_ban: Option<i64> = sqlx::query_scalar("SELECT dia_ban_id FROM viec WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(dia_ban) = dia_ban else {
        return Err(khong_co("Không có việc này."));
    };
    g.kiem_quyen(dia_ban, true).await?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let v = khoa(g, id).await?;
    if !DANG_MO.contains(&v.trang_thai.as_str()) {
        return xung_dot("viec_da_ket_thuc", "Việc này đã kết thúc, không hủy được nữa.", &v);
    }
    sqlx::query("UPDATE viec SET trang_thai = 'huy', xong_luc = now(), han_thue = NULL WHERE id = $1")
        .bind(id)
        .execute(&mut *g.kn)
        .await?;
    let v = phat_viec(g, id, "sua").await?;
    ghi_nhat_ky(g, "huy", &v).await?;
    g.tra_lap(&lap, StatusCode::OK, &v).await
}

// ------------------------------------------------------------------------------------------------------------ máy làm việc
/// viec._khoa: khóa dòng việc (SELECT … FOR UPDATE), không có → 404.
async fn khoa(g: &mut Ghi<'_>, id: i64) -> Kq<Viec> {
    let r = sqlx::query(chon!("ket_qua", "id = $1 FOR UPDATE"))
        .bind(id)
        .fetch_optional(&mut *g.kn)
        .await?;
    match r {
        Some(r) => chuan(ra_viec(&r)?),
        None => Err(khong_co("Không có việc này.")),
    }
}

/// Kết quả của viec._dang_giu: việc đã khóa, hoặc 409 mat_viec (trả lời rồi rollback).
pub(super) enum Giu {
    Co(Box<Viec>),
    Mat(TraLoi),
}

/// viec._dang_giu: việc thiết bị này đang giữ đúng lần nhận `lan_nhan`.
pub(super) async fn dang_giu(g: &mut Ghi<'_>, id: i64, lan_nhan: i64) -> Kq<Giu> {
    let v = khoa(g, id).await?;
    if v.trang_thai == "dang_lam" && v.thiet_bi_nhan_id == Some(g.ai.thiet_bi_id) && i64::from(v.lan_nhan) == lan_nhan {
        return Ok(Giu::Co(Box::new(v)));
    }
    let cau =
        "Máy này không còn giữ việc đó (việc đã bị hủy, đã xong, hoặc hết hạn thuê và máy khác đã nhận) — dừng làm, không gửi kết quả.";
    Ok(Giu::Mat(xung_dot("mat_viec", cau, &v)?))
}

/// viec.gia_han → việc sau khi lùi hạn thuê (sự kiện chỉ khi tiến độ / câu tiến độ đổi), hoặc 409 mat_viec.
pub(super) async fn lui_han(
    g: &mut Ghi<'_>,
    id: i64,
    lan_nhan: i64,
    giay_thue: i64,
    tien_do: Option<i64>,
    thong_bao: Option<&str>,
) -> Kq<Result<Viec, TraLoi>> {
    let v = match dang_giu(g, id, lan_nhan).await? {
        Giu::Co(v) => v,
        Giu::Mat(tl) => return Ok(Err(tl)),
    };
    let doi = tien_do.is_some_and(|x| x != i64::from(v.tien_do)) || thong_bao.is_some_and(|x| x != v.thong_bao);
    sqlx::query(
        "UPDATE viec SET han_thue = now() + make_interval(secs => $2::float8), tien_do = coalesce($3, tien_do),
                         thong_bao = coalesce($4, thong_bao)
          WHERE id = $1",
    )
    .bind(id)
    .bind(giay_thue)
    .bind(
        tien_do
            .map(i32::try_from)
            .transpose()
            .map_err(|_| Loi::Nhuong("tiến độ ngoài khoảng"))?,
    )
    .bind(thong_bao)
    .execute(&mut *g.kn)
    .await?;
    Ok(Ok(if doi {
        phat_viec(g, id, "sua").await?
    } else {
        doc_viec(g, id).await?
    }))
}

/// Tên máy + tình trạng 9router máy thợ báo khi hỏi việc (routers/viec.MayBao).
struct MayBao {
    ten_may: String,
    ten_may_nb: String,
    llm: Option<(bool, String)>,
}

fn doc_may(t: &mut Than) -> Option<MayBao> {
    let may = t.con("may");
    let Co::Gt(mut c) = may else { return None };
    let chu100 = Chu {
        it: 0,
        nhieu: 100,
        mau: None,
    };
    let ten_may = c.chu("ten_may", &chu100);
    let ten_may = c.mac_dinh("ten_may", ten_may, String::new());
    let ten_may_nb = c.chu("ten_may_nb", &chu100);
    let ten_may_nb = c.mac_dinh("ten_may_nb", ten_may_nb, String::new());
    let llm = match c.con("llm") {
        Co::Gt(mut l) => {
            let ok = l.co_khong("ok");
            let ok = l.mac_dinh("ok", ok, false);
            let ly_do = l.chu(
                "ly_do",
                &Chu {
                    it: 0,
                    nhieu: 300,
                    mau: None,
                },
            );
            let ly_do = l.mac_dinh("ly_do", ly_do, String::new());
            c.nhan_con(l);
            Some((ok, ly_do))
        }
        _ => None,
    };
    t.nhan_con(c);
    Some(MayBao { ten_may, ten_may_nb, llm })
}

/// may_tho.luu_trang_thai: tên máy (khác rỗng) + 9router đè lên thiet_bi.thong_tin, chỉ ghi khi đổi.
async fn luu_trang_thai(g: &mut Ghi<'_>, may: &MayBao) -> Kq<()> {
    let mut moi = serde_json::Map::new();
    for (k, v) in [("ten_may", &may.ten_may), ("ten_may_nb", &may.ten_may_nb)] {
        if !v.is_empty() {
            moi.insert(k.into(), v.as_str().into());
        }
    }
    if let Some((ok, ly_do)) = &may.llm {
        moi.insert("llm".into(), serde_json::json!({"ok": ok, "ly_do": ly_do}));
    }
    let tb = g.ai.thiet_bi_id;
    let loai: Option<String> = sqlx::query_scalar("SELECT jsonb_typeof(thong_tin) FROM thiet_bi WHERE id = $1")
        .bind(tb)
        .fetch_one(&mut *g.kn)
        .await?;
    if loai.as_deref().is_some_and(|l| l != "object" && l != "null") {
        return Err(Loi::Nhuong("thong_tin của thiết bị không phải dict"));
    }
    sqlx::query(
        "UPDATE thiet_bi SET thong_tin = coalesce(nullif(thong_tin, 'null'::jsonb), '{}'::jsonb) || $2::jsonb
          WHERE id = $1 AND coalesce(nullif(thong_tin, 'null'::jsonb), '{}'::jsonb) || $2::jsonb
                            <> coalesce(nullif(thong_tin, 'null'::jsonb), '{}'::jsonb)",
    )
    .bind(tb)
    .bind(serde_json::Value::Object(moi).to_string())
    .execute(&mut *g.kn)
    .await?;
    Ok(())
}

macro_rules! loc_nhan {
    ($dia_ban:literal) => {
        concat!(
            "loai = ANY($1) AND (tham_so ->> 'may_tho' IS NULL OR tham_so ->> 'may_tho' = $2) ",
            "AND (tham_so ->> 'may_tho_cua' IS NULL OR tham_so ->> 'may_tho_cua' = $3)",
            $dia_ban
        )
    };
}

macro_rules! hai_cau {
    ($dau:literal, $cuoi:literal) => {
        [
            concat!($dau, loc_nhan!(""), $cuoi),
            concat!($dau, loc_nhan!(" AND dia_ban_id = $4"), $cuoi),
        ]
    };
}

/// Việc quá hạn thuê đã nhận đủ SO_LAN_TOI_DA lần (thứ tự như câu của bản Python: không ORDER BY).
const HONG_HAN: [&str; 2] = hai_cau!(
    "SELECT id, so_lan_nhan FROM viec WHERE ",
    " AND trang_thai = 'dang_lam' AND han_thue < now() AND so_lan_nhan >= 3 FOR UPDATE SKIP LOCKED"
);
const CHO_NHAN: [&str; 2] = hai_cau!(
    "SELECT id FROM viec WHERE ",
    " AND ((trang_thai = 'cho' AND (khong_truoc IS NULL OR khong_truoc <= now())) OR (trang_thai = 'dang_lam' AND han_thue < now()))
     ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"
);

/// POST /api/v1/viec/nhan {loai: [...], dia_ban_id?, giay_thue?, may?} — quản trị viên / máy thợ → {viec: … | null}.
pub async fn nhan(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let loai = match t.ds_chu("loai") {
        Co::Gt(ds) => {
            t.kiem_dai("loai", &ds, 1, 20);
            ds
        }
        co => t.bat_buoc("loai", co),
    };
    let dia_ban_id = t.so("dia_ban_id", LO.0, LO.1);
    let dia_ban_id = Than::hay_rong(dia_ban_id).flatten();
    let giay = so_khoang(&mut t, "giay_thue", GIAY_THUE.1, GIAY_THUE.2);
    let giay = t.mac_dinh("giay_thue", giay, GIAY_THUE.0);
    let may = doc_may(&mut t);
    t.xong()?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    if let (Some(may), true) = (&may, g.tho) {
        luu_trang_thai(g, may).await?;
    }
    let loai: Vec<String> = loai.into_iter().filter(|x| !CHI_MAY_CHU.contains(&x.as_str())).collect();
    let i = usize::from(dia_ban_id.is_some());
    let (tb, nd) = (g.ai.thiet_bi_id.to_string(), g.ai.nguoi_id.to_string());
    let mut cau = sqlx::query_as::<_, (i64, i32)>(HONG_HAN[i]).bind(&loai).bind(&tb).bind(&nd);
    if let Some(d) = dia_ban_id {
        cau = cau.bind(d); // câu lọc địa bàn chỉ có ở bản thứ hai, như bản Python thêm điều kiện khi có dia_ban_id
    }
    let hong = cau.fetch_all(&mut *g.kn).await?;
    for (id, so_lan) in hong {
        let cau = format!(
            "Máy làm việc này đã ngừng giữa chừng {so_lan} lần nên không giao lại nữa — xem máy chạy việc, rồi tạo lại việc nếu vẫn cần."
        );
        sqlx::query("UPDATE viec SET trang_thai = 'loi', xong_luc = now(), han_thue = NULL, loi = $2 WHERE id = $1")
            .bind(id)
            .bind(cau)
            .execute(&mut *g.kn)
            .await?;
        phat_viec(g, id, "sua").await?;
    }
    let mut cau = sqlx::query_scalar::<_, i64>(CHO_NHAN[i]).bind(&loai).bind(&tb).bind(&nd);
    if let Some(d) = dia_ban_id {
        cau = cau.bind(d);
    }
    let chon = cau.fetch_optional(&mut *g.kn).await?;
    let viec = match chon {
        None => None,
        Some(id) => {
            sqlx::query(concat!(
                "UPDATE viec SET trang_thai = 'dang_lam', thiet_bi_nhan_id = $2, so_lan_nhan = so_lan_nhan + 1,
                        han_thue = now() + make_interval(secs => $3::float8), bat_dau_luc = now(), tien_do = 0, thong_bao = '', ",
                null_json!("nhat_ky_truc_tiep"),
                " WHERE id = $1"
            ))
            .bind(id)
            .bind(g.ai.thiet_bi_id)
            .bind(giay)
            .execute(&mut *g.kn)
            .await?;
            let v = phat_viec(g, id, "sua").await?;
            ghi_nhat_ky(g, "nhan", &v).await?;
            Some(v)
        }
    };
    #[derive(Serialize)]
    struct Ra {
        viec: Option<Viec>,
    }
    g.tra_lap(&lap, StatusCode::OK, &Ra { viec }).await
}

/// POST /api/v1/viec/{id}/gia-han {lan_nhan, giay_thue?, tien_do?, thong_bao?} — máy đang giữ việc; không Idempotency-Key.
pub async fn gia_han(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut t = g.than()?;
    let lan_nhan = t.so("lan_nhan", LO.0, LO.1);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let giay = so_khoang(&mut t, "giay_thue", GIAY_THUE.1, GIAY_THUE.2);
    let giay = t.mac_dinh("giay_thue", giay, GIAY_THUE.0);
    let tien_do = so_khoang(&mut t, "tien_do", 0, 100);
    let tien_do = Than::hay_rong(tien_do).flatten();
    let thong_bao = t.chu("thong_bao", &CHU_THONG_BAO);
    let thong_bao = Than::hay_rong(thong_bao).flatten();
    t.xong()?;
    match lui_han(g, id, lan_nhan, giay, tien_do, thong_bao.as_deref()).await? {
        Ok(v) => tra(StatusCode::OK, &v),
        Err(tl) => Ok(tl),
    }
}

/// POST /api/v1/viec/{id}/xong {lan_nhan, ket_qua?}
pub async fn xong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let lan_nhan = t.so("lan_nhan", LO.0, LO.1);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let ket_qua = t.dict_py("ket_qua");
    let ket_qua = Than::hay_rong(ket_qua).flatten();
    t.xong()?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    if let Giu::Mat(tl) = dang_giu(g, id, lan_nhan).await? {
        return Ok(tl);
    }
    sqlx::query(concat!(
        "UPDATE viec SET trang_thai = 'xong', tien_do = 100, xong_luc = now(), han_thue = NULL,
                ket_qua = CASE WHEN $2::text IS NOT NULL THEN $2::jsonb WHEN ket_qua IS NULL THEN NULL ELSE 'null'::jsonb END, ",
        null_json!("nhat_ky_truc_tiep"),
        " WHERE id = $1"
    ))
    .bind(id)
    .bind(ket_qua)
    .execute(&mut *g.kn)
    .await?;
    let v = phat_viec(g, id, "sua").await?;
    ghi_nhat_ky(g, "xong", &v).await?;
    g.tra_lap(&lap, StatusCode::OK, &v).await
}

/// POST /api/v1/viec/{id}/loi {lan_nhan, loi, thu_lai?, ket_qua?} — thu_lai và còn lượt → về hàng đợi; không thì `loi`.
pub async fn bao_loi(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let lan_nhan = t.so("lan_nhan", LO.0, LO.1);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let cau = t.chu("loi", &CHU_LOI);
    let cau = t.bat_buoc("loi", cau);
    let thu_lai = t.co_khong("thu_lai");
    let thu_lai = t.mac_dinh("thu_lai", thu_lai, false);
    let ket_qua = t.dict_py("ket_qua");
    let ket_qua = Than::hay_rong(ket_qua).flatten();
    t.xong()?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let v = match dang_giu(g, id, lan_nhan).await? {
        Giu::Co(v) => v,
        Giu::Mat(tl) => return Ok(tl),
    };
    if thu_lai && v.lan_nhan < SO_LAN_TOI_DA {
        sqlx::query("UPDATE viec SET trang_thai = 'cho', thiet_bi_nhan_id = NULL, han_thue = NULL, thong_bao = $2 WHERE id = $1")
            .bind(id)
            .bind(&cau)
            .execute(&mut *g.kn)
            .await?;
    } else {
        sqlx::query(
            "UPDATE viec SET trang_thai = 'loi', loi = $2, xong_luc = now(), han_thue = NULL,
                    ket_qua = CASE WHEN $3::text IS NULL THEN ket_qua ELSE $3::jsonb END
              WHERE id = $1",
        )
        .bind(id)
        .bind(&cau)
        .bind(ket_qua)
        .execute(&mut *g.kn)
        .await?;
    }
    let v = phat_viec(g, id, "sua").await?;
    ghi_nhat_ky(g, "loi", &v).await?;
    g.tra_lap(&lap, StatusCode::OK, &v).await
}
