//! `kiem-tra` (dịch vụ, việc tồn trong hàng, API trong máy / qua HTTPS, chứng thư, đĩa, tuổi bản sao lưu, tệp kho chưa lên Drive, máy quản trị lâu chưa kéo bản sao, token Drive, số đo theo tuyến — `crate::so_do` → ntfy +
//! Healthchecks) và `dang-chay`.

use crate::bao;
use crate::drive;
use crate::gio::{self, IsoDoc, Luc};
use crate::http::{self, YeuCau};
use crate::json::{self, Gt};
use crate::lenh::{self, TuyChon};
use crate::loi::{Kq, Loi};
use crate::ma_hoa;
use crate::moi::{self, Moi};
use crate::phan_rust;
use crate::py;
use crate::sao_luu;

const DICH_VU: [&str; 3] = ["banin-api", "banin-tho", "caddy"];
const NGUONG_DIA: (f64, f64) = (85.0, 95.0);
const TUOI_SAO_LUU_GIO: f64 = 3.0;
const NGAY_CHUNG_THU: f64 = 14.0;
const CHAM_DRIVE_GIO: f64 = 1.0;
const THU_DRIVE_GIAY: f64 = 15.0 * 60.0;
const THU_DRIVE_LAP: i64 = 2;
const NHAC_TOKEN_NGAY: f64 = 5.0;
/// = van_hanh.TUOI_BAN_SAO_NGAY
const TUOI_BAN_SAO_NGAY: f64 = 3.0;
/// = van_hanh.TUOI_THU_KHOI_PHUC_NGAY
const TUOI_THU_KHOI_PHUC_NGAY: f64 = 8.0;
/// = van_hanh.VIEC_CHO_PHUT
const VIEC_CHO_PHUT: u64 = 60;
/// = van_hanh.ANH_CHO_GIO: việc ảnh / PDF / OCR cho máy thợ chờ quá chừng này giờ → báo
const ANH_CHO_GIO: u64 = 4;
pub const CACH_CAP_LAI: &str = "cấp lại ở máy quản trị: python trung_tam/trien_khai/dang_nhap_drive.py <người>@<máy> --khoa <khóa SSH>, \
chọn Gmail kho (docs/quan-tri-may-chu.md mục 3)";

/// `systemctl is-active --quiet <đơn vị>`
pub fn hoat_dong(dv: &str) -> Kq<bool> {
    Ok(lenh::ma(&lenh::ds(&["systemctl", "is-active", "--quiet", dv]))? == 0)
}

/// `_lay_json(url, gioi_han)`: lỗi → tên lớp lỗi (requests / json / AttributeError khi không phải đối tượng)
fn lay_json(url: &str, gioi_han: f64) -> Result<Gt, String> {
    let r = http::gui(&YeuCau::new("GET", url, (gioi_han, gioi_han)), None).map_err(|e| e.kieu)?;
    if r.ma >= 400 {
        return Err("HTTPError".into());
    }
    std::str::from_utf8(&r.than)
        .ok()
        .and_then(json::loads)
        .ok_or_else(|| "JSONDecodeError".to_string())
}

/// `ngay_con_chung_thu(ten_mien)`: bắt tay TLS có kiểm chứng thư + tên (như `ssl.create_default_context`), đọc notAfter.
fn ngay_con_chung_thu(ten_mien: &str) -> Option<f64> {
    let x = lenh::qua_ong(
        &lenh::ds(&[
            "openssl",
            "s_client",
            "-connect",
            &format!("{ten_mien}:443"),
            "-servername",
            ten_mien,
            "-verify_return_error",
            "-verify_hostname",
            ten_mien,
        ]),
        b"",
        10.0,
    )
    .ok()
    .filter(|x| x.ma == 0)?;
    let pem = String::from_utf8_lossy(&x.ra).into_owned();
    let dau = pem.find("-----BEGIN CERTIFICATE-----")?;
    let cuoi = pem[dau..].find("-----END CERTIFICATE-----")? + dau + "-----END CERTIFICATE-----".len();
    let y = lenh::qua_ong(
        &lenh::ds(&["openssl", "x509", "-noout", "-enddate"]),
        &pem.as_bytes()[dau..cuoi],
        10.0,
    )
    .ok()
    .filter(|y| y.ma == 0)?;
    let dong = String::from_utf8_lossy(&y.ra).into_owned();
    let het = gio::giay_chung_thu(dong.trim().strip_prefix("notAfter=")?)?;
    Some((het as f64 - gio::time()) / 86400.0)
}

