//! `banin-may-chu lam-viec [--mot-lan] [--nghi N]` = vòng của `python -m trung_tam.lam_viec` (máy làm việc của máy chủ): nhận việc
//! `bao_cao` / `buoc_1` / `buoc_2` / `cap_nhat_so` / `doc_bia` trong hàng đợi đúng như `viec.nhan(phiên, None, <loại của làn>,
//! giay_thue=1800)` — việc quá hạn đã nhận đủ 3 lần thì đặt `loi`, rồi nhận việc cũ nhất đang chờ (đã tới giờ) hay quá hạn thuê,
//! `FOR UPDATE SKIP LOCKED`, mỗi chuyển trạng thái một sự kiện `viec` trong cùng giao dịch — rồi làm.
//!
//! Như bản Python (KT-4, 28/11/2026): HAI LÀN chạy cùng lúc, mỗi làn một kết nối và làm lần lượt từng việc của nó — làn dài (`bao_cao`,
//! `buoc_1`) và làn ngắn (`buoc_2`, `cap_nhat_so`, `doc_bia` — đọc mã bìa Tiếp nhận, KT-5); `--mot-lan` thì một vòng mọi loại, lần
//! lượt. Mỗi làn quét hàng đợi mỗi [`QUET_GIAY`] giây (= `viec.tra_qua_han`: quá hạn thuê hơn [`TRA_SAU_GIAY`] giây → về `cho`, đủ 3
//! lần → `loi`). Nhận tín hiệu dừng (SIGTERM / Ctrl+C; Windows: Ctrl+Break / Ctrl+C) thì thôi nhận việc, chờ tiến trình Python
//! đang làm thoát (systemd gửi tín hiệu cho mọi tiến trình của dịch vụ: nó tự trả việc; quá [`CHO_CON_GIAY`] giây thì giết), rồi trả
//! việc về hàng nếu nó còn giữ (= `viec.tra_lai`) — làn dài hỏng cũng dừng làn ngắn đúng cách đó; làn ngắn hỏng (lỗi CSDL lúc nhận
//! việc…) thì mở lại sau [`NGHI_MO_LAI`] giây bằng kết nối mới, làn dài chạy tiếp (= `LanNgan` của bản Python: tiến trình con làn
//! ngắn chết thì mở lại, tiến trình chính chạy tiếp).
//!
//! Thân việc (dựng vùng tạm, gọi Bước 1 / 2 / 5, áp kết quả về CSDL và kho tệp) CHƯA có bản Rust: mọi loại giao lại cho bản Python của
//! đúng việc đó (`python -m trung_tam.lam_viec --viec <id> --lan <lần nhận>` — cùng hàm `lam_da_nhan`, CSDL + kho tệp như khi bản Python
//! tự nhận). Loại nào có bản Rust sau này thì thêm vào [`lam`]; còn dạng chưa chắc thì vẫn giao Python.

use std::process::ExitCode;
use std::sync::Arc;
use std::time::{Duration, Instant};

use sqlx::{Connection, PgConnection};
use tokio::sync::watch;

use super::{DongLenh, Kq, NHUONG, Thoat, Tuy, doc_dong_lenh};

