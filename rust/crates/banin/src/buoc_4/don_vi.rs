//! OCR theo đơn vị (`4_ocr_processor.ocr_theo_don_vi`, hồ sơ GCN + GT, engine 'llm'): [0] sắp xếp + liệt kê nguồn, [1] đối chiếu với hồ sơ
//! đã OCR của địa bàn và danh sách đã làm, [2] tiếp nhận, [3] OCR (`--workers` luồng; tọa độ ô ở một luồng nền), [4] gộp manifest +
//! tong_ket, [5] nối dòng vào mọi bảng rà soát của phiên.
//!
//! Hai giai đoạn: giai đoạn A chỉ đọc (trừ sắp xếp PDF rời của nguồn — việc bản Python cũng làm y hệt, lặp lại không đổi gì) và gom chữ in;
//! gặp dạng bản Rust chưa làm thì nhường (mã 75) — chữ gom bỏ đi, không ghi gì của phiên. Giai đoạn B ghi thật, in từng dòng ngay.
//! Nhường: `--ghi-de`, `--ocr-lai`, `--skip-ocr`, `--engine tesseract`, `--source` là file, ảnh chụp cần ghép, hồ sơ chưa OCR xong ở chính
//! phiên (OCR lại), tong_ket có 'ocr_lai', JSON hồ sơ mà manifest chưa có (bù từ JSON), hồ sơ mới mà bảng đã có dòng máy đọc của mã đó,
//! PDF mà kiểm PDF bản Rust báo lỗi hay có form, `--workers` > 61, ID dòng có chữ số ngoài ASCII, không có pdfium, có lớp chữ mà không
//! có Python cho trợ thủ, có rapidocr mà không dựng được máy đọc.

use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::time::Instant;

use cau_hinh::json::{J, Tu as JTu};
use cau_hinh::nguon::{self, BanOcr};
use cau_hinh::{CauHinh, Loi, tep};
use chrono::{DateTime, Local};
use llm_ocr::{GuiHttp, KetQuaThu, LOI_DUNG_SOM, QUA_TAI, co_khoa, kiem_ket_noi, nha_mac_dinh, thu_model};
use loi::gia::{Tu, V};
use loi::ma::khoa_ma_ho_so as khoa;

use super::canh_bao::{CanhBaoDonDap, Muc as MucCb, gom_canh_bao, vi_du};
use super::dia_ban::DiaBanOcr;
use super::ho_so::{self, Chung, Docs, Tep, chuoi_nguyen_nhan, process_ho_so};
use super::khung::{self, MayKhung};
use super::so_llm;
use super::tiep_nhan::{Muc, ingest_bo_sung};
use super::trang::{Llm, in_dong};
use super::{DiaBanCho, Nhom, TRANG_KEYS, dong_ho_so_loi, dong_tu_json, thu_muc_tam};
use crate::nhuong::{Kq, Ngung, nhuong};

/// `DUNG_SOM`
const DUNG_SOM: &str = "chưa OCR: Bước 4 ngừng nhận hồ sơ mới vì tài khoản trong 9router mất đăng nhập";
const CACH_DUNG_SOM: &str = "đăng nhập lại tài khoản đó trong dashboard 9router (http://localhost:20128/dashboard)";

/// Tham số của lượt.
pub struct ThamSo {
    pub don_vi: String,
    pub dot: String,
    pub source: Option<String>,
    pub khong_sap_xep: bool,
    pub ke_ca_da_lam: bool,
    pub workers: i64,
}

/// Chữ in: gom (giai đoạn A) hay in ngay (giai đoạn B).
struct Ra {
    gom: Option<String>,
}

impl Ra {
    fn in_(&mut self, s: impl AsRef<str>) {
        match &mut self.gom {
            Some(g) => {
                g.push_str(s.as_ref());
                g.push('\n');
            }
            None => in_dong(s.as_ref()),
        }
    }

    fn mo(&mut self) {
        if let Some(g) = self.gom.take() {
            let mut o = std::io::stdout().lock();
            let _ = std::io::Write::write_all(&mut o, g.as_bytes());
            let _ = std::io::Write::flush(&mut o);
        }
    }
}

fn dung(c: String) -> Ngung {
    Ngung::Loi(Loi::Dung(c))
}

fn gio(t: &DateTime<Local>) -> String {
    t.format("%Y-%m-%dT%H:%M:%S").to_string()
}

/// Mục manifest JSON → Muc (`ManifestEntry(**…)`); thiếu ten_file / duong_dan hay giá trị không phải chữ / số → None
fn muc_tu_j(e: &J) -> Option<Muc> {
    let t = e.tu()?;
    let chu = |k: &str| -> Option<String> {
        match t.lay(k) {
            None => Some(String::new()),
            Some(J::Chu(s)) => Some(s.clone()),
            _ => None,
        }
    };
    let so = |k: &str| -> Option<i64> {
        match t.lay(k) {
            None => Some(0),
            Some(J::Nguyen(n)) => Some(*n),
            _ => None,
        }
    };
    t.lay("ten_file")?;
    t.lay("duong_dan")?;
    Some(Muc {
        ten_file: chu("ten_file")?,
        duong_dan: chu("duong_dan")?,
        sha256: chu("sha256")?,
        kich_thuoc: so("kich_thuoc")?,
        ma_ho_so: chu("ma_ho_so")?,
        loai: chu("loai")?,
        ghi_chu_ten: chu("ghi_chu_ten")?,
        so_trang: so("so_trang")?,
        trang_thai: chu("trang_thai")?,
        ly_do: chu("ly_do")?,
        canh_bao: match t.lay("canh_bao") {
            None => Vec::new(),
            Some(J::Ds(d)) => d.iter().map(|x| x.chu().map(str::to_string)).collect::<Option<_>>()?,
            _ => return None,
        },
    })
}

/// `group_by_ho_so`: (mã, docs) theo thứ tự gặp
fn nhom_ho_so(entries: &[Muc]) -> Vec<(String, Docs)> {
    let mut ra: Vec<(String, Docs)> = Vec::new();
    for e in entries
        .iter()
        .filter(|e| e.trang_thai == "ok" && (e.loai == "GCN" || e.loai == "GT"))
    {
        let t = Tep {
            ten_file: e.ten_file.clone(),
            duong_dan: e.duong_dan.clone(),
            sha256: e.sha256.clone(),
            ghi_chu_ten: e.ghi_chu_ten.clone(),
            so_trang: e.so_trang,
        };
        let i = match ra.iter().position(|x| x.0 == e.ma_ho_so) {
            Some(i) => i,
            None => {
                ra.push((e.ma_ho_so.clone(), Docs::default()));
                ra.len() - 1
            }
        };
        if let Some(x) = ra.get_mut(i) {
            if e.loai == "GCN" { &mut x.1.gcn } else { &mut x.1.gt }.push(t);
        }
    }
    ra
}

fn nhom_cua(g: &(String, Docs)) -> Nhom {
    Nhom {
        ma: g.0.clone(),
        gcn: g.1.gcn.iter().map(|t| t.ten_file.clone()).collect(),
        gt: g.1.gt.iter().map(|t| t.ten_file.clone()).collect(),
    }
}

fn muc_tiep_nhan(entries: &[Muc]) -> Vec<MucCb> {
    let mut ra: Vec<MucCb> = entries
        .iter()
        .filter(|e| e.trang_thai != "ok")
        .map(|e| (e.ten_file.clone(), e.ly_do.clone(), e.trang_thai.clone()))
        .collect();
    for e in entries {
        for w in &e.canh_bao {
            ra.push((e.ten_file.clone(), w.clone(), String::new()));
        }
    }
    ra
}

/// `_so_id`
fn so_id(i: &str) -> i64 {
    match i.rsplit_once('#') {
        Some((_, x)) if !x.is_empty() && x.bytes().all(|b| b.is_ascii_digit()) => x.parse().unwrap_or(0),
        _ => 0,
    }
}

/// `int(v or 0)` của tong_ket cũ; dạng bản Python chết / chưa chắc → None
fn int_py(v: Option<&J>) -> Option<i64> {
    match v {
        None => Some(0),
        Some(x) if !x.co() => Some(0),
        Some(J::Nguyen(n)) => Some(*n),
        Some(J::Dung(b)) => Some(i64::from(*b)),
        Some(J::Thuc(x)) if x.is_finite() => Some(x.trunc() as i64),
        Some(J::Chu(s)) => {
            let t = s.trim();
            t.parse::<i64>()
                .ok()
                .filter(|_| t.bytes().all(|b| b.is_ascii_digit() || b == b'-' || b == b'+'))
        }
        _ => None,
    }
}

/// `file_khac_ban_da_ocr(rels, da, nguon)`
fn file_khac_ban_da_ocr(rels: &[String], da: &[BanOcr], nguon_dir: &Path, dot_dir: &Path) -> Result<Vec<String>, String> {
    let ban: Vec<(&str, &str, &str, u64)> = da
        .iter()
        .flat_map(|x| {
            x.pdf
                .iter()
                .map(move |(t, sz)| (x.phien.as_str(), x.thu_muc.as_str(), t.as_str(), *sz))
        })
        .collect();
    let mut khac = Vec::new();
    if ban.is_empty() {
        return Ok(khac);
    }
    for rel in rels {
        let mut f = nguon_dir.to_path_buf();
        for x in rel.split('/') {
            f.push(x);
        }
        let md = std::fs::metadata(&f).ok().filter(std::fs::Metadata::is_file);
        let sz = md.as_ref().map(std::fs::Metadata::len);
        let ten = loi::py::casefold(&nguon::ten_dich(rel));
        let cung: Vec<PathBuf> = ban
            .iter()
            .filter(|b| Some(b.3) == sz)
            .map(|b| dot_dir.join(b.0).join("ho_so").join(b.1).join(b.2))
            .collect();
        let gio_f = md.as_ref().map(tep::gio_sua_ns);
        if cung.iter().any(|c| {
            loi::py::casefold(&tep::ten(c)) == ten
                && std::fs::metadata(c)
                    .ok()
                    .filter(std::fs::Metadata::is_file)
                    .map(|m| tep::gio_sua_ns(&m))
                    == gio_f
        }) {
            continue;
        }
        let sha = if !cung.is_empty() && md.is_some() {
            Some(nguon::sha256_of(&f).map_err(|e| e.to_string())?)
        } else {
            None
        };
        let mut giong = false;
        if let Some(s) = &sha {
            for c in &cung {
                if c.is_file() && &nguon::sha256_of(c).map_err(|e| e.to_string())? == s {
                    giong = true;
                    break;
                }
            }
        }
        if !giong {
            khac.push(rel.clone());
        }
    }
    Ok(khac)
}

