//! Cấu hình như `trung_tam/cau_hinh.py`: biến môi trường trước, rồi file `.secrets/trung_tam.env`. Biến riêng của cửa là `BANIN_CUA_*`.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use std::time::Duration;

use hyper::http::uri::Authority;
use sqlx::postgres::PgConnectOptions;

/// Bảo mật chặt #1034 (khớp `trung_tam/cau_hinh.py`): chỉ tên miền Bá Nin, localhost dev và nguồn gốc Tauri của app.
const NGUON_GOC_APP: [&str; 6] = [
    "https://banin.id.vn",
    "http://127.0.0.1:8501",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://tauri.localhost",
    "tauri://localhost",
];

/// Nguồn gốc CORS được phép (#1034): như `cau_hinh.nguon_goc_duoc_phep` của bản Python.
fn nguon_goc_duoc_phep(x: &str) -> bool {
    if x == "http://tauri.localhost" || x == "tauri://localhost" {
        return true;
    }
    let Some((scheme, may)) = x.split_once("://") else {
        return false;
    };
    if scheme != "http" && scheme != "https" {
        return false;
    }
    // máy[:cổng] thuần: không đường dẫn/truy vấn/thông tin người dùng
    let ten = may.split(':').next().unwrap_or_default();
    if ten.is_empty()
        || may.contains(['/', '?', '#', '@'])
        || may
            .split_once(':')
            .is_some_and(|(_, cong)| cong.is_empty() || !cong.bytes().all(|b| b.is_ascii_digit()))
    {
        return false;
    }
    if ten == "localhost" || ten == "127.0.0.1" {
        return true;
    }
    scheme == "https" && (ten == "banin.id.vn" || ten.ends_with(".banin.id.vn"))
}

pub const CACH_DUNG: &str =
    "banin-may-chu [--dia-chi 127.0.0.1] [--cong 8600] [--python http://127.0.0.1:8601] [--bat-python \"<lệnh có {cong_sau}>\"]";

pub struct CauHinh {
    pub nghe: SocketAddr,
    /// Máy chủ Python đứng sau.
    pub python: Authority,
    pub db_url: String,
    pub ban_toi_thieu: i64,
    pub han_phien_web_gio: i32,
    /// TRUNG_TAM_HAN_PHIEN_NGAY: hạn phiên app (ngày, từ lúc đăng nhập) — tuyến đăng nhập (tuyen_ghi/dang_nhap_vao.rs).
    pub han_phien_ngay: i32,
    /// cau_hinh.google_client_ids: client ID được nhận ID token (TRUNG_TAM_GOOGLE_CLIENT_IDS, không có thì client_id của
    /// `.secrets/google_client.json`) + client web — `aud` của POST /api/v1/dang-nhap/google.
    pub google_client_ids: Vec<String>,
    pub nguon_goc: Vec<String>,
    pub google_web_client_id: String,
    /// Máy chủ nối Google Drive (TRUNG_TAM_KHO_DRIVE_TOKEN đặt): trang có nút Google Sheet.
    pub co_drive: bool,
    /// File token Drive của tài khoản kho (TRUNG_TAM_KHO_DRIVE_TOKEN) — tuyến Google Sheet / chia sẻ (tuyen_ghi/google_sheet.rs) đọc mỗi lần
    /// gọi như `kho_drive.tao_drive`.
    pub kho_drive_token: Option<PathBuf>,
    /// Thư mục kho tệp (TRUNG_TAM_KHO_TEP, trung_tam/kho_tep.py) — tuyến nhận ảnh ghi vào đây; không đặt thì Python trả 503.
    pub kho_tep: Option<PathBuf>,
    pub web_dist: PathBuf,
    /// Bản dựng của bản trước (TRUNG_TAM_WEB_DIST_CU): assets/* tab đang mở từ bản trước còn xin (routers/web.py).
    pub web_dist_cu: PathBuf,
    /// Tên gốc của bản web (TRUNG_TAM_WEB_GOC, đã bỏ khoảng trắng và `/` cuối); trống = không chuyển tên.
    pub web_goc: String,
    /// Thư mục bản app đã phát hành (TRUNG_TAM_BAN_APP, routers/ban_app.py).
    pub ban_app: Option<PathBuf>,
    /// Thư mục gói mã đã phát hành (TRUNG_TAM_GOI_MA, trung_tam/goi_ma.py).
    pub goi_ma: Option<PathBuf>,
    /// File công tắc từng tuyến (cong_tac.rs).
    pub tep_cong_tac: Option<PathBuf>,
    /// Dòng công tắc cố định trong biến môi trường.
    pub cong_tac: String,
    pub so_ket_noi: u32,
    /// Chờ dòng đầu trả lời của Python tối đa.
    pub han_tra_loi: Duration,
    /// Múi giờ của phiên CSDL; trống = theo máy chủ CSDL (csdl.rs).
    pub mui_gio: Option<String>,
    /// Ngưỡng yêu cầu chậm, mili-giây (TRUNG_TAM_CHAM_MS, quan_sat.py); 0 = không ghi.
    pub cham_ms: u64,
}

