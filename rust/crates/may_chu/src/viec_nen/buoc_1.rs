//! Thân việc nền `buoc_1` bản Rust = `trung_tam/buoc_1.lam`: dựng vùng tạm bằng cùng gói kế hoạch của tuyến máy thợ
//! (`tep::goi::dung_goi_buoc_viec` = `may_tho.dung_goi_buoc`: cây địa bàn + Biểu 1 + _tho.json), chép các tệp của kế hoạch
//! từ kho tệp vào vùng tạm, chạy Bước 1 đúng lệnh bản Python chạy (`scripts/lenh_rust.py`: `banin buoc-1` khi
//! `BANIN_LENH_RUST` bật buoc-1 và có nhị phân, nhường mã 75 thì script `scripts/1_process_land_data.py`; không bật thì
//! script Python — cùng môi trường `GTDD_DATA_ROOT` / `GTDD_DIA_BAN`, hạn 1.800 giây), nhật ký gửi dần vào
//! `viec.nhat_ky_truc_tiep` kiêm gia hạn mỗi 3 giây như `may_tho.ghi_nhat_ky_truc_tiep`, rồi một giao dịch cuối như
//! `may_tho.ap_ket_qua_tep`: file mới/đổi vào kho tệp + cây tệp (xung đột sang tên khác), nhật ký + sự kiện `tep_dia_ban`,
//! tóm tắt nhật ký (`dong_thong_ke` / `dong_loi`), Bước 1 phân loại xong thì ghi bảng `phan_loai_thua`
//! (`ghi_phan_loai_sau_buoc_1`: đọc PHAN_LOAI_DAT.xlsx như `nap_gd1`, thay phần của TDP, hậu kiểm nhầm số thửa) + xếp
//! Bước 2 + xếp đẩy dữ liệu khi có máy thợ nhận, báo xong kèm `ket_qua` như bản Python. Script lỗi mà không ra file nào
//! thì báo lỗi kèm câu cho người dùng; lỗi mà vẫn ra file: xong kèm `canh_bao`. Hỏng kiểu `KhongChayDuoc` / lỗi không
//! lường thì báo lỗi việc kèm đúng câu bản Python (không thử lại).
//!
//! Dạng chưa chắc làm trùng thì giao cả việc cho bản Python TRƯỚC khi ghi gì: gói kế hoạch nhường (tham_so / cây tệp /
//! dữ liệu địa bàn dạng lạ), tệp của kế hoạch đã rời bộ đệm mà máy chủ nối Drive (bản Python tải về), không thấy script
//! Bước 1 ở thư mục đang chạy (gốc dự án của bản Python). Tín hiệu dừng: xét trước khi chạy, trong lúc chạy (giết tiến
//! trình con) và trước giao dịch cuối, rồi trả việc về hàng như đường Python. Việc bị hủy giữa chừng (gia hạn nhận mất
//! việc) thì dừng script, không ghi gì thêm như `LoiApi` của bản Python.

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, SystemTime};

use buoc_2::o::{O, chuan_so};
use serde_json::{Map, Value, json};
use sha2::{Digest, Sha256};
use sqlx::{Connection, PgConnection, Row};
use tokio::io::{AsyncBufReadExt, BufReader};
use tokio::sync::watch;
use xlsx::So;

use super::lam_viec::{KqThan, Nen as NenViec};
use super::{Kq, Thoat};
use crate::tep::goi::{GoiBuoc, dung_goi_buoc_viec};
use crate::viec_chung::{self, DaNhan};

/// buoc_1.HAN_SCRIPT / NHIP_NHAT_KY / GIAY_THUE / GIU_NHAT_KY / CAU_DANG_CHAY
const HAN_SCRIPT: u64 = 1800;
const NHIP_NHAT_KY: u64 = 3;
const GIAY_THUE: i64 = 600;
const GIU_NHAT_KY: usize = 6000;
const CAU_DANG_CHAY: &str = "Máy chủ đang chạy Bước 1";
const CAU_CHUNG: &str = "Máy chủ gặp lỗi khi chạy Bước 1 — báo quản trị viên.";
/// may_tho.TRAN_DONG_NHAT_KY / TRAN_KY_TU_NHAT_KY / TRAN_KY_TU_MOT_DONG
const TRAN_DONG_NHAT_KY: usize = 1000;
const TRAN_KY_TU_NHAT_KY: usize = 200_000;
const TRAN_KY_TU_MOT_DONG: usize = 2000;
/// kho_tep.CHAM_LAI_GIAY, dong_bo.KHOA_SU_KIEN
const CHAM_LAI_GIAY: u64 = 3600;
const KHOA_SU_KIEN: i64 = 731_420_001;
/// config.PHAN_LOAI_FILE
const PHAN_LOAI_FILE: &str = "PHAN_LOAI_DAT.xlsx";

/// Lỗi của thân việc, theo đúng các nhánh `except` của `buoc_1.lam` cộng hai dạng riêng của vòng nhận việc.
enum Hong {
    /// KhongChayDuoc(câu, nhật ký)
    KhongChay(String, String),
    /// Lỗi không lường: câu chung, không nhật ký.
    Chung,
    /// Mất việc (đã hủy / hết hạn thuê): không ghi gì thêm.
    MatViec,
    /// Dạng chưa chắc, chưa ghi gì: giao cả việc cho bản Python.
    Giao(String),
    /// Cờ dừng bật giữa chừng.
    Dung,
}

type KqB<T> = Result<T, Hong>;

fn giao<T>(vi: &str) -> KqB<T> {
    Err(Hong::Giao(vi.to_string()))
}

struct ViecDoc {
    dia_ban_id: i64,
    tham_so: Value,
    tham_so_text: String,
    nguoi_xep: Option<i64>,
    email_xep: Option<String>,
}

/// bo_chay.cau_loi(log, goc, 'Bước 1'): dòng ✗ cuối cùng, bỏ đường dẫn vùng tạm, tối đa 1.000 ký tự.
fn cau_loi(log: &str, goc: &Path) -> String {
    let dong: Vec<&str> = log.lines().map(str::trim).filter(|d| d.starts_with('✗')).collect();
    let Some(cuoi) = dong.last() else {
        return "Bước 1 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.".into();
    };
    let mut cau = cuoi.trim_start_matches(['✗', ' ']).trim().to_string();
    let goc = goc.to_string_lossy();
    for duong in [goc.as_ref(), &goc.replace('\\', "/")] {
        cau = cau.replace(duong, "").replace(&duong.to_lowercase(), "");
    }
    cau = cau.replace("chạy với --tach-chua-dat", "chọn chế độ Tách");
    cau.chars().take(1000).collect()
}

/// may_tho.tom_tat_nhat_ky(log): {'dong_thong_ke': dòng sau ✅ cuối (bỏ 📁/📄), 'dong_loi': ≤3 dòng ✗ cuối qua dong_log}.
fn tom_tat_nhat_ky(log: &str) -> (Vec<String>, Vec<String>) {
    let lines: Vec<&str> = log.split('\n').collect();
    let mut ket_qua: Vec<String> = Vec::new();
    for (k, ln) in lines.iter().enumerate() {
        let s = ln.trim();
        if s.starts_with('✅') {
            ket_qua = std::iter::once(s.to_string())
                .chain(
                    lines
                        .iter()
                        .skip(k + 1)
                        .take(3)
                        .map(|x| x.trim())
                        .filter(|x| !x.is_empty() && !x.starts_with(['=', '-']))
                        .map(str::to_string),
                )
                .collect();
        }
    }
    let dong_thong_ke: Vec<String> = ket_qua
        .into_iter()
        .skip(1)
        .filter(|d| !d.starts_with('📁') && !d.starts_with('📄'))
        .collect();
    (dong_thong_ke, dong_loi(log))
}

