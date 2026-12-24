//! Tự dọn theo hạn lưu (`trung_tam/han_luu.py`, BM-13): `banin-may-chu han-luu [--thu]` = một lượt của
//! `python -m trung_tam.han_luu [--thu]`, cùng chế độ, cùng dòng JSON tóm tắt, cùng thay đổi CSDL / đĩa.
//! Timer `banin-han-luu` vẫn chạy bản Python — lệnh này chưa nối vào lịch, mặc định `TRUNG_TAM_HAN_LUU=tat`
//! không làm gì như bản Python.
//!
//! Ba luật, chỉ theo tuổi: (1) ảnh trang Tiếp nhận của hồ sơ đã chuyển / đã hủy quá 30 ngày (cả ngày nhận lẫn
//! lần chuyển / hủy) — chỉ khi Drive giữ bản gốc kho tệp (`TRUNG_TAM_KHO_TEP` + `TRUNG_TAM_KHO_DRIVE_TOKEN`)
//! và mọi ảnh đã có dấu `.drive` lên Drive; bỏ ảnh trang như `tiep_nhan.don_anh` (hồ sơ giữ, `chuyen.don_anh`,
//! sự kiện, nhật ký `don_anh` từng địa bàn), tệp không còn dòng `tep` thì bỏ khỏi đĩa sau commit dưới khóa
//! `tep:<sha256>`; (2) `tn_lich_su` cũ hơn 90 ngày; (3) `nhat_ky` cũ hơn 24 tháng qua hàm
//! `nhat_ky_xoa_qua_han`. Lượt có xóa ghi một dòng nhật ký `han_luu` (chỉ số đếm). Không gọi Drive.
//! Dạng chưa chắc làm trùng (tham số lạ, `chuyen` không phải dict, sha256 lạ, lỗi CSDL trước commit đầu)
//! → nhường 75 trước khi ghi gì; hỏng sau commit thì báo lỗi, không nhường (tránh xóa hai lần).

use std::collections::{BTreeSet, HashMap};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use serde_json::{Value, json};
use sqlx::types::Json;
use sqlx::{Connection, PgConnection, Row};

use super::{Kq, Thoat, Tuy, doc_dong_lenh, ghi_xong, ket_noi};

/// tiep_nhan.NGAY_GIU_ANH / han_luu.IMAGE_DAYS
const IMAGE_DAYS: i32 = 30;
/// han_luu.TN_HISTORY_DAYS
const TN_HISTORY_DAYS: i32 = 90;
/// dong_bo.KHOA_SU_KIEN
const KHOA_SU_KIEN: i64 = 731_420_001;
const BO_QUA_KHONG_DRIVE: &str = "máy chủ không có Drive giữ bản gốc kho tệp — ảnh trên đĩa là bản duy nhất, không xóa";
const CAU_TAT: &str = "Tự dọn theo hạn lưu đang tắt (TRUNG_TAM_HAN_LUU) — không làm gì; xem trước bằng --thu";

#[derive(Clone, Copy, Debug, PartialEq)]
enum CheDo {
    Tat,
    Thu,
    Bat,
}

impl CheDo {
    fn ten(self) -> &'static str {
        match self {
            CheDo::Tat => "tat",
            CheDo::Thu => "thu",
            CheDo::Bat => "bat",
        }
    }
}

/// han_luu.che_do: `--thu` thắng; giá trị lạ của biến tính như `tat`.
fn che_do(bien: Option<&str>, thu: bool) -> CheDo {
    if thu {
        CheDo::Thu
    } else {
        match bien {
            Some("thu") => CheDo::Thu,
            Some("bat") => CheDo::Bat,
            _ => CheDo::Tat,
        }
    }
}

/// Một hồ sơ quá hạn còn ảnh trang: (địa bàn id, mã địa bàn, mã hồ sơ, số trang, id hồ sơ).
struct HoSoQuaHan {
    dia_ban_id: i64,
    ma_dia_ban: String,
    ma_ho_so: Option<String>,
    trang: i64,
    id: i64,
}

