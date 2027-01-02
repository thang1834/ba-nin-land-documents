//! `banin buoc-1`: Bước 1 (scripts/1_process_land_data.py) — gộp, lọc, phân loại ra PHAN_LOAI_DAT.xlsx + phan_loai.json, hay tách theo
//! thôn / thôn cũ. Phần tính ở crate `buoc_1`; ở đây đọc file như script (lười: file sau chỉ đọc khi script đọc tới), ghi sổ qua file tạm
//! rồi thay, áp quy chủ, ghi nhật ký, `--roi-buoc-2`.
//!
//! In ra stdout một lần sau khi tính xong (bản Python in dần): nhờ vậy còn nhường được bản Python ([`MA_NHUONG`]) mà chưa in gì.

use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use buoc_1::doc::{Doc, TepVao, doc_tep};
use buoc_1::gia::O as O1;
use buoc_1::j::J as J1;
use buoc_1::phan_loai::{DaXuLyDoc, DaXuLyVao, QuyChu, VaoPhanLoai, ket_thuc, loi_buoc_2, phan_loai};
use buoc_1::tach::{LocChu, VaoTach, chay_tach};
use buoc_1::{DA_XU_LY_SHEET_DEFAULT, DanhMuc, Ra, Thoat};
use cau_hinh::bang_tinh::{CachDoc, load_values_xlsx};
use cau_hinh::da_lam::{DemCho, doc_file_hoan};
use cau_hinh::duong_dan::{CuaDiaBan, cua_dia_ban, thu_muc_dot};
use cau_hinh::json::{J, Tu};
use cau_hinh::{CauHinh, Loi, khai_bao, tep};
use chrono::Local;

use crate::doc_xlsx::{loi_mo, mo, sheet_b1, sheet_b1_ro};
use crate::ghi_xlsx::so_buoc_1;
use crate::nhuong::{self, Kq, MA_NHUONG, Ngung, nhuong};
use crate::tham_so::{DIA_BAN, GiaTri, Kieu, Lenh, mot};

const VACH: &str = "================================================================================";

pub fn lenh() -> Lenh {
    Lenh {
        ten: "buoc-1",
        mo_ta: "Bước 1: gộp, lọc, phân loại dữ liệu đất đai",
        tham_so: vec![
            mot(
                &["--moi"],
                Kieu::Mot,
                "MOI",
                "File TDP ưu tiên khi trùng khóa (bắt buộc, trừ khi --tach-theo-thon / --tach-theo-thon-cu)",
            ),
            mot(&["--cu"], Kieu::Mot, "CU", "File TDP cũ để gộp (bỏ nếu tổ chỉ có một file)"),
            mot(
                &["--da-xu-ly"],
                Kieu::Mot,
                "DA_XU_LY",
                "File tổng hợp thửa phường đã xử lý (bỏ nếu chưa có)",
            ),
            mot(&["--da-xu-ly-sheet"], Kieu::Mot, "DA_XU_LY_SHEET", "Tên sheet trong file đã xử lý"),
            mot(
                &["--dot", "--phien", "--run-id"],
                Kieu::Mot,
                "RUN_ID",
                "Mã phiên (dùng chung Bước 1–5); kết quả vào data/<dia_ban>/dot/<mã phiên>/phan_loai/",
            ),
            mot(
                &["--tdp"],
                Kieu::Mot,
                "TDP",
                "Tổ dân phố của phiên (ghi vào cột TDP và phan_loai.json); bỏ thì suy từ tên file --moi (\"TDP Bích Động_1.xlsx\" → \"Bích Động\")",
            ),
            mot(
                &["--out-dir"],
                Kieu::Mot,
                "OUT_DIR",
                "Thư mục kết quả (mặc định dot/<mã phiên>/phan_loai/)",
            ),
            mot(&["--log-dir"], Kieu::Mot, "LOG_DIR", "Thư mục log (mặc định cùng thư mục kết quả)"),
            mot(
                &["--tach-theo-thon"],
                Kieu::Co,
                "",
                "Không phân loại lại: tách PHAN_LOAI_DAT.xlsx đã có của phiên (--dot) thành mỗi thôn một file trong phan_loai/theo_thon/ theo tờ \
                 bản đồ của thôn trong thon.json",
            ),
            mot(
                &["--tach-theo-thon-cu"],
                Kieu::Co,
                "",
                "Như --tach-theo-thon nhưng mỗi thôn cũ một file trong phan_loai/theo_thon_cu/ theo tờ của thôn cũ (\"thon_cu\" trong thon.json, \
                 số tờ của xã cũ)",
            ),
            mot(
                &["--loc-chu"],
                Kieu::Chon(&["tat_ca", "co_chu", "can_quy_chu"]),
                "",
                "Chỉ cùng --tach-theo-thon / --tach-theo-thon-cu: co_chu = chỉ thửa đã có tên ở cột Thông tin chủ / Tên chủ, can_quy_chu = chỉ \
                 thửa hai cột ấy còn trống; file thêm hậu tố \" - đã có chủ\" / \" - cần quy chủ\" (mặc định tat_ca: mọi thửa)",
            ),
            mot(
                &["--roi-buoc-2"],
                Kieu::Co,
                "",
                "Phân loại xong thì chạy luôn Bước 2 (thêm thửa mới vào sổ theo dõi) với kết quả vừa ra — trang Chạy bước Excel luôn bật \
                 (16/11/2026); không dùng cùng --tach-theo-thon / --tach-theo-thon-cu",
            ),
            DIA_BAN,
        ],
    }
}

