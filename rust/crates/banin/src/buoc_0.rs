//! `banin buoc-0`: kiểm tra môi trường, đầu vào, đầu ra trước khi chạy (scripts/0_kiem_tra.py).

use std::collections::{BTreeSet, HashMap};
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::Path;
use std::time::Duration;

use cau_hinh::bang_tinh::load_values;
use cau_hinh::duong_dan::{CuaDiaBan, thu_muc_dot};
use cau_hinh::nguon::{self, nham_thu_muc, parse_name, ten_day_du};
use cau_hinh::pdf::inspect_pdf;
use cau_hinh::{CauHinh, Kq, LLM, Loi, NhaCungCap, da_lam, find_libreoffice, phien, tep};
use loi::chu::{chuan_hoa_ten_cot, loi_don_vi, ten_don_vi};
use loi::py;

use crate::bang_tdp;
use crate::tham_so::{DIA_BAN, GiaTri, Kieu, Lenh, mot};

const OK: &str = "✓";
const WARN: &str = "⚠";
const ERR: &str = "✗";

pub fn lenh() -> Lenh {
    Lenh {
        ten: "buoc-0",
        mo_ta: "Bước 0: kiểm tra môi trường, đầu vào, đầu ra",
        tham_so: vec![
            mot(
                &["--luong"],
                Kieu::Chon(&["excel", "ocr"]),
                "",
                "Chỉ kiểm cho một luồng: excel = Bước 1→2 (Excel TDP, sổ theo dõi); ocr = Bước 4→5 (hồ sơ quét, OCR, báo cáo). Không truyền = \
                 kiểm cả hai như trước.",
            ),
            mot(&["--moi"], Kieu::Mot, "MOI", ""),
            mot(&["--cu"], Kieu::Mot, "CU", ""),
            mot(&["--da-xu-ly"], Kieu::Mot, "DA_XU_LY", ""),
            mot(&["--da-xu-ly-sheet"], Kieu::Mot, "DA_XU_LY_SHEET", ""),
            mot(
                &["--incoming"],
                Kieu::Mot,
                "INCOMING",
                "Thư mục hoặc ZIP hồ sơ quét định đưa vào Bước 4",
            ),
            mot(
                &["--sap-xep"],
                Kieu::Co,
                "",
                "Chuyển PDF rời trong --incoming vào thư mục con theo hồ sơ (<Mã>/<Mã>-GCN.pdf, <Mã>-GT.pdf)",
            ),
            mot(
                &["--dot", "--phien", "--run-id", "--batch-id"],
                Kieu::Mot,
                "DOT",
                "Mã phiên định dùng (kiểm trùng)",
            ),
            mot(
                &["--don-vi"],
                Kieu::Mot,
                "TÊN",
                "Luồng OCR theo đơn vị (tổ dân phố / xóm, hoặc tên phường/xã): --dot mặc định ocr_<tên>, hồ sơ trong dau_vao/ho_so_quet/<tên>/ \
                 (hoặc --incoming); báo số hồ sơ đã / chưa OCR — phiên đã có kết quả là bình thường",
            ),
            DIA_BAN,
        ],
    }
}

/// Các dòng đã in và lỗi phải sửa.
#[derive(Default)]
struct Bao {
    loi: Vec<String>,
}

impl Bao {
    fn dong(&mut self, muc: &str, cau: String) {
        println!("   {muc} {cau}");
        if muc == ERR {
            self.loi.push(cau);
        }
    }
}

/// `', '.join(ds[:n]) + (' …' if len(ds) > n else '')`
fn gon(ds: &[String], n: usize) -> String {
    let dau: Vec<&str> = ds.iter().take(n).map(String::as_str).collect();
    format!("{}{}", dau.join(", "), if ds.len() > n { " …" } else { "" })
}

/// `_size`: dung lượng mọi file trong thư mục
fn co(p: &Path) -> String {
    let cay = tep::cay(p).into_iter();
    tep::mb(
        cay.filter_map(|f| std::fs::metadata(f).ok())
            .filter(std::fs::Metadata::is_file)
            .map(|m| m.len())
            .sum(),
    )
}