pub struct ThamSo {
    pub cau_hinh: CauHinh,
    /// Chỉ để thử: lệnh bật máy chủ Python phía sau, {cong_sau} thay bằng cổng trống.
    pub bat_python: Option<String>,
}

pub fn doc(tham_so: impl Iterator<Item = String>) -> Result<ThamSo, String> {
    let (mut dia_chi, mut cong, mut python, mut bat_python) = (
        "127.0.0.1".to_string(),
        "8600".to_string(),
        "http://127.0.0.1:8601".to_string(),
        None,
    );
    let mut ts = tham_so;
    while let Some(t) = ts.next() {
        let gia_tri = ts.next().ok_or_else(|| format!("{t} thiếu giá trị. Cách dùng: {CACH_DUNG}"))?;
        match t.as_str() {
            "--dia-chi" => dia_chi = gia_tri,
            "--cong" => cong = gia_tri,
            "--python" => python = gia_tri,
            "--bat-python" => bat_python = Some(gia_tri),
            _ => return Err(format!("Không có tham số {t}. Cách dùng: {CACH_DUNG}")),
        }
    }
    let nghe = format!("{dia_chi}:{cong}")
        .parse()
        .map_err(|_| format!("--dia-chi / --cong sai: {dia_chi}:{cong}"))?;
    let python = python
        .strip_prefix("http://")
        .and_then(|a| a.trim_end_matches('/').parse().ok())
        .ok_or_else(|| format!("--python phải là http://máy:cổng, đang là {python}"))?;

    // máy chủ thử (hợp đồng tests/may_chu_trung_tam/gia_lap.py): chỉ biến môi trường test đặt, không lẫn cấu hình máy dev
    let tep = if std::env::var_os("BANIN_THU_GIA_LAP").is_some() {
        HashMap::new()
    } else {
        doc_env(&tep_env())
    };
    let lay = |khoa: &str| {
        std::env::var(khoa)
            .ok()
            .filter(|v| !v.is_empty())
            .or_else(|| tep.get(khoa).filter(|v| !v.is_empty()).cloned())
    };
    let so = |khoa: &str, mac_dinh: i64| match lay(khoa) {
        None => Ok(mac_dinh),
        Some(v) => v
            .trim()
            .parse::<i64>()
            .map_err(|_| format!("{khoa} phải là số nguyên, đang là {v}")),
    };
    let cua = |khoa: &str| std::env::var(khoa).ok().filter(|v| !v.trim().is_empty());

    // Lọc cứng nguồn ngoài tên miền Bá Nin / localhost dev / Tauri (kể cả "*") như bản Python — #1034.
    let nguon_goc: Vec<String> = lay("TRUNG_TAM_NGUON_GOC")
        .unwrap_or_default()
        .split(',')
        .map(str::trim)
        .filter(|x| nguon_goc_duoc_phep(x))
        .map(String::from)
        .collect();
    let cau_hinh = CauHinh {
        nghe,
        python,
        db_url: lay("TRUNG_TAM_DB_URL").ok_or("Thiếu TRUNG_TAM_DB_URL (biến môi trường hoặc .secrets/trung_tam.env)")?,
        ban_toi_thieu: so("TRUNG_TAM_BAN_TOI_THIEU", 0)?,
        han_phien_web_gio: i32::try_from(so("TRUNG_TAM_HAN_PHIEN_WEB_GIO", 168)?).map_err(|_| "TRUNG_TAM_HAN_PHIEN_WEB_GIO quá lớn")?,
        han_phien_ngay: i32::try_from(so("TRUNG_TAM_HAN_PHIEN_NGAY", 30)?).map_err(|_| "TRUNG_TAM_HAN_PHIEN_NGAY quá lớn")?,
        google_client_ids: client_ids(&lay),
        nguon_goc: if nguon_goc.is_empty() {
            NGUON_GOC_APP.map(String::from).to_vec()
        } else {
            nguon_goc
        },
        google_web_client_id: lay("TRUNG_TAM_GOOGLE_WEB_CLIENT_ID").unwrap_or_default().trim().to_string(),
        co_drive: lay("TRUNG_TAM_KHO_DRIVE_TOKEN").is_some(),
        kho_drive_token: lay("TRUNG_TAM_KHO_DRIVE_TOKEN").map(PathBuf::from),
        kho_tep: lay("TRUNG_TAM_KHO_TEP").map(PathBuf::from),
        web_dist: lay("TRUNG_TAM_WEB_DIST").map_or_else(|| Path::new("ui").join("web").join("dist"), PathBuf::from),
        web_dist_cu: lay("TRUNG_TAM_WEB_DIST_CU")
            .map_or_else(|| Path::new("..").join("cu").join("ui").join("web").join("dist"), PathBuf::from),
        web_goc: lay("TRUNG_TAM_WEB_GOC")
            .unwrap_or_default()
            .trim()
            .trim_end_matches('/')
            .to_string(),
        ban_app: lay("TRUNG_TAM_BAN_APP").map(PathBuf::from),
        goi_ma: lay("TRUNG_TAM_GOI_MA").map(PathBuf::from),
        tep_cong_tac: cua("BANIN_CUA_TUYEN").map(PathBuf::from),
        cong_tac: cua("BANIN_CUA_TAT").unwrap_or_default(),
        so_ket_noi: u32::try_from(so("BANIN_CUA_SO_KET_NOI", 5)?)
            .map_err(|_| "BANIN_CUA_SO_KET_NOI sai")?
            .max(1),
        han_tra_loi: Duration::from_secs(so("BANIN_CUA_HAN_GIAY", 600)?.max(1).unsigned_abs()),
        mui_gio: cua("BANIN_CUA_MUI_GIO"),
        cham_ms: u64::try_from(so("TRUNG_TAM_CHAM_MS", 500)?).unwrap_or(0),
    };
    Ok(ThamSo { cau_hinh, bat_python })
}