/// `phan_tram_dia('/')`: `round(used * 100 / total, 1)` với used = (f_blocks − f_bfree) × f_frsize (như shutil.disk_usage)
fn phan_tram_dia(duong: &str) -> Kq<String> {
    let x = lenh::bat(
        &lenh::ds(&["stat", "-f", "-c", "%b %f %S", duong]),
        TuyChon {
            kiem: true,
            ..Default::default()
        },
    )?;
    let ra = x.ra_chu()?;
    let so: Vec<u64> = py::split(&ra).iter().filter_map(|s| s.parse().ok()).collect();
    let [tong, trong, khoi] = so[..] else {
        return Err(Loi::nem(
            "OSError",
            format!("stat -f: không đọc được {}", py::repr_str(py::strip(&ra))),
        ));
    };
    if tong == 0 {
        return Err(Loi::nem("ZeroDivisionError", "division by zero"));
    }
    let dung = (tong - trong.min(tong)) as f64 * khoi as f64;
    Ok(py::tron_1(dung * 100.0 / (tong as f64 * khoi as f64)))
}

fn don_vi_hong() -> Kq<Vec<String>> {
    let x = lenh::bat(
        &lenh::ds(&["systemctl", "--failed", "--plain", "--no-legend", "--no-pager"]),
        TuyChon::default(),
    )?;
    let ra = x.ra_chu()?;
    Ok(py::splitlines(&ra)
        .into_iter()
        .filter(|d| !py::strip(d).is_empty())
        .filter_map(|d| py::split(d).first().map(|s| s.to_string()))
        .collect())
}

/// `danh_gia_sao_luu(tt, luc)`: câu báo về sao lưu, hoặc None khi bản mới nhất còn mới.
pub fn danh_gia_sao_luu(tt: &Gt, luc: Luc) -> Kq<Option<String>> {
    if !tt.lay("xong").is_some_and(Gt::dung) {
        return Ok(Some("chưa có lần sao lưu nào xong".into()));
    }
    let chu = tt.lay("luc").map(Gt::str_py).unwrap_or_default();
    let truoc = match gio::tu_iso(&chu) {
        Some(IsoDoc::CoMui(l)) => l,
        Some(IsoDoc::KhongMui) => {
            return Err(Loi::nem("TypeError", "can't subtract offset-naive and offset-aware datetimes"));
        }
        None => return Err(Loi::nem("ValueError", format!("Invalid isoformat string: {}", py::repr_str(&chu)))),
    };
    let tuoi = (luc.0 - truoc.0) as f64 / 1e6 / 3600.0;
    if tuoi > TUOI_SAO_LUU_GIO {
        return Ok(Some(format!(
            "bản sao lưu mới nhất đã {tuoi:.0} giờ (lần chạy gần nhất hỏng? journalctl -u banin-sao-luu)"
        )));
    }
    Ok(None)
}

/// `danh_gia_thu_khoi_phuc(tt, luc)`: lần thử khôi phục gần nhất không đạt / hỏng, hay quá TUOI_THU_KHOI_PHUC_NGAY ngày → câu báo.
pub fn danh_gia_thu_khoi_phuc(tt: &Gt, luc: Luc) -> Kq<Option<String>> {
    if !tt.lay("luc").is_some_and(Gt::dung) {
        return Ok(None);
    }
    if !tt.lay("dat").is_some_and(Gt::dung) {
        let loi: Vec<String> = match tt.lay("loi") {
            Some(Gt::Mang(v)) => v.iter().map(Gt::str_py).collect(),
            _ => Vec::new(),
        };
        return Ok(Some(format!(
            "lần thử khôi phục gần nhất KHÔNG đạt: {} — bản sao lưu có thể không dùng được (sudo banin-van-hanh khoi-phuc --thu)",
            loi.join("; ")
        )));
    }
    let chu = tt.lay("luc").map(Gt::str_py).unwrap_or_default();
    let truoc = match gio::tu_iso(&chu) {
        Some(IsoDoc::CoMui(l)) => l,
        Some(IsoDoc::KhongMui) => {
            return Err(Loi::nem("TypeError", "can't subtract offset-naive and offset-aware datetimes"));
        }
        None => return Err(Loi::nem("ValueError", format!("Invalid isoformat string: {}", py::repr_str(&chu)))),
    };
    let ngay = (luc.0 - truoc.0) as f64 / 1e6 / 86400.0;
    if ngay > TUOI_THU_KHOI_PHUC_NGAY {
        return Ok(Some(format!(
            "lần thử khôi phục gần nhất đã {} ngày (journalctl -u banin-thu-khoi-phuc)",
            ngay as i64
        )));
    }
    Ok(None)
}