struct TomTat {
    che_do: CheDo,
    truoc_ngay: String,
    ho_so: usize,
    trang: i64,
    ma: Vec<String>,
    bo_qua: Option<&'static str>,
    tep_xoa: Option<usize>,
    tn_lich_su: i64,
    nhat_ky: i64,
}

impl TomTat {
    /// Một dòng JSON đúng thứ tự khóa của dict bản Python (`json.dumps(..., ensure_ascii=False)`).
    fn dong_json(&self) -> String {
        let mut anh = format!(
            "{{\"truoc_ngay\": {}, \"ho_so\": {}, \"trang\": {}, \"ma\": {}",
            json!(self.truoc_ngay),
            self.ho_so,
            self.trang,
            serde_json::to_string(&self.ma).unwrap_or_else(|_| "[]".into())
        );
        if let Some(bo_qua) = self.bo_qua {
            anh.push_str(&format!(", \"bo_qua\": {}", json!(bo_qua)));
        }
        if let Some(tep_xoa) = self.tep_xoa {
            anh.push_str(&format!(", \"tep_xoa\": {tep_xoa}"));
        }
        anh.push('}');
        format!(
            "{{\"che_do\": {}, \"anh_tiep_nhan\": {}, \"tn_lich_su\": {}, \"nhat_ky\": {}}}",
            json!(self.che_do.ten()),
            anh,
            self.tn_lich_su,
            self.nhat_ky
        )
    }
}

/// Kho tệp + Drive giữ bản gốc (han_luu.co_drive): có cả thư mục kho lẫn token Drive.
fn kho_co_drive() -> Option<PathBuf> {
    let kho = crate::cau_hinh::lay("TRUNG_TAM_KHO_TEP").map(PathBuf::from)?;
    crate::cau_hinh::lay("TRUNG_TAM_KHO_DRIVE_TOKEN")?;
    Some(kho)
}

fn sha_hop_le(sha: &str) -> bool {
    sha.len() == 64 && sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// KhoTep.dau: dấu "đã lên Drive" của tệp.
fn dau(kho: &Path, sha: &str) -> PathBuf {
    kho.join(".drive").join(&sha[..2]).join(&sha[2..4]).join(sha)
}

/// lich_su.dat(phien, nguon='tu_dong') đầu một giao dịch ghi: người / email / thiết bị trống, lượt mới.
async fn dat_tu_dong(kn: &mut PgConnection) -> Kq<()> {
    let luot = crate::tuyen_ghi::uuid4_hex().map_err(|_| Thoat::Nhuong("không sinh được lượt"))?;
    sqlx::query(
        "SELECT set_config('banin.nguoi_dung_id', '', true), set_config('banin.email', '', true),
                set_config('banin.thiet_bi_id', '', true), set_config('banin.nguon', 'tu_dong', true),
                set_config('banin.luot', $1, true), set_config('banin.bo_them', '', true)",
    )
    .bind(luot)
    .execute(kn)
    .await?;
    Ok(())
}

/// nhat_ky.ghi(phien, None, …): người / thiết bị / đối tượng id trống (doi_tuong_id NULL, truoc JSON null).
async fn ghi_nhat_ky(kn: &mut PgConnection, hanh_dong: &str, doi_tuong: &str, sau: Value, dia_ban_id: Option<i64>) -> Kq<()> {
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES (NULL, NULL, $1, $2, $3, NULL, $4, $5)",
    )
    .bind(dia_ban_id)
    .bind(hanh_dong)
    .bind(doi_tuong)
    .bind(Json(None::<Value>))
    .bind(Json(Some(sau)))
    .execute(kn)
    .await?;
    Ok(())
}

