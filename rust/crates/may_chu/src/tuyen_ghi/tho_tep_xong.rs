//! POST /api/v1/tho/viec/{id}/tep-xong (routers/tho.tep_xong = may_tho.ap_ket_qua_tep): máy thợ đang giữ việc đọc bản đồ (`doc_ban_do`)
//! báo xong — trong CÙNG giao dịch: file kết quả vào cây tệp của địa bàn (`tep_dia_ban.ghi_ket_qua`: bản đang có khác bản lúc kéo → ghi
//! sang `<tên> (xung đột <giờ>).<đuôi>`), tờ `ban_do/<bộ>/<tờ>.json` vào bảng to_ban_do (`ap_to_ban_do` = `ban_do.dong_goi_to` + `ap_to`:
//! JSON gọn nén gzip mức 6 như `gzip.compress(…, mtime=0)`, tờ không đổi thì bỏ) + nhật ký / sự kiện `ban_do` (`bao_doi`), nhật ký
//! `tho_tep` + sự kiện `tep_dia_ban`, rồi báo xong như `viec.xong` (kết quả = `ket_qua` gửi lên + tóm tắt). Thứ tự lệnh ghi như bản Python.
//!
//! Nhường Python trước lệnh ghi đầu tiên: việc Bước 1 (chạy trên máy chủ — tóm tắt nhật ký bằng `core.tien_trinh`, phân loại đọc
//! xlsx), `tham_so` thiếu / sai kiểu `bo` / `dgn`, tệp kết quả chỉ còn trên Drive, đường dẫn `chuan_duong` từ chối (câu lỗi có `repr` của
//! Python), lỗi lồng trong danh sách tệp, `ket_qua` không phải dict, tờ JSON không đọc / không đóng gói được như bản Python (bản Python ghi
//! câu `tờ …: <lỗi>` vào kết quả — để nó làm), `ket_qua` không ghi được JSONB (chữ có NUL). Nhường SAU khi đã ghi cây tệp (giao dịch
//! bỏ sạch, chỉ tốn số id; bản Python làm lại): tờ hơn 2³¹ thửa (cột so_thua int).

use chrono::{TimeDelta, Utc};
use hyper::StatusCode;
use serde::Serialize;
use sqlx::Row;
use std::io::Write as _;
use std::path::Path;

use super::nhap::{self, Kq3, chuan_duong, dict_tuy, jsonb, kho_co, kho_co_byte, loi_thieu, sai};
use super::than::{Chu, mau};
use super::viec::{Giu, dang_giu, phat_viec};
use super::{Ghi, NhatKy, TraLoi, quan_tri_ban_do, tho_cay};
use crate::loi_api::{Kq, Loi, api};
use crate::tuyen::ban_do::json::{self as bj, J};

mau!(SHA, r"^[0-9a-f]{64}$");

const LO: (i64, i64) = (i64::MIN, i64::MAX);
const CHU_DUONG: Chu = Chu {
    it: 1,
    nhieu: 600,
    mau: None,
};
const CHU_SHA: Chu = Chu {
    it: 0,
    nhieu: usize::MAX,
    mau: Some(&SHA),
};
/// ban_do.COT_THUA
const COT_THUA: [&str; 12] = [
    "so_thua",
    "so_khac",
    "ma_loai_dat",
    "dien_tich",
    "dien_tich_tinh",
    "chu",
    "dia_chi",
    "ghi_chu",
    "vn2000",
    "canh_bao",
    "wgs84",
    "tam",
];
const LOAI_BUOC_1: &str = "buoc_1";
const LOAI_BAN_DO: &str = "doc_ban_do";

fn nhuong(vi: &'static str) -> Loi {
    Loi::Nhuong(vi)
}

/// `bool(x)` của Python.
fn that(x: &J) -> bool {
    match x {
        J::Rong => false,
        J::Dung(b) => *b,
        J::So(n) => *n != 0,
        J::Thuc(f) => *f != 0.0,
        J::Chu(s) => !s.is_empty(),
        J::Ds(d) => !d.is_empty(),
        J::Tu(t) => !t.is_empty(),
    }
}