/// thong_bao.message_from_log_line + tien_trinh.summarize_log phần lỗi (như tho::phu::dong_loi của máy thợ).
fn dong_loi(log: &str) -> Vec<String> {
    fn la_loi_py(s: &str) -> bool {
        // PYTHON_ERROR_RE: ^[A-Za-z_][\w.]*(Error|Exception|Exit)\b
        let mut chars = s.chars();
        match chars.next() {
            Some(c) if c.is_ascii_alphabetic() || c == '_' => {}
            _ => return false,
        }
        let than: String = chars.take_while(|c| c.is_alphanumeric() || *c == '_' || *c == '.').collect();
        ["Error", "Exception", "Exit"].iter().any(|duoi| {
            than.strip_suffix(duoi)
                .is_some_and(|dau| !dau.is_empty() && s[1 + than.len()..].chars().next().is_none_or(|c| !c.is_alphanumeric() && c != '_'))
        })
    }
    let loi: Vec<&str> = log
        .split('\n')
        .map(str::trim)
        .filter(|s| s.starts_with('✗') || s.contains("Traceback") || s.starts_with("Error") || la_loi_py(s))
        .collect();
    let mut ra: Vec<String> = Vec::new();
    for s in &loi[loi.len().saturating_sub(3)..] {
        if s.starts_with("Traceback") {
            continue;
        }
        let c = loi::ui_core::doc_ban_do::cau_chuoi(s).unwrap_or_else(|_| "lỗi chương trình — chụp màn hình gửi quản trị".to_string());
        let c = if s.starts_with('✗') { format!("✗ {c}") } else { c };
        if !c.is_empty() && !ra.contains(&c) {
            ra.push(c);
        }
    }
    ra
}

/// ho_so_quet.chuan_duong: chuẩn đường dẫn trong cây tệp; dạng lạ → None (bản Python ném LoiApi — ở đây giao Python
/// trước giao dịch cuối khi đường dẫn kết quả lạ, xem giao_dich_cuoi).
fn chuan_duong(duong: &str) -> Option<String> {
    let p = duong.replace('\\', "/");
    let p = p.trim().trim_matches('/');
    let phan: Vec<&str> = p.split('/').filter(|x| !x.is_empty() && *x != ".").collect();
    if phan.is_empty() || phan.iter().any(|x| *x == ".." || x.contains(':')) || p.contains('\0') {
        return None;
    }
    Some(phan.join("/"))
}

/// tep_dia_ban.ten_xung_dot: `<thư mục>/<stem> (xung đột <yyyymmdd HHMMSS giờ VN>)<suffix>`.
fn ten_xung_dot(duong: &str) -> String {
    let (cha, ten) = duong.rsplit_once('/').unwrap_or(("", duong));
    let (stem, duoi) = match ten.rfind('.') {
        Some(i) if i > 0 && i < ten.len() - 1 => (&ten[..i], &ten[i..]),
        _ => (ten, ""),
    };
    let gio = (chrono::Utc::now().naive_utc() + chrono::TimeDelta::hours(7)).format("%Y%m%d %H%M%S");
    let ten = format!("{stem} (xung đột {gio}){duoi}");
    if cha.is_empty() { ten } else { format!("{cha}/{ten}") }
}

/// fnmatch.fnmatch của Python cho mẫu bo_qua (chữ thường, * ? [..] [!..]) — đủ cho mẫu kế hoạch ('*/raw/*', '*.pid').
fn fnmatch(duong: &str, mau: &str) -> bool {
    fn khop(d: &[char], m: &[char]) -> bool {
        if m.is_empty() {
            return d.is_empty();
        }
        match m[0] {
            '*' => (0..=d.len()).any(|i| khop(&d[i..], &m[1..])),
            '?' => !d.is_empty() && khop(&d[1..], &m[1..]),
            '[' => {
                if d.is_empty() {
                    return false;
                }
                let mut i = 1;
                let phu = m.get(i) == Some(&'!');
                if phu {
                    i += 1;
                }
                let mut trong = false;
                let mut dau = true;
                while i < m.len() && (dau || m[i] != ']') {
                    dau = false;
                    if i + 2 < m.len() && m[i + 1] == '-' && m[i + 2] != ']' {
                        trong |= m[i] <= d[0] && d[0] <= m[i + 2];
                        i += 3;
                    } else {
                        trong |= m[i] == d[0];
                        i += 1;
                    }
                }
                if i >= m.len() {
                    // '[' không đóng: Python coi là ký tự thường
                    return d[0] == '[' && khop(&d[1..], &m[1..]);
                }
                (trong != phu) && khop(&d[1..], &m[i + 1..])
            }
            c => !d.is_empty() && d[0] == c && khop(&d[1..], &m[1..]),
        }
    }
    khop(&duong.chars().collect::<Vec<_>>(), &mau.chars().collect::<Vec<_>>())
}

/// kho_tep.bam_file: (sha256 hex, số byte).
fn bam_file(duong: &Path) -> KqB<(String, i64)> {
    use std::io::Read;
    let mut f = std::fs::File::open(duong).map_err(|_| Hong::Chung)?;
    let mut bam = Sha256::new();
    let mut co: i64 = 0;
    let mut khuc = [0u8; 1 << 20];
    loop {
        let n = f.read(&mut khuc).map_err(|_| Hong::Chung)?;
        if n == 0 {
            break;
        }
        bam.update(&khuc[..n]);
        co += i64::try_from(n).unwrap_or(0);
    }
    Ok((bam.finalize().iter().map(|b| format!("{b:02x}")).collect(), co))
}

/// kho_tep.KhoTep.nhap: file vào kho (đã có cùng cỡ thì dùng lại, không thì chép qua tên tạm cùng thư mục + rename).
fn nhap_kho(goc_kho: &Path, nguon: &Path) -> KqB<(String, i64)> {
    let (sha, co) = bam_file(nguon)?;
    let dich = goc_kho.join(&sha[..2]).join(&sha[2..4]).join(&sha);
    if dich.is_file() && std::fs::metadata(&dich).is_ok_and(|m| i64::try_from(m.len()).unwrap_or(-1) == co) {
        return Ok((sha, co));
    }
    let cha = dich.parent().ok_or(Hong::Chung)?;
    std::fs::create_dir_all(cha).map_err(|_| Hong::Chung)?;
    let tam = cha.join(format!(".tam-{}-{}", std::process::id(), sha));
    std::fs::copy(nguon, &tam).map_err(|_| Hong::Chung)?;
    std::fs::rename(&tam, &dich).map_err(|_| Hong::Chung)?;
    Ok((sha, co))
}

/// buoc_1.cac_tep_ket_qua: file mới/đổi trong phạm vi đẩy của kế hoạch → [(đường dẫn trong địa bàn, file vùng tạm)].
fn cac_tep_ket_qua(goc: &Path, goi: &GoiBuoc) -> KqB<Vec<(String, PathBuf)>> {
    let thu_muc = goc.join(&goi.thu_muc_dia_ban);
    let truoc: HashMap<&str, &str> = goi.truoc.iter().map(|(d, s)| (d.as_str(), s.as_str())).collect();
    let mut ra = Vec::new();
    for tien_to in &goi.day {
        let goc_day = thu_muc.join(tien_to);
        if !goc_day.is_dir() {
            continue;
        }
        let mut cac_tep = Vec::new();
        fn di(duong: &Path, ra: &mut Vec<PathBuf>) {
            let Ok(ds) = std::fs::read_dir(duong) else { return };
            for muc in ds.flatten() {
                let p = muc.path();
                if p.is_dir() {
                    di(&p, ra);
                } else if p.is_file() {
                    ra.push(p);
                }
            }
        }
        di(&goc_day, &mut cac_tep);
        cac_tep.sort();
        for f in cac_tep {
            let ten = f.file_name().map_or_else(String::new, |t| t.to_string_lossy().into_owned());
            let duoi = f.extension().map_or_else(String::new, |t| t.to_string_lossy().to_lowercase());
            if duoi == "tmp" || duoi == "tam" || ten.starts_with("~$") || ten.starts_with('.') {
                continue;
            }
            let duong = f
                .strip_prefix(&thu_muc)
                .map_err(|_| Hong::Chung)?
                .components()
                .map(|c| c.as_os_str().to_string_lossy().into_owned())
                .collect::<Vec<_>>()
                .join("/");
            if goi.bo_qua.iter().any(|m| fnmatch(&duong, m)) {
                continue;
            }
            if truoc.get(duong.as_str()).copied() != Some(bam_file(&f)?.0.as_str()) {
                ra.push((duong, f));
            }
        }
    }
    Ok(ra)
}

