//! `banin xuat-ban-do`: xuất thửa từ bản đồ DGN ra JSON tờ (scripts/xuat_ban_do.py), cùng tham số, nhật ký và mã thoát. Phần tính ở
//! crate `ban_do`.
//!
//! Giai đoạn 1: file có `raw/<tờ>.raw.json` dùng lại được (`--tu-raw`, hay raw mới hơn .dgn và không `--doc-lai`) đọc ngay; còn lại
//! đọc qua MicroStation (crate `microstation`: một phiên ngầm, xuất DXF — DXF đọc bằng `ban_do::dxf` — hay `--cach com` quét từng phần tử
//! qua COM), ghi raw; `--phien-ms` > 1 chia file cho các phiên như `_doc_song_song` (phiên không mở được thì rút lui, file của nó đọc
//! tuần tự sau). Nhường: [`crate::nhuong::MA_NHUONG`]. Không cần MicroStation thì nhật ký gom
//! tới khi dựng xong mọi tờ (nhường được mà chưa in / ghi gì); có đọc .dgn thì in ngay từng dòng như bản Python, và nếu sau đó phải nhường
//! (DXF có dạng chưa trải trùng ezdxf, tờ `KhongChac`) thì dữ liệu thô đã ghi ở lại — bản Python chạy lại dùng nó, không mở MicroStation
//! lần nữa. Giai đoạn 2 dựng mọi tờ trước (song song `--song-song` luồng), rồi mới in và ghi; in theo thứ tự việc (bản Python theo tờ
//! xong trước).

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::LazyLock;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Instant;

use ban_do::khung_to::{Khung, KhungTo, tach_theo_khung, tim_khung_to};
use ban_do::tho::{Chu, Doan, Tho};
use ban_do::xu_ly::{BAN_DO_KHUNG_WGS84, ThamSo as ThamSoXuLy, To, VN2000_KINH_TUYEN_TRUC, xu_ly};
use cau_hinh::duong_dan::thu_muc_bo_ban_do;
use cau_hinh::json::{self, J};
use cau_hinh::khai_bao::doc_bo_ban_do;
use cau_hinh::{CauHinh, Loi, tep};
use chrono::Local;
use loi::py;
use microstation::Phien;
use regex::Regex;
use sha2::{Digest, Sha256};

use crate::nhuong::{self, Kq, Ngung};
use crate::tham_so::{DIA_BAN, GiaTri, Kieu, Lenh, mot};

static SO: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"\d+").ok());

/// `config.BAN_DO_PHIEN_MS`
const BAN_DO_PHIEN_MS: i64 = 1;

