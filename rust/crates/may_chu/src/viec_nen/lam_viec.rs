//! `banin-may-chu lam-viec [--mot-lan] [--nghi N]` = vòng của `python -m trung_tam.lam_viec` (máy làm việc của máy chủ): nhận việc
//! `bao_cao` / `buoc_1` / `buoc_2` / `cap_nhat_so` / `doc_bia` / `do_gt` / `sheet_bcn` / `xoa_anh` trong hàng đợi đúng như `viec.nhan(phiên, None, <loại của làn>,
//! giay_thue=1800)` — việc quá hạn đã nhận đủ 3 lần thì đặt `loi`, rồi nhận việc cũ nhất đang chờ (đã tới giờ) hay quá hạn thuê,
//! `FOR UPDATE SKIP LOCKED`, mỗi chuyển trạng thái một sự kiện `viec` trong cùng giao dịch — rồi làm. Câu nhận / quét / trả việc (quy tắc
//! thuê) ở `crate::viec_chung`, dùng chung với tuyến nhận việc của cửa.
//!
//! Như bản Python (KT-4, 28/11/2026): HAI LÀN chạy cùng lúc, mỗi làn một kết nối và làm lần lượt từng việc của nó — làn dài (`bao_cao`,
//! `buoc_1`) và làn ngắn (`buoc_2`, `cap_nhat_so`, `doc_bia` — đọc mã bìa Tiếp nhận, KT-5; `do_gt` — dò thẻ GT, `sheet_bcn` — Google Sheet Báo cáo ngày, `xoa_anh` — xóa ảnh đã dọn, KT-5 phần 2,
//! chỉ có khi `TRUNG_TAM_NEN_HANG_VIEC=1`); `--mot-lan` thì một vòng mọi loại, lần
//! lượt. Mỗi làn quét hàng đợi mỗi [`QUET_GIAY`] giây (= `viec.tra_qua_han`: quá hạn thuê hơn [`TRA_SAU_GIAY`] giây → về `cho`, đủ 3
//! lần → `loi`). Nhận tín hiệu dừng (SIGTERM / Ctrl+C; Windows: Ctrl+Break / Ctrl+C) thì thôi nhận việc, chờ tiến trình Python
//! đang làm thoát (systemd gửi tín hiệu cho mọi tiến trình của dịch vụ: nó tự trả việc; quá [`CHO_CON_GIAY`] giây thì giết), rồi trả
//! việc về hàng nếu nó còn giữ (= `viec.tra_lai`) — làn dài hỏng cũng dừng làn ngắn đúng cách đó; làn ngắn hỏng (lỗi CSDL lúc nhận
//! việc…) thì mở lại sau [`NGHI_MO_LAI`] giây bằng kết nối mới, làn dài chạy tiếp (= `LanNgan` của bản Python: tiến trình con làn
//! ngắn chết thì mở lại, tiến trình chính chạy tiếp).
//!
//! Thân việc: ba loại đã có bản Rust trong [`lam`] — `buoc_2` (= `buoc_2.lam`, ở [`super::buoc_2`]: dựng vùng tạm, chạy
//! Bước 2 đúng lệnh bản Python chạy, áp thửa mới + ô COT_DIEN vào sổ), `xoa_anh` (= `tiep_nhan.lam_xoa_anh`: xóa từng tệp dưới khóa giao dịch
//! `tep:<sha256>`, trừ tệp đã có lại dòng `tep`, một tệp hỏng không chặn tệp sau, còn tệp hỏng thì báo lỗi xin thử lại đúng câu bản
//! Python, xong thì xóa việc khỏi bảng) và `sheet_bcn` (= `tien_do_bao_cao_ngay.lam_dong_bo`: đưa file Báo cáo ngày lên Google Sheet
//! bằng phần Sheet sẵn có `kho_drive::sheet::mo::bao_cao_ngay` như lượt lịch 23:00, lỗi Drive chỉ ghi một dòng, giao dịch cuối lấy
//! khóa file địa bàn trước khi xóa việc rồi đọc lại sha256 — file đổi trong lúc đưa thì xếp lượt mới; chưa nối Drive thì xong không
//! đưa; dạng phần Sheet nhường — file đã rời bộ đệm, token Drive đọc hỏng — thì giao cả việc cho bản Python như dưới). Năm loại còn
//! lại (Bước 1 / 5, ghi sổ nền, đọc bìa, dò thẻ GT) chưa có bản Rust: giao lại cho bản Python của đúng việc đó
//! (`python -m trung_tam.lam_viec --viec <id> --lan <lần nhận>` — cùng hàm `lam_da_nhan`, CSDL + kho tệp như khi bản Python tự nhận).
//! Loại nào có bản Rust sau này thì thêm vào [`lam`]; còn dạng chưa chắc thì vẫn giao Python. Tín hiệu dừng tới giữa thân việc bản
//! Rust: xét cờ dừng giữa các tệp / trước và sau lượt đưa Sheet / trước giao dịch cuối, rồi trả việc về hàng như đường Python.

