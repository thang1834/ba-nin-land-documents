//! Phép tính vectơ / ma trận của ezdxf 1.4.5 (bản C `ezdxf.acc`: `Vec3`, `Matrix44`; Python: `OCS`, `OCSTransform`,
//! `InsertCoordinateSystem`, `Insert.matrix44`) làm lại đúng từng phép, đúng thứ tự cộng — để INSERT lồng trải trùng từng bit bản Python.
//! ezdxf trải INSERT lồng như sau: INSERT con trong block được BIẾN ĐỔI theo ma trận của INSERT cha (điểm chèn, góc qua atan2, tỷ lệ,
//! trục đùn — [`bien_doi_insert`]), rồi phần tử của block con nhân với ma trận dựng lại từ các thuộc tính mới đó ([`ma_tran_insert`]).

/// `ezdxf.math.ABS_TOL`, `REL_TOL`
const ABS_TOL: f64 = 1e-12;
const REL_TOL: f64 = 1e-9;
/// `transformtools.RADIANS`, `DEG`
const RADIANS: f64 = std::f64::consts::PI / 180.0;
const DEG: f64 = 180.0 / std::f64::consts::PI;
/// `ucs._1_OVER_64`
const MOT_PHAN_64: f64 = 1.0 / 64.0;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct V3 {
    pub x: f64,
    pub y: f64,
    pub z: f64,
}

pub const X: V3 = V3 { x: 1.0, y: 0.0, z: 0.0 };
pub const Y: V3 = V3 { x: 0.0, y: 1.0, z: 0.0 };
pub const Z: V3 = V3 { x: 0.0, y: 0.0, z: 1.0 };

/// `acc.vector.isclose`
fn gan(a: f64, b: f64, rel: f64, abs: f64) -> bool {
    let d = (b - a).abs();
    d <= (rel * b).abs() || d <= (rel * a).abs() || d <= abs
}

impl V3 {
    pub fn new(x: f64, y: f64, z: f64) -> V3 {
        V3 { x, y, z }
    }

    fn nhan(self, k: f64) -> V3 {
        V3::new(self.x * k, self.y * k, self.z * k)
    }

    fn tru(self, o: V3) -> V3 {
        V3::new(self.x - o.x, self.y - o.y, self.z - o.z)
    }

    fn dot(self, o: V3) -> f64 {
        self.x * o.x + self.y * o.y + self.z * o.z
    }

    fn cross(self, o: V3) -> V3 {
        V3::new(
            self.y * o.z - self.z * o.y,
            self.z * o.x - self.x * o.z,
            self.x * o.y - self.y * o.x,
        )
    }

    fn do_dai(self) -> f64 {
        (self.x * self.x + self.y * self.y + self.z * self.z).sqrt()
    }

    /// `v3_normalize(a, 1.0)`
    fn chuan(self) -> V3 {
        self.nhan(1.0 / self.do_dai())
    }

    fn gan(self, o: V3, abs: f64) -> bool {
        gan(self.x, o.x, REL_TOL, abs) && gan(self.y, o.y, REL_TOL, abs) && gan(self.z, o.z, REL_TOL, abs)
    }

    /// `Vec3.from_angle(a)`
    fn tu_goc(a: f64) -> V3 {
        V3::new(a.cos() * 1.0, a.sin() * 1.0, 0.0)
    }

    /// `Vec3.angle`
    fn goc(self) -> f64 {
        self.y.atan2(self.x)
    }
}

/// `Matrix44` (hàng trước, `m[12..15]` là tịnh tiến)
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct M44(pub [f64; 16]);

impl M44 {
    pub const DON_VI: M44 = M44([1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]);

    fn ucs(ux: V3, uy: V3, uz: V3) -> M44 {
        let mut m = M44::DON_VI;
        m.0[0] = ux.x;
        m.0[1] = ux.y;
        m.0[2] = ux.z;
        m.0[4] = uy.x;
        m.0[5] = uy.y;
        m.0[6] = uy.z;
        m.0[8] = uz.x;
        m.0[9] = uz.y;
        m.0[10] = uz.z;
        m.0[12] = 0.0;
        m.0[13] = 0.0;
        m.0[14] = 0.0;
        m
    }

