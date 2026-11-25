//! `banin-may-chu lam-viec [--mot-lan] [--nghi N]` = vòng của `python -m trung_tam.lam_viec` (máy làm việc của máy chủ): nhận việc
//! `bao_cao` / `buoc_1` / `buoc_2` / `cap_nhat_so` trong hàng đợi đúng như `viec.nhan(phiên, None, CAC_LOAI, giay_thue=1800)` — việc quá
//! hạn đã nhận đủ 3 lần thì đặt `loi`, rồi nhận việc cũ nhất đang chờ (đã tới giờ) hay quá hạn thuê, `FOR UPDATE SKIP LOCKED`, mỗi chuyển
//! trạng thái một sự kiện `viec` trong cùng giao dịch — rồi làm từng việc một (một việc một lúc như bản Python, nên Bước 2 và Bước 5 của
//! cùng một sổ không chạy chồng nhau).
//!
//! Thân việc (dựng vùng tạm, gọi Bước 1 / 2 / 5, áp kết quả về CSDL và kho tệp) CHƯA có bản Rust: mọi loại giao lại cho bản Python của
//! đúng việc đó (`python -m trung_tam.lam_viec --viec <id> --lan <lần nhận>` — cùng hàm `lam_da_nhan`, CSDL + kho tệp như khi bản Python
//! tự nhận). Loại nào có bản Rust sau này thì thêm vào [`lam`]; còn dạng chưa chắc thì vẫn giao Python.

use std::process::ExitCode;
use std::time::Duration;

use sqlx::{Connection, PgConnection};

use super::{DongLenh, Kq, NHUONG, Thoat, Tuy, doc_dong_lenh};

/// lam_viec.CAC_LOAI (bo_chay, buoc_1, buoc_2, so_nen .LOAI_VIEC)
const CAC_LOAI: [&str; 4] = ["bao_cao", "buoc_1", "buoc_2", "cap_nhat_so"];
/// bo_chay.GIAY_THUE — thuê lúc nhận
const GIAY_THUE: i64 = 1800;
/// viec.SO_LAN_TOI_DA
const SO_LAN_TOI_DA: i32 = 3;

macro_rules! gio {
    ($cot:literal) => {
        concat!("regexp_replace(", crate::sql_gio!($cot), ", '\\.000000', '')")
    };
}