use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::Arc;
use std::time::{Duration, Instant};

use kho_drive::kho::Kho;
use kho_drive::sheet::{LoiSheet, mo};
use serde_json::Value;
use sqlx::{Connection, PgConnection};
use tokio::sync::watch;

use super::{DongLenh, Kq, NHUONG, Thoat, Tuy, doc_dong_lenh, lich_nen};
use crate::tuyen::bao_cao_ngay::DUONG;
pub use crate::viec_chung::DaNhan;
use crate::viec_chung::{self, PhatViec};

/// lam_viec.CAC_LOAI (bo_chay, buoc_1, buoc_2, so_nen .LOAI_VIEC, tiep_nhan.LOAI_VIEC_BIA / LOAI_VIEC_GT, tien_do_bao_cao_ngay.LOAI_VIEC_SHEET, tiep_nhan.LOAI_VIEC_XOA_ANH)
const CAC_LOAI: [&str; 8] = [
    "bao_cao",
    "buoc_1",
    "buoc_2",
    "cap_nhat_so",
    "doc_bia",
    "do_gt",
    "sheet_bcn",
    "xoa_anh",
];
/// lam_viec.LAN_DAI / LAN_NGAN
const LAN_DAI: [&str; 2] = ["bao_cao", "buoc_1"];
const LAN_NGAN: [&str; 6] = ["buoc_2", "cap_nhat_so", "doc_bia", "do_gt", "sheet_bcn", "xoa_anh"];
/// bo_chay.GIAY_THUE — thuê lúc nhận
const GIAY_THUE: i64 = 1800;
/// lam_viec.QUET_GIAY
const QUET_GIAY: u64 = 60;
/// Dừng: chờ tiến trình Python đang làm thoát chừng này giây (systemd giết cả dịch vụ sau 90 giây) — như LanNgan.thoi của bản Python.
const CHO_CON_GIAY: u64 = 60;
/// Tiến trình Python của việc chết vì tín hiệu mà cờ dừng chưa bật: chờ cờ chừng này giây (tín hiệu tới con trước khi tới vòng này).
const CHO_CO_DUNG_GIAY: u64 = 5;
/// lam_viec.LanNgan.NGHI_MO_LAI — làn ngắn hỏng thì mở lại sau chừng này giây.
const NGHI_MO_LAI: u64 = 5;

macro_rules! gio {
    ($cot:literal) => {
        concat!("regexp_replace(", crate::sql_gio!($cot), ", '\\.000000', '')")
    };
}

/// dong_bo.phat(phiên, $2, 'viec', id, dia_ban_id, viec.ra_viec(v)) sau khi ghi ($2 = 'sua', riêng việc vừa xếp là 'them' như
/// viec.tao): dựng dict của ra_viec ngay trong CSDL (giờ như `isoformat()` theo múi của phiên, bỏ phần giây lẻ khi bằng 0;
/// tham_so / ket_qua chép nguyên JSONB).
const PHAT_VIEC: &str = concat!(
    "INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu)
     SELECT dia_ban_id, $2, 'viec', id::text, jsonb_build_object(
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
    let b = Arc::clone(&bao);
    tokio::spawn(async move {
        tin_hieu.await;
        b.send_replace(true);
    });
    // làn chính (mọi loại / làn dài) thôi (hỏng / dừng) thì báo làn ngắn dừng đúng cách: chờ việc đang làm, trả việc về hàng
    let ts = &ts;
    let chinh = |loai: &'static [&'static str], kn: PgConnection| {
        let (bao, dung) = (Arc::clone(&bao), dung.clone());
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

/// Máy làm việc của máy chủ với quy tắc thuê chung (viec_chung): sự kiện `viec` dựng ngay trong CSDL ([`PHAT_VIEC`]).
pub(super) struct Nen<'a>(pub(super) &'a mut PgConnection);

impl PhatViec for Nen<'_> {
    type Ra = ();
    type Loi = sqlx::Error;
    fn kn(&mut self) -> &mut PgConnection {
        &mut *self.0
    }
    async fn phat(&mut self, id: i64) -> Result<(), sqlx::Error> {
        phat(&mut *self.0, id).await
    }
}

