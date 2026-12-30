//! PUT /api/v1/nhap/dia-ban/{id}/bao-cao (routers/nhap.bao_cao): báo cáo Bước 5 ĐÃ XUẤT ở máy quản trị vào bảng `bao_cao` (trang Tiến
//! độ, hộp Báo cáo Bước 5). Như bản Python: tệp chưa có trong kho → 409 `thieu_tep`; phiên chưa có → 422; từng báo cáo theo thứ tự gửi —
//! chưa có đường dẫn đó thì thêm (`tham_so.nguon` = `may_quan_tri`), là báo cáo máy chủ tự xuất thì giữ (`giu_may_chu`), báo cáo đẩy lên
//! thì sửa khi khác (phiên, các phiên gom, tệp, `kiem` bỏ `tep_id` của Thông báo / hồ sơ xuất kèm, giờ xuất) hay để nguyên. Có thêm / sửa
//! thì một dòng nhật ký `day_len` + sự kiện `bao_cao`.
//!
//! Nhường Python: lỗi lồng trong `bao_cao` (pydantic báo ở loc lồng), giờ xuất viết khác `YYYY-MM-DDTHH:MM:SS` (`datetime.fromisoformat` của
//! Python 3.11 nhận nhiều cách viết — có múi giờ, phần giây lẻ…; chữ rỗng thì pydantic đã chặn), tệp chỉ còn trên Drive (bản Python tải
//! về), `tham_so` của báo cáo đang có không phải dict (bản Python lỗi), tên / đường dẫn / `kiem` / `cac_phien` có NUL. Mọi chỗ nhường
//! của mọi báo cáo dồn vào một lượt duyệt trước lần ghi đầu (`tep` / `bao_cao`), để bộ đếm id không bị tiêu trước khi nhường.

use hyper::StatusCode;
use loi::chu::nfc;
use serde::Serialize;
use sqlx::Row;

use super::nhap::{bang, chu, cot_j, day_len, ghi_day_len, jsonb, kho, kho_co, kho_co_byte, loi_thieu, phat, sai, tep_id};
use super::nhap_chung::{gio_thuong, la_rong, vua_cot};
use super::than::{Chu, mau};
use super::{Ghi, TraLoi, tra};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tuyen::ban_do::json::{self as bj, J};

mau!(MAU_TEN, r"^[^/\\]+\.xlsx$");
mau!(MAU_SHA, r"^[0-9a-f]{64}$");
/// routers/nhap.ADMIN_MACHINE_SOURCE
const NGUON_MAY: &str = "may_quan_tri";

/// BaoCaoMay
struct BaoCaoMay {
    phien: String,
    ten: String,
    sha: String,
    luc: String,
    kiem: Vec<(Box<str>, J)>,
    cac_phien: Vec<String>,
}

fn doc_than(g: &Ghi<'_>) -> Kq<Vec<BaoCaoMay>> {
    let mut t = g.than()?;
    let ds = t.ds_con("bao_cao");
    let ds = t.bat_buoc("bao_cao", ds);
    t.kiem_dai("bao_cao", &ds, 0, 2000);
    let mut ra = Vec::with_capacity(ds.len());
    for mut c in ds {
        let co = c.chu("phien", &chu(0, 120));
        let phien = c.mac_dinh("phien", co, String::new());
        let co = c.chu(
            "ten",
            &Chu {
                it: 1,
                nhieu: 300,
                mau: Some(&MAU_TEN),
            },
        );
        let ten = c.bat_buoc("ten", co);
        let co = c.chu(
            "sha256",
            &Chu {
                it: 0,
                nhieu: usize::MAX,
                mau: Some(&MAU_SHA),
            },
        );
        let sha = c.bat_buoc("sha256", co);
        let co = c.chu("luc", &chu(1, 40));
        let luc = c.bat_buoc("luc", co);
        let kiem = match c.tho_gt("kiem").map(|v| v.get().trim_start().to_string()) {
            None => Vec::new(),
            Some(s) if s.starts_with('{') => match bj::doc(s.as_bytes())? {
                J::Tu(cap) => cap,
                _ => return Err(Loi::Nhuong("dict đọc không được")),
            },
            Some(_) => {
                c.sai("kiem");
                Vec::new()
            }
        };
        let co = c.ds_chu("cac_phien");
        let cac_phien = c.mac_dinh("cac_phien", co, Vec::new());
        c.kiem_dai("cac_phien", &cac_phien, 0, 500);
        t.nhan_con(c);
        ra.push(BaoCaoMay {
            phien,
            ten,
            sha,
            luc,
            kiem,
            cac_phien,
        });
    }
    t.xong()?;
    Ok(ra)
}

/// Phần ghi của một báo cáo, tính ở lượt duyệt trước (không ghi gì).
struct Chuan {
    phien_ocr_id: Option<i64>,
    cac_phien: J,
    cac_s: String,
    co_byte: i64,
    kiem: J,
    kiem_s: String,
    duong: String,
    luc_vn: String,
}