/// `danh_gia_khoa(env)`: khóa mã hóa bản sao lưu thiếu / quyền rộng / dạng lạ (câu của doc_khoa), dấu vân tay khác `SAO_LUU_VAN_TAY`
/// của van_hanh.env, hay chưa ghi `SAO_LUU_VAN_TAY` → câu báo.
pub fn danh_gia_khoa(moi: &Moi, env: &[(String, String)]) -> Kq<Option<String>> {
    let vt = match ma_hoa::doc_khoa(&ma_hoa::tep_khoa(moi, env)) {
        Ok(k) => ma_hoa::hien_van_tay(&ma_hoa::van_tay(&k)),
        Err(Loi::Thoat(c)) => return Ok(Some(c)),
        Err(e) => return Err(e),
    };
    let mong = py::strip(moi::lay(env, "SAO_LUU_VAN_TAY").unwrap_or("")).to_string();
    if mong.is_empty() {
        return Ok(Some(format!(
            "chưa ghi SAO_LUU_VAN_TAY={vt} vào /etc/banin/van_hanh.env — cất bản sao khóa mã hóa bản sao lưu ở máy quản trị rồi ghi \
             dòng đó ({})",
            ma_hoa::CACH_CO_KHOA
        )));
    }
    if mong != vt {
        return Ok(Some(format!(
            "khóa mã hóa bản sao lưu đã đổi: dấu vân tay {vt}, SAO_LUU_VAN_TAY ghi {mong} — bản sao lưu mới không mở được bằng bản \
             sao khóa đang cất; chép lại đúng khóa hoặc cất khóa mới ({})",
            ma_hoa::CACH_CO_KHOA
        )));
    }
    Ok(None)
}

/// `danh_gia_ban_sao(goc, luc)`: có `.ban_sao/` (kho giữ tệp chờ máy quản trị kéo) mà lần kéo xong gần nhất (`.ban_sao/lan_nhan`, chưa có
/// thì giờ sửa của `.ban_sao/`) cũ hơn TUOI_BAN_SAO_NGAY ngày → câu báo.
pub fn danh_gia_ban_sao(goc: &std::path::Path, luc: f64) -> Option<String> {
    let d = goc.join(".ban_sao");
    let lan = d.join("lan_nhan");
    let moc = gio::mtime(if lan.is_file() { &lan } else { &d }).ok()?;
    let ngay = (luc - moc) / 86400.0;
    if ngay <= TUOI_BAN_SAO_NGAY {
        return None;
    }
    Some(format!(
        "máy quản trị chưa kéo bản sao {} ngày — máy chủ giữ trên đĩa mọi tệp kho máy đó chưa nhận, bộ đệm sẽ đầy dần tới trần (máy \
         quản trị bật chưa? xem nhat_ky.txt của keo_ban_sao.py, docs/quan-tri-may-chu.md mục 3)",
        ngay as i64
    ))
}