/// han_luu._expired_images: hồ sơ đã chuyển / đã hủy quá hạn còn ảnh trang, mọi ảnh đã có dấu lên Drive.
async fn ho_so_qua_han(kn: &mut PgConnection, truoc_ngay: &str, kho: &Path) -> Kq<Vec<HoSoQuaHan>> {
    let hang = sqlx::query(
        "SELECT h.dia_ban_id, d.ma AS ma_dia_ban, h.ma, count(t.id) AS trang, h.id,
                array_agg(tep.sha256) AS cac_sha
           FROM tn_ho_so h
           JOIN tn_trang t ON t.ho_so_id = h.id
           JOIN tep ON tep.id = t.tep_id
           JOIN dia_ban d ON d.id = h.dia_ban_id
          WHERE h.ngay < $1::text::date AND h.trang_thai IN ('da_chuyen', 'huy')
            AND h.sua_luc < now() - make_interval(days => $2)
            AND ((h.chuyen ->> 'luc')::timestamptz IS NULL
                 OR (h.chuyen ->> 'luc')::timestamptz < now() - make_interval(days => $2))
          GROUP BY h.dia_ban_id, d.ma, h.id, h.ma
          ORDER BY h.dia_ban_id, h.id",
    )
    .bind(truoc_ngay)
    .bind(IMAGE_DAYS)
    .fetch_all(kn)
    .await?;
    let mut ra = Vec::new();
    for r in hang {
        let cac_sha: Vec<String> = r.try_get("cac_sha")?;
        // KhoTep.duong ném ValueError với sha lạ — nhường trước khi ghi gì, bản Python báo lỗi của nó
        if cac_sha.iter().any(|sha| !sha_hop_le(sha)) {
            return Err(Thoat::Nhuong("sha256 không hợp lệ"));
        }
        if !cac_sha.iter().all(|sha| dau(kho, sha).is_file()) {
            continue;
        }
        ra.push(HoSoQuaHan {
            dia_ban_id: r.try_get("dia_ban_id")?,
            ma_dia_ban: r.try_get("ma_dia_ban")?,
            ma_ho_so: r.try_get("ma")?,
            trang: r.try_get("trang")?,
            id: r.try_get("id")?,
        });
    }
    Ok(ra)
}

