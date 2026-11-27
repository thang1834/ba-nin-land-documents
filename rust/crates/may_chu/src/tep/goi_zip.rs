//! Gói ZIP xác định, tải tiếp được — bản Rust của trung_tam/goi_zip.py: gói hồ sơ xuất kèm báo cáo Bước 5 (mục là tệp kho) và gói của
//! một phần Chia phiên đã giữ trong vé (thêm mục dựng sẵn bằng bytes — bảng xlsx bản Python dựng lúc cấp vé; dựng gói Chia mới vẫn ở
//! Python). Cùng danh sách mục + mốc giờ → cùng từng byte, cùng `co`, cùng ETag với bản
//! Python: ZIP_STORED, không thư mục / chú thích, cờ UTF-8 khi tên không ASCII, ZIP64 khi tệp / vị trí / danh mục vượt 4 GB hay ≥ 65.535
//! mục. CRC-32 tệp kho lưu đệm ở `<kho>/.crc/<2>/<2>/<sha256>` (8 chữ hex, ghi qua tên tạm rồi đổi tên) như `KhoTep.crc32` — hai bản
//! dùng chung số đã lưu.
//!
//! Phát (`phat`): một luồng chặn (spawn_blocking) đọc tệp từ đúng byte đầu của khoảng, gửi từng khúc qua kênh; người tải ngắt → kênh
//! đóng → luồng dừng, tệp đóng. Tệp mất / ngắn hơn giữa chừng → lỗi thân, kết nối đứt (như TepThieu của bản Python).

use std::collections::HashMap;
use std::fs::File;
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::pin::Pin;
use std::task::{Context, Poll};

use axum::body::Bytes;
use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use http_body::Frame;
use sha2::{Digest, Sha256};
use tokio::sync::mpsc;

use crate::json_py::J;
use crate::loi_api::{Kq, Loi};

const KHUC: usize = 1024 * 1024;
/// goi_zip.PHIEN_BAN
const PHIEN_BAN: u32 = 1;
const TRAN_32: u64 = 0xFFFF_FFFF;
const TRAN_16: u64 = 0xFFFF;

/// Nguồn của một mục: tệp kho (sha256, số byte) hay nội dung dựng sẵn.
pub enum Nguon {
    Kho(String, u64),
    Byte(Vec<u8>),
}

struct Muc {
    ten: String,
    /// sha256 của tệp kho; mục dựng sẵn: sha256 của nội dung (chỉ cho ETag).
    sha: String,
    dl: Option<Vec<u8>>,
    co: u64,
    vt: u64,
    z64: bool,
    vt64: bool,
}

impl Muc {
    fn can(&self) -> u16 {
        if self.z64 || self.vt64 { 45 } else { 20 }
    }

    fn co_hieu(&self) -> u16 {
        if self.ten.is_ascii() { 0 } else { 0x800 }
    }

    fn them_dau(&self) -> Vec<u8> {
        let mut b = Vec::new();
        if self.z64 {
            b.extend_from_slice(&1u16.to_le_bytes());
            b.extend_from_slice(&16u16.to_le_bytes());
            b.extend_from_slice(&self.co.to_le_bytes());
            b.extend_from_slice(&self.co.to_le_bytes());
        }
        b
    }

    fn them_cd(&self) -> Vec<u8> {
        let mut truong: Vec<u64> = Vec::new();
        if self.z64 {
            truong.extend([self.co, self.co]);
        }
        if self.vt64 {
            truong.push(self.vt);
        }
        let mut b = Vec::new();
        if !truong.is_empty() {
            b.extend_from_slice(&1u16.to_le_bytes());
            b.extend_from_slice(&((8 * truong.len()) as u16).to_le_bytes());
            for t in truong {
                b.extend_from_slice(&t.to_le_bytes());
            }
        }
        b
    }

    fn dai_dau(&self) -> u64 {
        30 + self.ten.len() as u64 + self.them_dau().len() as u64
    }

    fn dai_cd(&self) -> u64 {
        46 + self.ten.len() as u64 + self.them_cd().len() as u64
    }
}

#[derive(Clone, Copy)]
enum Kieu {
    Dau(usize),
    Than(usize),
    Cd,
    Het,
}

pub struct GoiZip {
    muc: Vec<Muc>,
    /// `luc.isoformat()` (giờ Việt Nam không múi) như ra_json giữ trong vé.
    luc: Option<String>,
    ngay: u16,
    gio: u16,
    phan: Vec<(u64, u64, Kieu)>,
    het: Vec<u8>,
    pub co: u64,
    pub etag: String,
}