/// `kiem_token_drive(luc)`: câu báo về token Drive (None khi ổn / chưa có token). Gọi thử tối đa 15 phút một lần.
fn kiem_token_drive(moi: &Moi, luc: Luc) -> Kq<Option<String>> {
    let tep_token = moi.p(moi::TEP_TOKEN);
    if !tep_token.is_file() {
        return Ok(None);
    }
    let moc = gio::mtime(&tep_token).map_err(|e| Loi::os(&e, Some(&tep_token.to_string_lossy())))?;
    let tep = moi.p(moi::THU_MUC_TT).join("token_drive.json");
    let mut tt = moi::doc_json(&tep).unwrap_or_else(Gt::doi);
    if !tt.la_doi() {
        return Err(Loi::nem("AttributeError", "object has no attribute 'get'"));
    }
    if tt.lay("moc").and_then(Gt::so) != Some(moc) {
        tt = Gt::doi();
        tt.dat("moc", Gt::thuc(moc));
    }
    let lan_truoc = tt.lay("luc").and_then(Gt::so).unwrap_or(0.0);
    if luc.timestamp() - lan_truoc >= THU_DRIVE_GIAY {
        let (loai, chi_tiet) = drive::thu_drive(&tep_token, &moi.google);
        tt.dat("luc", Gt::thuc(luc.timestamp()));
        let tam = if loai == "tam" {
            tt.lay("tam").and_then(Gt::so).unwrap_or(0.0) as i64 + 1
        } else {
            0
        };
        tt.dat("tam", Gt::nguyen(tam));
        if loai == "token" {
            tt.dat(
                "cau",
                Gt::chuoi(format!(
                    "máy chủ hết quyền vào Google Drive ({chi_tiet}) — sao lưu và đưa tệp kho lên Drive đang dừng; {CACH_CAP_LAI}"
                )),
            );
        } else if loai == "on" {
            tt.dat("cau", Gt::Null);
        } else if tam >= THU_DRIVE_LAP && !tt.lay("cau").is_some_and(Gt::dung) {
            tt.dat(
                "cau",
                Gt::chuoi(format!(
                    "gọi thử Google Drive hỏng {tam} lượt liền ({chi_tiet}) — mạng của máy chủ hoặc Google"
                )),
            );
        }
        moi::ghi_json(&tep, &tt)?;
    }
    Ok(tt.lay("cau").filter(|c| c.dung()).map(Gt::str_py))
}

/// `nhac_token`: token cấp từ 5 ngày → một tin ntfy mỗi ngày; NHAC_TOKEN_DRIVE=0 thì thôi.
fn nhac_token(moi: &Moi, env: &[(String, String)], luc: Luc) -> Kq<()> {
    let tep_token = moi.p(moi::TEP_TOKEN);
    if moi::lay(env, "NHAC_TOKEN_DRIVE") == Some("0") || !tep_token.is_file() {
        return Ok(());
    }
    let m = gio::mtime(&tep_token).map_err(|e| Loi::os(&e, Some(&tep_token.to_string_lossy())))?;
    let tuoi = (luc.timestamp() - m) / 86400.0;
    let tep = moi.p(moi::THU_MUC_TT).join("nhac_token_drive.json");
    let truoc = moi::doc_json(&tep).and_then(|v| v.lay("luc").and_then(Gt::so)).unwrap_or(0.0);
    if tuoi < NHAC_TOKEN_NGAY || luc.timestamp() - truoc < 86400.0 {
        return Ok(());
    }
    let mut x = Gt::doi();
    x.dat("luc", Gt::thuc(luc.timestamp()));
    moi::ghi_json(&tep, &x)?;
    bao::gui_ntfy(
        env,
        "Bá Nin: token Google Drive sắp hết hạn",
        &format!(
            "token Drive của máy chủ đã cấp {} ngày; app OAuth còn ở Testing thì Google hủy sau 7 ngày — {CACH_CAP_LAI}. App đã In \
             production thì đặt NHAC_TOKEN_DRIVE=0 trong /etc/banin/van_hanh.env",
            tuoi.trunc() as i64
        ),
        3,
        &["hourglass"],
    );
    Ok(())
}

