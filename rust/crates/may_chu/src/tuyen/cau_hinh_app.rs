//! GET /api/v1/dia-ban/{id}/cau-hinh-app (routers/don_dkdd.py cau_hinh_app / cau_hinh_cua): như bản Python, dựng dia_ban.json + thon.json
//! của địa bàn từ CSDL vào một thư mục tạm rồi đọc bằng chính cách đọc của config.cau_hinh_app — ở đây là bản Rust của config.py
//! (`crates/cau_hinh`), nên mọi quy tắc đọc (thôn bỏ trùng, tờ, thôn cũ, Địa chỉ 2 cấp, mã xã, bảng quy đổi) là một. Tên tỉnh / xã lấy
//! từ CSDL. Dữ liệu dạng lạ (cau_hinh không phải dict, thôn cũ sai kiểu, số thực không hữu hạn) → nhường Python.

use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use cau_hinh::CauHinh;
use cau_hinh::duong_dan::cua_dia_ban;
use cau_hinh::json::{self as cj, J, Tu};
use sqlx::{PgConnection, Row};

use super::YeuCau;
use crate::bang_py::CAU_HINH_APP_PHIEN_BAN;
use crate::loi_api::{Kq, Loi};
use crate::sql_gio_vn;
use crate::xac_thuc::dia_ban_duoc_xem;

/// Cấu hình chương trình (gốc dự án, bảng trong mã) — cau_hinh_app chỉ dùng phần bảng trong mã vì đường dẫn file luôn là thư mục tạm.
static CFG: OnceLock<CauHinh> = OnceLock::new();

fn cfg() -> Kq<&'static CauHinh> {
    if let Some(c) = CFG.get() {
        return Ok(c);
    }
    let c = CauHinh::nap().map_err(|_| Loi::Nhuong("không nạp được cấu hình chương trình"))?;
    Ok(CFG.get_or_init(|| c))
}

fn doc(s: &str) -> Kq<J> {
    cj::doc(s).map_err(|_| Loi::Nhuong("JSON dạng lạ"))
}

/// Thư mục tạm tự xóa (tempfile.TemporaryDirectory).
struct Tam(PathBuf);

impl Tam {
    fn moi() -> Kq<Tam> {
        let mut b = [0u8; 12];
        getrandom::fill(&mut b).map_err(|_| Loi::Nhuong("không lấy được số ngẫu nhiên"))?;
        let ten: String = b.iter().map(|x| format!("{x:02x}")).collect();
        let p = std::env::temp_dir().join(format!("banin_cua_cau_hinh_{ten}"));
        std::fs::create_dir(&p).map_err(|_| Loi::Nhuong("không tạo được thư mục tạm"))?;
        Ok(Tam(p))
    }
}

