//! `doc_dgn.PhienMicroStation` + `xuat_dxf`: một MicroStation ngầm cho cả lượt, mở từng file chỉ đọc, xuất DXF ra %TEMP%.

use std::collections::BTreeSet;
use std::path::{Path, PathBuf};
use std::sync::mpsc::{RecvTimeoutError, channel};
use std::time::{Duration, Instant};

use crate::com::{DoiTuong, LoiCom, PhongCom, chu, dung_sai};
use crate::pid::{self, EXE};
use crate::tien_trinh::{TienTrinh, pid_theo_ten, tat, ten_ngan};
use crate::{GIAY_DXF, HAN_KHOI_DONG, LoiMs, don_dxf_sot, dxf_xong, xoa_dxf_tam};

/// ProgID của MicroStation; biến `BANIN_MICROSTATION_PROGID` thay được (test: ProgID không có → lỗi khởi động, không mở MicroStation thật).
const PROG_ID: &str = "MicroStationDGN.Application";
const BIEN_PROG_ID: &str = "BANIN_MICROSTATION_PROGID";
/// Quit xong đợi ustation tự thoát tối đa từng này rồi mới tắt hẳn (Job).
const CHO_THOAT: Duration = Duration::from_secs(20);

/// `doc_dgn.duong_dan_ansi`: V8i không nhận đường dẫn tương đối hay có ký tự ngoài ANSI → tuyệt đối + tên ngắn 8.3.
fn duong_dan_ansi(p: &Path) -> String {
    let s = std::path::absolute(p)
        .unwrap_or_else(|_| p.to_path_buf())
        .to_string_lossy()
        .into_owned();
    if s.is_ascii() {
        return s;
    }
    ten_ngan(&s).unwrap_or(s)
}

pub struct Phien {
    app: Option<DoiTuong>,
    file: Option<DoiTuong>,
    tt: Option<TienTrinh>,
    pid_dir: Option<PathBuf>,
    hong: bool,
    _phong: PhongCom, // bỏ sau cùng
}