// ---------------------------------------------------------------- [1] công cụ
/// Mã HTTP của GET <goc>/models; không kết nối được → None
fn ma_http(p: &NhaCungCap, khoa: &str) -> Option<u16> {
    let han = Duration::from_secs(3);
    let dia_chi = SocketAddr::new(p.may.parse().ok()?, p.cong);
    let mut s = TcpStream::connect_timeout(&dia_chi, han).ok()?;
    s.set_read_timeout(Some(han)).ok()?;
    s.set_write_timeout(Some(han)).ok()?;
    let duong = p.goc.split_once("://")?.1.split_once('/').map_or("", |x| x.1);
    let yeu_cau = format!(
        "GET /{duong}/models HTTP/1.1\r\nHost: {}:{}\r\nAuthorization: Bearer {khoa}\r\nAccept: */*\r\nConnection: close\r\n\r\n",
        p.may, p.cong
    );
    s.write_all(yeu_cau.as_bytes()).ok()?;
    let mut dau = Vec::new();
    let mut b = [0; 512];
    while !dau.windows(2).any(|w| w == b"\r\n") {
        match s.read(&mut b).ok()? {
            0 => break,
            n => dau.extend_from_slice(b.get(..n)?),
        }
    }
    let dong = String::from_utf8_lossy(&dau).into_owned();
    dong.strip_prefix("HTTP/")?.split_whitespace().nth(1)?.parse().ok()
}

/// `llm_ocr.check_connection`: '' khi gọi được, ngược lại lý do
fn kiem_ket_noi(p: &NhaCungCap, khoa: &str) -> String {
    match ma_http(p, khoa) {
        Some(200) => String::new(),
        Some(ma) => {
            let quyen = if ma == 401 || ma == 403 {
                " — khóa sai hoặc không có quyền"
            } else {
                ""
            };
            format!("{} trả HTTP {ma}{quyen}", p.goc)
        }
        None => format!("không kết nối được {}", p.goc),
    }
}

fn kiem_cong_cu(c: &CauHinh, bao: &mut Bao, luong: Option<&str>) {
    let lo = find_libreoffice().map(|p| tep::chu(&p));
    let muc = if lo.is_some() { OK } else { WARN };
    let chu = |chua: &str| lo.clone().unwrap_or_else(|| chua.to_string());
    if luong == Some("excel") {
        bao.dong(muc, format!("LibreOffice: {}", chu("chưa cài (không đọc được .xls)")));
        return;
    }
    bao.dong(
        OK,
        "Tesseract: đang tắt (config.TESSERACT_ENABLED = False) — Bước 4 chỉ dùng LLM, trang lỗi ghi \"chưa OCR\"".to_string(),
    );
    bao.dong(
        muc,
        format!(
            "LibreOffice: {}",
            chu("chưa cài (không tính lại được công thức báo cáo, không đọc .xls)")
        ),
    );
    let ly_do = match c.bien(LLM.bien_khoa) {
        Some(khoa) => kiem_ket_noi(&LLM, &khoa),
        None => format!("không có khóa {}", LLM.bien_khoa),
    };
    if ly_do.is_empty() {
        bao.dong(
            OK,
            format!(
                "Khóa OCR LLM: {} ({}) — ảnh giấy tờ sẽ được gửi ra ngoài máy (mới kiểm kết nối; Bước 4 tự gửi một yêu cầu thử trước khi OCR)",
                LLM.ten, LLM.model
            ),
        );
    } else {
        bao.dong(
            WARN,
            format!(
                "Máy này không gọi được model OCR ({ly_do}) → Bước 4 \"OCR mới\" chỉ chạy ở máy có 9router; máy này vẫn tiếp nhận, tổng hợp, rà \
                 soát được"
            ),
        );
    }
}

