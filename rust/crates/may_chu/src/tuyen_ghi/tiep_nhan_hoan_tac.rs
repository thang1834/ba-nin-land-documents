//! routers/tiep_nhan.hoan_tac → trung_tam/tiep_nhan_hoan_tac.hoan_tac — POST /api/v1/tiep-nhan/{id}/hoan-tac {luot, rev?} (CN-11): trả hồ
//! sơ về đúng như trước thao tác gần nhất, từ các hàng trước / sau của bảng tn_lich_su (trigger ghi).
//!
//! Khác cách làm của bản Python (ghi từng dòng rồi mới thấy lỗi, rollback): bản Rust MÔ PHỎNG cả lượt trong bộ nhớ trước — cùng thứ tự
//! (dòng tn_lich_su mới nhất về cũ nhất), cùng phép so của `_tra_cot` (số nguyên / thực bằng nhau như Python, giờ so theo thời điểm) — nên
//! 409 da_doi_sau / mat_anh và mọi chỗ nhường đều xảy ra TRƯỚC lệnh ghi đầu tiên. Rồi mới ghi, mỗi dòng một lệnh như mỗi lần `flush`
//! của bản Python (trigger để lại cùng các dòng tn_lich_su).
//!
//! Nhường Python: bìa đổi hình mà máy chủ sẽ đọc lại mã từ bìa (như các tuyến ghi khác của Tiếp nhận — cửa chưa xếp việc `doc_bia`);
//! trang đã xóa cần thêm lại mà tệp ảnh không có trên đĩa kho tệp (bản Python còn xét tệp đã lên Drive) hay kho tệp chưa đặt; giá trị
//! của hàng trong tn_lich_su dạng lạ.

use std::collections::HashMap;

use hyper::StatusCode;
use serde_json::json;
use serde_json::value::RawValue;
use sqlx::Row;
use sqlx::types::Json;

use super::than::Chu;
use super::tiep_nhan::{Hs, doc_rev, kiem_xoa, loi_409, nhat_ky, ra_ho_so, sua_va_phat, vao_viec};
use super::{Ghi, Rong, TraLoi};
use crate::json_py::{J, la_thuc};
use crate::loi_api::{Kq, Loi};
use crate::tuyen::tiep_nhan_lich_su::{TU_DONG, doc_hs, doc_nhom, gan_nhat, ly_do};

const CHU_LUOT: Chu = Chu {
    it: 1,
    nhieu: 60,
    mau: None,
};
/// tiep_nhan_hoan_tac.COT_HO_SO
const COT_HO_SO: [&str; 10] = [
    "thon",
    "ma",
    "khoa_ma",
    "ma_nguon",
    "can_kiem",
    "ly_do_kiem",
    "trang_thai",
    "mo_lai",
    "hoan_tat_luc",
    "gt_chep_tu",
];
/// tiep_nhan_hoan_tac.COT_TRANG
const COT_TRANG: [&str; 9] = ["loai", "stt", "tep_id", "rong", "cao", "xoay", "goc", "canh_bao", "op"];
const CAU_MOI: &str = "Hồ sơ vừa có thao tác mới hơn — xem lại lịch sử rồi hoàn tác.";
const CAU_DOI: &str = "Hồ sơ đã đổi sau thao tác này — không hoàn tác được.";
const CAU_MAT_ANH: &str = "Ảnh của trang đã xóa không còn trong kho tệp — không hoàn tác được.";

// ------------------------------------------------------------------------------------------------------------ so như Python
/// Số của JSON như Python: số nguyên so đúng từng chữ số, có số thực thì so bằng f64; bool là 1 / 0 (True == 1).
fn so(v: &J) -> Option<(Option<i128>, f64)> {
    match v {
        J::So(s) => Some((if la_thuc(s) { None } else { s.parse().ok() }, s.parse().ok()?)),
        J::Dung(b) => Some((Some(i128::from(*b)), f64::from(u8::from(*b)))),
        _ => None,
    }
}

