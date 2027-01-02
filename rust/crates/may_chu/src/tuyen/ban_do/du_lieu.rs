//! Dữ liệu ghép của trang Bản đồ (trung_tam/ban_do.du_lieu): Bước 1 gộp theo TDP đã phủ quy chủ, bảng cập nhật, quy chủ, phiên của
//! từng TDP — và ba nhớ đệm của cửa.
//!
//! **Nhớ đệm** (mỗi tiến trình cửa một bản, như bản Python mỗi tiến trình uvicorn một bản; không chung với Python). Mỗi lượt đọc hỏi lại
//! [`Moc`] của địa bàn: (số dòng, id lớn nhất) của phan_loai_thua và quy_chu_thua, (số dòng, id lớn nhất, tổng phien_ban) của
//! quy_chu_sua — day_len thay bảng hay máy thợ thay phần Bước 1 của một TDP → id mới; sửa quy chủ trên máy chủ → phien_ban tăng.
//! - tờ: JSON đã giải nén theo (id tờ, sha256) — sha256 đổi khi đẩy bản vẽ khác, nên không bao giờ cũ; giữ [`NHO_TO`] tờ gần nhất.
//! - các dòng Bước 1 đã đọc, theo (địa bàn, mốc phan_loai_thua): sửa quy chủ không phải đọc lại 30.000 dòng.
//! - dữ liệu ghép theo (địa bàn, TDP) + cả [`Moc`]; giữ [`NHO_DL`] bản.
//! - thân đã đóng gói của một tờ (bản gọn của lớp tất cả tờ; thân GET …/ban-do/to) theo mọi đầu vào của nó (id + sha256 tờ, tờ hiện,
//!   cách xem, tên / màu bộ, mã địa bàn, TDP…) kèm DẤU dữ liệu ghép của chính các thửa trong tờ ([`DuLieu::dau`]: băm dòng Bước 1 / dòng
//!   cập nhật của các mã đó): sửa quy chủ một thửa chỉ làm tờ chứa thửa đó tính lại. Tờ có lỗi đọc không nhớ (như bản Python).

use std::collections::{HashMap, HashSet};
use std::hash::{DefaultHasher, Hash, Hasher};
use std::sync::{Arc, LazyLock, Mutex, MutexGuard, PoisonError};

use loi::gia::{Tu, V};
use loi::ui_core::ban_do as bd;

use super::json::{self, J};
use super::nhuong;
use crate::loi_api::{Kq, Loi};

pub const NHO_TO: usize = 60;
pub const NHO_DL: usize = 4;
pub const NHO_GON_TOI_DA: usize = 2000;
/// trần byte của một lứa bản gọn (Cẩm Lý cả hai cách xem ~70 MB)
pub const NHO_GON_BYTE: usize = 128 << 20;
/// = scripts/quy_chu.NGOAI_DS
pub const NGOAI_DS: &str = "Ngoài danh sách phân loại";
const COT_QUY_CHU: [&str; 6] = ["Tên chủ", "Ghi chú", "Thông tin chủ", "Trạng thái đơn", "In lại", "Ghi chú đơn"];

/// (số dòng, id lớn nhất) của phan_loai_thua, của quy_chu_thua; (số dòng, id lớn nhất, tổng phien_ban) của quy_chu_sua.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct Moc {
    pub phan_loai: (i64, Option<i64>),
    pub quy_chu: (i64, Option<i64>),
    pub sua: (i64, Option<i64>, i64),
}

impl Moc {
    /// `repr()` của bộ ba như bản Python — đi vào phien_ban của app điện thoại.
    pub fn repr(&self) -> String {
        let s = |x: Option<i64>| x.map_or_else(|| "None".to_string(), |n| n.to_string());
        format!(
            "(({}, {}), ({}, {}), ({}, {}, {}))",
            self.phan_loai.0,
            s(self.phan_loai.1),
            self.quy_chu.0,
            s(self.quy_chu.1),
            self.sua.0,
            s(self.sua.1),
            self.sua.2
        )
    }
}

/// dict `{khóa: giá trị}` giữ thứ tự, tra theo khóa.
#[derive(Default)]
pub struct Bang {
    ds: Vec<(Box<str>, J)>,
    chi_so: HashMap<Box<str>, usize>,
}