/// tiep_nhan.don_anh(phien, None, dia_ban_id, truoc_ngay, ids) trong giao dịch đang mở →
/// (số hồ sơ, số trang, [sha256 có thể xóa khỏi kho]). `chuyen` không phải dict → nhường (kiểm hết
/// trước lệnh ghi đầu tiên của cả lượt ở nơi gọi qua cùng câu đọc này).
async fn don_anh(
    kn: &mut PgConnection,
    dia_ban_id: i64,
    truoc_ngay: &str,
    ids: &BTreeSet<i64>,
    luc: &str,
) -> Kq<(usize, usize, Vec<String>)> {
    // cùng câu (không ORDER BY) với bản Python: thứ tự hồ sơ quyết định thứ tự sự kiện
    let hang = sqlx::query(
        "SELECT id, chuyen FROM tn_ho_so WHERE dia_ban_id = $1 AND ngay < $2::text::date
            AND trang_thai IN ('da_chuyen', 'huy') FOR UPDATE",
    )
    .bind(dia_ban_id)
    .bind(truoc_ngay)
    .fetch_all(&mut *kn)
    .await?;
    let cac_id: Vec<i64> = hang
        .iter()
        .map(|r| r.try_get::<i64, _>("id"))
        .collect::<Result<Vec<i64>, _>>()?
        .into_iter()
        .filter(|id| ids.contains(id))
        .collect();
    // tiep_nhan.cac_trang: một câu cho mọi hồ sơ
    let mut trang_cua: HashMap<i64, Vec<(i64, i64)>> = HashMap::new();
    for t in sqlx::query("SELECT id, ho_so_id, tep_id FROM tn_trang WHERE ho_so_id = ANY($1) ORDER BY ho_so_id, loai, stt")
        .bind(&cac_id)
        .fetch_all(&mut *kn)
        .await?
    {
        trang_cua
            .entry(t.try_get("ho_so_id")?)
            .or_default()
            .push((t.try_get("id")?, t.try_get("tep_id")?));
    }
    // {**(h.chuyen or {}), 'don_anh': luc}: chuyen dạng khác dict (list / chữ / số) bản Python lỗi — nhường
    let mut cac = Vec::new();
    for r in &hang {
        let id: i64 = r.try_get("id")?;
        if !ids.contains(&id) {
            continue;
        }
        let Some(trang) = trang_cua.remove(&id) else { continue };
        let chuyen: Option<Value> = r.try_get("chuyen")?;
        if let Some(c) = &chuyen
            && !c.is_object()
            && !c.is_null()
        {
            return Err(Thoat::Nhuong("chuyen không phải dict"));
        }
        cac.push((id, trang));
    }
    let (mut tep, mut so_ho_so, mut so_trang) = (BTreeSet::new(), 0usize, 0usize);
    for (hs, trang) in &cac {
        let trang_id: Vec<i64> = trang.iter().map(|t| t.0).collect();
        tep.extend(trang.iter().map(|t| t.1));
        sqlx::query("DELETE FROM tn_trang WHERE id = ANY($1)")
            .bind(&trang_id)
            .execute(&mut *kn)
            .await?;
        (so_ho_so, so_trang) = (so_ho_so + 1, so_trang + trang.len());
        // _sua + phat('sua', h): chuyen.don_anh, phien_ban + 1, sua_luc = now(), sự kiện tn_ho_so
        let r = sqlx::query(
            "UPDATE tn_ho_so
                SET chuyen = CASE WHEN jsonb_typeof(chuyen) = 'object' THEN chuyen ELSE '{}'::jsonb END
                             || jsonb_build_object('don_anh', $2::text),
                    phien_ban = phien_ban + 1, sua_luc = now()
              WHERE id = $1
              RETURNING dia_ban_id, to_char(ngay, 'YYYY-MM-DD') AS ngay, trang_thai, phien_ban",
        )
        .bind(hs)
        .bind(luc)
        .fetch_one(&mut *kn)
        .await?;
        sqlx::query("SELECT pg_advisory_xact_lock($1)")
            .bind(KHOA_SU_KIEN)
            .execute(&mut *kn)
            .await?;
        let du_lieu = json!({
            "ngay": r.try_get::<String, _>("ngay")?,
            "trang_thai": r.try_get::<String, _>("trang_thai")?,
            "phien_ban": r.try_get::<i32, _>("phien_ban")?,
        });
        sqlx::query(
            "INSERT INTO su_kien (loai, doi_tuong, doi_tuong_id, dia_ban_id, du_lieu)
             VALUES ('sua', 'tn_ho_so', $1, $2, $3)",
        )
        .bind(hs.to_string())
        .bind(r.try_get::<i64, _>("dia_ban_id")?)
        .bind(Json(du_lieu))
        .execute(&mut *kn)
        .await?;
    }
    // tệp còn chỗ khác dùng thì giữ: xóa trong savepoint, lỗi (vướng khóa ngoại…) thì thôi
    let mut xoa = Vec::new();
    for tid in tep {
        sqlx::query("SAVEPOINT banin_don_anh").execute(&mut *kn).await?;
        let kq = sqlx::query_scalar::<_, String>("DELETE FROM tep WHERE id = $1 RETURNING sha256")
            .bind(tid)
            .fetch_optional(&mut *kn)
            .await;
        match kq {
            Ok(sha) => {
                sqlx::query("RELEASE SAVEPOINT banin_don_anh").execute(&mut *kn).await?;
                xoa.extend(sha);
            }
            Err(_) => {
                sqlx::query("ROLLBACK TO SAVEPOINT banin_don_anh").execute(&mut *kn).await?;
            }
        }
    }
    let tom = json!({
        "truoc_ngay": truoc_ngay, "ho_so": so_ho_so, "trang": so_trang, "tep_xoa": xoa.len(),
    });
    ghi_nhat_ky(kn, "don_anh", "tn_ho_so", tom, Some(dia_ban_id)).await?;
    Ok((so_ho_so, so_trang, xoa))
}

