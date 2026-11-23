//! Đọc file báo cáo (_so, _so_tay, _ngay, la_tu_dem, _doc_sheet_phu, doc_noi_dung) và phần đọc kết quả của kiem_tinh_lai (mở bằng
//! LibreOffice ở nơi gọi: ở đây nhận bảng ô đã tính, như `load_workbook(data_only=True)`).

use std::collections::HashMap;
use std::sync::LazyLock;

use loi::chu::nfc;
use loi::ngay::Ngay;
use loi::{Kq, Loi, py};
use regex::Regex;

use crate::bang::{GiaTri, Kieu, O, Sheet, So, chu_cot};
use crate::dien::{dong_tong_cong, dong_tong_hop, lay, o_ghi_chu, sheet_tong};
use crate::{
    COT_CON, COT_MAY, COT_NGAY, COT_PHAN_KHAI, COT_TAY, DONG_COT_PHU, DONG_LOAI, DONG_TONG, LOAI_DAT, MAU_TU, SHEET_PHU, SHEET_TONG,
    SO_COT_TONG, TIEN_TO_GHI_CHU, TIEN_TO_KY, khop_sheet_tdp,
};

/// `_so(v)`: số nguyên của một ô (trống / chữ / công thức → 0); int(round(float(v)))
pub fn so(v: &GiaTri) -> Kq<i64> {
    let f = match v {
        GiaTri::Rong | GiaTri::Dung(_) | GiaTri::Gio(_) | GiaTri::Khac { .. } => return Ok(0),
        GiaTri::Nguyen(n) => *n as f64,
        GiaTri::Thuc(f) => *f,
        GiaTri::Chu(s) => match py::float(s) {
            Some(f) => f,
            None => return Ok(0),
        },
    };
    if f.is_nan() {
        return Ok(0);
    }
    let r = f.round_ties_even();
    if !r.is_finite() || r.abs() >= 9.2e18 {
        return Err(Loi::KhongChac("số quá lớn (OverflowError / số nguyên Python)"));
    }
    Ok(r as i64)
}

/// `_so_tay(v)`: số nhập tay của một ô — trống / chữ → None
pub fn so_tay(v: &GiaTri) -> Kq<Option<i64>> {
    Ok(match v {
        GiaTri::Nguyen(_) | GiaTri::Thuc(_) => Some(so(v)?),
        _ => None,
    })
}

// `datetime.strptime` với '%d/%m/%Y' và '%Y-%m-%d' (mẫu của _strptime: \d mọi bộ chữ số, %d nhận " 5")
const D: &str = r"(3[01]|[12]\d|0[1-9]|[1-9]| [1-9])";
const M: &str = r"(1[0-2]|0[1-9]|[1-9])";
const Y: &str = r"(\d\d\d\d)";
#[allow(clippy::expect_used)] // mẫu viết sẵn
static DMY: LazyLock<Regex> = LazyLock::new(|| Regex::new(&format!(r"\A{D}/{M}/{Y}\z")).expect("mẫu ngày"));
#[allow(clippy::expect_used)]
static YMD: LazyLock<Regex> = LazyLock::new(|| Regex::new(&format!(r"\A{Y}-{M}-{D}\z")).expect("mẫu ngày"));

fn strptime(rx: &Regex, s: &str, thu_tu: [usize; 3]) -> Option<Ngay> {
    let m = rx.captures(s)?;
    let so = |i: usize| m.get(i).and_then(|x| py::so_nguyen(x.as_str().trim_start_matches(' ')));
    let [d, mo, y] = thu_tu.map(so);
    Ngay::moi(y?, mo?, d?)
}

/// `_ngay(v)`: ngày của ô K (datetime, chữ "dd/mm/yyyy" / "yyyy-mm-dd"); không đọc được → None
pub fn ngay(v: &GiaTri) -> Option<Ngay> {
    match v {
        GiaTri::Gio(_) => v.ngay_cua_gio(),
        GiaTri::Chu(s) => {
            let s = py::cat(s);
            strptime(&DMY, s, [1, 2, 3]).or_else(|| strptime(&YMD, s, [3, 2, 1]))
        }
        _ => None,
    }
}

