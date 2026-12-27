//! routers/tho.py phần đọc: máy thợ, hồ sơ quét chờ OCR, cây tệp của địa bàn, nhật ký trực tiếp của một việc (trung_tam/may_tho.py).

use std::collections::{BTreeMap, HashMap, HashSet};

use loi::py::{cac_dong, casefold, cat};
use serde::Serialize;
use sqlx::postgres::PgRow;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use crate::bang_py::{CAU_BAT_MAY_THO, START_WORKER_COMMAND};
use crate::csdl::{gio, json};
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::sql_gio;
use crate::xac_thuc::{dia_ban_duoc_xem, kiem_quyen};

// ------------------------------------------------------------------------------------------------------------ máy thợ
/// may_tho.PHUT_HOAT_DONG
pub(crate) const PHUT_HOAT_DONG: i32 = 10;

macro_rules! chon {
    ($dieu_kien:literal) => {
        concat!(
            "SELECT id, ten, nguoi_dung_id, ",
            sql_gio!("tao_luc"),
            " AS tao_luc, ",
            sql_gio!("dung_cuoi_luc"),
            " AS dung_cuoi_luc, dung_cuoi_luc >= clock_timestamp() - make_interval(mins => $1) AS hoat_dong, thong_tin
               FROM thiet_bi WHERE loai = 'tho' AND thu_hoi_luc IS NULL",
            $dieu_kien
        )
    };
}

pub(crate) use chon;

pub async fn danh_sach(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Viec {
        id: i64,
        loai: String,
        tien_do: i32,
        thong_bao: String,
    }
    #[derive(Serialize)]
    struct May {
        id: i64,
        ten: String,
        nguoi_dung_id: i64,
        tao_luc: String,
        dung_cuoi_luc: String,
        viec: Vec<Viec>,
    }
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let mut dang: HashMap<i64, Vec<Viec>> = HashMap::new();
    for r in sqlx::query("SELECT id, loai, tien_do, thong_bao, thiet_bi_nhan_id FROM viec WHERE trang_thai = 'dang_lam' ORDER BY id")
        .fetch_all(&mut *kn)
        .await?
    {
        if let Some(tb) = r.try_get::<Option<i64>, _>("thiet_bi_nhan_id")? {
            dang.entry(tb).or_default().push(Viec {
                id: r.try_get("id")?,
                loai: r.try_get("loai")?,
                tien_do: r.try_get("tien_do")?,
                thong_bao: r.try_get("thong_bao")?,
            });
        }
    }
    let ra = sqlx::query(chon!(" ORDER BY id"))
        .bind(PHUT_HOAT_DONG)
        .fetch_all(&mut *kn)
        .await?
        .iter()
        .map(|r| {
            let id = r.try_get("id")?;
            Ok(May {
                id,
                ten: r.try_get("ten")?,
                nguoi_dung_id: r.try_get("nguoi_dung_id")?,
                tao_luc: gio(r, "tao_luc")?,
                dung_cuoi_luc: gio(r, "dung_cuoi_luc")?,
                viec: dang.remove(&id).unwrap_or_default(),
            })
        })
        .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}

/// Một máy thợ còn hiệu lực.
pub(crate) struct MayTho {
    pub(crate) id: i64,
    pub(crate) ten: String,
    pub(crate) nguoi_dung_id: i64,
    dung_cuoi_luc: String,
    pub(crate) hoat_dong: bool,
    pub(crate) thong_tin: J,
}

pub(crate) fn ra_may(r: &PgRow) -> Kq<MayTho> {
    let thong_tin = J::cot(json(r, "thong_tin")?)?;
    thong_tin.dict_hay_trong()?;
    Ok(MayTho {
        id: r.try_get("id")?,
        ten: r.try_get("ten")?,
        nguoi_dung_id: r.try_get("nguoi_dung_id")?,
        dung_cuoi_luc: gio(r, "dung_cuoi_luc")?,
        hoat_dong: r.try_get("hoat_dong")?,
        thong_tin,
    })
}