pub fn lenh() -> Lenh {
    Lenh {
        ten: "xuat-ban-do",
        mo_ta: "Xuất thửa đất từ DGN ra JSON cho trang Bản đồ",
        tham_so: vec![
            mot(
                &["--dgn"],
                Kieu::CoTheRong,
                "DGN",
                "file .dgn; bỏ trống = mọi .dgn trong dau_vao/ban_do/<bộ>/ của địa bàn (bộ theo --bo)",
            ),
            mot(
                &["--to"],
                Kieu::SoNguyen,
                "TO",
                "số tờ (mặc định: số đầu tiên trong tên file; chỉ dùng khi xuất một file)",
            ),
            mot(
                &["--level"],
                Kieu::Mot,
                "LEVEL",
                "level ranh thửa, \"A\" hoặc \"A+B+C\" (mặc định tự chọn)",
            ),
            mot(
                &["--bo"],
                Kieu::Mot,
                "BO",
                "bộ bản đồ (thư mục con trong dau_vao/ban_do và ban_do của địa bàn; mặc định: bộ chính trong bo_ban_do.json)",
            ),
            mot(&["--out"], Kieu::Mot, "OUT", "thư mục ghi JSON (mặc định ban_do/<bộ>/ của địa bàn)"),
            DIA_BAN,
            mot(
                &["--tu-raw"],
                Kieu::Co,
                "",
                "không mở MicroStation: xử lý lại từ <out>/raw/<tờ>.raw.json đã lưu lần xuất trước (đổi quy tắc ghép/level)",
            ),
            mot(
                &["--cach"],
                Kieu::Chon(&["dxf", "com"]),
                "CACH",
                "dxf: MicroStation tự xuất DXF rồi đọc (nhanh, mặc định); com: quét từng phần tử qua COM (chậm, dự phòng)",
            ),
            mot(
                &["--ghi-de"],
                Kieu::Co,
                "",
                "file tổng: ghi đè <tờ>.json đã có từ file tờ riêng (mặc định bỏ qua tờ đã có)",
            ),
            mot(
                &["--song-song"],
                Kieu::SoNguyen,
                "SONG_SONG",
                "số tờ dựng thửa cùng lúc (mặc định = số nhân CPU − 1)",
            ),
            mot(
                &["--phien-ms"],
                Kieu::SoNguyen,
                "PHIEN_MS",
                "số phiên MicroStation ngầm đọc .dgn cùng lúc ở giai đoạn 1 (mặc định 1; 1 = tuần tự); phiên không mở được (giấy phép, bộ nhớ) thì file của nó tự đọc tuần tự",
            ),
            mot(
                &["--doc-lai"],
                Kieu::Co,
                "",
                "đọc lại qua MicroStation cả khi raw/<tờ>.raw.json còn mới hơn file DGN (mặc định dùng lại raw)",
            ),
        ],
    }
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> cau_hinh::Kq<u8> {
    let mut out = In::default();
    let kq = chay_kq(c, ts, &mut out);
    if matches!(kq, Err(Ngung::Nhuong(_))) && out.da_in {
        // đã in nhật ký đọc .dgn: lớp bọc chạy lại bản Python, nó dùng lại dữ liệu thô vừa ghi
        in_ra(&["  (bản Rust dừng ở đây, bản Python làm lại từ dữ liệu thô đã đọc)".to_string()]);
    }
    nhuong::ket("xuat-ban-do", kq)
}

fn so(ts: &GiaTri, ten: &str) -> Option<i64> {
    ts.lay(ten).and_then(|v| py::cat(v).parse().ok())
}

fn in_ra(dong: &[String]) {
    use std::io::Write;
    let mut o = std::io::stdout().lock();
    for d in dong {
        let _ = writeln!(o, "{d}");
    }
    let _ = o.flush();
}

fn ds_so(ds: &[i64]) -> String {
    format!("[{}]", ds.iter().map(i64::to_string).collect::<Vec<_>>().join(", "))
}

/// `so_to_tu_ten`: 'DC81.dgn' → [81]; 'dc85-4.dgn' → [85, 4]
fn so_to_tu_ten(ten: &str) -> Kq<Vec<i64>> {
    let Some(re) = SO.as_ref() else {
        return nhuong::nhuong("mẫu số không dựng được");
    };
    re.find_iter(tep::than(ten))
        .map(|m| py::so_nguyen(m.as_str()).ok_or_else(|| Ngung::Nhuong("số trong tên file quá dài".into())))
        .collect()
}

/// `st_mtime` của Python (giây + ns · 1e-9)
#[allow(clippy::cast_precision_loss)]
fn gio_sua(p: &Path) -> Option<f64> {
    let ns = tep::gio_sua_ns(&fs::metadata(p).ok()?);
    let (giay, du) = (ns.div_euclid(1_000_000_000), ns.rem_euclid(1_000_000_000));
    Some(giay as f64 + du as f64 * 1e-9)
}

/// `_sha256`: không đọc được → ''
fn sha256(p: &Path) -> String {
    fs::read(p)
        .map(|b| Sha256::digest(&b).iter().map(|x| format!("{x:02x}")).collect())
        .unwrap_or_default()
}

/// Một việc dựng tờ (`viec` của bản Python)
struct Viec {
    raw: usize,
    to: i64,
    khung: Option<Khung>,
    cac_khung: Vec<Khung>,
    nguon: String,
    sha: String,
    to_ung_vien: Vec<i64>,
    tong: bool,
}

fn chay_kq(c: &mut CauHinh, ts: &GiaTri, nk: &mut In) -> Kq<u8> {
    let dgn = ts.cac("--dgn");
    let out = ts.lay("--out").filter(|o| !o.is_empty());
    let mut tm = None;
    if dgn.is_empty() || out.is_none() {
        let cua = c.ap_dung_dia_ban(ts.lay("--dia-ban"), None)?;
        let chinh = doc_bo_ban_do(&cua.ban_do)
            .lay("chinh")
            .and_then(J::chu)
            .filter(|s| !s.is_empty())
            .map(str::to_string);
        let ma_bo = match (ts.lay("--bo").filter(|b| !b.is_empty()), chinh) {
            (Some(b), _) => b.to_string(),
            (None, Some(ch)) => ch,
            (None, None) => c.bo_ban_do_mac_dinh(None, None)?.0,
        };
        tm = Some(thu_muc_bo_ban_do(&ma_bo, &cua.input_ban_do, &cua.ban_do));
    }
    let out_dir = match (out, &tm) {
        (Some(o), _) => tep::path(o),
        (None, Some(t)) => t.json.clone(),
        (None, None) => return nhuong::nhuong("thiếu thư mục ghi"),
    };
    let files: Vec<PathBuf> = match &tm {
        Some(t) if dgn.is_empty() => {
            let mut ds: Vec<PathBuf> = tep::con(&t.dgn)
                .unwrap_or_default()
                .into_iter()
                .filter(|p| tep::co_duoi(&tep::ten(p), ".dgn"))
                .collect();
            ds.sort_by_cached_key(|p| tep::khoa_sap(p));
            ds
        }
        _ => dgn.iter().map(|f| tep::path(f)).collect(),
    };
    if files.is_empty() {
        let noi = tm.as_ref().map_or_else(|| "--dgn".to_string(), |t| tep::chu(&t.dgn));
        in_ra(&[format!("Không có file .dgn nào (đặt vào {noi} hoặc truyền --dgn)")]);
        return Ok(1);
    }
    let to_tay = so(ts, "--to");
    if to_tay.is_some() && files.len() > 1 {
        in_ra(&["--to chỉ dùng khi xuất một file".to_string()]);
        return Ok(1);
    }
    let Some(ma_loai_dat) = tep::json(&c.duong_chung().land_codes).map(|j| ban_do::ma_loai_dat_tu_json(&j)) else {
        return nhuong::nhuong("không đọc được mã loại đất");
    };
    let (tu_raw, doc_lai) = (ts.co("--tu-raw"), ts.co("--doc-lai"));
    let song_song = so(ts, "--song-song").unwrap_or_else(|| {
        let cpu = std::thread::available_parallelism().map_or(2, std::num::NonZero::get);
        i64::try_from(cpu).unwrap_or(2).saturating_sub(1).max(1)
    });
    let phien_ms = so(ts, "--phien-ms").unwrap_or(BAN_DO_PHIEN_MS);
    // Path('.') / 'raw' của Python là 'raw' (không '.\raw')
    let raw_dir = tep::path(&tep::chu(&out_dir.join("raw")));
    let n = files.len();
    let mut g = GiaiDoan1 {
        out: nk,
        n,
        dem: 0,
        loi: 0,
        raws: Vec::new(),
        viec: Vec::new(),
        da_dat: Vec::new(),
        to_tay,
        com: false,
    };
    g.out.dong(format!(
        "GIAI ĐOẠN 1/2: đọc {n} file DGN{}",
        if tu_raw {
            " từ raw đã lưu".to_string()
        } else {
            format!(" qua MicroStation ({} phiên ngầm)", phien_ms.max(1))
        }
    ));
    // ---- 1a. raw còn mới hơn DGN thì dùng lại ngay; còn lại xếp hàng đọc qua MicroStation
    let mut can_ms: Vec<CanMs> = Vec::new();
    for f in &files {
        let ten = tep::ten(f);
        let ung_vien = so_to_tu_ten(&ten)?;
        let so_to = to_tay.or_else(|| ung_vien.first().copied());
        let raw_path = raw_dir.join(match so_to {
            Some(s) => format!("{s}.raw.json"),
            None => {
                let t = loi::chu::chuan_hoa_ten(tep::than(&ten));
                format!("_tong_{}.raw.json", if t.is_empty() { "file" } else { &t })
            }
        });
        let dung_raw = tu_raw
            || (!doc_lai
                && raw_path.exists()
                && match (gio_sua(&raw_path), gio_sua(f)) {
                    (Some(r), Some(d)) => r >= d,
                    _ => return nhuong::nhuong("không xem được giờ sửa file .dgn"),
                });
        if !dung_raw {
            can_ms.push(CanMs {
                f: f.clone(),
                so_to,
                ung_vien,
                raw_path,
            });
            continue;
        }
        g.in_dong(&ten, so_to, &ung_vien, "");
        if !raw_path.exists() {
            g.out.dong(format!(
                "  ✗ chưa có {} (phải đọc qua MicroStation ít nhất một lần)",
                tep::chu(&raw_path)
            ));
            g.loi += 1;
            continue;
        }
        if !tu_raw {
            g.out
                .dong("  dùng lại dữ liệu thô đã đọc (mới hơn file DGN; --doc-lai để đọc lại)".to_string());
        }
        let raw = fs::read(&raw_path)
            .ok()
            .and_then(|b| json::doc_byte(&b).ok())
            .ok_or_else(|| Ngung::Nhuong("dữ liệu thô không đọc được".into()))?;
        let raw = Tho::tu_json(&raw).map_err(|e| Ngung::Nhuong(e.to_string()))?;
        g.them_viec(raw, &raw_path, f, so_to, ung_vien)?;
    }
    // ---- 1b. đọc qua MicroStation: --phien-ms > 1 và hơn một file thì các phiên trước (`_doc_song_song`), file còn lại một phiên tuần
    //          tự (mở ở file đầu, thoát ở cuối)
    if !can_ms.is_empty() {
        g.com = ts.lay("--cach") == Some("com");
        // từ đây in ngay từng dòng (đọc .dgn lâu); còn phải nhường thì dữ liệu thô đã ghi ở lại, bản Python dùng lại
        g.out.in_ngay();
        g.doc_qua_microstation(&can_ms, phien_ms, &out_dir)?;
        g.out.gom();
    }
    let GiaiDoan1 {
        mut loi,
        raws,
        viec,
        da_dat,
        ..
    } = g;
    let raws: Vec<Tho> = raws.into_iter().map(|(_, t)| t).collect();
    // ---- giai đoạn 2
    let loi_gd1 = loi;
    let mut chon: Vec<&Viec> = Vec::new();
    for v in &viec {
        if v.tong {
            if let Some((_, f)) = da_dat.iter().find(|x| x.0 == v.to) {
                nk.dong(format!(
                    "  tờ {} (file tổng): có file riêng \"{f}\" trong lần đọc này, bỏ qua",
                    v.to
                ));
                continue;
            }
            let ra = out_dir.join(format!("{}.json", v.to));
            if ra.exists() && !ts.co("--ghi-de") {
                let cu = fs::read(&ra)
                    .ok()
                    .and_then(|b| json::doc_byte(&b).ok())
                    .ok_or_else(|| Ngung::Nhuong("tờ cũ không đọc được".into()))?;
                let Some(cu) = cu.tu() else {
                    return nhuong::nhuong("tờ cũ không phải dict");
                };
                if cu.lay("khung_vn2000").is_none() {
                    let nguon = cu.lay("nguon").map_or_else(|| "?".to_string(), J::str);
                    nk.dong(format!(
                        "  tờ {} (file tổng): đã có từ file riêng \"{nguon}\", bỏ qua (dùng --ghi-de để thay)",
                        v.to
                    ));
                    continue;
                }
            }
        }
        chon.push(v);
    }
    nk.dong(format!(
        "GIAI ĐOẠN 2/2: dựng thửa {} tờ, {song_song} tiến trình song song…",
        chon.len()
    ));
    if !chon.is_empty() && song_song < 1 {
        return nhuong::nhuong("--song-song nhỏ hơn 1");
    }
    let level = ts.lay("--level");
    let ket_qua = dung_cac_to(&chon, &raws, &ma_loai_dat, level, usize::try_from(song_song).unwrap_or(1))?;
    // ---- in và ghi (từ đây không nhường nữa)
    fs::create_dir_all(&raw_dir).map_err(|e| Ngung::Loi(Loi::Tep(raw_dir.clone(), e)))?;
    nk.xa();
    for (k, (v, to)) in chon.iter().zip(ket_qua).enumerate() {
        let tk = &to.thong_ke;
        let trung = if tk.ghep.trung_so_thua.is_empty() {
            "không".to_string()
        } else {
            ds_so(&tk.ghep.trung_so_thua)
        };
        let mut d = format!(
            "  [{}/{}] tờ {} ({}): level \"{}\", {} thửa, {} có số thửa, {} đoạn cụt bị bỏ, trùng số {trung}, {} cảnh báo",
            k + 1,
            chon.len(),
            to.to,
            v.nguon,
            to.level_ranh,
            tk.ghep.so_da_giac,
            tk.ghep.co_so_thua,
            tk.canh_cut,
            to.thua.iter().filter(|t| !t.canh_bao.is_empty()).count()
        );
        if let Some(b) = tk.bo_ngoai_khung.filter(|&b| b > 0) {
            d += &format!(", bỏ {b} thửa ngoài khung");
        }
        if tk.bo_net_goc > 0 {
            d += &format!(", bỏ {} nét lạc nối về gốc tọa độ (0, 0)", tk.bo_net_goc);
        }
        if let Some(t) = tk.tong_so_thua_ghi.filter(|&t| t != 0) {
            d += &format!(", tờ ghi {t} thửa");
            if let Some(l) = &tk.lech_so_ghi {
                d += &format!(
                    " (thiếu {} số, {} số mới, {} không số, {} trùng)",
                    l.thieu.len(),
                    l.so_moi.len(),
                    l.khong_so,
                    l.trung
                );
            }
        }
        let mut cac = vec![d];
        if !to.loi.is_empty() {
            cac.push(format!("  ✗ {}", to.loi));
            loi += 1;
        }
        in_ra(&cac);
        ghi_to(&out_dir, v, &to).map_err(Ngung::Loi)?;
    }
    let xong = chon.len() - (loi - loi_gd1);
    let duoi = if loi > 0 { format!(", {loi} lỗi") } else { String::new() };
    in_ra(&[format!("XONG: {xong}/{} tờ ghi vào {}{duoi}", chon.len(), tep::chu(&out_dir))]);
    Ok(u8::from(loi > 0))
}

/// Nhật ký của lệnh: gom lại tới khi chắc không nhường (in một lần), hay in ngay từng dòng khi đang đọc .dgn qua MicroStation (lâu).
#[derive(Default)]
struct In {
    cho: Vec<String>,
    ngay: bool,
    /// đã in gì chưa (nhường sau khi in thì báo một dòng)
    da_in: bool,
}

impl In {
    fn dong(&mut self, s: String) {
        if self.ngay {
            in_ra(&[s]);
            self.da_in = true;
        } else {
            self.cho.push(s);
        }
    }

    /// In phần đang gom.
    fn xa(&mut self) {
        if !self.cho.is_empty() {
            in_ra(&self.cho);
            self.cho.clear();
            self.da_in = true;
        }
    }

    fn in_ngay(&mut self) {
        self.xa();
        self.ngay = true;
    }

    fn gom(&mut self) {
        self.ngay = false;
    }
}

/// Một file phải đọc qua MicroStation
struct CanMs {
    f: PathBuf,
    so_to: Option<i64>,
    ung_vien: Vec<i64>,
    raw_path: PathBuf,
}

/// Trạng thái giai đoạn 1 (`main` của bản Python tới `_giai_doan_2`)
struct GiaiDoan1<'a> {
    out: &'a mut In,
    n: usize,
    dem: usize,
    loi: usize,
    /// dữ liệu thô theo đường raw: file sau ghi cùng `raw/<tờ>.raw.json` thì mọi việc trỏ tới đó dùng bản mới — bản Python đọc lại raw từ
    /// đường dẫn ở giai đoạn 2
    raws: Vec<(PathBuf, Tho)>,
    viec: Vec<Viec>,
    da_dat: Vec<(i64, String)>,
    to_tay: Option<i64>,
    /// `--cach com`: quét từng phần tử qua COM thay xuất DXF
    com: bool,
}

