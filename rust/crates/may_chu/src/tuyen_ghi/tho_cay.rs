//! routers/tho.py — người dùng đưa tệp đã tải lên địa bàn (POST /tep/thieu + PUT /tep/{sha256} của routers/don_dkdd.py) vào hồ sơ quét
//! chờ OCR của một đơn vị (`PUT /dia-ban/{id}/ho-so-quet`, trang Chạy bước OCR) hay vào cây tệp `dau_vao/ban_do/<bộ>/` (`PUT
//! /dia-ban/{id}/ban-do/dgn`, trang Quản trị → Bộ bản đồ). Ghi như `ho_so_quet.ghi` / `tep_dia_ban.ghi` (dùng chung với nhap.rs).
//!
//! Nhường Python: lỗi lồng trong danh sách tệp (pydantic báo ở loc lồng), đường dẫn `chuan_duong` từ chối (câu lỗi có `repr` của Python),
//! tệp chỉ còn trên Drive (bản Python tải về để lấy số byte), kho tệp là đường dẫn tương đối.

use std::path::{Path, PathBuf};

use hyper::StatusCode;
use serde::Serialize;

use super::nhap::{self, Kq3, Kq4, chu, chuan_duong, kho_co, kho_co_byte, loi_thieu, phat, sai};
use super::than::{Chu, mau};
use super::{Ghi, TraLoi, tra};
use crate::loi_api::{Kq, Loi, api};