/// tiep_nhan.xoa_tep_anh: tệp kho + bản làm rõ `.lam_ro_gt/<2>/<sha>_*.jpg`; không còn thì thôi.
fn xoa_tep_anh(kho: &Path, sha: &str) -> Result<(), ()> {
    if !sha_hop_le(sha) {
        return Err(());
    }
    let xoa = |p: &Path| match std::fs::remove_file(p) {
        Ok(()) => Ok(()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
        Err(_) => Err(()),
    };
    xoa(&kho.join(&sha[..2]).join(&sha[2..4]).join(sha))?;
    if let Ok(cac) = std::fs::read_dir(kho.join(".lam_ro_gt").join(&sha[..2])) {
        let dau = format!("{sha}_");
        for e in cac.flatten() {
            let ten = e.file_name();
            let ten = ten.to_string_lossy();
            if ten.starts_with(&dau) && ten.ends_with(".jpg") {
                xoa(&e.path())?;
            }
        }
    }
    Ok(())
}

/// tiep_nhan.xoa_tep_neu_bo: giao dịch riêng giữ khóa `tep:<sha256>` từ lúc xét dòng `tep` tới lúc xóa
/// xong tệp → true đã xóa (không còn dòng `tep`) / false giữ. Hỏng sau commit của lượt dọn: không nhường.
async fn xoa_tep_neu_bo(kn: &mut PgConnection, kho: &Path, sha: &str) -> Kq<bool> {
    let mut gd = kn
        .begin()
        .await
        .map_err(|e| Thoat::Hong(format!("Ghi CSDL hỏng: {}", super::loai_loi(&e))))?;
    let lam = async {
        sqlx::query("SELECT pg_advisory_xact_lock($1)")
            .bind(super::khoa_chung::so(&["tep", sha]))
            .execute(&mut *gd)
            .await?;
        let con: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM tep WHERE sha256 = $1)")
            .bind(sha)
            .fetch_one(&mut *gd)
            .await?;
        if !con {
            let (kho, sha) = (kho.to_path_buf(), sha.to_string());
            tokio::task::spawn_blocking(move || xoa_tep_anh(&kho, &sha))
                .await
                .map_err(|_| Thoat::Hong("luồng xóa ảnh chết".into()))?
                .map_err(|()| Thoat::Hong("không xóa được tệp ảnh đã dọn khỏi đĩa".into()))?;
        }
        Ok::<bool, Thoat>(!con)
    }
    .await;
    match lam {
        Ok(da_xoa) => {
            ghi_xong(gd).await?;
            Ok(da_xoa)
        }
        Err(e) => {
            let _ = gd.rollback().await;
            Err(e)
        }
    }
}