    fn xoay_quanh(truc: V3, goc: f64) -> M44 {
        let (cos_a, sin_a) = (goc.cos(), goc.sin());
        let omc = 1.0 - cos_a;
        let V3 { x, y, z } = truc.chuan();
        let mut m = M44::DON_VI;
        m.0[0] = x * x * omc + cos_a;
        m.0[1] = y * x * omc + z * sin_a;
        m.0[2] = x * z * omc - y * sin_a;
        m.0[4] = x * y * omc - z * sin_a;
        m.0[5] = y * y * omc + cos_a;
        m.0[6] = y * z * omc + x * sin_a;
        m.0[8] = x * z * omc + y * sin_a;
        m.0[9] = y * z * omc - x * sin_a;
        m.0[10] = z * z * omc + cos_a;
        m
    }

    /// `self *= o` (`Matrix44.__imul__`)
    fn nhan(&self, o: &M44) -> M44 {
        let (a, b) = (&self.0, &o.0);
        let mut r = [0.0; 16];
        for i in 0..4 {
            for j in 0..4 {
                r[i * 4 + j] = a[i * 4] * b[j] + a[i * 4 + 1] * b[4 + j] + a[i * 4 + 2] * b[8 + j] + a[i * 4 + 3] * b[12 + j];
            }
        }
        M44(r)
    }

    /// `Matrix44.transform`
    pub fn diem(&self, v: V3) -> V3 {
        let m = &self.0;
        V3::new(
            v.x * m[0] + v.y * m[4] + v.z * m[8] + m[12],
            v.x * m[1] + v.y * m[5] + v.z * m[9] + m[13],
            v.x * m[2] + v.y * m[6] + v.z * m[10] + m[14],
        )
    }

    /// `Matrix44.transform_direction`
    fn huong(&self, v: V3) -> V3 {
        let m = &self.0;
        V3::new(
            v.x * m[0] + v.y * m[4] + v.z * m[8],
            v.x * m[1] + v.y * m[5] + v.z * m[9],
            v.x * m[2] + v.y * m[6] + v.z * m[10],
        )
    }

    /// `Matrix44.ocs_from_wcs` (`ucs_direction_from_wcs`)
    fn tu_wcs(&self, v: V3) -> V3 {
        let m = &self.0;
        V3::new(
            v.x * m[0] + v.y * m[1] + v.z * m[2],
            v.x * m[4] + v.y * m[5] + v.z * m[6],
            v.x * m[8] + v.y * m[9] + v.z * m[10],
        )
    }
}

/// `ezdxf.math.OCS`: hệ tọa độ của phần tử theo trục đùn (thuật toán trục bất kỳ); trục gần Z thì không đổi.
struct Ocs(Option<M44>);

impl Ocs {
    fn moi(dun: V3) -> Ocs {
        let az = dun.chuan();
        if az.gan(Z, ABS_TOL) {
            return Ocs(None);
        }
        let ax = if az.x.abs() < MOT_PHAN_64 && az.y.abs() < MOT_PHAN_64 {
            Y.cross(az)
        } else {
            Z.cross(az)
        };
        let ax = ax.chuan();
        let ay = az.cross(ax).chuan();
        Ocs(Some(M44::ucs(ax, ay, az)))
    }

    fn ux(&self) -> V3 {
        self.0.map_or(X, |m| V3::new(m.0[0], m.0[1], m.0[2]))
    }

    fn uy(&self) -> V3 {
        self.0.map_or(Y, |m| V3::new(m.0[4], m.0[5], m.0[6]))
    }

    fn uz(&self) -> V3 {
        self.0.map_or(Z, |m| V3::new(m.0[8], m.0[9], m.0[10]))
    }

    fn ra_wcs(&self, p: V3) -> V3 {
        self.0.map_or(p, |m| m.huong(p))
    }