/// viec.tra_qua_han(phiên) trong một giao dịch → số việc đã đổi; rồi dọn thư mục tạm của việc máy thợ (= viec_tam.don của bản Python:
/// việc `doc_phieu` chờ quá giờ → `loi`, tệp `<kho>/.viec_tam/` không còn việc nào giữ thì xóa — `crate::viec_tam`).
async fn quet(kn: &mut PgConnection) -> Result<usize, sqlx::Error> {
    let mut gd = kn.begin().await?;
    let n = viec_chung::tra_qua_han(&mut Nen(&mut gd), viec_chung::TRA_SAU_GIAY).await?;
    let n = n + crate::viec_tam::het_gio(&mut Nen(&mut gd)).await?;
    gd.commit().await?;
    if let Some(goc) = std::env::var_os("TRUNG_TAM_KHO_TEP")
        .map(std::path::PathBuf::from)
        .filter(|p| p.is_absolute())
    {
        let giu: std::collections::HashSet<String> = sqlx::query_scalar(crate::viec_tam::SQL_DANG_DUNG)
            .fetch_all(&mut *kn)
            .await?
            .into_iter()
            .collect();
        let bay_gio = std::time::SystemTime::now();
        let _ = tokio::task::spawn_blocking(move || crate::viec_tam::don_tep(&goc, &giu, bay_gio)).await;
    }
    Ok(n)
}

/// viec.nhan(phiên, None, loai, giay_thue=GIAY_THUE) trong một giao dịch → việc đã giao cho máy làm việc của máy chủ, hoặc None.
pub async fn nhan_viec(kn: &mut PgConnection, loai: &[&str]) -> Result<Option<DaNhan>, sqlx::Error> {
    let mut gd = kn.begin().await?;
    let loai: Vec<String> = loai.iter().map(|x| x.to_string()).collect();
    let hoi = viec_chung::Hoi {
        loai: &loai,
        thiet_bi: None,
        nguoi: None,
        dia_ban: None,
    };
    let v = viec_chung::nhan(&mut Nen(&mut gd), &hoi, GIAY_THUE).await?;
    gd.commit().await?;
    Ok(v.map(|(v, ())| v))
}

/// viec.tra_lai(phiên, None, id, lần nhận): máy làm việc của máy chủ còn giữ đúng lần nhận đó → về `cho` (câu CAU_DUNG) → true.
async fn tra_lai(kn: &mut PgConnection, v: &DaNhan) -> Result<bool, sqlx::Error> {
    let mut gd = kn.begin().await?;
    let co = viec_chung::tra_lai(&mut Nen(&mut gd), v.id, v.lan_nhan).await?;
    gd.commit().await?;
    Ok(co)
}

async fn phat(kn: &mut PgConnection, id: i64) -> Result<(), sqlx::Error> {
    phat_loai(kn, id, "sua").await
}

async fn phat_loai(kn: &mut PgConnection, id: i64, loai: &str) -> Result<(), sqlx::Error> {
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(crate::tuyen_ghi::KHOA_SU_KIEN)
        .execute(&mut *kn)
        .await?;
    sqlx::query(PHAT_VIEC).bind(id).bind(loai).execute(&mut *kn).await?;
    Ok(())
}

/// Kết quả thân việc bản Rust (= chuỗi lam_da_nhan của bản Python trả, cộng hai dạng riêng của vòng này).
pub(super) enum KqThan {
    Xong,
    Loi,
    /// Máy không còn giữ việc (viec._dang_giu ném LoiApi): bỏ kết quả, không ghi gì thêm.
    MatViec,
    /// Dạng chưa chắc làm trùng, chưa ghi gì: giao cả việc cho bản Python như sáu loại chưa có bản Rust.
    GiaoPython(String),
    /// Cờ dừng bật giữa chừng: thôi làm, trả việc về hàng ở cuối [`lam`] như đường Python.
    Dung,
}

/// Làm một việc đã nhận: `buoc_2` / `xoa_anh` / `sheet_bcn` làm bằng thân bản Rust, loại còn lại (và dạng thân bản Rust nhường) giao bản Python
/// của đúng việc đó. Tín hiệu dừng tới (trước hay trong lúc làm): thân bản Rust xét cờ giữa các bước, đường Python chờ tiến trình con
/// thoát; rồi trả việc về hàng nếu còn giữ.
async fn lam(v: &DaNhan, kn: &mut PgConnection, dung: &mut watch::Receiver<bool>) -> Kq<()> {
    eprintln!("lam-viec: nhận việc {} loại {} (lần {})", v.id, v.loai, v.lan_nhan);
    if !*dung.borrow() {
        let than = match v.loai.as_str() {
            "xoa_anh" => Some(lam_xoa_anh(kn, v, dung).await?),
            "sheet_bcn" => Some(lam_sheet_bcn(kn, v, dung).await?),
            "buoc_2" => Some(super::buoc_2::lam(kn, v, dung).await?),
            _ => None,
        };
        match than {
            Some(KqThan::Xong) => eprintln!("lam-viec: việc {}: xong", v.id),
            Some(KqThan::Loi) => eprintln!("lam-viec: việc {}: loi", v.id),
            Some(KqThan::MatViec) => {
                eprintln!("lam-viec: việc {}: máy này không còn giữ việc đó — bỏ kết quả", v.id)
            }
            Some(KqThan::Dung) => {}
            Some(KqThan::GiaoPython(vi)) => {
                eprintln!("lam-viec: việc {} loại {} để bản Python làm ({vi})", v.id, v.loai);
                if !*dung.borrow() {
                    lam_python(v, dung).await?;
                }
            }
            None => lam_python(v, dung).await?,
        }
    }
    if *dung.borrow() {
        match tra_lai(kn, v).await {
            Ok(true) => eprintln!("lam-viec: việc {}: dừng giữa chừng — đã trả về hàng đợi", v.id),
            Ok(false) => {}
            Err(e) => eprintln!("lam-viec: việc {}: không trả được về hàng đợi: {}", v.id, super::loai_loi(&e)),
        }
    }
    Ok(())
}