// ---------------------------------------------------------------- [2] Excel
fn kiem_excel(c: &CauHinh, bao: &mut Bao, nhan: &str, duong: Option<&str>, sheet: Option<&str>, bat_buoc: bool) -> Kq<()> {
    let Some(duong) = duong.filter(|d| !d.is_empty()) else {
        if bat_buoc {
            bao.dong(ERR, format!("{nhan}: bắt buộc cho luồng Excel (Bước 1 cần file TDP mới)"));
        } else {
            bao.dong(WARN, format!("{nhan}: không truyền → bước tương ứng sẽ bị bỏ qua"));
        }
        return Ok(());
    };
    let p = tep::path(duong);
    if !p.exists() {
        bao.dong(ERR, format!("{nhan}: không thấy file {}", tep::chu(&p)));
        return Ok(());
    }
    let mut wb = match load_values(c, &p, &mut |d| println!("{d}")) {
        Ok((wb, _)) => wb,
        Err(e @ Loi::Dung(_)) => return Err(e),
        Err(e) => {
            bao.dong(ERR, format!("{nhan}: không mở được ({}: {e})", e.ten()));
            return Ok(());
        }
    };
    if let Some(sheet) = sheet.filter(|s| !s.is_empty()) {
        match da_lam::doc_tu_so(wb.as_mut(), sheet, &tep::ten(&p), &p) {
            Ok(dl) => {
                let ma = if dl.ma.rong() {
                    String::new()
                } else {
                    format!(", {} mã GCN", dl.ma.dai())
                };
                let can = chuan_hoa_ten_cot(sheet);
                bao.dong(
                    OK,
                    format!(
                        "{nhan}: sheet \"{can}\", {} dòng có tờ/thửa bản đồ địa chính{ma}",
                        dl.so_dong_co_khoa
                    ),
                );
            }
            Err(Loi::KhongCoSheet(_)) => bao.dong(
                ERR,
                format!(
                    "{nhan}: không có sheet \"{}\" (có: {})",
                    chuan_hoa_ten_cot(sheet),
                    py::repr_ds(&wb.ten_sheet())
                ),
            ),
            Err(e @ (Loi::DaLam(_) | Loi::ThieuCot(_))) => bao.dong(ERR, format!("{nhan}: {e}")),
            Err(e) => return Err(e),
        }
        return Ok(());
    }
    let ten = wb.dau().unwrap_or_default();
    let t = bang_tdp::doc(&wb.sheet(&ten)?);
    let co_cot = |c: &&str| t.cot.iter().any(|x| x == c);
    let thieu: Vec<&str> = bang_tdp::COT_BAT_BUOC.into_iter().filter(|c| !co_cot(c)).collect();
    let them: Vec<&str> = [bang_tdp::COT_TEN_CHU, bang_tdp::COT_THU_HOI].into_iter().filter(co_cot).collect();
    let mut cau = format!("{nhan}: sheet \"{ten}\", {} dòng, {} cột", t.hang.len(), t.cot.len());
    if t.dong_ten_cot != 2 {
        cau += &format!(", tên cột ở dòng {}", t.dong_ten_cot);
    }
    if !thieu.is_empty() {
        let dau = t.cot.get(..14).unwrap_or(&t.cot);
        cau += &format!(", THIẾU cột bắt buộc {}; cột đọc được: {}", py::repr_ds(&thieu), py::repr_ds(dau));
    }
    if !them.is_empty() {
        cau += &format!(", có thêm {}", py::repr_ds(&them));
    }
    bao.dong(if thieu.is_empty() { OK } else { ERR }, cau);
    Ok(())
}