/// `datetime.fromisoformat` dạng `YYYY-MM-DDTHH:MM:SS[.ffffff]` → (năm, tháng, ngày, giờ, phút, giây); dạng khác → nhường.
fn tach_gio(s: &str) -> Kq<(u32, u32, u32, u32, u32, u32)> {
    let la = Loi::Nhuong("mốc giờ của gói dạng lạ");
    let b = s.as_bytes();
    let dung = (b.len() == 19 || (b.len() == 26 && b[19] == b'.'))
        && b.iter().enumerate().all(|(i, c)| match i {
            4 | 7 => *c == b'-',
            10 => *c == b'T',
            13 | 16 => *c == b':',
            19 => *c == b'.',
            _ => c.is_ascii_digit(),
        });
    if !dung {
        return Err(la);
    }
    let so = |a: usize, z: usize| {
        s.get(a..z)
            .and_then(|x| x.parse::<u32>().ok())
            .ok_or(Loi::Nhuong("mốc giờ của gói dạng lạ"))
    };
    let (y, mo, d, h, mi, se) = (so(0, 4)?, so(5, 7)?, so(8, 10)?, so(11, 13)?, so(14, 16)?, so(17, 19)?);
    if !(1..=12).contains(&mo) || !(1..=31).contains(&d) || h > 23 || mi > 59 || se > 59 || y == 0 {
        return Err(la);
    }
    Ok((y, mo, d, h, mi, se))
}

/// goi_zip._gio_dos
fn gio_dos(luc: Option<&str>) -> Kq<(u16, u16)> {
    let Some(luc) = luc else { return Ok(((1 << 5) | 1, 0)) };
    let (y, mo, d, h, mi, se) = tach_gio(luc)?;
    if y < 1980 {
        return Ok(((1 << 5) | 1, 0));
    }
    let ngay = ((y - 1980) << 9) | (mo << 5) | d;
    let gio = (h << 11) | (mi << 5) | (se / 2);
    Ok((
        u16::try_from(ngay).map_err(|_| Loi::Nhuong("năm của gói quá lớn"))?,
        u16::try_from(gio).map_err(|_| Loi::Nhuong("giờ của gói lạ"))?,
    ))
}