/// `ingest.quick_env_check()`
fn moi_truong(c: &CauHinh) -> J {
    let nha = std::env::var_os("USERPROFILE").map(PathBuf::from).unwrap_or_default();
    let tess = [
        PathBuf::from(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        nha.join("AppData")
            .join("Local")
            .join("Programs")
            .join("Tesseract-OCR")
            .join("tesseract.exe"),
    ]
    .into_iter()
    .find(|p| p.exists());
    let tessdata = c.tessdata();
    let mut t = JTu::default();
    t.dat("tesseract", tess.map(|p| tep::chu(&p)).unwrap_or_default());
    t.dat(
        "tessdata",
        if tessdata.join("vie.traineddata").exists() {
            tep::chu(&tessdata)
        } else {
            String::new()
        },
    );
    t.dat(
        "libreoffice",
        cau_hinh::find_libreoffice().map(|p| tep::chu(&p)).unwrap_or_default(),
    );
    t.dat("cwd_trusted", std::env::current_dir().map(|p| tep::chu(&p)).unwrap_or_default());
    J::Tu(t)
}

/// `chon_engine('llm', env)` (Tesseract tắt): in tình trạng, dừng khi không gọi được model.
fn chon_engine(ra: &mut Ra, ds: &[llm_ocr::NhaCoKhoa], env: &mut J) -> Kq<()> {
    ra.in_("   Tesseract: đang tắt (config.TESSERACT_ENABLED = False) — không dự phòng, trang lỗi ghi \"chưa OCR\"");
    let mut loi_eng: Option<String> = if ds.is_empty() {
        Some("không có khóa NINE_ROUTER_API_KEY (setx hoặc .secrets/khoa_api.env)".into())
    } else {
        None
    };
    if !ds.is_empty() {
        let (ok, ly_do) = kiem_ket_noi(ds, &nha_mac_dinh(), 3.0, &GuiHttp).or_else(|_| nhuong("kiểm kết nối 9router dạng lạ"))?;
        if !ok {
            loi_eng = Some(format!("máy này không gọi được model OCR ({ly_do})"));
        }
    }
    let mut thu = "";
    if loi_eng.is_none() {
        match thu_model(ds, 30.0, &GuiHttp).or_else(|_| nhuong("yêu cầu thử 9router dạng lạ"))? {
            KetQuaThu::Dat(_) => thu = "; yêu cầu thử: đạt",
            KetQuaThu::Khong { loai, ly_do } if LOI_DUNG_SOM.contains(&loai) => {
                let cach = match loai {
                    "tai_khoan_9router" => "Đăng nhập lại tài khoản đó trong dashboard 9router (http://localhost:20128/dashboard)",
                    "khong_duoc_phep" => {
                        "Kiểm khóa NINE_ROUTER_API_KEY (setx hoặc .secrets/khoa_api.env) khớp khóa trong dashboard 9router"
                    }
                    _ => {
                        "Kiểm Quota Tracker trong dashboard 9router (http://localhost:20128/dashboard), đợi hạn mức mở lại hoặc thêm model vào combo"
                    }
                };
                return Err(dung(format!(
                    "✗ Model OCR chưa dùng được — yêu cầu thử (chỉ chữ, không gửi ảnh) bị từ chối: {ly_do}. {cach}, rồi bấm OCR mới lần nữa. Chưa tiếp nhận / OCR hồ sơ nào, phiên giữ nguyên"
                )));
            }
            KetQuaThu::Khong { ly_do, .. } => ra.in_(format!(
                "   ⚠ Yêu cầu thử tới model OCR chưa được trả lời ({ly_do}) — vẫn chạy; nếu trang lỗi dồn dập log sẽ báo"
            )),
        }
    }
    if let Some(l) = loi_eng {
        return Err(dung(format!(
            "✗ --engine llm nhưng {l}; Tesseract đang tắt. OCR chỉ chạy ở máy có 9router — chạy \"OCR mới\" ở máy đó; máy này vẫn chạy được Chỉ tạo lại bảng rà soát và rà soát"
        )));
    }
    let nha: Vec<String> = ds
        .iter()
        .map(|n| format!("{} ({} @ {})", n.nha.ten, n.nha.model, n.nha.goc))
        .collect();
    ra.in_(format!(
        "   OCR bằng LLM: {} — ảnh giấy tờ được gửi ra ngoài máy; chờ tối đa {} s/yêu cầu, dò hướng trang: llm, đọc lại dòng viết tay{thu}",
        nha.join(", "),
        super::trang::LLM_TIMEOUT
    ));
    if let J::Tu(t) = env {
        t.dat("ocr_engine", "llm");
    }
    Ok(())
}

/// `ghi_canh_bao_chi_tiet(td, muc, tieu_de)` → 'dot/<phiên>/log/<tên>'
fn ghi_canh_bao_chi_tiet(dot_dir: &Path, muc: &[MucCb], tieu_de: &str) -> Kq<String> {
    let now = Local::now();
    let p = dot_dir
        .join("log")
        .join(format!("canh_bao_tiep_nhan_{}.txt", now.format("%Y%m%d_%H%M%S")));
    let mut s = format!("{tieu_de} — {}\n", now.format("%d/%m/%Y %H:%M"));
    for m in muc {
        s += &format!("{}: {}\n", m.0, m.1);
    }
    let mut b = vec![0xEF, 0xBB, 0xBF];
    b.extend_from_slice(tep::chu_tep(&s).as_bytes());
    tep::ghi_byte(&p, &b)?;
    Ok(format!("dot/{}/log/{}", tep::ten(dot_dir), tep::ten(&p)))
}

/// Một hồ sơ xong của [3]
enum Xong {
    Ok(ho_so::KetQua),
    Loi(String),
}

/// Kết quả [3]
struct KqOcr {
    rows: Vec<Tu>,
    dem: [i64; 9],
    nguyen_nhan: Vec<(String, i64)>,
    /// Số đếm lời gọi model cộng từ mọi hồ sơ, kể cả hồ sơ lỗi giữa chừng (`llm_tong` của bản Python)
    llm: JTu,
    ho_so_loi: Vec<(String, String)>,
    chua_xong: Vec<(String, i64)>,
    t0: DateTime<Local>,
    t1: DateTime<Local>,
}

/// `ocr_cac_ho_so(groups, …, theo_don_vi=True, muc='3', id_dau, chua_xong)`
#[allow(clippy::too_many_arguments)]
fn ocr_cac_ho_so(
    ch: &Chung<'_>,
    groups: &[(String, Docs)],
    ho_so_dir: &Path,
    out_dir: &Path,
    workers: usize,
    id_dau: &HashMap<String, i64>,
    may: Option<&MayKhung>,
    cho: &DiaBanCho,
) -> KqOcr {
    in_dong(&format!(
        "\n[3] Đọc và OCR {} hồ sơ{}...",
        groups.len(),
        if workers > 1 {
            format!(" ({workers} tiến trình song song)")
        } else {
            String::new()
        }
    ));
    let t0 = Local::now();
    let bat_dau = Instant::now();
    let mut kq = KqOcr {
        rows: Vec::new(),
        dem: [0; 9],
        nguyen_nhan: Vec::new(),
        llm: JTu::default(),
        ho_so_loi: Vec::new(),
        chua_xong: Vec::new(),
        t0,
        t1: t0,
    };
    // tọa độ ô: một luồng nền, một máy đọc cho cả lượt
    let (gui_khung, nhan_khung) = mpsc::channel::<(String, PathBuf, Vec<(String, PathBuf)>)>();
    let khung_trang = Arc::new(Mutex::new((0usize, 0usize))); // (số trang tính được, số trang thử tính)
    let khung_xong = Arc::new(std::sync::atomic::AtomicUsize::new(0));
    let can_xem: Arc<Mutex<khung::CanXem>> = Arc::new(Mutex::new(Vec::new())); // CN-8: dòng cần xem (khung::DOI_CHIEU_TRUONG)
    let mut khung_gui = 0usize;
    let n = groups.len();
    let bao = Mutex::new(CanhBaoDonDap::moi(true));
    let hang: Mutex<std::ops::Range<usize>> = Mutex::new(0..n);
    // mỗi hồ sơ xong: (số, kết quả, kênh báo đã xử lý) — luồng OCR chờ luồng chính cộng cảnh báo dồn dập (`bao.them`) rồi mới nhận hồ sơ
    // kế tiếp: như vòng một tiến trình của bản Python, tài khoản 9router mất đăng nhập thì không nhận thêm hồ sơ nào (kiểm chéo 27/11/2026)
    let (gui_xong, nhan_xong) = mpsc::channel::<(usize, Xong, JTu, mpsc::Sender<()>)>();
    let mut bo: Vec<String> = Vec::new();
    std::thread::scope(|s| {
        let kt = Arc::clone(&khung_trang);
        let kx = Arc::clone(&khung_xong);
        let cx = Arc::clone(&can_xem);
        let luong_khung = may.map(|may| {
            s.spawn(move || {
                for (ma, json_p, pdf) in nhan_khung {
                    let _xong = XongKhung(&kx);
                    match khung::tinh_json(may, &json_p, &pdf, khung::DOI_CHIEU_TRUONG) {
                        Ok((t, thu, can)) => {
                            if let Ok(mut k) = kt.lock() {
                                k.0 += t;
                                k.1 += thu;
                            }
                            if let Ok(mut c) = cx.lock() {
                                c.extend(can);
                            }
                        }
                        Err(loai) => in_dong(&format!("   · {ma}: không tính được tọa độ ô ({loai})")),
                    }
                }
            })
        });
        for _ in 0..workers.min(n.max(1)) {
            let gui_xong = gui_xong.clone();
            let (hang, bao) = (&hang, &bao);
            s.spawn(move || {
                let (bao_xong, cho_xong) = mpsc::channel::<()>();
                loop {
                    if bao.lock().is_ok_and(|b| b.dung) {
                        break;
                    }
                    let Some(i) = hang.lock().ok().and_then(|mut h| h.next()) else {
                        break;
                    };
                    let Some((ma, docs)) = groups.get(i) else { break };
                    let d0 = id_dau.get(&khoa(ma)).copied().unwrap_or(1);
                    // sổ đếm lời gọi model của hồ sơ: về luồng chính cả khi hồ sơ lỗi giữa chừng (`e.llm` của bản Python)
                    let so = Mutex::new(JTu::default());
                    let r = match process_ho_so(ch, ma, docs, ho_so_dir, out_dir, d0, true, &so) {
                        Ok(k) => Xong::Ok(k),
                        Err(e) => Xong::Loi(format!("{}: {}", e.0, e.1)),
                    };
                    let so = so.into_inner().unwrap_or_default();
                    if gui_xong.send((i, r, so, bao_xong.clone())).is_err() || cho_xong.recv().is_err() {
                        break;
                    }
                }
            });
        }
        drop(gui_xong);
        let mut da = vec![false; n];
        for (thu, (i, r, so, xong)) in nhan_xong.iter().enumerate() {
            let thu = thu + 1;
            // báo luồng OCR khi rơi khỏi vòng này (đã cộng cảnh báo dồn dập)
            let _bao = BaoXong(xong);
            let Some((ma, docs)) = groups.get(i) else { continue };
            so_llm::cong_dem(&mut kq.llm, Some(&J::Tu(so)));
            if let Some(x) = da.get_mut(i) {
                *x = true;
            }
            match r {
                Xong::Ok(k) => {
                    let st = &k.dem.so;
                    if st[ho_so::LOI] + st[ho_so::THIEU] != 0 {
                        kq.chua_xong.push((ma.clone(), st[ho_so::LOI] + st[ho_so::THIEU]));
                    }
                    for (a, b) in kq.dem.iter_mut().zip(st) {
                        *a += b;
                    }
                    in_dong(&format!(
                        "   • [{thu}/{n}] {ma}: GCN {} file, GT {} file → {} dòng người–thửa; vấn đề: {}  ({:.0} s, tổng {:.1} phút)",
                        docs.gcn.len(),
                        docs.gt.len(),
                        k.rows.len(),
                        k.n_issues,
                        k.dem.giay,
                        bat_dau.elapsed().as_secs_f64() / 60.0
                    ));
                    for (x, c) in &k.dem.nguyen_nhan {
                        match kq.nguyen_nhan.iter_mut().find(|t| &t.0 == x) {
                            Some(t) => t.1 += c,
                            None => kq.nguyen_nhan.push((x.clone(), *c)),
                        }
                    }
                    if let Some(canh) = bao.lock().ok().and_then(|mut b| b.them(thu, st[ho_so::OK], &k.dem.nguyen_nhan)) {
                        in_dong(&canh);
                    }
                    kq.rows.extend(k.rows.iter().map(|r| ho_so::dong_v(r)));
                    if may.is_some() {
                        let pdf: Vec<(String, PathBuf)> = docs
                            .gcn
                            .iter()
                            .chain(&docs.gt)
                            .map(|t| (t.ten_file.clone(), ho_so_dir.join(&t.duong_dan)))
                            .collect();
                        let jp = out_dir
                            .join("ho_so")
                            .join(loi::ma::ten_thu_muc_ho_so(ma))
                            .join(format!("{}.json", nguon::safe_stem(ma)));
                        if gui_khung.send((ma.clone(), jp, pdf)).is_ok() {
                            khung_gui += 1;
                        }
                    }
                }
                Xong::Loi(e) => {
                    let g = nhom_cua(&(ma.clone(), docs.clone()));
                    kq.rows.extend(dong_ho_so_loi(&g, &e, true, cho).unwrap_or_default());
                    in_dong(&format!("   ✗ [{thu}/{n}] {ma}: lỗi khi OCR — {e}"));
                    kq.ho_so_loi.push((ma.clone(), e));
                }
            }
        }
        for (i, x) in da.iter().enumerate() {
            if !x && let Some((ma, _)) = groups.get(i) {
                bo.push(ma.clone());
            }
        }
        drop(gui_khung);
        let con = khung_gui.saturating_sub(khung_xong.load(std::sync::atomic::Ordering::SeqCst));
        if may.is_some() && con != 0 {
            in_dong(&format!("   · Đang tính nốt tọa độ ô cho {con} hồ sơ…"));
        }
        if let Some(l) = luong_khung {
            let _ = l.join();
        }
    });
    if let Ok(can) = can_xem.lock() {
        khung::them_can_xem(&mut kq.rows, &can);
    }
    if let Some(may) = may {
        let (t, thu) = khung_trang.lock().map(|x| *x).unwrap_or((0, 0));
        if t != 0 {
            in_dong(&format!("   · Tọa độ ô: {t} trang, RapidOCR chạy {}", may.ten));
        }
        if thu != 0 && 2 * t <= thu {
            // `toa_do.canh_bao_khung(toa_do.LOI_TRANG, t, thu)` — máy đọc đã nạp trước lượt nên lỗi trang chỉ là ảnh trang / RapidOCR
            in_dong(&format!(
                "   ⚠ Tọa độ ô: chỉ tính được {t}/{thu} trang — ảnh trang hay RapidOCR lỗi; hồ sơ thiếu khung ô trên ảnh, trang Rà soát chỉ \
                 hiện dải ước lượng. Cách sửa: kiểm PDF của phiên còn mở được không, rồi cài lại thư viện: pip install -r requirements.txt \
                 -c constraints.txt, rồi chạy Bước 4 --toa-do cho phiên."
            ));
        }
    }
    for ma in &bo {
        if let Some(g) = groups.iter().find(|g| &g.0 == ma) {
            kq.rows
                .extend(dong_ho_so_loi(&nhom_cua(g), DUNG_SOM, true, cho).unwrap_or_default());
        }
        kq.ho_so_loi.push((ma.clone(), DUNG_SOM.into()));
    }
    if !bo.is_empty() {
        let mut s = bo.clone();
        s.sort();
        in_dong(&format!(
            "   ✗ Ngừng nhận hồ sơ mới: {} hồ sơ chưa OCR ({}) — lần OCR mới sau sẽ làm",
            bo.len(),
            vi_du(&s, 5)
        ));
    }
    kq.rows.sort_by(|a, b| {
        let k = |r: &Tu| {
            (
                r.lay("_ma_ho_so").and_then(V::chu).unwrap_or_default().to_string(),
                r.lay("_id").and_then(V::chu).map_or(0, so_id),
            )
        };
        k(a).cmp(&k(b))
    });
    kq.t1 = Local::now();
    let tong = (kq.t1 - kq.t0).num_milliseconds() as f64 / 1000.0;
    if n > 0 {
        in_dong(&format!(
            "   ⏱ {n} hồ sơ trong {:.1} phút — trung bình {:.0} giây/hồ sơ ({workers} hồ sơ chạy cùng lúc)",
            tong / 60.0,
            tong / n as f64
        ));
    }
    if !kq.llm.0.is_empty() {
        in_dong(&so_llm::dong_tong(&kq.llm, n - bo.len(), kq.dem[ho_so::LLM]));
    }
    let giu = "chỉ hồ sơ chưa OCR xong được OCR lại, hồ sơ đã OCR tốt và bảng đã rà soát giữ nguyên";
    let nn = &kq.nguyen_nhan;
    let theo_nn = if nn.len() > 1 {
        format!(" — theo nguyên nhân: {}", chuoi_nguyen_nhan(nn, &[]))
    } else {
        String::new()
    };
    let dem_nn = |k: &str| nn.iter().find(|x| x.0 == k).map_or(0, |x| x.1);
    if kq.dem[ho_so::HET_HAN_MUC] != 0 {
        in_dong(&format!(
            "\n✗ HẾT HẠN MỨC 9router: {} trang chưa OCR được{theo_nn}.\n   Kiểm Quota Tracker trong dashboard 9router (http://localhost:20128/dashboard), đợi hạn mức mở lại hoặc thêm model vào combo,\n   rồi bấm OCR mới lần nữa (bảng rà soát ghi rõ hồ sơ/trang \"Chưa OCR xong\"): {giu}.",
            kq.dem[ho_so::HET_HAN_MUC]
        ));
    } else if kq.dem[ho_so::CHUA_OCR] != 0 {
        let qua_tai: i64 = QUA_TAI.iter().map(|x| dem_nn(x)).sum();
        let cach: Vec<&str> = [
            (dem_nn("tai_khoan_9router"), "đăng nhập lại tài khoản đó trong dashboard 9router"),
            (dem_nn("khoa_sai"), "kiểm khóa NINE_ROUTER_API_KEY khớp dashboard 9router"),
            (qua_tai, "giảm \"Hồ sơ xử lý song song\", kiểm dashboard 9router"),
        ]
        .into_iter()
        .filter(|x| x.0 != 0)
        .map(|x| x.1)
        .collect();
        let cn = chuoi_nguyen_nhan(nn, &[]);
        in_dong(&format!(
            "\n✗ {} trang chưa OCR được — {} (dòng ✗ từng hồ sơ ở trên); các hồ sơ đó được phân loại \"Chưa OCR xong\": {}bấm OCR mới lần nữa — {giu}.",
            kq.dem[ho_so::CHUA_OCR],
            if cn.is_empty() { "lỗi nhà cung cấp".to_string() } else { cn },
            if cach.is_empty() {
                String::new()
            } else {
                format!("{}, rồi ", cach.join("; "))
            }
        ));
    }
    kq
}

/// Báo luồng OCR (đang chờ) là luồng chính đã xử lý xong kết quả của nó, khi rơi khỏi phạm vi.
struct BaoXong(mpsc::Sender<()>);

impl Drop for BaoXong {
    fn drop(&mut self) {
        let _ = self.0.send(());
    }
}

/// Đếm hồ sơ đã tính xong tọa độ (cả khi lỗi) khi rơi khỏi phạm vi.
struct XongKhung<'a>(&'a std::sync::atomic::AtomicUsize);