impl GiaiDoan1<'_> {
    /// `in_dong`
    fn in_dong(&mut self, ten: &str, so_to: Option<i64>, ung_vien: &[i64], them: &str) {
        self.dem += 1;
        let so_to = so_to.map_or_else(|| "?".to_string(), |s| s.to_string());
        self.out.dong(format!(
            "[{}/{}] [{ten}] tờ {so_to} (ứng viên {}){them}",
            self.dem,
            self.n,
            ds_so(ung_vien)
        ));
    }

    fn dat_raw(&mut self, raw_path: &Path, raw: Tho) -> usize {
        if let Some(i) = self.raws.iter().position(|(p, _)| p == raw_path) {
            self.raws[i].1 = raw;
            return i;
        }
        self.raws.push((raw_path.to_path_buf(), raw));
        self.raws.len() - 1
    }

    /// `_them_viec`: một file đã đọc → một việc (tờ riêng) hay nhiều việc (file tổng tách theo khung tờ)
    fn them_viec(&mut self, raw: Tho, raw_path: &Path, f: &Path, so_to: Option<i64>, ung_vien: Vec<i64>) -> Kq<()> {
        let ten = tep::ten(f);
        let khung: Vec<KhungTo> = if self.to_tay.is_none() {
            tim_khung_to(&raw).map_err(|e| Ngung::Nhuong(e.to_string()))?
        } else {
            Vec::new()
        };
        let sha = sha256(f);
        let i_raw = self.dat_raw(raw_path, raw);
        if khung.len() >= 2 {
            let (dau, cuoi) = (&khung[0], &khung[khung.len() - 1]);
            self.out.dong(format!(
                "  file tổng: {} khung tờ có tiêu đề ({}…{}, level \"{}\")",
                khung.len(),
                dau.to,
                cuoi.to,
                dau.level
            ));
            let cac: Vec<Khung> = khung.iter().map(|k| k.khung).collect();
            for kt in &khung {
                self.viec.push(Viec {
                    raw: i_raw,
                    to: kt.to,
                    khung: Some(kt.khung),
                    cac_khung: cac.clone(),
                    nguon: ten.clone(),
                    sha: sha.clone(),
                    to_ung_vien: vec![kt.to],
                    tong: true,
                });
            }
        } else if let Some(so_to) = so_to {
            self.viec.push(Viec {
                raw: i_raw,
                to: so_to,
                khung: None,
                cac_khung: Vec::new(),
                nguon: ten.clone(),
                sha,
                to_ung_vien: ung_vien,
                tong: false,
            });
            match self.da_dat.iter_mut().find(|x| x.0 == so_to) {
                Some(x) => x.1 = ten,
                None => self.da_dat.push((so_to, ten)),
            }
        } else {
            self.out
                .dong("  ✗ không đoán được số tờ: tên file không có số tờ và file không có khung \"TỜ SỐ N\" của file tổng".to_string());
            self.loi += 1;
        }
        Ok(())
    }

    /// Giai đoạn 1b: `--phien-ms` > 1 và hơn một file thì đọc theo phiên trước ([`Self::doc_theo_phien`]), file của phiên rút lui đọc
    /// sau bằng một MicroStation ngầm tuần tự; file đọc lỗi thì báo rồi đọc file sau. Dữ liệu thô ghi ngay (`_ghi_json`) để chạy lại
    /// (`--tu-raw`, hay bản Python khi nhường) không cần MicroStation.
    fn doc_qua_microstation(&mut self, can_ms: &[CanMs], phien_ms: i64, out_dir: &Path) -> Kq<()> {
        if let Err(ly_do) = microstation::co_the_doc() {
            self.out
                .dong(format!("✗ {ly_do} — {} file cần đọc qua MicroStation chưa đọc", can_ms.len()));
            self.loi += can_ms.len();
            return Ok(());
        }
        let mut con_lai: Vec<&CanMs> = can_ms.iter().collect();
        if phien_ms > 1 && can_ms.len() > 1 {
            let k = usize::try_from(phien_ms).unwrap_or(usize::MAX).min(can_ms.len());
            let (cl, xong) = self.doc_theo_phien(can_ms, k, out_dir)?;
            // bản Python đọc lại raw từ đường dẫn sau khi các phiên xong: hai file cùng raw thì cả hai dùng bản ghi sau
            for (j, _) in &xong {
                let c = &can_ms[*j];
                let Some(raw) = xong
                    .iter()
                    .rev()
                    .find(|(i, _)| can_ms[*i].raw_path == c.raw_path)
                    .map(|(_, t)| t.clone())
                else {
                    continue;
                };
                self.them_viec(raw, &c.raw_path, &c.f, c.so_to, c.ung_vien.clone())?;
            }
            con_lai = cl.into_iter().map(|j| &can_ms[j]).collect();
            if !con_lai.is_empty() {
                self.out
                    .dong(format!("  → {} file còn lại đọc tuần tự bằng một phiên", con_lai.len()));
            }
        }
        let mut phien: Option<Phien> = None;
        for c in con_lai {
            self.in_dong(&tep::ten(&c.f), c.so_to, &c.ung_vien, "");
            let Some(raw) = self.doc_mot(&mut phien, c, out_dir)? else {
                continue;
            };
            tep::ghi_byte(&c.raw_path, json::ghi(&raw.json(), None, false).as_bytes()).map_err(Ngung::Loi)?;
            self.them_viec(raw, &c.raw_path, &c.f, c.so_to, c.ung_vien.clone())?;
        }
        if let Some(p) = phien {
            p.dong();
        }
        Ok(())
    }

    /// `_doc_song_song`: chia file vòng tròn cho `k` phiên, khởi động lần lượt; phiên không mở được thì rút lui (file của nó vào hàng
    /// đọc tuần tự), phiên mở được đọc hết phần của mình — nhật ký gom theo file, in sau dòng `[i/n] … — phiên p, s giây`, như tiến trình
    /// con của bản Python. Bản này không chạy hai MicroStation cùng lúc: [`Phien::mo`] từ chối khi máy đã có ustation.exe, nên phiên 2…k
    /// rút lui khi phiên trước còn mở — đúng điều bản Python gặp với V8i (COM đơn thể hiện, `config.BAN_DO_PHIEN_MS`). Phiên chết giữa
    /// chừng thì file còn lại của nó vào hàng đọc tuần tự (bản Python đọc tiếp bằng phiên chết). Thứ tự in là một
    /// thứ tự bản Python có thể ra: các dòng "sẵn sàng", rồi "rút lui", rồi từng file của các phiên mở được. → (chỉ số file còn lại theo
    /// thứ tự phiên rút lui, file đã đọc xong theo thứ tự đọc kèm dữ liệu thô).
    fn doc_theo_phien(&mut self, can_ms: &[CanMs], k: usize, out_dir: &Path) -> Kq<TheoPhien> {
        let nhom = chia_vong(can_ms.len(), k);
        self.out.dong(format!(
            "  {k} phiên MicroStation ngầm, mỗi phiên {} file",
            nhom.iter().map(|n| n.len().to_string()).collect::<Vec<_>>().join(", ")
        ));
        let mut song: Vec<(usize, Phien)> = Vec::new();
        let mut rut: Vec<(usize, String)> = Vec::new();
        for i in 0..nhom.len() {
            // nhật ký lúc khởi động của tiến trình con bị bỏ (danh sách dòng xóa trước mỗi file)
            match Phien::mo(Some(out_dir), &mut |_: &str| {}) {
                Ok(p) => {
                    self.out.dong(format!("  phiên {} sẵn sàng (ustation.exe {})", i + 1, p.pid()));
                    song.push((i, p));
                }
                Err(microstation::LoiMs::DangMo) => rut.push((i, RUT_DON_THE_HIEN.to_string())),
                Err(e) => rut.push((i, e.to_string())),
            }
        }
        let mut con_lai = Vec::new();
        for (i, ly_do) in rut {
            self.out.dong(format!(
                "  phiên {} rút lui: {ly_do} → {} file của phiên này đọc tuần tự sau",
                i + 1,
                nhom[i].len()
            ));
            con_lai.extend_from_slice(&nhom[i]);
        }
        let mut xong = Vec::new();
        for (i, mut p) in song {
            for (k, &j) in nhom[i].iter().enumerate() {
                if p.hong() {
                    // MicroStation của phiên đã chết (hết giờ, mất kết nối): file còn lại của phiên đọc tuần tự sau bằng phiên mới
                    // (bản Python: tiến trình con đọc tiếp bằng phiên chết, mỗi file một "✗")
                    con_lai.extend_from_slice(&nhom[i][k..]);
                    break;
                }
                let c = &can_ms[j];
                let t0 = Instant::now();
                let mut dong: Vec<String> = Vec::new();
                let kq = match doc_file(&mut p, &c.f, self.com, &mut |s: &str| dong.push(s.to_string()))? {
                    Ok(raw) => match tep::ghi_byte(&c.raw_path, json::ghi(&raw.json(), None, false).as_bytes()) {
                        Ok(()) => Ok(raw),
                        Err(e) => Err(e.to_string()),
                    },
                    Err(e) => Err(e.to_string()),
                };
                let them = format!(" — phiên {}, {:.0} giây", i + 1, t0.elapsed().as_secs_f64());
                self.in_dong(&tep::ten(&c.f), c.so_to, &c.ung_vien, &them);
                for d in dong {
                    self.out.dong(d);
                }
                match kq {
                    Ok(raw) => xong.push((j, raw)),
                    Err(e) => {
                        self.out.dong(format!("  ✗ {e}"));
                        self.loi += 1;
                    }
                }
            }
            p.dong();
        }
        Ok((con_lai, xong))
    }

    /// `doc_dgn.read` với phiên dùng chung (mở ở lần đầu cần). Lỗi MicroStation → in "✗", None. DXF có dạng bản Rust chưa
    /// trải trùng ezdxf → nhường.
    fn doc_mot(&mut self, phien: &mut Option<Phien>, c: &CanMs, out_dir: &Path) -> Kq<Option<Tho>> {
        let com = self.com;
        let out = &mut *self.out;
        let mut log = |s: &str| out.dong(s.to_string());
        if phien.is_none() {
            match Phien::mo(Some(out_dir), &mut log) {
                Ok(p) => *phien = Some(p),
                Err(e) => {
                    log(&format!("  ✗ {e}"));
                    self.loi += 1;
                    return Ok(None);
                }
            }
        }
        let Some(p) = phien.as_mut() else {
            return Ok(None);
        };
        let kq = doc_file(p, &c.f, com, &mut log)?;
        // phiên chết (kể cả khi lượt quét COM xong mà có phần tử báo mất kết nối): bỏ, file sau mở phiên mới
        if p.hong()
            && let Some(p) = phien.take()
        {
            p.dong();
        }
        match kq {
            Ok(tho) => Ok(Some(tho)),
            Err(e) => {
                log(&format!("  ✗ {e}"));
                self.loi += 1;
                Ok(None)
            }
        }
    }
}