    fn vao_ocs(&self, p: V3) -> V3 {
        self.0.map_or(p, |m| m.tu_wcs(p))
    }
}

/// `transform_extrusion(extrusion, m)[1]`: mặt xy của hệ phần tử (trục đùn `dun`) sau phép `m` co giãn đều không
/// (`math.isclose(|x|², |y|², abs_tol=1e-9)`). Không đều mà đa tuyến có cung (bulge) thì ezdxf (NonUniformScalingError) tách nó ra LINE /
/// ELLIPSE — bản này không làm theo, người gọi nhường. Giá trị không hữu hạn coi là không đều.
pub fn deu(dun: V3, m: &M44) -> bool {
    let ocs = Ocs::moi(dun);
    let (x, y) = (m.huong(ocs.ra_wcs(X)), m.huong(ocs.ra_wcs(Y)));
    let (a, b) = (x.dot(x), y.dot(y));
    a.is_finite() && b.is_finite() && (a == b || gan(a, b, REL_TOL, 1e-9))
}

/// Thuộc tính đặt chỗ của một INSERT: điểm chèn (OCS), tỷ lệ x / y / z, góc xoay (độ), trục đùn.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Insert {
    pub chen: V3,
    pub ty_le: [f64; 3],
    pub xoay: f64,
    pub dun: V3,
}

/// `Insert.matrix44`: ma trận đưa phần tử của block (gốc `goc`) ra tọa độ thật.
pub fn ma_tran_insert(i: &Insert, goc: V3) -> M44 {
    let [sx, sy, sz] = i.ty_le;
    let ocs = Ocs::moi(i.dun);
    let dun = ocs.uz();
    let ux = ocs.ra_wcs(X);
    let uy = ocs.ra_wcs(Y);
    let mut m = M44::ucs(ux.nhan(sx), uy.nhan(sy), dun.nhan(sz));
    let goc_xoay = i.xoay * RADIANS;
    if goc_xoay != 0.0 {
        m = m.nhan(&M44::xoay_quanh(dun, goc_xoay));
    }
    let chen = ocs.ra_wcs(i.chen).tru(m.huong(goc));
    m.0[12] = chen.x;
    m.0[13] = chen.y;
    m.0[14] = chen.z;
    m
}

/// `Insert.transform(m)` (`InsertCoordinateSystem.transform(m, ABS_TOL)`): thuộc tính mới của INSERT con khi block cha trải bằng `m`.
/// Hệ đích không trực giao (block cha co giãn không đều rồi INSERT con xoay) → None: ezdxf khi đó (InsertTransformationError) trải
/// thẳng phần tử của block con theo cách khác.
pub fn bien_doi_insert(i: &Insert, m: &M44) -> Option<Insert> {
    let ocs = Ocs::moi(i.dun);
    let (ux, uy, uz) = (m.huong(ocs.ux()), m.huong(ocs.uy()), m.huong(ocs.uz()));
    let [sx, sy, sz] = i.ty_le;
    let (tx, mut ty, tz) = (ux.do_dai() * sx, uy.do_dai() * sy, uz.do_dai() * sz);
    let (ux, uy, uz) = (ux.chuan(), uy.chuan(), uz.chuan());
    if ux.dot(uz).abs() > ABS_TOL || ux.dot(uy).abs() > ABS_TOL || uz.dot(uy).abs() > ABS_TOL {
        return None;
    }
    if !uz.cross(ux).gan(uy, ABS_TOL) {
        ty = -ty;
    }
    // OCSTransform.from_ocs(OCS(extrusion), OCS(uz), m)
    let moi = Ocs::moi(uz);
    let chen = moi.vao_ocs(m.diem(ocs.ra_wcs(i.chen)));
    let huong = moi.vao_ocs(m.huong(ocs.ra_wcs(V3::tu_goc(i.xoay * RADIANS))));
    Some(Insert {
        chen,
        ty_le: [tx, ty, tz],
        xoay: huong.goc() * DEG,
        dun: uz,
    })
}