impl Bang {
    pub fn dat(&mut self, k: &str, v: J) {
        match self.chi_so.get(k) {
            Some(&i) => {
                if let Some(o) = self.ds.get_mut(i) {
                    o.1 = v;
                }
            }
            None => {
                self.chi_so.insert(k.into(), self.ds.len());
                self.ds.push((k.into(), v));
            }
        }
    }

    pub fn lay(&self, k: &str) -> Option<&J> {
        self.chi_so.get(k).and_then(|&i| self.ds.get(i)).map(|x| &x.1)
    }

    pub fn co(&self, k: &str) -> bool {
        self.chi_so.contains_key(k)
    }

    /// Các cặp (khóa, giá trị) theo thứ tự chèn, như duyệt dict Python.
    pub fn cac(&self) -> impl Iterator<Item = (&str, &J)> {
        self.ds.iter().map(|(k, v)| (k.as_ref(), v))
    }

    fn tu_v(v: &V) -> Kq<Bang> {
        let V::Tu(t) = v else {
            return Err(Loi::Nhuong("không phải dict"));
        };
        let mut b = Bang::default();
        for (k, x) in &t.0 {
            b.dat(k, J::tu_v(x)?);
        }
        Ok(b)
    }

    /// Cả dict dạng [`V`].
    pub fn tat_ca(&self) -> Tu {
        json::tu_v(&self.ds)
    }

    /// Chỉ các khóa cần (ghep chỉ tra theo khóa nên kết quả như cả dict), giữ thứ tự gốc.
    pub fn con<'a>(&self, khoa: impl Iterator<Item = &'a str>) -> Tu {
        let mut i: Vec<usize> = khoa.filter_map(|k| self.chi_so.get(k).copied()).collect();
        i.sort_unstable();
        i.dedup();
        json::tu_v(&i.iter().filter_map(|&i| self.ds.get(i).cloned()).collect::<Vec<_>>())
    }
}

pub struct DuLieu {
    pub moc: Moc,
    pub tdp: String,
    pub gd1: Bang,
    pub cap_nhat: Bang,
    pub moi_nk: Bang,
    pub ngoai: Bang,
    /// {TDP: phiên Bước 1}
    pub dot: Vec<(String, String)>,
}

impl DuLieu {
    /// Dấu phần dữ liệu ghép các thửa `ma` dùng (dòng Bước 1 và dòng cập nhật của từng mã).
    pub fn dau(&self, ma: &[String]) -> u64 {
        let mut h = DefaultHasher::new();
        self.tdp.hash(&mut h);
        for m in ma {
            m.hash(&mut h);
            for b in [&self.gd1, &self.cap_nhat] {
                match b.lay(m) {
                    Some(v) => {
                        1_u8.hash(&mut h);
                        bam(v, &mut h);
                    }
                    None => 0_u8.hash(&mut h),
                }
            }
        }
        h.finish()
    }

    pub fn phien_cua(&self, tdp: &str) -> &str {
        self.dot.iter().rev().find(|(t, _)| t == tdp).map_or("", |x| x.1.as_str())
    }
}

/// Một dòng phan_loai_thua: (tdp, thu_tu_tdp, phiên, mã tờ-thửa, gia_tri).
pub type DongB1 = (String, i32, String, String, J);
/// Bước 1 theo ((thu_tu_tdp, TDP), (phiên, {mã: dòng})), xếp theo thu_tu_tdp.
pub type Buoc1 = Vec<((i32, String), (String, Bang))>;

/// `theo_tdp.setdefault((thu_tu, tdp), [phiên, {}])[1][ma] = gt` rồi xếp ổn định theo thu_tu (dòng đã theo thu_tu_tdp, id).
pub fn nhom_b1(dong: Vec<DongB1>) -> Buoc1 {
    let mut theo_tdp: Buoc1 = Vec::new();
    let mut vi_tri: HashMap<(i32, String), usize> = HashMap::new();
    for (t, thu_tu, phien, ma, gt) in dong {
        let k = (thu_tu, t);
        let i = match vi_tri.get(&k) {
            Some(&i) => i,
            None => {
                vi_tri.insert(k.clone(), theo_tdp.len());
                theo_tdp.push((k, (phien, Bang::default())));
                theo_tdp.len() - 1
            }
        };
        if let Some(x) = theo_tdp.get_mut(i) {
            x.1.1.dat(&ma, gt);
        }
    }
    theo_tdp.sort_by_key(|x| x.0.0);
    theo_tdp
}