impl Drop for XongKhung<'_> {
    fn drop(&mut self) {
        self.0.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
    }
}

/// `tong_ket(...)` (một chỗ cho chạy OCR và dựng lại)
#[allow(clippy::too_many_arguments)]
pub(super) fn tong_ket(
    dot: &str,
    dia_ban: &str,
    trang_thai: &[&str],
    nhom: &[(bool, bool)],
    rows: &[Tu],
    stats: &[i64; 9],
    llm: &JTu,
    env: J,
    t: Option<(DateTime<Local>, DateTime<Local>)>,
    ghi_chu: &str,
    ho_so_loi: &[(String, String)],
) -> Kq<JTu> {
    let dem_tt = |x: &str| J::Nguyen(i64::try_from(trang_thai.iter().filter(|s| **s == x).count()).unwrap_or(0));
    let so = |n: usize| J::Nguyen(i64::try_from(n).unwrap_or(0));
    let mut du_cdij = 0;
    for r in rows {
        du_cdij += usize::from(super::du(r)?);
    }
    let co_van_de = rows.iter().filter(|r| r.lay("_issues").is_some_and(V::co)).count();
    let mut d = JTu::default();
    d.dat("batch_id", dot);
    d.dat("dot", dot);
    d.dat("dia_ban", dia_ban);
    d.dat("thoi_gian", gio(&Local::now()));
    d.dat("moi_truong", env);
    d.dat("pdf_hop_le", dem_tt("ok"));
    d.dat("pdf_bo_qua", dem_tt("bo_qua"));
    d.dat("pdf_loi", dem_tt("loi"));
    d.dat("ho_so", so(nhom.len()));
    for (k, v) in TRANG_KEYS.iter().zip(stats) {
        d.dat(k, J::Nguyen(*v));
    }
    d.dat("ho_so_du_gcn_gt", so(nhom.iter().filter(|g| g.0 && g.1).count()));
    d.dat("ho_so_chi_gcn", so(nhom.iter().filter(|g| g.0 && !g.1).count()));
    d.dat("ho_so_chi_gt", so(nhom.iter().filter(|g| g.1 && !g.0).count()));
    d.dat("ocr_bat_dau", t.map(|x| gio(&x.0)).unwrap_or_default());
    d.dat("ocr_ket_thuc", t.map(|x| gio(&x.1)).unwrap_or_default());
    // round((t1 - t0).total_seconds()): làm tròn nửa chẵn
    let giay = t.map_or(0, |x| {
        let s = (x.1 - x.0).num_microseconds().unwrap_or(0) as f64 / 1e6;
        let r = s.round();
        let r = if (s - s.trunc()).abs() == 0.5 && r % 2.0 != 0.0 {
            r - s.signum()
        } else {
            r
        };
        r as i64
    });
    d.dat("ocr_tong_giay", J::Nguyen(giay));
    d.dat("dong_sau_tach", so(rows.len()));
    d.dat("du_CDIJ", so(du_cdij));
    d.dat("can_bo_sung", so(rows.len() - du_cdij));
    d.dat("dong_co_van_de", so(co_van_de));
    if !llm.0.is_empty() {
        d.dat("llm", J::Tu(llm.clone()));
    }
    if !ghi_chu.is_empty() {
        d.dat("ghi_chu", ghi_chu);
    }
    if !ho_so_loi.is_empty() {
        d.dat(
            "ho_so_loi",
            J::Tu(JTu(ho_so_loi.iter().map(|(k, v)| (k.clone(), J::Chu(v.clone()))).collect())),
        );
    }
    Ok(d)
}