mau!(SHA, r"^[0-9a-f]{64}$");
// tho.TEN_DGN — fullmatch, re.I
mau!(TEN_DGN, r#"(?i)^[^/\\:*?"<>|\x00-\x1f]{1,200}\.dgn$"#);

const SHA_MAU: Chu = Chu {
    it: 0,
    nhieu: usize::MAX,
    mau: Some(&SHA),
};

/// tho._kho: chưa đặt TRUNG_TAM_KHO_TEP → 503 (câu của routers/tho.py); đường dẫn tương đối → nhường.
pub(super) fn kho(g: &Ghi<'_>) -> Kq<PathBuf> {
    match &g.app.cau_hinh.kho_tep {
        None => Err(api(
            StatusCode::SERVICE_UNAVAILABLE,
            "chua_co_kho_tep",
            "Máy chủ chưa đặt thư mục kho tệp — đặt TRUNG_TAM_KHO_TEP.",
            None,
        )),
        Some(p) if p.is_relative() => Err(Loi::Nhuong("kho tệp là đường dẫn tương đối")),
        Some(p) => Ok(p.clone()),
    }
}

/// tho._tep_da_tai_len: tệp đã tải lên Ở ĐỊA BÀN NÀY (bảng tep_tai_len) và còn trong kho → {sha256: số byte}; thiếu → 409 thieu_tep.
async fn tep_da_tai_len(g: &mut Ghi<'_>, goc: &Path, db: i64, shas: &[&str]) -> Kq<Vec<(String, i64)>> {
    let mut can: Vec<String> = shas.iter().map(|s| (*s).to_string()).collect();
    can.sort_unstable();
    can.dedup();
    let co: Vec<String> = sqlx::query_scalar(
        "SELECT t.sha256 FROM tep t JOIN tep_tai_len l ON l.tep_id = t.id WHERE l.dia_ban_id = $1 AND t.sha256 = ANY($2)",
    )
    .bind(db)
    .bind(&can)
    .fetch_all(&mut *g.kn)
    .await?;
    let co: Vec<String> = co.into_iter().filter(|s| kho_co(g, goc, s)).collect();
    let thieu: Vec<String> = can.iter().filter(|s| !co.contains(s)).cloned().collect();
    if !thieu.is_empty() {
        return Err(loi_thieu(
            &format!("{} tệp chưa tải lên máy chủ — tải tệp lên trước.", thieu.len()),
            thieu,
        ));
    }
    co.into_iter()
        .map(|s| {
            let n = kho_co_byte(goc, &s)?;
            Ok((s, n))
        })
        .collect()
}

fn so_byte(co: &[(String, i64)], sha: &str) -> Kq<i64> {
    co.iter()
        .find(|(s, _)| s == sha)
        .map(|x| x.1)
        .ok_or(Loi::Nhuong("tệp vừa mất khỏi kho"))
}

/// PUT /api/v1/dia-ban/{id}/ho-so-quet {loai?, don_vi, tep: [{duong, sha256, co?}]} → {don_vi, them, thay, giu, bo} (tho.tai_len_ho_so_quet,
/// quyền sửa).
pub async fn ho_so_quet(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        loai: &'a str,
        don_vi: &'a str,
        #[serde(flatten)]
        kq: &'a Kq4,
    }
    #[derive(Serialize)]
    struct Ra<'a> {
        don_vi: &'a str,
        #[serde(flatten)]
        kq: &'a Kq4,
    }
    let db = g.id()?;
    let mut t = g.than()?;
    let loai = t.chon("loai", &["gcn", "ddk"]);
    let loai = t.mac_dinh("loai", loai, "gcn");
    let don_vi = t.chu("don_vi", &chu(1, 200));
    let don_vi = t.bat_buoc("don_vi", don_vi);
    let ds = t.ds_con("tep");
    let ds = t.bat_buoc("tep", ds);
    t.kiem_dai("tep", &ds, 1, 20000);
    let mut tep: Vec<(String, String)> = Vec::with_capacity(ds.len());
    for mut c in ds {
        let duong = c.chu("duong", &chu(1, 600));
        let duong = c.bat_buoc("duong", duong);
        let sha = c.chu("sha256", &SHA_MAU);
        let sha = c.bat_buoc("sha256", sha);
        let co = c.so("co", 0, i64::MAX);
        let _ = c.mac_dinh("co", co, 0);
        t.nhan_con(c);
        tep.push((duong, sha));
    }
    t.xong()?;
    nhap::dia_ban(g, db).await?;
    g.kiem_quyen(db, true).await?;
    let loi_dv = loi::chu::loi_don_vi(&don_vi);
    if !loi_dv.is_empty() {
        return Err(sai(&loi_dv, "don_vi"));
    }
    let goc = kho(g)?;
    let shas: Vec<&str> = tep.iter().map(|x| x.1.as_str()).collect();
    let co = tep_da_tai_len(g, &goc, db, &shas).await?;
    let ten_dv = loi::chu::ten_don_vi(&don_vi);
    // ho_so_quet.ghi: đường dẫn sai giữa chừng → 422 kèm repr của Python — chuẩn hóa hết trước khi ghi, sai thì nhường
    let cac_tep = tep
        .iter()
        .map(|(d, s)| Ok((chuan_duong(d)?, s.as_str(), so_byte(&co, s)?)))
        .collect::<Kq<Vec<_>>>()?;
    let kq = nhap::ghi_ho_so_quet(g, db, loai, &ten_dv, &cac_tep, false).await?;
    if kq.them > 0 || kq.thay > 0 {
        let sau = Sau {
            loai,
            don_vi: &ten_dv,
            kq: &kq,
        };
        let chu_sau = serde_json::to_string(&sau).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
        g.nhat_ky_v("tai_len", "ho_so_quet", Some(db.to_string()), None, Some(chu_sau), Some(db))
            .await?;
        phat(g, "sua", "ho_so_quet", db, db, &sau).await?;
    }
    tra(StatusCode::OK, &Ra { don_vi: &ten_dv, kq: &kq })
}

