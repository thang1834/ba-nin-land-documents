//! POST /api/v1/tiep-nhan/{id}/trang/{trang_id}/doc-vung — routers/tiep_nhan.doc_vung + tiep_nhan.doc_vung (GĐ G của docs/ke-hoach-rust.md,
//! mục *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*): khoanh vùng đọc mã bìa bằng RapidOCR NGAY TRÊN MÁY CHỦ — ngoại lệ duy nhất còn OCR trên
//! máy chủ. Chỉ đọc, không ghi CSDL. Cùng thứ tự kiểm, cùng câu lỗi với bản Python; mã đọc ra so theo văn bản (không trùng từng số thực).
//!
//! OCR chạy `banin-ocr --vung` (crate `ocr`, nhị phân đích gnu — nạp onnxruntime động, không chạy trong bộ musl của máy chủ) như tiến trình
//! con, một lượt mỗi lần đọc: `BANIN_CUA_OCR` (nhị phân), `BANIN_CUA_OCR_ORT` (thư viện onnxruntime), `BANIN_CUA_OCR_MO_HINH` (thư mục mô
//! hình rapidocr), đường dẫn tuyệt đối. Chưa đặt đủ → nhường Python (bản Python đọc bằng RapidOCR của nó, thiếu thì 409); đặt rồi mà
//! `banin-ocr` không khởi chạy được hay không nạp được onnxruntime / mô hình (mã thoát 2) → 409 `khong_rapidocr` cùng câu bản Python
//! ("chưa cài RapidOCR"), người dùng gõ tay. Lỗi khác của tiến trình con (mã thoát khác, bị giết, quá hạn, trả dòng lạ) → nhường Python.
//!
//! Hạn một lượt [`HAN_OCR`] = 12 giây: cả tuyến chạy trong hạn `HAN_TUYEN` 15 giây của tuyến ghi (giao dịch CSDL mở suốt lượt) — nạp mô hình
//! lạnh trên máy chủ ARM PHẢI đo trước khi bật (quá hạn thì mỗi lần đọc bị giết rồi Python đọc lại). Tối đa [`SO_LUOT`] lượt OCR cùng lúc
//! (mỗi tiến trình `banin-ocr` một bộ onnxruntime + ba mô hình — đỉnh bộ nhớ đo được ở rust/README.md mục *Ảnh và OCR*), hết chỗ thì nhường
//! Python. Tiến trình con chạy với môi trường đã xóa (`env_clear`), chỉ giữ biến hệ thống cần để nạp thư viện — không thừa hưởng chuỗi CSDL
//! / khóa của `trung_tam.env`.
//!
//! Nhường Python: thân dạng pydantic tự đổi kiểu / lỗi lồng; trang phải nắn (`goc`) hay trang GT (làm rõ thẻ — Pillow / OpenCV), ảnh
//! bản Rust chưa chắc đọc như bản Python (`banin-ocr` trả `nhuong`, ảnh giải nén lỗi); tệp không có trên đĩa (bản Python tải về từ Drive);
//! chưa đặt kho tệp. Ảnh xoay (`xoay`) đọc thẳng điểm ảnh đã chuyển vị — bản Python ghi lại JPEG q92 rồi mới đọc: chữ có thể lệch rất ít.

use std::path::PathBuf;
use std::sync::LazyLock;
use std::time::Duration;

use hyper::StatusCode;
use serde_json::{Value, json};
use sqlx::Row;

use super::tiep_nhan::{doc, loi_409, loi_422, trang_id};
use super::{Ghi, TraLoi, tra};
use crate::csdl::json as cot_json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, khong_co};