fn lay<'a>(t: &'a [(Box<str>, J)], k: &str) -> Option<&'a J> {
    t.iter().find(|(c, _)| &**c == k).map(|(_, v)| v)
}

/// `str(tj.get(k) or '')` — giá trị mà `str()` của Python viết khác bản Rust (danh sách, dict) → nhường.
fn chu_or(t: &[(Box<str>, J)], k: &str) -> Kq<String> {
    match lay(t, k) {
        None => Ok(String::new()),
        Some(x) if !that(x) => Ok(String::new()),
        Some(J::Chu(s)) => Ok(s.to_string()),
        Some(J::So(n)) => Ok(n.to_string()),
        Some(J::Dung(_)) => Ok("True".into()),
        Some(J::Thuc(f)) => Ok(loi::py::repr(*f)),
        Some(_) => Err(nhuong("nguồn của tờ không phải chữ / số")),
    }
}

/// `gzip.compress(b, 6, mtime=0)`: đầu gzip của Python (không cờ, mtime 0, XFL 0, OS 255), deflate mức 6, CRC32, cỡ (như day_len/ban_do.rs).
fn gzip(b: &[u8]) -> Kq<Vec<u8>> {
    let mut ra = vec![0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 0xff];
    let mut e = flate2::write::DeflateEncoder::new(Vec::new(), flate2::Compression::new(6));
    e.write_all(b).map_err(|_| nhuong("nén tờ"))?;
    ra.extend(e.finish().map_err(|_| nhuong("nén tờ"))?);
    let mut crc = flate2::Crc::new();
    crc.update(b);
    ra.extend(crc.sum().to_le_bytes());
    ra.extend(u32::try_from(b.len() % (1 << 32)).unwrap_or_default().to_le_bytes());
    Ok(ra)
}

/// Một tờ đã đóng gói: `dong_goi_to(tj)` → (sha256, gzip, số thửa) + `goc_to(tj)` (và chữ JSONB của nó).
struct To {
    so_to: String,
    sha: String,
    nen: Vec<u8>,
    so_thua: usize,
    goc: (J, String),
}

/// Đọc + đóng gói một tờ từ kho tệp; mọi chỗ bản Python bắt thành câu lỗi của tờ (hay ném) → nhường.
fn dong_goi_to(goc_kho: &Path, sha: &str, so_to: &str) -> Kq<To> {
    let p = goc_kho
        .join(sha.get(..2).unwrap_or_default())
        .join(sha.get(2..4).unwrap_or_default())
        .join(sha);
    let b = std::fs::read(&p).map_err(|_| nhuong("tờ không đọc được từ đĩa"))?;
    let s = std::str::from_utf8(&b).map_err(|_| nhuong("tờ không phải UTF-8"))?;
    let tj = bj::doc(s.as_bytes()).map_err(|_| nhuong("tờ không đọc được như json.loads"))?;
    let J::Tu(t) = tj else {
        return Err(nhuong("tờ không phải dict"));
    };
    let thua = match lay(&t, "thua") {
        None => Vec::new(),
        Some(x) if !that(x) => Vec::new(),
        Some(J::Ds(d)) => d
            .iter()
            .map(|x| match x {
                J::Tu(x) => Ok(J::Tu(
                    COT_THUA
                        .iter()
                        .filter_map(|k| lay(x, k).map(|v| (Box::<str>::from(*k), v.clone())))
                        .collect(),
                )),
                _ => Err(nhuong("thửa của tờ không phải dict")),
            })
            .collect::<Kq<Vec<_>>>()?,
        Some(_) => return Err(nhuong("thửa của tờ không phải danh sách")),
    };
    let so_thua = thua.len();
    let loi_to = match lay(&t, "loi") {
        Some(x) if that(x) => x.clone(),
        _ => J::Chu("".into()),
    };
    let xu_dong = match lay(&t, "xu_dong") {
        Some(x) if that(x) => x.clone(),
        _ => J::Ds(vec![]),
    };
    let gon = J::Tu(vec![
        ("to".into(), lay(&t, "to").cloned().unwrap_or(J::Rong)),
        ("loi".into(), loi_to),
        ("thua".into(), J::Ds(thua)),
        ("xu_dong".into(), xu_dong),
    ]);
    let b = bj::in_ra(&gon.v())?;
    let goc = J::Tu(vec![
        ("nguon".into(), J::Chu(chu_or(&t, "nguon")?.into())),
        ("xuat_luc".into(), J::Chu(chu_or(&t, "xuat_luc")?.into())),
        ("sha_nguon".into(), J::Chu(chu_or(&t, "sha_nguon")?.into())),
        (
            "loi".into(),
            J::Chu(chu_or(&t, "loi")?.chars().take(300).collect::<String>().into()),
        ),
    ]);
    let goc_chu = jsonb(&goc)?;
    Ok(To {
        so_to: so_to.to_string(),
        sha: crate::ban_web::bam_hex(&b),
        nen: gzip(&b)?,
        so_thua,
        goc: (goc, goc_chu),
    })
}

