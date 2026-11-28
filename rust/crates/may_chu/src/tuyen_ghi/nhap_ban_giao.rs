//! PUT /api/v1/nhap/dia-ban/{id}/ban-giao (routers/nhap.ban_giao): sổ bàn giao của máy quản trị (`day_len`) vào bảng `ban_giao` — như
//! `so_sach.nhap_so`: khóa sổ của địa bàn (`_khoa_so`), sổ đã có dòng mà không `ghi_de` → 422 `khong_nhap_duoc`; có thì bỏ cả sổ rồi
//! thêm lại theo thứ tự "Ghi lúc" (`sorted(…, key=luc or '')` — ổn định), cùng báo cáo + cùng khóa mã thì dòng ghi sau thắng (chỗ của lần
//! đầu, như dict). Một dòng nhật ký `nhap` không người làm + sự kiện `nhap` (không id), rồi dòng `day_len` của tuyến.
//!
//! Nhường Python: ô mã / báo cáo / phiên / thôn / ghi chú / dấu / máy kiểu khác chữ (Python so, ghi giá trị khác kiểu), chữ dài hơn cột
//! hay có NUL (Python lỗi CSDL), "Ghi lúc" kiểu khác chữ hay viết khác `YYYY-MM-DDTHH:MM:SS` (`datetime.fromisoformat` của Python 3.11
//! nhận nhiều cách viết; kiểu khác chữ thì Python lỗi), ngày bàn giao viết khác `yyyy-mm-dd` (năm từ 1000) hay rỗng kiểu khác None / '',
//! số dòng là chữ có ký tự ngoài ASCII / khoảng trắng \x1c–\x1f (`str.isdigit` / `str.strip` của Python) hay vượt int4.

use std::collections::HashMap;

use hyper::StatusCode;
use loi::ma::khoa_ma_ho_so;
use serde::Serialize;

use super::nhap::{day_len, ghi_day_len};
use super::nhap_chung::{chu_hoac_rong, ds_dict, gio_thuong, json, khong_nhap_duoc, la_rong, nhat_ky_khong_nguoi, phat_khong_id, vua_cot};
use super::{Ghi, TraLoi, tra};
use crate::json_py::ngay_thuong;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tuyen::ban_do::json::J;

/// so_sach.KHOA_BAN_GIAO (đã lấy % 2_000_000_000).
const KHOA_BAN_GIAO: i32 = 731_420_002;

/// Một dòng sẽ ghi (các cột của M.BanGiao).
struct Dong {
    bao_cao: String,
    ma: String,
    khoa: String,
    phien: String,
    thon: String,
    ngay: String,
    ghi_chu: String,
    so_dong: Option<i32>,
    dau: String,
    may: String,
    luc: Option<String>,
}

/// `int(d['dong']) if str(d.get('dong') or '').strip().isdigit() else None`.
fn so_dong(v: Option<&J>) -> Kq<Option<i32>> {
    if la_rong(v) {
        return Ok(None);
    }
    let lon = |n: i64| {
        i32::try_from(n)
            .map(Some)
            .map_err(|_| Loi::Nhuong("số dòng vượt int4 (Python lỗi CSDL)"))
    };
    match v {
        Some(J::So(n)) if *n > 0 => lon(*n),
        Some(J::Chu(s)) => {
            if !s.is_ascii() || s.bytes().any(|b| (0x1c..=0x1f).contains(&b)) {
                return Err(Loi::Nhuong("số dòng có ký tự ngoài ASCII (str.isdigit / str.strip của Python)"));
            }
            let t = s.trim_matches([' ', '\t', '\n', '\r', '\u{b}', '\u{c}']);
            if t.is_empty() || !t.bytes().all(|b| b.is_ascii_digit()) {
                return Ok(None);
            }
            lon(t.parse::<i64>().map_err(|_| Loi::Nhuong("số dòng vượt int4 (Python lỗi CSDL)"))?)
        }
        // số âm ('-5'), số thực ('5.0'), True, danh sách / dict: str(…) không toàn chữ số
        _ => Ok(None),
    }
}