/// Dữ liệu ghép (phần tính đồng bộ).
pub fn tinh(moc: Moc, tdp: &str, theo_tdp: &Buoc1, qt: &[(String, J)], qs: &[(String, J)]) -> Kq<DuLieu> {
    let moi = ghep_quy_chu(qt, qs, false)?;
    let ngoai = ghep_quy_chu(qt, qs, true)?;
    let (moi_v, ngoai_v) = (moi.tat_ca(), ngoai.tat_ca());
    let cac: Vec<(V, Tu)> = theo_tdp.iter().map(|((_, t), (_, b))| (V::Chu(t.clone()), b.tat_ca())).collect();
    let tham: Vec<(&V, &Tu)> = cac.iter().map(|(t, b)| (t, b)).collect();
    let gd1 = nhuong(bd::gop_gd1_theo_tdp(&tham, &V::Chu(tdp.to_string())))?;
    let V::Tu(gd1_tu) = &gd1 else {
        return Err(Loi::Nhuong("Bước 1 không phải dict"));
    };
    let phu = nhuong(bd::phu_nhat_ky(gd1_tu, &moi_v))?;
    let cap_nhat = nhuong(bd::cap_nhat_may(&moi_v, &ngoai_v, gd1_tu))?;
    let mut dot = Vec::new();
    for ((_, t), (p, _)) in theo_tdp {
        match dot.iter_mut().find(|(x, _): &&mut (String, String)| x == t) {
            Some(x) => x.1.clone_from(p),
            None => dot.push((t.clone(), p.clone())),
        }
    }
    Ok(DuLieu {
        moc,
        tdp: tdp.to_string(),
        gd1: Bang::tu_v(&phu)?,
        cap_nhat: Bang::tu_v(&cap_nhat)?,
        moi_nk: moi,
        ngoai,
        dot,
    })
}

fn bam(v: &J, h: &mut DefaultHasher) {
    match v {
        J::Rong => 0_u8.hash(h),
        J::Dung(b) => (1_u8, b).hash(h),
        J::So(n) => (2_u8, n).hash(h),
        J::Thuc(x) => (3_u8, x.to_bits()).hash(h),
        J::Chu(s) => (4_u8, s).hash(h),
        J::Ds(d) => {
            (5_u8, d.len()).hash(h);
            for x in d {
                bam(x, h);
            }
        }
        J::Tu(t) => {
            (6_u8, t.len()).hash(h);
            for (k, x) in t {
                k.hash(h);
                bam(x, h);
            }
        }
    }
}

// ------------------------------------------------------------------------------------------------------------ ghep_quy_chu
/// `bool(v)` của Python.
pub fn co(v: &J) -> bool {
    match v {
        J::Rong => false,
        J::Dung(b) => *b,
        J::So(n) => *n != 0,
        J::Thuc(x) => *x != 0.0,
        J::Chu(s) => !s.is_empty(),
        J::Ds(d) => !d.is_empty(),
        J::Tu(t) => !t.is_empty(),
    }
}

/// `str(v)` của giá trị đơn; danh sách / dict → nhường.
pub fn str_j(v: &J) -> Kq<String> {
    Ok(match v {
        J::Rong => "None".into(),
        J::Dung(b) => if *b { "True" } else { "False" }.into(),
        J::So(n) => n.to_string(),
        J::Thuc(x) => loi::py::repr(*x),
        J::Chu(s) => s.to_string(),
        J::Ds(_) | J::Tu(_) => return Err(Loi::Nhuong("str của danh sách / dict")),
    })
}

fn dict(v: &J) -> Kq<&[(Box<str>, J)]> {
    match v {
        J::Tu(t) => Ok(t),
        _ => Err(Loi::Nhuong("quy chủ không phải dict")),
    }
}

/// `str((d.get('luc') or {}).get(cot) or d.get('Thời điểm') or '')`
fn luc_cot(d: &[(Box<str>, J)], cot: &str) -> Kq<String> {
    let lay = |k: &str| d.iter().find(|(x, _)| x.as_ref() == k).map(|x| &x.1);
    let luc = lay("luc").filter(|v| co(v));
    let mot = match luc {
        Some(l) => dict(l)?.iter().find(|(x, _)| x.as_ref() == cot).map(|x| &x.1),
        None => None,
    };
    match mot.filter(|v| co(v)).or_else(|| lay("Thời điểm").filter(|v| co(v))) {
        Some(v) => str_j(v),
        None => Ok(String::new()),
    }
}