impl MayTho {
    /// may_tho._ten_cua: máy thợ này mang tên máy `ten` (đã gọn) không.
    pub(crate) fn mang_ten(&self, ten: &str) -> Kq<bool> {
        let k = casefold(cat(ten));
        let mut cac = vec![
            self.thong_tin.lay("ten_may").chu_hay_rong()?,
            self.thong_tin.lay("ten_may_nb").chu_hay_rong()?,
        ];
        cac.extend(self.ten.strip_prefix("Máy thợ "));
        Ok(!k.is_empty() && cac.iter().any(|t| casefold(cat(t)) == k))
    }
}

pub async fn doi_ten(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct May {
        id: i64,
        ten: String,
        dung_cuoi_luc: String,
        thu_muc: J,
    }
    let (mut kn, _) = yc.vao().await?;
    let mut ra = Vec::new();
    for r in sqlx::query(chon!(" ORDER BY id")).bind(PHUT_HOAT_DONG).fetch_all(&mut *kn).await? {
        let m = ra_may(&r)?;
        let thu_muc = m.thong_tin.lay("thu_muc_doi_ten");
        if thu_muc.dung() {
            ra.push(May {
                id: m.id,
                thu_muc: thu_muc.clone(),
                ten: m.ten,
                dung_cuoi_luc: m.dung_cuoi_luc,
            });
        }
    }
    kn.tra(&ra).await
}

#[derive(Serialize)]
struct Llm {
    ok: bool,
    ly_do: String,
}

#[derive(Serialize)]
struct RaMay {
    id: i64,
    ten: String,
    ten_may: String,
    hoat_dong: bool,
    dung_cuoi_luc: String,
    may_nay: bool,
    llm: Option<Llm>,
}

/// may_tho.ra_may_tho
fn ra_may_tho(m: &MayTho, ten_may: &str) -> Kq<RaMay> {
    let llm = m.thong_tin.lay("llm");
    let llm = if llm.dung() && llm.la_dict() {
        let ly_do = llm.lay("ly_do").chu_hay_rong()?;
        Some(Llm {
            ok: llm.lay("ok").dung(),
            ly_do: ly_do.chars().take(300).collect(),
        })
    } else {
        None
    };
    Ok(RaMay {
        id: m.id,
        ten: m.ten.clone(),
        ten_may: m.thong_tin.lay("ten_may").chu_hay_rong()?.into(),
        hoat_dong: m.hoat_dong,
        dung_cuoi_luc: m.dung_cuoi_luc.clone(),
        may_nay: m.mang_ten(ten_may)?,
        llm,
    })
}

/// may_tho.chon_may_tho với mọi máy thợ còn hiệu lực (dùng gần nhất trước) → máy, hoặc câu khi không có.
pub(crate) fn chon_may_tho<'a>(cac: &'a [MayTho], nguoi_id: i64, ten_may: &str, cung_may: bool) -> Kq<(Option<&'a MayTho>, String)> {
    let cua_toi = cac.iter().filter(|m| m.nguoi_dung_id == nguoi_id);
    let ten_may = cat(ten_may);
    if ten_may.is_empty() {
        let chon = cua_toi.into_iter().find(|m| m.hoat_dong);
        let cau = format!("Bạn chưa có máy thợ nào đang chạy — {CAU_BAT_MAY_THO}.");
        return Ok((chon, if chon.is_some() { String::new() } else { cau }));
    }
    let mang = |m: &&MayTho| m.mang_ten(ten_may);
    let mut cung = Vec::new();
    for m in cua_toi {
        if mang(&m)? {
            cung.push(m);
        }
    }
    let mut cua_nguoi_khac = Vec::new();
    for m in cac {
        if mang(&m)? && m.nguoi_dung_id != nguoi_id {
            cua_nguoi_khac.push(m);
        }
    }
    let khac_dang_chay = cua_nguoi_khac.iter().any(|m| m.hoat_dong);
    if cung_may && !cung.iter().any(|m| m.hoat_dong) {
        cung.extend(cua_nguoi_khac);
    }
    if let Some(m) = cung.iter().find(|m| m.hoat_dong) {
        return Ok((Some(m), String::new()));
    }
    let cau = if !cung.is_empty() {
        format!("Máy thợ trên máy này ({ten_may}) không hỏi việc hơn {PHUT_HOAT_DONG} phút — bật lại: {CAU_BAT_MAY_THO}.")
    } else if !cung_may && khac_dang_chay {
        format!(
            "Máy thợ trên máy này ({ten_may}) đăng ký bằng Gmail khác — việc này chỉ chạy bằng máy thợ của chính bạn: trên máy này chạy \
             python -X utf8 -m trung_tam.tho dang-ky --may-chu <địa chỉ máy chủ> (lấy Gmail đang đăng nhập app) rồi {START_WORKER_COMMAND} \
             để máy thợ chạy bằng khóa mới."
        )
    } else {
        format!("Máy này ({ten_may}) chưa chạy máy thợ — {CAU_BAT_MAY_THO}.")
    };
    Ok((None, cau))
}