/// lam_viec.CAC_LOAI (bo_chay, buoc_1, buoc_2, so_nen .LOAI_VIEC, tiep_nhan.LOAI_VIEC_BIA)
const CAC_LOAI: [&str; 5] = ["bao_cao", "buoc_1", "buoc_2", "cap_nhat_so", "doc_bia"];
/// lam_viec.LAN_DAI / LAN_NGAN
const LAN_DAI: [&str; 2] = ["bao_cao", "buoc_1"];
const LAN_NGAN: [&str; 3] = ["buoc_2", "cap_nhat_so", "doc_bia"];
/// bo_chay.GIAY_THUE — thuê lúc nhận
const GIAY_THUE: i64 = 1800;
/// viec.SO_LAN_TOI_DA
const SO_LAN_TOI_DA: i32 = 3;
/// lam_viec.QUET_GIAY
const QUET_GIAY: u64 = 60;
/// viec.TRA_SAU_GIAY
const TRA_SAU_GIAY: i64 = 1800;
/// Dừng: chờ tiến trình Python đang làm thoát chừng này giây (systemd giết cả dịch vụ sau 90 giây) — như LanNgan.thoi của bản Python.
const CHO_CON_GIAY: u64 = 60;
/// Tiến trình Python của việc chết vì tín hiệu mà cờ dừng chưa bật: chờ cờ chừng này giây (tín hiệu tới con trước khi tới vòng này).
const CHO_CO_DUNG_GIAY: u64 = 5;
/// lam_viec.LanNgan.NGHI_MO_LAI — làn ngắn hỏng thì mở lại sau chừng này giây.
const NGHI_MO_LAI: u64 = 5;
/// viec.CAU_VE_HANG / CAU_DUNG
const CAU_VE_HANG: &str = "Máy đang làm việc này mất liên lạc quá lâu — việc đã về hàng đợi, sẽ làm lại từ đầu.";
const CAU_DUNG: &str = "Máy làm việc dừng giữa chừng (khởi động lại dịch vụ) — việc đã về hàng đợi, sẽ làm lại từ đầu.";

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

/// Tín hiệu dừng của dịch vụ (đăng ký ngay, trước khi nhận việc nào) → future xong khi tín hiệu tới.
#[cfg(unix)]
fn nghe_dung() -> std::io::Result<impl Future<Output = ()> + Send + 'static> {
    use tokio::signal::unix::{SignalKind, signal};
    let (mut term, mut int) = (signal(SignalKind::terminate())?, signal(SignalKind::interrupt())?);
    Ok(async move {
        tokio::select! {
            _ = term.recv() => {}
            _ = int.recv() => {}
        }
    })
}

/// Windows (máy thử): Ctrl+Break (như SIGBREAK mà bản Python cũng nghe) và Ctrl+C.
#[cfg(windows)]
fn nghe_dung() -> std::io::Result<impl Future<Output = ()> + Send + 'static> {
    use tokio::signal::windows::{ctrl_break, ctrl_c};
    let (mut b, mut c) = (ctrl_break()?, ctrl_c()?);
    Ok(async move {
        tokio::select! {
            _ = b.recv() => {}
            _ = c.recv() => {}
        }
    })
}

async fn lam_vong(args: &[String]) -> Kq<()> {
    let ts = doc(args)?;
    // bản Python dừng với câu của nó khi thiếu kho tệp / cấu hình CSDL: nhường để câu đó in ra
    if crate::cau_hinh::lay("TRUNG_TAM_KHO_TEP").is_none() {
        return Err(Thoat::Nhuong("thiếu TRUNG_TAM_KHO_TEP"));
    }
    let tin_hieu = nghe_dung().map_err(|_| Thoat::Nhuong("không nghe được tín hiệu dừng"))?;
    // mọi kết nối mở trước khi nhận việc nào: không nối được thì còn nhường được
    let kn = ket_noi().await?;
    let kn_ngan = if ts.mot_lan { None } else { Some(ket_noi().await?) };
    let (bao, dung) = watch::channel(false);
    let bao = Arc::new(bao);
    let b = bao.clone();
    tokio::spawn(async move {
        tin_hieu.await;
        b.send_replace(true);
    });
    // làn chính (mọi loại / làn dài) thôi (hỏng / dừng) thì báo làn ngắn dừng đúng cách: chờ việc đang làm, trả việc về hàng
    let ts = &ts;
    let chinh = |loai: &'static [&'static str], kn: PgConnection| {
        let (bao, dung) = (bao.clone(), dung.clone());
        async move {
            let kq = vong(loai, ts, dung, kn).await;
            bao.send_replace(true);
            kq
        }
    };
    match kn_ngan {
        None => chinh(&CAC_LOAI, kn).await,
        Some(kn_ngan) => {
            let (dai, ngan) = tokio::join!(chinh(&LAN_DAI, kn), lan_ngan(ts, dung.clone(), kn_ngan));
            dai.and(ngan)
        }
    }
}