fn chu_json(s: &str) -> Kq<String> {
    serde_json::to_string(s).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

impl GoiZip {
    /// GoiZip(muc=[(tên, (sha256, số byte))], luc): luc là `isoformat()` của mốc giờ (giờ Việt Nam không múi) hay None.
    pub fn moi(ds: Vec<(String, Nguon)>, luc: Option<String>) -> Kq<Self> {
        let (ngay, gio) = gio_dos(luc.as_deref())?;
        let mut muc = Vec::with_capacity(ds.len());
        let mut phan = Vec::with_capacity(ds.len() * 2 + 2);
        let mut vt: u64 = 0;
        for (i, (ten, nguon)) in ds.into_iter().enumerate() {
            // tên quá 65.535 byte: struct.pack của bản Python lỗi giữa lúc phát (bản Rust cắt `as u16` thành gói hỏng) → nhường
            if ten.len() > 0xFFFF {
                return Err(Loi::Nhuong("tên mục của gói quá dài"));
            }
            let (sha, dl, co) = match nguon {
                // sha256 lạ (vé / danh sách hỏng): đường dẫn tệp kho và .crc không được ra ngoài kho — nhường
                Nguon::Kho(sha, _) if !(sha.len() == 64 && sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))) => {
                    return Err(Loi::Nhuong("sha256 của mục gói lạ"));
                }
                Nguon::Kho(sha, co) => (sha, None, co),
                Nguon::Byte(b) => (hex(&Sha256::digest(&b)), Some(b.clone()), b.len() as u64),
            };
            let m = Muc {
                ten,
                sha,
                dl,
                co,
                vt,
                z64: co >= TRAN_32,
                vt64: vt >= TRAN_32,
            };
            phan.push((vt, m.dai_dau(), Kieu::Dau(i)));
            vt += m.dai_dau();
            if m.co > 0 {
                phan.push((vt, m.co, Kieu::Than(i)));
                vt += m.co;
            }
            muc.push(m);
        }
        let n = muc.len() as u64;
        let (cd_vt, cd_co) = (vt, muc.iter().map(Muc::dai_cd).sum::<u64>());
        if cd_co > 0 {
            phan.push((vt, cd_co, Kieu::Cd));
            vt += cd_co;
        }
        let mut het = Vec::new();
        if n >= TRAN_16 || cd_vt >= TRAN_32 || cd_co >= TRAN_32 {
            het.extend_from_slice(b"PK\x06\x06");
            het.extend_from_slice(&44u64.to_le_bytes());
            het.extend_from_slice(&45u16.to_le_bytes());
            het.extend_from_slice(&45u16.to_le_bytes());
            het.extend_from_slice(&0u32.to_le_bytes());
            het.extend_from_slice(&0u32.to_le_bytes());
            for x in [n, n, cd_co, cd_vt] {
                het.extend_from_slice(&x.to_le_bytes());
            }
            het.extend_from_slice(b"PK\x06\x07");
            het.extend_from_slice(&0u32.to_le_bytes());
            het.extend_from_slice(&(cd_vt + cd_co).to_le_bytes());
            het.extend_from_slice(&1u32.to_le_bytes());
        }
        het.extend_from_slice(b"PK\x05\x06");
        for x in [0u16, 0, n.min(TRAN_16) as u16, n.min(TRAN_16) as u16] {
            het.extend_from_slice(&x.to_le_bytes());
        }
        het.extend_from_slice(&(cd_co.min(TRAN_32) as u32).to_le_bytes());
        het.extend_from_slice(&(cd_vt.min(TRAN_32) as u32).to_le_bytes());
        het.extend_from_slice(&0u16.to_le_bytes());
        phan.push((vt, het.len() as u64, Kieu::Het));
        let co = vt + het.len() as u64;
        let mut dau = format!("[{PHIEN_BAN},{ngay},{gio},[");
        for (i, m) in muc.iter().enumerate() {
            if i > 0 {
                dau.push(',');
            }
            dau.push_str(&format!("[{},{},{}]", chu_json(&m.ten)?, m.co, chu_json(&m.sha)?));
        }
        dau.push_str("]]");
        let bam = hex(&Sha256::digest(dau.as_bytes()));
        Ok(Self {
            muc,
            luc,
            ngay,
            gio,
            phan,
            het,
            co,
            etag: format!("\"{}\"", &bam[..40]),
        })
    }

    /// GoiZip.tu_json(du_lieu của vé): mục `[tên, sha256, số byte]` hay `[tên, null, base64]` (dựng sẵn).
    pub fn tu_json(d: &J) -> Kq<Self> {
        let la = Loi::Nhuong("gói trong vé dạng lạ");
        let luc = match d.lay("luc") {
            v if !v.dung() => None,
            J::Chu(s) => Some(s.clone()),
            _ => return Err(la),
        };
        let J::Ds(ds) = d.lay("muc") else { return Err(la) };
        let mut muc = Vec::with_capacity(ds.len());
        for x in ds {
            let J::Ds(b) = x else {
                return Err(Loi::Nhuong("gói trong vé dạng lạ"));
            };
            match b.as_slice() {
                [J::Chu(ten), J::Chu(sha), J::So(co)] if !sha.is_empty() => {
                    let co = co.parse().map_err(|_| Loi::Nhuong("gói trong vé dạng lạ"))?;
                    muc.push((ten.clone(), Nguon::Kho(sha.clone(), co)));
                }
                [J::Chu(ten), sha, J::Chu(b64)] if !sha.dung() => {
                    let b = STANDARD.decode(b64).map_err(|_| Loi::Nhuong("base64 của mục dựng sẵn lạ"))?;
                    muc.push((ten.clone(), Nguon::Byte(b)));
                }
                _ => return Err(Loi::Nhuong("gói trong vé dạng lạ")),
            }
        }
        Self::moi(muc, luc)
    }

    /// GoiZip.ra_json
    pub fn ra_json(&self) -> serde_json::Value {
        serde_json::json!({
            "luc": self.luc,
            "muc": self.muc.iter().map(|m| match &m.dl {
                None => serde_json::json!([m.ten, m.sha, m.co]),
                Some(b) => serde_json::json!([m.ten, null, STANDARD.encode(b)]),
            }).collect::<Vec<_>>(),
        })
    }

    /// Số tệp kho (so_tep).
    pub fn so_tep(&self) -> usize {
        self.muc.iter().filter(|m| m.dl.is_none()).count()
    }

    /// Mọi tệp của gói có trên đĩa đúng số byte (bản Python tải về từ Drive tệp đã rời bộ đệm — không có thì nhường).
    pub fn du_tep(&self, kho: &Path) -> bool {
        self.muc
            .iter()
            .all(|m| m.dl.is_some() || std::fs::metadata(duong(kho, &m.sha)).is_ok_and(|x| x.is_file() && x.len() == m.co))
    }

    /// Phát byte [dau, cuoi] (cả hai đầu) của gói thành thân trả lời.
    pub fn phat(self, kho: PathBuf, dau: u64, cuoi: u64) -> ThanGoi {
        let (tx, rx) = mpsc::channel::<io::Result<Bytes>>(4);
        tokio::task::spawn_blocking(move || {
            let mut may = May {
                goi: &self,
                kho: &kho,
                crc: HashMap::new(),
                cd: None,
            };
            if let Err(e) = may.chay(dau, cuoi, &tx) {
                let _ = tx.blocking_send(Err(e));
            }
        });
        ThanGoi { rx }
    }
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

