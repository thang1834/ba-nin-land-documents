//! Trang Nhập đơn trên bản web — hộp Lưu lên máy chủ và Sửa đơn đã lưu (routers/nhap_don.py):
//! POST …/nhap-don/mo-da-luu (`mo_da_luu`): đơn đã lưu thành đơn đang mở MỚI của người dùng (phiên đơn của trang), chép sẵn chữ ký / hai
//! mặt thẻ ĐÃ xử lý của đơn vào phiên KhoDon (`KhoDon.nap_san` — không cắt / chuẩn hóa lại), trả ô nhập đã giữ lúc lưu + trạng thái phiên.
//! POST …/nhap-don/dung-don (`dung_don`): lượt `chi_kiem` — mã hồ sơ, thôn, câu nhắc ảnh, đơn đã có cùng mã (hộp Lưu hỏi trước khi lưu);
//! lượt dựng — PDF đơn in bằng Chromium (`pdf_in.rs`), tách "GT.pdf" (trang CCCD) bằng lopdf, kèm ảnh đã xử lý của phiên.
//!
//! Nhường Python. mo-da-luu — trước lần ghi có số id: đơn điện thoại gửi chưa sửa trên máy tính (`form_dien_thoai`), đơn chỉ có "GT.pdf"
//! mà không ảnh hai mặt thẻ (tách trang PDF thành ảnh trong tiến trình con giải mã), ảnh đã lưu không còn trên đĩa hay không đọc chắc kích
//! thước như Pillow, form / ô nhập / ngày đơn dạng lạ; SAU khi đã ghi don_mo / su_kien / nhat_ky (chỉ khi đĩa hỏng hay có thư mục sót):
//! thư mục phiên cùng id còn ảnh, ghi tệp / phien.json lỗi, phien.json đọc lại dạng lạ — giao dịch bỏ (mất một số id don_mo), thư mục phiên
//! vừa tạo bị xóa, rồi bản Python làm lại từ đầu. dung-don: thân có
//! `chu_ky` (chuẩn hóa chữ ký bằng Pillow), đơn đang mở còn ảnh phải xử lý (KhoDon cắt thẻ / đọc QR bằng OpenCV) hay chưa có phien.json,
//! mẫu đơn mà tuyến xem trước cũng nhường, ngày đơn viết khác `YYYY-MM-DD`, in PDF không được (Chromium / lopdf).

use std::path::Path;

use cau_hinh::json as cj;
use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::ui_core::nhap_don::{CANH_BAO_THE, canh_bao_anh, chuan_bi};
use serde_json::json;
use sqlx::Row;

use base64::Engine as _;

use super::nhap_don_giay::{doc_don_web, json_khong_luu, noi, sai_o, tu_json};
use super::nhap_don_phien as ph;
use super::{Ghi, TraLoi, tra_v};
use crate::bang_py::{DON_ANH_DA_LUU, DON_CAU_DA_CHUYEN, DON_LOAI_ANH, DON_TEP};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::sql_gio_vn;
use crate::tuyen::ban_do::json::J;
use crate::tuyen::cau_hinh_app::cau_hinh_cua;
use crate::tuyen::ra_soat_dong::xa_tinh;

/// Khoảng trắng của str.split() / str.strip() trong Python: như Rust thêm \x1c–\x1f.
fn trang(c: char) -> bool {
    c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)
}

/// `str(v or '')` với ô nhập đọc từ JSONB: chữ giữ nguyên, số nguyên thành chữ số; kiểu khác (str() của Python ra dạng repr) → nhường.
fn chu_py(v: Option<&J>) -> Kq<String> {
    match v {
        Some(J::Chu(s)) => Ok(s.to_string()),
        Some(v) if !ph::dung(v) => Ok(String::new()),
        None => Ok(String::new()),
        Some(J::So(n)) => Ok(n.to_string()),
        Some(_) => Err(Loi::Nhuong("ô nhập không phải chữ / số nguyên")),
    }
}

/// `s[:n]` theo ký tự.
fn cat(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}

/// `' '.join(s.split())`
fn gop(s: &str) -> String {
    s.split(trang).filter(|x| !x.is_empty()).collect::<Vec<_>>().join(" ")
}

/// Giờ máy không múi như `_gio()` của KhoDon.
fn gio_may() -> String {
    chrono::Local::now().format("%Y-%m-%dT%H:%M:%S").to_string()
}