/// `la_tu_dem(c)`: ô H / I đang là số tự đếm (nền MAU_TU); ô chưa có kiểu lấy kiểu mặc định của sổ
pub fn la_tu_dem(o: Option<&O>, mac_dinh: &Kieu) -> bool {
    let k = o.and_then(|o| o.kieu.as_ref()).unwrap_or(mac_dinh);
    k.nen.mau.as_ref().is_some_and(|m| m.to_uppercase().ends_with(MAU_TU))
}

/// Một sheet phụ đọc lại (`_doc_sheet_phu`)
#[derive(Debug, Clone, PartialEq)]
pub struct SheetPhu {
    pub ten: String,
    pub tieu_de: String,
    pub chu_thich: String,
    pub cot: Vec<String>,
    pub dong: Vec<Vec<String>>,
}

/// `_doc_sheet_phu(ws)`: ô gộp dọc lấy giá trị ô đầu vùng gộp, dòng trống bỏ
pub fn doc_sheet_phu(sh: &Sheet) -> SheetPhu {
    let mut goc: HashMap<(u32, u32), (u32, u32)> = HashMap::new();
    for v in sh.gop.iter().filter(|v| v.dong1 > DONG_COT_PHU) {
        for r in v.dong1..=v.dong2 {
            for c in v.cot1..=v.cot2 {
                goc.insert((r, c), (v.dong1, v.cot1));
            }
        }
    }
    let cot: Vec<String> = (2..=sh.cot_cuoi())
        .map(|c| sh.gt(DONG_COT_PHU, c))
        .filter(|v| !v.trong())
        .map(GiaTri::chu)
        .collect();
    let so_cot = u32::try_from(cot.len()).unwrap_or(0);
    let mut dong = Vec::new();
    for r in DONG_COT_PHU + 1..=sh.dong_cuoi() {
        let d: Vec<&GiaTri> = (2..so_cot + 2)
            .map(|c| {
                let (gr, gc) = goc.get(&(r, c)).copied().unwrap_or((r, c));
                sh.gt(gr, gc)
            })
            .collect();
        if d.iter().any(|v| !v.trong()) {
            dong.push(d.iter().map(|v| if v.la_rong() { String::new() } else { v.chu() }).collect());
        }
    }
    SheetPhu {
        ten: sh.ten.clone(),
        tieu_de: sh.gt(1, 1).chu_hoac_rong(),
        chu_thich: sh.gt(2, 1).chu_hoac_rong(),
        cot,
        dong,
    }
}

/// Một dòng loại đất đọc lại
#[derive(Debug, Clone, PartialEq)]
pub struct DongDoc {
    pub ma: &'static str,
    pub nhan: &'static str,
    /// C–G theo COT_MAY (`_so`)
    pub may: [i64; 5],
    /// H, I (`_so_tay`)
    pub tay: [Option<i64>; 2],
    pub ngay: Option<Ngay>,
    pub giao_tu: [bool; 2],
}

/// Một thôn đọc lại
#[derive(Debug, Clone, PartialEq)]
pub struct ThonDoc {
    pub thon: String,
    pub phan_khai: [Option<i64>; 2],
    pub dong: Vec<DongDoc>,
}

/// Kết quả của `doc_noi_dung`
#[derive(Debug, Clone, PartialEq)]
pub struct NoiDung {
    pub ky: String,
    pub ghi_chu: String,
    pub tong_phan_khai: Option<i64>,
    pub bang_phu: Vec<SheetPhu>,
    pub thon: Vec<ThonDoc>,
}