/// Phần đã kiểm của giai đoạn A, cho giai đoạn B.
struct KeHoach {
    nguon_dir: PathBuf,
    moi: Vec<(String, Vec<String>)>,
    sai: Vec<(String, String)>,
    zips: Vec<String>,
    thay: Vec<(String, Vec<String>, String)>,
    bo_qua_n: usize,
    da_lam_bo: Vec<(String, Vec<i64>)>,
    da_lam_ten: String,
    muc0: Vec<MucCb>,
    tieu_de0: String,
    env: J,
    llm: Llm,
    dia_ban: DiaBanOcr,
    cho: DiaBanCho,
    may: Option<MayKhung>,
}

/// Chạy cả lượt → mã thoát (lỗi dừng: Ngung::Loi; nhường: Ngung::Nhuong trước khi ghi gì của phiên).
pub fn chay(c: &CauHinh, ts: &ThamSo, dia_ban_ten: &str, td: &cau_hinh::duong_dan::Phien, dau: String) -> Kq<u8> {
    let mut ra = Ra { gom: Some(dau) };
    let kh = match giai_doan_a(c, ts, td, &mut ra)? {
        Some(k) => k,
        None => {
            ra.mo();
            return Ok(0);
        }
    };
    ra.mo();
    giai_doan_b(c, ts, dia_ban_ten, td, kh)
}