/// cau_hinh.doc: danh sách TRUNG_TAM_GOOGLE_CLIENT_IDS (tách dấu phẩy, bỏ khoảng trắng, bỏ mục trống) hay client_id_mac_dinh, rồi thêm
/// TRUNG_TAM_GOOGLE_WEB_CLIENT_ID nếu chưa có.
fn client_ids(lay: &dyn Fn(&str) -> Option<String>) -> Vec<String> {
    let mut ids: Vec<String> = lay("TRUNG_TAM_GOOGLE_CLIENT_IDS")
        .unwrap_or_default()
        .split(',')
        .map(loi::py::cat)
        .filter(|x| !x.is_empty())
        .map(String::from)
        .collect();
    if ids.is_empty() {
        ids.extend(client_id_mac_dinh(&tep_env()));
    }
    let web = lay("TRUNG_TAM_GOOGLE_WEB_CLIENT_ID").unwrap_or_default();
    let web = loi::py::cat(&web);
    if !web.is_empty() && !ids.iter().any(|x| x == web) {
        ids.push(web.to_string());
    }
    ids
}

/// cau_hinh.client_id_mac_dinh: client_id (`installed`, không thì `web`) của `.secrets/google_client.json` cạnh file env — không có file /
/// file lạ thì không có. Chỉ đọc client_id, không đọc khóa bí mật.
fn client_id_mac_dinh(tep_env: &Path) -> Option<String> {
    let tep = tep_env.parent()?.join("google_client.json");
    let v: serde_json::Value = serde_json::from_slice(&std::fs::read(tep).ok()?).ok()?;
    let co = |k: &str| v.get(k).filter(|x| x.as_object().is_some_and(|o| !o.is_empty()));
    let ma = co("installed").or_else(|| co("web"))?.get("client_id")?.as_str()?;
    (!ma.is_empty()).then(|| ma.to_string())
}