/// may_tho.ghi_nhat_ky_truc_tiep(phien, None, …): gia hạn + nối lô dòng nhật ký (dòng `dau` trở đi) vào cột, giữ trần
/// dòng/ký tự như bản Python, không phát sự kiện. Mất việc → MatViec (LoiApi mat_viec của bản Python).
async fn gui_nhat_ky(kn: &mut PgConnection, v: &DaNhan, dau: i64, dong: &[String]) -> KqB<()> {
    let mut gd = kn.begin().await.map_err(|_| Hong::Chung)?;
    let lam = async {
        // viec.gia_han(phien, None, …): _dang_giu khóa dòng việc
        let dong_viec: Option<(String, Option<i64>, i32, Option<Value>)> =
            sqlx::query_as("SELECT trang_thai, thiet_bi_nhan_id, so_lan_nhan, nhat_ky_truc_tiep FROM viec WHERE id = $1 FOR UPDATE")
                .bind(v.id)
                .fetch_optional(&mut *gd)
                .await?;
        let Some((trang_thai, None, lan, cu)) = dong_viec else {
            return Ok::<bool, sqlx::Error>(false);
        };
        if trang_thai != "dang_lam" || lan != v.lan_nhan {
            return Ok(false);
        }
        viec_chung::lui_han(&mut gd, v.id, GIAY_THUE, None, Some(CAU_DANG_CHAY)).await?;
        let cu = cu.filter(Value::is_object).unwrap_or_else(|| json!({}));
        let mut tong = cu.get("tong").and_then(Value::as_i64).unwrap_or(0);
        let mut ds: Vec<String> = cu
            .get("dong")
            .and_then(Value::as_array)
            .map(|a| a.iter().filter_map(|x| x.as_str().map(str::to_string)).collect())
            .unwrap_or_default();
        let mut moi: Vec<String> = dong.iter().map(|d| d.chars().take(TRAN_KY_TU_MOT_DONG).collect()).collect();
        let mut dau = dau;
        if dau <= tong {
            let bo = usize::try_from(tong - dau + 1).unwrap_or(usize::MAX).min(moi.len());
            moi.drain(..bo);
            dau = tong + 1;
        }
        if !moi.is_empty() {
            if dau > tong + 1 {
                ds = vec![format!(
                    "… ({} dòng nhật ký không gửi kịp — máy thợ bỏ bớt khi in quá nhanh)",
                    dau - tong - 1
                )];
            }
            tong = dau + i64::try_from(moi.len()).unwrap_or(0) - 1;
            ds.extend(moi);
            let ds = ds.split_off(ds.len().saturating_sub(TRAN_DONG_NHAT_KY));
            let mut ky_tu: usize = ds.iter().map(|d| d.chars().count()).sum();
            let mut bo = 0;
            while ky_tu > TRAN_KY_TU_NHAT_KY && bo + 1 < ds.len() {
                ky_tu -= ds.get(bo).map_or(0, |d| d.chars().count());
                bo += 1;
            }
            sqlx::query("UPDATE viec SET nhat_ky_truc_tiep = $2 WHERE id = $1")
                .bind(v.id)
                .bind(json!({"tong": tong, "dong": ds.get(bo..).unwrap_or_default()}))
                .execute(&mut *gd)
                .await?;
        }
        Ok(true)
    }
    .await;
    match lam {
        Ok(true) => gd.commit().await.map_err(|_| Hong::Chung),
        Ok(false) => {
            let _ = gd.rollback().await;
            Err(Hong::MatViec)
        }
        Err(_) => {
            let _ = gd.rollback().await;
            Err(Hong::Chung)
        }
    }
}

/// buoc_1.chay_buoc_1: đúng lệnh `lenh_rust.lenh(script, doi_so)` của bản Python, cùng môi trường, thư mục làm việc là
/// gốc dự án; nhật ký gửi dần + gia hạn mỗi NHIP_NHAT_KY giây qua `gui_nhat_ky` (dòng đã bỏ đường dẫn vùng tạm như
/// `sach` của bản Python); hạn HAN_SCRIPT giây thì giết và trả mã 124 kèm câu quá hạn; cờ dừng / mất việc thì giết tiến
/// trình con và trả Dung / MatViec. → (mã thoát, toàn bộ chữ script in ra).
#[allow(clippy::too_many_arguments)]
async fn chay_buoc_1(
    kn: &mut PgConnection,
    v: &DaNhan,
    goc_du_an: &Path,
    goc: &Path,
    goi: &GoiBuoc,
    bo_duong: &[String],
    dung: &mut watch::Receiver<bool>,
) -> KqB<(i32, String)> {
    let python = std::env::var("BANIN_VIEC_PYTHON")
        .ok()
        .filter(|p| !p.is_empty())
        .unwrap_or_else(|| "python3".into());
    let script = goc_du_an.join("scripts").join(&goi.script);
    // lenh_rust.nhi_phan('buoc-1'): như chay_buoc_2 ở buoc_2.rs
    let bat = std::env::var("BANIN_LENH_RUST")
        .unwrap_or_default()
        .replace(',', " ")
        .split_whitespace()
        .any(|x| x == "buoc-1");
    let nhi_phan = if bat {
        let tep = std::env::var("BANIN_LENH_RUST_TEP").unwrap_or_default();
        if Path::new(&tep).is_file() {
            Some(tep)
        } else {
            eprintln!("lam-viec: BANIN_LENH_RUST bật buoc-1 nhưng BANIN_LENH_RUST_TEP không trỏ tới file nào — chạy bản Python");
            None
        }
    } else {
        None
    };
    let thu_muc = goc.join(&goi.thu_muc_dia_ban).to_string_lossy().into_owned();
    let doi_so: Vec<String> = goi.doi_so.iter().map(|a| a.replace("{dia_ban}", &thu_muc)).collect();
    let mut lenh = tokio::process::Command::new(&python);
    lenh.arg("-X").arg("utf8");
    if let Some(nhi_phan) = nhi_phan {
        lenh.arg(goc_du_an.join("scripts").join("lenh_rust.py"))
            .arg(nhi_phan)
            .arg("buoc-1")
            .arg(&script);
    } else {
        lenh.arg(&script);
    }
    lenh.args(&doi_so)
        .current_dir(goc_du_an)
        .env("GTDD_DATA_ROOT", goc)
        .env("GTDD_DIA_BAN", &goi.ma_dia_ban)
        .env("PYTHONIOENCODING", "utf-8")
        .env("KHO_BACKEND", "local")
        .env("PYTHONUNBUFFERED", "1")
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .kill_on_drop(true);
    #[cfg(unix)]
    lenh.process_group(0);
    let mut con = lenh.spawn().map_err(|_| Hong::Chung)?;
    let (ra_out, ra_err) = (con.stdout.take(), con.stderr.take());
    let (tx, mut rx) = tokio::sync::mpsc::unbounded_channel::<String>();
    for ra in [
        ra_out.map(|r| Box::new(r) as Box<dyn tokio::io::AsyncRead + Unpin + Send>),
        ra_err.map(|r| Box::new(r) as Box<dyn tokio::io::AsyncRead + Unpin + Send>),
    ]
    .into_iter()
    .flatten()
    {
        let tx = tx.clone();
        tokio::spawn(async move {
            let mut dong = BufReader::new(ra).lines();
            while let Ok(Some(d)) = dong.next_line().await {
                let _ = tx.send(d);
            }
        });
    }
    drop(tx);
    let sach = |d: &str| {
        let mut d = d.to_string();
        for x in bo_duong {
            d = d.replace(x.as_str(), "");
        }
        d
    };
    let bat_dau = Instant::now();
    let mut tat_ca: Vec<String> = Vec::new();
    let mut da_gui = 0usize;
    loop {
        let xong = tokio::select! {
            ma = con.wait() => Some(ma),
            _ = tokio::time::sleep(Duration::from_secs(NHIP_NHAT_KY)) => None,
            _ = async { let _ = dung.wait_for(|d| *d).await; } => {
                let _ = con.start_kill();
                return Err(Hong::Dung);
            }
        };
        while let Ok(d) = rx.try_recv() {
            tat_ca.push(d);
        }
        if xong.is_none() && bat_dau.elapsed().as_secs() > HAN_SCRIPT {
            let _ = con.start_kill();
            let _ = con.wait().await;
            while let Ok(d) = rx.try_recv() {
                tat_ca.push(d);
            }
            let moi: Vec<String> = tat_ca[da_gui..].iter().map(|d| sach(d)).collect();
            gui_nhat_ky(kn, v, i64::try_from(da_gui).unwrap_or(0) + 1, &moi).await?;
            tat_ca.push(format!("\n✗ Bước 1 chạy quá {} phút — đã dừng.", HAN_SCRIPT / 60));
            return Ok((124, tat_ca.join("\n")));
        }
        let moi: Vec<String> = tat_ca[da_gui..].iter().map(|d| sach(d)).collect();
        gui_nhat_ky(kn, v, i64::try_from(da_gui).unwrap_or(0) + 1, &moi).await?;
        da_gui = tat_ca.len();
        if let Some(ma) = xong {
            // dòng cuối có thể tới sau khi tiến trình thoát: gom nốt
            tokio::time::sleep(Duration::from_millis(50)).await;
            while let Ok(d) = rx.try_recv() {
                tat_ca.push(d);
            }
            if tat_ca.len() > da_gui {
                let moi: Vec<String> = tat_ca[da_gui..].iter().map(|d| sach(d)).collect();
                gui_nhat_ky(kn, v, i64::try_from(da_gui).unwrap_or(0) + 1, &moi).await?;
            }
            let ma = ma.map_err(|_| Hong::Chung)?.code().unwrap_or(-1);
            return Ok((ma, tat_ca.join("\n")));
        }
    }
}