/// Câu dừng khi ngày bàn giao không đọc được — `{d.get("ngay")}` của Python: chỉ hiện được None / '' (ô "rỗng" kiểu khác → nhường).
fn cau_ngay(d: &J, ma: &str, bao_cao: &str) -> Kq<Loi> {
    let hien = match d.lay("ngay") {
        None | Some(J::Rong) => "None",
        Some(J::Chu(s)) if s.is_empty() => "",
        _ => return Err(Loi::Nhuong("ngày bàn giao rỗng kiểu khác (câu có repr của Python)")),
    };
    Ok(khong_nhap_duoc(&format!(
        "Sổ bàn giao: hồ sơ {ma} của báo cáo {bao_cao} có \"Ngày bàn giao\" không đọc được (\"{hien}\") — sửa trong file (yyyy-mm-dd) rồi nhập lại."
    )))
}

/// Dòng gửi lên → dòng sẽ ghi; None = bỏ qua (không khóa mã / không báo cáo); Err(Api) = câu dừng của nhap_so.
fn mot_dong(d: &J) -> Kq<Option<Dong>> {
    let ma = chu_hoac_rong(d.lay("ma"))?;
    let khoa = khoa_ma_ho_so(&ma);
    let bao_cao = chu_hoac_rong(d.lay("bao_cao"))?;
    if khoa.is_empty() || bao_cao.is_empty() {
        return Ok(None);
    }
    let ngay = match d.lay("ngay") {
        v if la_rong(v) => return Err(cau_ngay(d, &ma, &bao_cao)?),
        Some(J::Chu(s)) => {
            let dau: String = s.chars().take(10).collect();
            if ngay_thuong(&dau).is_none() {
                return Err(Loi::Nhuong("ngày bàn giao viết khác yyyy-mm-dd (date.fromisoformat của Python)"));
            }
            dau
        }
        _ => return Err(Loi::Nhuong("ngày bàn giao kiểu khác chữ (str() của Python)")),
    };
    let luc = match d.lay("luc") {
        None => None,
        Some(J::Chu(s)) => gio_thuong(s)?,
        Some(_) => return Err(Loi::Nhuong("Ghi lúc kiểu khác chữ (Python lỗi)")),
    };
    let x = Dong {
        so_dong: so_dong(d.lay("dong"))?,
        phien: chu_hoac_rong(d.lay("phien"))?,
        thon: chu_hoac_rong(d.lay("thon"))?,
        ghi_chu: chu_hoac_rong(d.lay("ghi_chu"))?,
        dau: chu_hoac_rong(d.lay("dau"))?,
        may: chu_hoac_rong(d.lay("may"))?,
        bao_cao,
        ma,
        khoa,
        ngay,
        luc,
    };
    for (s, dai) in [
        (&x.bao_cao, 500),
        (&x.ma, 250),
        (&x.khoa, 250),
        (&x.phien, 120),
        (&x.thon, 200),
        (&x.dau, 40),
        (&x.may, 200),
        (&x.ghi_chu, usize::MAX),
    ] {
        vua_cot(s, dai)?;
    }
    Ok(Some(x))
}