/// Kết quả các phiên: (chỉ số file còn lại, file đã đọc kèm dữ liệu thô)
type TheoPhien = (Vec<usize>, Vec<(usize, Tho)>);

/// `_cong_nhan_ms` báo khi phiên bám vào MicroStation đang chạy (`MicroStationDangMo`)
const RUT_DON_THE_HIEN: &str = "MicroStation không mở thêm được cửa sổ riêng (COM đơn thể hiện)";

/// `[can_ms[i::k] for i in range(k)]`: chỉ số file của từng phiên.
fn chia_vong(n: usize, k: usize) -> Vec<Vec<usize>> {
    (0..k.min(n)).map(|i| (i..n).step_by(k).collect()).collect()
}

/// `doc_dgn.read(cach, ms=phien)`: `com` → quét từng phần tử qua COM (`doc_com`), không thì xuất DXF rồi đọc. Lỗi MicroStation →
/// `Ok(Err(lỗi))`.
fn doc_file(p: &mut Phien, f: &Path, com: bool, log: &mut dyn FnMut(&str)) -> Kq<Result<Tho, microstation::LoiMs>> {
    if !com {
        return doc_dxf(p, f, log);
    }
    Ok(p.quet(f, &tep::chu(f), log).map(|t| Tho {
        doan: t
            .doan
            .into_iter()
            .map(|d| Doan {
                level: d.level,
                kind: d.kind.to_string(),
                pts: d.pts,
            })
            .collect(),
        texts: t
            .texts
            .into_iter()
            .map(|c| Chu {
                level: c.level,
                lines: c.lines,
                x: c.x,
                y: c.y,
            })
            .collect(),
    }))
}