/// ui/core/ban_do.GD1_SHEETS / GD1_RA_SOAT_SHEET / GD1_COT
const GD1_SHEETS: [&str; 6] = [
    "Đất ở - Có chủ",
    "Đất ở - Chưa có chủ",
    "NN - Có chủ",
    "NN - Chưa có chủ",
    "Đất UBND",
    "Đất khác",
];
const GD1_COT: [&str; 10] = [
    "Mã tờ-thửa",
    "Số tờ bản đồ",
    "Số thứ tự thửa đất",
    "Tên chủ",
    "Thông tin chủ",
    "Địa chỉ thửa đất chi tiết",
    "Diện tích",
    "Mã loại đất",
    "Tên loại đất",
    "Ghi chú",
];

fn o_tu(g: &xlsx::GiaTri) -> O {
    match g {
        xlsx::GiaTri::Rong => O::Trong,
        xlsx::GiaTri::Chu(s) => O::Chu(s.clone()),
        xlsx::GiaTri::Nguyen(n) => i64::try_from(*n).map_or_else(|_| O::Thuc(*n as f64), O::Nguyen),
        xlsx::GiaTri::Thuc(x) => O::Thuc(*x),
        xlsx::GiaTri::Dung(b) => O::Bool(*b),
        xlsx::GiaTri::Luc(xlsx::Luc::Ngay(n)) => O::Ngay(format!("{}T00:00:00", n.iso())),
        xlsx::GiaTri::Luc(xlsx::Luc::NgayGio(n)) => O::Ngay(format!("{}T{}", n.ngay.iso(), n.gio)),
        xlsx::GiaTri::Luc(xlsx::Luc::Gio(g)) => O::Gio(g.to_string()),
        xlsx::GiaTri::Luc(xlsx::Luc::Khoang(us)) => O::Chu(us.to_string()),
        xlsx::GiaTri::Loi(s) | xlsx::GiaTri::CongThuc(s) => O::Chu(s.clone()),
        xlsx::GiaTri::DoiTuong => O::Trong,
    }
}

/// ui/core/ban_do.nap_gd1: PHAN_LOAI_DAT.xlsx → [(Mã tờ-thửa, dict chuỗi theo GD1_COT + Sheet nguồn + Lý do rà soát)]
/// giữ thứ tự gặp; khóa lặp giữa sheet giữ dòng đầu. Tiêu đề ở dòng 2 (pandas header=1), dòng trống bỏ.
fn nap_gd1(byte: Vec<u8>) -> Result<Vec<(String, Map<String, Value>)>, ()> {
    let mut wb = So::mo(byte).map_err(|_| ())?;
    let mut ra: Vec<(String, Map<String, Value>)> = Vec::new();
    let mut da_co: HashMap<String, usize> = HashMap::new();
    let doc_sheet = |wb: &mut So, ten: &str| -> Result<Vec<HashMap<String, O>>, ()> {
        let Some(i) = wb.vi_tri(ten) else {
            return Ok(Vec::new());
        };
        let rows = wb.dong_ro(i, 1, true).map_err(|_| ())?;
        let Some((_, sau)) = rows.split_first() else {
            return Ok(Vec::new());
        };
        let Some((tieu_de, than)) = sau.split_first() else {
            return Ok(Vec::new());
        };
        let hdr: Vec<String> = tieu_de.iter().map(|h| chuan_so(&o_tu(h))).collect();
        let mut ds = Vec::new();
        for r in than {
            let o: Vec<O> = r.iter().map(o_tu).collect();
            if o.iter().all(|v| v.trong_hoac_rong()) {
                continue;
            }
            let mut theo: HashMap<String, O> = HashMap::new();
            for (h, v) in hdr.iter().zip(o) {
                theo.insert(h.clone(), v);
            }
            ds.push(theo);
        }
        Ok(ds)
    };
    for sheet in GD1_SHEETS {
        for r in doc_sheet(&mut wb, sheet)? {
            let khoa = r.get("Mã tờ-thửa").map_or_else(String::new, chuan_so);
            if khoa.is_empty() || da_co.contains_key(&khoa) {
                continue;
            }
            let mut rec = Map::new();
            for c in GD1_COT {
                rec.insert(c.to_string(), json!(r.get(c).map_or_else(String::new, chuan_so)));
            }
            rec.insert("Sheet nguồn".into(), json!(sheet));
            rec.insert("Lý do rà soát".into(), json!(""));
            da_co.insert(khoa.clone(), ra.len());
            ra.push((khoa, rec));
        }
    }
    for r in doc_sheet(&mut wb, "Cần rà soát")? {
        let khoa = r.get("Mã tờ-thửa").map_or_else(String::new, chuan_so);
        if let Some(&i) = da_co.get(&khoa) {
            let ly_do = r.get("Lý do").map_or_else(String::new, chuan_so);
            ra[i].1.insert("Lý do rà soát".into(), json!(ly_do));
        }
    }
    Ok(ra)
}

enum KetThuc {
    Xong,
    MatViec,
    Chung,
    Hong(String),
}

/// lich_su.dat_viec: ngữ cảnh lịch sử tu_dong, người = người xếp việc.
async fn dat_lich_su(kn: &mut PgConnection, vd: &ViecDoc) -> Result<(), sqlx::Error> {
    let luot = {
        let mut b = [0u8; 16];
        let _ = getrandom::fill(&mut b);
        b[6] = (b[6] & 0x0f) | 0x40;
        b[8] = (b[8] & 0x3f) | 0x80;
        b.iter().map(|x| format!("{x:02x}")).collect::<String>()
    };
    sqlx::query(
        "SELECT set_config('banin.nguoi_dung_id', $1, true), set_config('banin.email', $2, true),
                set_config('banin.thiet_bi_id', '', true), set_config('banin.nguon', 'tu_dong', true),
                set_config('banin.luot', $3, true), set_config('banin.bo_them', '', true)",
    )
    .bind(vd.nguoi_xep.map_or_else(String::new, |id| id.to_string()))
    .bind(vd.email_xep.clone().unwrap_or_default())
    .bind(luot)
    .execute(&mut *kn)
    .await?;
    Ok(())
}