pub async fn ban_giao(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        so_dong: usize,
    }
    #[derive(Serialize)]
    struct TomTat {
        so_dong: usize,
        so_bao_cao: usize,
        ghi_de: bool,
    }
    #[derive(Serialize)]
    struct Truoc {
        so_dong: i64,
    }
    #[derive(Serialize)]
    struct DayLen {
        so_dong: usize,
        ghi_de: bool,
    }
    day_len(g).await?;
    let db = g.id()?;
    let mut t = g.than()?;
    let dong = ds_dict(&mut t, "dong")?;
    let co = t.co_khong("ghi_de");
    let ghi_de = t.mac_dinh("ghi_de", co, false);
    t.xong()?;
    let ma_db: Option<String> = sqlx::query_scalar("SELECT ma FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    let ma_db = ma_db.ok_or_else(|| khong_co("Không có địa bàn này."))?;
    // sorted(dong, key=lambda d: d.get('luc') or ''): "Ghi lúc" kiểu khác chữ thì Python so chữ với số (lỗi) — nhường
    let mut thu_tu: Vec<(String, &J)> = Vec::with_capacity(dong.len());
    for d in &dong {
        thu_tu.push((chu_hoac_rong(d.lay("luc"))?, d));
    }
    thu_tu.sort_by(|a, b| a.0.cmp(&b.0));
    // _khoa_so rồi đếm sổ đang có
    let b = i32::try_from(db % 2_000_000_000).map_err(|_| Loi::Nhuong("id địa bàn lạ"))?;
    sqlx::query("SELECT pg_advisory_xact_lock($1, $2)")
        .bind(KHOA_BAN_GIAO)
        .bind(b)
        .execute(&mut *g.kn)
        .await?;
    let co: i64 = sqlx::query_scalar("SELECT count(*) FROM ban_giao WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_one(&mut *g.kn)
        .await?;
    if co > 0 && !ghi_de {
        return Err(khong_nhap_duoc(&format!(
            "Sổ bàn giao của {ma_db} trong CSDL đã có {co} dòng — không nhập đè. Muốn bỏ sổ trên máy chủ (kể cả phần mọi người đã đánh dấu ở đó) và nhập lại từ file: thêm --ghi-de."
        )));
    }
    let mut theo: Vec<Dong> = Vec::new();
    let mut cho: HashMap<(String, String), usize> = HashMap::new();
    for (_, d) in thu_tu {
        let Some(x) = mot_dong(d)? else { continue };
        match cho.get(&(x.bao_cao.clone(), x.khoa.clone())).and_then(|&i| theo.get_mut(i)) {
            Some(y) => *y = x,
            None => {
                cho.insert((x.bao_cao.clone(), x.khoa.clone()), theo.len());
                theo.push(x);
            }
        }
    }
    if co > 0 {
        sqlx::query("DELETE FROM ban_giao WHERE dia_ban_id = $1")
            .bind(db)
            .execute(&mut *g.kn)
            .await?;
    }
    for x in &theo {
        sqlx::query(
            "INSERT INTO ban_giao (dia_ban_id, bao_cao, ma_ho_so, khoa_ma, phien, thon, ngay, ghi_chu, so_dong, dau, may, tao_luc)
             VALUES ($1, $2, $3, $4, $5, $6, $7::date, $8, $9, $10, $11, coalesce(($12 || '+07:00')::timestamptz, now()))",
        )
        .bind(db)
        .bind(&x.bao_cao)
        .bind(&x.ma)
        .bind(&x.khoa)
        .bind(&x.phien)
        .bind(&x.thon)
        .bind(&x.ngay)
        .bind(&x.ghi_chu)
        .bind(x.so_dong)
        .bind(&x.dau)
        .bind(&x.may)
        .bind(&x.luc)
        .execute(&mut *g.kn)
        .await?;
    }
    let mut bao_cao: Vec<&str> = theo.iter().map(|x| x.bao_cao.as_str()).collect();
    bao_cao.sort_unstable();
    bao_cao.dedup();
    let tom_tat = TomTat {
        so_dong: theo.len(),
        so_bao_cao: bao_cao.len(),
        ghi_de: co > 0,
    };
    let truoc = (co > 0).then(|| json(&Truoc { so_dong: co })).transpose()?;
    nhat_ky_khong_nguoi(g, "nhap", "ban_giao", None, truoc, Some(json(&tom_tat)?), db).await?;
    phat_khong_id(g, "nhap", "ban_giao", db, json(&tom_tat)?).await?;
    let n = theo.len();
    ghi_day_len(g, "ban_giao", db, &DayLen { so_dong: n, ghi_de }).await?;
    tra(StatusCode::OK, &Ra { so_dong: n })
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn so_dong_nhu_python() {
        let s = |x: &str| so_dong(Some(&J::Chu(x.into()))).ok().flatten();
        assert_eq!(
            (s(" 12 "), s("007"), s("1.0"), s(""), s("-3")),
            (Some(12), Some(7), None, None, None)
        );
        assert_eq!(so_dong(Some(&J::So(-3))).ok(), Some(None));
        assert_eq!(so_dong(Some(&J::Thuc(5.0))).ok(), Some(None));
        assert_eq!(so_dong(Some(&J::Dung(true))).ok(), Some(None));
        assert!(so_dong(Some(&J::Chu("²".into()))).is_err());
        assert!(so_dong(Some(&J::So(1 << 40))).is_err());
    }
}