fn duong(kho: &Path, sha: &str) -> PathBuf {
    kho.join(sha.get(..2).unwrap_or_default())
        .join(sha.get(2..4).unwrap_or_default())
        .join(sha)
}

/// KhoTep.mo (đặt lại giờ sửa cũ quá một giờ) rồi mở.
fn mo(kho: &Path, sha: &str) -> io::Result<File> {
    super::kho::mo(kho, sha).map_err(|_| io::ErrorKind::NotFound.into())
}

fn duong_crc(kho: &Path, sha: &str) -> PathBuf {
    kho.join(".crc")
        .join(sha.get(..2).unwrap_or_default())
        .join(sha.get(2..4).unwrap_or_default())
        .join(sha)
}

/// KhoTep.crc32_da_luu: `int(<8 chữ hex>, 16)`; không có / dạng lạ → None.
fn crc_da_luu(kho: &Path, sha: &str) -> Option<u32> {
    let chu = std::fs::read_to_string(duong_crc(kho, sha)).ok()?;
    let chu = chu.trim();
    (!chu.is_empty() && chu.len() <= 8 && chu.bytes().all(|b| b.is_ascii_hexdigit()))
        .then(|| u32::from_str_radix(chu, 16).ok())
        .flatten()
}

/// KhoTep.crc32: đã lưu → số đó; không thì đọc tệp, tính, lưu đệm (ghi hỏng thì thôi).
fn crc_tep(kho: &Path, sha: &str) -> io::Result<u32> {
    if let Some(c) = crc_da_luu(kho, sha) {
        return Ok(c);
    }
    let mut f = mo(kho, sha)?;
    let mut crc = flate2::Crc::new();
    let mut dem = vec![0u8; KHUC];
    loop {
        let n = f.read(&mut dem)?;
        if n == 0 {
            break;
        }
        crc.update(dem.get(..n).unwrap_or_default());
    }
    let c = crc.sum();
    let d = duong_crc(kho, sha);
    let _ = (|| -> io::Result<()> {
        let thu_muc = d.parent().ok_or(io::ErrorKind::NotFound)?;
        std::fs::create_dir_all(thu_muc)?;
        let mut so = [0u8; 8];
        getrandom::fill(&mut so).map_err(|_| io::ErrorKind::Other)?;
        let tam = thu_muc.join(format!("tmp{}.tam", so.iter().map(|b| format!("{b:02x}")).collect::<String>()));
        let ghi = (|| {
            let mut t = File::create_new(&tam)?;
            t.write_all(format!("{c:08x}").as_bytes())?;
            drop(t);
            std::fs::rename(&tam, &d)
        })();
        if ghi.is_err() {
            let _ = std::fs::remove_file(&tam);
        }
        ghi
    })();
    Ok(c)
}

/// Phần đang phát của một lượt tải (chạy trên luồng chặn).
struct May<'a> {
    goi: &'a GoiZip,
    kho: &'a Path,
    /// sha256 → CRC đã biết trong lượt này (một tệp kho nhiều tên: cùng CRC).
    crc: HashMap<String, u32>,
    cd: Option<Vec<u8>>,
}