/// dong_bo.phat(phiên, 'sua', 'viec', id, dia_ban_id, viec.ra_viec(v)) sau khi ghi: dựng dict của ra_viec ngay trong CSDL (giờ như
/// `isoformat()` theo múi của phiên, bỏ phần giây lẻ khi bằng 0; tham_so / ket_qua chép nguyên JSONB).
const PHAT_VIEC: &str = concat!(
    "INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu)
     SELECT dia_ban_id, 'sua', 'viec', id::text, jsonb_build_object(
        'id', id, 'dia_ban_id', dia_ban_id, 'phien_ocr_id', phien_ocr_id, 'loai', loai, 'khoa_trung', khoa_trung,
        'tham_so', tham_so, 'trang_thai', trang_thai, 'tien_do', tien_do, 'thong_bao', thong_bao, 'ket_qua', ket_qua, 'loi', loi,
        'nguoi_tao_id', nguoi_tao_id, 'thiet_bi_nhan_id', thiet_bi_nhan_id, 'lan_nhan', so_lan_nhan,
        'han_thue', ",
    gio!("han_thue"),
    ", 'khong_truoc', ",
    gio!("khong_truoc"),
    ",
        'qua_han', coalesce(trang_thai = 'dang_lam' AND han_thue < clock_timestamp(), false),
        'tao_luc', ",
    gio!("tao_luc"),
    ", 'bat_dau_luc', ",
    gio!("bat_dau_luc"),
    ", 'xong_luc', ",
    gio!("xong_luc"),
    ")
       FROM viec WHERE id = $1"
);

/// Điều kiện chung của viec.nhan khi thiet_bi_id / nguoi_dung_id là None: đúng loại, không nhắm máy thợ nào.
macro_rules! loc {
    () => {
        "loai = ANY($1) AND (tham_so ->> 'may_tho') IS NULL AND (tham_so ->> 'may_tho_cua') IS NULL"
    };
}

pub async fn chay(args: &[String]) -> ExitCode {
    match lam_vong(args).await {
        Ok(()) => ExitCode::SUCCESS,
        Err(Thoat::Nhuong(_)) => ExitCode::from(NHUONG),
        Err(Thoat::Dung(cau) | Thoat::Hong(cau)) => {
            eprintln!("lam-viec: {cau}");
            ExitCode::FAILURE
        }
    }
}

struct ThamSo {
    mot_lan: bool,
    nghi: Duration,
}

/// `--mot-lan`, `--nghi N` (type=float của argparse: chỉ nhận số thập phân ASCII trần, còn lại nhường).
fn doc(args: &[String]) -> Kq<ThamSo> {
    let d: DongLenh = doc_dong_lenh(
        args,
        &[
            Tuy {
                ten: "mot-lan",
                gia_tri: false,
            },
            Tuy {
                ten: "nghi",
                gia_tri: true,
            },
        ],
        0,
    )?;
    let nghi = match d.lay("nghi") {
        None => 5.0,
        Some(n) => {
            let (nguyen, le) = n.split_once('.').unwrap_or((n, "0"));
            let so = |s: &str| !s.is_empty() && s.bytes().all(|c| c.is_ascii_digit());
            if !so(nguyen) || !so(le) {
                return Err(Thoat::Nhuong("--nghi dạng lạ"));
            }
            n.parse::<f64>().map_err(|_| Thoat::Nhuong("--nghi dạng lạ"))?
        }
    };
    Ok(ThamSo {
        mot_lan: d.co("mot-lan"),
        nghi: Duration::try_from_secs_f64(nghi).map_err(|_| Thoat::Nhuong("--nghi ngoài khoảng"))?,
    })
}

async fn lam_vong(args: &[String]) -> Kq<()> {
    let ts = doc(args)?;
    // bản Python dừng với câu của nó khi thiếu kho tệp / cấu hình CSDL: nhường để câu đó in ra
    if crate::cau_hinh::lay("TRUNG_TAM_KHO_TEP").is_none() {
        return Err(Thoat::Nhuong("thiếu TRUNG_TAM_KHO_TEP"));
    }
    let mut kn = ket_noi().await?;
    loop {
        let nhan = nhan_viec(&mut kn)
            .await
            .map_err(|e| Thoat::Hong(format!("nhận việc hỏng: {}", super::loai_loi(&e))))?;
        match nhan {
            Some(v) => lam(&v).await?,
            None if ts.mot_lan => return Ok(()),
            None => tokio::time::sleep(ts.nghi).await,
        }
    }
}

/// Kết nối như bản Python (psycopg): múi giờ của phiên theo máy chủ CSDL — sqlx ép phiên về UTC, nên đặt lại như cửa (csdl.rs).
async fn ket_noi() -> Kq<PgConnection> {
    let mut kn = super::ket_noi().await?;
    sqlx::query("SELECT set_config('TimeZone', current_setting('log_timezone'), false)")
        .execute(&mut kn)
        .await?;
    Ok(kn)
}

/// Việc vừa nhận.
pub struct DaNhan {
    pub id: i64,
    pub lan_nhan: i32,
    pub loai: String,
}

/// viec.nhan(phiên, None, CAC_LOAI, giay_thue=GIAY_THUE) trong một giao dịch → việc đã giao cho máy làm việc của máy chủ, hoặc None.
pub async fn nhan_viec(kn: &mut PgConnection) -> Result<Option<DaNhan>, sqlx::Error> {
    let mut gd = kn.begin().await?;
    let loai: Vec<String> = CAC_LOAI.iter().map(|x| x.to_string()).collect();
    let hong: Vec<(i64, i32)> = sqlx::query_as(concat!(
        "SELECT id, so_lan_nhan FROM viec WHERE ",
        loc!(),
        " AND trang_thai = 'dang_lam' AND han_thue < now() AND so_lan_nhan >= $2 FOR UPDATE SKIP LOCKED"
    ))
    .bind(&loai)
    .bind(SO_LAN_TOI_DA)
    .fetch_all(&mut *gd)
    .await?;
    for (id, so_lan) in hong {
        let cau = format!(
            "Máy làm việc này đã ngừng giữa chừng {so_lan} lần nên không giao lại nữa — xem máy chạy việc, rồi tạo lại việc nếu vẫn cần."
        );
        sqlx::query("UPDATE viec SET trang_thai = 'loi', xong_luc = now(), han_thue = NULL, loi = $2 WHERE id = $1")
            .bind(id)
            .bind(cau)
            .execute(&mut *gd)
            .await?;
        phat(&mut gd, id).await?;
    }
    let chon: Option<i64> = sqlx::query_scalar(concat!(
        "SELECT id FROM viec WHERE ",
        loc!(),
        " AND ((trang_thai = 'cho' AND (khong_truoc IS NULL OR khong_truoc <= now())) OR (trang_thai = 'dang_lam' AND han_thue < now()))
         ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"
    ))
    .bind(&loai)
    .fetch_optional(&mut *gd)
    .await?;
    let Some(id) = chon else {
        gd.commit().await?;
        return Ok(None);
    };
    // nhat_ky_truc_tiep = None qua ORM: JSON null khi đang có giá trị, trống thì để trống (như tuyến nhận việc của cửa)
    let (lan_nhan, loai): (i32, String) = sqlx::query_as(
        "UPDATE viec SET trang_thai = 'dang_lam', thiet_bi_nhan_id = NULL, so_lan_nhan = so_lan_nhan + 1,
                han_thue = now() + make_interval(secs => $2::float8), bat_dau_luc = now(), tien_do = 0, thong_bao = '',
                nhat_ky_truc_tiep = CASE WHEN nhat_ky_truc_tiep IS NULL THEN NULL ELSE 'null'::jsonb END
          WHERE id = $1 RETURNING so_lan_nhan, loai",
    )
    .bind(id)
    .bind(GIAY_THUE)
    .fetch_one(&mut *gd)
    .await?;
    phat(&mut gd, id).await?;
    gd.commit().await?;
    Ok(Some(DaNhan { id, lan_nhan, loai }))
}

async fn phat(kn: &mut PgConnection, id: i64) -> Result<(), sqlx::Error> {
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(crate::tuyen_ghi::KHOA_SU_KIEN)
        .execute(&mut *kn)
        .await?;
    sqlx::query(PHAT_VIEC).bind(id).execute(&mut *kn).await?;
    Ok(())
}

/// Làm một việc đã nhận. Chưa loại nào có bản Rust: giao bản Python của đúng việc đó (BANIN_VIEC_PYTHON, mặc định `python3`), chờ xong.
/// Bản Python tự kiểm máy còn giữ việc, tự báo xong / lỗi; nó chết giữa chừng thì việc hết hạn thuê rồi được nhận lại như khi bản Python
/// tự chạy vòng.
async fn lam(v: &DaNhan) -> Kq<()> {
    eprintln!("lam-viec: nhận việc {} loại {} (lần {})", v.id, v.loai, v.lan_nhan);
    let python = std::env::var("BANIN_VIEC_PYTHON")
        .ok()
        .filter(|p| !p.is_empty())
        .unwrap_or_else(|| "python3".into());
    let ma = tokio::process::Command::new(&python)
        .args([
            "-m",
            "trung_tam.lam_viec",
            "--viec",
            &v.id.to_string(),
            "--lan",
            &v.lan_nhan.to_string(),
        ])
        .kill_on_drop(true)
        .status()
        .await
        .map_err(|e| Thoat::Hong(format!("không chạy được {python}: {:?}", e.kind())))?;
    if !ma.success() {
        eprintln!(
            "lam-viec: việc {}: bản Python thoát {} — việc hết hạn thuê thì được nhận lại",
            v.id,
            ma.code().map_or_else(|| "do tín hiệu".to_string(), |c| format!("mã {c}"))
        );
    }
    Ok(())
}

#[cfg(test)]
mod test {
    use super::*;

    fn ds(x: &[&str]) -> Vec<String> {
        x.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn tham_so() {
        let t = doc(&ds(&[])).ok().unwrap();
        assert!(!t.mot_lan && t.nghi == Duration::from_secs(5));
        let t = doc(&ds(&["--nghi", "0.5", "--mot-lan"])).ok().unwrap();
        assert!(t.mot_lan && t.nghi == Duration::from_millis(500));
        for x in [
            &["--nghi", "1e1"][..],
            &["--nghi", ".5"],
            &["--nghi", "inf"],
            &["-h"],
            &["--viec", "1"],
            &["x"],
        ] {
            assert!(matches!(doc(&ds(x)), Err(Thoat::Nhuong(_))), "{x:?}");
        }
    }
}