/// `KhoDon.nap_san(kid, {loai: b}, cccd)` cho một ảnh: chép tệp (ghi tạm rồi đổi tên), ghi mục ảnh + kết quả đọc thẻ vào phien.json, rev + 1.
fn nap_san(tm: &Path, loai: &str, b: &[u8], (rong, cao): (u32, u32), cccd: &cj::J) -> Kq<()> {
    let ten = DON_TEP
        .iter()
        .find(|x| x.0 == loai)
        .map(|x| x.1)
        .ok_or(Loi::Nhuong("loại ảnh lạ"))?;
    let hong = |_| Loi::Nhuong("không ghi được phiên đơn");
    let pid = std::process::id();
    let f = tm.join("phien.json");
    let mut p = match cj::doc_byte(&std::fs::read(&f).map_err(hong)?) {
        Ok(cj::J::Tu(p)) => p,
        _ => return Err(Loi::Nhuong("phien.json hỏng")),
    };
    let tam = tm.join(format!(".{ten}.{pid}.tam"));
    std::fs::write(&tam, b).map_err(hong)?;
    std::fs::rename(&tam, tm.join(ten)).map_err(hong)?;
    let mut a = cj::Tu::default();
    a.dat("tep", ten);
    a.dat("rong", i64::from(rong));
    a.dat("cao", i64::from(cao));
    a.dat("luc", gio_may());
    a.dat("cat", loai != "chu_ky");
    match p.0.iter_mut().find(|(k, _)| k == "anh") {
        Some((_, cj::J::Tu(anh))) => anh.dat(loai, cj::J::Tu(a)),
        _ => return Err(Loi::Nhuong("phien.json thiếu 'anh'")),
    }
    if cccd.co() {
        p.dat("cccd", cccd.clone());
    }
    let rev = match p.lay("rev") {
        None => 0,
        Some(cj::J::Nguyen(n)) => *n,
        Some(_) => return Err(Loi::Nhuong("rev của phiên dạng lạ")),
    };
    p.dat("rev", rev + 1);
    let tam = tm.join(format!(".phien.json.{pid}.tam"));
    std::fs::write(&tam, cj::ghi(&cj::J::Tu(p), Some(1), false)).map_err(hong)?;
    std::fs::rename(&tam, &f).map_err(hong)
}