fn giai_doan_a(c: &CauHinh, ts: &ThamSo, td: &cau_hinh::duong_dan::Phien, ra: &mut Ra) -> Kq<Option<KeHoach>> {
    let dd = c.can_dia_ban()?;
    let nguon_dir = match &ts.source {
        Some(s) => tep::path(s),
        None => cau_hinh::phien::thu_muc_nguon(&ts.don_vi, &dd.input_ho_so)?,
    };
    ra.in_(format!("   Đơn vị OCR: {} — nguồn {}", ts.don_vi, tep::chu(&nguon_dir)));
    let chu_phien = cau_hinh::phien::don_vi_khac_cua_phien(&td.manifest, &ts.don_vi);
    if !chu_phien.is_empty() {
        return Err(dung(format!(
            "✗ Phiên {} đang là phiên OCR của đơn vị \"{chu_phien}\" — đơn vị \"{}\" ra cùng mã phiên (tên chỉ khác dấu / ký tự) nhưng hồ sơ nằm ở thư mục khác: dừng, không OCR, để hồ sơ hai đơn vị không dồn vào một bảng rà soát và Ép chạy lại của đơn vị này không dời mất kết quả của đơn vị kia. Đổi tên một thôn / tổ cho khác chữ ({}), hoặc chạy dòng lệnh với --dot <mã phiên khác>",
            ts.dot,
            ts.don_vi,
            c.cau_khai_dia_ban("thon")
        )));
    }
    ra.in_("\n[0] Sắp xếp và liệt kê hồ sơ của đơn vị");
    if nguon_dir.is_file() {
        return Err(dung(
            "✗ --don-vi: nguồn phải là thư mục của đơn vị (ZIP tải lên qua giao diện được giải nén vào đó)".into(),
        ));
    }
    let la_dir = nguon_dir.is_dir();
    if la_dir && !nguon::ke_hoach_ghep_anh(&nguon::cac_file(&nguon_dir, true)).0.is_empty() {
        return nhuong("nguồn có ảnh chụp cần ghép thành PDF");
    }
    // sắp xếp: việc bản Python cũng làm y hệt (lặp lại không đổi gì)
    let res = if la_dir && !ts.khong_sap_xep {
        nguon::sap_xep_cay(&nguon_dir)?
    } else {
        Vec::new()
    };
    let files: Vec<String> = if la_dir { nguon::cac_file(&nguon_dir, false) } else { Vec::new() };
    let mut canh0: Vec<MucCb> = Vec::new();
    let mut moved: Vec<&String> = Vec::new();
    for (name, sub, note) in &res {
        if let Some(sub) = sub {
            if note.is_empty() {
                ra.in_(format!("   ✓ {name} → {sub}/{}", nguon::ten_dich(name)));
                moved.push(sub);
            } else {
                canh0.push((name.clone(), note.clone(), String::new()));
            }
        }
    }
    for ln in gom_canh_bao(&canh0) {
        ra.in_(ln);
    }
    if !moved.is_empty() {
        let tm: HashSet<&String> = moved.iter().copied().collect();
        ra.in_(format!("   Đã xếp {} file vào {} thư mục hồ sơ", moved.len(), tm.len()));
    }
    let ng = nguon::phan_tich_nguon(&files);
    let ho_so: Vec<(String, Vec<String>)> = ng.ho_so.cac().to_vec();
    ra.in_(format!(
        "   Nguồn có {} hồ sơ ({} PDF)",
        ho_so.len(),
        ho_so.iter().map(|x| x.1.len()).sum::<usize>()
    ));
    let mut muc_nguon: Vec<MucCb> = ng.sai.iter().map(|(r, w)| (r.clone(), w.clone(), "bo_qua".to_string())).collect();
    muc_nguon.extend(
        ng.zip
            .iter()
            .map(|r| (r.clone(), "ZIP trong thư mục đơn vị không được đọc".to_string(), String::new())),
    );
    for ln in gom_canh_bao(&muc_nguon) {
        ra.in_(ln);
    }
    let mut muc0 = canh0;
    muc0.extend(muc_nguon);
    let tieu_de0 = format!(
        "Bước 4 — cảnh báo sắp xếp / liệt kê nguồn của đơn vị {} ({})",
        ts.don_vi,
        tep::chu(&nguon_dir)
    );

    ra.in_("\n[1] Đối chiếu với hồ sơ đã OCR của địa bàn (mọi phiên) và danh sách đã làm");
    let mut ho_so = ho_so;
    let (dl, canh_dl) = if ts.ke_ca_da_lam {
        (None, String::new())
    } else {
        let mut bao = |s: &str| ra.in_(s);
        cau_hinh::da_lam::hay_none(c, &dd.dia_ban, &dd.input_excel, &mut bao)?
    };
    if !canh_dl.is_empty() {
        ra.in_(format!("   ⚠ {canh_dl}"));
    }
    let mut da_lam_bo: Vec<(String, Vec<i64>)> = Vec::new();
    let mut da_lam_cau: Vec<String> = Vec::new();
    if let Some(dl) = &dl {
        for (ma, _) in &ho_so {
            if dl.co_ma(ma) {
                let ds = dl.dong_cua_ma(ma);
                da_lam_cau.push(format!("{ma} ({})", cau_hinh::da_lam::cau_dong(ds, 3)));
                da_lam_bo.push((ma.clone(), ds.iter().map(|d| i64::from(d.dong)).collect()));
            }
        }
        ho_so.retain(|(m, _)| !da_lam_bo.iter().any(|x| &x.0 == m));
        if !da_lam_bo.is_empty() {
            ra.in_(format!(
                "   • {} hồ sơ đã có trong {} (đã làm) — không OCR: {}{}; muốn OCR: --ke-ca-da-lam",
                da_lam_bo.len(),
                dl.ten(),
                da_lam_cau.iter().take(30).cloned().collect::<Vec<_>>().join(", "),
                if da_lam_bo.len() > 30 {
                    format!(" … (+{})", da_lam_bo.len() - 30)
                } else {
                    String::new()
                }
            ));
        } else {
            ra.in_(format!(
                "   • Danh sách đã làm {}: không hồ sơ nào của nguồn có trong đó",
                dl.tom_tat()
            ));
        }
    }
    let ma_ds: Vec<String> = ho_so.iter().map(|x| x.0.clone()).collect();
    let da = if ho_so.is_empty() {
        cau_hinh::tep::TuDien::default()
    } else {
        nguon::ho_so_da_ocr(Some(&ma_ds), &dd.dot)?
    };
    let tk0 = if td.tong_ket.exists() { tep::json(&td.tong_ket) } else { None };
    if tk0.as_ref().and_then(|t| t.lay("ocr_lai")).is_some_and(J::co) {
        return nhuong("tong_ket có ocr_lai (hồ sơ đã OCR lại)");
    }
    let cx_tk: HashSet<String> = tk0
        .as_ref()
        .and_then(|t| t.lay("ho_so_chua_xong"))
        .and_then(J::tu)
        .map(|t| t.0.iter().map(|(k, _)| khoa(k)).collect())
        .unwrap_or_default();
    let mut moi: Vec<(String, Vec<String>)> = Vec::new();
    let mut bo_qua: Vec<(String, Vec<BanOcr>)> = Vec::new();
    let mut thay: Vec<(String, Vec<String>, String)> = Vec::new();
    for (ma, rels) in &ho_so {
        let Some(d) = da.lay(&khoa(ma)).filter(|d| !d.is_empty()) else {
            moi.push((ma.clone(), rels.clone()));
            continue;
        };
        if cx_tk.contains(&khoa(ma)) && d.iter().any(|x| x.phien == ts.dot) {
            return nhuong("hồ sơ chưa OCR xong ở chính phiên (OCR lại)");
        }
        let khac = file_khac_ban_da_ocr(rels, d, &nguon_dir, &dd.dot).map_err(|e| Ngung::Loi(Loi::Khac("OSError", e)))?;
        if !khac.is_empty() {
            thay.push((ma.clone(), khac, d.first().map(|x| x.phien.clone()).unwrap_or_default()));
        }
        bo_qua.push((ma.clone(), d.clone()));
    }
    let mut theo_phien: Vec<(String, Vec<String>)> = Vec::new();
    for (ma, d) in &bo_qua {
        let mut ph: Vec<String> = Vec::new();
        for x in d {
            if !ph.contains(&x.phien) {
                ph.push(x.phien.clone());
            }
        }
        let k = ph.join(", ");
        match theo_phien.iter_mut().find(|x| x.0 == k) {
            Some(x) => x.1.push(ma.clone()),
            None => theo_phien.push((k, vec![ma.clone()])),
        }
    }
    for (p, mas) in &theo_phien {
        ra.in_(format!(
            "   • {} hồ sơ đã OCR ở phiên {p} — bỏ qua: {}{}",
            mas.len(),
            mas.iter().take(30).cloned().collect::<Vec<_>>().join(", "),
            if mas.len() > 30 {
                format!(" … (+{})", mas.len() - 30)
            } else {
                String::new()
            }
        ));
    }
    for (ma, khac, phien) in &thay {
        ra.in_(format!(
            "   ⚠ {ma} đã OCR ở phiên {phien} nhưng nguồn có PDF khác bản đã OCR ({}) — bỏ qua, chưa OCR lại; muốn OCR lại cả đơn vị: \"Ép chạy lại\" (--ghi-de)",
            khac.join(", ")
        ));
    }
    let ds_moi: Vec<String> = moi.iter().map(|x| x.0.clone()).collect();
    ra.in_(format!(
        "   → {} hồ sơ chưa OCR{}",
        moi.len(),
        if moi.is_empty() {
            String::new()
        } else {
            format!(
                ": {}{}",
                ds_moi.iter().take(30).cloned().collect::<Vec<_>>().join(", "),
                if moi.len() > 30 { " …" } else { "" }
            )
        }
    ));
    let cu = td.ket_qua_ocr_cu();
    let co_phien = !cu.is_empty() || da.cac().iter().any(|(_, ds)| ds.iter().any(|x| x.phien == ts.dot));
    if moi.is_empty() && !co_phien {
        // KHÔNG CÓ HỒ SƠ MỚI (bản Python: `not moi and not lam_lai and (ghi_de or not co_phien)`)
        if !muc0.is_empty() && td.dot.exists() {
            ra.in_(format!(
                "   Danh sách đầy đủ cảnh báo ở [0]: {}",
                ghi_canh_bao_chi_tiet(&td.dot, &muc0, &tieu_de0)?
            ));
        } else if !muc0.is_empty() {
            let mut s = "   Cảnh báo ở [0] (đầy đủ):".to_string();
            for m in &muc0 {
                s += &format!("\n     {}: {}", m.0, m.1);
            }
            ra.in_(s);
        }
        khong_co_moi(
            ra,
            ts,
            &nguon_dir,
            &thay,
            &da_lam_bo,
            dl.as_ref().map(|d| d.ten()).unwrap_or_default(),
        );
        return Ok(None);
    }
    if moi.is_empty() {
        // bản Python vẫn gộp manifest / tong_ket và nối bảng (bù dòng còn thiếu) dù không OCR gì: chưa làm bản Rust
        return nhuong("không có hồ sơ mới nhưng phiên đã có kết quả (gộp / nối bù)");
    }
    // --- các kiểm của bản Rust trước khi ghi gì
    if ts.workers > 61 {
        // bản Python: ProcessPoolExecutor trên Windows từ chối max_workers > 61 (ValueError sau khi đã tiếp nhận) — làm như bản Python
        return nhuong("--workers > 61 (bản Python báo lỗi)");
    }
    let mut env = moi_truong(c);
    let tep_pdf = super::pdf::tim(&c.goc_du_an).ok_or(Ngung::Nhuong("không thấy thư viện pdfium".into()))?;
    super::pdf::nap(&tep_pdf).map_err(Ngung::Nhuong)?;
    let py = python_du_an(&c.goc_du_an);
    for (_, rels) in &moi {
        for rel in rels {
            let mut f = nguon_dir.clone();
            for x in rel.split('/') {
                f.push(x);
            }
            let (_, l) = cau_hinh::pdf::inspect_pdf(&f);
            match super::pdf::mo_duoc(&f) {
                Err(super::pdf::Loi::Nhuong(ly_do)) => return nhuong(ly_do),
                Err(_) => return nhuong("PDF lỗi (câu lỗi bản Rust có thể khác pypdf / pypdfium2)"),
                Ok(()) if !l.is_empty() => return nhuong("PDF lỗi (câu lỗi bản Rust có thể khác pypdf / pypdfium2)"),
                Ok(()) => {}
            }
            if super::pdf::co_chu(&f).unwrap_or(true) && py.is_none() {
                return nhuong("PDF có lớp chữ mà không có Python cho trợ thủ lớp chữ");
            }
        }
    }
    // hồ sơ có JSON mà manifest chưa có (bù từ JSON) → nhường
    let mf_cu = if td.manifest.exists() { tep::json(&td.manifest) } else { None };
    let mut co_mf: HashSet<String> = HashSet::new();
    if let Some(m) = &mf_cu {
        let files = m.lay("files").and_then(J::ds).unwrap_or_default();
        let mut ds = Vec::new();
        for e in files {
            ds.push(muc_tu_j(e).ok_or(Ngung::Nhuong("manifest cũ có mục dạng lạ".into()))?);
        }
        co_mf = nhom_ho_so(&ds).into_iter().map(|g| khoa(&g.0)).collect();
    }
    for p in nguon::tim_json_ho_so(&td.dot) {
        let tm = p.parent().map(tep::ten).unwrap_or_default();
        if !co_mf.contains(&khoa(&tm)) && !moi.iter().any(|m| khoa(&m.0) == khoa(&tm)) {
            return nhuong("JSON hồ sơ mà manifest chưa có (bù từ JSON)");
        }
    }
    // số ID dòng đầu: hồ sơ mới mà bảng đã có dòng máy đọc của mã → nhường
    for x in cau_hinh::phien::cac_bang_ra_soat(&td.dot) {
        let ids = match so_sach::ra_soat::cac_id(&x) {
            Ok(i) => i,
            Err(so_sach::Loi::Py(Loi::Tep(_, e))) if e.kind() == std::io::ErrorKind::PermissionDenied => {
                return Err(dung(format!(
                    "✗ Không đọc được bảng rà soát {} ({e}) — đóng file trong Excel rồi bấm OCR mới lần nữa; chưa OCR gì",
                    tep::ten(&x)
                )));
            }
            Err(_) => return nhuong("bảng rà soát đọc lỗi"),
        };
        for i in ids {
            // '<Mã>#<n>' mà n có chữ số ngoài ASCII: `str.isdigit()` / `\d` của bản Python nhận (int() đọc được hay ném lỗi), bản Rust không
            if i.rsplit_once('#')
                .is_some_and(|(_, n)| !n.is_ascii() && n.chars().all(char::is_numeric))
            {
                return nhuong("ID dòng có chữ số ngoài ASCII");
            }
            if so_id(&i) != 0
                && let Some((m, _)) = i.rsplit_once('#')
                && moi.iter().any(|x| khoa(&x.0) == khoa(m))
            {
                return nhuong("hồ sơ mới mà bảng đã có dòng máy đọc của mã");
            }
        }
    }
    let ds = co_khoa(&nha_mac_dinh(), |b| c.bien(b));
    let ds = goc_thu(ds);
    chon_engine(ra, &ds, &mut env)?;
    let may = khung::chuan_bi(&c.goc_du_an).map_err(Ngung::Nhuong)?;
    let dia_ban = DiaBanOcr::doc(c, Some(&ts.don_vi)).map_err(|l| Ngung::Nhuong(l.into()))?;
    let cho = DiaBanCho {
        ma_xa: c.doc_ma_xa(None, None),
        bang: cau_hinh::khai_bao::bang_quy_doi(c.quy_doi_to(None, None).as_ref()).or_else(|_| nhuong("bảng quy đổi tờ"))?,
        don_vi: Some(ts.don_vi.clone()),
    };
    Ok(Some(KeHoach {
        nguon_dir,
        moi,
        sai: ng.sai.clone(),
        zips: ng.zip.clone(),
        thay,
        bo_qua_n: bo_qua.len(),
        da_lam_bo,
        da_lam_ten: dl.as_ref().map(|d| d.ten()).unwrap_or_default(),
        muc0,
        tieu_de0,
        env,
        llm: Llm {
            ds,
            python: py.unwrap_or_default(),
            goc_du_an: c.goc_du_an.clone(),
        },
        dia_ban,
        cho,
        may,
    }))
}