/// goi_y_ma.doc_ma_vung khi máy chưa có RapidOCR (RuntimeError → 409 khong_rapidocr).
const CAU_KHONG_RAPIDOCR: &str = "Máy này chưa cài RapidOCR — không đọc mã trong vùng được; gõ mã theo ảnh bìa";
const CAU_VUNG_NHO: &str = "Vùng khoanh quá nhỏ — kéo một khung bao quanh số phát hành.";
const CAU_KHONG_CO_TRANG: &str = "Trang này không còn trong hồ sơ — tải lại.";
/// Một lượt `banin-ocr` (nạp mô hình + hai biến thể của cửa sổ): dưới hạn 15 giây của cả tuyến ghi; quá hạn → giết, nhường Python.
const HAN_OCR: Duration = Duration::from_secs(12);
/// Số lượt `banin-ocr` chạy cùng lúc trên máy chủ.
const SO_LUOT: usize = 2;
/// `banin-ocr` thoát mã này khi sai tham số / không nạp được onnxruntime hay mô hình (rust/crates/ocr/src/main.rs).
const MA_KHONG_NAP: i32 = 2;
/// Biến môi trường giữ lại cho tiến trình con (nạp thư viện, thư mục tạm) — mọi biến khác bị xóa.
const BIEN_GIU: [&str; 7] = ["PATH", "SystemRoot", "SYSTEMROOT", "windir", "TEMP", "TMP", "TMPDIR"];

static LUOT: tokio::sync::Semaphore = tokio::sync::Semaphore::const_new(SO_LUOT);

/// Đường dẫn của `banin-ocr` trên máy chủ.
struct Ocr {
    tep: PathBuf,
    ort: PathBuf,
    mo_hinh: PathBuf,
}

static OCR: LazyLock<Option<Ocr>> = LazyLock::new(|| {
    let lay = |k: &str| std::env::var_os(k).map(PathBuf::from).filter(|p| p.is_absolute());
    Some(Ocr {
        tep: lay("BANIN_CUA_OCR")?,
        ort: lay("BANIN_CUA_OCR_ORT")?,
        mo_hinh: lay("BANIN_CUA_OCR_MO_HINH")?,
    })
});

/// `VungVao.vung: list[float] = Field(min_length=4, max_length=4)`: chỉ dạng chắc trùng pydantic — mảng đúng 4 số JSON (số nguyên pydantic
/// nhận làm float); thiếu / null / mảng sai độ dài toàn số → 422 của trường; dạng khác (chữ "0.5", true, phần tử sai) → nhường.
fn doc_vung_than(g: &Ghi<'_>) -> Kq<Option<[f64; 4]>> {
    let mut t = g.than()?;
    let vung = match t.tho_gt("vung").map(|v| serde_json::from_str::<Value>(v.get())) {
        None | Some(Ok(Value::Null)) => {
            t.sai("vung");
            None
        }
        Some(Ok(Value::Array(a))) if a.iter().all(|x| x.is_number()) => {
            let so: Vec<f64> = a.iter().filter_map(Value::as_f64).collect();
            if so.len() != a.len() {
                t.nhuong_vi("vung: số ngoài f64");
                None
            } else if let Ok(v) = <[f64; 4]>::try_from(so) {
                Some(v)
            } else {
                t.sai("vung");
                None
            }
        }
        Some(_) => {
            t.nhuong_vi("vung: dạng pydantic tự đổi kiểu hay lỗi lồng");
            None
        }
    };
    t.xong()?;
    Ok(vung)
}

/// Dòng JSON `banin-ocr --vung` trả về → (mã, ứng viên); không khởi chạy được / mã thoát 2 → 409; lỗi khác, `nhuong`, ảnh lỗi → nhường.
async fn chay_ocr(o: &Ocr, tep: &std::path::Path, vung: [f64; 4], xoay: i32) -> Kq<(Option<String>, Vec<String>)> {
    let Ok(_cho) = LUOT.try_acquire() else {
        return Err(Loi::Nhuong("đã đủ lượt banin-ocr chạy cùng lúc"));
    };
    let mut lenh = tokio::process::Command::new(&o.tep);
    lenh.env_clear();
    for k in BIEN_GIU {
        if let Some(v) = std::env::var_os(k) {
            lenh.env(k, v);
        }
    }
    lenh.arg("--ort")
        .arg(&o.ort)
        .arg("--mo-hinh")
        .arg(&o.mo_hinh)
        .args(["--luong", "2", "--vung"])
        .arg(vung.map(|v| v.to_string()).join(","))
        .args(["--xoay", &xoay.to_string()])
        .arg(tep)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::null())
        .kill_on_drop(true);
    let khong_chay = || loi_409("khong_rapidocr", CAU_KHONG_RAPIDOCR);
    let con = lenh.spawn().map_err(|_| khong_chay())?;
    let ra = match tokio::time::timeout(HAN_OCR, con.wait_with_output()).await {
        Ok(Ok(ra)) if ra.status.success() => ra,
        Ok(Ok(ra)) if ra.status.code() == Some(MA_KHONG_NAP) => return Err(khong_chay()),
        Ok(_) => return Err(Loi::Nhuong("banin-ocr thoát lỗi / bị giết")),
        Err(_) => return Err(Loi::Nhuong("banin-ocr quá hạn (tiến trình con bị giết)")),
    };
    let dong: Value = String::from_utf8_lossy(&ra.stdout)
        .lines()
        .next()
        .and_then(|d| serde_json::from_str(d).ok())
        .ok_or(Loi::Nhuong("banin-ocr trả dòng lạ"))?;
    if dong.get("nhuong").is_some() {
        return Err(Loi::Nhuong("banin-ocr: ảnh bản Rust chưa chắc đọc như bản Python"));
    }
    if dong.get("loi").is_some() {
        return Err(Loi::Nhuong("banin-ocr: không mở được ảnh (bản Python đọc bằng Pillow)"));
    }
    let ma = dong.get("ma").and_then(Value::as_str).map(str::to_string);
    let ung: Vec<String> = dong
        .get("ung_vien")
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
        .unwrap_or_default();
    Ok((ma, ung))
}