/// Ảnh đã lưu của đơn: (loại, id tệp, sha256, byte, (rộng, cao)).
type AnhDaLuu = (&'static str, i64, String, Vec<u8>, (u32, u32));

/// POST /api/v1/dia-ban/{id}/nhap-don/mo-da-luu {id} (`mo_da_luu`).
pub async fn mo_da_luu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut t = g.than()?;
    let co = t.chu("id", &super::nhap::chu(1, 40));
    let chuoi = t.bat_buoc("id", co);
    t.xong()?;
    g.dia_ban(db, true).await?;
    let id = ph::id_don(&chuoi, "id")?;
    let r = sqlx::query(concat!(
        "SELECT d.ma, d.thon, d.mau, d.trang_thai, d.form::text AS form, d.ma_khach, d.phien_ban,
                to_char(d.ngay_luu, 'YYYY-MM-DD') AS ngay_luu, ",
        sql_gio_vn!("d.tao_luc", "YYYY-MM-DD HH24:MI"),
        " AS luu_luc, d.tep_chu_ky_id, d.tep_truoc_id, d.tep_sau_id, d.tep_cccd_id,
                (SELECT sha256 FROM tep WHERE id = d.tep_chu_ky_id) AS chu_ky, (SELECT sha256 FROM tep WHERE id = d.tep_truoc_id) AS truoc,
                (SELECT sha256 FROM tep WHERE id = d.tep_sau_id) AS sau
           FROM don_dkdd d WHERE d.id = $1 AND d.dia_ban_id = $2"
    ))
    .bind(id)
    .bind(db)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some(r) = r else {
        return Err(khong_co("Không có đơn này (có thể đã bị xóa)."));
    };
    let trang_thai: String = r.try_get("trang_thai")?;
    if trang_thai == "huy" {
        return Err(api(StatusCode::CONFLICT, "da_huy", "Đơn này đã hủy.", None));
    }
    // (don.form or {}).get('o_nhap'); đơn điện thoại gửi (la_don_dien_thoai) → ô nhập dựng từ bản ghi của app
    let form = ph::cot(&r, "form")?;
    let f: &[(Box<str>, J)] = match &form {
        J::Tu(t) => t,
        v if !ph::dung(v) => &[],
        _ => return Err(Loi::Nhuong("form của đơn không phải dict")),
    };
    let o_nhap = ph::lay(f, "o_nhap");
    if matches!(ph::lay(f, "form"), Some(J::Tu(_))) && !matches!(o_nhap, Some(J::Tu(_))) {
        return Err(Loi::Nhuong("đơn điện thoại gửi: ô nhập dựng từ bản ghi của app (form_dien_thoai)"));
    }
    let o = match o_nhap {
        Some(J::Tu(o)) if !o.is_empty() => o.clone(),
        _ => {
            return Err(api(
                StatusCode::UNPROCESSABLE_ENTITY,
                "khong_co_form",
                "Đơn này lưu không kèm nội dung ô nhập — không nạp lại để sửa ở đây được; hủy đơn rồi nhập lại.",
                None,
            ));
        }
    };
    ph::thu_muc(g, 0)?; // _kho_don: chưa đặt kho tệp → 503
    let kho = g.app.cau_hinh.kho_tep.clone().ok_or(Loi::Nhuong("chưa đặt kho tệp"))?;
    let tep_id = |c: &str| r.try_get::<Option<i64>, _>(c);
    if tep_id("tep_cccd_id")?.is_some() && tep_id("tep_truoc_id")?.is_none() && tep_id("tep_sau_id")?.is_none() {
        return Err(Loi::Nhuong("đơn chỉ có GT.pdf: tách trang thành ảnh hai mặt thẻ (_id_card_from_pdf)"));
    }
    // ảnh đã lưu: đọc trước khi ghi gì (KhongCoTep / ảnh Pillow có thể mở khác → nhường)
    let mut tep: Vec<AnhDaLuu> = Vec::new();
    for &(loai, cot_id) in DON_ANH_DA_LUU {
        let Some(tid) = tep_id(cot_id)? else { continue };
        let sha: String = r
            .try_get::<Option<String>, _>(loai)?
            .ok_or(Loi::Nhuong("tệp của đơn không có bản ghi"))?;
        let mut fh = crate::tep::kho::mo(&kho, &sha)?;
        let mut b = Vec::new();
        std::io::Read::read_to_end(&mut fh, &mut b).map_err(|_| Loi::Nhuong("ảnh đã lưu đọc không được"))?;
        let kt = super::tripod_anh::kich_thuoc(&b).ok_or(Loi::Nhuong("ảnh đã lưu: kích thước không đọc chắc như Pillow"))?;
        tep.push((loai, tid, sha, b, kt));
    }
    // ngày in trên đơn: form.ngay_don (YYYY-MM-DD) — không có → ngày lưu
    let ngay = match ph::lay(f, "ngay_don") {
        Some(v) if ph::dung(v) => match v.chu() {
            Some(s) if crate::json_py::ngay_thuong(s).is_some() => s.to_string(),
            _ => return Err(Loi::Nhuong("ngày đơn viết khác YYYY-MM-DD (date.fromisoformat của Python)")),
        },
        _ => r.try_get("ngay_luu")?,
    };
    let ngay_don = format!("{}/{}/{}", &ngay[8..10], &ngay[5..7], &ngay[..4]);
    let so = cat(chu_py(ph::lay(&o, "cccd"))?.trim_matches(trang), 40);
    let ho_ten = cat(&gop(&chu_py(ph::lay(&o, "ho_ten"))?), 200);
    let mut canh_bao: Vec<&str> = Vec::new();
    if trang_thai == "da_chuyen" {
        canh_bao.push(DON_CAU_DA_CHUYEN);
    }
    // datetime.now(GIO_VN).isoformat(timespec='seconds')
    let luc = (chrono::Utc::now().naive_utc() + chrono::TimeDelta::hours(7))
        .format("%Y-%m-%dT%H:%M:%S+07:00")
        .to_string();
    let (mut anh, mut kq) = (serde_json::Map::new(), serde_json::Map::new());
    for (loai, tid, sha, _, _) in &tep {
        anh.insert(loai.to_string(), json!({ "tep_id": tid, "sha256": sha, "luc": luc }));
        kq.insert(
            loai.to_string(),
            json!({ "sha256": sha, "cat": *loai != "chu_ky", "canh_bao": [], "san": true }),
        );
    }
    let ket_qua = json!({ "anh": kq, "cccd": { "so": so, "ho_ten": ho_ten, "nguon": "da_luu" } });
    // kết quả đọc thẻ như bản Python đọc lại từ JSONB: PostgreSQL xếp khóa theo độ dài rồi theo byte (so, nguon, ho_ten)
    let cccd = cj::J::Tu(cj::Tu(vec![
        ("so".into(), cj::J::from(so.as_str())),
        ("nguon".into(), cj::J::from("da_luu")),
        ("ho_ten".into(), cj::J::from(ho_ten.as_str())),
    ]));
    let moi = sqlx::query(
        "INSERT INTO don_mo (dia_ban_id, nguoi_dung_id, thiet_bi_id, anh, ket_qua) VALUES ($1, $2, $3, $4::jsonb, $5::jsonb)
         RETURNING id, phien_ban",
    )
    .bind(db)
    .bind(g.ai.nguoi_id)
    .bind(g.ai.thiet_bi_id)
    .bind(serde_json::Value::Object(anh).to_string())
    .bind(ket_qua.to_string())
    .fetch_one(&mut *g.kn)
    .await?;
    let d: i64 = moi.try_get("id")?;
    let pb: i32 = moi.try_get("phien_ban")?;
    let ma: String = r.try_get("ma")?;
    g.phat("them", "don_mo", d, db, &json!({ "phien_ban": pb })).await?;
    let sau = json!({ "tu_don": ma }).to_string();
    g.nhat_ky_v("them", "don_mo", Some(d.to_string()), None, Some(sau), Some(db))
        .await?;
    // KhoDon: dọn phiên cũ hơn 24 giờ, tạo phiên của đơn mới, chép ảnh đã xử lý theo thứ tự KhoDon.LOAI (_process_images)
    let tm = ph::thu_muc(g, d)?;
    if let Some(goc) = tm.parent() {
        ph::don_dep(goc);
    }
    let moi_tao = !tm.exists();
    let ghi = (|| -> Kq<()> {
        ph::dam_bao(&tm, &format!("{d:016x}"))?;
        if ph::doc_phien(&tm)?.is_some_and(|p| ph::anh_phien(&p).map_or(true, |a| !a.is_empty())) {
            return Err(Loi::Nhuong("thư mục phiên cũ cùng id còn ảnh"));
        }
        for &loai in DON_LOAI_ANH {
            if let Some((_, _, _, b, kt)) = tep.iter().find(|x| x.0 == loai) {
                nap_san(&tm, loai, b, *kt, &cccd)?;
            }
        }
        Ok(())
    })();
    let ma_khach: String = r.try_get("ma_khach")?;
    let phien_ban: i32 = r.try_get("phien_ban")?;
    let luu_luc: Option<String> = r.try_get("luu_luc")?;
    let (thon, mau): (String, String) = (r.try_get("thon")?, r.try_get("mau")?);
    let co_chu_ky = tep_id("tep_chu_ky_id")?.is_some();
    let phien = match ghi {
        Ok(()) => ph::trang_thai_v(g, db, d, &tm).await,
        Err(e) => Err(e),
    };
    let phien = match phien {
        Ok(v) => v,
        Err(e) => {
            // giao dịch bỏ (đơn đang mở vừa thêm không còn): thư mục phiên vừa tạo không để lại ảnh chữ ký / CCCD tới lượt dọn 24 giờ
            if moi_tao {
                let _ = std::fs::remove_dir_all(&tm);
            }
            return Err(e);
        }
    };
    let mut ra = Tu::default();
    ra.dat("id", id.to_string());
    ra.dat("ma", ma);
    ra.dat("thon", thon);
    ra.dat("mau", mau);
    ra.dat("form", J::Tu(o).v());
    ra.dat("luu_luc", luu_luc.unwrap_or_default());
    ra.dat("phien", phien);
    ra.dat("co_chu_ky", co_chu_ky);
    ra.dat("ngay_don", ngay_don);
    ra.dat("ma_khach", ma_khach);
    ra.dat("phien_ban", V::So(i64::from(phien_ban)));
    ra.dat("tu_dien_thoai", false);
    ra.dat("canh_bao", V::Ds(canh_bao.into_iter().map(V::from).collect()));
    Ok(json_khong_luu(tra_v::in_ra(&V::Tu(ra))?))
}