/// Biến chỉ để thử (bộ so với máy chủ LLM giả): đổi gốc API của mọi nhà cung cấp.
fn goc_thu(mut ds: Vec<llm_ocr::NhaCoKhoa>) -> Vec<llm_ocr::NhaCoKhoa> {
    if let Some(g) = std::env::var_os("BANIN_LLM_GOC_THU").filter(|x| !x.is_empty()) {
        for n in &mut ds {
            n.nha.goc = g.to_string_lossy().into_owned();
        }
    }
    ds
}

/// Python của dự án (như máy thợ chọn): BANIN_PYTHON, .venv, python trên PATH
fn python_du_an(goc: &Path) -> Option<PathBuf> {
    if let Some(p) = std::env::var_os("BANIN_PYTHON").filter(|p| !p.is_empty()) {
        return Some(PathBuf::from(p));
    }
    let venv = goc.join(".venv").join("Scripts").join("python.exe");
    if venv.is_file() {
        return Some(venv);
    }
    std::env::var_os("PATH").and_then(|path| std::env::split_paths(&path).map(|d| d.join("python.exe")).find(|p| p.is_file()))
}

fn khong_co_moi(
    ra: &mut Ra,
    ts: &ThamSo,
    nguon_dir: &Path,
    thay: &[(String, Vec<String>, String)],
    da_lam_bo: &[(String, Vec<i64>)],
    dl_ten: String,
) {
    let gach = "=".repeat(80);
    ra.in_(format!("\n{gach}"));
    ra.in_(format!(
        "✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR (đơn vị {}; tải hồ sơ vào {} rồi chạy lại){}{}",
        ts.don_vi,
        tep::chu(nguon_dir),
        if thay.is_empty() {
            String::new()
        } else {
            format!(
                "; {} hồ sơ đã OCR có PDF khác bản đã OCR bị bỏ qua — muốn OCR lại: Ép chạy lại (--ghi-de)",
                thay.len()
            )
        },
        if da_lam_bo.is_empty() {
            String::new()
        } else {
            format!("; {} hồ sơ đã làm ({dl_ten}) không OCR", da_lam_bo.len())
        }
    ));
    ra.in_(gach);
}

/// `_sap_dong`
fn sap_dong(rows: &mut [Tu]) {
    rows.sort_by(|a, b| {
        let k = |r: &Tu| {
            let x = r.lay("_id").and_then(V::chu).unwrap_or_default();
            let n = x.rsplit('#').next().unwrap_or_default();
            let n: i64 = if !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit()) {
                n.parse().unwrap_or(0)
            } else {
                1_000_000
            };
            (r.lay("_ma_ho_so").and_then(V::chu).unwrap_or_default().to_string(), n)
        };
        k(a).cmp(&k(b))
    });
}

