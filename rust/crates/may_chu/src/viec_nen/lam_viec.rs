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
//! Thân việc: cả tám loại đã có bản Rust trong [`lam`] — `buoc_1` (= `buoc_1.lam`, ở [`super::buoc_1`]: gói vùng tạm
//! như máy thợ, chạy Bước 1 đúng lệnh bản Python chạy, nhật ký gửi dần kiêm gia hạn, áp file kết quả + bảng phân loại
//! + xếp Bước 2), `buoc_2` (= `buoc_2.lam`, ở [`super::buoc_2`]: dựng vùng tạm, chạy
//! Bước 2 đúng lệnh bản Python chạy, áp thửa mới + ô COT_DIEN vào sổ),
//! `bao_cao` (= `bo_chay.lam_bao_cao`, ở [`super::bao_cao`]: dựng vùng tạm Bước 5, chạy Bước 5 đúng lệnh bản Python chạy, cất báo cáo, áp sổ theo dõi; xuất kèm hồ sơ GCN/GT và đánh dấu bàn giao khi xuất xong giao bản Python),
//! `cap_nhat_so` (= `so_nen.lam` đường thẳng CSDL: đọc bảng rà soát / JSON hồ sơ /
//! danh sách đã làm / sổ từ CSDL, tính bằng `buoc_5::so::cap_nhat_so_thang` + `buoc_2::danh_dau::SoDong`, áp ô đổi vào CSDL giữ ô
//! người khác vừa sửa, nhật ký + sự kiện theo_doi, việc xong kèm ket_qua không xóa, cờ `lai` xếp lượt mới; đường cũ qua file
//! `TRUNG_TAM_SO_NEN_CU=1` và dạng chưa chắc giao cả việc cho bản Python), `xoa_anh` (= `tiep_nhan.lam_xoa_anh`: xóa từng tệp dưới khóa giao dịch
//! `tep:<sha256>`, trừ tệp đã có lại dòng `tep`, một tệp hỏng không chặn tệp sau, còn tệp hỏng thì báo lỗi xin thử lại đúng câu bản
//! Python, xong thì xóa việc khỏi bảng) và `sheet_bcn` (= `tien_do_bao_cao_ngay.lam_dong_bo`: đưa file Báo cáo ngày lên Google Sheet
//! bằng phần Sheet sẵn có `kho_drive::sheet::mo::bao_cao_ngay` như lượt lịch 23:00, lỗi Drive chỉ ghi một dòng, giao dịch cuối lấy
//! khóa file địa bàn trước khi xóa việc rồi đọc lại sha256 — file đổi trong lúc đưa thì xếp lượt mới; chưa nối Drive thì xong không
//! đưa; dạng phần Sheet nhường — file đã rời bộ đệm, token Drive đọc hỏng — thì giao cả việc cho bản Python như dưới), `do_gt`
//! (= `tiep_nhan.lam_do_gt` + `xu_ly_gt_nen`: dò góc thẻ + chiều thẻ bằng crate `anh`, làm rõ sẵn vào cache `.lam_ro_gt`, ghi
//! góc / xoay + nhật ký `tu_do_gt` + sự kiện `tn_ho_so`, xong thì xóa việc; chiều thẻ không chắc / không giải được ảnh / ảnh đã
//! rời bộ đệm kho tệp thì giao cả việc cho bản Python trước khi ghi gì) và `doc_bia` (= `tiep_nhan.lam_doc_bia`, ở
//! [`super::doc_bia`]: đọc mã bìa bằng `banin-ocr --bia` tiến trình con như tuyến doc-vung của cửa, ghi gợi ý mã như
//! `ghi_goi_y`, xóa việc, bìa đổi trong lúc đọc thì xếp lượt mới; chưa đặt `BANIN_CUA_OCR*`, bìa có góc nắn, tệp không trên
//! đĩa, so bìa song song đang bật hay ảnh bản Rust chưa chắc đọc như bản Python thì giao cả việc cho bản Python như dưới).
//! Không còn loại việc nền nào thiếu bản Rust; chỉ dạng thân bản Rust nhường (chưa chắc parity) mới giao lại cho bản Python của đúng việc đó
//! (`python -m trung_tam.lam_viec --viec <id> --lan <lần nhận>` — cùng hàm `lam_da_nhan`, CSDL + kho tệp như khi bản Python tự nhận).
//! Loại nào có bản Rust sau này thì thêm vào [`lam`]; còn dạng chưa chắc thì vẫn giao Python. Tín hiệu dừng tới giữa thân việc bản
//! Rust: xét cờ dừng giữa các tệp / trước và sau lượt đưa Sheet / trước giao dịch cuối, rồi trả việc về hàng như đường Python.

use std::borrow::Cow;
use std::collections::HashSet;
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::Arc;
use std::time::{Duration, Instant};

use buoc_2::danh_dau::{GtThua, SoDong, ThamSo as ThamSoSo};
use buoc_2::o::O;
use buoc_2::tu::Tu as TuB2;
use buoc_5::ghep::DiaBan as DiaBan5;
use buoc_5::nhat_ky::NhatKy as NhatKy5;
use buoc_5::so::{DanhDauVao, KqSo as KqSo5, LoiSo};
use cau_hinh::da_lam::{DaLam, Dong as DongDaLam};
use cau_hinh::json::{self as cj, J as CJ};
use cau_hinh::khai_bao as kb;
use cau_hinh::tep::TuDien;
use kho_drive::kho::Kho;
use kho_drive::sheet::{LoiSheet, mo};
use loi::gia::{Tu as TuV, V};
use serde_json::Value;
use sqlx::{Connection, PgConnection};
use tokio::sync::watch;