/// Phần đồng bộ của `dung_don` (V có Rc — không qua điểm chờ): (mã, thôn đã chọn) hay lỗi 422 theo thứ tự của bản Python.
fn ma_thon(
    dw_mau: &str,
    du_lieu: &str,
    hom_nay: loi::ngay::Ngay,
    ma_xa: &str,
    thon_ds: &[String],
    dia_chi_ds: &[String],
    chon: &str,
    cap: &str,
) -> Kq<MaThon> {
    let (mau, d) = chuan_bi(dw_mau, &tu_json(du_lieu)?, hom_nay)
        .map_err(|_| Loi::Nhuong("chuan_bi nhường"))?
        .map_err(|e| sai_o(&e))?;
    let khong_chac = |_| Loi::Nhuong("crate don nhường");
    let ds = if mau == "nnN" {
        don::chu::cac_thua(&d).map_err(khong_chac)?
    } else {
        Vec::new()
    };
    // dc0 = ds[0].get('dia_chi') if ds else d.get('dia_chi_thua'); thon0 = dict(zip(dia_chi_ds, thon_ds)).get(dc0 or '', '')
    let dc0 = match ds.first() {
        Some(t) => t.lay("dia_chi"),
        None => d.lay("dia_chi_thua"),
    };
    let dc0 = match dc0.map(V::that) {
        Some(V::Chu(s)) => s.clone(),
        Some(v) if v.co() => return Err(Loi::Nhuong("địa chỉ thửa không phải chữ")),
        _ => String::new(),
    };
    let thon0 = dia_chi_ds
        .iter()
        .zip(thon_ds)
        .rfind(|(a, _)| **a == dc0)
        .map_or("", |(_, t)| t.as_str());
    // DD.ma_ho_so: thửa đầu bảng (mẫu nhiều thửa) hay thửa của đơn
    let (to, thua) = match (mau.as_str(), ds.first()) {
        ("nnN", Some(t)) => (
            don::chu::gon(t.lay("to")).map_err(khong_chac)?,
            don::chu::gon(t.lay("thua")).map_err(khong_chac)?,
        ),
        ("nnN", None) => (String::new(), String::new()),
        _ => (
            don::chu::gon(d.lay("to")).map_err(khong_chac)?,
            don::chu::gon(d.lay("thua")).map_err(khong_chac)?,
        ),
    };
    let ma = if !ma_xa.is_empty() && !to.is_empty() && !thua.is_empty() {
        loi::ma::ma_ho_so(ma_xa, &to, &thua)
    } else {
        String::new()
    };
    let mut thieu: Vec<String> = Vec::new();
    if ma_xa.is_empty() {
        thieu.push("Địa bàn chưa khai mã xã — nhờ quản trị viên khai mã xã của địa bàn trên máy chủ".into());
    } else if ma.is_empty() {
        thieu.push(format!(
            "Chưa có tờ bản đồ / số thửa{}",
            if mau == "nnN" { " ở dòng đầu bảng thửa" } else { "" }
        ));
    }
    if !ma.is_empty() && !loi::ma::la_ma_ddk(&ma) {
        thieu.push(format!(
            "Mã {ma} không hợp lệ — tờ bản đồ và số thửa chỉ gồm chữ số (tối đa 5, có thể thêm một chữ cái), ví dụ tờ 23 thửa 67"
        ));
    }
    if thon_ds.is_empty() {
        thieu.push(format!(
            "Địa bàn chưa có danh sách {0} — nhờ quản trị viên khai danh sách {0} trên máy chủ",
            loi::thon::chu_thon(cap)
        ));
    }
    if !thieu.is_empty() {
        return Err(sai("ma", &format!("Chưa lưu được: {}.", thieu.join("; "))));
    }
    let chon = loi::py::nfc(if chon.is_empty() { thon0 } else { chon }).into_owned();
    let thon = if chon.is_empty() {
        String::new()
    } else {
        let k = loi::chu::chuan_tdp(&chon);
        match thon_ds.iter().find(|t| loi::chu::chuan_tdp(t) == k) {
            Some(t) => t.clone(),
            None => {
                return Err(sai(
                    "thon",
                    &format!(
                        "{} \"{chon}\" không có trong danh sách {} của địa bàn.",
                        loi::thon::chu_thon_dau(cap),
                        loi::thon::chu_thon(cap)
                    ),
                ))
            }
        }
    };
    // ' '.join(str(d.get('ho_ten') or '').split()); số thửa: các dòng đã nhập (nhiều thửa) hay 1
    let ho_ten = match d.lay("ho_ten").map(V::that) {
        Some(V::Chu(h)) => gop(h),
        Some(v) if v.co() => return Err(Loi::Nhuong("họ tên không phải chữ")),
        _ => String::new(),
    };
    let so_thua = if mau == "nnN" { ds.len() as i64 } else { 1 };
    Ok(MaThon {
        ma,
        thon,
        mau,
        ho_ten,
        so_thua,
    })
}