pub async fn cua_toi(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        quan_tri: bool,
        may: Vec<RaMay>,
        dich: Option<RaMay>,
        cau: String,
    }
    let tv = yc.truy_van();
    let ten_may: String = tv.chu("ten_may")?.unwrap_or_default().chars().take(100).collect();
    let cung_may = tv.co_khong("cung_may")?;
    let (mut kn, ai) = yc.vao().await?;
    let mut ra = Ra {
        quan_tri: ai.la_admin(),
        may: Vec::new(),
        dich: None,
        cau: String::new(),
    };
    if ai.la_admin() {
        let cac = sqlx::query(chon!(" ORDER BY thiet_bi.dung_cuoi_luc DESC, id DESC"))
            .bind(PHUT_HOAT_DONG)
            .fetch_all(&mut *kn)
            .await?
            .iter()
            .map(ra_may)
            .collect::<Kq<Vec<_>>>()?;
        let (dich, cau) = chon_may_tho(&cac, ai.nguoi_id, &ten_may, cung_may)?;
        ra.cau = cau;
        ra.dich = dich.map(|m| ra_may_tho(m, &ten_may)).transpose()?;
        ra.may = cac
            .iter()
            .filter(|m| m.nguoi_dung_id == ai.nguoi_id)
            .map(|m| ra_may_tho(m, &ten_may))
            .collect::<Kq<_>>()?;
    }
    kn.tra(&ra).await
}