/// `doc_noi_dung(nd)` trên sổ đã mở (không data_only)
pub fn doc_noi_dung(so_: &So) -> Kq<NoiDung> {
    let wt = sheet_tong(so_)?;
    let st = so_.sh(&wt)?;
    let a2 = st.gt(2, 1).chu_hoac_rong();
    let ky = py::cat(a2.strip_prefix(TIEN_TO_KY).unwrap_or(&a2)).to_string();
    let dong_cua = dong_tong_hop(st)?;
    let ghi_chu = o_ghi_chu(st).map_or(String::new(), |r| {
        let s: String = st.gt(r, 1).chu_hoac_rong().chars().skip(TIEN_TO_GHI_CHU.chars().count()).collect();
        py::cat(&s).to_string()
    });
    let tong_phan_khai = match dong_tong_cong(st) {
        Some(r) => so_tay(st.gt(r, 5))?,
        None => None,
    };
    let mut nd = NoiDung {
        ky,
        ghi_chu,
        tong_phan_khai,
        bang_phu: Vec::new(),
        thon: Vec::new(),
    };
    for s in SHEET_PHU {
        if so_.co(s) {
            nd.bang_phu.push(doc_sheet_phu(so_.sh(s)?));
        }
    }
    for (k, ten) in khop_sheet_tdp(&so_.ten_sheet())?.0 {
        let ws = so_.sh(&ten)?;
        let phan_khai = match lay(&dong_cua, &k) {
            Some(&r) => [so_tay(st.gt(r, COT_PHAN_KHAI[0]))?, so_tay(st.gt(r, COT_PHAN_KHAI[1]))?],
            None => [None, None],
        };
        let mut dong = Vec::new();
        for (i, (ma, nhan)) in LOAI_DAT.iter().enumerate() {
            let d = DONG_LOAI + u32::try_from(i).unwrap_or(0);
            let mut may = [0; 5];
            for (x, (_, c)) in may.iter_mut().zip(COT_MAY) {
                *x = so(ws.gt(d, c))?;
            }
            let mut tay = [None; 2];
            let mut giao_tu = [false; 2];
            for ((x, g), (_, c)) in tay.iter_mut().zip(giao_tu.iter_mut()).zip(COT_TAY) {
                *x = so_tay(ws.gt(d, c))?;
                *g = la_tu_dem(ws.o(d, c), &so_.mac_dinh) && !ws.gt(d, c).la_rong();
            }
            dong.push(DongDoc {
                ma,
                nhan,
                may,
                tay,
                ngay: ngay(ws.gt(d, COT_NGAY)),
                giao_tu,
            });
        }
        nd.thon.push(ThonDoc {
            thon: ten,
            phan_khai,
            dong,
        });
    }
    Ok(nd)
}

/// Kết quả của `kiem_tinh_lai` (engine "libreoffice")
#[derive(Debug, Clone, PartialEq)]
pub struct KiemTinhLai {
    pub loi: Vec<String>,
    /// {thôn (cột B, NFC): [tổng phân khai, thu GCN, hoàn GCN, thu đơn, hoàn đơn, còn phải làm]}
    pub tong: Vec<(String, [GiaTri; 6])>,
}

/// Phần đọc của `kiem_tinh_lai(nd, kq)`: `so_` là bản đã tính lại bằng LibreOffice, đọc giá trị (data_only); `tdp` = các sheet đã điền
pub fn kiem_tinh_lai<S: AsRef<str>>(so_: &So, tdp: &[S]) -> Kq<KiemTinhLai> {
    let la_loi = |v: &GiaTri| matches!(v, GiaTri::Chu(s) if s.starts_with('#'));
    let mut kq = KiemTinhLai {
        loi: Vec::new(),
        tong: Vec::new(),
    };
    for ten in tdp.iter().map(AsRef::as_ref) {
        let sh = so_.sh(ten)?;
        for r in DONG_LOAI..=DONG_TONG {
            for c in 3..=COT_CON {
                let v = sh.gt(r, c);
                if la_loi(v) {
                    kq.loi.push(format!("{ten}!{}{r} = {}", chu_cot(c), v.chu()));
                }
            }
        }
    }
    let st = so_.sh(&sheet_tong(so_)?)?;
    for (_, r) in dong_tong_hop(st)? {
        let row: Vec<&GiaTri> = (1..=SO_COT_TONG).map(|c| st.gt(r, c)).collect();
        let lay_o = |i: usize| row.get(i).map_or(GiaTri::Rong, |v| (*v).clone());
        let ten = row.get(1).map_or(String::new(), |v| v.chu());
        let gia = [lay_o(4), lay_o(5), lay_o(6), lay_o(9), lay_o(10), lay_o(13)];
        let k = nfc(&ten);
        match kq.tong.iter_mut().find(|(x, _)| *x == k) {
            Some(x) => x.1 = gia,
            None => kq.tong.push((k, gia)),
        }
        for v in row.iter().skip(2).filter(|v| la_loi(v)) {
            kq.loi.push(format!("{SHEET_TONG} \"{ten}\": {}", v.chu()));
        }
    }
    Ok(kq)
}