impl May<'_> {
    fn crc(&mut self, i: usize) -> io::Result<u32> {
        let m = self.goi.muc.get(i).ok_or(io::ErrorKind::InvalidData)?;
        if let Some(c) = self.crc.get(&m.sha) {
            return Ok(*c);
        }
        let c = match &m.dl {
            Some(b) => {
                let mut crc = flate2::Crc::new();
                crc.update(b);
                crc.sum()
            }
            None => crc_tep(self.kho, &m.sha)?,
        };
        self.crc.insert(m.sha.clone(), c);
        Ok(c)
    }

    fn dau(&mut self, i: usize) -> io::Result<Vec<u8>> {
        let crc = self.crc(i)?;
        let g = self.goi;
        let m = g.muc.get(i).ok_or(io::ErrorKind::InvalidData)?;
        let co = if m.z64 { TRAN_32 as u32 } else { m.co as u32 };
        let them = m.them_dau();
        let mut b = Vec::with_capacity(30 + m.ten.len() + them.len());
        b.extend_from_slice(b"PK\x03\x04");
        for x in [m.can(), m.co_hieu(), 0, g.gio, g.ngay] {
            b.extend_from_slice(&x.to_le_bytes());
        }
        for x in [crc, co, co] {
            b.extend_from_slice(&x.to_le_bytes());
        }
        b.extend_from_slice(&(m.ten.len() as u16).to_le_bytes());
        b.extend_from_slice(&(them.len() as u16).to_le_bytes());
        b.extend_from_slice(m.ten.as_bytes());
        b.extend_from_slice(&them);
        Ok(b)
    }

    fn danh_muc(&mut self) -> io::Result<Vec<u8>> {
        if let Some(cd) = &self.cd {
            return Ok(cd.clone());
        }
        let mut cd = Vec::new();
        for i in 0..self.goi.muc.len() {
            let crc = self.crc(i)?;
            let g = self.goi;
            let m = g.muc.get(i).ok_or(io::ErrorKind::InvalidData)?;
            let co = if m.z64 { TRAN_32 as u32 } else { m.co as u32 };
            let them = m.them_cd();
            cd.extend_from_slice(b"PK\x01\x02");
            for x in [m.can(), m.can(), m.co_hieu(), 0, g.gio, g.ngay] {
                cd.extend_from_slice(&x.to_le_bytes());
            }
            for x in [crc, co, co] {
                cd.extend_from_slice(&x.to_le_bytes());
            }
            for x in [m.ten.len() as u16, them.len() as u16, 0, 0, 0] {
                cd.extend_from_slice(&x.to_le_bytes());
            }
            cd.extend_from_slice(&0u32.to_le_bytes());
            cd.extend_from_slice(&(if m.vt64 { TRAN_32 as u32 } else { m.vt as u32 }).to_le_bytes());
            cd.extend_from_slice(m.ten.as_bytes());
            cd.extend_from_slice(&them);
        }
        self.cd = Some(cd.clone());
        Ok(cd)
    }

    fn gui(tx: &mpsc::Sender<io::Result<Bytes>>, b: Vec<u8>) -> io::Result<()> {
        tx.blocking_send(Ok(Bytes::from(b))).map_err(|_| io::ErrorKind::BrokenPipe.into())
    }

    fn chay(&mut self, dau: u64, cuoi: u64, tx: &mpsc::Sender<io::Result<Bytes>>) -> io::Result<()> {
        let g = self.goi;
        let mut vt = dau;
        let mut gom: Vec<u8> = Vec::new();
        let mut k = g.phan.partition_point(|p| p.0 <= dau).saturating_sub(1);
        while vt <= cuoi {
            let Some(&(bd, dai, kieu)) = g.phan.get(k) else { break };
            let (tu, den) = (vt - bd, dai.min(cuoi + 1 - bd));
            let cat = |b: &[u8]| {
                b.get(tu as usize..den as usize)
                    .map(<[u8]>::to_vec)
                    .ok_or(io::ErrorKind::InvalidData)
            };
            match kieu {
                Kieu::Than(i) => {
                    if !gom.is_empty() {
                        Self::gui(tx, std::mem::take(&mut gom))?;
                    }
                    let m = g.muc.get(i).ok_or(io::ErrorKind::InvalidData)?;
                    if let Some(b) = &m.dl {
                        gom.extend(cat(b)?);
                        vt = bd + den;
                        k += 1;
                        continue;
                    }
                    let mut f = mo(self.kho, &m.sha)?;
                    f.seek(SeekFrom::Start(tu))?;
                    let mut con = den - tu;
                    while con > 0 {
                        let mut b = vec![0u8; usize::try_from(con).map_or(KHUC, |c| c.min(KHUC))];
                        let n = f.read(&mut b)?;
                        if n == 0 {
                            return Err(io::ErrorKind::UnexpectedEof.into());
                        }
                        b.truncate(n);
                        con -= n as u64;
                        Self::gui(tx, b)?;
                    }
                }
                Kieu::Dau(i) => gom.extend(cat(&self.dau(i)?)?),
                Kieu::Cd => gom.extend(cat(&self.danh_muc()?)?),
                Kieu::Het => gom.extend(cat(&g.het)?),
            }
            if gom.len() >= KHUC {
                Self::gui(tx, std::mem::take(&mut gom))?;
            }
            vt = bd + den;
            k += 1;
        }
        if !gom.is_empty() {
            Self::gui(tx, gom)?;
        }
        Ok(())
    }
}

/// Thân trả lời: khúc từ luồng phát. Kênh đóng khi luồng phát xong; người tải ngắt → hyper bỏ thân → kênh đóng → luồng phát dừng.
pub struct ThanGoi {
    rx: mpsc::Receiver<io::Result<Bytes>>,
}

impl http_body::Body for ThanGoi {
    type Data = Bytes;
    type Error = io::Error;