/// `viec_ton()` (= van_hanh.SQL_VIEC_TON, viec_ton): (việc thường, việc nhắm máy chờ quá VIEC_CHO_PHUT phút mà không máy nhận được nào
/// đang làm, việc đang làm quá hạn thuê, tên các máy được nhắm); không hỏi được CSDL hay câu trả lời lạ → None.
fn viec_ton() -> Kq<Option<(u64, u64, u64, String)>> {
    let sql = format!(
        "with ton as (select v.tham_so->>'may_tho' as may, v.tham_so->>'may_tho_cua' as cua from viec v where v.trang_thai = 'cho' and \
         coalesce(v.khong_truoc, v.tao_luc) < now() - interval '{VIEC_CHO_PHUT} minutes' and not exists (select 1 from viec d left join \
         thiet_bi t on t.id = d.thiet_bi_nhan_id where d.trang_thai = 'dang_lam' and d.han_thue >= now() and (v.tham_so->>'may_tho' is null \
         or d.thiet_bi_nhan_id::text = v.tham_so->>'may_tho') and (v.tham_so->>'may_tho_cua' is null or t.nguoi_dung_id::text = \
         v.tham_so->>'may_tho_cua'))) select (select count(*) from ton where may is null and cua is null), (select count(*) from ton where \
         may is not null or cua is not null), (select count(*) from viec where trang_thai = 'dang_lam' and han_thue < now()), \
         coalesce((select string_agg(distinct x, ', ' order by x) from (select case when may is not null then coalesce((select \
         regexp_replace(t.ten, '[|[:cntrl:]]', ' ', 'g') from thiet_bi t where t.id::text = may), 'id ' || may) else \
         'thợ của người dùng id ' || cua end as x from ton where may is not null or cua is not null) n), '')"
    );
    let d = match sao_luu::psql(&sql, sao_luu::CSDL) {
        Ok(d) => d,
        Err(e) if phan_rust::is_os_hay_lenh(&e) => return Ok(None),
        Err(e) => return Err(e),
    };
    let so = |x: &String| {
        (!x.is_empty() && x.bytes().all(|c| c.is_ascii_digit()))
            .then(|| x.parse::<u64>().ok())
            .flatten()
    };
    Ok(match &d[..] {
        [dong] => match &dong[..] {
            [a, b, c, ten] => match (so(a), so(b), so(c)) {
                (Some(a), Some(b), Some(c)) => Some((a, b, c, ten.clone())),
                _ => None,
            },
            _ => None,
        },
        _ => None,
    })
}

/// `viec_anh_cho()` (= van_hanh.SQL_VIEC_ANH_CHO): số việc ảnh cho máy thợ (viec.LOAI_ANH_MAY_THO — trừ doc_bia) chờ quá ANH_CHO_GIO giờ
/// mà không máy nào đang làm việc ảnh; không hỏi được CSDL hay câu trả lời lạ (cột thứ hai không phải 'anh') → None.
fn viec_anh_cho() -> Kq<Option<u64>> {
    const LOAI: &str = "('anh_trang', 'anh_ra_soat', 'doc_phieu', 'anh_don')";
    let sql = format!(
        "select count(*), 'anh' from viec v where v.trang_thai = 'cho' and v.loai in {LOAI} and coalesce(v.khong_truoc, v.tao_luc) < now() \
         - interval '{ANH_CHO_GIO} hours' and not exists (select 1 from viec d where d.trang_thai = 'dang_lam' and d.han_thue >= now() \
         and d.loai in {LOAI})"
    );
    let d = match sao_luu::psql(&sql, sao_luu::CSDL) {
        Ok(d) => d,
        Err(e) if phan_rust::is_os_hay_lenh(&e) => return Ok(None),
        Err(e) => return Err(e),
    };
    Ok(match &d[..] {
        [dong] => match &dong[..] {
            [n, a] if a == "anh" && !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()) => n.parse::<u64>().ok(),
            _ => None,
        },
        _ => None,
    })
}