/// `a == b` của hai giá trị Python đọc từ JSON.
fn bang(a: &J, b: &J) -> bool {
    match (a, b) {
        (J::Trong, J::Trong) => true,
        (J::Chu(x), J::Chu(y)) => x == y,
        (J::Dung(x), J::Dung(y)) => x == y,
        (J::So(_) | J::Dung(_), J::So(_) | J::Dung(_)) => match (so(a), so(b)) {
            (Some((Some(x), _)), Some((Some(y), _))) => x == y,
            (Some((_, x)), Some((_, y))) => x == y,
            _ => false,
        },
        (J::Ds(x), J::Ds(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| bang(p, q)),
        (J::Dict(x), J::Dict(y)) => {
            x.len() == y.len()
                && x.iter()
                    .all(|(k, v)| y.iter().find(|(l, _)| l == k).is_some_and(|(_, w)| bang(v, w)))
        }
        _ => false,
    }
}

fn so_nguyen(v: &J) -> Option<i64> {
    match v {
        J::So(s) if !la_thuc(s) => s.parse().ok(),
        _ => None,
    }
}

/// `_gia_tri(c, a) == _gia_tri(c, b)`: cột giờ so theo thời điểm (PostgreSQL đọc chữ ISO), cột khác như [`bang`].
async fn bang_cot(g: &mut Ghi<'_>, cot: &str, a: &J, b: &J) -> Kq<bool> {
    if cot != "hoan_tat_luc" {
        return Ok(bang(a, b));
    }
    let gio = |v: &J| match v {
        J::Trong => Ok(None),
        J::Chu(s) => Ok(Some(s.clone())),
        _ => Err(Loi::Nhuong("giờ trong lịch sử dạng lạ")),
    };
    let (x, y) = (gio(a)?, gio(b)?);
    if x.is_none() || y.is_none() {
        return Ok(x.is_none() && y.is_none());
    }
    Ok(sqlx::query_scalar("SELECT $1::text::timestamptz = $2::text::timestamptz")
        .bind(x)
        .bind(y)
        .fetch_one(&mut *g.kn)
        .await?)
}

fn dat(d: &mut J, khoa: &str, v: J) {
    if let J::Dict(ds) = d {
        match ds.iter_mut().find(|(k, _)| k == khoa) {
            Some(x) => x.1 = v,
            None => ds.push((khoa.into(), v)),
        }
    }
}

// ------------------------------------------------------------------------------------------------------------ mô phỏng
/// Một lệnh ghi, theo thứ tự bản Python flush.
enum Lenh {
    /// UPDATE tn_ho_so: các ô đặt lại (giá trị trước lượt).
    HoSo(J),
    /// DELETE tn_trang
    BoTrang(i64),
    /// INSERT tn_trang: hàng cũ (đã thay ho_so_id, op), op.
    ThemTrang(J, Option<String>),
    /// UPDATE tn_trang: id, các ô đặt lại.
    Trang(i64, J),
}

/// Một dòng tn_lich_su của lượt.
struct Hang {
    bang: String,
    viec: String,
    ban_ghi_id: i64,
    truoc: J,
    sau: J,
}

/// `_tra_cot`: ô lượt đó đổi phải còn đúng giá trị sau lượt (không thì 409) → các ô đặt lại; áp luôn vào `hien`.
async fn tra_cot(g: &mut Ghi<'_>, cac_cot: &[&str], x: &Hang, hien: &mut J) -> Kq<J> {
    let mut dat_lai = J::Dict(Vec::new());
    for c in cac_cot {
        let (cu, moi) = (x.truoc.lay(c).clone(), x.sau.lay(c));
        if bang_cot(g, c, &cu, moi).await? {
            continue;
        }
        if !bang_cot(g, c, &hien.lay(c).clone(), moi).await? {
            return Err(loi_409("da_doi_sau", CAU_DOI));
        }
        dat(hien, c, cu.clone());
        dat(&mut dat_lai, c, cu);
    }
    Ok(dat_lai)
}

/// tiep_nhan._hinh_bia trên các trang đang mô phỏng: (id, tệp, góc) của trang GCN 1 (theo stt, id).
fn hinh_bia(trang: &HashMap<i64, J>, ho_so_id: i64) -> Option<(i64, J, J)> {
    trang
        .iter()
        .filter(|(_, t)| so_nguyen(t.lay("ho_so_id")) == Some(ho_so_id) && t.lay("loai").chu() == Some("GCN"))
        .min_by_key(|(id, t)| (so_nguyen(t.lay("stt")).unwrap_or(i64::MAX), **id))
        .map(|(id, t)| (*id, t.lay("tep_id").clone(), t.lay("goc").clone()))
}

fn bia_bang(a: &Option<(i64, J, J)>, b: &Option<(i64, J, J)>) -> bool {
    match (a, b) {
        (None, None) => true,
        (Some((i, t, g)), Some((j, u, h))) => i == j && bang(t, u) && bang(g, h),
        _ => false,
    }
}

/// Tệp ảnh của trang cần thêm lại: không có dòng `tep` → 409 mat_anh (như bản Python); có mà không thấy trên đĩa kho tệp → nhường (bản
/// Python còn xét dấu đã lên Drive).
async fn kiem_tep(g: &mut Ghi<'_>, tep_id: i64) -> Kq<()> {
    let sha: Option<String> = sqlx::query_scalar("SELECT sha256 FROM tep WHERE id = $1")
        .bind(tep_id)
        .fetch_optional(&mut *g.kn)
        .await?;
    let Some(sha) = sha else {
        return Err(loi_409("mat_anh", CAU_MAT_ANH));
    };
    let Some(kho) = g.app.cau_hinh.kho_tep.as_ref() else {
        return Err(Loi::Nhuong("chưa đặt kho tệp"));
    };
    if sha.len() != 64 || !sha.bytes().all(|c| c.is_ascii_hexdigit()) {
        return Err(Loi::Nhuong("sha256 của tệp dạng lạ"));
    }
    if !kho.join(&sha[..2]).join(&sha[2..4]).join(&sha).is_file() {
        return Err(Loi::Nhuong("ảnh của trang không có trên đĩa kho tệp"));
    }
    Ok(())
}

/// Hàng cũ của trang đã xóa đủ cột để thêm lại như bản Python (không thì bản Python lỗi ràng buộc → nhường).
fn du_cot_them(cu: &J) -> bool {
    ["id", "stt", "tep_id", "rong", "cao", "xoay"]
        .iter()
        .all(|c| so_nguyen(cu.lay(c)).is_some())
        && cu.lay("loai").chu().is_some()
        && cu.lay("tao_luc").chu().is_some()
}

// ------------------------------------------------------------------------------------------------------------ tuyến
/// POST /api/v1/tiep-nhan/{id}/hoan-tac {luot, rev?} — quyền sửa; trả hồ sơ như các tuyến ghi khác của Tiếp nhận.
pub async fn hoan_tac(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let rev = doc_rev(&mut t);
    let luot = t.chu("luot", &CHU_LUOT);
    let luot = t.bat_buoc("luot", luot);
    t.xong()?;
    let h = match vao_viec(g, id, &mut lap, rev).await? {
        Ok(h) => h,
        Err(tl) => return Ok(tl),
    };
    let cac = doc_nhom(g.kn, id).await?;
    let gi = gan_nhat(&cac);
    let Some(nhom) = gi.map(|i| &cac[i]).filter(|n| n.luot == luot) else {
        return Err(loi_409("da_co_thao_tac_moi", CAU_MOI));
    };
    let hd: Vec<String> = nhom.hanh_dong().iter().map(|x| (*x).to_string()).collect();
    if hd.iter().any(|x| x == "huy") {
        kiem_xoa(g, &h, "hoàn tác lần hủy")?;
    }
    let hs = doc_hs(g.kn, id).await?.ok_or(Loi::Nhuong("hồ sơ vừa đọc không còn"))?;
    let ly = ly_do(g.kn, &g.ai, &hs, &cac, gi).await?;
    if !ly.is_empty() {
        return Err(loi_409("khong_hoan_tac_duoc", &ly));
    }
    let (lenh, doi_bia) = mo_phong(g, &h, &luot).await?;
    sqlx::query("SELECT set_config('banin.nguon', 'khoi_phuc', true)")
        .execute(&mut *g.kn)
        .await?;
    for l in &lenh {
        ghi_lenh(g, id, l).await?;
    }
    if doi_bia {
        sqlx::query(
            "UPDATE tn_ho_so SET bia_rev = coalesce(bia_rev, 0) + 1,
                    can_kiem = CASE WHEN ma_nguon = 'rapidocr' THEN true ELSE can_kiem END,
                    ly_do_kiem = CASE WHEN ma_nguon = 'rapidocr' THEN 'bia_doi' ELSE ly_do_kiem END
              WHERE id = $1",
        )
        .bind(id)
        .execute(&mut *g.kn)
        .await?;
    }
    let viec: Vec<&String> = hd.iter().filter(|x| !TU_DONG.contains(&x.as_str())).collect();
    nhat_ky(g, &h, "hoan_tac", None::<Rong>, Some(json!({ "luot": luot, "viec": viec }))).await?;
    sua_va_phat(g, id, "sua").await?;
    ra_ho_so(g, &lap, id, StatusCode::OK).await
}

/// Mô phỏng cả lượt như vòng `_tra` của bản Python → (các lệnh ghi, bìa đổi). Lỗi 409 / nhường ra ở đây, trước mọi lệnh ghi.
async fn mo_phong(g: &mut Ghi<'_>, h: &Hs, luot: &str) -> Kq<(Vec<Lenh>, bool)> {
    let hang = sqlx::query("SELECT bang, viec, ban_ghi_id, truoc, sau FROM tn_lich_su WHERE ho_so_id = $1 AND luot = $2 ORDER BY id DESC")
        .bind(h.id)
        .bind(luot)
        .fetch_all(&mut *g.kn)
        .await?
        .iter()
        .map(|r| {
            Ok(Hang {
                bang: r.try_get("bang")?,
                viec: r.try_get("viec")?,
                ban_ghi_id: r.try_get("ban_ghi_id")?,
                truoc: J::cot(r.try_get::<Option<Box<RawValue>>, _>("truoc")?)?,
                sau: J::cot(r.try_get::<Option<Box<RawValue>>, _>("sau")?)?,
            })
        })
        .collect::<Kq<Vec<_>>>()?;
    let hs_json: Box<RawValue> = sqlx::query_scalar("SELECT to_jsonb(t) - 'chuyen' - 'ma_ung_vien' FROM tn_ho_so t WHERE id = $1")
        .bind(h.id)
        .fetch_one(&mut *g.kn)
        .await?;
    let mut hs = J::doc(hs_json.get())?;
    let ids: Vec<i64> = hang.iter().filter(|x| x.bang == "tn_trang").map(|x| x.ban_ghi_id).collect();
    let mut trang: HashMap<i64, J> = HashMap::new();
    for r in sqlx::query("SELECT id, to_jsonb(t) - 'chuyen' - 'ma_ung_vien' AS j FROM tn_trang t WHERE ho_so_id = $1 OR id = ANY($2)")
        .bind(h.id)
        .bind(&ids)
        .fetch_all(&mut *g.kn)
        .await?
    {
        trang.insert(r.try_get("id")?, J::doc(r.try_get::<Box<RawValue>, _>("j")?.get())?);
    }
    let bia_truoc = hinh_bia(&trang, h.id);
    let mut lenh = Vec::new();
    for x in &hang {
        if x.bang == "tn_ho_so" {
            if x.ban_ghi_id == h.id && x.viec == "sua" {
                let dat_lai = tra_cot(g, &COT_HO_SO, x, &mut hs).await?;
                if !dat_lai.dict().is_empty() {
                    lenh.push(Lenh::HoSo(dat_lai));
                }
            }
            continue;
        }
        let cua_ho_so = |t: &J| so_nguyen(t.lay("ho_so_id")) == Some(h.id);
        match x.viec.as_str() {
            "them" => {
                if !trang.get(&x.ban_ghi_id).is_some_and(cua_ho_so) {
                    return Err(loi_409("da_doi_sau", CAU_DOI));
                }
                trang.remove(&x.ban_ghi_id);
                lenh.push(Lenh::BoTrang(x.ban_ghi_id));
            }
            "xoa" => {
                let cu = if x.truoc.la_dict() { x.truoc.clone() } else { J::Dict(Vec::new()) };
                if trang.contains_key(&x.ban_ghi_id) || !cua_ho_so(&cu) {
                    return Err(loi_409("da_doi_sau", CAU_DOI));
                }
                let tep_id = so_nguyen(cu.lay("tep_id")).ok_or(Loi::Nhuong("tep_id của trang dạng lạ"))?;
                kiem_tep(g, tep_id).await?;
                let op = match cu.lay("op") {
                    J::Trong => None,
                    J::Chu(s) => Some(s.clone()),
                    _ => return Err(Loi::Nhuong("op của trang dạng lạ")),
                };
                let op = op.filter(|o| o.is_empty() || !trang.values().any(|t| cua_ho_so(t) && t.lay("op").chu() == Some(o.as_str())));
                if !du_cot_them(&cu) {
                    return Err(Loi::Nhuong("hàng cũ của trang thiếu cột"));
                }
                let mut moi = cu.clone();
                dat(&mut moi, "ho_so_id", J::So(h.id.to_string()));
                dat(&mut moi, "op", op.clone().map_or(J::Trong, J::Chu));
                trang.insert(x.ban_ghi_id, moi);
                lenh.push(Lenh::ThemTrang(cu, op));
            }
            _ => {
                let Some(mut hien) = trang.get(&x.ban_ghi_id).filter(|t| cua_ho_so(t)).cloned() else {
                    return Err(loi_409("da_doi_sau", CAU_DOI));
                };
                let dat_lai = tra_cot(g, &COT_TRANG, x, &mut hien).await?;
                trang.insert(x.ban_ghi_id, hien);
                if !dat_lai.dict().is_empty() {
                    lenh.push(Lenh::Trang(x.ban_ghi_id, dat_lai));
                }
            }
        }
    }
    let doi_bia = !bia_bang(&bia_truoc, &hinh_bia(&trang, h.id));
    // routers/tiep_nhan._hen_doc_bia → tiep_nhan.can_doc_bia sau lượt: nhường TRƯỚC khi ghi
    let doc_bia = matches!(hs.lay("trang_thai").chu(), Some("dang_chup" | "cho_chuyen"))
        && !matches!(hs.lay("ma_nguon").chu(), Some("dien_thoai" | "tay"))
        && hinh_bia(&trang, h.id).is_some();
    if doi_bia && doc_bia {
        return Err(Loi::Nhuong("bìa đổi: bản Python đọc lại mã từ bìa sau khi ghi"));
    }
    Ok((lenh, doi_bia))
}

/// Một lệnh ghi (mỗi lệnh một câu, như mỗi lần flush của bản Python). Ô JSONB (goc, canh_bao) đặt None là JSON null như SQLAlchemy.
async fn ghi_lenh(g: &mut Ghi<'_>, ho_so_id: i64, l: &Lenh) -> Kq<()> {
    match l {
        Lenh::HoSo(dat_lai) => {
            sqlx::query(
                "UPDATE tn_ho_so t SET (thon, ma, khoa_ma, ma_nguon, can_kiem, ly_do_kiem, trang_thai, mo_lai, hoan_tat_luc, gt_chep_tu) =
                        (SELECT r.thon, r.ma, r.khoa_ma, r.ma_nguon, r.can_kiem, r.ly_do_kiem, r.trang_thai, r.mo_lai, r.hoan_tat_luc,
                                r.gt_chep_tu FROM jsonb_populate_record(t, $2) r)
                  WHERE t.id = $1",
            )
            .bind(ho_so_id)
            .bind(Json(dat_lai))
            .execute(&mut *g.kn)
            .await?;
        }
        Lenh::BoTrang(id) => {
            sqlx::query("DELETE FROM tn_trang WHERE id = $1")
                .bind(id)
                .execute(&mut *g.kn)
                .await?;
        }
        Lenh::ThemTrang(cu, op) => {
            sqlx::query(
                "INSERT INTO tn_trang (id, ho_so_id, op, tao_luc, loai, stt, tep_id, rong, cao, xoay, goc, canh_bao)
                 SELECT r.id, $2, $3, r.tao_luc, r.loai, r.stt, r.tep_id, r.rong, r.cao, r.xoay,
                        coalesce($1 -> 'goc', 'null'::jsonb), coalesce($1 -> 'canh_bao', 'null'::jsonb)
                   FROM jsonb_populate_record(NULL::tn_trang, $1) r",
            )
            .bind(Json(cu))
            .bind(ho_so_id)
            .bind(op)
            .execute(&mut *g.kn)
            .await?;
        }
        Lenh::Trang(id, dat_lai) => {
            sqlx::query(
                "UPDATE tn_trang t SET (loai, stt, tep_id, rong, cao, xoay, op) =
                        (SELECT r.loai, r.stt, r.tep_id, r.rong, r.cao, r.xoay, r.op FROM jsonb_populate_record(t, $2) r),
                        goc = coalesce($2 -> 'goc', t.goc), canh_bao = coalesce($2 -> 'canh_bao', t.canh_bao)
                  WHERE t.id = $1",
            )
            .bind(id)
            .bind(Json(dat_lai))
            .execute(&mut *g.kn)
            .await?;
        }
    }
    Ok(())
}