pub async fn doc_vung(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let trang = trang_id(g)?;
    let vung = doc_vung_than(g)?;
    // _kho(request) trước khi đọc hồ sơ (bản Python 503 khi chưa đặt)
    let kho = match &g.app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => p.clone(),
        _ => return Err(Loi::Nhuong("chưa đặt kho tệp / đường dẫn tương đối")),
    };
    let Some(vung) = vung else {
        return Err(Loi::Nhuong("thân đã báo lỗi mà chưa dừng"));
    };
    let h = doc(g, id, false).await?;
    g.kiem_quyen(h.dia_ban_id, false).await?;
    let t = sqlx::query(
        "SELECT t.ho_so_id, t.loai, t.xoay, t.goc, p.sha256 FROM tn_trang t LEFT JOIN tep p ON p.id = t.tep_id WHERE t.id = $1",
    )
    .bind(trang)
    .fetch_optional(&mut *g.kn)
    .await?
    .filter(|r| r.try_get::<i64, _>("ho_so_id").ok() == Some(id));
    let Some(t) = t else {
        return Err(khong_co(CAU_KHONG_CO_TRANG));
    };
    let [x0, y0, x1, y1] = vung.map(|v| v.clamp(0.0, 1.0));
    if (x1 - x0).abs() < 0.01 || (y1 - y0).abs() < 0.005 {
        return Err(loi_422("du_lieu_sai", CAU_VUNG_NHO, Some("vung")));
    }
    let loai: String = t.try_get("loai")?;
    if loai == "GT" {
        return Err(Loi::Nhuong("trang GT: bản Python làm rõ thẻ trước khi đọc"));
    }
    if J::cot(cot_json(&t, "goc")?)?.dung() {
        return Err(Loi::Nhuong("trang có góc nắn: bản Python nắn ảnh trước khi đọc"));
    }
    let sha: String = t
        .try_get::<Option<String>, _>("sha256")?
        .ok_or(Loi::Nhuong("tệp của trang không có trong bảng tep"))?;
    // KhoTep.mo: không có trên đĩa → bản Python tải về từ Drive / 404 chua_co_tep → nhường (mở để chạm giờ sửa như bản Python)
    drop(crate::tep::kho::mo(&kho, &sha)?);
    let Some(o) = OCR.as_ref() else {
        return Err(Loi::Nhuong("chưa đặt BANIN_CUA_OCR / _ORT / _MO_HINH"));
    };
    let xoay: i32 = t.try_get("xoay")?;
    let xoay = xoay.rem_euclid(360);
    if xoay % 90 != 0 {
        return Err(Loi::Nhuong("độ xoay không phải bội 90"));
    }
    let tep = kho.join(&sha[..2]).join(&sha[2..4]).join(&sha);
    let (ma, ung_vien) = chay_ocr(o, &tep, [x0, y0, x1, y1], xoay).await?;
    tra(StatusCode::OK, &json!({ "ma": ma.unwrap_or_default(), "ung_vien": ung_vien }))
}