/// `kiem(env)`: {khóa: câu} các vấn đề lúc này.
fn kiem(moi: &Moi, env: &[(String, String)]) -> Kq<Vec<(String, String)>> {
    let mut vd: Vec<(String, String)> = Vec::new();
    for dv in DICH_VU {
        if !hoat_dong(dv)? {
            vd.push((format!("dv:{dv}"), format!("dịch vụ {dv} không chạy")));
        }
    }
    if lenh::ma(&lenh::ds(&["pg_isready", "-q"]))? != 0 {
        vd.push(("dv:postgresql".into(), "PostgreSQL không nhận kết nối".into()));
    } else {
        let (cho, nham, het_thue, ten) = viec_ton()?.unwrap_or_default();
        if cho > 0 {
            vd.push((
                "viec_cho".into(),
                format!(
                    "{cho} việc chờ quá {VIEC_CHO_PHUT} phút chưa máy nào nhận, không máy nào đang làm việc — máy thợ / banin-tho có \
                     đang chạy không? (sudo banin-van-hanh dang-chay)"
                ),
            ));
        }
        if nham > 0 {
            vd.push((
                "viec_cho_nham".into(),
                format!("{nham} việc chờ quá {VIEC_CHO_PHUT} phút nhắm máy {ten} — chỉ máy đó nhận được, máy đó có đang bật không?"),
            ));
        }
        if het_thue > 0 {
            vd.push((
                "viec_het_thue".into(),
                format!(
                    "{het_thue} việc đang làm đã hết hạn thuê — máy đang làm mất liên lạc; quá 30 phút sau hạn thuê thì banin-tho trả \
                     việc về hàng đợi (banin-tho có đang chạy không?)"
                ),
            ));
        }
        if let Some(anh) = viec_anh_cho()?.filter(|n| *n > 0) {
            vd.push((
                "viec_anh_cho".into(),
                format!(
                    "{anh} việc ảnh / OCR chờ máy thợ quá {ANH_CHO_GIO} giờ, không máy nào đang làm việc ảnh — ảnh trang chưa được xử \
                     lý; máy thợ (banin-tho) có đang bật không?"
                ),
            ));
        }
    }
    match lay_json(&format!("http://127.0.0.1:{}/api/v1/suc-khoe", moi.cong_api), 5.0) {
        Ok(v) if !v.la_doi() => vd.push(("api".into(), "API trong máy không trả lời (AttributeError)".into())),
        Ok(v) if !v.lay("ok").is_some_and(Gt::dung) => {
            vd.push(("api".into(), "API trả lời nhưng báo không ổn (CSDL?)".into()));
        }
        Ok(_) => {}
        Err(k) => vd.push(("api".into(), format!("API trong máy không trả lời ({k})"))),
    }
    if let Some(ten_mien) = moi::lay(env, "TEN_MIEN").filter(|t| !t.is_empty()) {
        if let Err(k) = lay_json(&format!("https://{ten_mien}/api/v1/suc-khoe"), 15.0) {
            vd.push(("https".into(), format!("https://{ten_mien} không trả lời ({k})")));
        }
        if let Some(con) = ngay_con_chung_thu(ten_mien)
            && con < NGAY_CHUNG_THU
        {
            vd.push((
                "chung_thu".into(),
                format!("chứng thư HTTPS còn {con:.0} ngày — Caddy không gia hạn được (journalctl -u caddy)"),
            ));
        }
    }
    let pt = phan_tram_dia("/")?;
    if phan_rust::cua_dang_bat(moi, None) && !hoat_dong("banin-cua")? {
        vd.push((
            "cua".into(),
            "cửa Rust (banin-cua) không chạy — Caddy tự gửi thẳng sang Python (journalctl -u banin-cua; tắt hẳn: sudo \
             banin-van-hanh rust tat cua)"
                .into(),
        ));
    }
    let pt_so: f64 = pt.parse().unwrap_or(0.0);
    if pt_so >= NGUONG_DIA.0 {
        vd.push((
            "dia".into(),
            format!("đĩa đã dùng {pt}%{}", if pt_so >= NGUONG_DIA.1 { " — SẮP ĐẦY" } else { "" }),
        ));
    }
    let tt = moi::doc_json(&moi.p(moi::THU_MUC_TT).join("sao_luu.json")).unwrap_or_else(Gt::doi);
    if let Some(cau) = danh_gia_sao_luu(&tt, Luc::bay_gio())? {
        vd.push(("sao_luu".into(), cau));
    }
    let tt = moi::doc_json(&moi.p(moi::THU_MUC_TT).join("thu_khoi_phuc.json")).unwrap_or_else(Gt::doi);
    if let Some(cau) = danh_gia_thu_khoi_phuc(&tt, Luc::bay_gio())? {
        vd.push(("thu_khoi_phuc".into(), cau));
    }
    if let Some(cau) = danh_gia_khoa(moi, env)? {
        vd.push(("khoa".into(), cau));
    }
    if moi::lay(&moi::doc_env(&moi.p(moi::TEP_ENV_TT)), "TRUNG_TAM_KHO_DRIVE_TOKEN").is_some_and(|v| !v.is_empty()) {
        let n = sao_luu::chua_len_drive(&moi.p(moi::KHO_TEP), CHAM_DRIVE_GIO, gio::time());
        if n > 0 {
            vd.push((
                "kho_drive".into(),
                format!(
                    "{n} tệp kho chưa lên Drive quá {} giờ (journalctl -u banin-kho-drive)",
                    CHAM_DRIVE_GIO as i64
                ),
            ));
        }
    }
    if let Some(cau) = danh_gia_ban_sao(&moi.p(moi::KHO_TEP), gio::time()) {
        vd.push(("ban_sao".into(), cau));
    }
    if let Some(cau) = kiem_token_drive(moi, Luc::bay_gio())? {
        vd.push(("token_drive".into(), cau));
    }
    vd.extend(crate::so_do::kiem(moi, env, Luc::bay_gio())?);
    let hong = don_vi_hong()?;
    if !hong.is_empty() {
        vd.push(("hong".into(), format!("đơn vị systemd hỏng: {}", hong.join(", "))));
    }
    Ok(vd)
}