fn lay_tu<'a>(d: &'a [(Box<str>, J)], k: &str) -> Option<&'a J> {
    d.iter().find(|(x, _)| x.as_ref() == k).map(|x| &x.1)
}

fn dat_tu(d: &mut Vec<(Box<str>, J)>, k: &str, v: J) {
    match d.iter_mut().find(|(x, _)| x.as_ref() == k) {
        Some(x) => x.1 = v,
        None => d.push((k.into(), v)),
    }
}

/// trung_tam/ban_do.ghep_quy_chu: quy chủ máy quản trị đã đẩy (quy_chu_thua) phủ phần sửa trên máy chủ (quy_chu_sua) theo từng cột, lúc
/// sửa mới hơn thắng (bằng nhau: máy chủ). ngoai=true: chỉ giá trị của thửa ngoài danh sách phân loại.
pub fn ghep_quy_chu(tu_may: &[(String, J)], tren_may_chu: &[(String, J)], ngoai: bool) -> Kq<Bang> {
    let la = |d: &J| -> Kq<bool> { Ok((lay_tu(dict(d)?, "Sheet").and_then(J::chu) == Some(NGOAI_DS)) == ngoai) };
    let mut out = Bang::default();
    for (ma, d) in tu_may {
        if la(d)? {
            out.dat(ma, d.clone());
        }
    }
    for (ma, g) in tren_may_chu {
        if !la(g)? {
            continue;
        }
        let g = dict(g)?;
        let r = match out.lay(ma) {
            Some(r) => Some(dict(r)?),
            None => None,
        };
        let mut lay = Vec::new();
        for c in COT_QUY_CHU {
            if lay_tu(g, c).is_none() {
                continue;
            }
            let lay_c = match r {
                None => true,
                Some(r) => lay_tu(r, c).is_none() || luc_cot(g, c)? >= luc_cot(r, c)?,
            };
            if lay_c {
                lay.push(c);
            }
        }
        if lay.is_empty() {
            continue;
        }
        // dict(r or {'TDP': g.get('TDP', ''), 'Phiên': g.get('Phiên', '')})
        let mut moi: Vec<(Box<str>, J)> = match r {
            Some(r) if !r.is_empty() => r.to_vec(),
            _ => vec![
                ("TDP".into(), lay_tu(g, "TDP").cloned().unwrap_or_else(|| J::Chu("".into()))),
                ("Phiên".into(), lay_tu(g, "Phiên").cloned().unwrap_or_else(|| J::Chu("".into()))),
            ],
        };
        let mut luc = match lay_tu(&moi, "luc").filter(|v| co(v)) {
            Some(l) => dict(l)?.to_vec(),
            None => Vec::new(),
        };
        let mut lon = match lay_tu(&moi, "Thời điểm").filter(|v| co(v)) {
            Some(v) => str_j(v)?,
            None => String::new(),
        };
        for c in &lay {
            let gt = lay_tu(g, c).cloned().unwrap_or(J::Rong);
            dat_tu(&mut moi, c, gt);
            let l = luc_cot(g, c)?;
            if l > lon {
                lon.clone_from(&l);
            }
            dat_tu(&mut luc, c, J::Chu(l.into()));
        }
        dat_tu(&mut moi, "luc", J::Tu(luc));
        dat_tu(&mut moi, "Thời điểm", J::Chu(lon.into()));
        out.dat(ma, J::Tu(moi));
    }
    Ok(out)
}

// ------------------------------------------------------------------------------------------------------------ nhớ đệm
/// (khóa, giá trị) theo thứ tự dùng — mục cuối là mục vừa dùng.
type Lru<K, T> = Vec<(K, T)>;

/// Thân đã đóng gói của một tờ, mã các thửa của nó và dấu dữ liệu ghép lúc đóng gói.
#[derive(Clone)]
pub struct Ban {
    pub ma: Arc<Vec<String>>,
    pub dau: u64,
    pub than: Arc<Vec<u8>>,
}

