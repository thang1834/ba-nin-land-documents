//! `ingest.inspect_pdf`: số trang của một PDF hoặc lý do không mở được.
//!
//! Bản Python mở bằng pypdf rồi pdfium; ở đây đọc bằng lopdf. Cùng kết luận và câu ở file tốt, file rỗng, file cụt (không có %%EOF hay
//! startxref), file có mật khẩu, file không phải PDF; số trang đếm theo cây trang như pypdf, không tin /Count. File hỏng kiểu khác thì câu
//! trong ngoặc khác, và có file một bên sửa được (đọc tiếp) mà bên kia thì không.

use std::path::Path;

use lopdf::{Document, Object, ObjectId};

use crate::loi::Loi;

const CUT: &str = "PdfStreamError: Stream has ended unexpectedly";
const KHONG_DOC: &str = "PdfReadError: không đọc được cấu trúc file";
/// page_tree_maximum_depth, page_tree_maximum_entries của pypdf
const SAU_TOI_DA: usize = 100;
const NUT_TOI_DA: usize = 100_000;

fn co(b: &[u8], x: &[u8]) -> Option<usize> {
    b.windows(x.len()).position(|w| w == x)
}

/// `int(dòng)`
fn la_so(d: &[u8]) -> bool {
    let d = d.trim_ascii();
    let d = d.strip_prefix(b"-").or(d.strip_prefix(b"+")).unwrap_or(d);
    !d.is_empty() && d.iter().all(u8::is_ascii_digit)
}

/// Cuối file như pypdf đọc: dòng %%EOF (dòng cuối được chứa nó ở giữa hoặc cụt: "%%EO", "%%E", "%%", "%"), trên nó là số, trên nữa là
/// startxref (không phải thì tìm startxref của lần ghi trước, tối đa 1.000 dòng).
fn kiem_duoi(b: &[u8]) -> Result<(), &'static str> {
    const KHONG_THAY: &str = "PdfReadError: startxref not found";
    let mut dong = b.split(|c| *c == b'\n' || *c == b'\r').filter(|d| !d.is_empty()).rev();
    let cuoi = dong.next().unwrap_or_default();
    let eof = co(cuoi, b"%%EOF");
    let cut = [&b"%%EO"[..], b"%%E", b"%%", b"%"].iter().any(|x| cuoi.trim_ascii().ends_with(x));
    if eof.is_none() && !cut && !dong.any(|d| d.starts_with(b"%%EOF")) {
        return Err(CUT);
    }
    // "256%%EOF": phần trước dấu là một dòng
    let truoc = eof.and_then(|i| cuoi.get(..i)).filter(|d| !d.trim_ascii().is_empty());
    let mut dong = truoc.into_iter().chain(dong);
    let so = dong.by_ref().take(1001).find(|d| !d.starts_with(b"%%EOF")).ok_or(CUT)?;
    if !la_so(so) {
        let chung = so.strip_prefix(b"startxref").ok_or(KHONG_THAY)?;
        return if la_so(chung) { Ok(()) } else { Err(KHONG_DOC) };
    }
    if dong.next().ok_or(CUT)?.starts_with(b"startxref") {
        return Ok(());
    }
    let mut co_so = false;
    for d in dong.take(1000) {
        match d.strip_prefix(b"startxref") {
            Some(chung) if la_so(chung) || chung.is_empty() && co_so => return Ok(()),
            Some(_) => break,
            None => co_so = la_so(d),
        }
    }
    Err(KHONG_THAY)
}

/// Số trang đếm theo cây trang như pypdf (`_flatten`); cây hỏng → None.
fn dem_trang(doc: &Document) -> Option<u32> {
    let dict = |o| doc.dereference(o).ok().and_then(|(_, o)| o.as_dict().ok());
    let goc = doc.catalog().ok()?.get(b"Pages").ok()?;
    let (mut trang, mut nut) = (0, 0);
    // các nút /Pages đang mở: (tham chiếu, con còn lại)
    let mut mo: Vec<(Option<ObjectId>, std::slice::Iter<Object>)> = Vec::new();
    let mut xet = Some((goc.as_reference().ok(), dict(goc)?));
    loop {
        if let Some((id, d)) = xet.take() {
            let kieu = d.get_deref(b"Type", doc).and_then(Object::as_name).ok();
            if kieu == Some(b"Pages") || kieu.is_none() && d.has(b"Kids") {
                let kids = match d.get_deref(b"Kids", doc) {
                    Ok(Object::Array(a)) => a.as_slice(),
                    Ok(Object::Null) | Err(_) => &[],
                    Ok(_) => return None,
                };
                mo.push((id, kids.iter()));
            } else if kieu.is_none_or(|k| k == b"Page") {
                trang += 1;
            }
        }
        let Some((_, con)) = mo.last_mut() else {
            return Some(trang);
        };
        let Some(o) = con.next() else {
            mo.pop();
            continue;
        };
        let id = o.as_reference().ok();
        if id.is_some() && mo.iter().any(|(x, _)| *x == id) {
            return None; // vòng
        }
        if let Some(d) = dict(o).filter(|d| !d.is_empty()) {
            nut += 1;
            if nut > NUT_TOI_DA || mo.len() > SAU_TOI_DA {
                return None;
            }
            xet = Some((id, d));
        }
    }
}

/// → (số trang, lỗi '' khi đọc được)
pub fn inspect_pdf(p: &Path) -> (u32, String) {
    let b = match std::fs::read(p) {
        Ok(b) => b,
        Err(e) => {
            let e = Loi::Tep(p.to_path_buf(), e);
            return (0, format!("PDF lỗi: {}: {e}", e.ten()));
        }
    };
    let loi = |cau: &str| (0, format!("PDF lỗi: {cau}"));
    if b.is_empty() {
        return loi("EmptyFileError: Cannot read an empty file");
    }
    if let Err(cau) = kiem_duoi(&b) {
        return loi(cau);
    }
    let Ok(m) = Document::load_metadata_mem(&b) else {
        return loi(KHONG_DOC);
    };
    if m.page_count == 0 && m.encrypted {
        return (0, "PDF có mật khẩu".to_string());
    }
    // có mã hóa: pypdf cũng lấy /Count
    let (mut trang, mut co_trang) = (m.page_count, m.page_count > 0);
    if !m.encrypted {
        // nạp cả file (không lọc: có bộ lọc thì lopdf không dựng lại bảng xref hỏng)
        let doc = Document::load_mem(&b).ok();
        let Some(n) = doc.as_ref().and_then(dem_trang) else {
            return loi(KHONG_DOC);
        };
        // pdfium lấy /Count khi trong khoảng này, không thì đếm cây
        co_trang = n > 0 || (1..0xF_FFFF).contains(&m.page_count);
        trang = n;
    }
    // pdfium đòi "%PDF-" trong 1024 byte đầu
    if !co_trang || co(b.get(..1029).unwrap_or(&b), b"%PDF-").is_none() {
        let cau = "PDF lỗi (không dựng được ảnh trang): PdfiumError: Failed to load document (PDFium: Data format error).";
        return (0, cau.to_string());
    }
    (trang, String::new())
}