/// `args.x` có giá trị khác '' (`if args.x:`)
fn co_gt<'a>(ts: &'a GiaTri, ten: &str) -> Option<&'a str> {
    ts.lay(ten).filter(|x| !x.is_empty())
}

fn tach(ts: &GiaTri) -> bool {
    ts.co("--tach-theo-thon") || ts.co("--tach-theo-thon-cu")
}

pub fn kiem_tham_so(ts: &GiaTri) -> String {
    let loc_tat_ca = ts.lay("--loc-chu").is_none_or(|l| l == "tat_ca");
    buoc_1::kiem_tham_so(co_gt(ts, "--moi").is_some(), tach(ts), ts.co("--roi-buoc-2"), loc_tat_ca)
        .map(str::to_string)
        .unwrap_or_default()
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> cau_hinh::Kq<u8> {
    nhuong::ket("buoc-1", chay_kq(c, ts))
}

/// In stdout (một lần, rồi đẩy ra ngay — tiến trình con in tiếp sau).
fn in_ra(chu: &str) {
    let mut o = std::io::stdout().lock();
    let _ = o.write_all(chu.as_bytes());
    let _ = o.flush();
}

/// `Thoat` của crate tính → lỗi của lệnh (SystemExit: câu ra stderr; Python chết: loại ngoại lệ).
fn loi_thoat(t: Thoat) -> Ngung {
    match t {
        Thoat::Loi(c) => Ngung::Loi(Loi::Dung(c)),
        Thoat::Hong(ten) => Ngung::Loi(Loi::Khac(ten, "bản Python chết ở đây (traceback)".into())),
    }
}

fn khong_chac(e: loi::Loi) -> Ngung {
    match e {
        loi::Loi::KhongChac(l) => Ngung::Nhuong(l.into()),
        loi::Loi::GiaTri(_) => Ngung::Nhuong("lỗi giá trị trong phần tính".into()),
    }
}

/// Đường dẫn địa bàn theo `config` lúc này (đã `ap_dung_dia_ban`, hoặc địa bàn mặc định lúc nạp).
fn dia_ban(c: &CauHinh) -> Option<CuaDiaBan> {
    c.dia_ban.as_deref().and_then(|d| cua_dia_ban(&c.goc_du_lieu, d).ok())
}

/// Danh mục loại đất (`land_names`: mục A của land-classification-codes.json + BHK, RSN).
fn danh_muc(c: &CauHinh) -> Kq<DanhMuc> {
    fn gom(n: &J, ra: &mut Vec<(String, String)>) -> Kq<()> {
        let J::Tu(t) = n else { return Ok(()) };
        if let (Some(ma), Some(ten)) = (t.lay("code"), t.lay("name")) {
            let (Some(ma), Some(ten)) = (ma.chu(), ten.chu()) else {
                return nhuong("danh mục loại đất có mã / tên không phải chữ");
            };
            dat(ra, ma, ten);
        }
        for (_, v) in &t.0 {
            gom(v, ra)?;
        }
        Ok(())
    }
    fn dat(ra: &mut Vec<(String, String)>, ma: &str, ten: &str) {
        match ra.iter_mut().find(|x| x.0 == ma) {
            Some(x) => x.1 = ten.to_string(),
            None => ra.push((ma.to_string(), ten.to_string())),
        }
    }
    let Some(j) = tep::json(&c.duong_chung().land_codes) else {
        return nhuong("không đọc được danh mục loại đất");
    };
    let Some(a) = j
        .lay("landClassificationCodes")
        .and_then(|x| x.lay("A"))
        .and_then(|x| x.lay("categories"))
    else {
        return nhuong("danh mục loại đất thiếu mục A");
    };
    let mut ra = Vec::new();
    gom(a, &mut ra)?;
    dat(&mut ra, "BHK", "Đất bằng trồng cây hàng năm khác");
    dat(&mut ra, "RSN", "Đất rừng sản xuất là rừng tự nhiên");
    Ok(DanhMuc(ra))
}

fn j_cau_hinh(j: &J1) -> J {
    match j {
        J1::Null => J::Rong,
        J1::Bool(b) => J::Dung(*b),
        J1::Int(n) => J::Nguyen(*n),
        J1::Float(x) => J::Thuc(*x),
        J1::Str(s) => J::Chu(s.clone()),
        J1::List(d) => J::Ds(d.iter().map(j_cau_hinh).collect()),
        J1::Dict(d) => J::Tu(Tu(d.iter().map(|(k, v)| (k.clone(), j_cau_hinh(v))).collect())),
    }
}

/// Khóa `load_values` ghi vào nhật ký đọc file.
fn nhat_ky_doc(cach: &CachDoc) -> Vec<(String, J1)> {
    let mut ra = vec![("doc_bang".to_string(), J1::Str(cach.doc_bang.to_string()))];
    if let Some(l) = &cach.ly_do {
        ra.push(("ly_do".to_string(), J1::Str(l.clone())));
    }
    ra
}

/// Lỗi Python chết (traceback) khi đọc: bản Rust báo như SystemExit một dòng — bộ so chỉ so mã thoát, không so traceback.
fn chet(e: &Loi) -> String {
    format!("{}: {e}", e.ten())
}

/// `read_raw_file` phần đọc: `excel_io.load_values` rồi các sheet như openpyxl.
fn doc_tdp(c: &CauHinh, tham_so: &str) -> Kq<TepVao> {
    let p = tep::path(tham_so);
    let mut in_doc = Vec::new();
    let r = load_values_xlsx(c, &p, &mut |d: &str| in_doc.push(d.to_string()));
    let doc = match r {
        Ok((mut so, cach)) => Doc::Duoc {
            nhat_ky: nhat_ky_doc(&cach),
            sheets: sheet_b1(&mut so)?,
        },
        Err(Loi::Dung(cau)) => Doc::Thoat(cau),
        Err(Loi::Chay(cau)) => Doc::LoiChay(cau),
        Err(e) => match loi_mo(e) {
            Ngung::Loi(e) => Doc::Thoat(chet(&e)),
            n => return Err(n),
        },
    };
    Ok(TepVao {
        ten: tep::ten(&p),
        duong_dan: tep::chu(&p),
        in_doc,
        doc,
    })
}

/// Đọc được tới đâu thì script đọc tiếp file sau: `read_raw_file` không dừng.
fn doc_qua(t: &TepVao) -> Kq<bool> {
    let ok = doc_tep(t, &mut Ra::default(), &mut Vec::new()).map_err(khong_chac)?;
    Ok(ok.is_ok())
}

/// `read_processed_keys` phần đọc (`da_lam.doc_file`): kèm file đệm chưa ghi.
fn doc_da_xu_ly(c: &CauHinh, tham_so: &str, sheet: &str) -> Kq<(DaXuLyVao, Option<DemCho>)> {
    let p = tep::path(tham_so);
    let mut in_doc = Vec::new();
    let sheet = loi::chu::chuan_hoa_ten_cot(sheet);
    let r = doc_file_hoan(c, &p, &sheet, &mut |d: &str| in_doc.push(d.to_string()));
    let (doc, dem) = match r {
        Ok((dl, cach, dem)) => {
            let mut to_thua = Vec::with_capacity(dl.to_thua.dai());
            for (k, ds) in dl.to_thua.cac() {
                let mut h = Vec::with_capacity(ds.len());
                for d in ds {
                    let dia_chi = match &d.dia_chi {
                        J::Rong => O1::Trong,
                        J::Chu(s) => O1::Chu(s.clone()),
                        J::Nguyen(n) => O1::Nguyen(*n),
                        J::Thuc(x) => O1::Thuc(*x),
                        J::Dung(b) => O1::Dung(*b),
                        _ => return nhuong("địa chỉ trong file đã xử lý dạng lạ"),
                    };
                    h.push((O1::Nguyen(i64::from(d.dong)), dia_chi));
                }
                to_thua.push((k.clone(), h));
            }
            let doc = DaXuLyDoc::Duoc {
                to_thua,
                so_dong_co_khoa: i64::try_from(dl.so_dong_co_khoa).unwrap_or(i64::MAX),
                nhat_ky: cach.as_ref().map(nhat_ky_doc).unwrap_or_default(),
            };
            (doc, dem)
        }
        Err(Loi::KhongCoSheet(e)) => (DaXuLyDoc::KhongCoSheet(e), None),
        Err(Loi::DaLam(e) | Loi::ThieuCot(e)) => (DaXuLyDoc::Loi(e), None),
        Err(e) => match loi_mo(e) {
            Ngung::Loi(e) => (DaXuLyDoc::Loi(chet(&e)), None),
            n => return Err(n),
        },
    };
    let vao = DaXuLyVao {
        ten: tep::ten(&p),
        duong_dan: tep::chu(&p),
        in_doc,
        doc,
    };
    Ok((vao, dem))
}

/// `OSError` của một file như bản Python.
pub fn loi_tep(p: &Path) -> impl FnOnce(std::io::Error) -> Loi + use<> {
    let p = p.to_path_buf();
    move |e| Loi::Tep(p, e)
}

/// Ghi byte qua file tạm `<tên>.<pid>.tmp` cạnh đích rồi thay (như script); lỗi thì xóa file tạm.
fn ghi_thay(dich: &Path, b: &[u8]) -> cau_hinh::Kq<()> {
    let ten = tep::ten(dich);
    let tam = dich.with_file_name(format!("{}.{}.tmp", tep::than(&ten), std::process::id()));
    let kq = fs::write(&tam, b)
        .map_err(loi_tep(&tam))
        .and_then(|()| fs::rename(&tam, dich).map_err(loi_tep(dich)));
    if kq.is_err() {
        let _ = fs::remove_file(&tam);
    }
    kq
}

/// Phần chữ trước dòng `mau` đầu tiên (các dòng in trước một bước mà bước đó chết giữa chừng).
fn truoc(chu: &str, la_moc: impl Fn(&str, Option<&str>) -> bool) -> String {
    let dong: Vec<&str> = chu.split_inclusive('\n').collect();
    let mut ra = String::new();
    for (i, d) in dong.iter().enumerate() {
        let sau = dong.get(i + 1).map(|x| x.trim_end_matches('\n'));
        if la_moc(d.trim_end_matches('\n'), sau) {
            break;
        }
        ra.push_str(d);
    }
    ra
}

fn chay_kq(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    let tach = tach(ts);
    let run_id = ts
        .lay("--dot")
        .map_or_else(|| Local::now().format("%Y%m%d_%H%M%S").to_string(), str::to_string);
    let (out_arg, log_arg) = (co_gt(ts, "--out-dir"), co_gt(ts, "--log-dir"));
    if tach || out_arg.is_none() || log_arg.is_none() {
        c.ap_dung_dia_ban(ts.lay("--dia-ban"), Some(&run_id))?;
    }
    let out_dir = match out_arg {
        Some(o) => tep::path(o),
        None => thu_muc_dot(&run_id, &c.can_dia_ban()?.dot)?.phan_loai,
    };
    let dm = danh_muc(c)?;
    if tach {
        return chay_tach_thon(c, ts, &out_dir, &dm);
    }
    let log_dir = log_arg.map_or_else(|| out_dir.clone(), tep::path);
    fs::create_dir_all(&out_dir).map_err(loi_tep(&out_dir))?;
    fs::create_dir_all(&log_dir).map_err(loi_tep(&log_dir))?;

    // đọc lười: file sau chỉ đọc khi script đọc tới (đọc file đã xử lý ghi file đệm, LibreOffice tốn thời gian)
    let moi = doc_tdp(c, ts.lay("--moi").unwrap_or_default())?;
    let mut tiep = doc_qua(&moi)?;
    let cu = match co_gt(ts, "--cu") {
        None => None,
        Some(_) if !tiep => Some(TepVao {
            ten: String::new(),
            duong_dan: String::new(),
            in_doc: Vec::new(),
            doc: Doc::Thoat(String::new()),
        }),
        Some(p) => {
            let t = doc_tdp(c, p)?;
            tiep = doc_qua(&t)?;
            Some(t)
        }
    };
    let sheet_dxl = ts.lay("--da-xu-ly-sheet").unwrap_or(DA_XU_LY_SHEET_DEFAULT);
    let (da_xu_ly, dem) = match co_gt(ts, "--da-xu-ly") {
        None => (None, None),
        Some(_) if !tiep => (
            Some(DaXuLyVao {
                ten: String::new(),
                duong_dan: String::new(),
                in_doc: Vec::new(),
                doc: DaXuLyDoc::Loi(String::new()),
            }),
            None,
        ),
        Some(p) => {
            let (v, dem) = doc_da_xu_ly(c, p, sheet_dxl)?;
            (Some(v), dem)
        }
    };
    let file_ra = out_dir.join("PHAN_LOAI_DAT.xlsx");
    let file_nk = log_dir.join("phan_loai.json");
    let v = VaoPhanLoai {
        moi,
        cu,
        da_xu_ly,
        da_xu_ly_sheet: sheet_dxl.to_string(),
        tdp: ts.lay("--tdp").map(str::to_string),
        dot: run_id,
        thoi_gian: Local::now().format("%Y-%m-%dT%H:%M:%S").to_string(),
        file_ra: tep::chu(&file_ra),
        file_nhat_ky: tep::chu(&file_nk),
    };
    let mut kq = phan_loai(&v, &dm).map_err(khong_chac)?;
    let (Some(so), None) = (&kq.so, &kq.thoat) else {
        if let Some(d) = dem {
            d.ghi();
        }
        in_ra(&kq.ra.chu);
        return Err(kq
            .thoat
            .take()
            .map_or_else(|| Ngung::Nhuong("phần tính không ra sổ".into()), loi_thoat));
    };
    let b = so_buoc_1(so)?;
    // nhật ký quy chủ đọc trước khi ghi: dạng chưa chắc thì nhường lúc chưa ghi sổ / file đệm (kiểm chéo 23/11/2026)
    let doc_qc = doc_quy_chu(c, &kq.nhat_ky)?;
    // từ đây không còn nhường trước khi ghi sổ: file đệm của file đã xử lý như bản Python ghi lúc đọc
    if let Some(d) = dem {
        d.ghi();
    }
    if let Err(e) = ghi_thay(&file_ra, &b) {
        in_ra(&kq.ra.chu);
        return Err(Ngung::Loi(e));
    }
    let quy_chu = ap_quy_chu(&file_ra, doc_qc)?;
    ket_thuc(&v, &mut kq, quy_chu);
    if let Some(t) = kq.thoat.take() {
        in_ra(&kq.ra.chu);
        return Err(loi_thoat(t));
    }
    let nk = j_cau_hinh(&kq.nhat_ky);
    if let Err(e) = tep::ghi_json(&file_nk, &nk, 1) {
        in_ra(&truoc(&kq.ra.chu, |d, sau| d.is_empty() && sau == Some(VACH)));
        return Err(Ngung::Loi(e));
    }
    in_ra(&kq.ra.chu);
    if ts.co("--roi-buoc-2") {
        chay_buoc_2(c, &file_ra)?;
    }
    Ok(0)
}

/// Phần đọc của `quy_chu.ap_dung` (nhật ký → giá trị mới nhất của TDP) khi có nhật ký quy chủ. Làm trước khi ghi sổ để `KhongChac` nhường
/// bản Python lúc chưa ghi gì; lỗi như bản Python (nhật ký hỏng…) giữ lại, báo ở [`ap_quy_chu`] sau khi ghi sổ như script.
struct DocQuyChu {
    nk: PathBuf,
    can: Result<Vec<(String, loi::gia::Tu)>, Loi>,
}

fn doc_quy_chu(c: &CauHinh, nhat_ky: &J1) -> Kq<Option<DocQuyChu>> {
    use so_sach::quy_chu::{doc_nhat_ky, moi_nhat};
    let Some(nk) = dia_ban(c).map(|d| d.ban_do_nhat_ky).filter(|p| p.exists()) else {
        return Ok(None);
    };
    let tdp = nhat_ky.lay("tdp").and_then(J1::chu).unwrap_or_default();
    let can = match doc_nhat_ky(&nk).and_then(|d| moi_nhat(&d, Some(tdp))) {
        Ok(v) => Ok(v),
        Err(so_sach::Loi::KhongChac(l)) => return nhuong(format!("quy chủ: {l}")),
        Err(so_sach::Loi::Py(e)) => Err(e),
    };
    Ok(Some(DocQuyChu { nk, can }))
}

/// `quy_chu.ap_dung(output_file, config.BAN_DO_NHAT_KY, tdp)` khi có nhật ký quy chủ (phần đọc: [`doc_quy_chu`]).
fn ap_quy_chu(file_ra: &Path, doc: Option<DocQuyChu>) -> Kq<Option<Result<QuyChu, &'static str>>> {
    use so_sach::quy_chu::ap_file;
    let Some(DocQuyChu { nk, can }) = doc else {
        return Ok(None);
    };
    let ket = (|| -> so_sach::Kq<so_sach::quy_chu::KetQua> {
        let can = can.map_err(so_sach::Loi::Py)?;
        if can.is_empty() || !file_ra.exists() {
            return Ok(so_sach::quy_chu::KetQua {
                o: 0,
                thua: 0,
                thieu: Vec::new(),
            });
        }
        let dau = so_sach::tep::dau(file_ra)?;
        ap_file(file_ra, None, &can, dau)
    })();
    let q = match ket {
        Ok(k) => Ok(QuyChu {
            ten_nhat_ky: tep::ten(&nk),
            o: i64::try_from(k.o).unwrap_or(i64::MAX),
            thua: i64::try_from(k.thua).unwrap_or(i64::MAX),
            thieu: k.thieu,
        }),
        Err(so_sach::Loi::KhongChac(l)) => return nhuong(format!("quy chủ: {l}")),
        Err(so_sach::Loi::Py(e)) => Err(e.ten()),
    };
    Ok(Some(q))
}