/// Làn ngắn (= lam_viec.LanNgan): vòng hỏng (CSDL vừa khởi động lại…) thì mở lại sau NGHI_MO_LAI giây bằng kết nối mới — kể cả lúc làn
/// dài đang bận một Bước 5 dài, làn dài không bị dừng theo; thôi khi có tín hiệu dừng (hay làn dài thôi).
async fn lan_ngan(ts: &ThamSo, mut dung: watch::Receiver<bool>, kn: PgConnection) -> Kq<()> {
    let cau = |t: Thoat| match t {
        Thoat::Nhuong(c) => c.to_string(),
        Thoat::Dung(c) | Thoat::Hong(c) => c,
    };
    let mut kn = Some(kn);
    loop {
        if let Some(k) = kn.take() {
            match vong(&LAN_NGAN, ts, dung.clone(), k).await {
                Ok(()) => return Ok(()),
                Err(t) => eprintln!("lam-viec: làn việc ngắn hỏng ({}) — mở lại", cau(t)),
            }
        }
        tokio::select! {
            _ = tokio::time::sleep(Duration::from_secs(NGHI_MO_LAI)) => {}
            _ = async { let _ = dung.wait_for(|d| *d).await; } => return Ok(()),
        }
        match ket_noi().await {
            Ok(k) => kn = Some(k),
            Err(t) => eprintln!("lam-viec: làn việc ngắn chưa nối lại được CSDL ({})", cau(t)),
        }
    }
}