/// Giao một việc đã nhận cho bản Python của đúng việc đó (BANIN_VIEC_PYTHON, mặc định `python3`), chờ xong. Bản Python tự kiểm máy
/// còn giữ việc, tự báo xong / lỗi; nó chết giữa chừng thì việc hết hạn thuê rồi được nhận lại như khi bản Python tự chạy vòng. Tín
/// hiệu dừng tới trong lúc làm: chờ nó thoát (tối đa CHO_CON_GIAY giây rồi giết) — kể cả khi nó chết vì tín hiệu trước lúc cờ dừng bật
/// (chờ cờ tối đa CHO_CO_DUNG_GIAY giây); trả việc về hàng ở cuối [`lam`].
async fn lam_python(v: &DaNhan, dung: &mut watch::Receiver<bool>) -> Kq<()> {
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
        // lúc để cuối lam() còn trả việc, không để việc treo tới hết thuê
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
    Ok(())
}

// ------------------------------------------------------------------------------------------------------------ thân việc bản Rust
/// Gốc kho tệp của thân việc (TRUNG_TAM_KHO_TEP như CauHinh của bản Python — lam_vong đã nhường khi thiếu; đường dẫn tương đối vẫn
/// dùng được như KhoTep).
pub(super) fn goc_kho() -> Option<PathBuf> {
    crate::cau_hinh::lay("TRUNG_TAM_KHO_TEP").map(PathBuf::from)
}

/// Giao dịch cuối báo lỗi xin thử lại (viec.bao_loi thu_lai=True) trong một giao dịch riêng như bản Python. Lỗi CSDL ở đây bản Python
/// không bắt (việc treo tới hết thuê, làn việc chết rồi mở lại) → Thoat::Hong.
async fn bao_loi(kn: &mut PgConnection, v: &DaNhan, cau: &str) -> Kq<KqThan> {
    let mut gd = kn
        .begin()
        .await
        .map_err(|e| Thoat::Hong(format!("việc {}: báo lỗi hỏng: {}", v.id, super::loai_loi(&e))))?;
    let con_giu = viec_chung::bao_loi_thu_lai(&mut Nen(&mut gd), v.id, v.lan_nhan, cau)
        .await
        .map_err(|e| Thoat::Hong(format!("việc {}: báo lỗi hỏng: {}", v.id, super::loai_loi(&e))))?;
    gd.commit()
        .await
        .map_err(|e| Thoat::Hong(format!("việc {}: báo lỗi hỏng: {}", v.id, super::loai_loi(&e))))?;
    Ok(if con_giu { KqThan::Loi } else { KqThan::MatViec })
}

/// Giao dịch cuối báo xong rồi xóa việc (p.delete(viec.xong(...))) trong một giao dịch riêng như bản Python.
async fn xong_va_xoa(kn: &mut PgConnection, v: &DaNhan) -> Kq<KqThan> {
    let mut gd = kn
        .begin()
        .await
        .map_err(|e| Thoat::Hong(format!("việc {}: báo xong hỏng: {}", v.id, super::loai_loi(&e))))?;
    let con_giu = viec_chung::xong_va_xoa(&mut Nen(&mut gd), v.id, v.lan_nhan)
        .await
        .map_err(|e| Thoat::Hong(format!("việc {}: báo xong hỏng: {}", v.id, super::loai_loi(&e))))?;
    gd.commit()
        .await
        .map_err(|e| Thoat::Hong(format!("việc {}: báo xong hỏng: {}", v.id, super::loai_loi(&e))))?;
    Ok(if con_giu { KqThan::Xong } else { KqThan::MatViec })
}