// ---------------------------------------------------------------- [3] hồ sơ quét
fn kiem_ho_so(bao: &mut Bao, thu_muc: Option<&str>, bat_buoc: bool) {
    let Some(thu_muc) = thu_muc.filter(|d| !d.is_empty()) else {
        if bat_buoc {
            bao.dong(
                ERR,
                "--incoming: bắt buộc cho luồng hồ sơ quét (thư mục bộ hồ sơ hoặc file ZIP)".to_string(),
            );
        } else {
            bao.dong(WARN, "Hồ sơ quét: không truyền --incoming → bỏ qua kiểm tra".to_string());
        }
        return;
    };
    let src = tep::path(thu_muc);
    if !src.exists() {
        bao.dong(ERR, format!("Hồ sơ quét: không thấy {}", tep::chu(&src)));
        return;
    }
    let cay = tep::cay(&src);
    let mut pdf: Vec<_> = cay.iter().filter(|p| tep::co_duoi(&tep::ten(p), ".pdf")).collect();
    pdf.sort_by_cached_key(|p| tep::khoa_sap(p));
    let zip = cay.iter().filter(|p| tep::co_duoi(&tep::ten(p), ".zip")).count();
    let (mut sai, mut hong, mut nham) = (Vec::new(), Vec::new(), Vec::new());
    let mut nhom: HashMap<String, BTreeSet<String>> = HashMap::new();
    let mut trang: u64 = 0;
    for p in &pdf {
        let (ten, cha) = (tep::ten(p), p.parent().unwrap_or(p));
        let day_du = if cha == src { None } else { ten_day_du(&ten, &tep::ten(cha)) };
        let t = parse_name(day_du.as_deref().unwrap_or(&ten));
        if t.ly_do.is_empty() {
            let (n, loi) = inspect_pdf(p);
            if loi.is_empty() {
                nhom.entry(py::gop_trang(&t.ma)).or_default().insert(t.loai);
                trang += u64::from(n);
            } else {
                let dau: String = loi.chars().take(80).collect();
                hong.push(format!("{ten} ({dau})"));
            }
        } else {
            sai.push(ten.clone());
        }
        if src.is_dir() && nham_thu_muc(p, &src, &t.ma) {
            nham.push(format!("{}/{ten}", tep::ten(cha)));
        }
    }
    let du = nhom.values().filter(|v| v.len() == 2).count();
    bao.dong(
        if pdf.is_empty() && zip == 0 { ERR } else { OK },
        format!(
            "Hồ sơ quét: {} PDF, {zip} ZIP, {} mã hồ sơ ({du} đủ GCN+GT, {} thiếu một loại)",
            pdf.len(),
            nhom.len(),
            nhom.len() - du
        ),
    );
    if !nham.is_empty() {
        bao.dong(
            WARN,
            format!(
                "{} file nằm trong thư mục hồ sơ khác mã (Bước 4 vẫn ghép theo tên file): {}",
                nham.len(),
                gon(&nham, 8)
            ),
        );
    }
    if !sai.is_empty() {
        bao.dong(WARN, format!("{} file tên sai cú pháp (sẽ bị bỏ qua): {}", sai.len(), gon(&sai, 8)));
    }
    if !hong.is_empty() {
        bao.dong(
            WARN,
            format!(
                "{} PDF không mở được — Bước 4 ghi lỗi, không OCR; xin lại bản quét: {}",
                hong.len(),
                gon(&hong, 8)
            ),
        );
    }
    #[allow(clippy::cast_precision_loss)]
    let phut = (trang * 12) as f64 / 60.0 / 16.0;
    bao.dong(
        OK,
        format!(
            "Tổng {trang} trang → ước OCR LLM ~{phut:.0} phút với 4 hồ sơ × 4 trang song song (~12 s/trang kể cả dò hướng, đọc lại viết tay)"
        ),
    );
}

fn sap_xep(bao: &mut Bao, thu_muc: Option<&str>) -> Kq<()> {
    let Some(src) = thu_muc.filter(|d| !d.is_empty()).map(tep::path).filter(|p| p.is_dir()) else {
        bao.dong(WARN, "Sắp xếp hồ sơ: cần --incoming là thư mục → bỏ qua".to_string());
        return Ok(());
    };
    let ds = nguon::sap_xep_cay(&src)?;
    let mut chuyen: Vec<&str> = Vec::new();
    for (ten, sub, note) in &ds {
        let sub = sub.as_deref().unwrap_or_default();
        if note.is_empty() {
            bao.dong(OK, format!("{ten} → {sub}/"));
            chuyen.push(sub);
        } else {
            let cho = if sub.is_empty() { String::new() } else { format!(" ({sub}/)") };
            bao.dong(WARN, format!("{ten}: {note}{cho}"));
        }
    }
    let n = chuyen.len();
    chuyen.sort_unstable();
    chuyen.dedup();
    bao.dong(
        OK,
        if n > 0 {
            format!("Đã chuyển {n} file vào {} thư mục hồ sơ", chuyen.len())
        } else {
            "Không có PDF rời cần sắp xếp (hồ sơ đã nằm trong thư mục riêng)".to_string()
        },
    );
    Ok(())
}

