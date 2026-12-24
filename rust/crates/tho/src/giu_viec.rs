//! `tho.GiuViec`: luồng nền gia hạn việc đang làm mỗi [`NGHI_GIA_HAN`] giây kèm tiến độ mới nhất; nhật ký của script đang chạy gửi dần
//! theo lô (≤ [`TRAN_LO_NHAT_KY`] dòng, cứ [`NHIP_NHAT_KY`] giây khi có dòng mới, POST …/nhat-ky — kiêm gia hạn). Máy chủ bản cũ (404 /
//! 405) → thôi gửi nhật ký. Máy chủ báo mất việc → đặt cờ, gọi các hàm `khi_mat` (dừng script). Lỗi mạng chỉ ghi nhật ký.

use std::collections::VecDeque;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc;
use std::sync::{Arc, Condvar, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use crate::may_chu::{Kq, Loi, MayChu, Viec};
use crate::nhat_ky;
use crate::py;

/// giây giữa hai lần gia hạn (hạn thuê 5 phút: lỡ 4 lần mới mất việc)
pub const NGHI_GIA_HAN: f64 = 60.0;
/// giây giữa hai lô nhật ký gửi trong lúc chạy (chỉ khi có dòng mới)
pub const NHIP_NHAT_KY: f64 = 5.0;
/// dòng một lô (= may_tho.TRAN_DONG_MOT_LO); in nhanh hơn thì bỏ dòng cũ nhất, máy chủ ghi "…"
pub const TRAN_LO_NHAT_KY: usize = 500;
/// ký tự một dòng gửi đi
pub const TRAN_KY_TU_DONG: usize = 2000;

type HamMat = Box<dyn Fn() + Send + Sync>;

#[derive(Default)]
struct TrangThai {
    tien_do: i64,
    thong_bao: String,
    /// (số dòng, chữ) chưa gửi
    cho: VecDeque<(u64, String)>,
    so_dong: u64,
    gui_nhat_ky: bool,
}

struct Chung {
    mc: Arc<MayChu>,
    v: Viec,
    st: Mutex<TrangThai>,
    mat: AtomicBool,
    dung: Mutex<bool>,
    cv: Condvar,
    khi_mat: Mutex<Vec<HamMat>>,
    /// một lượt gửi gia hạn một lúc (như `_khoa_gui` bản Python, Kiểm tổng #744)
    khoa_gui: Mutex<()>,
}

pub struct GiuViec {
    c: Arc<Chung>,
    xong: Option<mpsc::Receiver<()>>,
}

impl Chung {
    fn gia_han_ngay(&self) -> Kq<()> {
        let _khoa = self.khoa_gui.lock().map_err(|_| Loi::Khac("khóa gửi gia hạn hỏng".into()))?;
        let (lo, tien_do, thong_bao) = {
            let st = self.st.lock().map_err(|_| Loi::Khac("khóa nhật ký hỏng".into()))?;
            let lo: Vec<(u64, String)> = if st.gui_nhat_ky {
                st.cho.iter().cloned().collect()
            } else {
                Vec::new()
            };
            (lo, st.tien_do, st.thong_bao.clone())
        };
        let r = (|| -> Kq<()> {
            let (Some(dau), Some(cuoi)) = (lo.first().map(|x| x.0), lo.last().map(|x| x.0)) else {
                self.mc.gia_han(&self.v, tien_do, &thong_bao)?;
                return Ok(());
            };
            let dong = lo.into_iter().map(|x| x.1).collect();
            match self.mc.nhat_ky(&self.v, dau, dong, tien_do, &thong_bao) {
                Ok(_) => {
                    // bỏ các dòng vừa gửi (dòng mới đến trong lúc gửi còn lại)
                    if let Ok(mut st) = self.st.lock() {
                        while st.cho.front().is_some_and(|x| x.0 <= cuoi) {
                            st.cho.pop_front();
                        }
                    }
                    Ok(())
                }
                Err(Loi::MayChu { ma: Some(404 | 405), .. }) => {
                    nhat_ky::info(&format!("việc {}: máy chủ chưa nhận nhật ký trực tiếp — chỉ gia hạn", self.v.id));
                    if let Ok(mut st) = self.st.lock() {
                        st.gui_nhat_ky = false;
                        st.cho.clear();
                    }
                    self.mc.gia_han(&self.v, tien_do, &thong_bao)?;
                    Ok(())
                }
                Err(e) => Err(e),
            }
        })();
        match r {
            Err(Loi::Mat(c)) => {
                self.danh_mat();
                Err(Loi::Mat(c))
            }
            Err(e) => {
                nhat_ky::canh_bao(&format!("việc {}: gia hạn không được ({e}) — thử lại sau", self.v.id));
                Ok(())
            }
            Ok(()) => Ok(()),
        }
    }

    fn danh_mat(&self) {
        if !self.mat.swap(true, Ordering::SeqCst)
            && let Ok(ds) = self.khi_mat.lock()
        {
            for f in ds.iter() {
                f();
            }
        }
    }

    fn co_nhat_ky_cho(&self) -> bool {
        self.st.lock().is_ok_and(|st| st.gui_nhat_ky && !st.cho.is_empty())
    }

    fn chay(&self, nghi: Duration, nhip: Duration) {
        let mut lan_cuoi = Instant::now();
        loop {
            let Ok(g) = self.dung.lock() else { return };
            let Ok((g, _)) = self.cv.wait_timeout_while(g, nhip, |d| !*d) else {
                return;
            };
            if *g {
                return;
            }
            drop(g);
            if !self.co_nhat_ky_cho() && lan_cuoi.elapsed() < nghi {
                continue;
            }
            lan_cuoi = Instant::now();
            if let Err(Loi::Mat(_)) = self.gia_han_ngay() {
                return;
            }
        }
    }
}

impl GiuViec {
    /// Bắt đầu giữ việc `v`: luồng gia hạn chạy tới khi [`GiuViec::dung`] (hay bị drop).
    pub fn bat(mc: Arc<MayChu>, v: Viec, nghi_giay: f64) -> GiuViec {
        GiuViec::bat_voi(mc, v, nghi_giay, NHIP_NHAT_KY)
    }

    /// `GiuViec(mc, v, nghi, nhip_nhat_ky)`: nhịp = max(0.01, min(nghi, nhip_nhat_ky)).
    fn bat_voi(mc: Arc<MayChu>, v: Viec, nghi_giay: f64, nhip_nhat_ky: f64) -> GiuViec {
        let nghi = Duration::try_from_secs_f64(nghi_giay).unwrap_or(Duration::ZERO);
        let nhip = if nghi_giay.is_nan() {
            nhip_nhat_ky
        } else {
            nghi_giay.min(nhip_nhat_ky).max(0.01)
        };
        let nhip = Duration::try_from_secs_f64(nhip).unwrap_or(Duration::from_secs(5));
        let c = Arc::new(Chung {
            mc,
            v,
            st: Mutex::new(TrangThai {
                gui_nhat_ky: true,
                ..TrangThai::default()
            }),
            mat: AtomicBool::new(false),
            dung: Mutex::new(false),
            cv: Condvar::new(),
            khi_mat: Mutex::new(Vec::new()),
            khoa_gui: Mutex::new(()),
        });
        let (gui, xong) = mpsc::channel();
        let c2 = Arc::clone(&c);
        let ten = format!("gia_han_{}", c.v.id);
        let ok = thread::Builder::new()
            .name(ten)
            .spawn(move || {
                c2.chay(nghi, nhip);
                let _ = gui.send(());
            })
            .is_ok();
        GiuViec {
            c,
            xong: ok.then_some(xong),
        }
    }

    pub fn viec(&self) -> &Viec {
        &self.c.v
    }

    pub fn mc(&self) -> &Arc<MayChu> {
        &self.c.mc
    }

    /// `bao(tien_do, thong_bao)`: tiến độ kẹp 0…99 (cắt phần lẻ), thông báo ≤ 500 ký tự.
    pub fn bao(&self, tien_do: f64, thong_bao: &str) {
        if let Ok(mut st) = self.c.st.lock() {
            let td = (tien_do.trunc() as i64).clamp(0, 99);
            if td >= st.tien_do {
                // tiến độ một việc không đi lùi (như bản Python)
                st.tien_do = td;
                st.thong_bao = py::dau(thong_bao, 500).to_string();
            }
        }
    }

    /// Một dòng nhật ký của script đang chạy.
    pub fn ghi(&self, dong: &str) {
        let Ok(mut st) = self.c.st.lock() else { return };
        if !st.gui_nhat_ky {
            return;
        }
        st.so_dong += 1;
        let so = st.so_dong;
        st.cho
            .push_back((so, py::dau(dong.trim_end_matches(['\r', '\n']), TRAN_KY_TU_DONG).to_string()));
        while st.cho.len() > TRAN_LO_NHAT_KY {
            st.cho.pop_front();
        }
    }

    /// Gia hạn ngay (đầu việc, các mốc lớn) — kèm lô nhật ký chưa gửi. Mất việc → [`Loi::Mat`].
    pub fn gia_han_ngay(&self) -> Kq<()> {
        self.c.gia_han_ngay()
    }

    pub fn da_mat(&self) -> bool {
        self.c.mat.load(Ordering::SeqCst)
    }

    pub fn khi_mat(&self, f: impl Fn() + Send + Sync + 'static) {
        if let Ok(mut ds) = self.c.khi_mat.lock() {
            ds.push(Box::new(f));
        }
    }

    /// Dừng luồng gia hạn, chờ tối đa 30 giây (đang gửi dở thì để nó tự xong).
    pub fn dung(&mut self) {
        if let Ok(mut d) = self.c.dung.lock() {
            *d = true;
        }
        self.c.cv.notify_all();
        if let Some(x) = self.xong.take() {
            let _ = x.recv_timeout(Duration::from_secs(30));
        }
    }
}

impl Drop for GiuViec {
    fn drop(&mut self) {
        self.dung();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::may_chu::gia;
    use cau_hinh::json::J;

    #[test]
    fn may_chu_cu_404_thoi_gui_nhat_ky_chi_gia_han() {
        let (url, da) = gia::bat(vec![(404, r#"{"ma": "khong_thay"}"#), (200, "{}"), (200, "{}")]);
        let Ok(mc) = MayChu::moi(&url, "k").map(MayChu::khong_nghi) else {
            return;
        };
        let v = Viec {
            j: J::Rong,
            id: "3".into(),
            lan_nhan: J::Nguyen(2),
            loai: "ocr".into(),
        };
        let mut g = GiuViec::bat(Arc::new(mc), v, 3600.0);
        g.bao(150.7, "OCR hồ sơ 1/2");
        g.ghi("dòng 1\r\n");
        assert!(g.gia_han_ngay().is_ok());
        g.ghi("dòng 2\n");
        assert!(g.gia_han_ngay().is_ok());
        g.dung();
        let ds = da.lock().map(|x| x.clone()).unwrap_or_default();
        let dong: Vec<&str> = ds.iter().map(|x| x.0.as_str()).collect();
        assert_eq!(
            dong,
            [
                "POST /api/v1/tho/viec/3/nhat-ky HTTP/1.1",
                "POST /api/v1/viec/3/gia-han HTTP/1.1",
                "POST /api/v1/viec/3/gia-han HTTP/1.1"
            ]
        );
        assert_eq!(
            ds.first().map(|x| x.1.as_str()),
            Some(r#"{"lan_nhan": 2, "giay_thue": 300, "dau": 1, "dong": ["dòng 1"], "tien_do": 99, "thong_bao": "OCR hồ sơ 1/2"}"#)
        );
    }

    fn viec(id: &str) -> Viec {
        Viec {
            j: J::Rong,
            id: id.into(),
            lan_nhan: J::Nguyen(1),
            loai: "doc_ban_do".into(),
        }
    }

    fn duong(da: &gia::Da) -> Vec<String> {
        da.lock().map(|x| x.iter().map(|y| y.0.clone()).collect()).unwrap_or_default()
    }

    /// Luồng nền: có dòng chưa gửi thì gửi lô ngay ở nhịp kế (không chờ hết `nghi`); không có dòng thì im tới hết `nghi`.
    #[test]
    fn luong_nen_gui_lo_nhat_ky_theo_nhip_khong_cho_het_nghi() {
        let (url, da) = gia::bat(vec![(200, "{}"); 10]);
        let Ok(mc) = MayChu::moi(&url, "k").map(MayChu::khong_nghi) else {
            return;
        };
        let mut g = GiuViec::bat_voi(Arc::new(mc), viec("5"), 3600.0, 0.05);
        std::thread::sleep(Duration::from_millis(400));
        assert!(duong(&da).is_empty(), "không có dòng, chưa hết nghỉ: không gửi gì");
        g.ghi("một\n");
        std::thread::sleep(Duration::from_millis(600));
        g.ghi("hai\n");
        std::thread::sleep(Duration::from_millis(600));
        g.dung();
        let ds = da.lock().map(|x| x.clone()).unwrap_or_default();
        assert_eq!(duong(&da), ["POST /api/v1/tho/viec/5/nhat-ky HTTP/1.1"; 2]);
        assert!(ds.first().is_some_and(|x| x.1.contains(r#""dau": 1, "dong": ["một"]"#)), "{ds:?}");
        assert!(ds.get(1).is_some_and(|x| x.1.contains(r#""dau": 2, "dong": ["hai"]"#)), "{ds:?}");
    }

    /// Không có nhật ký: gia hạn thường mỗi `nghi` giây (bản thật 60 giây, thuê 300 giây), kèm tiến độ mới nhất.
    #[test]
    fn luong_nen_gia_han_moi_nghi_giay() {
        let (url, da) = gia::bat(vec![(200, "{}"); 30]);
        let Ok(mc) = MayChu::moi(&url, "k").map(MayChu::khong_nghi) else {
            return;
        };
        let mut g = GiuViec::bat_voi(Arc::new(mc), viec("6"), 0.3, 0.05);
        g.bao(42.9, "Đang chạy");
        std::thread::sleep(Duration::from_millis(1100));
        g.dung();
        let ds = da.lock().map(|x| x.clone()).unwrap_or_default();
        assert!((2..=5).contains(&ds.len()), "{ds:?}");
        assert!(ds.iter().all(|x| x.0 == "POST /api/v1/viec/6/gia-han HTTP/1.1"
            && x.1 == r#"{"lan_nhan": 1, "giay_thue": 300, "tien_do": 42, "thong_bao": "Đang chạy"}"#));
        assert_eq!(
            (NGHI_GIA_HAN, NHIP_NHAT_KY, TRAN_LO_NHAT_KY, TRAN_KY_TU_DONG),
            (60.0, 5.0, 500, 2000)
        );
    }

    /// In nhanh hơn một lô: giữ TRAN_LO_NHAT_KY dòng cuối (đánh số liền), mỗi dòng ≤ TRAN_KY_TU_DONG ký tự.
    #[test]
    fn lo_nhat_ky_giu_dong_cuoi_cat_dong_dai() {
        let (url, da) = gia::bat(vec![(200, "{}")]);
        let Ok(mc) = MayChu::moi(&url, "k").map(MayChu::khong_nghi) else {
            return;
        };
        let mut g = GiuViec::bat_voi(Arc::new(mc), viec("8"), 3600.0, 3600.0);
        for i in 0..TRAN_LO_NHAT_KY + 7 {
            g.ghi(&format!("{i}\r\n"));
        }
        g.ghi(&"ă".repeat(TRAN_KY_TU_DONG + 5));
        assert!(g.gia_han_ngay().is_ok());
        g.dung();
        let ds = da.lock().map(|x| x.clone()).unwrap_or_default();
        let than = ds.first().and_then(|x| json_doc(&x.1)).unwrap_or_default();
        let dong = than.lay("dong").and_then(J::ds).unwrap_or_default();
        assert_eq!(than.lay("dau"), Some(&J::Nguyen(9)));
        assert_eq!(dong.len(), TRAN_LO_NHAT_KY);
        assert_eq!(dong.first().map(J::str).as_deref(), Some("8"));
        assert_eq!(dong.last().map(|d| d.str().chars().count()), Some(TRAN_KY_TU_DONG));
    }

    fn json_doc(s: &str) -> Option<J> {
        cau_hinh::json::doc(s).ok()
    }

    #[test]
    fn mat_viec_goi_khi_mat_mot_lan() {
        let (url, _) = gia::bat(vec![(409, r#"{"ma": "mat_viec", "loi": "hủy"}"#)]);
        let Ok(mc) = MayChu::moi(&url, "k").map(MayChu::khong_nghi) else {
            return;
        };
        let v = Viec {
            j: J::Rong,
            id: "4".into(),
            lan_nhan: J::Nguyen(1),
            loai: "ocr".into(),
        };
        let g = GiuViec::bat(Arc::new(mc), v, 3600.0);
        let dem = Arc::new(std::sync::atomic::AtomicUsize::new(0));
        let d2 = Arc::clone(&dem);
        g.khi_mat(move || {
            d2.fetch_add(1, Ordering::SeqCst);
        });
        assert!(matches!(g.gia_han_ngay(), Err(Loi::Mat(c)) if c == "hủy"));
        assert!(g.da_mat() && dem.load(Ordering::SeqCst) == 1);
    }
}