    fn poll_frame(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Result<Frame<Bytes>, io::Error>>> {
        self.rx.poll_recv(cx).map(|x| x.map(|r| r.map(Frame::data)))
    }
}

/// goi_zip.chon_khoang: → Ok(Some((đầu, cuối))) phải phát; Ok(None) = 416. Header chữ không phải ASCII, lặp → nhường.
pub fn chon_khoang(h: &hyper::HeaderMap, goi: &GoiZip) -> Kq<Option<(u64, u64)>> {
    let mot = |ten: &str| -> Kq<Option<&str>> {
        let mut ds = h.get_all(ten).iter();
        let v = ds.next();
        if ds.next().is_some() {
            return Err(Loi::Nhuong("header lặp"));
        }
        v.map(|v| v.to_str().map_err(|_| Loi::Nhuong("header không phải ASCII")))
            .transpose()
    };
    let ca = Ok(Some((0, goi.co.saturating_sub(1))));
    let Some(rg) = mot("range")?.filter(|r| !r.is_empty()) else {
        return ca;
    };
    if let Some(ir) = mot("if-range")?
        && ir.trim_matches(|c: char| c.is_ascii_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)) != goi.etag
    {
        return ca;
    }
    // \s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s* (re.I, fullmatch) — chỉ ASCII ở đây
    let trang = |c: char| c.is_ascii_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c) || c == '\u{0b}';
    let s = rg.trim_matches(trang);
    let Some(s) = s.get(..5).filter(|t| t.eq_ignore_ascii_case("bytes")).and(s.get(5..)) else {
        return ca;
    };
    let Some(s) = s.trim_start_matches(trang).strip_prefix('=') else {
        return ca;
    };
    let Some((a, b)) = s.split_once('-') else { return ca };
    let (a, b) = (a.trim_matches(trang), b.trim_matches(trang));
    if !a.bytes().all(|c| c.is_ascii_digit()) || !b.bytes().all(|c| c.is_ascii_digit()) || (a.is_empty() && b.is_empty()) {
        return ca;
    }
    let so = |t: &str| t.parse::<u64>().map_err(|_| Loi::Nhuong("số của Range quá lớn"));
    if a.is_empty() {
        let n = so(b)?;
        return Ok((n > 0).then(|| (goi.co.saturating_sub(n), goi.co.saturating_sub(1))));
    }
    let a = so(a)?;
    let b = if b.is_empty() { None } else { Some(so(b)?) };
    if b.is_some_and(|b| b < a) {
        return ca;
    }
    Ok((a < goi.co).then(|| (a, b.map_or(goi.co - 1, |b| b.min(goi.co - 1)))))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn gio_dos_nhu_python() {
        assert_eq!(gio_dos(None).unwrap(), (33, 0));
        assert_eq!(gio_dos(Some("1979-12-31T23:59:59")).unwrap(), (33, 0));
        // datetime(2026, 11, 25, 10, 20, 31): ((46 << 9) | (11 << 5) | 25, (10 << 11) | (20 << 5) | 15)
        assert_eq!(
            gio_dos(Some("2026-11-25T10:20:31.123456")).unwrap(),
            ((46 << 9) | (11 << 5) | 25, (10 << 11) | (20 << 5) | 15)
        );
        assert!(gio_dos(Some("2026-11-25 10:20:31")).is_err());
    }

    #[test]
    fn khoang_nhu_python() {
        let goi = GoiZip::moi(vec![("a/b.pdf".into(), Nguon::Kho("ab".repeat(32), 10))], None).unwrap();
        let h = |r: &str, ir: Option<&str>| {
            let mut h = hyper::HeaderMap::new();
            h.insert("range", r.parse().unwrap());
            if let Some(ir) = ir {
                h.insert("if-range", ir.parse().unwrap());
            }
            chon_khoang(&h, &goi).unwrap()
        };
        let c = goi.co;
        assert_eq!(h("bytes=5-", None), Some((5, c - 1)));
        assert_eq!(h(" BYTES = 2 - 3 ", None), Some((2, 3)));
        assert_eq!(h("bytes=-4", None), Some((c - 4, c - 1)));
        assert_eq!(h("bytes=-0", None), None);
        assert_eq!(h(&format!("bytes={c}-"), None), None);
        assert_eq!(h("bytes=3-1", None), Some((0, c - 1)));
        assert_eq!(h("bytes=5-5", None), Some((5, 5)));
        assert_eq!(h(&format!("bytes={}-", c - 1), None), Some((c - 1, c - 1)));
        assert_eq!(h("bytes=0-1,4-5", None), Some((0, c - 1)));
        assert_eq!(h("bytes=1-2", Some("\"khac\"")), Some((0, c - 1)));
        assert_eq!(h("bytes=1-2", Some(&format!(" {} ", goi.etag))), Some((1, 2)));
        assert_eq!(h("bytes=1-999999", None), Some((1, c - 1)));
    }

    // Kiểm chéo #743: số mẫu sinh bằng chính trung_tam/goi_zip.py (GoiZip + KhoTep) — cỡ, ETag, sha256 của các byte phát ra.
    fn kho_tam(ten: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("banin_goi_zip_{ten}_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn phat_het(goi: &GoiZip, kho: &Path, dau: u64, cuoi: u64) -> Vec<u8> {
        let (tx, mut rx) = mpsc::channel::<io::Result<Bytes>>(4);
        std::thread::scope(|s| {
            let may = s.spawn(move || {
                let mut may = May {
                    goi,
                    kho,
                    crc: HashMap::new(),
                    cd: None,
                };
                may.chay(dau, cuoi, &tx)
            });
            let mut ra = Vec::new();
            while let Some(k) = rx.blocking_recv() {
                ra.extend_from_slice(&k.unwrap());
            }
            may.join().unwrap().unwrap();
            ra
        })
    }

    #[test]
    fn byte_nhu_goi_zip_python() {
        let kho = kho_tam("byte");
        let ten_la = "q\"\\\n\u{1f}\u{2028}\u{7f}.bin";
        let pdf: Vec<u8> = (0..4).flat_map(|_| 0..=255u8).collect();
        let b = |ten: &str, nd: &[u8]| (ten.to_string(), Nguon::Byte(nd.to_vec()));
        type Ca<'a> = (&'a str, Vec<(String, Nguon)>, Option<&'a str>);
        let ca: Vec<Ca> = vec![
            ("rong", vec![], None),
            (
                "byte",
                vec![
                    b("a.txt", b"abc"),
                    b("thư mục/Đặng Ơ.pdf", b""),
                    b(ten_la, &pdf),
                    b("a.txt", b"xyz"),
                ],
                Some("2026-11-25T10:20:31.123456"),
            ),
            ("nam_cu", vec![b("x", b"x")], Some("1979-12-31T23:59:59")),
            (
                "m65534",
                (0..65534).map(|i| b(&format!("m/{i}"), b"")).collect(),
                Some("2026-01-02T03:04:06"),
            ),
            (
                "m65535",
                (0..65535).map(|i| b(&format!("m/{i}"), b"")).collect(),
                Some("2026-01-02T03:04:06"),
            ),
        ];
        let mong = [
            (
                "rong",
                22,
                "\"81f2dfc7c0cd5509ab635e41aac567115657e6df\"",
                "8739c76e681f900923b900c9df0ef75cf421d39cabb54650c4b9ad19b6a76d85",
            ),
            (
                "byte",
                1452,
                "\"43b30699dfb3561ddad4db9840590b353229d554\"",
                "854453b8f67adfa979e70ef6fa7b213d788fa04f33db1301e1e30b8b6175da5c",
            ),
            (
                "nam_cu",
                101,
                "\"a0897908387cc5509e20da06513d013f49361bb1\"",
                "8946aa96681648470a05c79a971855ec1999487a5fd936bf5acaa9a5ba6d0fdf",
            ),
            (
                "m65534",
                5875862,
                "\"705e4b288237159efde104f757d0c5e0e4b79ffc\"",
                "e733d8c855d126d2a247e173e1d5ef6f07f78e276154b09239374f8c00fb66cb",
            ),
            (
                "m65535",
                5876028,
                "\"9fa60b01beff06b351283f7a9a5e4530305d135c\"",
                "eb4b681f1b201247c5019d434b6bfe2d25d887a3098a18168dd35e30d837cba4",
            ),
        ];
        for ((ten, ds, luc), (ten_m, co, etag, bam)) in ca.into_iter().zip(mong) {
            assert_eq!(ten, ten_m);
            let goi = GoiZip::moi(ds, luc.map(str::to_string)).unwrap();
            assert_eq!((goi.co, goi.etag.as_str()), (co, etag), "{ten}");
            let tat_ca = phat_het(&goi, &kho, 0, goi.co - 1);
            assert_eq!(hex(&Sha256::digest(&tat_ca)), bam, "{ten}");
            // khoảng bất kỳ = đoạn của cả gói (cắt ngang đầu mục, thân, danh mục, phần kết)
            for (a, z) in [
                (0, 0),
                (1, 30),
                (29, 33),
                (co / 3, co / 2),
                (co.saturating_sub(23), co - 1),
                (co - 1, co - 1),
            ] {
                if z >= co {
                    continue;
                }
                assert_eq!(phat_het(&goi, &kho, a, z), tat_ca[a as usize..=z as usize], "{ten} {a}-{z}");
            }
        }
        let _ = std::fs::remove_dir_all(&kho);
    }

    #[test]
    fn zip64_dau_muc_danh_muc_nhu_python() {
        // tệp ≥ 4 GB / vị trí ≥ 4 GB / cỡ đúng 0xFFFFFFFF: CRC lưu sẵn ở .crc nên không cần tệp thật — so mọi phần trừ thân tệp
        let kho = kho_tam("zip64");
        let (s1, s2, s3) = ("a1".repeat(32), "b2".repeat(32), "c3".repeat(32));
        for (s, c) in [(&s1, 0x1234_abcdu32), (&s2, 0), (&s3, 0xffff_ffff)] {
            let d = duong_crc(&kho, s);
            std::fs::create_dir_all(d.parent().unwrap()).unwrap();
            std::fs::write(d, format!("{c:08x}")).unwrap();
        }
        let ds = vec![
            ("lớn.bin".to_string(), Nguon::Kho(s1.clone(), 5_000_000_000)),
            ("sau.bin".to_string(), Nguon::Kho(s2, 10)),
            ("nhỏ".to_string(), Nguon::Kho(s3, 0xFFFF_FFFF)),
            ("cuối".to_string(), Nguon::Kho(s1, 3)),
        ];
        let goi = GoiZip::moi(ds, Some("2026-11-25T10:20:31".into())).unwrap();
        assert_eq!(
            (goi.co, goi.etag.as_str()),
            (9294967876, "\"35b17ec19f5e132c3fb062751e5bfe9b73b85138\"")
        );
        let mong = [
            (0, 59, "8633ab1816ac1993ecc179699bd425c4a7cc9b7fdc280bcbf45727faa1f32189"),
            (5000000059, 37, "7e166dfd61f9417f1b07cc03fd3f9ddd179d78ff876949174c6938e41ad48147"),
            (5000000106, 55, "8cf19633318f2a4d27e209402ba2b49826dbbd275a97f4bdbb14edd1ce7ddf37"),
            (9294967456, 36, "109f167835979c957117152817de26053efd6ec653faa9a2c5d2bb8ff1e2db44"),
            (9294967495, 283, "c83f3c1aa221d437b9fd93846f26bbf4ccae30c3d24acd1176e201a837d3a2b5"),
            (9294967778, 98, "2790bd07b6af0e67eab0af3d57e7f7cf65fc2ded4b8da3d8713ffc5b20babf46"),
        ];
        let phan: Vec<(u64, u64)> = goi
            .phan
            .iter()
            .filter(|p| !matches!(p.2, Kieu::Than(_)))
            .map(|p| (p.0, p.1))
            .collect();
        assert_eq!(phan, mong.iter().map(|m| (m.0, m.1)).collect::<Vec<_>>());
        for (bd, dai, bam) in mong {
            assert_eq!(hex(&Sha256::digest(phat_het(&goi, &kho, bd, bd + dai - 1))), bam, "{bd}");
        }
        let _ = std::fs::remove_dir_all(&kho);
    }

    #[test]
    fn tep_that_crc_luu_nhu_kho_tep() {
        let kho = kho_tam("that");
        let nd = b"noi dung tep that ".repeat(1000);
        let sha = hex(&Sha256::digest(&nd));
        let p = duong(&kho, &sha);
        std::fs::create_dir_all(p.parent().unwrap()).unwrap();
        std::fs::write(&p, &nd).unwrap();
        let goi = GoiZip::moi(
            vec![
                ("t/a.pdf".into(), Nguon::Kho(sha.clone(), nd.len() as u64)),
                ("b".into(), Nguon::Byte(b"B".to_vec())),
            ],
            None,
        )
        .unwrap();
        assert!(goi.du_tep(&kho));
        assert_eq!((goi.co, goi.etag.as_str()), (18191, "\"fc9d95a1f56fc4ec0ae869704d61da463443065b\""));
        // phát từ giữa thân trước (CRC chưa lưu: đầu mục chưa phát), rồi cả gói
        let giua = phat_het(&goi, &kho, 5000, 5100);
        let ca = phat_het(&goi, &kho, 0, goi.co - 1);
        assert_eq!(
            hex(&Sha256::digest(&ca)),
            "399cf9fb13ba4c59ecb75a7fa7061569a1c30e7671ba1b2d7b2ec57e70635c4a"
        );
        assert_eq!(giua, ca[5000..=5100]);
        assert_eq!(std::fs::read_to_string(duong_crc(&kho, &sha)).unwrap(), "84370691");
        // tệp ngắn hơn số byte đã tính → không đủ tệp (nhường Python)
        std::fs::write(&p, &nd[1..]).unwrap();
        assert!(!goi.du_tep(&kho));
        let _ = std::fs::remove_dir_all(&kho);
    }

    #[test]
    fn muc_la_thi_nhuong() {
        let kho = |sha: String| GoiZip::moi(vec![("a".into(), Nguon::Kho(sha, 1))], None);
        for sha in [
            "../../../../etc/passwd".to_string(),
            "/".repeat(64),
            "AB".repeat(32),
            "ab".repeat(31),
            format!("{}g", "a".repeat(63)),
        ] {
            assert!(kho(sha.clone()).is_err(), "{sha}");
        }
        assert!(kho("0f".repeat(32)).is_ok());
        assert!(GoiZip::moi(vec![("x".repeat(0x1_0000), Nguon::Byte(Vec::new()))], None).is_err());
        assert!(GoiZip::moi(vec![("x".repeat(0xFFFF), Nguon::Byte(Vec::new()))], None).is_ok());
    }
}