/// Bước 2 con chạy bản Rust? Có `BANIN_LENH_RUST` (scripts/lenh_rust.py — lớp bọc chỉ chạy khi biến này bật buoc-1) mà không bật buoc-2
/// thì không: bật riêng Bước 1 thì Bước 2 vẫn là script Python như công tắc nói. Không đặt biến (gọi thẳng nhị phân, bộ so): bản Rust.
fn b2_bat() -> bool {
    match std::env::var("BANIN_LENH_RUST") {
        Ok(v) if !v.trim().is_empty() => v.replace(',', " ").split_whitespace().any(|x| x == "buoc-2"),
        _ => true,
    }
}

/// `chay_buoc_2`: Bước 2 trên kết quả vừa ghi, tiến trình con cùng môi trường; nhị phân này nhường thì chạy script Python.
fn chay_buoc_2(c: &CauHinh, file_ra: &Path) -> Kq<()> {
    in_ra(&format!("{}\n", buoc_1::phan_loai::DONG_BUOC_2));
    let mut doi_so = vec!["--input".to_string(), tep::chu(file_ra)];
    if let Some(d) = c.dia_ban.as_deref().filter(|d| !d.is_empty()) {
        doi_so.extend(["--dia-ban".to_string(), d.to_string()]);
    }
    let chay = |lenh: &mut Command| -> Kq<i32> {
        let tt = lenh
            .stdin(Stdio::null())
            .status()
            .map_err(|e| Ngung::Loi(Loi::Khac("OSError", e.to_string())))?;
        Ok(tt.code().unwrap_or(-1))
    };
    let mut ma = i32::from(MA_NHUONG);
    if b2_bat() {
        let ban_than = std::env::current_exe().map_err(|e| Ngung::Loi(Loi::Khac("OSError", e.to_string())))?;
        ma = chay(Command::new(ban_than).arg("buoc-2").args(&doi_so))?;
    }
    if ma == i32::from(MA_NHUONG) {
        let python = std::env::var_os("BANIN_PYTHON").map_or_else(|| PathBuf::from("python"), PathBuf::from);
        let script = c.goc_du_an.join("scripts").join("2_gcn_tracker.py");
        ma = chay(Command::new(python).args(["-X", "utf8"]).arg(script).args(&doi_so))?;
    }
    if ma != 0 {
        return Err(loi_thoat(loi_buoc_2(ma)));
    }
    Ok(())
}