/// `kiem` bỏ `tep_id` của `thong_bao` / `xuat_ho_so` (tệp đó không đẩy lên).
fn kiem_bo_tep(kiem: &[(Box<str>, J)]) -> J {
    J::Tu(
        kiem.iter()
            .map(|(k, v)| match v {
                J::Tu(t) if matches!(k.as_ref(), "thong_bao" | "xuat_ho_so") => (
                    k.clone(),
                    J::Tu(t.iter().filter(|(a, _)| a.as_ref() != "tep_id").cloned().collect()),
                ),
                _ => (k.clone(), v.clone()),
            })
            .collect(),
    )
}

pub async fn bao_cao(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Kq4 {
        them: i64,
        sua: i64,
        khong_doi: i64,
        giu_may_chu: Vec<String>,
    }
    #[derive(Serialize)]
    struct DayLen<'a> {
        #[serde(flatten)]
        kq: &'a Kq4,
        bao_cao: Vec<&'a str>,
    }
    #[derive(Serialize)]
    struct SuKien {
        them: i64,
        sua: i64,
    }
    day_len(g).await?;
    let db = g.id()?;
    let ds = doc_than(g)?;
    let goc = kho(g)?;
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    co.ok_or_else(|| khong_co("Không có địa bàn này."))?;
    let mut thieu: Vec<String> = ds.iter().filter(|b| !kho_co(g, &goc, &b.sha)).map(|b| b.sha.clone()).collect();
    thieu.sort_unstable();
    thieu.dedup();
    if !thieu.is_empty() {
        let cau = format!("{} tệp báo cáo chưa có trong kho tệp — tải tệp lên trước.", thieu.len());
        return Err(loi_thieu(&cau, thieu));
    }
    let mut cua_phien: Vec<(String, i64)> = Vec::new();
    for r in sqlx::query("SELECT ma, id FROM phien_ocr WHERE dia_ban_id = $1")
        .bind(db)
        .fetch_all(&mut *g.kn)
        .await?
    {
        cua_phien.push((r.try_get("ma")?, r.try_get("id")?));
    }
    let id_phien = |ma: &str| cua_phien.iter().find(|x| x.0 == ma).map(|x| x.1);
    let mut la: Vec<&str> = ds
        .iter()
        .filter(|b| !b.phien.is_empty() && id_phien(&nfc(&b.phien)).is_none())
        .map(|b| b.phien.as_str())
        .collect();
    la.sort_unstable();
    la.dedup();
    if !la.is_empty() {
        let cau = format!(
            "Chưa có phiên {} trên máy chủ — đẩy phiên trước rồi mới đẩy báo cáo của nó.",
            la.join(", ")
        );
        return Err(sai(&cau, "bao_cao"));
    }
    let mut kq = Kq4 {
        them: 0,
        sua: 0,
        khong_doi: 0,
        giu_may_chu: Vec::new(),
    };
    // Lượt duyệt trước, không ghi gì: mọi chỗ nhường của từng báo cáo (giờ xuất, tệp chỉ còn trên Drive, NUL trong JSONB, tên / đường dẫn,
    // `tham_so` không phải dict) nổ trước lần ghi đầu (`tep` / `bao_cao`) — nhường sau khi ghi thì bộ đếm id đã bị tiêu, bản Python làm lại
    // ra id khác. Giờ xuất rỗng (422 của bản Python ở đúng báo cáo đó) thì dừng duyệt: bản Python không tới các báo cáo sau.
    let mut chuan: Vec<Chuan> = Vec::with_capacity(ds.len());
    for b in &ds {
        let Some(luc) = gio_thuong(&b.luc)? else { break };
        let ma_phien = nfc(&b.phien);
        let phien_ocr_id = if ma_phien.is_empty() { None } else { id_phien(&ma_phien) };
        let cac_phien = J::Ds(if ma_phien.is_empty() {
            b.cac_phien.iter().map(|s| J::Chu(s.as_str().into())).collect()
        } else {
            Vec::new()
        });
        let co_byte = kho_co_byte(&goc, &b.sha)?;
        let kiem = kiem_bo_tep(&b.kiem);
        let duong = if ma_phien.is_empty() {
            format!("bao_cao_ocr/{}", b.ten)
        } else {
            format!("dot/{ma_phien}/bao_cao/{}", b.ten)
        };
        vua_cot(&b.ten, 300)?;
        vua_cot(&duong, 500)?;
        let (kiem_s, cac_s) = (jsonb(&kiem)?, jsonb(&cac_phien)?);
        // (bc.tham_so or {}).get('nguon'): tham_so khác dict mà không rỗng → bản Python lỗi. Khóa dòng sớm (cùng thứ tự gửi như bản Python);
        // báo cáo trùng đường dẫn trong cùng lần gửi: dòng do lần trước thêm có tham_so là dict, kiểm một lần ở đây là đủ.
        let ts = sqlx::query(
            "SELECT jsonb_typeof(tham_so) = 'object' AS la_dict, CASE WHEN jsonb_typeof(tham_so) = 'object' THEN NULL ELSE tham_so::text END AS khac
               FROM bao_cao WHERE dia_ban_id = $1 AND duong_dan = $2 FOR UPDATE",
        )
        .bind(db)
        .bind(&duong)
        .fetch_optional(&mut *g.kn)
        .await?;
        if let Some(ts) = ts
            && !ts.try_get::<Option<bool>, _>("la_dict")?.unwrap_or(false)
            && !la_rong(cot_j(&ts, "khac")?.as_ref())
        {
            return Err(Loi::Nhuong("tham_so của báo cáo không phải dict (Python lỗi)"));
        }
        chuan.push(Chuan {
            phien_ocr_id,
            cac_phien,
            cac_s,
            co_byte,
            kiem,
            kiem_s,
            duong,
            luc_vn: format!("{luc}+07:00"),
        });
    }
    for (i, b) in ds.iter().enumerate() {
        let Some(c) = chuan.get(i) else {
            return Err(sai(&format!("Giờ xuất của báo cáo {} sai dạng.", b.ten), "bao_cao"));
        };
        let tid = tep_id(g, &b.sha, c.co_byte).await?;
        let bc = sqlx::query(
            "SELECT id, jsonb_typeof(tham_so) = 'object' AS la_dict, (tham_so -> 'nguon')::text AS nguon, phien_ocr_id, cac_phien::text AS cac_phien,
                    tep_id, kiem::text AS kiem, tao_luc = $3::timestamptz AS cung_luc
               FROM bao_cao WHERE dia_ban_id = $1 AND duong_dan = $2 FOR UPDATE",
        )
        .bind(db)
        .bind(&c.duong)
        .bind(&c.luc_vn)
        .fetch_optional(&mut *g.kn)
        .await?;
        let Some(bc) = bc else {
            sqlx::query(
                "INSERT INTO bao_cao (dia_ban_id, ten, duong_dan, tham_so, phien_ocr_id, cac_phien, tep_id, kiem, tao_luc)
                 VALUES ($1, $2, $3, jsonb_build_object('nguon', $4::text), $5, $6::jsonb, $7, $8::jsonb, $9::timestamptz)",
            )
            .bind(db)
            .bind(&b.ten)
            .bind(&c.duong)
            .bind(NGUON_MAY)
            .bind(c.phien_ocr_id)
            .bind(&c.cac_s)
            .bind(tid)
            .bind(&c.kiem_s)
            .bind(&c.luc_vn)
            .execute(&mut *g.kn)
            .await?;
            kq.them += 1;
            continue;
        };
        // (bc.tham_so or {}).get('nguon') != NGUON_MAY — tham_so khác dict đã kiểm ở lượt trước (dòng đã khóa): là rỗng, coi như {}
        let nguon = if bc.try_get::<Option<bool>, _>("la_dict")?.unwrap_or(false) {
            cot_j(&bc, "nguon")?
        } else {
            None
        };
        if nguon.as_ref().and_then(J::chu) != Some(NGUON_MAY) {
            kq.giu_may_chu.push(c.duong.clone());
            continue;
        }
        let khac = bc.try_get::<Option<i64>, _>("phien_ocr_id")? != c.phien_ocr_id
            || !bang(&cot_j(&bc, "cac_phien")?.unwrap_or(J::Rong), &c.cac_phien)?
            || bc.try_get::<i64, _>("tep_id")? != tid
            || !bang(&cot_j(&bc, "kiem")?.unwrap_or(J::Rong), &c.kiem)?
            || !bc.try_get::<bool, _>("cung_luc")?;
        if !khac {
            kq.khong_doi += 1;
            continue;
        }
        sqlx::query(
            "UPDATE bao_cao SET phien_ocr_id = $2, cac_phien = $3::jsonb, tep_id = $4, kiem = $5::jsonb, tao_luc = $6::timestamptz WHERE id = $1",
        )
        .bind(bc.try_get::<i64, _>("id")?)
        .bind(c.phien_ocr_id)
        .bind(&c.cac_s)
        .bind(tid)
        .bind(&c.kiem_s)
        .bind(&c.luc_vn)
        .execute(&mut *g.kn)
        .await?;
        kq.sua += 1;
    }
    if kq.them > 0 || kq.sua > 0 {
        let day = DayLen {
            kq: &kq,
            bao_cao: ds.iter().take(50).map(|b| b.ten.as_str()).collect(),
        };
        ghi_day_len(g, "bao_cao", db, &day).await?;
        phat(
            g,
            "sua",
            "bao_cao",
            db,
            db,
            &SuKien {
                them: kq.them,
                sua: kq.sua,
            },
        )
        .await?;
    }
    tra(StatusCode::OK, &kq)
}