impl Phien {
    /// `PhienMicroStation.__enter__`: dọn MicroStation mồ côi của lượt trước trong `pid_dir`, khởi động MicroStation ngầm riêng, ghi
    /// file PID, ẩn cửa sổ. Máy đang có ustation.exe (người dùng, lượt đọc khác) → [`LoiMs::DangMo`], không đụng vào nó.
    pub fn mo(pid_dir: Option<&Path>, log: &mut dyn FnMut(&str)) -> Result<Phien, LoiMs> {
        if let Some(d) = pid_dir
            && pid::tat_mo_coi(d) > 0
        {
            log("  đã tắt MicroStation ngầm còn sót của lần đọc trước (giao diện bị đóng giữa lúc đọc)");
        }
        let truoc = pid_theo_ten(EXE);
        log("  khởi động MicroStation (ngầm)…");
        if !truoc.is_empty() {
            return Err(LoiMs::DangMo);
        }
        let phong = PhongCom::mo().map_err(|e| LoiMs::KhoiDong(e.to_string()))?;
        let prog_id = std::env::var(BIEN_PROG_ID)
            .ok()
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| PROG_ID.to_string());
        let app = canh_khoi_dong(&truoc, || DoiTuong::tao(&prog_id, "Application")).map_err(|e| LoiMs::KhoiDong(e.to_string()))?;
        // Người dùng mở MicroStation đúng lúc ở giữa / không sinh tiến trình mới: không biết ustation nào của mình → như đang mở
        let moi: BTreeSet<u32> = pid_theo_ten(EXE).difference(&truoc).copied().collect();
        let Some(&pid) = moi.last() else {
            return Err(LoiMs::DangMo);
        };
        let tt = match TienTrinh::giu(pid) {
            Ok(tt) => tt,
            Err(e) => {
                let _ = app.goi("Quit", vec![]);
                let _ = tat(pid);
                return Err(LoiMs::KhoiDong(e.message()));
            }
        };
        let p = Phien {
            app: Some(app),
            file: None,
            tt: Some(tt),
            pid_dir: pid_dir.map(Path::to_path_buf),
            hong: false,
            _phong: phong,
        };
        if let Some(d) = pid_dir {
            let _ = pid::ghi(d, pid);
        }
        if let Some(a) = &p.app {
            let _ = a.dat("Visible", dung_sai(false));
        }
        Ok(p)
    }

    /// MicroStation của phiên đã chết / bị tắt (hết giờ, sập): không dùng tiếp, mở phiên mới.
    pub fn hong(&self) -> bool {
        self.hong
    }

    /// PID ustation.exe của phiên (`PhienMicroStation.pid`); phiên đã đóng → 0.
    pub fn pid(&self) -> u32 {
        self.tt.as_ref().map_or(0, |t| t.pid)
    }

    fn dong_file(&mut self) {
        if let Some(f) = self.file.take() {
            let _ = f.goi("Close", vec![]);
        }
    }

    /// `doc_dgn.xuat_dxf`: mở `dgn` chỉ đọc, xuất DXF ra `%TEMP%\gtdd_<tên>_<pid>.dxf`. → đường dẫn DXF (người gọi xóa bằng
    /// [`xoa_dxf_tam`]; lỗi thì xóa ở đây). `ten`: đường dẫn như người dùng đưa, cho câu lỗi.
    pub fn xuat_dxf(&mut self, dgn: &Path, ten: &str, log: &mut dyn FnMut(&str)) -> Result<PathBuf, LoiMs> {
        let tmp = std::env::temp_dir().join(crate::ten_dxf_tam(dgn, std::process::id()));
        if let Some(cha) = tmp.parent() {
            don_dxf_sot(cha);
        }
        xoa_dxf_tam(&tmp);
        let kq = self.xuat_co_han(dgn, ten, &tmp, log);
        if kq.is_err() {
            xoa_dxf_tam(&tmp);
        }
        kq.map(|()| tmp)
    }

    fn xuat_co_han(&mut self, dgn: &Path, ten: &str, tmp: &Path, log: &mut dyn FnMut(&str)) -> Result<(), LoiMs> {
        let Some(tt) = &self.tt else {
            return Err(LoiMs::HetGio);
        };
        // canh cả lúc mở + key-in + đợi file: quá hạn thì tắt ustation, lượt COM đang kẹt trả lỗi mất kết nối
        let canh = tt.canh(Duration::from_secs(GIAY_DXF + 60));
        let kq = self.xuat(dgn, ten, tmp, log);
        let het = canh.thoi();
        if het || matches!(kq, Err(LoiMs::HetGio)) {
            self.hong = true;
            self.file = None;
            return Err(LoiMs::HetGio);
        }
        kq
    }

    fn xuat(&mut self, dgn: &Path, ten: &str, tmp: &Path, log: &mut dyn FnMut(&str)) -> Result<(), LoiMs> {
        self.dong_file();
        let Some(app) = self.app.clone() else {
            return Err(LoiMs::HetGio);
        };
        let f = app
            .goi("OpenDesignFile", vec![chu(&duong_dan_ansi(dgn)), dung_sai(true)])
            .and_then(|v| v.doi_tuong("DesignFile"))
            .map_err(|e| {
                self.loi_com(e, |loi| LoiMs::KhongMo {
                    file: ten.to_string(),
                    loi,
                })
            })?;
        self.file = Some(f);
        log("  MicroStation đã mở file, đang xuất DXF…");
        let cha = tmp.parent().map(duong_dan_ansi).unwrap_or_default();
        let ten_tmp = tmp.file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
        app.con("CadInputQueue", "CadInputQueue")
            .and_then(|h| h.goi("SendKeyin", vec![chu(&format!("export dxf {cha}\\{ten_tmp}"))]))
            .map_err(|e| self.loi_com(e, LoiMs::Com))?;
        let t0 = Instant::now();
        let mut lan_in = 0;
        loop {
            if dxf_xong(tmp) {
                break;
            }
            let giay = t0.elapsed().as_secs();
            if giay >= GIAY_DXF {
                return Err(LoiMs::HetGio);
            }
            if let Ok(m) = std::fs::metadata(tmp)
                && giay / 10 > lan_in
            {
                lan_in = giay / 10;
                #[allow(clippy::cast_precision_loss)]
                log(&format!("  …đang ghi DXF: {:.1} MB", m.len() as f64 / 1e6));
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        #[allow(clippy::cast_precision_loss)]
        let mb = std::fs::metadata(tmp).map_or(0.0, |m| m.len() as f64 / 1e6);
        log(&format!("  DXF {mb:.1} MB sau {:.0} giây", t0.elapsed().as_secs_f64()));
        Ok(())
    }

    fn loi_com(&mut self, e: LoiCom, ra: impl FnOnce(String) -> LoiMs) -> LoiMs {
        if e.mat_ket_noi() {
            self.hong = true;
            self.file = None;
        }
        ra(e.to_string())
    }

    /// `PhienMicroStation.__exit__`: đóng file, Quit, đợi ustation thoát (quá hạn thì Job tắt hẳn), xóa file PID.
    pub fn dong(mut self) {
        self.dong_tat();
    }

    fn dong_tat(&mut self) {
        if !self.hong {
            self.dong_file();
        }
        self.file = None;
        if let Some(app) = self.app.take()
            && !self.hong
        {
            let _ = app.goi("Quit", vec![]);
        }
        if let Some(tt) = self.tt.take() {
            if !tt.cho_thoat(CHO_THOAT) {
                let _ = tat(tt.pid);
            }
            if let Some(d) = &self.pid_dir {
                let _ = std::fs::remove_file(pid::file_pid(d, tt.pid));
            }
        }
    }
}

impl Drop for Phien {
    fn drop(&mut self) {
        self.dong_tat();
    }
}

/// Chạy `tao` (CoCreateInstance, chặn tới khi MicroStation sẵn sàng); quá [`HAN_KHOI_DONG`] thì tắt các ustation.exe sinh ra sau `truoc`
/// để lời gọi trả lỗi thay vì đợi mãi (hộp thoại bản quyền).
fn canh_khoi_dong<R>(truoc: &BTreeSet<u32>, tao: impl FnOnce() -> Result<R, LoiCom>) -> Result<R, LoiCom> {
    let (gui, nhan) = channel::<()>();
    let truoc = truoc.clone();
    let luong = std::thread::spawn(move || {
        if !matches!(nhan.recv_timeout(HAN_KHOI_DONG), Err(RecvTimeoutError::Timeout)) {
            return false;
        }
        for p in pid_theo_ten(EXE).difference(&truoc) {
            let _ = tat(*p);
        }
        true
    });
    let kq = tao();
    drop(gui);
    if luong.join().unwrap_or(false) {
        return Err(LoiCom::KhongTao(format!(
            "MicroStation không sẵn sàng sau {} giây, đã tắt",
            HAN_KHOI_DONG.as_secs()
        )));
    }
    kq
}