async fn nhat_ky_va_su_kien(
    kn: &mut PgConnection,
    hanh_dong: &str,
    doi_tuong: &str,
    dia_ban_id: i64,
    sau: &Value,
    su_kien: &Value,
) -> Result<(), sqlx::Error> {
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES (NULL, NULL, $1, $2, $3, $4, 'null'::jsonb, $5)",
    )
    .bind(dia_ban_id)
    .bind(hanh_dong)
    .bind(doi_tuong)
    .bind(dia_ban_id.to_string())
    .bind(sau)
    .execute(&mut *kn)
    .await?;
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(KHOA_SU_KIEN)
        .execute(&mut *kn)
        .await?;
    sqlx::query("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) VALUES ($1, 'sua', $2, $3, $4)")
        .bind(dia_ban_id)
        .bind(doi_tuong)
        .bind(dia_ban_id.to_string())
        .bind(su_kien)
        .execute(&mut *kn)
        .await?;
    Ok(())
}

/// may_tho.ghi_phan_loai_sau_buoc_1 trong giao dịch cuối: đọc PHAN_LOAI_DAT.xlsx của phiên từ kho, thay phần của TDP
/// trong phan_loai_thua (TDP khác + quy_chu giữ nguyên), hậu kiểm, nhật ký/sự kiện tho_buoc_1. Không đọc được file →
/// {'loi': câu} (việc vẫn xong). Lỗi CSDL nổi lên như bản Python.
async fn ghi_phan_loai(kn: &mut PgConnection, v: &DaNhan, vd: &ViecDoc, goc_kho: &Path, dot: &str) -> Result<Value, sqlx::Error> {
    let thu_muc = format!("dot/{dot}/phan_loai/");
    let tep: Option<String> =
        sqlx::query_scalar("SELECT t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND d.duong = $2")
            .bind(vd.dia_ban_id)
            .bind(format!("{thu_muc}{PHAN_LOAI_FILE}"))
            .fetch_optional(&mut *kn)
            .await?;
    let Some(sha) = tep else {
        return Ok(json!({"loi": "Máy chủ không có danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi."}));
    };
    let duong_kho = if sha.len() == 64 {
        goc_kho.join(&sha[..2]).join(&sha[2..4]).join(&sha)
    } else {
        PathBuf::new()
    };
    let dong = std::fs::read(&duong_kho).ok().and_then(|b| nap_gd1(b).ok());
    let Some(dong) = dong else {
        eprintln!("lam-viec: việc {}: không đọc được danh sách phân loại phiên {dot}", v.id);
        return Ok(json!({"loi": "Không đọc được danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi."}));
    };
    // TDP từ phan_loai.json (paths.tdp_tu_log), không có thì tham_so.tdp
    let mut tdp = String::new();
    let log_sha: Option<String> =
        sqlx::query_scalar("SELECT t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND d.duong = $2")
            .bind(vd.dia_ban_id)
            .bind(format!("{thu_muc}phan_loai.json"))
            .fetch_optional(&mut *kn)
            .await?;
    if let Some(sha) = log_sha.filter(|s| s.len() == 64) {
        let p = goc_kho.join(&sha[..2]).join(&sha[2..4]).join(&sha);
        if let Ok(text) = std::fs::read_to_string(p)
            && let Ok(log) = serde_json::from_str::<Value>(&text)
        {
            if let Some(t) = log.get("tdp").and_then(Value::as_str).filter(|t| !t.is_empty()) {
                tdp = loi::chu::nfc(t).split_whitespace().collect::<Vec<_>>().join(" ");
            } else if let Some(file) = log
                .get("doc_file")
                .and_then(Value::as_array)
                .and_then(|a| a.first())
                .and_then(|f| f.get("file"))
                .and_then(Value::as_str)
            {
                tdp = crate::tuyen::buoc_1::tdp_tu_ten_file(file).unwrap_or_default();
            }
        }
    }
    if tdp.is_empty() {
        tdp = vd.tham_so.get("tdp").and_then(Value::as_str).unwrap_or_default().to_string();
    }
    sqlx::query("SELECT pg_advisory_xact_lock(hashtext($1))")
        .bind(format!("phan_loai:{}", vd.dia_ban_id))
        .execute(&mut *kn)
        .await?;
    // TDP khác giữ nguyên (thứ tự thu_tu_tdp, id), phiên này đứng đầu
    let cu = sqlx::query("SELECT tdp, phien, ma_to_thua, gia_tri FROM phan_loai_thua WHERE dia_ban_id = $1 ORDER BY thu_tu_tdp, id")
        .bind(vd.dia_ban_id)
        .fetch_all(&mut *kn)
        .await?;
    let mut cac_tdp: Vec<(String, String, Vec<(String, Value)>)> = vec![(
        tdp.clone(),
        dot.to_string(),
        dong.into_iter().map(|(ma, rec)| (ma, Value::Object(rec))).collect(),
    )];
    let so_thua = cac_tdp[0].2.len();
    for r in cu {
        let (t, phien, ma, gt): (String, String, String, Value) = (
            r.try_get("tdp")?,
            r.try_get("phien")?,
            r.try_get("ma_to_thua")?,
            r.try_get("gia_tri")?,
        );
        if loi::chu::chuan_tdp(&t) == loi::chu::chuan_tdp(&tdp) {
            continue;
        }
        match cac_tdp.iter_mut().find(|(x, _, _)| *x == t) {
            Some((_, _, ds)) => ds.push((ma, gt)),
            None => cac_tdp.push((t, phien, vec![(ma, gt)])),
        }
    }
    let quy_chu: Vec<(String, Value)> = sqlx::query_as("SELECT ma_to_thua, gia_tri FROM quy_chu_thua WHERE dia_ban_id = $1")
        .bind(vd.dia_ban_id)
        .fetch_all(&mut *kn)
        .await?;
    // ban_do.ap_phan_loai: thay cả hai bảng
    sqlx::query("DELETE FROM phan_loai_thua WHERE dia_ban_id = $1")
        .bind(vd.dia_ban_id)
        .execute(&mut *kn)
        .await?;
    sqlx::query("DELETE FROM quy_chu_thua WHERE dia_ban_id = $1")
        .bind(vd.dia_ban_id)
        .execute(&mut *kn)
        .await?;
    let (mut tdp_ds, mut thu_tu_ds, mut phien_ds, mut ma_ds, mut gt_ds) = (vec![], vec![], vec![], vec![], vec![]);
    for (i, (t, phien, ds)) in cac_tdp.iter().enumerate() {
        for (ma, gt) in ds {
            tdp_ds.push(t.clone());
            thu_tu_ds.push(i32::try_from(i).unwrap_or(i32::MAX));
            phien_ds.push(phien.clone());
            ma_ds.push(ma.clone());
            gt_ds.push(gt.to_string());
        }
    }
    for dau in (0..ma_ds.len()).step_by(2000) {
        let cuoi = (dau + 2000).min(ma_ds.len());
        sqlx::query(
            "INSERT INTO phan_loai_thua (dia_ban_id, tdp, thu_tu_tdp, phien, ma_to_thua, gia_tri)
             SELECT $1, t, n, p, m, g::jsonb FROM unnest($2::text[], $3::int4[], $4::text[], $5::text[], $6::text[])
                    WITH ORDINALITY AS x(t, n, p, m, g, i) ORDER BY i",
        )
        .bind(vd.dia_ban_id)
        .bind(&tdp_ds[dau..cuoi])
        .bind(&thu_tu_ds[dau..cuoi])
        .bind(&phien_ds[dau..cuoi])
        .bind(&ma_ds[dau..cuoi])
        .bind(&gt_ds[dau..cuoi])
        .execute(&mut *kn)
        .await?;
    }
    let (qc_ma, qc_gt): (Vec<String>, Vec<String>) = quy_chu.into_iter().map(|(ma, gt)| (ma, gt.to_string())).unzip();
    for dau in (0..qc_ma.len()).step_by(2000) {
        let cuoi = (dau + 2000).min(qc_ma.len());
        sqlx::query(
            "INSERT INTO quy_chu_thua (dia_ban_id, ma_to_thua, gia_tri)
             SELECT $1, m, g::jsonb FROM unnest($2::text[], $3::text[]) WITH ORDINALITY AS x(m, g, i) ORDER BY i",
        )
        .bind(vd.dia_ban_id)
        .bind(&qc_ma[dau..cuoi])
        .bind(&qc_gt[dau..cuoi])
        .execute(&mut *kn)
        .await?;
    }
    let canh_bao = crate::tuyen_ghi::nhap_hau_kiem::canh_bao_nham_so_thua(kn, vd.dia_ban_id, None)
        .await
        .map_err(|_| sqlx::Error::RowNotFound)?;
    let kq = json!({
        "so_thua": so_thua, "tdp": tdp, "phien": dot, "canh_bao_nham_so_thua": canh_bao.json(),
    });
    // ban_do.bao_doi(phien, ai=None, db, 'tho_buoc_1', tom_tat)
    let mut tom = json!({"phan_loai": {"so_thua": so_thua, "tdp": tdp, "phien": dot}, "viec_id": v.id});
    if canh_bao.so > 0 {
        tom["canh_bao_nham_so_thua"] = canh_bao.json();
    }
    let mut su_kien = json!({"hanh_dong": "tho_buoc_1"});
    if let (Some(a), Some(b)) = (su_kien.as_object_mut(), tom.as_object()) {
        for (k, x) in b {
            a.insert(k.clone(), x.clone());
        }
    }
    nhat_ky_va_su_kien(kn, "tho_buoc_1", "ban_do", vd.dia_ban_id, &tom, &su_kien).await?;
    Ok(kq)
}