/// PurePosixPath(duong): (thư mục cha, stem, suffix).
fn tach_ten(duong: &str) -> (&str, &str, &str) {
    let (cha, ten) = duong.rsplit_once('/').unwrap_or(("", duong));
    match ten.rfind('.') {
        Some(i) if i > 0 && i < ten.len() - 1 => (cha, &ten[..i], &ten[i..]),
        _ => (cha, ten, ""),
    }
}

/// `tep_dia_ban.ten_xung_dot(duong)`: `<thư mục>/<stem> (xung đột <yyyymmdd HHMMSS giờ VN>)<suffix>`.
fn ten_xung_dot(duong: &str) -> String {
    let (cha, stem, duoi) = tach_ten(duong);
    let gio = (Utc::now().naive_utc() + TimeDelta::hours(7)).format("%Y%m%d %H%M%S");
    let ten = format!("{stem} (xung đột {gio}){duoi}");
    if cha.is_empty() { ten } else { format!("{cha}/{ten}") }
}

struct TepVao {
    duong: String,
    sha: String,
    truoc: Option<String>,
}

#[derive(Serialize)]
struct Dem3To {
    them: i64,
    sua: i64,
    khong_doi: i64,
}

#[derive(Serialize)]
struct ToKq {
    #[serde(flatten)]
    dem: Dem3To,
    loi: Vec<String>,
    canh_bao_nham_so_thua: super::nhap_hau_kiem::CanhBao,
}

#[derive(Serialize)]
struct Tom {
    them: i64,
    thay: i64,
    giu: i64,
    xung_dot: Vec<String>,
    tep: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    to: Option<ToKq>,
}