/// tiep_nhan.lam_xoa_anh đọc tham_so: `[s for s in ((v.tham_so or {}).get('sha256') or []) if isinstance(s, str)]` — dạng bản Python
/// ném lỗi không lường (tham_so / sha256 là số, đúng, danh sách có phần tử, dict không rỗng ở chỗ không lấy .get được…) → None
/// (hong = -1 của bản Python); chuỗi thì từng ký tự, dict thì từng khóa, như vòng for của bản Python.
fn cac_sha_xoa(tham_so: &Value) -> Option<Vec<String>> {
    fn rong(x: &Value) -> bool {
        match x {
            Value::Null | Value::Bool(false) => true,
            Value::Number(n) => n.as_f64() == Some(0.0),
            Value::String(s) => s.is_empty(),
            Value::Array(d) => d.is_empty(),
            Value::Object(d) => d.is_empty(),
            Value::Bool(true) => false,
        }
    }
    let ds = match tham_so {
        Value::Object(d) => match d.get("sha256") {
            None => return Some(Vec::new()),
            Some(x) => x,
        },
        x if rong(x) => return Some(Vec::new()),
        _ => return None,
    };
    if rong(ds) {
        return Some(Vec::new());
    }
    match ds {
        Value::Array(d) => Some(d.iter().filter_map(|x| x.as_str().map(str::to_string)).collect()),
        Value::String(s) => Some(s.chars().map(|c| c.to_string()).collect()),
        Value::Object(d) => Some(d.keys().cloned().collect()),
        _ => None,
    }
}