fn kiem_don_vi(bao: &mut Bao, don_vi: &str, dot: &str, nguon_dir: &Path, dd: &CuaDiaBan) -> Kq<()> {
    let files = if nguon_dir.is_dir() {
        nguon::cac_file(nguon_dir, false)
    } else {
        Vec::new()
    };
    let n = nguon::phan_tich_nguon(&files);
    let da = nguon::da_ocr_cua_nguon(&n, &dd.dot)?;
    let chua_xong = nguon::ho_so_chua_xong(&da, dot, &thu_muc_dot(dot, &dd.dot)?.tong_ket).len();
    if n.ho_so.rong() {
        return Ok(()); // kiem_ho_so đã báo thư mục trống / không có
    }
    let trong_phien = da.cac().iter().filter(|(_, ps)| ps.iter().any(|p| p == dot)).count();
    let o_day = if trong_phien > 0 {
        format!("; {trong_phien} ở chính phiên này")
    } else {
        String::new()
    };
    let lai = if chua_xong > 0 {
        format!(" — trừ {chua_xong} chưa OCR xong (còn trang lỗi): Bước 4 OCR lại")
    } else {
        String::new()
    };
    bao.dong(
        OK,
        format!(
            "Đơn vị \"{don_vi}\" → phiên {dot}: {} hồ sơ trong nguồn; {} hồ sơ chưa OCR (Bước 4 sẽ làm), {} đã OCR (bỏ qua{o_day}{lai})",
            n.ho_so.dai(),
            n.ho_so.dai() - da.dai(),
            da.dai()
        ),
    );
    let khac: BTreeSet<&String> = da.cac().iter().flat_map(|(_, ps)| ps).filter(|p| *p != dot).collect();
    let khac: Vec<String> = khac.into_iter().cloned().collect();
    if !khac.is_empty() {
        bao.dong(
            OK,
            format!(
                "Hồ sơ đã OCR ở phiên cũ của địa bàn (Bước 4 bỏ qua, phiên cũ để nguyên): {}",
                gon(&khac, 8)
            ),
        );
    }
    if !n.zip.is_empty() {
        let dau: Vec<&str> = n.zip.iter().take(5).map(String::as_str).collect();
        bao.dong(
            WARN,
            format!(
                "{} ZIP trong thư mục đơn vị không được đọc — tải ZIP qua giao diện (tự giải nén) hoặc giải nén vào đó: {}",
                n.zip.len(),
                dau.join(", ")
            ),
        );
    }
    Ok(())
}

