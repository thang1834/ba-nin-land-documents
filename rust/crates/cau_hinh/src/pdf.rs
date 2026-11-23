//! `ingest.inspect_pdf`: số trang của một PDF hoặc lý do không mở được.
//!
//! Bản Python mở bằng pypdf rồi pdfium; ở đây đọc bằng lopdf. Cùng kết luận ở file tốt, file rỗng, file cụt (không có %%EOF), file có mật
//! khẩu, file không phải PDF; file hỏng kiểu khác thì câu lỗi trong ngoặc khác bản Python.

use std::path::Path;

use lopdf::Document;

use crate::loi::Loi;

fn co(b: &[u8], x: &[u8]) -> Option<usize> {
    b.windows(x.len()).position(|w| w == x)
}

/// pypdf tìm dòng bắt đầu bằng %%EOF từ cuối file; dòng cuối được chứa nó ở giữa hoặc cụt ("%%EO", "%%E", "%%", "%").
fn co_eof(b: &[u8]) -> bool {
    let mut dong = b.split(|c| *c == b'\n' || *c == b'\r').filter(|d| !d.is_empty()).rev();
    let cuoi = dong.next().unwrap_or_default();
    co(cuoi, b"%%EOF").is_some()
        || [&b"%%EO"[..], b"%%E", b"%%", b"%"].iter().any(|x| cuoi.trim_ascii().ends_with(x))
        || dong.any(|d| d.starts_with(b"%%EOF"))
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
    if b.is_empty() {
        return (0, "PDF lỗi: EmptyFileError: Cannot read an empty file".to_string());
    }
    if !co_eof(&b) {
        return (0, "PDF lỗi: PdfStreamError: Stream has ended unexpectedly".to_string());
    }
    let m = match Document::load_metadata_mem(&b) {
        Ok(m) => m,
        Err(_) => return (0, "PDF lỗi: PdfReadError: không đọc được cấu trúc file".to_string()),
    };
    if m.page_count == 0 && m.encrypted {
        return (0, "PDF có mật khẩu".to_string());
    }
    // pdfium đòi "%PDF-" trong 1024 byte đầu
    if m.page_count == 0 || co(b.get(..1029).unwrap_or(&b), b"%PDF-").is_none() {
        let cau = "PDF lỗi (không dựng được ảnh trang): PdfiumError: Failed to load document (PDFium: Data format error).";
        return (0, cau.to_string());
    }
    (m.page_count, String::new())
}