/// may_tho.xep_buoc_2_sau_buoc_1 + xep_day_len_sau_buoc_1 trong giao dịch cuối.
async fn xep_sau_buoc_1(
    kn: &mut PgConnection,
    v: &DaNhan,
    vd: &ViecDoc,
    dot: &str,
    tom: &mut Map<String, Value>,
) -> Result<(), sqlx::Error> {
    // Bước 2: phiên có danh sách phân loại trong cây tệp mới xếp
    let co_nguon: Option<i64> = sqlx::query_scalar("SELECT d.id FROM tep_dia_ban d WHERE d.dia_ban_id = $1 AND d.duong = $2")
        .bind(vd.dia_ban_id)
        .bind(format!("dot/{dot}/phan_loai/{PHAN_LOAI_FILE}"))
        .fetch_optional(&mut *kn)
        .await?;
    if co_nguon.is_some() {
        let cho: Option<i64> = sqlx::query_scalar(
            "SELECT id FROM viec WHERE dia_ban_id = $1 AND loai = 'buoc_2' AND trang_thai = 'cho'
              AND tham_so ->> 'dot' = $2 ORDER BY id LIMIT 1",
        )
        .bind(vd.dia_ban_id)
        .bind(dot)
        .fetch_optional(&mut *kn)
        .await?;
        let (id, moi) = match cho {
            Some(id) => (id, false),
            None => {
                let tham_so = json!({"dot": dot}).to_string();
                let id = viec_chung::tao(&mut NenViec(kn), vd.nguoi_xep, vd.dia_ban_id, "buoc_2", &tham_so, None, None, None)
                    .await?
                    .unwrap_or(0);
                // nhat_ky.ghi 'them' 'viec' như xep_buoc_2_sau_buoc_1
                sqlx::query(
                    "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
                     VALUES (NULL, NULL, $1, 'them', 'viec', $2, 'null'::jsonb, $3)",
                )
                .bind(vd.dia_ban_id)
                .bind(id.to_string())
                .bind(json!({"loai": "buoc_2", "tham_so": {"dot": dot}, "sau_viec": v.id}))
                .execute(&mut *kn)
                .await?;
                (id, true)
            }
        };
        tom.insert("buoc_2".into(), json!({"viec_id": id, "moi": moi}));
    }
    // Đẩy dữ liệu: máy thợ nhận day_len + có dữ liệu địa bàn + còn hoạt động (may_tho_day_len)
    let ma: Option<String> = sqlx::query_scalar("SELECT ma FROM dia_ban WHERE id = $1")
        .bind(vd.dia_ban_id)
        .fetch_optional(&mut *kn)
        .await?;
    if let Some(ma) = ma {
        let cac_may = sqlx::query(
            "SELECT id, thong_tin FROM thiet_bi WHERE loai = 'tho' AND thu_hoi_luc IS NULL
              AND dung_cuoi_luc >= now() - interval '10 minutes' ORDER BY dung_cuoi_luc DESC, id DESC",
        )
        .fetch_all(&mut *kn)
        .await?;
        let tb = cac_may.iter().find_map(|r| {
            let tt: Option<Value> = r.try_get("thong_tin").ok()?;
            let tt = tt?;
            let nhan = tt
                .get("loai")
                .and_then(Value::as_array)
                .is_some_and(|a| a.iter().any(|x| x == "day_len"));
            let co_du_lieu = tt
                .get("dia_ban")
                .and_then(Value::as_array)
                .is_some_and(|a| a.iter().any(|x| x == &ma));
            (nhan && co_du_lieu).then(|| r.try_get::<i64, _>("id").ok()).flatten()
        });
        if let Some(tb) = tb {
            let tham_so = json!({"ma": ma, "may_tho": tb, "tu_dong": true, "bo_qua_ban_do": true});
            match viec_chung::tao(
                &mut NenViec(kn),
                vd.nguoi_xep,
                vd.dia_ban_id,
                "day_len",
                &tham_so.to_string(),
                None,
                Some("day_len"),
                None,
            )
            .await?
            {
                Ok(id) => {
                    sqlx::query(
                        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
                         VALUES (NULL, NULL, $1, 'them', 'viec', $2, 'null'::jsonb, $3)",
                    )
                    .bind(vd.dia_ban_id)
                    .bind(id.to_string())
                    .bind(json!({"loai": "day_len", "tham_so": tham_so, "sau_viec": v.id}))
                    .execute(&mut *kn)
                    .await?;
                    tom.insert("day_len".into(), json!({"viec_id": id, "moi": true}));
                }
                Err(()) => {
                    let hien: Option<i64> = sqlx::query_scalar(
                        "SELECT id FROM viec WHERE dia_ban_id = $1 AND khoa_trung = 'day_len'
                          AND trang_thai IN ('cho', 'dang_lam') ORDER BY id LIMIT 1",
                    )
                    .bind(vd.dia_ban_id)
                    .fetch_optional(&mut *kn)
                    .await?;
                    if let Some(id) = hien {
                        tom.insert("day_len".into(), json!({"viec_id": id, "moi": false}));
                    }
                }
            }
        }
    }
    Ok(())
}