// ---------------------------------------------------------------- [4] đầu ra
fn kiem_dau_ra(c: &CauHinh, bao: &mut Bao, dot: Option<&str>, luong: Option<&str>, don_vi: Option<&str>, dd: &CuaDiaBan) -> Kq<()> {
    if let Some(dot) = dot.filter(|d| !d.is_empty()) {
        let td = thu_muc_dot(dot, &dd.dot)?;
        match (luong, don_vi.filter(|d| !d.is_empty())) {
            (Some("ocr"), Some(don_vi)) => {
                let khac = phien::don_vi_khac_cua_phien(&td.manifest, don_vi);
                if khac.is_empty() {
                    let co = if td.ket_qua_ocr_cu().is_empty() {
                        "chưa có kết quả"
                    } else {
                        "đã có kết quả — OCR mới chỉ làm hồ sơ chưa OCR, nối dòng vào bảng rà soát đang có (\"Ép chạy lại\" mới OCR lại cả đơn vị)"
                    };
                    bao.dong(OK, format!("Phiên OCR của đơn vị \"{dot}\": {co}"));
                } else {
                    bao.dong(
                        ERR,
                        format!(
                            "Phiên \"{dot}\" đang là phiên OCR của đơn vị \"{khac}\" — đơn vị \"{don_vi}\" ra cùng mã phiên nhưng hồ sơ ở thư mục \
                             khác: Bước 4 sẽ dừng. Đổi tên một tổ cho khác chữ ({})",
                            c.cau_khai_dia_ban("thon")
                        ),
                    );
                }
            }
            (Some("ocr"), None) => {
                let cu: Vec<String> = td.ket_qua_ocr_cu().iter().map(|p| tep::ten(p)).collect();
                let cau = if cu.is_empty() {
                    "chưa có kết quả OCR".to_string()
                } else {
                    format!(
                        "ĐÃ có kết quả OCR ({}) tại {} — tích \"Ép chạy lại\" ở Bước 4 hoặc chọn mã khác",
                        cu.join(", "),
                        tep::chu(&td.dot)
                    )
                };
                bao.dong(if cu.is_empty() { OK } else { ERR }, format!("Mã phiên \"{dot}\": {cau}"));
            }
            _ => {
                let mut khoa = vec![("phan_loai", &td.phan_loai)];
                if luong == Some("excel") {
                    khoa.push(("bieu_mau", &td.bieu_mau));
                } else {
                    khoa.extend([("ho_so", &td.ho_so), ("bieu_mau", &td.bieu_mau), ("bao_cao", &td.bao_cao)]);
                }
                // chỉ tính kết quả thật: bỏ file tạm .tmp sót và thư mục _cu_…
                let that = |p: &Path| {
                    let t = tep::ten(p);
                    !t.starts_with('_') && !t.ends_with(".tmp")
                };
                let co: Vec<&str> = khoa
                    .into_iter()
                    .filter(|(_, p)| tep::con(p).unwrap_or_default().iter().any(|x| that(x)))
                    .map(|(k, _)| k)
                    .collect();
                let cau = if co.is_empty() {
                    "chưa dùng".to_string()
                } else {
                    format!("ĐÃ có kết quả ({}) tại {} — chọn mã khác", co.join(", "), tep::chu(&td.dot))
                };
                bao.dong(if co.is_empty() { OK } else { ERR }, format!("Mã phiên \"{dot}\": {cau}"));
            }
        }
    }
    if luong != Some("ocr") {
        let so = if dd.theo_doi.exists() {
            "có, Bước 2 sẽ giữ dữ liệu nhập tay"
        } else {
            "chưa có, Bước 2 sẽ tạo mới"
        };
        bao.dong(OK, format!("Sổ theo dõi: {so}"));
    }
    bao.dong(
        OK,
        format!(
            "Dung lượng địa bàn {}: đầu vào {}, các phiên {}, bản đồ {}",
            c.dia_ban.as_deref().unwrap_or_default(),
            co(&dd.input),
            co(&dd.dot),
            co(&dd.ban_do)
        ),
    );
    let mut dots = tep::con(&dd.dot).unwrap_or_default();
    dots.retain(|p| p.is_dir());
    let mut dots: Vec<String> = dots.iter().map(|p| tep::ten(p)).collect();
    dots.sort();
    let dots = if dots.is_empty() {
        "không".to_string()
    } else {
        py::repr_ds(&dots)
    };
    bao.dong(OK, format!("Phiên đã có: {dots}"));
    Ok(())
}