/// `doc_dgn.read(cach='dxf', ms=phien)`: xuất DXF, đọc, xóa DXF tạm. Lỗi MicroStation → `Ok(Err(lỗi))`; DXF tạm không đọc được hay có
/// dạng bản Rust chưa trải trùng ezdxf → nhường.
fn doc_dxf(p: &mut Phien, f: &Path, log: &mut dyn FnMut(&str)) -> Kq<Result<Tho, microstation::LoiMs>> {
    let dxf = match p.xuat_dxf(f, &tep::chu(f), log) {
        Ok(d) => d,
        Err(e) => return Ok(Err(e)),
    };
    let byte = fs::read(&dxf);
    microstation::xoa_dxf_tam(&dxf);
    let Ok(byte) = byte else {
        return nhuong::nhuong("DXF tạm không đọc được");
    };
    let tho = ban_do::dxf::doc(&byte).map_err(|e| Ngung::Nhuong(format!("DXF: {e}")))?;
    log(&format!("  đọc {} đoạn/đa giác, {} nhãn", tho.doan.len(), tho.texts.len()));
    Ok(Ok(tho))
}

/// Dựng mọi tờ, `luong` luồng; tờ nào nhường thì cả lượt nhường.
fn dung_cac_to(chon: &[&Viec], raws: &[Tho], ma: &std::collections::HashSet<String>, level: Option<&str>, luong: usize) -> Kq<Vec<To>> {
    let tiep = AtomicUsize::new(0);
    let mot = |v: &Viec| -> ban_do::Kq<To> {
        let tach;
        let raw = match v.khung {
            Some(k) => {
                tach = tach_theo_khung(&raws[v.raw], k);
                &tach
            }
            None => &raws[v.raw],
        };
        xu_ly(
            raw,
            &ThamSoXuLy {
                so_to: v.to,
                ma_loai_dat: ma,
                level,
                kinh_tuyen_truc: VN2000_KINH_TUYEN_TRUC,
                khung: BAN_DO_KHUNG_WGS84,
                khung_giu: v.khung.map(|k| (k, v.cac_khung.as_slice())),
            },
        )
    };
    let mut ra: Vec<Option<ban_do::Kq<To>>> = std::iter::repeat_with(|| None).take(chon.len()).collect();
    std::thread::scope(|s| {
        let cac: Vec<_> = (0..luong.clamp(1, chon.len().max(1)))
            .map(|_| {
                s.spawn(|| {
                    let mut cua = Vec::new();
                    loop {
                        let i = tiep.fetch_add(1, Ordering::Relaxed);
                        let Some(v) = chon.get(i) else { break };
                        cua.push((i, mot(v)));
                    }
                    cua
                })
            })
            .collect();
        for h in cac {
            if let Ok(cua) = h.join() {
                for (i, kq) in cua {
                    ra[i] = Some(kq);
                }
            }
        }
    });
    ra.into_iter()
        .map(|kq| match kq {
            Some(Ok(to)) => Ok(to),
            Some(Err(e)) => nhuong::nhuong(e.to_string()),
            None => nhuong::nhuong("luồng dựng tờ dừng giữa chừng"),
        })
        .collect()
}