/// Một lượt (han_luu.luot + main): in một dòng JSON tóm tắt.
async fn mot_luot(thu: bool) -> Kq<()> {
    let mode = che_do(crate::cau_hinh::lay("TRUNG_TAM_HAN_LUU").as_deref(), thu);
    if mode == CheDo::Tat {
        // bản Python dựng app trước (thiếu cấu hình CSDL thì dừng): thiếu thì nhường nó báo lỗi
        if crate::cau_hinh::lay("TRUNG_TAM_DB_URL").is_none() {
            return Err(Thoat::Nhuong("thiếu TRUNG_TAM_DB_URL"));
        }
        println!("{{\"che_do\": \"tat\", \"cau\": {}}}", json!(CAU_TAT));
        return Ok(());
    }
    let kho = kho_co_drive();
    let mut kn = ket_noi().await?;
    // tiep_nhan.hom_nay() - IMAGE_DAYS (ngày giờ Việt Nam)
    let truoc_ngay: String =
        sqlx::query_scalar("SELECT to_char((clock_timestamp() AT TIME ZONE interval '7 hours')::date - $1::int, 'YYYY-MM-DD')")
            .bind(IMAGE_DAYS)
            .fetch_one(&mut kn)
            .await?;
    let images = match &kho {
        Some(kho) => ho_so_qua_han(&mut kn, &truoc_ngay, kho).await?,
        None => Vec::new(),
    };
    let mut ma: Vec<String> = images
        .iter()
        .map(|h| format!("{}: {}", h.ma_dia_ban, h.ma_ho_so.as_deref().unwrap_or("(chưa có mã)")))
        .collect();
    ma.sort();
    ma.dedup();
    let mut tom = TomTat {
        che_do: mode,
        truoc_ngay: truoc_ngay.clone(),
        ho_so: images.len(),
        trang: images.iter().map(|h| h.trang).sum(),
        ma,
        bo_qua: kho.is_none().then_some(BO_QUA_KHONG_DRIVE),
        tep_xoa: None,
        tn_lich_su: sqlx::query_scalar("SELECT count(*) FROM tn_lich_su WHERE luc < now() - make_interval(days => $1)")
            .bind(TN_HISTORY_DAYS)
            .fetch_one(&mut kn)
            .await?,
        nhat_ky: sqlx::query_scalar("SELECT nhat_ky_xoa_qua_han(true)").fetch_one(&mut kn).await?,
    };
    if mode == CheDo::Thu {
        println!("{}", tom.dong_json());
        return Ok(());
    }

    // bat: luật ảnh một giao dịch (mọi địa bàn), tệp bỏ khỏi đĩa SAU commit
    let (mut dem_ho_so, mut dem_trang, mut xoa_sha) = (0usize, 0usize, Vec::new());
    {
        let mut gd = kn.begin().await?;
        let lam = async {
            dat_tu_dong(&mut gd).await?;
            let luc: String = sqlx::query_scalar(
                "SELECT to_char(clock_timestamp() AT TIME ZONE interval '7 hours', 'YYYY-MM-DD\"T\"HH24:MI:SS') || '+07:00'",
            )
            .fetch_one(&mut *gd)
            .await?;
            let dia_ban: BTreeSet<i64> = images.iter().map(|h| h.dia_ban_id).collect();
            for db in dia_ban {
                let ids: BTreeSet<i64> = images.iter().filter(|h| h.dia_ban_id == db).map(|h| h.id).collect();
                let (hs, tr, xoa) = don_anh(&mut gd, db, &truoc_ngay, &ids, &luc).await?;
                dem_ho_so += hs;
                dem_trang += tr;
                xoa_sha.extend(xoa);
            }
            Ok::<(), Thoat>(())
        }
        .await;
        match lam {
            Ok(()) => ghi_xong(gd).await?,
            Err(e) => {
                let _ = gd.rollback().await;
                return Err(e);
            }
        }
    }
    tom.ho_so = dem_ho_so;
    tom.trang = dem_trang as i64;
    // chỉ tệp đã có dấu lên Drive — bản trên Drive còn nguyên; giữ lại (có lại dòng tep) không đếm
    let mut tep_xoa = 0usize;
    if let Some(kho) = &kho {
        for sha in &xoa_sha {
            if xoa_tep_neu_bo(&mut kn, kho, sha).await? {
                tep_xoa += 1;
            }
        }
    }
    tom.tep_xoa = Some(tep_xoa);

    // luật tn_lich_su + nhat_ky một giao dịch; lượt có xóa ghi một dòng nhật ký han_luu
    {
        let mut gd = kn
            .begin()
            .await
            .map_err(|e| Thoat::Hong(format!("Ghi CSDL hỏng: {}", super::loai_loi(&e))))?;
        let lam = async {
            dat_tu_dong(&mut gd).await?;
            tom.tn_lich_su = sqlx::query("DELETE FROM tn_lich_su WHERE luc < now() - make_interval(days => $1)")
                .bind(TN_HISTORY_DAYS)
                .execute(&mut *gd)
                .await
                .map_err(|e| Thoat::Hong(format!("Ghi CSDL hỏng: {}", super::loai_loi(&e))))?
                .rows_affected() as i64;
            tom.nhat_ky = sqlx::query_scalar("SELECT nhat_ky_xoa_qua_han(false)")
                .fetch_one(&mut *gd)
                .await
                .map_err(|e| Thoat::Hong(format!("Ghi CSDL hỏng: {}", super::loai_loi(&e))))?;
            if tom.ho_so > 0 || tom.tn_lich_su > 0 || tom.nhat_ky > 0 {
                let sau = json!({
                    "anh_ho_so": tom.ho_so, "anh_trang": tom.trang,
                    "tn_lich_su": tom.tn_lich_su, "nhat_ky": tom.nhat_ky, "ma": tom.ma,
                });
                ghi_nhat_ky(&mut gd, "han_luu", "csdl", sau, None)
                    .await
                    .map_err(|_| Thoat::Hong("ghi nhật ký han_luu hỏng".into()))?;
            }
            Ok::<(), Thoat>(())
        }
        .await;
        match lam {
            Ok(()) => ghi_xong(gd).await?,
            Err(e) => {
                let _ = gd.rollback().await;
                return Err(e);
            }
        }
    }
    println!("{}", tom.dong_json());
    Ok(())
}