/// Chuỗi kết nối kiểu SQLAlchemy (`postgresql+psycopg://…`) → tùy chọn của sqlx.
pub fn ket_noi_csdl(db_url: &str) -> Result<PgConnectOptions, String> {
    let url = match db_url.split_once("://") {
        Some((dau, con)) => format!("{}://{con}", dau.split('+').next().unwrap_or(dau)),
        None => return Err("TRUNG_TAM_DB_URL không phải chuỗi kết nối".into()),
    };
    // câu lỗi của sqlx có thể chép lại chuỗi kết nối (mật khẩu): không đưa ra
    url.parse().map_err(|_| "TRUNG_TAM_DB_URL không đọc được".into())
}

/// `trung_tam.cau_hinh.lay(khoa)`: biến môi trường (khác trống), không có thì `.secrets/trung_tam.env` — cho lệnh nền chỉ cần vài khóa
/// (`banin-may-chu quan-tri` …, viec_nen/).
pub fn lay(khoa: &str) -> Option<String> {
    std::env::var(khoa)
        .ok()
        .filter(|v| !v.is_empty())
        .or_else(|| doc_env(&tep_env()).remove(khoa).filter(|v| !v.is_empty()))
}

/// `.secrets/trung_tam.env` của thư mục đang chạy; worktree (.claude/worktrees/<tên>) thì của thư mục dự án chính.
fn tep_env() -> PathBuf {
    let goc = std::env::current_dir().unwrap_or_default();
    let tep = |g: &Path| g.join(".secrets").join("trung_tam.env");
    let ten = |p: Option<&Path>| p.and_then(Path::file_name).map(|x| x.to_os_string()).unwrap_or_default();
    if !tep(&goc).is_file()
        && ten(goc.parent()) == "worktrees"
        && ten(goc.ancestors().nth(2)) == ".claude"
        && let Some(chinh) = goc.ancestors().nth(3)
    {
        return tep(chinh);
    }
    tep(&goc)
}

fn doc_env(tep: &Path) -> HashMap<String, String> {
    let Ok(chu) = std::fs::read_to_string(tep) else {
        return HashMap::new();
    };
    chu.lines()
        .map(str::trim)
        .filter(|d| !d.starts_with('#'))
        .filter_map(|d| d.split_once('='))
        .map(|(k, v)| (k.trim().to_string(), v.trim().to_string()))
        .collect()
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn chuoi_ket_noi_nhu_sqlalchemy() {
        // máy Oracle: qua socket, không mật khẩu
        let o = ket_noi_csdl("postgresql+psycopg:///banin?host=/var/run/postgresql").unwrap();
        assert_eq!(
            o.get_socket().map(|p| p.to_string_lossy().into_owned()),
            Some("/var/run/postgresql".to_string())
        );
        assert_eq!(o.get_database(), Some("banin"));
        // máy dev
        let o = ket_noi_csdl("postgresql+psycopg://nguoi:mat%40khau@127.0.0.1:5433/banin_thu").unwrap();
        assert_eq!(
            (o.get_host(), o.get_port(), o.get_username(), o.get_database()),
            ("127.0.0.1", 5433, "nguoi", Some("banin_thu"))
        );
        assert!(ket_noi_csdl("không phải").is_err());
    }

    #[test]
    fn nguon_goc_cors_chi_banin_localhost_tauri() {
        for x in [
            "https://banin.id.vn",
            "https://app.banin.id.vn",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://tauri.localhost",
            "tauri://localhost",
        ] {
            assert!(nguon_goc_duoc_phep(x), "{x}");
        }
        for x in [
            "*",
            "https://trang-la.example",
            "http://banin.id.vn",
            "https://banin.id.vn.evil.example",
            "https://banin.id.vn/",
            "tauri.localhost",
            "https://[",
        ] {
            assert!(!nguon_goc_duoc_phep(x), "{x}");
        }
    }
}