pub fn kiem_tra(moi: &Moi, env: &[(String, String)]) -> Kq<()> {
    let luc = Luc::bay_gio();
    let vd = kiem(moi, env)?;
    let tep_tt = moi.p(moi::THU_MUC_TT).join("canh_bao.json");
    let cu = moi::doc_json(&tep_tt).unwrap_or_else(Gt::doi);
    let (moi_tt, tin) = bao::xet_bao(&cu, &vd, luc, bao::NHAC_LAI_GIO * 3600.0);
    moi::ghi_json(&tep_tt, &moi_tt)?;
    for (loai, _, cau) in &tin {
        if *loai == "het" {
            bao::gui_ntfy(env, "Bá Nin: đã ổn lại", cau, 3, &["white_check_mark"]);
        } else {
            let td = format!("Bá Nin: máy chủ có chuyện{}", if *loai == "con" { " (vẫn còn)" } else { "" });
            bao::gui_ntfy(env, &td, cau, 4, &["warning"]);
        }
    }
    if !vd.iter().any(|(k, _)| k == "token_drive") {
        nhac_token(moi, env, luc)?;
    }
    let gop = vd.iter().map(|(_, c)| c.as_str()).collect::<Vec<_>>().join("; ");
    bao::goi_healthchecks(env, (!vd.is_empty()).then_some(gop.as_str()));
    println!("{}", if vd.is_empty() { "ổn" } else { &gop });
    Ok(())
}

/// `dang-chay`: việc đang làm + kết nối đang mở vào API → mã 2 khi còn việc.
pub fn dang_chay() -> Kq<u8> {
    let viec = sao_luu::psql(
        "select id, loai, tien_do, coalesce(thong_bao, ''), han_thue from viec where trang_thai = 'dang_lam' order by id",
        sao_luu::CSDL,
    )?;
    let x = lenh::bat(
        &lenh::ds(&["ss", "-Htn", "state", "established", "( sport = :8600 )"]),
        TuyChon::default(),
    )?;
    let ra = x.ra_chu()?;
    let so = py::splitlines(&ra).into_iter().filter(|d| !py::strip(d).is_empty()).count();
    for v in &viec {
        let o = |i: usize| -> Kq<&str> {
            v.get(i)
                .map(String::as_str)
                .ok_or_else(|| Loi::nem("IndexError", "list index out of range"))
        };
        println!("việc #{} {} đang làm {}% — {} (hạn thuê {})", o(0)?, o(1)?, o(2)?, o(3)?, o(4)?);
    }
    println!(
        "{} việc đang làm; {so} kết nối đang mở vào API (app đang nghe sự kiện tự nối lại sau khi chạy lại)",
        viec.len()
    );
    Ok(if viec.is_empty() { 0 } else { 2 })
}