use super::{DongLenh, Kq, NHUONG, Thoat, Tuy, doc_dong_lenh, lich_nen};
use crate::tuyen::ban_do::json::{self as json_v, J as JV};
use crate::tuyen::bao_cao_ngay::DUONG;
use crate::tuyen::ra_soat_dong as rsd;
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
    sqlx::query("SELECT set_config('TimeZone', coalesce((SELECT split_part(x, '=', 2) FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase, unnest(s.setconfig) x WHERE d.datname = current_database() AND s.setrole = 0 AND x ILIKE 'timezone=%' LIMIT 1), current_setting('log_timezone')), false)")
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
    async fn phat_them(&mut self, id: i64) -> Result<(), sqlx::Error> {
        phat_loai(&mut *self.0, id, "them").await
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

pub(super) async fn phat(kn: &mut PgConnection, id: i64) -> Result<(), sqlx::Error> {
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

/// Làm một việc đã nhận: cả tám loại (`bao_cao` / `buoc_1` / `buoc_2` / `cap_nhat_so` / `xoa_anh` / `sheet_bcn` / `do_gt` / `doc_bia`) làm bằng thân bản Rust, dạng thân bản Rust nhường giao bản Python
/// của đúng việc đó. Tín hiệu dừng tới (trước hay trong lúc làm): thân bản Rust xét cờ giữa các bước, đường Python chờ tiến trình con
/// thoát; rồi trả việc về hàng nếu còn giữ.
async fn lam(v: &DaNhan, kn: &mut PgConnection, dung: &mut watch::Receiver<bool>) -> Kq<()> {
    eprintln!("lam-viec: nhận việc {} loại {} (lần {})", v.id, v.loai, v.lan_nhan);
    if !*dung.borrow() {
        let than = match v.loai.as_str() {
            "cap_nhat_so" => Some(lam_cap_nhat_so(kn, v, dung).await?),
            "xoa_anh" => Some(lam_xoa_anh(kn, v, dung).await?),
            "sheet_bcn" => Some(lam_sheet_bcn(kn, v, dung).await?),
            "buoc_2" => Some(super::buoc_2::lam(kn, v, dung).await?),
            "bao_cao" => Some(super::bao_cao::lam(kn, v, dung).await?),
            "buoc_1" => Some(super::buoc_1::lam(kn, v, dung).await?),
            "do_gt" => Some(lam_do_gt(kn, v, dung).await?),
            "doc_bia" => Some(super::doc_bia::lam(kn, v, dung).await?),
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
pub(super) async fn bao_loi(kn: &mut PgConnection, v: &DaNhan, cau: &str) -> Kq<KqThan> {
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

/// tiep_nhan.lam_do_gt: câu báo lỗi khi dò hỏng bất ngờ (viec.bao_loi thu_lai=True).
const CAU_LOI_GT: &str = "Máy chủ gặp lỗi khi dò thẻ trên trang GT — báo quản trị viên.";
/// tiep_nhan.LECH_THE / LECH_THE_GOC / THU_MUC_LAM_RO.
const LECH_THE: f64 = 0.08;
const LECH_THE_GOC: f64 = 0.25;
const THU_MUC_LAM_RO: &str = ".lam_ro_gt";

fn lech_ty_le_the(w: usize, h: usize) -> f64 {
    let (w, h) = (w as f64, h as f64);
    (w.max(h) / w.min(h) / (85.6 / 54.0) - 1.0).abs()
}

/// `tiep_nhan._the_bgr`: ảnh trang RGB (nắn theo `goc` nếu có; thẻ bị kéo giãn thì co về tỉ lệ thẻ bằng LANCZOS, giữ cạnh
/// dài, làm tròn kiểu Python `round`) → ảnh BGR khi ra tỉ lệ tấm thẻ, không thì None. Như bản máy thợ (`tho::anh::the_bgr`).
fn the_bgr_gt(rgb: &anh::M8, goc: Option<&anh::Tu>) -> Option<anh::M8> {
    let im = match goc {
        None => rgb.clone(),
        Some(g) => {
            let n = anh::nan(rgb, g)?;
            let (w, h) = (n.w, n.h);
            if w > 0 && h > 0 && lech_ty_le_the(w, h) >= LECH_THE && lech_ty_le_the(w, h) < LECH_THE_GOC {
                let (rw, rh) = if w >= h {
                    (w, (w as f64 * 54.0 / 85.6).round_ties_even() as usize)
                } else {
                    ((h as f64 * 54.0 / 85.6).round_ties_even() as usize, h)
                };
                anh::pil::resize(&n, rw, rh, anh::pil::Loc::Lanczos)
            } else {
                n
            }
        }
    };
    (im.w > 0 && im.h > 0 && lech_ty_le_the(im.w, im.h) < LECH_THE).then(|| anh::pil::dao_kenh(im))
}

/// Thẻ nằm ngang lộn ngược theo tâm mã QR (0–1): góc dưới trái → lộn ngược, góc trên phải → đúng chiều; mã ở vùng giữa
/// hay hai góc còn lại → None. Như bản máy thợ — khác bản Python có chủ ý (nó coi mọi chỗ ngoài góc dưới trái là đúng
/// chiều), nên chỗ này không quyết được thì giao cả việc cho bản Python thay vì đoán.
fn lon_nguoc_theo_qr(q: [f64; 2]) -> Option<bool> {
    if q[0] < 0.45 && q[1] > 0.55 {
        Some(true)
    } else if q[0] > 0.55 && q[1] < 0.45 {
        Some(false)
    } else {
        None
    }
}

/// `cccd.xoay_the` trên thẻ BGR đã cắt: `anh::xoay_the`; nó không chắc (không có ba dòng MRZ rõ một phía, mã QR không
/// giải được — bản Python khi đó dựa vị trí mã của zxing-cpp) thì xét lộn ngược theo vị trí mã QR dò được mà không cần
/// giải (`anh::qr::vi_tri`, như bản máy thợ); vẫn không thấy mã / mã ở vùng giữa → None (giao bản Python).
fn xoay_the_gt(the: &anh::M8) -> Option<u32> {
    if let Some(x) = anh::xoay_the(the) {
        return Some(x);
    }
    // anh::the::THE_DAI (cạnh dài thẻ khi xét chiều — cccd.THE_PX)
    let k = 1012.0 / the.w.max(the.h) as f64;
    let nho;
    let mut the = the;
    if k < 0.75 {
        let co = |v: usize| anh::anh::tron(v as f64 * k) as usize;
        nho = anh::anh::resize_area(the, co(the.w), co(the.h), Some(k));
        the = &nho;
    }
    let doc = the.h > the.w;
    let ngang;
    let the = if doc {
        ngang = the.xoay_90_nguoc();
        &ngang
    } else {
        the
    };
    let nguoc = lon_nguoc_theo_qr(anh::qr::vi_tri(&anh::anh::xam(the))?)?;
    Some(match (doc, nguoc) {
        (true, true) => 90,
        (true, false) => 270,
        (false, true) => 180,
        (false, false) => 0,
    })
}

struct KqDoGt {
    goc: Option<anh::Tu>,
    xoay: u32,
    /// JPEG bản làm rõ chưa ghi đĩa (chỉ khi ra hình thẻ) — ghi sau khi đã chắc không giao Python.
    lam_ro: Option<Vec<u8>>,
}

enum DoGt {
    Xong(KqDoGt),
    /// Dạng chưa chắc trùng bản Python, chưa ghi gì: giao cả việc cho bản Python.
    Giao(&'static str),
}

/// `_goc_tu_do(jpeg, 'GT')` + `_nhan_gt` tính trong bộ nhớ (chưa ghi đĩa / CSDL): góc tự dò, số độ xoay đúng chiều, JPEG
/// bản làm rõ. Giải nén không xoay EXIF như cv2 / PIL của bản Python (ảnh trong kho đã chuẩn hóa, EXIF đã bỏ); bộ giải
/// nén thuần Rust khác libjpeg-turbo vài phần trăm điểm ảnh (docs/ke-hoach-rust.md GĐ5 — 860 ảnh thật cùng kết luận ở
/// rust/thu-nghiem/anh, việc so `anh_so` mục gt chạy song song từ 01/12/2026). Không giải được ảnh / ảnh dải hẹp bản
/// Python ném lỗi / chiều thẻ không chắc / ghi JPEG hỏng → giao bản Python làm đúng đường cũ.
fn do_the_gt(jpeg: &[u8]) -> DoGt {
    use image::{DynamicImage, ImageDecoder, ImageEncoder, ImageReader};
    let doc = match ImageReader::new(std::io::Cursor::new(jpeg))
        .with_guessed_format()
        .map_err(image::ImageError::from)
        .and_then(|r| r.into_decoder())
    {
        Ok(d) => d,
        Err(_) => return DoGt::Giao("không giải được ảnh trang GT"),
    };
    let (w, h) = doc.dimensions();
    if u64::from(w) * u64::from(h) > 60_000_000 {
        return DoGt::Giao("ảnh trang GT quá nhiều điểm ảnh");
    }
    let rgb = match DynamicImage::from_decoder(doc) {
        Ok(im) => {
            let im = im.into_rgb8();
            anh::M8 {
                w: im.width() as usize,
                h: im.height() as usize,
                c: 3,
                d: im.into_raw(),
            }
        }
        Err(_) => return DoGt::Giao("không giải được ảnh trang GT"),
    };
    let bgr = anh::pil::dao_kenh(rgb.clone());
    if anh::goc_tu_do_nhuong(&bgr, true) {
        return DoGt::Giao("ảnh trang GT dải hẹp");
    }
    let goc = anh::goc_tu_do(&bgr, true);
    let Some(the) = the_bgr_gt(&rgb, goc.as_ref()) else {
        return DoGt::Xong(KqDoGt {
            goc,
            xoay: 0,
            lam_ro: None,
        });
    };
    let Some(xoay) = xoay_the_gt(&the) else {
        return DoGt::Giao("chiều thẻ GT không chắc");
    };
    // _ghi_lam_ro: làm rõ rồi ghi JPEG chất lượng 92 (cv2 của bản Python; bộ ghi thuần Rust khác byte, cùng cỡ / nội dung)
    let ro = anh::pil::dao_kenh(anh::lam_ro_the(&the));
    let mut buf = Vec::new();
    let ghi = image::codecs::jpeg::JpegEncoder::new_with_quality(&mut buf, 92).write_image(
        &ro.d,
        u32::try_from(ro.w).unwrap_or(u32::MAX),
        u32::try_from(ro.h).unwrap_or(u32::MAX),
        image::ExtendedColorType::Rgb8,
    );
    if ghi.is_err() {
        return DoGt::Giao("ghi JPEG bản làm rõ hỏng");
    }
    DoGt::Xong(KqDoGt {
        goc,
        xoay,
        lam_ro: Some(buf),
    })
}

/// `tiep_nhan._duong_lam_ro`: bản làm rõ của ảnh `sha` nắn theo `goc` — khóa = 12 ký tự đầu sha256 của
/// `json.dumps(goc)` của Python (dấu cách sau `,` và `:`, số nguyên trị viết `1.0`), không góc → `nguyen`.
fn duong_lam_ro_gt(goc_kho: &Path, sha: &str, goc: Option<&anh::Tu>) -> PathBuf {
    let khoa = match goc {
        None => "nguyen".to_string(),
        Some(g) => {
            let so = |x: f64| if x == x.trunc() { format!("{x:.1}") } else { format!("{x}") };
            let chu = format!(
                "[{}]",
                g.iter()
                    .map(|p| format!("[{}, {}]", so(p[0]), so(p[1])))
                    .collect::<Vec<_>>()
                    .join(", ")
            );
            crate::ban_web::bam_hex(chu.as_bytes())[..12].to_string()
        }
    };
    goc_kho.join(THU_MUC_LAM_RO).join(&sha[..2]).join(format!("{sha}_{khoa}.jpg"))
}

/// Ghi bản làm rõ vào cache (tên tạm cùng thư mục rồi đổi tên, như `_ghi_lam_ro`); hỏng → Err (nơi gọi giao bản Python,
/// chưa ghi gì vào CSDL).
fn ghi_lam_ro_gt(goc_kho: &Path, sha: &str, goc: Option<&anh::Tu>, jpeg: &[u8]) -> Result<(), ()> {
    use std::io::Write;
    let dich = duong_lam_ro_gt(goc_kho, sha, goc);
    std::fs::create_dir_all(dich.parent().ok_or(())?).map_err(|_| ())?;
    let tam = dich.with_extension(format!("tam-{}", std::process::id()));
    let ghi = (|| {
        let mut mo = std::fs::OpenOptions::new();
        mo.write(true).create(true).truncate(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            mo.mode(0o600);
        }
        mo.open(&tam).and_then(|mut f| f.write_all(jpeg)).map_err(|_| ())?;
        std::fs::rename(&tam, &dich).map_err(|_| ())
    })();
    if ghi.is_err() {
        let _ = std::fs::remove_file(&tam);
    }
    ghi
}

/// Giao dịch cuối của `xu_ly_gt_nen`: khóa hồ sơ, xét lại điều kiện (hồ sơ chưa chuyển / hủy, trang còn thuộc hồ sơ, tệp
/// chưa bị thay, chưa chỉnh góc / xoay tay) → ghi góc / xoay + `_sua` + nhật ký `tu_do_gt` + sự kiện `tn_ho_so` `sua`,
/// nguồn lịch sử `tu_dong`. Sai điều kiện → rollback, Ok(false) (bỏ kết quả như bản Python).
async fn ghi_ket_qua_gt(kn: &mut PgConnection, ho_so_id: i64, trang_id: i64, tep_id: i64, kq: &KqDoGt) -> Result<bool, sqlx::Error> {
    let mut gd = kn.begin().await?;
    let luot = crate::tuyen_ghi::uuid4_hex().map_err(|_| sqlx::Error::Io(std::io::Error::other("không lấy được số ngẫu nhiên")))?;
    sqlx::query(
        "SELECT set_config('banin.nguoi_dung_id', '', true), set_config('banin.email', '', true),
                set_config('banin.thiet_bi_id', '', true), set_config('banin.nguon', 'tu_dong', true),
                set_config('banin.luot', $1, true), set_config('banin.bo_them', '', true)",
    )
    .bind(luot)
    .execute(&mut *gd)
    .await?;
    let h: Option<(i64, String, String)> =
        sqlx::query_as("SELECT dia_ban_id, trang_thai, to_char(ngay, 'YYYY-MM-DD') FROM tn_ho_so WHERE id = $1 FOR UPDATE")
            .bind(ho_so_id)
            .fetch_optional(&mut *gd)
            .await?;
    let t: Option<(i64, i64, bool, i32)> =
        sqlx::query_as("SELECT ho_so_id, tep_id, coalesce(goc <> 'null'::jsonb, false), xoay FROM tn_trang WHERE id = $1")
            .bind(trang_id)
            .fetch_optional(&mut *gd)
            .await?;
    let (Some((dia_ban_id, trang_thai, ngay)), Some((t_ho_so, t_tep, co_goc, t_xoay))) = (h, t) else {
        gd.rollback().await?;
        return Ok(false);
    };
    if trang_thai == "da_chuyen" || trang_thai == "huy" || t_ho_so != ho_so_id || t_tep != tep_id || co_goc || t_xoay != 0 {
        gd.rollback().await?;
        return Ok(false);
    }
    let goc_chu = kq.goc.as_ref().map(|g| {
        format!(
            "[{}]",
            g.iter().map(|p| format!("[{},{}]", p[0], p[1])).collect::<Vec<_>>().join(",")
        )
    });
    sqlx::query("UPDATE tn_trang SET goc = $2::jsonb, xoay = $3 WHERE id = $1")
        .bind(trang_id)
        .bind(goc_chu.as_deref().unwrap_or("null"))
        .bind(i32::try_from(kq.xoay).unwrap_or(0))
        .execute(&mut *gd)
        .await?;
    let phien_ban: i32 =
        sqlx::query_scalar("UPDATE tn_ho_so SET phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1 RETURNING phien_ban")
            .bind(ho_so_id)
            .fetch_one(&mut *gd)
            .await?;
    let mut sau = serde_json::Map::new();
    sau.insert("trang".into(), trang_id.into());
    if let Some(g) = &kq.goc {
        sau.insert(
            "goc_tu_do".into(),
            Value::Array(g.iter().map(|p| Value::Array(vec![p[0].into(), p[1].into()])).collect()),
        );
    }
    if kq.xoay != 0 {
        sau.insert("xoay_tu_do".into(), kq.xoay.into());
    }
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES (NULL, NULL, $1, 'tu_do_gt', 'tn_ho_so', $2, 'null'::jsonb, $3::jsonb)",
    )
    .bind(dia_ban_id)
    .bind(ho_so_id.to_string())
    .bind(Value::Object(sau).to_string())
    .execute(&mut *gd)
    .await?;
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(crate::tuyen_ghi::KHOA_SU_KIEN)
        .execute(&mut *gd)
        .await?;
    let du_lieu = serde_json::json!({"ngay": ngay, "trang_thai": trang_thai, "phien_ban": phien_ban});
    sqlx::query(
        "INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu)
         VALUES ($1, 'sua', 'tn_ho_so', $2, $3::jsonb)",
    )
    .bind(dia_ban_id)
    .bind(ho_so_id.to_string())
    .bind(du_lieu.to_string())
    .execute(&mut *gd)
    .await?;
    gd.commit().await?;
    Ok(true)
}

/// tiep_nhan.lam_do_gt + xu_ly_gt_nen: trang GT chưa chỉnh góc / xoay thì tự dò góc thẻ, làm rõ sẵn vào cache, ghi góc /
/// xoay đúng chiều rồi xóa việc khỏi bảng. Trang đã xóa / thay / chỉnh tay, hồ sơ đã chuyển, tệp không còn trong kho →
/// bỏ kết quả, việc vẫn xong. Dạng chưa chắc (chiều thẻ, giải nén, tệp đã rời bộ đệm phải tải Drive…) → giao cả việc
/// cho bản Python trước khi ghi gì. Hỏng bất ngờ (CSDL, sha lạ…) → báo lỗi xin thử lại đúng câu bản Python.
async fn lam_do_gt(kn: &mut PgConnection, v: &DaNhan, dung: &watch::Receiver<bool>) -> Kq<KqThan> {
    let Some(goc_kho) = goc_kho() else {
        return Ok(KqThan::GiaoPython("thiếu TRUNG_TAM_KHO_TEP".into()));
    };
    let doc: Result<Option<Value>, sqlx::Error> = sqlx::query_scalar("SELECT tham_so FROM viec WHERE id = $1")
        .bind(v.id)
        .fetch_optional(&mut *kn)
        .await;
    let ts = match doc {
        Ok(None) => Value::Null, // việc không còn: giao dịch cuối báo mất việc như viec.xong của bản Python
        Ok(Some(ts)) => ts,
        Err(_) => return bao_loi(kn, v, CAU_LOI_GT).await,
    };
    // (v.tham_so or {}).get(...): dict thì lấy khóa, dạng rỗng thì {}, dạng lạ còn lại bản Python ném lỗi không lường
    let ts = match &ts {
        Value::Object(d) => d.clone(),
        Value::Null | Value::Bool(false) => serde_json::Map::new(),
        Value::Number(n) if n.as_f64() == Some(0.0) => serde_json::Map::new(),
        Value::String(s) if s.is_empty() => serde_json::Map::new(),
        Value::Array(d) if d.is_empty() => serde_json::Map::new(),
        _ => return bao_loi(kn, v, CAU_LOI_GT).await,
    };
    // isinstance(x, int): bool của JSON là int của Python (True = 1); số nguyên quá i64 thì giao bản Python
    let id = |k: &str| match ts.get(k) {
        Some(Value::Bool(b)) => Some(Some(i64::from(*b))),
        Some(Value::Number(n)) => Some(n.as_i64()),
        _ => None,
    };
    let (ho_so_id, trang_id) = match (id("ho_so_id"), id("trang_id")) {
        (Some(Some(h)), Some(Some(t))) => (h, t),
        (Some(None), _) | (_, Some(None)) => {
            return Ok(KqThan::GiaoPython("ho_so_id / trang_id quá lớn".into()));
        }
        _ => return xong_va_xoa(kn, v).await,
    };
    let trang: Result<Option<(String, i64, bool, i32, Option<String>)>, sqlx::Error> = sqlx::query_as(
        "SELECT t.loai, t.tep_id, coalesce(t.goc <> 'null'::jsonb, false), t.xoay, p.sha256
           FROM tn_trang t LEFT JOIN tep p ON p.id = t.tep_id WHERE t.id = $1",
    )
    .bind(trang_id)
    .fetch_optional(&mut *kn)
    .await;
    let (tep_id, sha) = match trang {
        Ok(None) => return xong_va_xoa(kn, v).await,
        Ok(Some((loai, tep_id, co_goc, xoay, sha))) => {
            if loai != "GT" || co_goc || xoay != 0 {
                return xong_va_xoa(kn, v).await;
            }
            match sha {
                Some(sha) => (tep_id, sha),
                None => return bao_loi(kn, v, CAU_LOI_GT).await, // dòng tep mất: bản Python ném AttributeError
            }
        }
        Err(_) => return bao_loi(kn, v, CAU_LOI_GT).await,
    };
    if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return bao_loi(kn, v, CAU_LOI_GT).await; // KhoTep.duong ValueError
    }
    let duong = goc_kho.join(&sha[..2]).join(&sha[2..4]).join(&sha);
    let jpeg = match std::fs::read(&duong) {
        Ok(j) => j,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
            // đã dọn khỏi bộ đệm (còn dấu .drive): bản Python tải về từ Drive rồi dò — giao nó; không có ở đâu → bỏ như KhongCoTep
            let dau = goc_kho.join(".drive").join(&sha[..2]).join(&sha[2..4]).join(&sha);
            if dau.is_file() {
                return Ok(KqThan::GiaoPython("ảnh trang GT đã rời bộ đệm kho tệp".into()));
            }
            return xong_va_xoa(kn, v).await;
        }
        Err(_) => return xong_va_xoa(kn, v).await, // OSError lúc đọc: bản Python bỏ kết quả
    };
    if *dung.borrow() {
        return Ok(KqThan::Dung);
    }
    let kq = match tokio::task::spawn_blocking(move || do_the_gt(&jpeg)).await {
        Ok(DoGt::Xong(kq)) => kq,
        Ok(DoGt::Giao(vi)) => return Ok(KqThan::GiaoPython(vi.into())),
        Err(_) => return bao_loi(kn, v, CAU_LOI_GT).await,
    };
    if *dung.borrow() {
        return Ok(KqThan::Dung);
    }
    if let Some(lam_ro) = &kq.lam_ro {
        let (goc_kho2, sha2, goc2, lam_ro2) = (goc_kho.clone(), sha.clone(), kq.goc, lam_ro.clone());
        let ghi = tokio::task::spawn_blocking(move || ghi_lam_ro_gt(&goc_kho2, &sha2, goc2.as_ref(), &lam_ro2)).await;
        if !matches!(ghi, Ok(Ok(()))) {
            return Ok(KqThan::GiaoPython("ghi bản làm rõ trang GT hỏng".into()));
        }
    }
    if kq.goc.is_none() && kq.xoay == 0 {
        return xong_va_xoa(kn, v).await; // ảnh đã cắt sẵn đúng chiều / không ra thẻ: CSDL không đổi
    }
    match ghi_ket_qua_gt(kn, ho_so_id, trang_id, tep_id, &kq).await {
        Ok(_) => xong_va_xoa(kn, v).await,
        Err(e) => {
            eprintln!("lam-viec: việc {} do_gt: lỗi CSDL ({})", v.id, super::loai_loi(&e));
            bao_loi(kn, v, CAU_LOI_GT).await
        }
    }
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

// ------------------------------------------------------------------------------------------------------------ cap_nhat_so
/// so_nen.CAU_LOI chung khi lỗi không lường (việc thành `loi`, không thử lại).
const CAU_LOI_GHI_SO: &str = "Máy chủ gặp lỗi khi ghi sổ theo dõi — báo quản trị viên.";
/// theo_doi.KHOA_GHI_SO / LO_KHOA
const KHOA_GHI_SO: i32 = 731_420_004;
const LO_KHOA_SO: usize = 5000;

/// Lỗi của thân `cap_nhat_so` trước khi quyết định ở [`lam_cap_nhat_so`]: giao Python (chưa ghi gì / giao dịch cuối đã rollback),
/// báo lỗi việc như KhongChayDuoc / lỗi không lường của bản Python, dừng, mất việc, hoặc hỏng sau commit.
enum HongSo {
    Giao(String),
    Bao(String, String),
    Dung,
    MatViec,
    Hong(String),
}

type KqSo<T> = Result<T, HongSo>;
/// Sổ đọc từ CSDL cho SoDong::tu: [(sheet, [(Mã tờ-thửa, [(cột, ô)])])]
type TheoTabSo = Vec<(String, Vec<(String, Vec<(String, O)>)>)>;

fn giao_so<T>(vi: impl Into<String>) -> KqSo<T> {
    Err(HongSo::Giao(vi.into()))
}

fn bao_so<T>(cau: impl Into<String>, log: impl Into<String>) -> KqSo<T> {
    Err(HongSo::Bao(cau.into(), log.into()))
}

/// Lỗi CSDL ở phần đọc / giao dịch cuối (chưa commit): bản Python rơi vào lỗi không lường, báo lỗi việc câu chung, log rỗng.
fn hong_csdl_so(viec_id: i64, e: sqlx::Error) -> HongSo {
    eprintln!("lam-viec: việc {viec_id} cap_nhat_so: lỗi CSDL ({})", super::loai_loi(&e));
    HongSo::Bao(CAU_LOI_GHI_SO.into(), String::new())
}

/// `bool(v)` của JSON.
fn dung_json(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64().is_some_and(|x| x != 0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(d) => !d.is_empty(),
        Value::Object(d) => !d.is_empty(),
    }
}

/// `(tham_so or {}).get('bang') or BANG_MAC_DINH`: tham_so / bang dạng lạ bản Python lỗi không lường hay đi đường khác → None (giao
/// Python, chưa ghi gì).
fn bang_tu_tham_so(tham_so: &Value) -> Option<String> {
    let bang = match tham_so {
        Value::Object(d) => d.get("bang"),
        v if !dung_json(v) => None,
        _ => return None,
    };
    match bang {
        None => Some(rsd::BANG_MAC_DINH.to_string()),
        Some(v) if !dung_json(v) => Some(rsd::BANG_MAC_DINH.to_string()),
        Some(Value::String(s)) => Some(s.clone()),
        Some(_) => None,
    }
}

/// `(tham_so or {}).get('lai')` dùng như bool; tham_so đúng mà không phải dict → None (giao Python sau khi rollback giao dịch cuối).
fn lai_tu_tham_so(tham_so: &Value) -> Option<bool> {
    match tham_so {
        Value::Object(d) => Some(d.get("lai").is_some_and(dung_json)),
        v if !dung_json(v) => Some(false),
        _ => None,
    }
}

/// `s[-6000:]` của Python (ký tự, không phải byte).
fn cat_cuoi_6000(s: &str) -> String {
    let n = s.chars().count();
    if n <= 6000 {
        s.to_string()
    } else {
        s.chars().skip(n - 6000).collect()
    }
}

/// bo_chay.cau_loi(log, goc, 'Ghi sổ theo dõi') — nhật ký bản Rust không mang đường dẫn vùng tạm nên không có gì để bỏ.
fn cau_loi_tu_log(log: &str) -> String {
    let dong: Vec<&str> = log.lines().map(str::trim).filter(|d| d.starts_with('✗')).collect();
    let Some(cuoi) = dong.last() else {
        return "Ghi sổ theo dõi dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.".to_string();
    };
    cuoi.trim_start_matches(['✗', ' ']).trim().chars().take(1000).collect()
}

/// so_nen._gio_vn: giờ Việt Nam (UTC+7 cố định), ISO tới giây, không múi.
fn gio_vn_so() -> String {
    (chrono::Utc::now().naive_utc() + chrono::TimeDelta::hours(7))
        .format("%Y-%m-%dT%H:%M:%S")
        .to_string()
}

/// review.clean + review._text cho bốn cột nhận dạng của dòng rà soát.
fn chu_nhan_dang(s: &str) -> String {
    let sach: String = s
        .chars()
        .filter(|c| {
            let n = *c as u32;
            !((0x00..=0x08).contains(&n)
                || n == 0x0b
                || n == 0x0c
                || (0x0e..=0x1f).contains(&n)
                || (0x7f..=0x84).contains(&n)
                || (0x86..=0x9f).contains(&n))
        })
        .collect();
    loi::py::cat(&loi::py::nfc(&sach)).to_string()
}

fn dat_dong(t: &mut TuV, k: &str, v: V) {
    match t.0.iter_mut().find(|(x, _)| x.as_ref() == k) {
        Some(x) => x.1 = v,
        None => t.0.push((Cow::Owned(k.to_string()), v)),
    }
}

fn chu_json_v(v: &V) -> KqSo<String> {
    let b = json_v::in_ra(v).map_err(|_| HongSo::Giao("JSON kết quả dạng lạ".into()))?;
    String::from_utf8(b).map_err(|_| HongSo::Giao("JSON kết quả không phải UTF-8".into()))
}

/// Giá trị thửa của buoc_5 → ô của buoc_2 (như banin buoc-5 `o_tu_v`); kiểu lạ → lỗi KhongChac để giao Python.
fn o_tu_v(v: &V) -> Result<O, LoiSo> {
    Ok(match v.that() {
        V::Rong => O::Trong,
        V::Dung(b) => O::Bool(*b),
        V::So(n) => O::Nguyen(*n),
        V::Thuc(x) => O::Thuc(*x),
        V::Chu(s) => O::Chu(s.clone()),
        _ => return Err(LoiSo::Loi(buoc_5::Loi::KhongChac("giá trị thửa lạ"))),
    })
}

/// DanhDauVao của buoc_5 → ThamSo của buoc_2 (như banin buoc-5 `tham_so_so`).
fn tham_so_danh_dau(vao: &DanhDauVao) -> Result<ThamSoSo, LoiSo> {
    let chu = |s: &str| O::Chu(s.to_string());
    let mut thua = Vec::new();
    for (k, t) in vao.thua.map(|t| t.cac()).unwrap_or_default() {
        let mut d: TuB2<GtThua> = TuB2::new();
        for (ten, v) in [("V", &t.v), ("W", &t.w), ("T", &t.t), ("U", &t.u), ("xa_cu", &t.xa_cu)] {
            d.dat(ten.to_string(), GtThua::O(o_tu_v(v)?));
        }
        d.dat("chu".to_string(), GtThua::Ds(t.chu.iter().map(|x| chu(x)).collect()));
        for (ten, v) in [("dien_tich", &t.dien_tich), ("ma_loai", &t.ma_loai), ("dia_chi", &t.dia_chi)] {
            d.dat(ten.to_string(), GtThua::O(o_tu_v(v)?));
        }
        thua.push((chu(k), d));
    }
    Ok(ThamSoSo {
        cap_nhat: vao.cap_nhat.cac().iter().map(|(k, (a, b))| (chu(k), chu(a), chu(b))).collect(),
        loai_ddk: vao.loai == Some("ddk"),
        thua,
        tep: vao.tep.cac().iter().map(|(k, [a, b])| (chu(k), (chu(a), chu(b)))).collect(),
    })
}

fn kq_danh_dau(k: buoc_2::danh_dau::KqDanhDau) -> KqSo5 {
    KqSo5 {
        danh_dau: k.danh_dau,
        da_co: k.da_co,
        khong_co: k.khong_co,
        xung_dot: k.xung_dot,
        khong_ap_dung: k.khong_ap_dung,
        them: k.them,
        ghi_chu: k.ghi_chu,
    }
}

/// cac_hs của so_nen._luot_thang từ ket_qua dạng chữ JSON (đã sắp theo ma ở câu SQL): chỉ ba khóa, bỏ khóa null / thiếu, giữ thứ tự
/// ma_ho_so, id_dau, rows. ket_qua không phải dict: biểu thức JSONB của bản Python cho null cả ba khóa → dict rỗng.
fn cac_hs_tu_json(cac: &[String]) -> KqSo<Vec<V>> {
    let mut ra = Vec::with_capacity(cac.len());
    for chu in cac {
        let j = json_v::doc(chu.as_bytes()).map_err(|_| HongSo::Giao("ket_qua hồ sơ dạng lạ".into()))?;
        let mut t = TuV::default();
        if let JV::Tu(_) = j {
            for k in ["ma_ho_so", "id_dau", "rows"] {
                if let Some(v) = j.lay(k).filter(|v| !matches!(v, JV::Rong)) {
                    dat_dong(&mut t, k, v.v());
                }
            }
        }
        ra.push(V::Tu(t));
    }
    Ok(ra)
}

type DongDaLamTho = (i32, String, Option<String>, Option<String>, Option<String>, Option<String>);

/// so_sach.doc_da_lam: dựng DaLam từ dòng CSDL (đã sắp theo dong).
fn dung_da_lam(ten: &str, sheet: &str, cac: Vec<DongDaLamTho>) -> KqSo<DaLam> {
    let mut dl = DaLam {
        path: PathBuf::from(ten),
        sheet: sheet.to_string(),
        ma: TuDien::default(),
        to_thua: TuDien::default(),
        so_dong: 0,
        so_dong_co_khoa: 0,
    };
    for (dong, ma, khoa_ma, to_thua, chu, dia_chi) in cac {
        let dong = u32::try_from(dong).map_err(|_| HongSo::Giao("dòng danh sách đã làm âm".into()))?;
        let d = DongDaLam {
            dong,
            ma,
            to_thua: to_thua.clone().unwrap_or_default(),
            chu: chu.map_or(CJ::Rong, CJ::Chu),
            dia_chi: dia_chi.map_or(CJ::Rong, CJ::Chu),
        };
        dl.so_dong += 1;
        if let Some(k) = khoa_ma.filter(|k| !k.is_empty()) {
            dl.ma.them(&k, d.clone());
        }
        if let Some(k) = to_thua.filter(|k| !k.is_empty()) {
            dl.so_dong_co_khoa += 1;
            dl.to_thua.them(&k, d);
        }
    }
    Ok(dl)
}

async fn doc_da_lam_so(kn: &mut PgConnection, viec_id: i64, dia_ban_id: i64) -> KqSo<Option<DaLam>> {
    let ng: Option<(String, String)> = sqlx::query_as("SELECT ten, sheet FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(dia_ban_id)
        .fetch_optional(&mut *kn)
        .await
        .map_err(|e| hong_csdl_so(viec_id, e))?;
    let Some((ten, sheet)) = ng else {
        return Ok(None);
    };
    let cac: Vec<DongDaLamTho> =
        sqlx::query_as("SELECT dong, ma, khoa_ma, to_thua, chu, dia_chi FROM da_lam_dong WHERE dia_ban_id = $1 ORDER BY dong")
            .bind(dia_ban_id)
            .fetch_all(&mut *kn)
            .await
            .map_err(|e| hong_csdl_so(viec_id, e))?;
    Ok(Some(dung_da_lam(&ten, &sheet, cac)?))
}

/// theo_doi.doc_so: cả sổ theo thứ tự thu_tu, id → (có dòng nào không, theo_tab cho SoDong::tu). gia_tri không phải dict chữ → giao
/// Python (bản Python giữ nguyên giá trị lạ vào SoDong, ap_so so với chữ — không đoán).
async fn doc_so_truoc(kn: &mut PgConnection, viec_id: i64, dia_ban_id: i64) -> KqSo<(bool, TheoTabSo)> {
    let cac: Vec<(String, String, String)> =
        sqlx::query_as("SELECT tab, ma_to_thua, gia_tri::text FROM theo_doi_thua WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
            .bind(dia_ban_id)
            .fetch_all(&mut *kn)
            .await
            .map_err(|e| hong_csdl_so(viec_id, e))?;
    let co = !cac.is_empty();
    let mut theo_tab: TheoTabSo = Vec::new();
    for (tab, khoa, gt) in cac {
        let j = json_v::doc(gt.as_bytes()).map_err(|_| HongSo::Giao("gia_tri sổ dạng lạ".into()))?;
        let JV::Tu(cap) = j else {
            return giao_so("gia_tri sổ không phải dict");
        };
        let mut dong: Vec<(String, O)> = Vec::with_capacity(cap.len());
        for (c, v) in cap {
            let JV::Chu(s) = v else {
                return giao_so("ô sổ không phải chữ");
            };
            dong.push((c.to_string(), O::Chu(s.to_string())));
        }
        match theo_tab.iter_mut().find(|(t, _)| *t == tab) {
            Some((_, ds)) => match ds.iter_mut().find(|(k, _)| *k == khoa) {
                Some(x) => x.1 = dong,
                None => ds.push((khoa, dong)),
            },
            None => theo_tab.push((tab, vec![(khoa, dong)])),
        }
    }
    Ok((co, theo_tab))
}

/// Mã xã + bảng quy đổi tờ của địa bàn như config đọc dia_ban.json tạm của so_nen (cau_hinh bỏ `da_lam`): ma_xa hợp lệ trong cau_hinh
/// → DIA_CHI_2_CAP trong mã → MA_XA_MAC_DINH (Việt Yên 07777); quy_doi_to dict trong cau_hinh (kể cả {}) → bảng trong mã → None.
fn dia_ban_ghep_so(ma: &str, cau_hinh: &CJ) -> KqSo<(String, Option<loi::quy_doi::Bang>)> {
    let tu = match cau_hinh {
        CJ::Tu(t) => Some(t),
        v if !v.co() => None,
        _ => return giao_so("cau_hinh địa bàn không phải dict"),
    };
    let lay = |k: &str| tu.and_then(|t| t.lay(k));
    let s = CJ::str_hoac(lay("ma_xa"));
    let s = loi::py::cat(&s);
    let ma_xa = if !s.is_empty() && loi::ma::loi_ma_xa(s).is_empty() {
        s.to_string()
    } else {
        let trong_ma = crate::bang_py::ADDRESS_2_LEVEL
            .iter()
            .find(|x| x.0 == ma)
            .and_then(|x| cj::doc(x.1).ok());
        let m = CJ::str_hoac(trong_ma.as_ref().and_then(|d| d.lay("ma_xa")));
        if m.is_empty() && ma == "bac_ninh/viet_yen" {
            "07777".to_string()
        } else {
            m
        }
    };
    let quy_doi = match lay("quy_doi_to") {
        Some(v @ CJ::Tu(_)) => Some(v.clone()),
        _ => crate::bang_py::SHEET_CONVERSION
            .iter()
            .find(|x| x.0 == ma)
            .map(|x| cj::doc(x.1))
            .transpose()
            .map_err(|_| HongSo::Giao("bảng quy đổi trong mã dạng lạ".into()))?,
    };
    let bang = kb::bang_quy_doi(quy_doi.as_ref()).map_err(|_| HongSo::Giao("bảng quy đổi tờ dạng lạ".into()))?;
    Ok((ma_xa, bang))
}

/// theo_doi._tu_dong / gia_tri_sau: gộp ô rồi chỉ giữ cột sổ (trừ STT, Kiểm tra) có giá trị đã chuẩn _s, tính khoa_tim / đã nộp.
/// → (gia_tri dạng chữ JSON, khoa_tim, da_nop_gcn, da_nop_don)
fn gia_tri_sau_so(gop: &[(String, String)]) -> KqSo<(String, String, bool, bool)> {
    let mut moi = TuV::default();
    for c in crate::bang_py::SO_COT.iter().filter(|c| **c != "STT" && **c != "Kiểm tra") {
        let cu = gop.iter().find(|x| x.0 == *c).map_or("", |x| x.1.as_str());
        let v = loi::ui_core::o::nfc_none(&V::from(cu)).map_err(|_| HongSo::Giao("ô sổ dạng lạ".into()))?;
        if !v.is_empty() {
            dat_dong(&mut moi, c, V::from(v));
        }
    }
    let khoa_tim = loi::ui_core::so_theo_doi::khoa_tim(&moi).map_err(|_| HongSo::Giao("khoa_tim dạng lạ".into()))?;
    let gcn = loi::ui_core::so_theo_doi::da_nop_gcn(&moi).map_err(|_| HongSo::Giao("da_nop_gcn dạng lạ".into()))?;
    let don = loi::ui_core::so_theo_doi::da_nop_don(&moi).map_err(|_| HongSo::Giao("da_nop_don dạng lạ".into()))?;
    Ok((chu_json_v(&V::Tu(moi))?, khoa_tim, gcn, don))
}

/// Phần quyết định của theo_doi._ap_tab cho một dòng: ô ghi được (CSDL còn giá trị lúc đọc) và số ô giữ của người khác (CSDL khác cả
/// giá trị lúc đọc lẫn giá trị mới; ô đã đúng giá trị mới không tính).
fn quyet_dinh_ghi_so(
    cu: &dyn Fn(&str) -> String,
    khac: &[(String, String)],
    hien_tai: &dyn Fn(&str) -> String,
) -> (Vec<(String, String)>, i64) {
    let mut ghi = Vec::new();
    let mut giu = 0;
    for (c, v) in khac {
        let nay = hien_tai(c);
        if nay == cu(c) {
            ghi.push((c.clone(), v.clone()));
        } else if nay != *v {
            giu += 1;
        }
    }
    (ghi, giu)
}

#[derive(Default)]
struct KetQuaApSo {
    sua: i64,
    them: i64,
    giu: i64,
}

impl KetQuaApSo {
    fn v(&self) -> V {
        let mut t = TuV::default();
        t.dat("sua", self.sua);
        t.dat("them", self.them);
        t.dat("giu_cua_nguoi_khac", self.giu);
        V::Tu(t)
    }
}

fn gia_tri_chu_so(gt: &str) -> KqSo<Vec<(String, String)>> {
    let j = json_v::doc(gt.as_bytes()).map_err(|_| HongSo::Giao("gia_tri sổ dạng lạ".into()))?;
    let JV::Tu(cap) = j else {
        return giao_so("gia_tri sổ không phải dict");
    };
    cap.into_iter()
        .map(|(k, v)| match v {
            JV::Chu(s) => Ok((k.to_string(), s.to_string())),
            _ => giao_so("ô sổ không phải chữ"),
        })
        .collect()
}

/// theo_doi.ap_so trong giao dịch cuối: sửa ô đổi (giữ ô người khác vừa sửa), thêm dòng HỒ SƠ OCR chưa có, đếm sua / them /
/// giu_cua_nguoi_khac. Lỗi dạng lạ → giao Python (nơi gọi rollback giao dịch cuối trước).
async fn ap_so_rs(kn: &mut PgConnection, viec_id: i64, dia_ban_id: i64, so: &SoDong) -> KqSo<KetQuaApSo> {
    let mut kq = KetQuaApSo::default();
    let (cac_tab, moi) = so.o_doi();
    for (tab, doi) in &cac_tab {
        let i = buoc_2::cot::CAC_SHEET_THUA.iter().position(|t| t == tab).unwrap_or(usize::MAX);
        for lo in doi.chunks(LO_KHOA_SO) {
            let khoa: Vec<String> = lo.iter().map(|x| x.0.clone()).collect();
            let cac: Vec<(i64, String, String)> = sqlx::query_as(
                "SELECT id, ma_to_thua, gia_tri::text FROM theo_doi_thua
                  WHERE dia_ban_id = $1 AND tab = $2 AND ma_to_thua = ANY($3) FOR UPDATE",
            )
            .bind(dia_ban_id)
            .bind(tab)
            .bind(&khoa)
            .fetch_all(&mut *kn)
            .await
            .map_err(|e| hong_csdl_so(viec_id, e))?;
            for (id, ma_to_thua, gt) in cac {
                let Some((_, khac)) = lo.iter().find(|x| x.0 == ma_to_thua) else {
                    continue;
                };
                let hien_tai = gia_tri_chu_so(&gt)?;
                let cu_dong = so.goc.get(i).and_then(|g| g.lay(&ma_to_thua));
                let cu = |c: &str| match cu_dong.and_then(|d| d.lay(c)) {
                    Some(O::Chu(s)) => s.clone(),
                    _ => String::new(),
                };
                let nay = |c: &str| hien_tai.iter().find(|x| x.0 == c).map_or_else(String::new, |x| x.1.clone());
                let (ghi, giu) = quyet_dinh_ghi_so(&cu, khac, &nay);
                kq.giu += giu;
                if ghi.is_empty() {
                    continue;
                }
                let mut gop = hien_tai;
                for (c, v) in ghi {
                    match gop.iter_mut().find(|x| x.0 == c) {
                        Some(x) => x.1 = v,
                        None => gop.push((c, v)),
                    }
                }
                let (gia_tri, khoa_tim, gcn, don) = gia_tri_sau_so(&gop)?;
                sqlx::query(
                    "UPDATE theo_doi_thua SET gia_tri = $2::jsonb, khoa_tim = $3, da_nop_gcn = $4, da_nop_don = $5,
                            phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1",
                )
                .bind(id)
                .bind(gia_tri)
                .bind(khoa_tim)
                .bind(gcn)
                .bind(don)
                .execute(&mut *kn)
                .await
                .map_err(|e| hong_csdl_so(viec_id, e))?;
                kq.sua += 1;
            }
        }
    }
    if !moi.is_empty() {
        let tab = buoc_2::cot::OCR_SHEET;
        let mut dong_moi: Vec<(String, Vec<(String, String)>)> = Vec::with_capacity(moi.len());
        for d in &moi {
            let khoa = match d.lay(buoc_2::cot::KHOA) {
                Some(o) => o.str_py(),
                None => return giao_so("dòng sổ mới thiếu Mã tờ-thửa"),
            };
            let gop: Vec<(String, String)> = d.iter().map(|(c, v)| (c.clone(), v.str_py())).collect();
            dong_moi.push((khoa, gop));
        }
        let mut da_co: HashSet<String> = HashSet::new();
        let khoa_moi: Vec<String> = dong_moi.iter().map(|x| x.0.clone()).collect();
        for lo in khoa_moi.chunks(LO_KHOA_SO) {
            let co: Vec<String> =
                sqlx::query_scalar("SELECT ma_to_thua FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab = $2 AND ma_to_thua = ANY($3)")
                    .bind(dia_ban_id)
                    .bind(tab)
                    .bind(lo)
                    .fetch_all(&mut *kn)
                    .await
                    .map_err(|e| hong_csdl_so(viec_id, e))?;
            da_co.extend(co);
        }
        dong_moi.retain(|x| !da_co.contains(&x.0));
        if !dong_moi.is_empty() {
            let cuoi: i32 = sqlx::query_scalar("SELECT coalesce(max(thu_tu), -1) FROM theo_doi_thua WHERE dia_ban_id = $1 AND tab = $2")
                .bind(dia_ban_id)
                .bind(tab)
                .fetch_one(&mut *kn)
                .await
                .map_err(|e| hong_csdl_so(viec_id, e))?;
            let (mut khoa, mut thu_tu, mut gia_tri, mut khoa_tim, mut gcn, mut don) =
                (Vec::new(), Vec::new(), Vec::new(), Vec::new(), Vec::new(), Vec::new());
            for (n, (k, gop)) in dong_moi.iter().enumerate() {
                let (gt, kt, g, d) = gia_tri_sau_so(gop)?;
                khoa.push(k.clone());
                thu_tu.push(cuoi + i32::try_from(n + 1).unwrap_or(i32::MAX));
                gia_tri.push(gt);
                khoa_tim.push(kt);
                gcn.push(g);
                don.push(d);
            }
            sqlx::query(
                "INSERT INTO theo_doi_thua (dia_ban_id, tab, ma_to_thua, thu_tu, gia_tri, khoa_tim, da_nop_gcn, da_nop_don)
                 SELECT $1, $2, k, t, g::jsonb, kt, gcn, don
                   FROM unnest($3::text[], $4::int[], $5::text[], $6::text[], $7::bool[], $8::bool[])
                        AS x(k, t, g, kt, gcn, don)",
            )
            .bind(dia_ban_id)
            .bind(tab)
            .bind(&khoa)
            .bind(&thu_tu)
            .bind(&gia_tri)
            .bind(&khoa_tim)
            .bind(&gcn)
            .bind(&don)
            .execute(&mut *kn)
            .await
            .map_err(|e| hong_csdl_so(viec_id, e))?;
            kq.them += i64::try_from(dong_moi.len()).unwrap_or(i64::MAX);
        }
    }
    Ok(kq)
}

struct ViecSo {
    dia_ban_id: i64,
    phien_ocr_id: Option<i64>,
    tham_so: Value,
    nguoi_tao_id: Option<i64>,
}

/// Giao dịch báo lỗi việc cap_nhat_so (viec.bao_loi thu_lai=False) như so_nen.lam: log không rỗng thì ket_qua={'nhat_ky': log}.
async fn bao_loi_so(kn: &mut PgConnection, v: &DaNhan, cau: &str, log: &str) -> Kq<KqThan> {
    let ket_qua = if log.is_empty() {
        None
    } else {
        let mut t = TuV::default();
        t.dat("nhat_ky", log);
        Some(chu_json_v(&V::Tu(t)).map_err(|_| Thoat::Hong(format!("việc {}: dựng ket_qua lỗi hỏng", v.id)))?)
    };
    let hong = |e: sqlx::Error| Thoat::Hong(format!("việc {}: báo lỗi hỏng: {}", v.id, super::loai_loi(&e)));
    let mut gd = kn.begin().await.map_err(hong)?;
    let con_giu = viec_chung::bao_loi_ket_thuc(&mut Nen(&mut gd), v.id, v.lan_nhan, cau, ket_qua.as_deref())
        .await
        .map_err(hong)?;
    gd.commit().await.map_err(hong)?;
    Ok(if con_giu { KqThan::Loi } else { KqThan::MatViec })
}

/// Giao dịch cuối của so_nen.lam: khóa ghi sổ → lịch sử (nguồn tu_dong, người xếp việc) → áp sổ → nhật ký + sự kiện theo_doi khi có
/// sửa / thêm → viec.xong kèm ket_qua → cờ lai thì xếp lượt mới sau GOM_GIAY giây. Mất việc / trùng việc mở lúc xếp lượt mới: rollback
/// cả, MatViec như LoiApi của bản Python. Dạng lạ: rollback, giao Python.
#[allow(clippy::too_many_arguments)]
async fn giao_dich_cuoi_so(
    kn: &mut PgConnection,
    v: &DaNhan,
    dia_ban_id: i64,
    po_id: i64,
    ma_phien: &str,
    bang: &str,
    nguoi_xep: Option<i64>,
    tom_tat: &V,
    log: &str,
    so: Option<&SoDong>,
) -> KqSo<KqThan> {
    let mut gd = kn.begin().await.map_err(|e| hong_csdl_so(v.id, e))?;
    let kq = async {
        sqlx::query("SELECT pg_advisory_xact_lock($1, $2)")
            .bind(KHOA_GHI_SO)
            .bind(dia_ban_id.rem_euclid(2_000_000_000) as i32)
            .execute(&mut *gd)
            .await
            .map_err(|e| hong_csdl_so(v.id, e))?;
        // lich_su.dat_viec: người = người xếp việc nếu còn tài khoản, không thì trống; lượt mới mỗi việc
        let email: Option<String> = match nguoi_xep {
            Some(id) => sqlx::query_scalar("SELECT email FROM nguoi_dung WHERE id = $1")
                .bind(id)
                .fetch_optional(&mut *gd)
                .await
                .map_err(|e| hong_csdl_so(v.id, e))?,
            None => None,
        };
        let (nguoi_id, email) = match (nguoi_xep, email) {
            (Some(id), Some(email)) => (id.to_string(), email),
            _ => (String::new(), String::new()),
        };
        let luot = crate::tuyen_ghi::uuid4_hex().map_err(|_| HongSo::Bao(CAU_LOI_GHI_SO.into(), String::new()))?;
        sqlx::query(
            "SELECT set_config('banin.nguoi_dung_id', $1, true), set_config('banin.email', $2, true),
                    set_config('banin.thiet_bi_id', '', true), set_config('banin.nguon', 'tu_dong', true),
                    set_config('banin.luot', $3, true), set_config('banin.bo_them', '', true)",
        )
        .bind(nguoi_id)
        .bind(email)
        .bind(luot)
        .execute(&mut *gd)
        .await
        .map_err(|e| hong_csdl_so(v.id, e))?;
        let ap = match so {
            Some(so) => Some(ap_so_rs(&mut gd, v.id, dia_ban_id, so).await?),
            None => None,
        };
        if let Some(ap) = &ap
            && (ap.sua != 0 || ap.them != 0)
        {
            let mut sau = TuV::default();
            sau.dat("sua", ap.sua);
            sau.dat("them", ap.them);
            sau.dat("giu_cua_nguoi_khac", ap.giu);
            sau.dat("ra_soat", ma_phien);
            let sau = chu_json_v(&V::Tu(sau))?;
            sqlx::query(
                "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
                 VALUES (NULL, NULL, $1, 'cap_nhat', 'theo_doi', $2, 'null'::jsonb, $3::jsonb)",
            )
            .bind(dia_ban_id)
            .bind(dia_ban_id.to_string())
            .bind(&sau)
            .execute(&mut *gd)
            .await
            .map_err(|e| hong_csdl_so(v.id, e))?;
            sqlx::query("SELECT pg_advisory_xact_lock($1)")
                .bind(crate::tuyen_ghi::KHOA_SU_KIEN)
                .execute(&mut *gd)
                .await
                .map_err(|e| hong_csdl_so(v.id, e))?;
            sqlx::query(
                "INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu)
                 VALUES ($1, 'sua', 'theo_doi', $2, $3::jsonb)",
            )
            .bind(dia_ban_id)
            .bind(dia_ban_id.to_string())
            .bind(&sau)
            .execute(&mut *gd)
            .await
            .map_err(|e| hong_csdl_so(v.id, e))?;
        }
        let mut ket_qua = TuV::default();
        ket_qua.dat("tom_tat", tom_tat.clone());
        dat_dong(&mut ket_qua, "so_theo_doi", ap.as_ref().map_or(V::Rong, KetQuaApSo::v));
        ket_qua.dat("nhat_ky", log);
        let ket_qua = chu_json_v(&V::Tu(ket_qua))?;
        let Some(sau_xong) = viec_chung::xong_ket_qua(&mut Nen(&mut gd), v.id, v.lan_nhan, &ket_qua)
            .await
            .map_err(|e| hong_csdl_so(v.id, e))?
        else {
            return Err(HongSo::MatViec);
        };
        let Some(lai) = lai_tu_tham_so(&sau_xong.tham_so) else {
            return giao_so("tham_so việc dạng lạ lúc xét lai");
        };
        if lai {
            let mut ts = TuV::default();
            ts.dat("bang", bang);
            let ts = chu_json_v(&V::Tu(ts))?;
            let them = viec_chung::tao(
                &mut Nen(&mut gd),
                sau_xong.nguoi_tao_id,
                dia_ban_id,
                "cap_nhat_so",
                &ts,
                Some(po_id),
                sau_xong.khoa_trung.as_deref(),
                Some(rsd::GOM_GIAY),
            )
            .await
            .map_err(|e| hong_csdl_so(v.id, e))?;
            if them.is_err() {
                // viec.tao ném LoiApi da_co: so_nen để LoiApi nổi lên, giao dịch cuối rollback cả
                return Err(HongSo::MatViec);
            }
        }
        Ok(KqThan::Xong)
    }
    .await;
    match kq {
        Ok(x) => {
            gd.commit()
                .await
                .map_err(|e| HongSo::Hong(format!("việc {}: giao dịch cuối hỏng: {}", v.id, super::loai_loi(&e))))?;
            Ok(x)
        }
        Err(e) => {
            let _ = gd.rollback().await;
            Err(e)
        }
    }
}

/// so_nen.lam đường thẳng CSDL bằng Rust. Đường cũ qua file (TRUNG_TAM_SO_NEN_CU=1) và mọi dạng chưa chắc: giao cả việc cho bản
/// Python, chưa ghi gì. Lỗi nghiệp vụ xác định (không phiên, chưa tổng kết, chưa bảng, SystemExit của Bước 5) báo lỗi việc đúng câu;
/// lỗi tính khác giao Python để câu / nhật ký traceback của nó nguyên vẹn.
async fn lam_cap_nhat_so(kn: &mut PgConnection, v: &DaNhan, dung: &watch::Receiver<bool>) -> Kq<KqThan> {
    if std::env::var("TRUNG_TAM_SO_NEN_CU").is_ok_and(|x| x == "1") {
        return Ok(KqThan::GiaoPython("TRUNG_TAM_SO_NEN_CU=1: đường cũ qua file".into()));
    }
    if *dung.borrow() {
        return Ok(KqThan::Dung);
    }
    match lam_cap_nhat_so_trong(kn, v, dung).await {
        Ok(x) => Ok(x),
        Err(HongSo::Giao(vi)) => Ok(KqThan::GiaoPython(vi)),
        Err(HongSo::Bao(cau, log)) => {
            if *dung.borrow() {
                Ok(KqThan::Dung)
            } else {
                bao_loi_so(kn, v, &cau, &log).await
            }
        }
        Err(HongSo::Dung) => Ok(KqThan::Dung),
        Err(HongSo::MatViec) => Ok(KqThan::MatViec),
        Err(HongSo::Hong(cau)) => Err(Thoat::Hong(cau)),
    }
}

async fn lam_cap_nhat_so_trong(kn: &mut PgConnection, v: &DaNhan, dung: &watch::Receiver<bool>) -> KqSo<KqThan> {
    // Đọc việc + phiên + địa bàn như đầu so_nen.lam (thứ tự lỗi: không phiên → bảng / tổng kết → sổ rỗng bỏ qua)
    let viec: Option<ViecSo> = {
        let r: Option<(i64, Option<i64>, Value, Option<i64>)> =
            sqlx::query_as("SELECT dia_ban_id, phien_ocr_id, tham_so, nguoi_tao_id FROM viec WHERE id = $1")
                .bind(v.id)
                .fetch_optional(&mut *kn)
                .await
                .map_err(|e| hong_csdl_so(v.id, e))?;
        r.map(|(dia_ban_id, phien_ocr_id, tham_so, nguoi_tao_id)| ViecSo {
            dia_ban_id,
            phien_ocr_id,
            tham_so,
            nguoi_tao_id,
        })
    };
    let Some(viec) = viec else {
        // việc không còn: bản Python v.phien_ocr_id ném AttributeError → lỗi không lường, giao dịch báo lỗi thấy mất việc
        return Err(HongSo::MatViec);
    };
    let Some(po_id) = viec.phien_ocr_id else {
        return bao_so("Việc ghi sổ theo dõi này không gắn với phiên OCR nào.", "");
    };
    let po: Option<(i64, String, Option<String>, bool)> = sqlx::query_as(
        "SELECT dia_ban_id, ma, manifest::text,
                coalesce(jsonb_typeof(manifest) <> 'null' AND jsonb_typeof(tong_ket) <> 'null', false)
           FROM phien_ocr WHERE id = $1",
    )
    .bind(po_id)
    .fetch_optional(&mut *kn)
    .await
    .map_err(|e| hong_csdl_so(v.id, e))?;
    let Some((po_dia_ban_id, ma_phien, manifest_chu, co_tong_ket)) = po else {
        return bao_so("Việc ghi sổ theo dõi này không gắn với phiên OCR nào.", "");
    };
    let dia_ban: Option<(String, String)> = sqlx::query_as("SELECT ma, cau_hinh::text FROM dia_ban WHERE id = $1")
        .bind(viec.dia_ban_id)
        .fetch_optional(&mut *kn)
        .await
        .map_err(|e| hong_csdl_so(v.id, e))?;
    let Some((ma_dia_ban, cau_hinh_chu)) = dia_ban else {
        return bao_so(CAU_LOI_GHI_SO, "");
    };
    let Some(bang) = bang_tu_tham_so(&viec.tham_so) else {
        return giao_so("tham_so.bang dạng lạ");
    };
    if !co_tong_ket {
        return bao_so(
            "Phiên này chưa có tổng kết Bước 4 trên máy chủ — quản trị viên đưa hồ sơ của phiên lên lại (lệnh nhap-ho-so).",
            "",
        );
    }
    let co_bang: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM ra_soat_dong WHERE phien_ocr_id = $1 AND bang = $2)")
        .bind(po_id)
        .bind(&bang)
        .fetch_one(&mut *kn)
        .await
        .map_err(|e| hong_csdl_so(v.id, e))?;
    if !co_bang {
        return bao_so("Phiên này chưa có bảng rà soát đó trên máy chủ.", "");
    }
    let (co_so, theo_tab) = doc_so_truoc(kn, v.id, viec.dia_ban_id).await?;
    if *dung.borrow() {
        return Err(HongSo::Dung);
    }
    if !co_so {
        // sổ vừa bị gỡ khỏi CSDL sau lúc hẹn: bỏ qua, việc xong kèm tóm tắt bo_qua, so_theo_doi null
        let mut tom_tat = TuV::default();
        let mut bo_qua = TuV::default();
        bo_qua.dat("bo_qua", "chua_co_so");
        dat_dong(&mut tom_tat, "cap_nhat_so", V::Tu(bo_qua));
        return giao_dich_cuoi_so(
            kn,
            v,
            viec.dia_ban_id,
            po_id,
            &ma_phien,
            &bang,
            viec.nguoi_tao_id,
            &V::Tu(tom_tat),
            "",
            None,
        )
        .await;
    }
    let manifest = match manifest_chu.as_deref().map(|s| json_v::doc(s.as_bytes())).transpose() {
        Ok(Some(j @ JV::Tu(_))) => j.v(),
        _ => return giao_so("manifest phiên dạng lạ"),
    };
    let cau_hinh = cj::doc(&cau_hinh_chu).map_err(|_| HongSo::Giao("cau_hinh địa bàn dạng lạ".into()))?;
    let (ma_xa, bang_quy_doi) = dia_ban_ghep_so(&ma_dia_ban, &cau_hinh)?;
    let dl = doc_da_lam_so(kn, v.id, viec.dia_ban_id).await?;
    let po_rs = rsd::phien_ocr(kn, po_id)
        .await
        .map_err(|e| match e {
            crate::loi_api::Loi::Nhuong(vi) => HongSo::Giao(vi.into()),
            _ => HongSo::Bao(CAU_LOI_GHI_SO.into(), String::new()),
        })?
        .ok_or_else(|| HongSo::Bao("Việc ghi sổ theo dõi này không gắn với phiên OCR nào.".into(), String::new()))?;
    if po_rs.dia_ban_id != po_dia_ban_id {
        return giao_so("phiên OCR đổi địa bàn giữa chừng");
    }
    let (_, mut reviewed, _) = rsd::dong_hien_tai(kn, &po_rs, &bang, false).await.map_err(|e| match e {
        crate::loi_api::Loi::Nhuong(vi) => HongSo::Giao(vi.into()),
        _ => HongSo::Bao(CAU_LOI_GHI_SO.into(), String::new()),
    })?;
    for d in &mut reviewed {
        for k in ["_id", "_ma_ho_so", "_trang_thai", "_ghi_chu_kiem"] {
            let Some((_, x)) = d.0.iter_mut().find(|(ten, _)| ten.as_ref() == k) else {
                return giao_so("dòng rà soát thiếu cột nhận dạng");
            };
            let V::Chu(s) = x.that().clone() else {
                return giao_so("cột nhận dạng dòng rà soát không phải chữ");
            };
            *x = V::Chu(chu_nhan_dang(&s));
        }
    }
    let cac_chu: Vec<String> = sqlx::query_scalar("SELECT ket_qua::text FROM ho_so WHERE phien_ocr_id = $1 ORDER BY ma")
        .bind(po_id)
        .fetch_all(&mut *kn)
        .await
        .map_err(|e| hong_csdl_so(v.id, e))?;
    let cac_hs = cac_hs_tu_json(&cac_chu)?;
    if *dung.borrow() {
        return Err(HongSo::Dung);
    }
    // Tính trong bộ nhớ như tinh() của bản Python: chưa ghi CSDL, lỗi chưa chắc thì giao Python làm lại nguyên vẹn
    let mut so = SoDong::tu(theo_tab);
    let mut nk = NhatKy5::moi();
    let ma_xa_closure = ma_xa.clone();
    let ma_xa_fn = move |_: &str| -> loi::Kq<String> {
        if ma_xa_closure.is_empty() {
            Err(loi::Loi::KhongChac("tra mã xã theo bảng địa chỉ 2 cấp"))
        } else {
            Ok(ma_xa_closure.clone())
        }
    };
    let db = DiaBan5 {
        ma_xa: &ma_xa_fn,
        bang: bang_quy_doi.as_ref(),
    };
    let mut danh_dau = |vao: &DanhDauVao| -> Result<KqSo5, LoiSo> {
        let ts = tham_so_danh_dau(vao)?;
        match buoc_2::danh_dau::danh_dau(&mut so, &ts) {
            Ok((k, _)) => Ok(kq_danh_dau(k)),
            Err(e) => Err(LoiSo::Loi(buoc_5::Loi::KhongChac(match e {
                buoc_2::Loi::KhongChac(vi) => vi,
                _ => "đánh dấu sổ dạng chưa chắc",
            }))),
        }
    };
    let kq = buoc_5::so::cap_nhat_so_thang(
        &ma_phien,
        &manifest,
        &cac_hs,
        Path::new(&bang),
        reviewed,
        dl.as_ref(),
        &db,
        &gio_vn_so,
        &mut danh_dau,
        &mut nk,
    );
    let tom_tat = match kq {
        Ok(t) => {
            let mut tu = t.tu();
            tu.dat("thoi_gian", gio_vn_so());
            V::Tu(tu)
        }
        Err(LoiSo::Loi(buoc_5::Loi::Dung(cau))) => {
            let log = format!("{}{cau}", nk.chu());
            return bao_so(cau_loi_tu_log(&log), cat_cuoi_6000(&log));
        }
        Err(_) => return giao_so("tính ghi sổ dạng chưa chắc"),
    };
    if *dung.borrow() {
        return Err(HongSo::Dung);
    }
    let log = cat_cuoi_6000(nk.chu());
    giao_dich_cuoi_so(
        kn,
        v,
        viec.dia_ban_id,
        po_id,
        &ma_phien,
        &bang,
        viec.nguoi_tao_id,
        &tom_tat,
        &log,
        Some(&so),
    )
    .await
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
    fn tham_so_cap_nhat_so_nhu_python() {
        let j = |x: &str| serde_json::from_str::<Value>(x).unwrap();
        assert_eq!(bang_tu_tham_so(&j("{}")).as_deref(), Some("ra_soat.xlsx"));
        assert_eq!(bang_tu_tham_so(&j("null")).as_deref(), Some("ra_soat.xlsx"));
        assert_eq!(bang_tu_tham_so(&j(r#"{"bang": ""}"#)).as_deref(), Some("ra_soat.xlsx"));
        assert_eq!(
            bang_tu_tham_so(&j(r#"{"bang": "ra_soat_moi.xlsx", "lai": true}"#)).as_deref(),
            Some("ra_soat_moi.xlsx")
        );
        for x in [r#"{"bang": 5}"#, r#"{"bang": ["x"]}"#, "[1]", "\"x\"", "true"] {
            assert_eq!(bang_tu_tham_so(&j(x)), None, "{x}");
        }
        assert_eq!(lai_tu_tham_so(&j(r#"{"bang": "x", "lai": true}"#)), Some(true));
        assert_eq!(lai_tu_tham_so(&j(r#"{"bang": "x"}"#)), Some(false));
        assert_eq!(lai_tu_tham_so(&j("null")), Some(false));
        assert_eq!(lai_tu_tham_so(&j("[1]")), None);
    }

    #[test]
    fn log_va_cau_loi_cap_nhat_so() {
        assert_eq!(cat_cuoi_6000(&"a".repeat(6001)).chars().count(), 6000);
        assert_eq!(cat_cuoi_6000("ngắn"), "ngắn");
        assert_eq!(
            cau_loi_tu_log("dòng thường\n  ✗ Bảng rà soát hỏng\n✗ Không thấy bảng rà soát ra_soat.xlsx\n"),
            "Không thấy bảng rà soát ra_soat.xlsx"
        );
        assert!(cau_loi_tu_log("traceback").starts_with("Ghi sổ theo dõi dừng giữa chừng"));
        assert_eq!(chu_nhan_dang("  HS01\u{1}#1 "), "HS01#1");
    }

    #[test]
    fn cac_hs_va_da_lam_tu_csdl() {
        let cac = cac_hs_tu_json(&[
            r#"{"rows": [{"_id": "HS01#1"}], "id_dau": null, "ma_ho_so": "HS01", "trang": ["ocr"]}"#.to_string(),
            r#"{"ma_ho_so": "HS02"}"#.to_string(),
            "[1]".to_string(),
        ])
        .ok()
        .unwrap();
        let khoa: Vec<Vec<String>> = cac
            .iter()
            .map(|v| match v {
                V::Tu(t) => t.0.iter().map(|x| x.0.to_string()).collect(),
                _ => Vec::new(),
            })
            .collect();
        assert_eq!(
            khoa,
            vec![
                vec!["ma_ho_so".to_string(), "rows".to_string()],
                vec!["ma_ho_so".to_string()],
                Vec::<String>::new()
            ]
        );
        let dl = dung_da_lam(
            "Bieu 1.xlsx",
            "BIEU 01",
            vec![
                (5, "HS 09".into(), Some("HS09".into()), Some("12_43".into()), Some("A".into()), None),
                (6, String::new(), None, Some("12_44".into()), None, None),
                (7, "HS10".into(), Some(String::new()), None, None, None),
            ],
        )
        .ok()
        .unwrap();
        assert_eq!((dl.so_dong, dl.so_dong_co_khoa), (3, 2));
        assert_eq!(dl.ma.lay("HS09").map(Vec::len), Some(1));
        assert_eq!(dl.to_thua.lay("12_44").map(Vec::len), Some(1));
        assert!(dung_da_lam("x", "y", vec![(-1, String::new(), None, None, None, None)]).is_err());
    }

    #[test]
    fn ap_so_giu_o_nguoi_khac() {
        let cu = |c: &str| match c {
            "Hồ sơ GCN/GT" => "CU".to_string(),
            "Ghi chú" => "ghi cũ".to_string(),
            _ => String::new(),
        };
        let nay = |c: &str| match c {
            "Hồ sơ GCN/GT" => "NGƯỜI KHÁC".to_string(),
            "Ghi chú" => "ghi cũ".to_string(),
            "Đã thu GCN" => "Đã thu GCN".to_string(),
            _ => String::new(),
        };
        let khac = vec![
            ("Hồ sơ GCN/GT".to_string(), "HS01".to_string()),
            ("Ghi chú".to_string(), "ghi mới".to_string()),
            ("Đã thu GCN".to_string(), "Đã thu GCN".to_string()),
        ];
        let (ghi, giu) = quyet_dinh_ghi_so(&cu, &khac, &nay);
        assert_eq!(ghi, vec![("Ghi chú".to_string(), "ghi mới".to_string())]);
        assert_eq!(giu, 1);
        // gia_tri_sau: chỉ cột sổ, ô rỗng bỏ, cột tính sẵn đúng
        let (gt, _kt, gcn, don) = gia_tri_sau_so(&[
            ("Mã tờ-thửa".into(), "12_34".into()),
            ("Hồ sơ GCN/GT".into(), "HS01".into()),
            ("Ghi chú".into(), "  ".into()),
            ("Cột lạ".into(), "x".into()),
            ("STT".into(), "9".into()),
        ])
        .ok()
        .unwrap();
        assert!(gt.contains("HS01") && !gt.contains("Cột lạ") && !gt.contains("STT") && !gt.contains("Ghi chú"));
        assert!(gcn && !don);
    }

    #[test]
    fn hai_lan_chia_het_cac_loai() {
        let mut gop: Vec<&str> = LAN_DAI.iter().chain(LAN_NGAN.iter()).copied().collect();
        gop.sort_unstable();
        let mut moi = CAC_LOAI.to_vec();
        moi.sort_unstable();
        assert_eq!(gop, moi);
    }

    #[test]
    fn duong_lam_ro_gt_khoa_nhu_python() {
        // khóa = 12 ký tự đầu sha256(json.dumps(goc)) của Python, kể cả số nguyên trị viết 1.0 / 0.0
        let sha = "a".repeat(64);
        let goc = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]];
        assert_eq!(
            duong_lam_ro_gt(Path::new("/kho"), &sha, Some(&goc)),
            Path::new(&format!("/kho/.lam_ro_gt/aa/{sha}_2c456b159f25.jpg"))
        );
        let goc = [[0.0, 0.25], [1.0, 0.25], [1.0, 0.75], [0.0, 0.75]];
        assert_eq!(
            duong_lam_ro_gt(Path::new("/kho"), &sha, Some(&goc)),
            Path::new(&format!("/kho/.lam_ro_gt/aa/{sha}_cf6fabd4b9a9.jpg"))
        );
        assert_eq!(
            duong_lam_ro_gt(Path::new("/kho"), &sha, None),
            Path::new(&format!("/kho/.lam_ro_gt/aa/{sha}_nguyen.jpg"))
        );
    }

    #[test]
    fn the_bgr_gt_ti_le_the_va_lam_ro() {
        // ảnh đúng tỉ lệ thẻ 856×540: ra BGR cùng cỡ; ảnh vuông: không ra thẻ
        let the = anh::M8 {
            w: 856,
            h: 540,
            c: 3,
            d: vec![200; 856 * 540 * 3],
        };
        let bgr = the_bgr_gt(&the, None).expect("ra thẻ");
        assert_eq!((bgr.w, bgr.h), (856, 540));
        let vuong = anh::M8 {
            w: 500,
            h: 500,
            c: 3,
            d: vec![200; 500 * 500 * 3],
        };
        assert!(the_bgr_gt(&vuong, None).is_none());
        // thẻ trắng không MRZ / QR: chiều không chắc → giao Python, không đoán
        assert_eq!(xoay_the_gt(&bgr), None);
        assert_eq!(lon_nguoc_theo_qr([0.2, 0.8]), Some(true));
        assert_eq!(lon_nguoc_theo_qr([0.8, 0.2]), Some(false));
        assert_eq!(lon_nguoc_theo_qr([0.5, 0.5]), None);
        assert_eq!(lon_nguoc_theo_qr([0.2, 0.2]), None);
    }

    #[test]
    fn do_the_gt_anh_hong_giao_python() {
        assert!(matches!(do_the_gt(b"khong phai anh"), DoGt::Giao(_)));
    }
}