/// tiep_nhan.xoa_tep_anh + xoa_lam_ro: xóa tệp kho `sha` cùng các bản làm rõ `.lam_ro_gt/<2 ký tự>/<sha>_*.jpg`; tệp không còn thì
/// thôi (unlink missing_ok), sha256 không phải 64 hex thường (KhoTep.duong ValueError) hay xóa hỏng (OSError) → Err.
fn xoa_tep_anh(goc: &Path, sha: &str) -> Result<(), ()> {
    if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return Err(());
    }
    let xoa = |p: &Path| match std::fs::remove_file(p) {
        Ok(()) => Ok(()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
        Err(_) => Err(()),
    };
    xoa(&goc.join(&sha[..2]).join(&sha[2..4]).join(sha))?;
    // Path.glob của bản Python nuốt lỗi đọc thư mục (chưa có thư mục làm rõ là thường)
    if let Ok(cac) = std::fs::read_dir(goc.join(".lam_ro_gt").join(&sha[..2])) {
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

/// tiep_nhan.xoa_tep_neu_bo: một giao dịch riêng giữ khóa `tep:<sha256>` (tiep_nhan.khoa_tep) từ lúc xét dòng `tep` tới lúc xóa
/// xong tệp — ảnh cùng nội dung đang gửi lại thì chờ, thấy dòng `tep` thì giữ tệp. → Ok(true) đã xóa / giữ, Ok(false) tệp xóa hỏng
/// (giao dịch bỏ như bản Python), Err lỗi CSDL không lường.
async fn xoa_tep_neu_bo(kn: &mut PgConnection, goc: &Path, sha: &str) -> Result<bool, sqlx::Error> {
    let mut gd = kn.begin().await?;
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(super::khoa_chung::so(&["tep", sha]))
        .execute(&mut *gd)
        .await?;
    let con: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM tep WHERE sha256 = $1)")
        .bind(sha)
        .fetch_one(&mut *gd)
        .await?;
    if !con {
        let (goc, sha) = (goc.to_path_buf(), sha.to_string());
        match tokio::task::spawn_blocking(move || xoa_tep_anh(&goc, &sha)).await {
            Ok(Ok(())) => {}
            Ok(Err(())) => {
                let _ = gd.rollback().await;
                return Ok(false);
            }
            // luồng xóa chết bất ngờ: như lỗi không lường của bản Python (hong = -1 ở nơi gọi)
            Err(_) => return Err(sqlx::Error::Io(std::io::Error::other("luồng xóa ảnh chết"))),
        }
    }
    gd.commit().await?;
    Ok(true)
}

/// tiep_nhan.lam_xoa_anh: xóa từng tệp của tham_so.sha256 (trừ tệp đã có lại dòng `tep`), một tệp hỏng không chặn tệp sau; còn tệp
/// hỏng / lỗi không lường → báo lỗi xin thử lại đúng câu bản Python; xong → xóa việc khỏi bảng.
async fn lam_xoa_anh(kn: &mut PgConnection, v: &DaNhan, dung: &watch::Receiver<bool>) -> Kq<KqThan> {
    let Some(goc) = goc_kho() else {
        return Ok(KqThan::GiaoPython("thiếu TRUNG_TAM_KHO_TEP".into()));
    };
    // hong: số tệp xóa hỏng; -1 = lỗi không lường (CSDL…), như bản Python
    let mut hong: i64 = 0;
    let doc: Result<Option<Value>, sqlx::Error> = sqlx::query_scalar("SELECT tham_so FROM viec WHERE id = $1")
        .bind(v.id)
        .fetch_optional(&mut *kn)
        .await;
    let cac = match doc {
        Ok(None) => Vec::new(), // việc không còn: giao dịch cuối báo mất việc như viec.xong của bản Python
        Ok(Some(ts)) => match cac_sha_xoa(&ts) {
            Some(cac) => cac,
            None => {
                hong = -1;
                Vec::new()
            }
        },
        Err(_) => {
            hong = -1;
            Vec::new()
        }
    };
    if hong == 0 {
        for sha in &cac {
            if *dung.borrow() {
                return Ok(KqThan::Dung);
            }
            match xoa_tep_neu_bo(kn, &goc, sha).await {
                Ok(true) => {}
                Ok(false) => {
                    eprintln!(
                        "lam-viec: không xóa được ảnh đã dọn {}…, việc {}",
                        sha.chars().take(12).collect::<String>(),
                        v.id
                    );
                    hong += 1;
                }
                Err(_) => {
                    hong = -1;
                    break;
                }
            }
        }
    }
    if *dung.borrow() {
        return Ok(KqThan::Dung);
    }
    if hong != 0 {
        let cau = if hong < 0 {
            "Máy chủ gặp lỗi khi xóa ảnh đã dọn khỏi đĩa — báo quản trị viên.".to_string()
        } else {
            format!("Máy chủ không xóa được {hong} tệp ảnh đã dọn khỏi đĩa — báo quản trị viên (docs/loi-thuong-gap.md).")
        };
        return bao_loi(kn, v, &cau).await;
    }
    xong_va_xoa(kn, v).await
}

/// tien_do_bao_cao_ngay._sha_bcn: sha256 file Báo cáo ngày hiện có của địa bàn, chưa có file → None.
async fn sha_bcn(kn: &mut PgConnection, dia_ban_id: i64) -> Result<Option<String>, sqlx::Error> {
    sqlx::query_scalar("SELECT t.sha256 FROM tep_dia_ban f JOIN tep t ON t.id = f.tep_id WHERE f.dia_ban_id = $1 AND f.duong = $2 LIMIT 1")
        .bind(dia_ban_id)
        .bind(DUONG)
        .fetch_optional(&mut *kn)
        .await
}

/// tien_do_bao_cao_ngay.hen_dong_bo trong giao dịch cuối: xếp lượt sheet_bcn mới (khoa_trung sheet_bcn:<id>); đã có việc mở
/// (viec.tao ném DA_CO) → thôi. Lỗi khác → Err (giao dịch cuối bỏ cả như bản Python).
async fn hen_sheet_bcn(kn: &mut PgConnection, dia_ban_id: i64) -> Result<(), sqlx::Error> {
    sqlx::query("SAVEPOINT hen_sheet_bcn").execute(&mut *kn).await?;
    let them: Result<i64, sqlx::Error> = sqlx::query_scalar(
        "INSERT INTO viec (dia_ban_id, loai, tham_so, khoa_trung) VALUES ($1, 'sheet_bcn', '{}'::jsonb, $2) RETURNING id",
    )
    .bind(dia_ban_id)
    .bind(format!("sheet_bcn:{dia_ban_id}"))
    .fetch_one(&mut *kn)
    .await;
    match them {
        Ok(id) => {
            sqlx::query("RELEASE SAVEPOINT hen_sheet_bcn").execute(&mut *kn).await?;
            phat_loai(kn, id, "them").await
        }
        Err(e) => {
            sqlx::query("ROLLBACK TO SAVEPOINT hen_sheet_bcn").execute(&mut *kn).await?;
            sqlx::query("RELEASE SAVEPOINT hen_sheet_bcn").execute(&mut *kn).await?;
            let da_co: bool = sqlx::query_scalar(
                "SELECT EXISTS (SELECT 1 FROM viec WHERE dia_ban_id = $1 AND khoa_trung = $2 AND trang_thai IN ('cho', 'dang_lam'))",
            )
            .bind(dia_ban_id)
            .bind(format!("sheet_bcn:{dia_ban_id}"))
            .fetch_one(&mut *kn)
            .await?;
            if da_co { Ok(()) } else { Err(e) }
        }
    }
}

/// tien_do_bao_cao_ngay.lam_dong_bo: đưa file Báo cáo ngày lên Google Sheet (dong_bo_nen — lỗi Drive chỉ ghi một dòng, lượt sau hay
/// nút Mở trên Google Sheets đưa lại), rồi xóa việc khỏi bảng; file đổi trong lúc đưa → xếp lượt mới. Chưa nối Drive
/// (TRUNG_TAM_KHO_DRIVE_TOKEN) thì không đưa, không xếp lượt mới, việc vẫn xong như bản Python.
async fn lam_sheet_bcn(kn: &mut PgConnection, v: &DaNhan, dung: &watch::Receiver<bool>) -> Kq<KqThan> {
    let Some(goc) = goc_kho() else {
        return Ok(KqThan::GiaoPython("thiếu TRUNG_TAM_KHO_TEP".into()));
    };
    // đọc địa bàn của việc + sha256 lúc bắt đầu (lỗi không lường ở bước chuẩn bị → báo lỗi xin thử lại như bản Python)
    let doc: Result<Option<(i64, Option<String>)>, sqlx::Error> = sqlx::query_as(
        "SELECT v.dia_ban_id, (SELECT t.sha256 FROM tep_dia_ban f JOIN tep t ON t.id = f.tep_id
          WHERE f.dia_ban_id = v.dia_ban_id AND f.duong = $2 LIMIT 1)
           FROM viec v WHERE v.id = $1",
    )
    .bind(v.id)
    .bind(DUONG)
    .fetch_optional(&mut *kn)
    .await;
    let (dia_ban_id, sha_dau) = match doc {
        Ok(Some(x)) => (Some(x.0), x.1),
        Ok(None) => (None, None), // việc không còn: giao dịch cuối báo mất việc như viec.xong của bản Python
        Err(_) => {
            return bao_loi(kn, v, "Máy chủ gặp lỗi khi đưa Báo cáo ngày lên Google Sheet — báo quản trị viên.").await;
        }
    };
    let token = crate::cau_hinh::lay("TRUNG_TAM_KHO_DRIVE_TOKEN").map(PathBuf::from);
    let co_drive = token.is_some();
    if let (Some(id), Some(tep_token)) = (dia_ban_id, &token) {
        if *dung.borrow() {
            return Ok(KqThan::Dung);
        }
        // dựng Drive / token hỏng: bản Python nuốt lỗi trong dong_bo_nen rồi vẫn xong việc — giao cả việc cho nó làm đúng vậy
        let Some(dr) = lich_nen::drive(tep_token) else {
            return Ok(KqThan::GiaoPython("không dựng được Drive / token".into()));
        };
        let Some(url) = crate::cau_hinh::lay("TRUNG_TAM_DB_URL") else {
            return Ok(KqThan::GiaoPython("thiếu TRUNG_TAM_DB_URL".into()));
        };
        // dong_bo_nen đọc lại file + tên xã lúc đưa; lỗi ở đây chỉ ghi log như bản Python, việc vẫn xong
        let doc_lai = async {
            let sha = sha_bcn(kn, id).await?;
            let ten_xa: Option<String> = sqlx::query_scalar("SELECT ten_xa FROM dia_ban WHERE id = $1")
                .bind(id)
                .fetch_optional(&mut *kn)
                .await?;
            Ok::<_, sqlx::Error>((sha, ten_xa.unwrap_or_default()))
        }
        .await;
        match doc_lai {
            Ok((Some(sha), ten_xa)) => {
                match mo::bao_cao_ngay(&url, kn, &dr, &Kho::moi(&goc), id, &ten_xa, DUONG, sha).await {
                    Ok(_) => {}
                    // dạng phần Sheet nhường (file đã rời bộ đệm — bản Python tải lại từ Drive, sha256 lạ…), chưa ghi gì lên
                    // Drive: giao cả việc cho bản Python
                    Err(LoiSheet::Nhuong(vi)) => return Ok(KqThan::GiaoPython(vi)),
                    // chỉ lớp lỗi (phần sau có thể mang thân trả lời của Drive), như lich_nen
                    Err(LoiSheet::Loi(s)) => eprintln!(
                        "lam-viec: không đưa được file Báo cáo ngày của địa bàn {id} lên Google Sheet ({})",
                        s.split(':').next().unwrap_or_default()
                    ),
                }
            }
            Ok((None, _)) => {} // chưa có file báo cáo: dong_bo_nen không đưa gì
            Err(e) => eprintln!(
                "lam-viec: không đưa được file Báo cáo ngày của địa bàn {id} lên Google Sheet ({})",
                super::loai_loi(&e)
            ),
        }
    }
    if *dung.borrow() {
        return Ok(KqThan::Dung);
    }
    // giao dịch cuối: khóa file của địa bàn (_khoa) TRƯỚC khi xóa việc và đọc lại sha256 — yêu cầu đang ghi file (giữ _khoa, đã
    // thấy việc này còn mở nên không xếp) commit xong thì mới đọc, không bỏ sót bản của nó
    let hong = |e: sqlx::Error| Thoat::Hong(format!("việc {}: giao dịch cuối hỏng: {}", v.id, super::loai_loi(&e)));
    let mut gd = kn.begin().await.map_err(hong)?;
    if let Some(id) = dia_ban_id {
        // tien_do_bao_cao_ngay._khoa: KHOA_BAO_CAO_NGAY kèm id địa bàn, hai số int4
        sqlx::query("SELECT pg_advisory_xact_lock($1, $2)")
            .bind(731_420_021_i32)
            .bind(id.rem_euclid(2_000_000_000) as i32)
            .execute(&mut *gd)
            .await
            .map_err(hong)?;
    }
    let con_giu = viec_chung::xong_va_xoa(&mut Nen(&mut gd), v.id, v.lan_nhan).await.map_err(hong)?;
    if !con_giu {
        let _ = gd.rollback().await;
        return Ok(KqThan::MatViec);
    }
    if let Some(id) = dia_ban_id
        && co_drive
        && sha_bcn(&mut gd, id).await.map_err(hong)? != sha_dau
    {
        hen_sheet_bcn(&mut gd, id).await.map_err(hong)?;
    }
    gd.commit().await.map_err(hong)?;
    Ok(KqThan::Xong)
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
    fn tham_so_xoa_anh_nhu_python() {
        let j = |s: &str| serde_json::from_str::<Value>(s).unwrap();
        let sha = "a".repeat(64);
        assert_eq!(
            cac_sha_xoa(&j(&format!(r#"{{"sha256": ["{sha}", 1, null, "b"]}}"#))),
            Some(vec![sha, "b".into()])
        );
        // tham_so / sha256 trống các dạng bản Python coi là rỗng ((x or {}).get('sha256') or [])
        for s in [
            "{}",
            "null",
            "false",
            "0",
            "\"\"",
            "[]",
            "{\"sha256\": null}",
            "{\"sha256\": []}",
            "{\"sha256\": {}}",
            "{\"sha256\": 0}",
            "{\"sha256\": \"\"}",
            "{\"khac\": 1}",
        ] {
            assert_eq!(cac_sha_xoa(&j(s)), Some(Vec::new()), "{s}");
        }
        // chuỗi: từng ký tự; dict: từng khóa (vòng for của bản Python)
        assert_eq!(cac_sha_xoa(&j("{\"sha256\": \"ab\"}")), Some(vec!["a".into(), "b".into()]));
        assert_eq!(cac_sha_xoa(&j("{\"sha256\": {\"x\": 1}}")), Some(vec!["x".into()]));
        // dạng bản Python ném lỗi không lường → hong = -1
        for s in ["[1]", "\"x\"", "5", "true", "{\"sha256\": 5}", "{\"sha256\": true}"] {
            assert_eq!(cac_sha_xoa(&j(s)), None, "{s}");
        }
    }

    #[test]
    fn xoa_tep_anh_cung_ban_lam_ro() {
        let goc = std::env::temp_dir().join(format!("banin-xoa-anh-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&goc);
        let sha = "ab".repeat(32);
        let tep = goc.join("ab").join("ab").join(&sha);
        let lam_ro = goc.join(".lam_ro_gt").join("ab");
        std::fs::create_dir_all(tep.parent().unwrap()).unwrap();
        std::fs::create_dir_all(&lam_ro).unwrap();
        std::fs::write(&tep, b"anh").unwrap();
        std::fs::write(lam_ro.join(format!("{sha}_nguyen.jpg")), b"ro").unwrap();
        std::fs::write(lam_ro.join(format!("{sha}_khac.png")), b"giu").unwrap();
        std::fs::write(lam_ro.join(format!("{}_nguyen.jpg", "cd".repeat(32))), b"giu").unwrap();
        assert_eq!(xoa_tep_anh(&goc, &sha), Ok(()));
        assert!(!tep.exists() && !lam_ro.join(format!("{sha}_nguyen.jpg")).exists());
        assert!(lam_ro.join(format!("{sha}_khac.png")).exists());
        // xóa lại (tệp không còn) vẫn xong; sha256 lạ → hỏng như ValueError của KhoTep.duong
        assert_eq!(xoa_tep_anh(&goc, &sha), Ok(()));
        for la in ["", "ab", &"A".repeat(64), &"g".repeat(64), &"a".repeat(63)] {
            assert_eq!(xoa_tep_anh(&goc, la), Err(()), "{la}");
        }
        // tệp là thư mục: unlink hỏng (OSError) → Err, bản làm rõ chưa đụng
        std::fs::create_dir_all(&tep).unwrap();
        std::fs::write(lam_ro.join(format!("{sha}_nguyen.jpg")), b"ro").unwrap();
        assert_eq!(xoa_tep_anh(&goc, &sha), Err(()));
        assert!(lam_ro.join(format!("{sha}_nguyen.jpg")).exists());
        let _ = std::fs::remove_dir_all(&goc);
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