impl Drop for Tam {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn ghi(duong: &Path, v: &J) -> Kq<()> {
    let loi = |_| Loi::Nhuong("không ghi được file tạm");
    if let Some(cha) = duong.parent() {
        std::fs::create_dir_all(cha).map_err(loi)?;
    }
    std::fs::write(duong, cj::ghi(v, None, false)).map_err(loi)
}

/// ThonCuGiuThuTu.process_result_value
fn thon_cu(v: J) -> Kq<Tu> {
    match v {
        J::Tu(t) => Ok(t),
        J::Rong => Ok(Tu::default()),
        J::Ds(d) => {
            let mut ra = Tu::default();
            for x in d {
                let ten = x.lay("ten").and_then(J::chu).ok_or(Loi::Nhuong("thôn cũ dạng lạ"))?.to_string();
                let to = x.lay("to").cloned().ok_or(Loi::Nhuong("thôn cũ dạng lạ"))?;
                ra.dat(&ten, to);
            }
            Ok(ra)
        }
        _ => Err(Loi::Nhuong("thôn cũ dạng lạ")),
    }
}

/// don_dkdd.cau_hinh_cua: config.cau_hinh_app của địa bàn `id` (mã `ma`) dựng từ CSDL, tên tỉnh / xã theo CSDL.
pub(super) async fn cau_hinh_cua(kn: &mut PgConnection, id: i64) -> Kq<Tu> {
    let r = sqlx::query("SELECT ma, ten_tinh, ten_xa, cau_hinh::text AS ch FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *kn)
        .await?;
    let (ma, ten_tinh, ten_xa): (String, String, String) = (r.try_get("ma")?, r.try_get("ten_tinh")?, r.try_get("ten_xa")?);
    let mut db = match r.try_get::<Option<String>, _>("ch")? {
        Some(s) => match doc(&s)? {
            J::Tu(t) => t,
            J::Rong => Tu::default(),
            _ => return Err(Loi::Nhuong("cau_hinh không phải dict")),
        },
        None => Tu::default(),
    };
    db.bo("da_lam");
    let (mut thon, mut to_ban_do, mut cu) = (Vec::new(), Tu::default(), Tu::default());
    for r in sqlx::query("SELECT ten, to_ban_do::text AS to_, thon_cu::text AS cu FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?
    {
        let ten: String = r.try_get("ten")?;
        let to = doc(&r.try_get::<String, _>("to_")?)?;
        let tc = thon_cu(doc(&r.try_get::<String, _>("cu")?)?)?;
        if to.co() {
            to_ban_do.dat(&ten, to);
        }
        if !tc.0.is_empty() {
            cu.dat(&ten, J::Tu(tc));
        }
        thon.push(J::Chu(ten));
    }
    let mut tf = Tu::default();
    tf.dat("thon", J::Ds(thon));
    tf.dat("to_ban_do", J::Tu(to_ban_do));
    tf.dat("thon_cu", J::Tu(cu));
    let c = cfg()?;
    let tam = Tam::moi()?;
    let dd = cua_dia_ban(&tam.0, &ma).map_err(|_| Loi::Nhuong("mã địa bàn lạ"))?;
    ghi(&dd.dia_ban, &J::Tu(db))?;
    ghi(&dd.thon, &J::Tu(tf))?;
    let ch = c.cau_hinh_app(&ma, Some(&tam.0)).map_err(|_| Loi::Nhuong("cau_hinh_app báo lỗi"))?;
    let J::Tu(mut ch) = ch else {
        return Err(Loi::Nhuong("cau_hinh_app không phải dict"));
    };
    ch.dat("tinh", ten_tinh);
    ch.dat("xa", ten_xa);
    Ok(ch)
}

/// JSON gọn như JSONResponse (`separators=(',', ':')`, ensure_ascii=False, allow_nan=False).
pub(super) fn viet(v: &J, ra: &mut String) -> Kq<()> {
    match v {
        J::Rong => ra.push_str("null"),
        J::Dung(b) => ra.push_str(if *b { "true" } else { "false" }),
        J::Nguyen(n) => ra.push_str(&n.to_string()),
        J::Lon(s) => ra.push_str(s),
        J::Thuc(x) if !x.is_finite() => return Err(Loi::Nhuong("số thực không hữu hạn")),
        J::Thuc(x) => ra.push_str(&loi::py::repr(*x)),
        J::Chu(s) => ra.push_str(&serde_json::to_string(s).map_err(|_| Loi::Nhuong("không viết được JSON"))?),
        J::Ds(d) => {
            ra.push('[');
            for (i, x) in d.iter().enumerate() {
                if i > 0 {
                    ra.push(',');
                }
                viet(x, ra)?;
            }
            ra.push(']');
        }
        J::Tu(t) => {
            ra.push('{');
            for (i, (k, x)) in t.0.iter().enumerate() {
                if k.starts_with("_sa") {
                    return Err(Loi::Nhuong("khóa _sa… FastAPI bỏ"));
                }
                if i > 0 {
                    ra.push(',');
                }
                viet(&J::Chu(k.clone()), ra)?;
                ra.push(':');
                viet(x, ra)?;
            }
            ra.push('}');
        }
    }
    Ok(())
}

pub async fn cau_hinh_app(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let ch = cau_hinh_cua(&mut kn, id).await?;
    let tao_luc: String = sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()")))
        .fetch_one(&mut *kn)
        .await?;
    let mut ra = Tu::default();
    ra.dat("phien_ban", CAU_HINH_APP_PHIEN_BAN);
    ra.dat("tao_luc", tao_luc);
    ra.dat("dang_lam", ch.lay("ma").cloned().unwrap_or_default());
    ra.dat("dia_ban", J::Ds(vec![J::Tu(ch)]));
    let mut s = String::new();
    viet(&J::Tu(ra), &mut s)?;
    kn.tra(&serde_json::value::RawValue::from_string(s).map_err(|_| Loi::Nhuong("không viết được JSON"))?)
        .await
}