struct Nho {
    to: Lru<(i64, String), Arc<Vec<u8>>>,
    /// (địa bàn, mốc phan_loai_thua) → Bước 1
    b1: Lru<(i64, MocB1), Arc<Buoc1>>,
    dl: Lru<(i64, String), Arc<DuLieu>>,
    /// lứa bản gọn theo (địa bàn, TDP)
    gon: Lru<(i64, String), HashMap<String, Ban>>,
    /// thân GET …/ban-do/to theo khóa đầu vào
    mot: Lru<String, Ban>,
    /// chỉ mục xứ đồng mọi tờ cho tim_chu theo (địa bàn, dấu vân tay danh sách tờ) — tên đã bỏ dấu sẵn
    xd: Lru<(i64, u64), Arc<bd::ChiMucXuDong>>,
    /// chỉ mục tên chủ cho tim_chu theo (địa bàn, mốc dữ liệu ghép) — tên đã bỏ dấu + xếp sẵn
    tim: Lru<(i64, Moc), Arc<bd::ChiMucTim>>,
    /// tập mã tờ-thửa trên bản đồ theo (địa bàn, dấu vân tay nguồn tờ) — sheet "không có số thửa trong tờ bản đồ"
    ma_bd: Lru<(i64, u64), Arc<HashSet<String>>>,
    /// thân Cần quy chủ đã đóng gói theo khóa đầu vào (địa bàn, TDP, cach, mốc dữ liệu ghép, dấu vân tay tờ)
    cqc: Lru<String, Arc<Vec<u8>>>,
}

/// (số dòng, id lớn nhất) của phan_loai_thua
type MocB1 = (i64, Option<i64>);

const NHO_B1: usize = 2;
const NHO_MOT: usize = 20;

static NHO: LazyLock<Mutex<Nho>> = LazyLock::new(|| {
    Mutex::new(Nho {
        to: Vec::new(),
        b1: Vec::new(),
        dl: Vec::new(),
        gon: Vec::new(),
        mot: Vec::new(),
        xd: Vec::new(),
        tim: Vec::new(),
        ma_bd: Vec::new(),
        cqc: Vec::new(),
    })
});

fn nho() -> MutexGuard<'static, Nho> {
    NHO.lock().unwrap_or_else(PoisonError::into_inner)
}

/// Tìm theo khóa; có thì đưa xuống cuối (vừa dùng).
fn lay<K: PartialEq, T: Clone>(ds: &mut Lru<K, T>, k: &K) -> Option<T> {
    let i = ds.iter().position(|x| x.0 == *k)?;
    let x = ds.remove(i);
    let v = x.1.clone();
    ds.push(x);
    Some(v)
}

/// Thêm / thay; quá `toi_da` thì bỏ mục lâu nhất chưa dùng.
fn cat<K: PartialEq, T>(ds: &mut Lru<K, T>, k: K, v: T, toi_da: usize) {
    ds.retain(|x| x.0 != k);
    ds.push((k, v));
    while ds.len() > toi_da {
        ds.remove(0);
    }
}

pub fn lay_to(id: i64, sha: &str) -> Option<Arc<Vec<u8>>> {
    lay(&mut nho().to, &(id, sha.to_string()))
}

pub fn cat_to(id: i64, sha: &str, b: Arc<Vec<u8>>) {
    cat(&mut nho().to, (id, sha.to_string()), b, NHO_TO);
}

pub fn lay_b1(db: i64, moc: &Moc) -> Option<Arc<Buoc1>> {
    lay(&mut nho().b1, &(db, moc.phan_loai))
}

pub fn cat_b1(db: i64, moc: &Moc, b: Arc<Buoc1>) {
    cat(&mut nho().b1, (db, moc.phan_loai), b, NHO_B1);
}

/// Khóa tính dữ liệu ghép của (địa bàn, TDP): nhiều lượt đọc cùng gặp mốc mới (vd mọi trang đang mở đọc lại thẻ thửa sau một lần lưu quy
/// chủ) thì một lượt tính, các lượt khác chờ rồi lấy bản đã nhớ — không tính song song cùng một thứ (bộ nhớ đỉnh nhân theo số người).
pub fn khoa_tinh(db: i64, tdp: &str) -> Arc<tokio::sync::Mutex<()>> {
    let mut k = KHOA_TINH.lock().unwrap_or_else(PoisonError::into_inner);
    Arc::clone(k.entry((db, tdp.to_string())).or_default())
}