/// `--tach-theo-thon` / `--tach-theo-thon-cu` (`chay_tach_theo_thon`).
fn chay_tach_thon(c: &CauHinh, ts: &GiaTri, out_dir: &Path, dm: &DanhMuc) -> Kq<u8> {
    let dd = c.can_dia_ban()?;
    let theo_cu = ts.co("--tach-theo-thon-cu");
    let loc = match ts.lay("--loc-chu") {
        None | Some("tat_ca") => None,
        Some(l) => Some(LocChu::doc(l).ok_or_else(|| Ngung::Nhuong("--loc-chu lạ".into()))?),
    };
    let nguon = out_dir.join("PHAN_LOAI_DAT.xlsx");
    let thu_muc = out_dir.join(if theo_cu { "theo_thon_cu" } else { "theo_thon" });
    // file hỏng mà script dừng trước khi đọc (chưa khai tờ…) thì báo như script: đọc trước, xét lỗi đọc sau
    let doc = nguon.exists().then(|| mo(&nguon).and_then(|mut so| sheet_b1_ro(&mut so)));
    let (sheets, loi_doc) = match doc {
        None => (None, None),
        Some(Ok(s)) => (Some(s), None),
        Some(Err(Ngung::Loi(e))) => (Some(Vec::new()), Some(e)),
        Some(Err(n)) => return Err(n),
    };
    let v = VaoTach {
        nguon: sheets,
        to_thon: khai_bao::doc_to_thon(&dd.thon),
        thon_cu: khai_bao::doc_thon_cu(&dd.thon),
        thon: khai_bao::doc_thon(&dd.thon),
        theo_cu,
        loc,
        ban_phat_hanh: c.ban.phat_hanh,
        cap_xa: c.cap_xa(c.dia_ban.as_deref().unwrap_or("")).to_string(),
        thu_muc_ra: tep::chu(&thu_muc),
    };
    let mut ra = Ra::default();
    let (cac_tep, thoat) = chay_tach(&v, dm, &mut ra).map_err(khong_chac)?;
    if let Some(e) = loi_doc {
        if let Some(t) = thoat {
            in_ra(&ra.chu);
            return Err(loi_thoat(t));
        }
        // script mở sổ sau khi in các dòng kiểm và dòng "Đọc …"
        in_ra(&truoc(&ra.chu, |d, sau| {
            d.starts_with("   ✓ ") || d.starts_with("   - Không có thửa nào") || (d.is_empty() && sau == Some(VACH))
        }));
        return Err(Ngung::Loi(e));
    }
    let mut byte = Vec::with_capacity(cac_tep.len());
    for t in &cac_tep {
        byte.push(so_buoc_1(&t.so)?);
    }
    // script tạo thư mục ra ngay trước khi tách (sau dòng "Đọc …")
    if ra.chu.contains("\nĐọc ") {
        fs::create_dir_all(&thu_muc).map_err(loi_tep(&thu_muc))?;
    }
    for (t, b) in cac_tep.iter().zip(&byte) {
        if let Err(e) = ghi_thay(&thu_muc.join(&t.ten_file), b) {
            in_ra(&truoc(&ra.chu, |d, sau| {
                d.starts_with("   ✓ ") || d.starts_with("   - Không có thửa nào") || (d.is_empty() && sau == Some(VACH))
            }));
            return Err(Ngung::Loi(e));
        }
    }
    in_ra(&ra.chu);
    match thoat {
        Some(t) => Err(loi_thoat(t)),
        None => Ok(0),
    }
}