/// Vòng của một làn (lam_viec.vong): quét mỗi QUET_GIAY giây (lượt đầu quét ngay), nhận – làm lần lượt; trống thì `--mot-lan` thôi,
/// không thì nghỉ `--nghi` giây; tín hiệu dừng thì thôi.
async fn vong(loai: &[&str], ts: &ThamSo, mut dung: watch::Receiver<bool>, mut kn: PgConnection) -> Kq<()> {
    let mut lan_quet: Option<Instant> = None;
    loop {
        let da_dung = *dung.borrow();
        if da_dung {
            return Ok(());
        }
        if lan_quet.is_none_or(|t| t.elapsed() >= Duration::from_secs(QUET_GIAY)) {
            match quet(&mut kn).await {
                Ok(0) => {}
                Ok(n) => eprintln!("lam-viec: quét hàng đợi: {n} việc quá hạn thuê đã về hàng / thôi giao"),
                Err(e) => eprintln!("lam-viec: quét hàng đợi hỏng: {}", super::loai_loi(&e)),
            }
            lan_quet = Some(Instant::now());
        }
        let nhan = nhan_viec(&mut kn, loai)
            .await
            .map_err(|e| Thoat::Hong(format!("nhận việc hỏng: {}", super::loai_loi(&e))))?;
        match nhan {
            Some(v) => lam(&v, &mut kn, &mut dung).await?,
            None if ts.mot_lan => return Ok(()),
            None => {
                tokio::select! {
                    _ = tokio::time::sleep(ts.nghi) => {}
                    _ = dung.changed() => {}
                }
            }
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

/// viec._ngung: việc quá hạn đã nhận đủ SO_LAN_TOI_DA lần → `loi`.
async fn ngung(kn: &mut PgConnection, id: i64, so_lan: i32) -> Result<(), sqlx::Error> {
    let cau = format!(
        "Máy làm việc này đã ngừng giữa chừng {so_lan} lần nên không giao lại nữa — xem máy chạy việc, rồi tạo lại việc nếu vẫn cần."
    );
    sqlx::query("UPDATE viec SET trang_thai = 'loi', xong_luc = now(), han_thue = NULL, loi = $2 WHERE id = $1")
        .bind(id)
        .bind(cau)
        .execute(&mut *kn)
        .await?;
    phat(kn, id).await
}

/// viec.tra_qua_han(phiên) trong một giao dịch → số việc đã đổi.
async fn quet(kn: &mut PgConnection) -> Result<usize, sqlx::Error> {
    let mut gd = kn.begin().await?;
    let cac: Vec<(i64, i32)> = sqlx::query_as(
        "SELECT id, so_lan_nhan FROM viec WHERE trang_thai = 'dang_lam' AND han_thue < now() - make_interval(secs => $1::float8)
          ORDER BY id FOR UPDATE SKIP LOCKED",
    )
    .bind(TRA_SAU_GIAY)
    .fetch_all(&mut *gd)
    .await?;
    for &(id, so_lan) in &cac {
        if so_lan >= SO_LAN_TOI_DA {
            ngung(&mut gd, id, so_lan).await?;
        } else {
            sqlx::query("UPDATE viec SET trang_thai = 'cho', thiet_bi_nhan_id = NULL, han_thue = NULL, thong_bao = $2 WHERE id = $1")
                .bind(id)
                .bind(CAU_VE_HANG)
                .execute(&mut *gd)
                .await?;
            phat(&mut gd, id).await?;
        }
    }
    gd.commit().await?;
    Ok(cac.len())
}

/// viec.nhan(phiên, None, loai, giay_thue=GIAY_THUE) trong một giao dịch → việc đã giao cho máy làm việc của máy chủ, hoặc None.
pub async fn nhan_viec(kn: &mut PgConnection, loai: &[&str]) -> Result<Option<DaNhan>, sqlx::Error> {
    let mut gd = kn.begin().await?;
    let loai: Vec<String> = loai.iter().map(|x| x.to_string()).collect();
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
        ngung(&mut gd, id, so_lan).await?;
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

/// viec.tra_lai(phiên, None, id, lần nhận): máy làm việc của máy chủ còn giữ đúng lần nhận đó → về `cho` (câu CAU_DUNG) → true.
async fn tra_lai(kn: &mut PgConnection, v: &DaNhan) -> Result<bool, sqlx::Error> {
    let mut gd = kn.begin().await?;
    let co: Option<i64> = sqlx::query_scalar(
        "UPDATE viec SET trang_thai = 'cho', thiet_bi_nhan_id = NULL, han_thue = NULL, thong_bao = $3
          WHERE id = $1 AND trang_thai = 'dang_lam' AND thiet_bi_nhan_id IS NULL AND so_lan_nhan = $2 RETURNING id",
    )
    .bind(v.id)
    .bind(v.lan_nhan)
    .bind(CAU_DUNG)
    .fetch_optional(&mut *gd)
    .await?;
    if co.is_some() {
        phat(&mut gd, v.id).await?;
    }
    gd.commit().await?;
    Ok(co.is_some())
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
/// tự chạy vòng. Tín hiệu dừng tới (trước hay trong lúc làm): chờ nó thoát (tối đa CHO_CON_GIAY giây rồi giết), trả việc về hàng nếu
/// còn giữ — kể cả khi nó chết vì tín hiệu trước lúc cờ dừng bật (chờ cờ tối đa CHO_CO_DUNG_GIAY giây).
async fn lam(v: &DaNhan, kn: &mut PgConnection, dung: &mut watch::Receiver<bool>) -> Kq<()> {
    eprintln!("lam-viec: nhận việc {} loại {} (lần {})", v.id, v.loai, v.lan_nhan);
    let da_dung = *dung.borrow();
    if !da_dung {
        let python = std::env::var("BANIN_VIEC_PYTHON")
            .ok()
            .filter(|p| !p.is_empty())
            .unwrap_or_else(|| "python3".into());
        let mut con = tokio::process::Command::new(&python)
            .args([
                "-m",
                "trung_tam.lam_viec",
                "--viec",
                &v.id.to_string(),
                "--lan",
                &v.lan_nhan.to_string(),
            ])
            .kill_on_drop(true)
            .spawn()
            .map_err(|e| Thoat::Hong(format!("không chạy được {python}: {:?}", e.kind())))?;
        let ma = tokio::select! {
            ma = con.wait() => ma,
            // khối async riêng: bỏ Ref của watch ngay (giữ qua lần chờ dưới thì làn kia không báo dừng được)
            _ = async { let _ = dung.wait_for(|d| *d).await; } => {
                match tokio::time::timeout(Duration::from_secs(CHO_CON_GIAY), con.wait()).await {
                    Ok(ma) => ma,
                    Err(_) => {
                        let _ = con.start_kill();
                        con.wait().await
                    }
                }
            }
        }
        .map_err(|e| Thoat::Hong(format!("chờ {python} hỏng: {:?}", e.kind())))?;
        if chet_vi_tin_hieu(&ma) {
            // tín hiệu dừng của dịch vụ có thể tới tiến trình con (chết ngay, chưa kịp tự trả việc) trước khi cờ `dung` bật — chờ cờ một
            // lúc để còn trả việc ở dưới, không để việc treo tới hết thuê
            let _ = tokio::time::timeout(Duration::from_secs(CHO_CO_DUNG_GIAY), async {
                let _ = dung.wait_for(|d| *d).await;
            })
            .await;
        }
        if !ma.success() {
            eprintln!(
                "lam-viec: việc {}: bản Python thoát {} — việc hết hạn thuê thì được nhận lại",
                v.id,
                ma.code().map_or_else(|| "do tín hiệu".to_string(), |c| format!("mã {c}"))
            );
        }
    }
    let da_dung = *dung.borrow();
    if da_dung {
        match tra_lai(kn, v).await {
            Ok(true) => eprintln!("lam-viec: việc {}: dừng giữa chừng — đã trả về hàng đợi", v.id),
            Ok(false) => {}
            Err(e) => eprintln!("lam-viec: việc {}: không trả được về hàng đợi: {}", v.id, super::loai_loi(&e)),
        }
    }
    Ok(())
}

/// Tiến trình con thoát vì tín hiệu: Unix — không có mã thoát (SIGTERM / SIGKILL… chưa có chỗ bắt); Windows — STATUS_CONTROL_C_EXIT
/// (Ctrl+C / Ctrl+Break tới trước khi Python đặt bộ bắt tín hiệu).
fn chet_vi_tin_hieu(ma: &std::process::ExitStatus) -> bool {
    #[cfg(windows)]
    {
        ma.code() == Some(0xC000_013A_u32 as i32)
    }
    #[cfg(not(windows))]
    {
        ma.code().is_none()
    }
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
            &["--chi-viec-ngan"],
            &["x"],
        ] {
            assert!(matches!(doc(&ds(x)), Err(Thoat::Nhuong(_))), "{x:?}");
        }
    }

    #[test]
    fn nhan_ra_con_chet_vi_tin_hieu() {
        #[cfg(unix)]
        use std::os::unix::process::ExitStatusExt;
        #[cfg(windows)]
        use std::os::windows::process::ExitStatusExt;
        use std::process::ExitStatus;
        #[cfg(windows)]
        let (tin_hieu, thuong) = (ExitStatus::from_raw(0xC000_013A), ExitStatus::from_raw(1));
        // trạng thái thô của waitpid: số tín hiệu (15 = SIGTERM) → chết vì tín hiệu; 1 << 8 → thoát mã 1
        #[cfg(unix)]
        let (tin_hieu, thuong) = (ExitStatus::from_raw(15), ExitStatus::from_raw(1 << 8));
        assert!(chet_vi_tin_hieu(&tin_hieu));
        assert!(!chet_vi_tin_hieu(&thuong) && !chet_vi_tin_hieu(&ExitStatus::from_raw(0)));
    }

    #[test]
    fn hai_lan_chia_het_cac_loai() {
        let mut gop: Vec<&str> = LAN_DAI.iter().chain(LAN_NGAN.iter()).copied().collect();
        gop.sort_unstable();
        let mut moi = CAC_LOAI.to_vec();
        moi.sort_unstable();
        assert_eq!(gop, moi);
    }
}