#[allow(clippy::too_many_lines)]
fn giai_doan_b(c: &CauHinh, ts: &ThamSo, dia_ban_ten: &str, td: &cau_hinh::duong_dan::Phien, kh: KeHoach) -> Kq<u8> {
    let out_dir = &td.dot;
    std::fs::create_dir_all(out_dir).map_err(|e| Loi::Tep(out_dir.clone(), e))?;
    if !kh.muc0.is_empty() {
        in_dong(&format!(
            "   Danh sách đầy đủ cảnh báo ở [0]: {}",
            ghi_canh_bao_chi_tiet(out_dir, &kh.muc0, &kh.tieu_de0)?
        ));
    }
    let chon: Vec<String> = kh.moi.iter().flat_map(|x| x.1.clone()).collect();
    in_dong(&format!(
        "\n[2] Tiếp nhận {} hồ sơ chưa OCR → {} (mỗi hồ sơ một thư mục, cạnh hồ sơ đã có)",
        kh.moi.len(),
        tep::chu(&td.ho_so)
    ));
    let entries = ingest_bo_sung(&kh.nguon_dir, &td.ho_so, &chon).map_err(|e| Ngung::Loi(Loi::Khac("OSError", e)))?;
    let groups = nhom_ho_so(&entries);
    let dem_tt = |x: &str| entries.iter().filter(|e| e.trang_thai == x).count();
    in_dong(&format!(
        "   PDF hợp lệ: {} → {} hồ sơ ({} đủ GCN+GT); bỏ qua: {}; lỗi: {}",
        dem_tt("ok"),
        groups.len(),
        groups.iter().filter(|g| !g.1.gcn.is_empty() && !g.1.gt.is_empty()).count(),
        dem_tt("bo_qua"),
        dem_tt("loi")
    ));
    let mt = muc_tiep_nhan(&entries);
    for ln in gom_canh_bao(&mt) {
        in_dong(&ln);
    }
    if !mt.is_empty() {
        in_dong("   (danh sách đầy đủ: sheet \"File bỏ qua - cảnh báo\" của bảng rà soát)");
    }
    let workers = usize::try_from(ts.workers.max(1)).unwrap_or(1);
    let ch = Chung {
        llm: &kh.llm,
        dia_ban: &kh.dia_ban,
        thu_muc_tam: &thu_muc_tam(),
        nam_nay: i64::from(chrono::Datelike::year(&Local::now()) % 100),
        may: kh.may.as_ref(),
    };
    let id_dau: HashMap<String, i64> = HashMap::new();
    let kq = if groups.is_empty() {
        let t = Local::now();
        KqOcr {
            rows: Vec::new(),
            dem: [0; 9],
            nguyen_nhan: Vec::new(),
            llm: JTu::default(),
            ho_so_loi: Vec::new(),
            chua_xong: Vec::new(),
            t0: t,
            t1: t,
        }
    } else {
        ocr_cac_ho_so(&ch, &groups, &td.ho_so, out_dir, workers, &id_dau, kh.may.as_ref(), &kh.cho)
    };

    // [4] gộp manifest + tong_ket
    in_dong(&format!("\n[4] Gộp manifest.json + tong_ket.json của phiên {}", ts.dot));
    let mf_cu = if td.manifest.exists() { tep::json(&td.manifest) } else { None };
    let tk_cu = if td.tong_ket.exists() { tep::json(&td.tong_ket) } else { None };
    let mut nguon_bo: Vec<Muc> = kh
        .sai
        .iter()
        .map(|(rel, why)| Muc {
            ten_file: rel.clone(),
            trang_thai: "bo_qua".into(),
            ly_do: format!("{why} (trong thư mục đơn vị, không tiếp nhận)"),
            ..Muc::default()
        })
        .collect();
    nguon_bo.extend(kh.zips.iter().map(|rel| Muc {
        ten_file: rel.clone(),
        trang_thai: "bo_qua".into(),
        ly_do: "ZIP trong thư mục đơn vị không được đọc — tải ZIP qua giao diện hoặc giải nén".into(),
        ..Muc::default()
    }));
    for (ma, ds, phien) in &kh.thay {
        for rel in ds {
            nguon_bo.push(Muc {
                ten_file: rel.clone(),
                ma_ho_so: ma.clone(),
                trang_thai: "bo_qua".into(),
                ly_do: format!("Hồ sơ đã OCR ở phiên {phien}; file khác bản đã OCR — chưa OCR lại (Ép chạy lại để OCR lại cả đơn vị)"),
                ..Muc::default()
            });
        }
    }
    let mut lan = JTu::default();
    lan.dat("thoi_gian", gio(&Local::now()));
    lan.dat("ho_so_moi", J::Nguyen(i64::try_from(groups.len()).unwrap_or(0)));
    lan.dat("ho_so_loi", J::Nguyen(i64::try_from(kq.ho_so_loi.len()).unwrap_or(0)));
    lan.dat("da_ocr_bo_qua", J::Nguyen(i64::try_from(kh.bo_qua_n).unwrap_or(0)));
    lan.dat("file_khac_bo_qua", J::Nguyen(i64::try_from(kh.thay.len()).unwrap_or(0)));
    lan.dat("ghi_de", false);
    if !kq.llm.0.is_empty() {
        lan.dat("llm", J::Tu(kq.llm.clone()));
    }
    let lan = J::Tu(lan);
    // gop_manifest
    let luc = gio(&Local::now());
    let khoa_e = |e: &J| -> (String, String) {
        (
            loi::py::casefold(&J::str_hoac(e.lay("duong_dan")).replace('\\', "/")),
            J::str_hoac(e.lay("ten_file")),
        )
    };
    let moi_j: Vec<J> = entries.iter().map(Muc::json).collect();
    let k_moi: HashSet<(String, String)> = moi_j.iter().filter(|e| e.lay("duong_dan").is_some_and(J::co)).map(khoa_e).collect();
    let cu_j = mf_cu.clone().unwrap_or(J::Tu(JTu::default()));
    let mut files: Vec<J> = cu_j
        .lay("files")
        .and_then(J::ds)
        .unwrap_or_default()
        .iter()
        .filter(|e| e.lay("duong_dan").is_some_and(J::co) && !k_moi.contains(&khoa_e(e)))
        .cloned()
        .collect();
    files.extend(moi_j);
    files.extend(nguon_bo.iter().map(Muc::json));
    let mut lan_chay: Vec<J> = cu_j.lay("lan_chay").and_then(J::ds).map(<[J]>::to_vec).unwrap_or_default();
    let mut mf = JTu::default();
    mf.dat("batch_id", ts.dot.as_str());
    mf.dat("dot", ts.dot.as_str());
    mf.dat("dia_ban", dia_ban_ten);
    mf.dat("don_vi", ts.don_vi.as_str());
    mf.dat("nguon", tep::chu(&kh.nguon_dir));
    mf.dat("thu_muc", tep::chu(&td.ho_so));
    mf.dat(
        "thoi_gian",
        cu_j.lay("thoi_gian").filter(|x| x.co()).cloned().unwrap_or(J::Chu(luc.clone())),
    );
    mf.dat("cap_nhat", luc);
    mf.dat("moi_truong", kh.env.clone());
    mf.dat("files", J::Ds(files.clone()));
    let lam = !groups.is_empty();
    if lam {
        lan_chay.push(lan.clone());
    }
    mf.dat("lan_chay", J::Ds(lan_chay));
    let mut entries_all = Vec::new();
    for e in &files {
        entries_all.push(muc_tu_j(e).ok_or(Ngung::Loi(Loi::Khac("TypeError", "mục manifest dạng lạ".into())))?);
    }
    let groups_all = nhom_ho_so(&entries_all);
    let co_g = |m: &str| groups_all.iter().any(|g| g.0 == m);
    // gop_tong_ket
    let cu_tk = tk_cu.clone().unwrap_or(J::Tu(JTu::default()));
    let da_thu: HashSet<&str> = groups.iter().map(|g| g.0.as_str()).collect();
    let loi_cu: Vec<(String, J)> = cu_tk.lay("ho_so_loi").and_then(J::tu).map(|t| t.0.clone()).unwrap_or_default();
    let mut loi: Vec<(String, String)> = Vec::new();
    for (m, v) in &loi_cu {
        if !da_thu.contains(m.as_str()) && co_g(m) {
            loi.push((
                m.clone(),
                v.chu()
                    .map(str::to_string)
                    .ok_or(Ngung::Loi(Loi::Khac("TypeError", "ho_so_loi lạ".into())))?,
            ));
        }
    }
    for (m, v) in &kq.ho_so_loi {
        match loi.iter_mut().find(|x| &x.0 == m) {
            Some(x) => x.1 = v.clone(),
            None => loi.push((m.clone(), v.clone())),
        }
    }
    let tt: Vec<&str> = entries_all.iter().map(|e| e.trang_thai.as_str()).collect();
    let nh: Vec<(bool, bool)> = groups_all.iter().map(|g| (!g.1.gcn.is_empty(), !g.1.gt.is_empty())).collect();
    let mut tk = tong_ket(
        &ts.dot,
        dia_ban_ten,
        &tt,
        &nh,
        &kq.rows,
        &kq.dem,
        &kq.llm,
        kh.env.clone(),
        Some((kq.t0, kq.t1)),
        "",
        &loi,
    )?;
    let mut tru = 0i64; // dòng chờ cũ của hồ sơ lần này thử lại
    for (m, _) in &loi_cu {
        if da_thu.contains(m.as_str()) && co_g(m) {
            tru += 1;
        }
    }
    for k in ["dong_sau_tach", "du_CDIJ", "can_bo_sung", "dong_co_van_de"]
        .iter()
        .chain(TRANG_KEYS.iter())
    {
        let a = match tk.lay(k) {
            Some(J::Nguyen(n)) => *n,
            _ => 0,
        };
        let b = int_py(cu_tk.lay(k)).ok_or(Ngung::Loi(Loi::Khac("ValueError", "tong_ket cũ có số dạng lạ".into())))?;
        tk.dat(k, J::Nguyen(a + b));
    }
    // số đếm lời gọi model: cộng dồn mọi lần chạy của phiên (`cu.get('llm') or tk.get('llm')` của gop_tong_ket)
    if cu_tk.lay("llm").is_some_and(J::co) || tk.lay("llm").is_some_and(J::co) {
        let mut gop = JTu::default();
        so_llm::cong_dem(&mut gop, cu_tk.lay("llm"));
        so_llm::cong_dem(&mut gop, tk.lay("llm"));
        tk.dat("llm", J::Tu(gop));
    }
    for k in ["dong_sau_tach", "can_bo_sung", "dong_co_van_de"] {
        if let Some(J::Nguyen(n)) = tk.lay(k).cloned() {
            tk.dat(k, J::Nguyen(n - tru));
        }
    }
    if da_thu.is_empty() {
        tk.dat(
            "ocr_ket_thuc",
            cu_tk
                .lay("ocr_ket_thuc")
                .filter(|x| x.co())
                .cloned()
                .unwrap_or(J::Chu(String::new())),
        );
    }
    if let Some(x) = cu_tk.lay("ocr_bat_dau").filter(|x| x.co()) {
        tk.dat("ocr_bat_dau", x.clone());
    }
    let giay_moi = match tk.lay("ocr_tong_giay") {
        Some(J::Nguyen(n)) if !da_thu.is_empty() => *n,
        _ => 0,
    };
    let giay_cu = int_py(cu_tk.lay("ocr_tong_giay")).ok_or(Ngung::Loi(Loi::Khac("ValueError", "ocr_tong_giay lạ".into())))?;
    tk.dat("ocr_tong_giay", J::Nguyen(giay_cu + giay_moi));
    let mut cx: Vec<(String, J)> = cu_tk
        .lay("ho_so_chua_xong")
        .and_then(J::tu)
        .map(|t| {
            t.0.iter()
                .filter(|(m, _)| !da_thu.contains(m.as_str()) && co_g(m))
                .cloned()
                .collect()
        })
        .unwrap_or_default();
    for (m, n) in &kq.chua_xong {
        match cx.iter_mut().find(|x| &x.0 == m) {
            Some(x) => x.1 = J::Nguyen(*n),
            None => cx.push((m.clone(), J::Nguyen(*n))),
        }
    }
    if !cx.is_empty() {
        tk.dat("ho_so_chua_xong", J::Tu(JTu(cx)));
    }
    tk.dat("don_vi", ts.don_vi.as_str());
    if !kh.da_lam_bo.is_empty() {
        let mut d = JTu::default();
        d.dat("file", kh.da_lam_ten.as_str());
        d.dat(
            "ho_so",
            J::Tu(JTu(kh
                .da_lam_bo
                .iter()
                .map(|(m, ds)| (m.clone(), J::Ds(ds.iter().map(|x| J::Nguyen(*x)).collect())))
                .collect())),
        );
        tk.dat("da_lam_bo_qua", J::Tu(d));
    }
    let mut lc: Vec<J> = cu_tk.lay("lan_chay").and_then(J::ds).map(<[J]>::to_vec).unwrap_or_default();
    if lam {
        lc.push(lan);
    }
    tk.dat("lan_chay", J::Ds(lc));
    tep::ghi_json(&td.manifest, &J::Tu(mf), 1)?;
    tep::ghi_json(&td.tong_ket, &J::Tu(tk.clone()), 1)?;
    in_dong(&format!("   ✓ {} hồ sơ trong phiên (thêm {})", groups_all.len(), groups.len()));

    // [5] nối dòng vào bảng rà soát
    in_dong("\n[5] Nối dòng vào bảng rà soát của phiên (giữ nguyên dòng cũ và mọi chỉnh sửa)");
    let js: Vec<(String, PathBuf)> = nguon::tim_json_ho_so(out_dir)
        .into_iter()
        .map(|p| (khoa(&p.parent().map(tep::ten).unwrap_or_default()), p))
        .collect();
    let co_js = |m: &str| js.iter().any(|x| x.0 == khoa(m));
    let loi_moi: HashSet<&str> = kq.ho_so_loi.iter().map(|x| x.0.as_str()).collect();
    let co_json: Vec<String> = groups_all
        .iter()
        .map(|g| g.0.clone())
        .filter(|m| co_js(m) && !loi_moi.contains(m.as_str()))
        .collect();
    let ghi_chu_lb = format!(
        "Đã OCR lại lúc {}: xem các dòng máy đọc mới của hồ sơ",
        kq.t1.format("%H:%M %d/%m/%Y")
    );
    let mut cho_cu: Vec<Tu> = Vec::new();
    for (m, v) in &loi {
        if loi_moi.contains(m.as_str()) {
            continue;
        }
        if let Some(g) = groups_all.iter().find(|g| &g.0 == m) {
            cho_cu.extend(dong_ho_so_loi(&nhom_cua(g), v, true, &kh.cho).map_err(|e| match e {
                Ngung::Nhuong(l) => Ngung::Loi(Loi::Khac("KhongChac", l)),
                x => x,
            })?);
        }
    }
    let run_khoa: HashSet<String> = kq
        .rows
        .iter()
        .filter_map(|r| r.lay("_ma_ho_so").and_then(V::chu))
        .map(khoa)
        .collect();
    let skipped: Vec<Tu> = entries_all
        .iter()
        .filter(|e| e.trang_thai != "ok" || !e.canh_bao.is_empty())
        .map(|e| {
            Tu(vec![
                ("ma_ho_so".into(), V::Chu(e.ma_ho_so.clone())),
                ("ten_file".into(), V::Chu(e.ten_file.clone())),
                ("trang_thai".into(), V::Chu(e.trang_thai.clone())),
                ("ly_do".into(), V::Chu(e.ly_do.clone())),
                ("canh_bao".into(), V::Chu(e.canh_bao.join(" | "))),
            ])
        })
        .collect();
    let dem_v = |n: usize| V::So(i64::try_from(n).unwrap_or(0));
    let counts: Vec<(V, V, V)> = groups_all
        .iter()
        .map(|g| (V::Chu(g.0.clone()), dem_v(g.1.gcn.len()), dem_v(g.1.gt.len())))
        .collect();
    let mut nap: HashMap<String, Vec<Tu>> = HashMap::new();
    let mut can_them = |ids: &std::collections::BTreeSet<String>| -> Kq<(Vec<Tu>, Vec<String>)> {
        let co: HashSet<String> = ids
            .iter()
            .filter_map(|i| {
                let (m, n) = i.rsplit_once('#')?;
                (!m.is_empty() && !n.is_empty() && !n.starts_with('0') && n.bytes().all(|b| b.is_ascii_digit())).then(|| khoa(m))
            })
            .collect();
        let mut bu = Vec::new();
        let mut them: Vec<Tu> = kq.rows.clone();
        for (kh_, p) in &js {
            if co.contains(kh_) || run_khoa.contains(kh_) {
                continue;
            }
            if !nap.contains_key(kh_) {
                let r = match tep::json(p) {
                    Some(j) => dong_tu_json(&j).map_err(|_| Ngung::Loi(Loi::Khac("KhongChac", "JSON hồ sơ dạng lạ".into())))?,
                    None => Vec::new(),
                };
                nap.insert(kh_.clone(), r);
            }
            if nap.get(kh_).is_some_and(|r| !r.is_empty()) {
                bu.push(kh_.clone());
                them.extend(nap.get(kh_).cloned().unwrap_or_default());
            }
        }
        them.extend(cho_cu.iter().cloned());
        sap_dong(&mut them);
        Ok((them, bu))
    };
    let mut loi_bang: Vec<String> = Vec::new();
    let bang = cau_hinh::phien::cac_bang_ra_soat(out_dir);
    if bang.is_empty() {
        let (them, _) = can_them(&std::collections::BTreeSet::new())?;
        let p = cau_hinh::phien::bang_ra_soat(out_dir);
        so_sach::ra_soat::tao(&p, None, &them, &skipped, &counts).map_err(|e| Ngung::Loi(Loi::Khac("KhongChac", e.to_string())))?;
        in_dong(&format!("   ✓ Bảng rà soát mới {} dòng: {}", them.len(), tep::chu(&p)));
    }
    for x in &bang {
        let ten = tep::ten(x);
        let r = (|| -> Result<(usize, usize, Vec<String>, usize), so_sach::Loi> {
            let ids = so_sach::ra_soat::cac_id(x)?;
            let (them, bu) = can_them(&ids).map_err(|_| so_sach::Loi::KhongChac("JSON hồ sơ dạng lạ".into()))?;
            let cho_loai_bo: Vec<String> = co_json
                .iter()
                .filter(|m| ids.contains(&so_sach::ra_soat::id_cho_loi(m)))
                .cloned()
                .collect();
            let (n, n_lb, giu) = so_sach::ra_soat::noi(
                x,
                None,
                &so_sach::ra_soat::Noi {
                    rows: &them,
                    bo_qua: &skipped,
                    ho_so: &counts,
                    cho_loai_bo: &cho_loai_bo,
                    ghi_chu_loai_bo: &ghi_chu_lb,
                    sao_luu: Some(&td.ra_soat_backup),
                    lan_thu: 5,
                    dong_cu: &[],
                },
            )?;
            Ok((n, n_lb, giu, bu.len()))
        })();
        match r {
            Ok((n, n_lb, giu, n_bu)) => {
                in_dong(&format!(
                    "   ✓ {ten}: thêm {n} dòng{}{}",
                    if n_bu != 0 {
                        format!(" (bù {n_bu} hồ sơ có JSON mà bảng chưa có dòng)")
                    } else {
                        String::new()
                    },
                    if n_lb != 0 {
                        format!("; {n_lb} dòng \"Chưa OCR xong\" cũ đặt Loại bỏ (hồ sơ đã OCR lại)")
                    } else {
                        String::new()
                    }
                ));
                if !giu.is_empty() {
                    let mut g = giu;
                    g.sort_by_key(|i| (i.rsplit_once('#').map(|x| x.0.to_string()).unwrap_or_default(), so_id(i)));
                    in_dong(&format!(
                        "   ⚠ {ten}: {} dòng cũ của hồ sơ OCR lại đã có người rà soát (đổi trạng thái / sửa giá trị / ghi chú) hoặc không còn giá trị máy đọc cũ để so — giữ nguyên: {}{}; xem cả dòng cũ lẫn dòng máy đọc mới của hồ sơ, đặt Loại bỏ cho dòng không dùng",
                        g.len(),
                        g.iter().take(10).cloned().collect::<Vec<_>>().join(", "),
                        if g.len() > 10 { "…" } else { "" }
                    ));
                }
            }
            Err(so_sach::Loi::Py(Loi::Tep(_, e))) if e.kind() == std::io::ErrorKind::PermissionDenied => {
                let cau = format!("[Errno 13] Permission denied: '{}'", tep::chu(x));
                in_dong(&format!(
                    "   ✗ {ten}: chưa nối được ({cau}) — đóng file trong Excel rồi bấm OCR mới lần nữa (chỉ nối dòng còn thiếu)"
                ));
                loi_bang.push(format!("{ten}: {cau}"));
            }
            Err(so_sach::Loi::Py(Loi::Khac("BangDaDoi", cau))) => {
                in_dong(&format!(
                    "   ✗ {ten}: chưa nối được ({cau}) — đóng file trong Excel rồi bấm OCR mới lần nữa (chỉ nối dòng còn thiếu)"
                ));
                loi_bang.push(format!("{ten}: {cau}"));
            }
            Err(e) => return Err(Ngung::Loi(Loi::Khac("KhongChac", e.to_string()))),
        }
    }

    let gach = "=".repeat(80);
    in_dong(&format!("\n{gach}"));
    in_dong(&format!(
        "✅ HOÀN THÀNH OCR ĐƠN VỊ {}: {} hồ sơ mới{} (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)",
        ts.don_vi.to_uppercase(),
        groups.len(),
        if kq.ho_so_loi.is_empty() {
            String::new()
        } else {
            format!(" — {} HỒ SƠ LỖI, CHƯA OCR", kq.ho_so_loi.len())
        }
    ));
    in_dong(&format!("📁 {}", tep::chu(out_dir)));
    let dong = match tk.lay("dong_sau_tach") {
        Some(J::Nguyen(n)) => *n,
        _ => 0,
    };
    in_dong(&format!(
        "   Bỏ qua {} hồ sơ đã OCR{}; phiên {} có {} hồ sơ, {dong} dòng người–thửa",
        kh.bo_qua_n,
        if kh.thay.is_empty() {
            String::new()
        } else {
            format!(" ({} có file khác bản đã OCR)", kh.thay.len())
        },
        ts.dot,
        groups_all.len()
    ));
    if !groups.is_empty() {
        let tong = (kq.t1 - kq.t0).num_milliseconds() as f64 / 1000.0;
        in_dong(&format!(
            "⏱ OCR {} hồ sơ trong {:.1} phút ({} → {}, {workers} hồ sơ chạy cùng lúc); trang OK {} (LLM {}), lỗi {}{}{}",
            groups.len(),
            tong / 60.0,
            kq.t0.format("%H:%M:%S"),
            kq.t1.format("%H:%M:%S"),
            kq.dem[ho_so::OK],
            kq.dem[ho_so::LLM],
            kq.dem[ho_so::LOI],
            if kq.dem[ho_so::CHUA_OCR] != 0 {
                format!(
                    "; CHƯA OCR {} trang{}",
                    kq.dem[ho_so::CHUA_OCR],
                    if kq.nguyen_nhan.is_empty() {
                        String::new()
                    } else {
                        format!(" ({})", chuoi_nguyen_nhan(&kq.nguyen_nhan, &[]))
                    }
                )
            } else {
                String::new()
            },
            if kq.dem[ho_so::CHAN] != 0 {
                format!("; KHÔNG GỬI MODEL {} trang (config.LLM_DUOC_GUI)", kq.dem[ho_so::CHAN])
            } else {
                String::new()
            }
        ));
    }
    in_dong(&format!(
        "   Bước tiếp: trang Rà soát OCR (phiên {}), đối chiếu ảnh trong ho_so/<Mã>/, sửa giá trị và đặt \"Đã kiểm\"; tải thêm hồ sơ thì bấm OCR mới lần nữa — chỉ hồ sơ chưa OCR / chưa OCR xong được làm",
        ts.dot
    ));
    in_dong(&gach);
    if !loi_bang.is_empty() {
        return Err(dung(format!(
            "✗ Chưa nối được dòng vào {} bảng rà soát ({}) — kết quả OCR đã lưu; đóng Excel rồi bấm OCR mới lần nữa: hồ sơ đã OCR không làm lại, chỉ nối dòng còn thiếu",
            loi_bang.len(),
            loi_bang.join("; ")
        )));
    }
    if !kq.ho_so_loi.is_empty() {
        let ds: Vec<&String> = kq.ho_so_loi.iter().map(|x| &x.0).collect();
        let dung_ds: Vec<&String> = kq.ho_so_loi.iter().filter(|x| x.1 == DUNG_SOM).map(|x| &x.0).collect();
        let cach = if dung_ds.is_empty() {
            "Sửa / xin lại file PDF (thay trong thư mục hồ sơ của đơn vị)".to_string()
        } else {
            format!(
                "{} hồ sơ chưa OCR vì Bước 4 ngừng sớm (tài khoản trong 9router mất đăng nhập): {CACH_DUNG_SOM}{}",
                dung_ds.len(),
                if dung_ds.len() < ds.len() {
                    "; hồ sơ còn lại: sửa / xin lại file PDF"
                } else {
                    ""
                }
            )
        };
        return Err(dung(format!(
            "✗ {} hồ sơ lỗi khi OCR ({}{}) — xem dòng ✗ ở trên; bảng rà soát có một dòng \"Chưa OCR xong\" cho mỗi hồ sơ này, các hồ sơ khác rà soát được ngay. {cach} rồi bấm OCR mới lần nữa: hồ sơ chưa có kết quả được OCR lại, dòng \"Chưa OCR xong\" tự đặt Loại bỏ",
            ds.len(),
            ds.iter().take(8).map(|s| s.as_str()).collect::<Vec<_>>().join(", "),
            if ds.len() > 8 { "…" } else { "" }
        )));
    }
    let _ = c;
    Ok(0)
}