/// (địa bàn, TDP đã qua chon_tdp) → khóa tính: số mục theo số TDP có thật, không theo đầu vào.
type KhoaTinh = HashMap<(i64, String), Arc<tokio::sync::Mutex<()>>>;
static KHOA_TINH: LazyLock<Mutex<KhoaTinh>> = LazyLock::new(|| Mutex::new(HashMap::new()));

pub fn lay_dl(db: i64, tdp: &str, moc: &Moc) -> Option<Arc<DuLieu>> {
    lay(&mut nho().dl, &(db, tdp.to_string())).filter(|d| d.moc == *moc)
}

pub fn cat_dl(db: i64, d: Arc<DuLieu>) {
    cat(&mut nho().dl, (db, d.tdp.clone()), d, NHO_DL);
}

/// Bản gọn của một tờ trong lứa (địa bàn, TDP) — bên gọi so dấu với dữ liệu ghép hiện tại.
pub fn lay_gon(db: i64, tdp: &str, k: &str) -> Option<Ban> {
    let mut n = nho();
    let i = n.gon.iter().position(|x| x.0.0 == db && x.0.1 == tdp)?;
    let lua = n.gon.remove(i);
    let b = lua.1.get(k).cloned();
    n.gon.push(lua); // lứa vừa dùng: không bị bỏ trước lứa ít dùng
    b
}

pub fn cat_gon(db: i64, tdp: &str, k: String, b: Ban) {
    let mut n = nho();
    let khoa = (db, tdp.to_string());
    let mut lua = match n.gon.iter().position(|x| x.0 == khoa) {
        Some(i) => n.gon.remove(i).1,
        None => HashMap::new(),
    };
    them_lua(&mut lua, k, b);
    cat(&mut n.gon, khoa, lua, NHO_DL);
}

/// Thêm một thân vào lứa; lứa đã đủ [`NHO_GON_TOI_DA`] tờ hay [`NHO_GON_BYTE`] byte thì bỏ cả lứa trước (như bản Python bỏ cả lứa khi
/// đủ số tờ). Khóa mang sha256 tờ / tên, màu bộ: bản vẽ đẩy lại hay bộ đổi tên thì thân cũ nằm lại tới trần — trần theo byte giữ bộ nhớ
/// của cửa có hạn cả khi thân từng tờ lớn.
fn them_lua(lua: &mut HashMap<String, Ban>, k: String, b: Ban) {
    let co = lua.values().map(|x| x.than.len()).sum::<usize>() + b.than.len();
    if lua.len() >= NHO_GON_TOI_DA || co > NHO_GON_BYTE {
        lua.clear();
    }
    lua.insert(k, b);
}

pub fn lay_mot(k: &str) -> Option<Ban> {
    lay(&mut nho().mot, &k.to_string())
}

pub fn cat_mot(k: String, b: Ban) {
    cat(&mut nho().mot, k, b, NHO_MOT);
}

/// Xứ đồng của mọi tờ (tim_chu) đã tính theo dấu vân tay danh sách tờ — bản vẽ đổi thì dấu đổi, không bao giờ cũ.
pub fn lay_xd(db: i64, dau: u64) -> Option<Arc<bd::ChiMucXuDong>> {
    lay(&mut nho().xd, &(db, dau))
}

pub fn cat_xd(db: i64, dau: u64, v: Arc<bd::ChiMucXuDong>) {
    cat(&mut nho().xd, (db, dau), v, NHO_DL);
}

/// Chỉ mục tên chủ đã dựng theo mốc dữ liệu ghép — dữ liệu đổi thì mốc đổi, không bao giờ cũ.
pub fn lay_tim(db: i64, moc: &Moc) -> Option<Arc<bd::ChiMucTim>> {
    lay(&mut nho().tim, &(db, *moc))
}

pub fn cat_tim(db: i64, moc: Moc, v: Arc<bd::ChiMucTim>) {
    cat(&mut nho().tim, (db, moc), v, NHO_DL);
}

/// Tập mã tờ-thửa có trên bản đồ đã tính theo dấu vân tay nguồn tờ — bản vẽ đổi thì dấu đổi, không bao giờ cũ.
pub fn lay_ma_bd(db: i64, dau: u64) -> Option<Arc<HashSet<String>>> {
    lay(&mut nho().ma_bd, &(db, dau))
}