/// POST /api/v1/tho/viec/{id}/tep-xong {lan_nhan, tep: [{duong, sha256, truoc?}], ket_qua?} → việc (quyền quản trị; khóa thợ).
pub async fn tep_xong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct CoViec<'a> {
        viec_id: i64,
        #[serde(flatten)]
        tom: &'a Tom,
    }
    #[derive(Serialize)]
    struct TomBanDo<'a> {
        bo: &'a str,
        to: &'a Dem3To,
        #[serde(skip_serializing_if = "Option::is_none")]
        canh_bao_nham_so_thua: Option<&'a super::nhap_hau_kiem::CanhBao>,
    }
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let lan_nhan = t.so("lan_nhan", LO.0, LO.1);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let ds = t.ds_con("tep");
    let ds = t.mac_dinh("tep", ds, Vec::new());
    t.kiem_dai("tep", &ds, 0, 5000);
    let mut tep = Vec::with_capacity(ds.len());
    for mut c in ds {
        let duong = c.chu("duong", &CHU_DUONG);
        let duong = c.bat_buoc("duong", duong);
        let sha = c.chu("sha256", &CHU_SHA);
        let sha = c.bat_buoc("sha256", sha);
        let truoc = c.chu("truoc", &CHU_SHA);
        let truoc = super::than::Than::hay_rong(truoc).flatten();
        t.nhan_con(c);
        tep.push(TepVao { duong, sha, truoc });
    }
    let ket_qua = match dict_tuy(&t, "ket_qua")? {
        None if t.tho_gt("ket_qua").is_none() => Vec::new(),
        Some(J::Tu(x)) => x,
        _ => return Err(nhuong("ket_qua không phải dict (pydantic báo 422)")),
    };
    jsonb(&J::Tu(ket_qua.clone()))?; // chữ JSONB không nhận (NUL): nhường trước lệnh ghi đầu tiên
    t.xong()?;
    let goc_kho = tho_cay::kho(g)?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let mut thieu: Vec<String> = tep.iter().filter(|x| !kho_co(g, &goc_kho, &x.sha)).map(|x| x.sha.clone()).collect();
    thieu.sort_unstable();
    thieu.dedup();
    if !thieu.is_empty() {
        return Err(loi_thieu(
            &format!("{} tệp kết quả chưa có trong kho tệp — tải tệp lên trước.", thieu.len()),
            thieu,
        ));
    }
    let co: Vec<i64> = tep.iter().map(|x| kho_co_byte(&goc_kho, &x.sha)).collect::<Kq<_>>()?;
    let v = match dang_giu(g, id, lan_nhan).await? {
        Giu::Co(v) => v,
        Giu::Mat(tl) => return Ok(tl),
    };
    // ---- ke_hoach(phien, v)['day'] + mọi chỗ nhường / lỗi trước lệnh ghi đầu tiên
    if v.loai == LOAI_BUOC_1 {
        return Err(nhuong("việc Bước 1 (tóm tắt nhật ký, phân loại đọc xlsx)"));
    }
    if v.loai != LOAI_BAN_DO {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Việc này không chạy trên cây tệp.",
            None,
        ));
    }
    let ts = match v.tham_so.as_deref().map(|x| bj::doc(x.get().as_bytes())).transpose()? {
        Some(J::Tu(x)) => x,
        _ => return Err(nhuong("tham_so của việc không phải dict")),
    };
    let bo = match lay(&ts, "bo") {
        Some(J::Chu(s)) => s.to_string(),
        _ => return Err(nhuong("tham_so.bo thiếu / không phải chữ")),
    };
    if lay(&ts, "dgn").is_some_and(|x| that(x) && !matches!(x, J::Ds(_) | J::Chu(_) | J::Tu(_))) {
        return Err(nhuong("tham_so.dgn không lặp được"));
    }
    let day = format!("ban_do/{bo}/");
    let mut chuan = Vec::with_capacity(tep.len());
    for x in &tep {
        let d = chuan_duong(&x.duong)?;
        if !d.starts_with(&day) {
            return Err(sai(&format!("File {} nằm ngoài phạm vi kết quả của việc này.", x.duong), "tep"));
        }
        chuan.push(d);
    }
    // tờ của bộ: ban_do/<bộ>/<tờ>.json, tờ không bắt đầu bằng "_" — đóng gói trước (bản Python đọc sau khi ghi cây tệp)
    let mut cac_to = Vec::new();
    for (d, x) in chuan.iter().zip(&tep) {
        let (cha, stem, duoi) = tach_ten(d);
        if cha != format!("ban_do/{bo}") || duoi != ".json" || stem.starts_with('_') {
            continue;
        }
        cac_to.push(dong_goi_to(&goc_kho, &x.sha, stem)?);
    }
    // ---- tep_dia_ban.ghi_ket_qua
    let mut tom = Tom {
        them: 0,
        thay: 0,
        giu: 0,
        xung_dot: Vec::new(),
        tep: Vec::new(),
        to: None,
    };
    for ((d, x), co) in chuan.iter().zip(&tep).zip(&co) {
        let hien: Option<String> =
            sqlx::query("SELECT t.sha256 FROM tep_dia_ban td JOIN tep t ON t.id = td.tep_id WHERE td.dia_ban_id = $1 AND td.duong = $2")
                .bind(v.dia_ban_id)
                .bind(d)
                .fetch_optional(&mut *g.kn)
                .await?
                .map(|r| r.try_get("sha256"))
                .transpose()?;
        let mut duong = d.clone();
        if hien.as_ref() != x.truoc.as_ref() && hien.as_ref() != Some(&x.sha) {
            duong = ten_xung_dot(&duong);
            tom.xung_dot.push(duong.clone());
        }
        let Kq3 { them, thay, giu } = nhap::ghi_cay(g, v.dia_ban_id, &[(&duong, &x.sha, *co)], Some(v.id)).await?;
        tom.them += them;
        tom.thay += thay;
        tom.giu += giu;
    }
    tom.tep.clone_from(&chuan);
    tom.tep.sort_unstable();
    // ---- ap_to_ban_do
    let mut dem = Dem3To {
        them: 0,
        sua: 0,
        khong_doi: 0,
    };
    for to in &cac_to {
        let goi: Result<(String, usize), &'static str> = Ok((to.sha.clone(), to.so_thua));
        match nhap::ap_to(g, v.dia_ban_id, &bo, &to.so_to, &to.sha, &to.nen, &goi, Some(&to.goc)).await? {
            "them" => dem.them += 1,
            "sua" => dem.sua += 1,
            _ => dem.khong_doi += 1,
        }
    }
    let cac_to_hk: Vec<(String, String)> = cac_to.iter().map(|t| (bo.clone(), t.so_to.clone())).collect();
    let canh_bao = super::nhap_hau_kiem::canh_bao_nham_so_thua(g.kn, v.dia_ban_id, Some(&cac_to_hk)).await?;
    if dem.them > 0 || dem.sua > 0 {
        quan_tri_ban_do::bao_doi(
            g,
            v.dia_ban_id,
            "tho_ban_do",
            &TomBanDo {
                bo: &bo,
                to: &dem,
                canh_bao_nham_so_thua: (canh_bao.so > 0).then_some(&canh_bao),
            },
        )
        .await?;
    }
    tom.to = Some(ToKq {
        dem,
        loi: Vec::new(),
        canh_bao_nham_so_thua: canh_bao,
    });
    if !tep.is_empty() {
        let sau = CoViec { viec_id: v.id, tom: &tom };
        g.nhat_ky(NhatKy {
            hanh_dong: "tho_tep",
            doi_tuong: "dia_ban",
            doi_tuong_id: Some(v.dia_ban_id.to_string()),
            truoc: None::<super::Rong>,
            sau: Some(&sau),
            dia_ban_id: Some(v.dia_ban_id),
        })
        .await?;
        g.phat("sua", "tep_dia_ban", v.dia_ban_id, v.dia_ban_id, &sau).await?;
    }
    // ---- V.xong: {**ket_qua, **tom}
    let J::Tu(tom_j) = bj::doc(
        serde_json::to_string(&tom)
            .map_err(|_| nhuong("tóm tắt không ghi ra JSON được"))?
            .as_bytes(),
    )?
    else {
        return Err(nhuong("tóm tắt không phải dict"));
    };
    let mut kq = ket_qua;
    for (k, x) in tom_j {
        match kq.iter_mut().find(|(c, _)| *c == k) {
            Some(o) => o.1 = x,
            None => kq.push((k, x)),
        }
    }
    let kq = jsonb(&J::Tu(kq))?;
    sqlx::query(concat!(
        "UPDATE viec SET trang_thai = 'xong', tien_do = 100, xong_luc = now(), han_thue = NULL, ket_qua = $2::jsonb, ",
        "nhat_ky_truc_tiep = CASE WHEN nhat_ky_truc_tiep IS NULL THEN NULL ELSE 'null'::jsonb END",
        " WHERE id = $1"
    ))
    .bind(id)
    .bind(kq)
    .execute(&mut *g.kn)
    .await?;
    let v = phat_viec(g, id, "sua").await?;
    g.tra_lap(&lap, StatusCode::OK, &v).await
}