/// Kết quả phần đồng bộ của `dung_don`.
struct MaThon {
    ma: String,
    thon: String,
    mau: String,
    ho_ten: String,
    so_thua: i64,
}

fn sai(truong: &str, cau: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

/// Đơn cùng mã của `_existing_form` (thứ tự khóa của bản Python khi dựng dict).
struct DaCo {
    id: i64,
    thon: String,
    ho_ten: String,
    ngay: String,
    co_gt: bool,
    trang_thai: String,
    phien_ban: i32,
    phien_ocr: Option<Vec<String>>,
}

impl DaCo {
    fn v(self) -> V {
        let mut t = Tu::default();
        t.dat("id", V::So(self.id));
        t.dat("thon", self.thon);
        t.dat("ho_ten", self.ho_ten);
        t.dat("ngay", self.ngay);
        t.dat("co_gt", self.co_gt);
        t.dat("trang_thai", self.trang_thai);
        t.dat("phien_ban", V::So(i64::from(self.phien_ban)));
        if let Some(p) = self.phien_ocr {
            t.dat("phien_ocr", V::Ds(p.into_iter().map(V::Chu).collect()));
        }
        V::Tu(t)
    }
}

/// `_existing_form`: đơn đã lưu (chưa hủy) cùng mã ở địa bàn (trừ đơn đang sửa); không có mà mã đã OCR → mục `da_ocr`; không → None.
async fn da_co(g: &mut Ghi<'_>, db: i64, ma: &str, sua: Option<i64>) -> Kq<Option<DaCo>> {
    let tu_tm = loi::ma::ma_tu_thu_muc(ma);
    let khoa = loi::ma::khoa_ma_ho_so(if tu_tm.is_empty() { ma } else { &tu_tm });
    let r = sqlx::query(
        "SELECT id, thon, ho_ten, to_char(ngay_luu, 'DD/MM/YYYY') AS ngay, (tep_cccd_id IS NOT NULL OR tep_truoc_id IS NOT NULL) AS co_gt,
                trang_thai, phien_ban
           FROM don_dkdd WHERE dia_ban_id = $1 AND khoa_ma = $2 AND trang_thai <> 'huy' AND ($3::bigint IS NULL OR id <> $3)
          ORDER BY id DESC LIMIT 1",
    )
    .bind(db)
    .bind(&khoa)
    .bind(sua)
    .fetch_optional(&mut *g.kn)
    .await?;
    if let Some(r) = r {
        return Ok(Some(DaCo {
            id: r.try_get("id")?,
            thon: r.try_get("thon")?,
            ho_ten: r.try_get("ho_ten")?,
            ngay: r.try_get("ngay")?,
            co_gt: r.try_get("co_gt")?,
            trang_thai: r.try_get("trang_thai")?,
            phien_ban: r.try_get("phien_ban")?,
            phien_ocr: None,
        }));
    }
    if let Some(s) = sua {
        let k: Option<String> = sqlx::query_scalar("SELECT khoa_ma FROM don_dkdd WHERE id = $1 AND dia_ban_id = $2")
            .bind(s)
            .bind(db)
            .fetch_optional(&mut *g.kn)
            .await?;
        if k.as_deref() == Some(khoa.as_str()) {
            return Ok(None);
        }
    }
    let da_ocr = super::don::ma_da_ocr(g, db, &khoa).await?;
    if da_ocr.is_empty() {
        return Ok(None);
    }
    Ok(Some(DaCo {
        id: 0,
        thon: String::new(),
        ho_ten: String::new(),
        ngay: String::new(),
        co_gt: true,
        trang_thai: "da_ocr".into(),
        phien_ban: 0,
        phien_ocr: Some(da_ocr),
    }))
}

/// POST /api/v1/dia-ban/{id}/nhap-don/dung-don (`dung_don`): lượt `chi_kiem` (hộp Lưu lên máy chủ hỏi trước) → {ma, thon, thon_ds,
/// canh_bao, da_co}; lượt dựng → PDF đơn in bằng Chromium (tách "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" khi phiên có thẻ) + ảnh đã xử lý của
/// phiên, base64. Thân có chữ ký mới → nhường (chuẩn hóa bằng Pillow).
pub async fn dung_don(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut t = g.than()?;
    let dw = doc_don_web(&mut t)?;
    let co = t.chu("thon", &super::nhap::chu(0, 120));
    let chon = t.mac_dinh("thon", co, String::new());
    let co = t.chu("ngay", &super::nhap::chu(0, 10));
    let ngay = t.mac_dinh("ngay", co, String::new());
    let co = t.chu("chu_ky", &super::nhap::chu(0, 8_000_000));
    let chu_ky = t.mac_dinh("chu_ky", co, String::new());
    let co = t.co_khong("chi_kiem");
    let chi_kiem = t.mac_dinh("chi_kiem", co, false);
    let co = t.chu("sua_id", &super::nhap::chu(0, 40));
    let sua_id = t.mac_dinh("sua_id", co, String::new());
    t.xong()?;
    if !chu_ky.is_empty() {
        return Err(Loi::Nhuong("chữ ký trong thân: chuẩn hóa bằng Pillow (cccd.chuan_chu_ky)"));
    }
    g.dia_ban(db, true).await?;
    // `_noi`: lượt chi_kiem chỉ dùng cấu hình app của địa bàn (mã xã dự phòng) — Kính gửi / địa danh chỉ cần khi dựng đơn
    let ch = cau_hinh_cua(&mut *g.kn, db).await?;
    if ch.lay("xa_moi").is_some_and(|v| v.chu().is_none() && v.co()) {
        return Err(Loi::Nhuong("xa_moi không phải chữ (kinh_gui_mac_dinh của bản Python)"));
    }
    let noi = if chi_kiem { None } else { Some(noi(g, db).await?) };
    let hom_nay = match &noi {
        Some(n) => n.2,
        None => {
            let s: String = sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()", "YYYY-MM-DD")))
                .fetch_one(&mut *g.kn)
                .await?;
            loi::ui_core::gio::doc_ngay_iso(&s)
                .ok()
                .flatten()
                .ok_or(Loi::Nhuong("ngày CSDL lạ"))?
        }
    };
    let r = sqlx::query("SELECT ma, ten_xa, ten_tinh, ma_xa, cau_hinh::text AS ch FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_one(&mut *g.kn)
        .await?;
    let ch_db: Option<String> = r.try_get("ch")?;
    let (xa, tinh) = xa_tinh(
        &r.try_get::<String, _>("ma")?,
        r.try_get("ten_xa")?,
        r.try_get("ten_tinh")?,
        ch_db.as_deref(),
    )?;
    // db.ma_xa or ch.get('ma_xa') or ''
    let ma_xa = match r.try_get::<Option<String>, _>("ma_xa")?.filter(|s| !s.is_empty()) {
        Some(m) => m,
        None => match ch.lay("ma_xa").map(|v| (v.chu(), v.co())) {
            None | Some((_, false)) => String::new(),
            Some((Some(s), _)) => s.to_string(),
            Some((None, true)) => return Err(Loi::Nhuong("ma_xa của cấu hình không phải chữ")),
        },
    };
    let ten: Vec<String> = sqlx::query_scalar("SELECT ten FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(db)
        .fetch_all(&mut *g.kn)
        .await?;
    // _thon bỏ tên rỗng; RS.dia_chi_thon dùng mọi tên (zip của bản Python lệch theo đó)
    let thon_ds: Vec<String> = ten.iter().filter(|t| !t.is_empty()).cloned().collect();
    let tt: Vec<&str> = ten.iter().map(String::as_str).collect();
    let dia_chi_ds = loi::ui_core::ra_soat::dia_chi_cac_thon(&tt, &xa, &tinh);
    let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, db).await?.2;
    let mt = ma_thon(&dw.mau, &dw.du_lieu, hom_nay, &ma_xa, &thon_ds, &dia_chi_ds, &chon, cap)?;
    let anh = super::nhap_don_giay::anh_cua(g, db, &dw.don_id).await?;
    let co_anh = |k: &str| anh.iter().any(|x| x.0 == k);
    let (chu_ky, truoc, sau) = (co_anh("chu_ky"), co_anh("truoc"), co_anh("sau"));
    let mut bo_the = false;
    if !sua_id.is_empty() && !(truoc || sau) {
        // sửa đơn đã lưu đã có "GT.pdf" (đơn điện thoại gửi: không có ảnh thẻ để nạp lại): lưu không gửi GT mới nên GT cũ giữ nguyên
        let s = ph::id_don(&sua_id, "sua_id")?;
        let co_gt: Option<bool> = sqlx::query_scalar(
            "SELECT tep_cccd_id IS NOT NULL OR tep_truoc_id IS NOT NULL FROM don_dkdd WHERE id = $1 AND dia_ban_id = $2",
        )
        .bind(s)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
        bo_the = co_gt == Some(true);
    }
    let canh_bao: Vec<&'static str> = {
        let mut co = Tu::default();
        co.dat("chu_ky", chu_ky);
        co.dat("truoc", truoc);
        co.dat("sau", sau);
        canh_bao_anh(&co).into_iter().filter(|c| !(bo_the && *c == CANH_BAO_THE)).collect()
    };
    let thon_v = |ds: Vec<String>| V::Ds(ds.into_iter().map(V::Chu).collect());
    let canh_bao_v = |cb: Vec<&'static str>| V::Ds(cb.into_iter().map(V::from).collect());
    if chi_kiem {
        let sua = if sua_id.is_empty() {
            None
        } else {
            Some(ph::id_don(&sua_id, "sua_id")?)
        };
        let da_co = da_co(g, db, &mt.ma, sua).await?;
        let mut ra = Tu::default();
        ra.dat("ma", mt.ma);
        ra.dat("thon", mt.thon);
        ra.dat("thon_ds", thon_v(thon_ds));
        ra.dat("canh_bao", canh_bao_v(canh_bao));
        ra.dat("da_co", da_co.map_or(V::Rong, DaCo::v));
        return Ok(json_khong_luu(tra_v::in_ra(&V::Tu(ra))?));
    }
    if mt.thon.is_empty() {
        return Err(sai("thon", &format!("Chọn {} của hồ sơ.", loi::thon::chu_thon(cap))));
    }
    // than.ngay: date.fromisoformat — viết khác YYYY-MM-DD (Python có thể vẫn nhận) → nhường
    let ngay_don = match ngay.as_str() {
        "" => None,
        s if crate::json_py::ngay_thuong(s).is_some() => Some(
            loi::ui_core::gio::doc_ngay_iso(s)
                .ok()
                .flatten()
                .ok_or(Loi::Nhuong("ngày đơn lạ"))?,
        ),
        _ => return Err(Loi::Nhuong("ngày trên đơn viết khác YYYY-MM-DD (date.fromisoformat của Python)")),
    };
    let (kinh_gui, dia_danh, _) = noi.ok_or(Loi::Nhuong("thiếu Kính gửi"))?;
    let html = tokio::task::block_in_place(|| -> Kq<String> {
        let khong_chac = |_| Loi::Nhuong("crate don nhường hay báo lỗi (Python 422 mau_loi)");
        let (mau, mut d) = chuan_bi(&dw.mau, &tu_json(&dw.du_lieu)?, hom_nay)
            .map_err(|_| Loi::Nhuong("chuan_bi nhường"))?
            .map_err(|e| sai_o(&e))?;
        d.dat("kinh_gui", kinh_gui);
        d.dat("dia_danh", dia_danh);
        if let Some(n) = ngay_don {
            d.dat("ngay", V::Ngay(n));
        }
        let md = don::MacDinh {
            kinh_gui: String::new(),
            dia_danh: String::new(),
            hom_nay,
        };
        let duong = super::nhap_don_giay::duong_mau(&mau)?;
        let mau_b = std::fs::read(duong).map_err(|_| Loi::Nhuong("thiếu mẫu Word (Python 422 mau_loi)"))?;
        let ten_mau = super::nhap_don_giay::ten_mau(&mau);
        let lay = |k: &str| anh.iter().find(|x| x.0 == k).map(|x| x.1.as_slice());
        let the: Vec<&[u8]> = ["truoc", "sau"].into_iter().filter_map(lay).collect();
        let tl = don::tao_don(&mau_b, ten_mau, &mau, &d, &md, lay("chu_ky"), &the).map_err(khong_chac)?;
        don::html_don(&tl, &mt.ma, false, None).map_err(|_| Loi::Nhuong("html_don nhường"))
    })?;
    let ngay = ngay_don.unwrap_or(hom_nay).iso();
    // in + tách sau commit (ngoài hạn 15 giây, khóa hàng đơn đang mở đã nhả); lỗi → bản Python làm lại từ đầu
    Ok(super::tra_sau(Box::pin(async move {
        let pdf = super::pdf_in::pdf_tu_html(&html).await.map_err(super::pdf_in::nhuong_sau)?;
        let (don_pdf, gt_pdf) = if truoc || sau {
            let (a, b) = tokio::task::block_in_place(|| super::pdf_in::tach(&pdf)).map_err(super::pdf_in::nhuong_sau)?;
            // PDF thiếu trang CCCD → bản Python báo 422 loi_pdf sau lần in của nó
            (
                a,
                Some(
                    b.ok_or(Loi::Nhuong("PDF in ra thiếu trang CCCD"))
                        .map_err(super::pdf_in::nhuong_sau)?,
                ),
            )
        } else {
            (pdf, None)
        };
        let b64 = |b: Option<&[u8]>| b.map_or(V::Rong, |b| V::from(base64::engine::general_purpose::STANDARD.encode(b)));
        let lay = |k: &str| anh.iter().find(|x| x.0 == k).map(|x| x.1.as_slice());
        let mut tep = Tu::default();
        tep.dat("don", b64(Some(&don_pdf)));
        tep.dat("cccd", b64(gt_pdf.as_deref()));
        tep.dat("chu_ky", b64(lay("chu_ky")));
        tep.dat("truoc", b64(lay("truoc")));
        tep.dat("sau", b64(lay("sau")));
        let mut ra = Tu::default();
        ra.dat("ma", mt.ma);
        ra.dat("thon", mt.thon);
        ra.dat("thon_ds", thon_v(thon_ds));
        ra.dat("mau", mt.mau);
        ra.dat("ho_ten", mt.ho_ten);
        ra.dat("so_thua", V::So(mt.so_thua));
        ra.dat("canh_bao", canh_bao_v(canh_bao));
        ra.dat("ngay", ngay);
        ra.dat("tep", V::Tu(tep));
        let tl = json_khong_luu(tra_v::in_ra(&V::Tu(ra))?);
        Ok((tl.status, tl.than))
    })))
}