pub fn cat_ma_bd(db: i64, dau: u64, v: Arc<HashSet<String>>) {
    cat(&mut nho().ma_bd, (db, dau), v, NHO_DL);
}

/// Thân Cần quy chủ đã đóng gói (khóa mang mốc + dấu vân tay tờ: dữ liệu/bản vẽ đổi là khóa đổi, không bao giờ cũ).
pub fn lay_cqc(k: &str) -> Option<Arc<Vec<u8>>> {
    lay(&mut nho().cqc, &k.to_string())
}

pub fn cat_cqc(k: String, v: Arc<Vec<u8>>) {
    cat(&mut nho().cqc, k, v, NHO_DL * 2);
}

#[cfg(test)]
mod test {
    use super::*;

    fn j(s: &str) -> J {
        json::doc(s.as_bytes()).unwrap()
    }

    #[test]
    fn lua_gon_co_tran_byte() {
        let ban = |n: usize| Ban {
            ma: Arc::new(Vec::new()),
            dau: 0,
            than: Arc::new(vec![b' '; n]),
        };
        let mut lua = HashMap::new();
        for i in 0..3 {
            them_lua(&mut lua, format!("a{i}"), ban(NHO_GON_BYTE / 4));
        }
        assert_eq!(lua.len(), 3);
        them_lua(&mut lua, "b".into(), ban(NHO_GON_BYTE / 2));
        assert_eq!(lua.keys().collect::<Vec<_>>(), ["b"]);
        for i in 0..NHO_GON_TOI_DA {
            them_lua(&mut lua, format!("c{i}"), ban(1));
        }
        assert!(lua.len() <= NHO_GON_TOI_DA && !lua.contains_key("b"));
    }

    #[test]
    fn khoa_tinh_chung_mot_ban_moi_dia_ban_tdp() {
        assert!(Arc::ptr_eq(&khoa_tinh(-9, "A"), &khoa_tinh(-9, "A")));
        assert!(!Arc::ptr_eq(&khoa_tinh(-9, "A"), &khoa_tinh(-9, "")));
    }

    #[test]
    fn moc_nhu_repr_python() {
        let m = Moc {
            phan_loai: (5, Some(120)),
            quy_chu: (0, None),
            sua: (0, None, 0),
        };
        assert_eq!(m.repr(), "((5, 120), (0, None), (0, None, 0))");
    }

    #[test]
    fn ghep_quy_chu_theo_cot() {
        let may = vec![
            (
                "1_1".to_string(),
                j(r#"{"TDP":"A","Tên chủ":"Cũ","Thời điểm":"2026-11-01 10:00:00"}"#),
            ),
            ("1_2".to_string(), j(r#"{"Sheet":"Ngoài danh sách phân loại","Tên chủ":"N"}"#)),
            ("1_3".to_string(), j("{}")),
        ];
        let sua = vec![
            (
                "1_1".to_string(),
                j(r#"{"Ghi chú":"g","Tên chủ":"Mới","luc":{"Tên chủ":"2026-10-01 00:00:00","Ghi chú":"2026-11-02 00:00:00"}}"#),
            ),
            (
                "1_3".to_string(),
                j(r#"{"TDP":"B","Phiên":"p","Tên chủ":"T","luc":{"Tên chủ":"x"}}"#),
            ),
        ];
        let b = ghep_quy_chu(&may, &sua, false).unwrap();
        let s = |k| String::from_utf8(json::in_ra(&b.lay(k).unwrap().v()).unwrap()).unwrap();
        assert_eq!(
            s("1_1"),
            r#"{"TDP":"A","Tên chủ":"Cũ","Thời điểm":"2026-11-02 00:00:00","Ghi chú":"g","luc":{"Ghi chú":"2026-11-02 00:00:00"}}"#
        );
        assert_eq!(
            s("1_3"),
            r#"{"TDP":"B","Phiên":"p","Tên chủ":"T","luc":{"Tên chủ":"x"},"Thời điểm":"x"}"#
        );
        assert!(!b.co("1_2"));
        assert!(ghep_quy_chu(&may, &sua, true).unwrap().co("1_2"));
    }
}