/// Giao dịch cuối = may_tho.ap_ket_qua_tep(phien, None, …) + lich_su.dat_viec trước đó như buoc_1.lam.
#[allow(clippy::too_many_arguments)]
async fn giao_dich_cuoi(
    kn: &mut PgConnection,
    v: &DaNhan,
    vd: &ViecDoc,
    goc_kho: &Path,
    cac_tep: &[(String, String, i64, Option<String>)],
    ket_qua: &Map<String, Value>,
) -> KetThuc {
    let mut gd = match kn.begin().await {
        Ok(gd) => gd,
        Err(_) => return KetThuc::Chung,
    };
    let lam = async {
        dat_lich_su(&mut gd, vd).await?;
        // viec._dang_giu(phien, None, …)
        let dong_viec: Option<(String, Option<i64>, i32)> =
            sqlx::query_as("SELECT trang_thai, thiet_bi_nhan_id, so_lan_nhan FROM viec WHERE id = $1 FOR UPDATE")
                .bind(v.id)
                .fetch_optional(&mut *gd)
                .await?;
        match dong_viec {
            Some((tt, None, lan)) if tt == "dang_lam" && lan == v.lan_nhan => {}
            _ => return Ok::<bool, sqlx::Error>(false),
        }
        // tep_dia_ban.ghi_ket_qua
        let (mut them, mut thay, mut giu) = (0i64, 0i64, 0i64);
        let mut xung_dot: Vec<String> = Vec::new();
        let mut tep_ds: Vec<String> = Vec::new();
        for (duong, sha, co, truoc) in cac_tep {
            let duong = chuan_duong(duong).unwrap_or_else(|| duong.clone());
            tep_ds.push(duong.clone());
            let hien: Option<String> = sqlx::query_scalar(
                "SELECT t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND d.duong = $2",
            )
            .bind(vd.dia_ban_id)
            .bind(&duong)
            .fetch_optional(&mut *gd)
            .await?;
            let mut duong = duong;
            if hien.as_ref() != truoc.as_ref() && hien.as_ref() != Some(sha) {
                duong = ten_xung_dot(&duong);
                xung_dot.push(duong.clone());
            }
            // ho_so_quet.tep_id + tep_dia_ban.ghi một file
            let tep_id: i64 = match sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
                .bind(sha)
                .fetch_optional(&mut *gd)
                .await?
            {
                Some(id) => id,
                None => {
                    sqlx::query_scalar("INSERT INTO tep (sha256, co) VALUES ($1, $2) RETURNING id")
                        .bind(sha)
                        .bind(co)
                        .fetch_one(&mut *gd)
                        .await?
                }
            };
            let cu: Option<(i64, i64)> =
                sqlx::query_as("SELECT id, tep_id FROM tep_dia_ban WHERE dia_ban_id = $1 AND duong = $2 FOR UPDATE")
                    .bind(vd.dia_ban_id)
                    .bind(&duong)
                    .fetch_optional(&mut *gd)
                    .await?;
            match cu {
                None => {
                    sqlx::query("INSERT INTO tep_dia_ban (dia_ban_id, duong, tep_id, nguoi_sua_id, viec_id) VALUES ($1, $2, $3, NULL, $4)")
                        .bind(vd.dia_ban_id)
                        .bind(&duong)
                        .bind(tep_id)
                        .bind(v.id)
                        .execute(&mut *gd)
                        .await?;
                    them += 1;
                }
                Some((id, tep_cu)) if tep_cu != tep_id => {
                    sqlx::query(
                        "UPDATE tep_dia_ban SET tep_id = $2, phien_ban = phien_ban + 1, nguoi_sua_id = NULL,
                                viec_id = $3, sua_luc = now() WHERE id = $1",
                    )
                    .bind(id)
                    .bind(tep_id)
                    .bind(v.id)
                    .execute(&mut *gd)
                    .await?;
                    thay += 1;
                }
                Some(_) => giu += 1,
            }
        }
        tep_ds.sort();
        let mut tom = Map::new();
        tom.insert("them".into(), json!(them));
        tom.insert("thay".into(), json!(thay));
        tom.insert("giu".into(), json!(giu));
        tom.insert("xung_dot".into(), json!(xung_dot));
        tom.insert("tep".into(), json!(tep_ds));
        if !cac_tep.is_empty() {
            let sau = json!({"viec_id": v.id, "them": them, "thay": thay, "giu": giu,
                             "xung_dot": tom["xung_dot"], "tep": tom["tep"]});
            nhat_ky_va_su_kien(&mut gd, "tho_tep", "dia_ban", vd.dia_ban_id, &sau, &sau).await?;
        }
        // tom_tat_nhat_ky vào tom (khóa chưa có trong ket_qua)
        let (dong_thong_ke, dong_loi) = tom_tat_nhat_ky(ket_qua.get("nhat_ky").and_then(Value::as_str).unwrap_or_default());
        if !ket_qua.contains_key("dong_thong_ke") {
            tom.insert("dong_thong_ke".into(), json!(dong_thong_ke));
        }
        if !ket_qua.contains_key("dong_loi") {
            tom.insert("dong_loi".into(), json!(dong_loi));
        }
        let kieu = vd.tham_so.get("kieu").and_then(Value::as_str).unwrap_or_default();
        let ma_thoat = ket_qua.get("ma_thoat").and_then(Value::as_i64).unwrap_or(0);
        if kieu == "phan_loai" && ma_thoat == 0 {
            let dot = vd.tham_so.get("dot").and_then(Value::as_str).unwrap_or_default().to_string();
            let phan_loai = ghi_phan_loai(&mut gd, v, vd, goc_kho, &dot).await?;
            tom.insert("phan_loai".into(), phan_loai);
            xep_sau_buoc_1(&mut gd, v, vd, &dot, &mut tom).await?;
        }
        // viec.xong: {**ket_qua, **tom}
        let mut kq = ket_qua.clone();
        for (k, x) in tom {
            kq.insert(k, x);
        }
        let con_giu = viec_chung::xong_ket_qua(&mut NenViec(&mut gd), v.id, v.lan_nhan, &Value::Object(kq).to_string())
            .await?
            .is_some();
        Ok(con_giu)
    }
    .await;
    match lam {
        Ok(true) => match gd.commit().await {
            Ok(()) => KetThuc::Xong,
            Err(e) => KetThuc::Hong(format!("việc {}: giao dịch cuối hỏng: {}", v.id, super::loai_loi(&e))),
        },
        Ok(false) => {
            let _ = gd.rollback().await;
            KetThuc::MatViec
        }
        Err(_) => {
            let _ = gd.rollback().await;
            KetThuc::Chung
        }
    }
}

/// Giao dịch báo lỗi việc (viec.bao_loi không thử lại) như cuối buoc_1.lam; ket_qua chỉ ghi khi có.
async fn bao_loi(kn: &mut PgConnection, v: &DaNhan, cau: &str, ket_qua: Option<&Value>) -> Kq<KqThan> {
    let hong = |e: sqlx::Error| Thoat::Hong(format!("việc {}: báo lỗi hỏng: {}", v.id, super::loai_loi(&e)));
    let mut gd = kn.begin().await.map_err(hong)?;
    let ket_qua = ket_qua.map(Value::to_string);
    let con_giu = viec_chung::bao_loi_ket_thuc(&mut NenViec(&mut gd), v.id, v.lan_nhan, cau, ket_qua.as_deref())
        .await
        .map_err(hong)?;
    gd.commit().await.map_err(hong)?;
    Ok(if con_giu { KqThan::Loi } else { KqThan::MatViec })
}

struct VungXoa(PathBuf);