/// `_ghi_json(out_dir / '<tờ>.json', kq)`: kq thêm nguon, sha_nguon, to_ung_vien, khung_vn2000 (tờ tách từ file tổng)
fn ghi_to(out_dir: &Path, v: &Viec, to: &To) -> cau_hinh::Kq<()> {
    let mut t = to.json(&Local::now().format("%Y-%m-%dT%H:%M:%S").to_string());
    t.dat("nguon", v.nguon.as_str());
    t.dat("sha_nguon", v.sha.as_str());
    t.dat("to_ung_vien", J::Ds(v.to_ung_vien.iter().map(|&s| J::Nguyen(s)).collect()));
    if let Some(k) = v.khung {
        t.dat("khung_vn2000", J::Ds(k.iter().map(|&x| J::Thuc(x)).collect()));
    }
    tep::ghi_chu(&out_dir.join(format!("{}.json", v.to)), &json::ghi(&J::Tu(t), None, false))
}

#[cfg(test)]
mod tests {
    use super::chia_vong;

    #[test]
    fn chia_vong_nhu_python() {
        // [can_ms[i::k] for i in range(k)]
        assert_eq!(chia_vong(5, 2), vec![vec![0, 2, 4], vec![1, 3]]);
        assert_eq!(chia_vong(3, 3), vec![vec![0], vec![1], vec![2]]);
        assert_eq!(chia_vong(2, 5), vec![vec![0], vec![1]]);
        assert_eq!(chia_vong(7, 3), vec![vec![0, 3, 6], vec![1, 4], vec![2, 5]]);
    }
}