/// PUT /api/v1/dia-ban/{id}/ban-do/dgn {bo, tep: [{ten, sha256}]} → {bo, them, thay, giu} (tho.tai_len_dgn, chỉ quản trị viên).
pub async fn dgn(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau<'a> {
        bo: &'a str,
        #[serde(flatten)]
        kq: &'a Kq3,
        tep: Vec<&'a str>,
    }
    #[derive(Serialize)]
    struct Ra<'a> {
        bo: &'a str,
        #[serde(flatten)]
        kq: &'a Kq3,
    }
    g.ai.chi_admin()?;
    let db = g.id()?;
    let mut t = g.than()?;
    let bo = t.chu("bo", &chu(1, 60));
    let bo = t.bat_buoc("bo", bo);
    let ds = t.ds_con("tep");
    let ds = t.bat_buoc("tep", ds);
    t.kiem_dai("tep", &ds, 1, 500);
    let mut tep: Vec<(String, String)> = Vec::with_capacity(ds.len());
    for mut c in ds {
        let ten = c.chu("ten", &chu(1, 200));
        let ten = c.bat_buoc("ten", ten);
        let sha = c.chu("sha256", &SHA_MAU);
        let sha = c.bat_buoc("sha256", sha);
        t.nhan_con(c);
        tep.push((ten, sha));
    }
    t.xong()?;
    nhap::dia_ban(g, db).await?;
    let co_bo: Option<i64> = sqlx::query_scalar("SELECT id FROM bo_ban_do WHERE dia_ban_id = $1 AND ma = $2 AND bo_luc IS NULL LIMIT 1")
        .bind(db)
        .bind(&bo)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co_bo.is_none() {
        return Err(sai(
            &format!("Chưa có bộ bản đồ \"{bo}\" trên máy chủ — quản trị viên đẩy danh sách bộ lên trước."),
            "bo",
        ));
    }
    let mau_dgn = TEN_DGN.as_ref().ok_or(Loi::Nhuong("mẫu regex không dịch được"))?;
    let sai_ten: Vec<&str> = tep
        .iter()
        .map(|(ten, _)| ten.as_str())
        .filter(|ten| {
            let gon = loi::py::cat(ten);
            !mau_dgn.is_match(gon) || gon.starts_with('.')
        })
        .collect();
    if !sai_ten.is_empty() {
        let cau = format!(
            "Chỉ nhận file .dgn; tên file không chứa / \\ : * ? \" < > | ({}).",
            sai_ten.iter().take(3).copied().collect::<Vec<_>>().join(", ")
        );
        return Err(sai(&cau, "tep"));
    }
    let goc = kho(g)?;
    let shas: Vec<&str> = tep.iter().map(|x| x.1.as_str()).collect();
    let co = tep_da_tai_len(g, &goc, db, &shas).await?;
    let duong: Vec<String> = tep
        .iter()
        .map(|(ten, _)| format!("dau_vao/ban_do/{bo}/{}", loi::py::cat(ten)))
        .collect();
    // tep_dia_ban.ghi chuẩn hóa từng đường dẫn (sai → bản Python lỗi 500): chuẩn hóa hết trước khi ghi, sai thì nhường
    let chuan = duong.iter().map(|d| chuan_duong(d)).collect::<Kq<Vec<_>>>()?;
    let cac_tep = chuan
        .iter()
        .zip(&tep)
        .map(|(d, (_, s))| Ok((d.as_str(), s.as_str(), so_byte(&co, s)?)))
        .collect::<Kq<Vec<_>>>()?;
    let kq = nhap::ghi_cay(g, db, &cac_tep, None).await?;
    if kq.them > 0 || kq.thay > 0 {
        let sau = Sau {
            bo: &bo,
            kq: &kq,
            tep: duong.iter().take(50).map(String::as_str).collect(),
        };
        let chu_sau = serde_json::to_string(&sau).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
        g.nhat_ky_v("tai_len", "tep_dia_ban", Some(db.to_string()), None, Some(chu_sau), Some(db))
            .await?;
        phat(g, "sua", "tep_dia_ban", db, db, &kq).await?;
    }
    tra(StatusCode::OK, &Ra { bo: &bo, kq: &kq })
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn ten_dgn_nhu_python() {
        let m = TEN_DGN.as_ref().unwrap();
        for t in ["DC5.dgn", "a b.DGN", "Tờ 1.dGn", ".x.dgn", "a..dgn"] {
            assert!(m.is_match(t), "{t}");
        }
        for t in [
            ".dgn",
            "a.dgnx",
            "a/b.dgn",
            "a\\b.dgn",
            "a:b.dgn",
            "a\u{1f}.dgn",
            "a.dgn\n",
            &format!("{}.dgn", "x".repeat(201)),
        ] {
            assert!(!m.is_match(t), "{t}");
        }
    }
}