impl Drop for VungXoa {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Thân việc `buoc_1` (buoc_1.lam) cho vòng nhận việc bản Rust.
pub(super) async fn lam(kn: &mut PgConnection, v: &DaNhan, dung: &mut watch::Receiver<bool>) -> Kq<KqThan> {
    let Some(goc_kho) = super::lam_viec::goc_kho() else {
        return Ok(KqThan::GiaoPython("thiếu TRUNG_TAM_KHO_TEP".into()));
    };
    let goc_du_an = match std::env::current_dir() {
        Ok(d) if d.join("scripts").join("1_process_land_data.py").is_file() => d,
        _ => {
            return Ok(KqThan::GiaoPython(
                "không thấy scripts/1_process_land_data.py ở thư mục đang chạy".into(),
            ));
        }
    };
    match lam_trong(kn, v, dung, &goc_kho, &goc_du_an).await {
        Ok(kq) => Ok(kq),
        Err(LamHong::Thoat(t)) => Err(t),
        Err(LamHong::Hong(Hong::Giao(vi))) => Ok(KqThan::GiaoPython(vi)),
        Err(LamHong::Hong(Hong::Dung)) => Ok(KqThan::Dung),
        Err(LamHong::Hong(Hong::MatViec)) => Ok(KqThan::MatViec),
        Err(LamHong::Hong(Hong::KhongChay(cau, log))) => {
            let ket_qua = (!log.is_empty()).then(|| json!({"nhat_ky": log}));
            bao_loi(kn, v, &cau, ket_qua.as_ref()).await
        }
        Err(LamHong::Hong(Hong::Chung)) => {
            eprintln!("lam-viec: lỗi khi làm việc buoc_1 {}", v.id);
            bao_loi(kn, v, CAU_CHUNG, None).await
        }
    }
}

enum LamHong {
    Hong(Hong),
    Thoat(Thoat),
}

impl From<Hong> for LamHong {
    fn from(h: Hong) -> Self {
        LamHong::Hong(h)
    }
}

async fn lam_trong(
    kn: &mut PgConnection,
    v: &DaNhan,
    dung: &mut watch::Receiver<bool>,
    goc_kho: &Path,
    goc_du_an: &Path,
) -> Result<KqThan, LamHong> {
    let dong = sqlx::query(
        "SELECT v.dia_ban_id, v.tham_so, v.tham_so::text AS tham_so_text, v.nguoi_tao_id,
                (SELECT email FROM nguoi_dung WHERE id = v.nguoi_tao_id) AS email_xep
           FROM viec v WHERE v.id = $1",
    )
    .bind(v.id)
    .fetch_optional(&mut *kn)
    .await
    .map_err(|_| Hong::Chung)?;
    let Some(dong) = dong else {
        return Ok(KqThan::MatViec);
    };
    let vd = ViecDoc {
        dia_ban_id: dong.try_get("dia_ban_id").map_err(|_| Hong::Chung)?,
        tham_so: dong.try_get("tham_so").map_err(|_| Hong::Chung)?,
        tham_so_text: dong.try_get("tham_so_text").map_err(|_| Hong::Chung)?,
        nguoi_xep: dong.try_get("nguoi_tao_id").map_err(|_| Hong::Chung)?,
        email_xep: dong.try_get("email_xep").map_err(|_| Hong::Chung)?,
    };
    // vùng tạm (tempfile.TemporaryDirectory(prefix='banin_buoc1_'))
    let mut b = [0u8; 6];
    let _ = getrandom::fill(&mut b);
    let hau: String = b.iter().map(|x| format!("{x:02x}")).collect();
    let goc = std::env::temp_dir().join(format!("banin_buoc1_{}_{hau}", std::process::id()));
    std::fs::create_dir_all(&goc).map_err(|_| Hong::Chung)?;
    let _vung_xoa = VungXoa(goc.clone());
    // dung_vung_tam: gói kế hoạch trong một giao dịch rồi rollback (nhả kết nối lúc script chạy như bản Python)
    let goi = {
        let mut gd = kn.begin().await.map_err(|_| Hong::Chung)?;
        let kq = dung_goi_buoc_viec(&mut gd, v.id, vd.dia_ban_id, &vd.tham_so_text, &goc).await;
        let _ = gd.rollback().await;
        match kq {
            Ok(goi) => goi,
            Err(crate::loi_api::Loi::Nhuong(vi)) => return Err(Hong::Giao(vi.to_string()).into()),
            Err(_) => return Err(Hong::Chung.into()),
        }
    };
    // chép các tệp của kế hoạch từ kho vào vùng tạm (kho.mo + copyfile)
    for (duong, sha, _co) in &goi.tep {
        if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
            return Err(giao::<()>("sha256 tệp kế hoạch dạng lạ").unwrap_err().into());
        }
        let nguon = goc_kho.join(&sha[..2]).join(&sha[2..4]).join(sha);
        if !nguon.is_file() {
            if crate::cau_hinh::lay("TRUNG_TAM_KHO_DRIVE_TOKEN").is_some() {
                return Err(Hong::Giao("tệp kế hoạch đã rời bộ đệm, máy chủ nối Drive".into()).into());
            }
            let ten = Path::new(duong)
                .file_name()
                .map_or_else(|| duong.clone(), |t| t.to_string_lossy().into_owned());
            return Err(Hong::KhongChay(
                format!("Máy chủ thiếu tệp {ten} của địa bàn — đưa file đó lên lại rồi chạy lại Bước 1."),
                String::new(),
            )
            .into());
        }
        if let Ok(md) = std::fs::metadata(&nguon)
            && let Ok(sua) = md.modified()
            && SystemTime::now().duration_since(sua).is_ok_and(|d| d.as_secs() > CHAM_LAI_GIAY)
            && let Ok(f) = std::fs::File::options().write(true).open(&nguon)
        {
            let _ = f.set_modified(SystemTime::now());
        }
        let dich = goc.join(duong);
        if let Some(cha) = dich.parent() {
            std::fs::create_dir_all(cha).map_err(|_| Hong::Chung)?;
        }
        std::fs::copy(&nguon, &dich).map_err(|_| Hong::Chung)?;
    }
    if *dung.borrow() {
        return Err(Hong::Dung.into());
    }
    // bo: đường dẫn vùng tạm bị bỏ khỏi nhật ký (sach của bản Python)
    let mut bo_duong: Vec<String> = Vec::new();
    for duong in [goc.join(&goi.thu_muc_dia_ban), goc.clone()] {
        for x in [duong.to_string_lossy().into_owned(), duong.to_string_lossy().replace('\\', "/")] {
            for y in [format!("{x}\\"), format!("{x}/"), x] {
                if !bo_duong.contains(&y) {
                    bo_duong.push(y);
                }
            }
        }
    }
    gui_nhat_ky(kn, v, 1, &[]).await?;
    let bat_dau = Instant::now();
    let (ma, log) = chay_buoc_1(kn, v, goc_du_an, &goc, &goi, &bo_duong, dung).await?;
    let sach = |d: &str| {
        let mut d = d.to_string();
        for x in &bo_duong {
            d = d.replace(x.as_str(), "");
        }
        d
    };
    let log_sach_full = sach(&log);
    let log_gon: String = {
        let n = log_sach_full.chars().count();
        log_sach_full.chars().skip(n.saturating_sub(GIU_NHAT_KY)).collect()
    };
    let ket_qua_tep = cac_tep_ket_qua(&goc, &goi)?;
    if ma != 0 && ket_qua_tep.is_empty() {
        let cau = cau_loi(&log, &goc);
        let ket_qua = json!({
            "nhat_ky": log_gon, "ma_thoat": ma, "dong_loi": tom_tat_nhat_ky(&log_gon).1,
        });
        return bao_loi(kn, v, &cau, Some(&ket_qua)).await.map_err(LamHong::Thoat);
    }
    let truoc: HashMap<&str, &str> = goi.truoc.iter().map(|(d, s)| (d.as_str(), s.as_str())).collect();
    let mut cac_tep = Vec::new();
    for (duong, f) in &ket_qua_tep {
        let (sha, co) = nhap_kho(goc_kho, f)?;
        cac_tep.push((duong.clone(), sha, co, truoc.get(duong.as_str()).map(|s| s.to_string())));
    }
    if *dung.borrow() {
        return Err(Hong::Dung.into());
    }
    let mut ket_qua = Map::new();
    ket_qua.insert("ma_thoat".into(), json!(ma));
    ket_qua.insert("canh_bao".into(), json!(if ma != 0 { cau_loi(&log, &goc) } else { String::new() }));
    ket_qua.insert("nhat_ky".into(), json!(log_gon));
    ket_qua.insert("giay".into(), json!(bat_dau.elapsed().as_secs()));
    match giao_dich_cuoi(kn, v, &vd, goc_kho, &cac_tep, &ket_qua).await {
        KetThuc::Xong => Ok(KqThan::Xong),
        KetThuc::MatViec => Ok(KqThan::MatViec),
        KetThuc::Chung => Err(Hong::Chung.into()),
        KetThuc::Hong(cau) => Err(LamHong::Thoat(Thoat::Hong(cau))),
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn cau_loi_buoc_1() {
        let goc = Path::new("/tmp/banin_buoc1_x");
        assert_eq!(
            cau_loi("BƯỚC 1\n✗ Thiếu file TDP (/tmp/banin_buoc1_x/data)", goc),
            "Thiếu file TDP (/data)"
        );
        assert_eq!(
            cau_loi("không có dòng lỗi", goc),
            "Bước 1 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc."
        );
    }

    #[test]
    fn tom_tat_nhat_ky_buoc_1() {
        let log = "chạy\n✅ HOÀN THÀNH\n• 10 thửa\n📁 /tmp/x\n✗ một lỗi\n";
        let (thong_ke, loi) = tom_tat_nhat_ky(log);
        assert_eq!(thong_ke, vec!["• 10 thửa".to_string(), "✗ một lỗi".to_string()]);
        assert_eq!(loi, vec!["✗ một lỗi".to_string()]);
        assert_eq!(tom_tat_nhat_ky(""), (Vec::<String>::new(), Vec::<String>::new()));
    }

    #[test]
    fn fnmatch_bo_qua() {
        assert!(fnmatch("dot/p1/phan_loai/raw/a.json", "*/raw/*"));
        assert!(fnmatch("dot/p1/phan_loai/a.pid", "*.pid"));
        assert!(!fnmatch("dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx", "*.pid"));
        assert!(fnmatch("a1b", "a?b"));
        assert!(fnmatch("ab", "a[b]"));
        assert!(!fnmatch("ac", "a[!b]") == false);
    }
}