/// Lệnh: → mã thoát
pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    let (mut dot, mut luong) = (ts.lay("--dot").map(str::to_string), ts.lay("--luong"));
    let don_vi = ts.lay("--don-vi").map(ten_don_vi);
    if let Some(dv) = &don_vi {
        if dot.as_deref().is_none_or(str::is_empty) {
            dot = Some(phien::phien_ocr_cua(dv)?);
        }
        luong = luong.or(Some("ocr"));
    }
    let dd = c.ap_dung_dia_ban(ts.lay("--dia-ban"), dot.as_deref())?;
    let mut incoming = ts.lay("--incoming").map(str::to_string);
    if let Some(dv) = don_vi.as_ref().filter(|_| incoming.as_deref().is_none_or(str::is_empty)) {
        incoming = Some(tep::chu(&phien::thu_muc_nguon(dv, &dd.input_ho_so)?));
    }
    let incoming = incoming.as_deref();
    let dot = dot.as_deref();
    let co = |k: &str| ts.lay(k).is_some_and(|v| !v.is_empty());
    let c = &*c;
    let mut bao = Bao::default();
    let vach = "=".repeat(80);
    let tieu_de = match luong {
        Some("excel") => " — LUỒNG EXCEL ĐẤT ĐAI (Bước 1 → 2)",
        Some(_) => " — LUỒNG HỒ SƠ QUÉT (Bước 4 → 5)",
        None => "",
    };
    println!("{vach}\nBƯỚC 0: KIỂM TRA TRƯỚC KHI CHẠY{tieu_de}\n{vach}");
    println!(
        "\n[1] Công cụ (banin {}, thư mục dự án {})",
        env!("CARGO_PKG_VERSION"),
        tep::chu(&c.goc_du_an)
    );
    kiem_cong_cu(c, &mut bao, luong);
    if luong != Some("ocr") {
        println!("\n[2] Excel đầu vào Bước 1");
        kiem_excel(c, &mut bao, "--moi", ts.lay("--moi"), None, luong == Some("excel"))?;
        kiem_excel(c, &mut bao, "--cu", ts.lay("--cu"), None, false)?;
        let sheet = ts.lay("--da-xu-ly-sheet").unwrap_or(da_lam::SHEET_MAC_DINH);
        kiem_excel(c, &mut bao, "--da-xu-ly", ts.lay("--da-xu-ly"), Some(sheet), false)?;
        if luong == Some("excel") && (incoming.is_some_and(|i| !i.is_empty()) || ts.co("--sap-xep")) {
            bao.dong(WARN, "--incoming/--sap-xep không thuộc luồng Excel → bỏ qua".to_string());
        }
    } else if co("--moi") || co("--cu") || co("--da-xu-ly") {
        bao.dong(WARN, "--moi/--cu/--da-xu-ly không thuộc luồng hồ sơ quét → bỏ qua".to_string());
    }
    if luong != Some("excel") {
        if ts.co("--sap-xep") {
            println!("\n[3a] Sắp xếp hồ sơ vào thư mục riêng");
            sap_xep(&mut bao, incoming)?;
        }
        let cua = don_vi.as_ref().map_or_else(String::new, |d| format!(" — đơn vị {d}"));
        println!("\n[3] Hồ sơ quét đầu vào Bước 4{cua}");
        kiem_ho_so(&mut bao, incoming, luong == Some("ocr"));
        if let (Some(dv), Some(dot)) = (&don_vi, dot) {
            kiem_don_vi(&mut bao, dv, dot, &tep::path(incoming.unwrap_or_default()), &dd)?;
        }
    }
    println!("\n[4] Đầu ra");
    kiem_dau_ra(c, &mut bao, dot, luong, don_vi.as_deref(), &dd)?;
    println!("\n{vach}");
    if bao.loi.is_empty() {
        println!("✅ Không có lỗi chặn. Xem các cảnh báo (⚠) nếu có.");
        return Ok(0);
    }
    println!("✗ {} lỗi phải sửa trước khi chạy:", bao.loi.len());
    for e in &bao.loi {
        println!("   - {e}");
    }
    Ok(1)
}

/// Kiểm thêm sau khi đọc tham số: câu `parser.error` hoặc ''
pub fn kiem_tham_so(ts: &GiaTri) -> String {
    let loi = ts.lay("--don-vi").map(loi_don_vi).unwrap_or_default();
    if loi.is_empty() { loi } else { format!("--don-vi: {loi}") }
}

#[cfg(test)]
mod test {
    use super::*;

    /// Máy chủ giả trả một lần `dong`; → (lý do của kiem_ket_noi, yêu cầu nhận được)
    fn thu(dong: &'static str) -> (String, String) {
        let l = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let cong = l.local_addr().unwrap().port();
        let h = std::thread::spawn(move || {
            let (mut s, _) = l.accept().unwrap();
            let mut b = [0; 1024];
            let n = s.read(&mut b).unwrap();
            s.write_all(dong.as_bytes()).unwrap();
            String::from_utf8_lossy(&b[..n]).into_owned()
        });
        let p = NhaCungCap {
            cong,
            goc: "http://127.0.0.1:1/v1",
            ..LLM
        };
        (kiem_ket_noi(&p, "khoa"), h.join().unwrap())
    }

    #[test]
    fn ket_noi_model() {
        let (ly_do, yeu_cau) = thu("HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}");
        assert_eq!(ly_do, "");
        assert!(yeu_cau.starts_with("GET /v1/models HTTP/1.1\r\n") && yeu_cau.contains("Authorization: Bearer khoa\r\n"));
        let quyen = "http://127.0.0.1:1/v1 trả HTTP 401 — khóa sai hoặc không có quyền";
        assert_eq!(thu("HTTP/1.1 401 Unauthorized\r\n\r\n").0, quyen);
        assert_eq!(thu("HTTP/1.0 503\r\n\r\n").0, "http://127.0.0.1:1/v1 trả HTTP 503");
        assert_eq!(thu("khong phai http\r\n").0, "không kết nối được http://127.0.0.1:1/v1");
    }
}