// ------------------------------------------------------------------------------------------------------------ hồ sơ quét, cây tệp
pub async fn ho_so_quet(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let (loai, don_vi) = (tv.chu("loai")?.unwrap_or_default(), tv.chu("don_vi")?.unwrap_or_default());
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    if don_vi.is_empty() {
        let ra = cac_don_vi(&mut kn, id).await?;
        return kn.tra(&ra).await;
    }
    #[derive(Serialize)]
    struct Tep {
        duong: String,
        sha256: String,
        co: i64,
    }
    let ra = sqlx::query(
        "SELECT h.duong, t.sha256, t.co FROM ho_so_quet h JOIN tep t ON t.id = h.tep_id
          WHERE h.dia_ban_id = $1 AND h.loai = $2 AND h.don_vi = $3 ORDER BY h.duong",
    )
    .bind(id)
    .bind(if loai.is_empty() { "gcn" } else { loai })
    .bind(don_vi)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Tep {
            duong: r.try_get("duong")?,
            sha256: r.try_get("sha256")?,
            co: r.try_get("co")?,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}

#[derive(Serialize)]
struct DonVi {
    loai: String,
    don_vi: String,
    so_tep: usize,
    so_ho_so: usize,
}

/// ho_so_quet.cac_don_vi
async fn cac_don_vi(kn: &mut PgConnection, dia_ban_id: i64) -> Kq<Vec<DonVi>> {
    let mut dem: BTreeMap<(String, String), (usize, HashSet<String>)> = BTreeMap::new();
    for r in sqlx::query("SELECT loai, don_vi, duong FROM ho_so_quet WHERE dia_ban_id = $1")
        .bind(dia_ban_id)
        .fetch_all(kn)
        .await?
    {
        let d = dem.entry((r.try_get("loai")?, r.try_get("don_vi")?)).or_default();
        d.0 += 1;
        if let Some((dau, _)) = r.try_get::<&str, _>("duong")?.split_once('/') {
            d.1.insert(dau.to_string());
        }
    }
    Ok(dem
        .into_iter()
        .map(|((loai, don_vi), (so_tep, ho_so))| DonVi {
            loai,
            don_vi,
            so_tep,
            so_ho_so: ho_so.len(),
        })
        .collect())
}

pub async fn cay_tep(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Tep {
        duong: String,
        sha256: String,
        co: i64,
        phien_ban: i32,
        sua_luc: String,
    }
    let id = yc.id()?;
    let tv = yc.truy_van();
    let tien_to = tv.chu("tien_to")?.unwrap_or_default();
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let ra = sqlx::query(concat!(
        "SELECT d.duong, t.sha256, t.co, d.phien_ban, ",
        sql_gio!("d.sua_luc"),
        " AS sua_luc FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND starts_with(d.duong, $2) ORDER BY d.duong"
    ))
    .bind(id)
    .bind(tien_to)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Tep {
            duong: r.try_get("duong")?,
            sha256: r.try_get("sha256")?,
            co: r.try_get("co")?,
            phien_ban: r.try_get("phien_ban")?,
            sua_luc: gio(r, "sua_luc")?,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}

// ------------------------------------------------------------------------------------------------------------ nhật ký trực tiếp
/// core/logview.classify
fn lop(dong: &str) -> &'static str {
    const NHIEU: [&str; 4] = ["UserWarning", "warn(msg)", "Multiple definitions in dictionary", "site-packages"];
    let s = cat(dong);
    let bat_dau = |cac: &[&str]| cac.iter().any(|x| s.starts_with(x));
    if s.is_empty() || NHIEU.iter().any(|n| dong.contains(n)) {
        "dim"
    } else if s.starts_with('↳') {
        "sub"
    } else if bat_dau(&["✗", "Error"]) || s.contains("Traceback") || s.contains("CHƯA ĐẠT") {
        "err"
    } else if s.starts_with('⚠') {
        "warn"
    } else if bat_dau(&["✓", "✅"]) {
        "ok"
    } else if s.starts_with('⏱') {
        "done"
    } else if s.starts_with('[') && s.contains(']') {
        "step"
    } else if bat_dau(&["===", "---"]) {
        "rule"
    } else if bat_dau(&["•", "-", "📁", "📄", "📊"]) {
        "bullet"
    } else {
        ""
    }
}

pub async fn nhat_ky_truc_tiep(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Dong {
        so: i64,
        chu: String,
        lop: &'static str,
    }
    #[derive(Serialize)]
    struct Ra {
        nguon: &'static str,
        tong: i64,
        dau: i64,
        dong: Vec<Dong>,
        trang_thai: String,
        tien_do: i32,
        thong_bao: String,
    }
    const LA: Loi = Loi::Nhuong("nhật ký của việc dạng lạ");
    let id = yc.id()?;
    let sau = yc.truy_van().so("sau")?.unwrap_or(0);
    let (mut kn, ai) = yc.vao().await?;
    let Some(r) = sqlx::query(
        "SELECT dia_ban_id, trang_thai, tien_do, thong_bao, nhat_ky_truc_tiep,
                CASE WHEN jsonb_typeof(ket_qua) = 'object'
                     THEN jsonb_build_array(ket_qua -> 'canh_bao', ket_qua -> 'nhat_ky', ket_qua -> 'nhat_ky_chay') END AS chu
           FROM viec WHERE id = $1",
    )
    .bind(id)
    .fetch_optional(&mut *kn)
    .await?
    else {
        return Err(khong_co("Không có việc này."));
    };
    kiem_quyen(&mut kn, &ai, r.try_get("dia_ban_id")?, false).await?;
    // may_tho.doc_nhat_ky_truc_tiep
    let trang_thai: String = r.try_get("trang_thai")?;
    let nk = J::cot(json(&r, "nhat_ky_truc_tiep")?)?;
    let chu = match J::cot(json(&r, "chu")?)? {
        J::Ds(ds) => ds
            .iter()
            .filter_map(J::chu)
            .filter(|s| !s.is_empty())
            .collect::<Vec<_>>()
            .join("\n\n"),
        _ => String::new(),
    };
    let (ds, tong, nguon) = if nk.lay("dong").dung() && (["cho", "dang_lam"].contains(&trang_thai.as_str()) || chu.is_empty()) {
        let J::Ds(dong) = nk.lay("dong") else { return Err(LA) };
        let ds = dong.iter().map(|d| d.chu().map(String::from).ok_or(LA)).collect::<Kq<Vec<_>>>()?;
        let tong = match nk.lay("tong") {
            J::So(s) => s.parse().map_err(|_| LA)?,
            J::Trong => 0,
            _ => return Err(LA),
        };
        (ds, tong, "truc_tiep")
    } else {
        let ds: Vec<String> = cac_dong(&chu).map(String::from).collect();
        let tong = so(ds.len())?;
        let nguon = if ds.is_empty() { "" } else { "ket_qua" };
        (ds, tong, nguon)
    };
    // `tong` do máy thợ ghi: số cực lớn / cực nhỏ thì bản Python (số nguyên không giới hạn) mới tính đúng
    let dau = tong.checked_sub(so(ds.len())?).and_then(|x| x.checked_add(1)).ok_or(LA)?;
    let tu = sau.checked_add(1).ok_or(LA)?.max(dau);
    let bo = tu.checked_sub(dau).and_then(|x| usize::try_from(x).ok()).ok_or(LA)?;
    let ra = Ra {
        nguon,
        tong,
        dau,
        dong: ds
            .into_iter()
            .skip(bo)
            .zip(tu..)
            .map(|(chu, so)| Dong { so, lop: lop(&chu), chu })
            .collect(),
        trang_thai,
        tien_do: r.try_get("tien_do")?,
        thong_bao: r.try_get("thong_bao")?,
    };
    kn.tra(&ra).await
}

fn so(n: usize) -> Kq<i64> {
    i64::try_from(n).map_err(|_| Loi::Nhuong("số quá lớn"))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn lop_cua_dong() {
        for (d, l) in [
            ("  ", "dim"),
            ("x UserWarning: y", "dim"),
            ("  ↳ a", "sub"),
            ("✗ lỗi", "err"),
            ("a Traceback b", "err"),
            ("kết quả CHƯA ĐẠT", "err"),
            ("⚠ x", "warn"),
            ("✅ xong", "ok"),
            ("⏱ 3 giây", "done"),
            ("[1/2] x", "step"),
            ("[1/2 x", ""),
            ("--- x", "rule"),
            ("- x", "bullet"),
            ("📁 x", "bullet"),
            ("x", ""),
        ] {
            assert_eq!(lop(d), l, "{d}");
        }
    }

    fn may(id: i64, nguoi: i64, ten: &str, hoat_dong: bool) -> MayTho {
        MayTho {
            id,
            ten: format!("Máy thợ {ten}"),
            nguoi_dung_id: nguoi,
            dung_cuoi_luc: String::new(),
            hoat_dong,
            thong_tin: J::Trong,
        }
    }

    #[test]
    fn chon_may() {
        let cac = [may(1, 7, "A", false), may(2, 7, "B", true), may(3, 8, "a", true)];
        let chon = |ten, cung| {
            let (m, cau) = chon_may_tho(&cac, 7, ten, cung).unwrap();
            (m.map(|m| m.id), cau)
        };
        assert_eq!(chon("", false).0, Some(2));
        assert_eq!(chon(" b ", false).0, Some(2));
        assert!(chon("a", false).1.contains("không hỏi việc hơn 10 phút"));
        assert_eq!(chon("A", true).0, Some(3));
        assert!(chon("c", true).1.starts_with("Máy này (c) chưa chạy"));
        let chi_khac = [may(3, 8, "a", true)];
        assert!(chon_may_tho(&chi_khac, 7, "A", false).unwrap().1.contains("Gmail khác"));
        assert!(chon_may_tho(&[], 7, " ", false).unwrap().1.starts_with("Bạn chưa có máy thợ"));
    }
}