/// `banin-may-chu han-luu [--thu]` (tham số lạ → nhường: argparse in trợ giúp / báo lỗi).
pub async fn chay(args: &[String]) -> ExitCode {
    let kq = doc_dong_lenh(
        args,
        &[Tuy {
            ten: "thu",
            gia_tri: false,
        }],
        0,
    )
    .and_then(|d| {
        let thu = d.co("thu");
        // doc_dong_lenh đồng bộ, mot_luot bất đồng bộ: chạy qua block_on của tokio hiện tại
        Ok(thu)
    });
    match kq {
        Ok(thu) => super::ma_thoat(mot_luot(thu).await),
        Err(e) => super::ma_thoat(Err(e)),
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn che_do_nhu_python() {
        assert_eq!(che_do(None, false), CheDo::Tat);
        assert_eq!(che_do(Some("tat"), false), CheDo::Tat);
        assert_eq!(che_do(Some("la"), false), CheDo::Tat);
        assert_eq!(che_do(Some("thu"), false), CheDo::Thu);
        assert_eq!(che_do(Some("bat"), false), CheDo::Bat);
        assert_eq!(che_do(Some("bat"), true), CheDo::Thu);
        assert_eq!(che_do(None, true), CheDo::Thu);
    }

    #[test]
    fn dong_json_dung_thu_tu_khoa() {
        let tom = TomTat {
            che_do: CheDo::Bat,
            truoc_ngay: "2026-11-24".into(),
            ho_so: 2,
            trang: 3,
            ma: vec!["tinh_t/xa_h: AB 1".into()],
            bo_qua: None,
            tep_xoa: Some(3),
            tn_lich_su: 2,
            nhat_ky: 2,
        };
        assert_eq!(
            tom.dong_json(),
            "{\"che_do\": \"bat\", \"anh_tiep_nhan\": {\"truoc_ngay\": \"2026-11-24\", \"ho_so\": 2, \
             \"trang\": 3, \"ma\": [\"tinh_t/xa_h: AB 1\"], \"tep_xoa\": 3}, \"tn_lich_su\": 2, \"nhat_ky\": 2}"
        );
        let tom = TomTat {
            che_do: CheDo::Thu,
            bo_qua: Some(BO_QUA_KHONG_DRIVE),
            tep_xoa: None,
            ..tom
        };
        assert!(tom.dong_json().contains("\"bo_qua\": \"máy chủ không có Drive"));
        assert!(!tom.dong_json().contains("tep_xoa"));
    }

    #[test]
    fn dau_va_sha() {
        let sha = "a".repeat(64);
        assert!(sha_hop_le(&sha));
        assert!(!sha_hop_le("A".repeat(64).as_str()));
        assert!(!sha_hop_le("abc"));
        assert_eq!(dau(Path::new("/kho"), &sha), PathBuf::from(format!("/kho/.drive/aa/aa/{sha}")));
    }
}
