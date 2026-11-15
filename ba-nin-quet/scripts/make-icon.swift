import AppKit
import ImageIO
import SwiftUI
import UniformTypeIdentifiers

// Vẽ logo Bá Nin Quét: trang giấy có bản đồ thửa, một thửa tô cam, khung quét bao ngoài, nền xanh lá. Một bộ hình cho mọi
// nơi, nên đổi logo chỉ sửa ở đây rồi chạy lại:
//
//     swift scripts/make-icon.swift            (từ thư mục ba-nin-quet/)
//
// Ghi đè:
// - Mac: App/macOS/Assets.xcassets/AppIcon.appiconset/icon_{16…1024}.png — thân bo góc liên tục 824/1024 theo lưới icon
//   macOS, có bóng; `scripts/windows/build.py` cũng lấy các file này dựng .ico cho bản phát hành Windows.
// - iPhone: App/iOS/Assets.xcassets/AppIcon.appiconset/icon_1024{,_dark,_tinted}.png — tràn ô (iOS tự bo góc), bản tối và
//   bản tô màu cho màn hình chính iOS 18+.
// - Windows: App/Windows/SmartDoc.App/Assets/SmartDoc.ico (16–256).
// - Android: App/Android/app/src/main/res/drawable/ic_launcher_{fg,bg}.xml (adaptive icon, vector).
// - Trang tải: site/assets/icon-128.png.
// - Bản Giáng sinh của iPhone (icon phụ, đổi theo Cài đặt › Chủ đề): App/iOS/Assets.xcassets/AppIcon-GiangSinh.appiconset —
//   nền xanh thông có tuyết, thửa đỏ Noel, mũ ông già Noel trên góc khung quét; có bản tối và bản tô màu.
// - Bản Giáng sinh của Mac: App/macOS/Assets.xcassets/AppIcon-GiangSinh.appiconset/icon_giang_sinh_{16…1024}.png — cùng hình
//   trong thân bo góc của Mac. Mùa lễ app Mac lấy bộ này làm icon chính (ASSETCATALOG_COMPILER_APPICON_NAME trong
//   SmartDocScanner.xcodeproj); hết mùa đổi lại `AppIcon`. Bộ `AppIcon` thường vẫn là nguồn .ico của Windows.
// - Bản Tết (icon phụ của iPhone, icon Dock của Mac khi chọn Chủ đề Tết): App/iOS/Assets.xcassets/AppIcon-Tet.appiconset
//   và App/macOS/Assets.xcassets/AppIcon-Tet.appiconset — nền đỏ son có cánh đào bay, khung quét vàng, thửa vàng, cành
//   đào nở hoa trên góc khung quét (chỗ mũ Noel của bản Giáng sinh).
//
// Dấu app vẽ tay trên thanh tiêu đề Windows (`MainWindow.xaml`) theo cùng hình, giản lược (không có đường ranh thửa).

let root = CommandLine.arguments.count > 1
    ? URL(fileURLWithPath: CommandLine.arguments[1])
    : URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()

// MARK: - Hình, trong ô 1024 × 1024, gốc trên-trái

struct Art {
    static let size: CGFloat = 1024
    /// Khung quét: bốn góc vuông bo tròn.
    static let frame = CGRect(x: 150, y: 150, width: 724, height: 724)
    static let arm: CGFloat = 122, frameWidth: CGFloat = 46
    /// Trang giấy.
    static let page = CGRect(x: 262, y: 206, width: 500, height: 612)
    static let pageRadius: CGFloat = 46
    /// Đường ranh thửa trên trang (cắt theo mép trang).
    static let boundaries: [[CGPoint]] = [
        [.init(x: 240, y: 404), .init(x: 466, y: 380), .init(x: 784, y: 424)],
        [.init(x: 240, y: 646), .init(x: 428, y: 614), .init(x: 562, y: 652), .init(x: 784, y: 602)],
        [.init(x: 424, y: 180), .init(x: 466, y: 380), .init(x: 428, y: 614), .init(x: 400, y: 840)],
        [.init(x: 618, y: 180), .init(x: 640, y: 404), .init(x: 562, y: 652), .init(x: 604, y: 840)],
    ]
    static let boundaryWidth: CGFloat = 13
    /// Thửa được chọn: ô giữa của lưới ranh.
    static let parcel: [CGPoint] = [.init(x: 466, y: 380), .init(x: 640, y: 404), .init(x: 562, y: 652), .init(x: 428, y: 614)]
    static let parcelRadius: CGFloat = 16
}

enum Look { case light, dark, tinted }

/// Thường ngày, Giáng sinh hay Tết.
enum Season { case standard, christmas, tet }

func srgb(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: r / 255, green: g / 255, blue: b / 255, alpha: a)
}

struct Palette {
    let background: [CGColor]?
    let frame: [CGColor]
    let page: CGColor
    let pageShadow: CGColor?
    let boundary: CGColor
    let parcel: [CGColor]

    static func of(_ look: Look, season: Season = .standard) -> Palette {
        if season == .christmas {
            switch look {
            case .light:
                return Palette(background: [srgb(48, 156, 92), srgb(12, 88, 50)], frame: [.white, .white], page: .white,
                               pageShadow: srgb(0, 40, 20, 0.4), boundary: srgb(198, 226, 208),
                               parcel: [srgb(255, 84, 84), srgb(200, 16, 46)])
            case .dark:
                return Palette(background: nil, frame: [srgb(102, 226, 140), srgb(48, 184, 104)], page: srgb(44, 48, 46),
                               pageShadow: nil, boundary: srgb(70, 92, 78), parcel: [srgb(255, 96, 96), srgb(220, 40, 60)])
            case .tinted:
                break
            }
        }
        // Tết: đỏ son và vàng; trang trắng, thửa vàng như lộc đầu năm.
        if season == .tet {
            switch look {
            case .light:
                return Palette(background: [srgb(236, 58, 50), srgb(164, 16, 24)], frame: [srgb(255, 232, 140), srgb(250, 184, 40)],
                               page: .white, pageShadow: srgb(70, 0, 6, 0.42), boundary: srgb(246, 220, 206),
                               parcel: [srgb(255, 206, 60), srgb(242, 136, 0)])
            case .dark:
                return Palette(background: nil, frame: [srgb(255, 226, 120), srgb(244, 172, 36)], page: srgb(50, 42, 42),
                               pageShadow: nil, boundary: srgb(98, 74, 72), parcel: [srgb(255, 210, 70), srgb(246, 146, 10)])
            case .tinted:
                break
            }
        }
        return switch look {
        case .light:
            Palette(background: [srgb(82, 214, 122), srgb(24, 152, 86)], frame: [.white, .white], page: .white,
                    pageShadow: srgb(0, 70, 34, 0.32), boundary: srgb(198, 226, 208),
                    parcel: [srgb(255, 154, 0), srgb(255, 78, 58)])
        // Màn hình chính tối: iOS lót nền tối, hình giữ màu xanh, cam nhưng trang tối đi.
        case .dark:
            Palette(background: nil, frame: [srgb(102, 226, 140), srgb(48, 184, 104)], page: srgb(44, 48, 46),
                    pageShadow: nil, boundary: srgb(70, 92, 78), parcel: [srgb(255, 166, 20), srgb(255, 96, 70)])
        // Tô màu: iOS lấy độ sáng làm độ đậm của màu người dùng chọn; nền trong suốt.
        case .tinted:
            Palette(background: nil, frame: [.white, .white], page: srgb(255, 255, 255, 0.26), pageShadow: nil,
                    boundary: srgb(255, 255, 255, 0.16), parcel: [.white, .white])
        }
    }
}

func rounded(_ points: [CGPoint], radius: CGFloat) -> CGPath {
    let path = CGMutablePath()
    let last = points[points.count - 1]
    path.move(to: CGPoint(x: (points[0].x + last.x) / 2, y: (points[0].y + last.y) / 2))
    for i in points.indices {
        path.addArc(tangent1End: points[i], tangent2End: points[(i + 1) % points.count], radius: radius)
    }
    path.closeSubpath()
    return path
}

func fill(_ ctx: CGContext, _ path: CGPath, _ colors: [CGColor], top: CGFloat, bottom: CGFloat) {
    ctx.saveGState()
    ctx.addPath(path)
    ctx.clip()
    let gradient = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB), colors: colors as CFArray, locations: nil)!
    ctx.drawLinearGradient(gradient, start: CGPoint(x: 0, y: top), end: CGPoint(x: 0, y: bottom),
                           options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
    ctx.restoreGState()
}

/// Vẽ hình vào ô 1024 của `ctx` (đã đổi về gốc trên-trái). `pixel` là số điểm ảnh thật của một đơn vị, để bóng (không theo
/// phép biến đổi) và nét ranh (bỏ ở cỡ quá nhỏ) đúng cỡ.
func drawArt(_ ctx: CGContext, look: Look, pixel: CGFloat, season: Season = .standard) {
    let palette = Palette.of(look, season: season)
    let full = CGRect(x: 0, y: 0, width: Art.size, height: Art.size)
    if let background = palette.background {
        fill(ctx, CGPath(rect: full, transform: nil), background, top: 0, bottom: Art.size)
    }
    if look == .light {
        switch season {
        case .christmas: drawSnow(ctx)
        case .tet: drawPetals(ctx)
        case .standard: break
        }
    }
    let page = CGPath(roundedRect: Art.page, cornerWidth: Art.pageRadius, cornerHeight: Art.pageRadius, transform: nil)
    ctx.saveGState()
    if let shadow = palette.pageShadow {
        ctx.setShadow(offset: CGSize(width: 0, height: -18 * pixel), blur: 44 * pixel, color: shadow)
    }
    ctx.addPath(page)
    ctx.setFillColor(palette.page)
    ctx.fillPath()
    ctx.restoreGState()
    // Ranh thửa mảnh hơn nửa điểm ảnh thì bỏ: chỉ làm trang lấm tấm.
    if Art.boundaryWidth * pixel >= 0.6 {
        ctx.saveGState()
        ctx.addPath(page)
        ctx.clip()
        ctx.setStrokeColor(palette.boundary)
        ctx.setLineWidth(Art.boundaryWidth)
        ctx.setLineCap(.round)
        ctx.setLineJoin(.round)
        for line in Art.boundaries { ctx.addLines(between: line) }
        ctx.strokePath()
        ctx.restoreGState()
    }
    fill(ctx, rounded(Art.parcel, radius: Art.parcelRadius), palette.parcel, top: 380, bottom: 652)
    let frame = CGMutablePath()
    let (l, r, t, b, a) = (Art.frame.minX, Art.frame.maxX, Art.frame.minY, Art.frame.maxY, Art.arm)
    for (x, y, dx, dy) in [(l, t, a, a), (r, t, -a, a), (l, b, a, -a), (r, b, -a, -a)] {
        frame.move(to: CGPoint(x: x, y: y + dy))
        frame.addLine(to: CGPoint(x: x, y: y))
        frame.addLine(to: CGPoint(x: x + dx, y: y))
    }
    let stroked = frame.copy(strokingWithWidth: Art.frameWidth, lineCap: .round, lineJoin: .round, miterLimit: 10)
    fill(ctx, stroked, palette.frame, top: Art.frame.minY, bottom: Art.frame.maxY)
    switch season {
    case .christmas: drawHat(ctx, look: look, pixel: pixel)
    case .tet: drawPeachBranch(ctx, look: look, pixel: pixel)
    case .standard: break
    }
}

// MARK: - Giáng sinh

/// Tuyết rơi thưa trên nền, tránh trang giấy.
func drawSnow(_ ctx: CGContext) {
    let flakes: [(CGFloat, CGFloat, CGFloat)] = [
        (96, 420, 9), (70, 560, 6), (118, 700, 11), (84, 860, 7), (210, 940, 8), (360, 960, 6), (520, 930, 10),
        (680, 965, 7), (820, 935, 9), (940, 820, 6), (905, 660, 10), (955, 500, 7), (910, 340, 9), (950, 200, 6),
        (820, 80, 8), (660, 60, 6), (500, 92, 9), (420, 40, 6),
    ]
    ctx.saveGState()
    for (x, y, r) in flakes {
        ctx.setFillColor(srgb(255, 255, 255, r > 8 ? 0.55 : 0.4))
        ctx.fillEllipse(in: CGRect(x: x - r, y: y - r, width: r * 2, height: r * 2))
    }
    ctx.restoreGState()
}

/// Mũ ông già Noel đội trên góc trái khung quét: thân đỏ cong ngả sang phải, viền lông trắng phủ góc khung, quả bông ở chóp.
func drawHat(_ ctx: CGContext, look: Look, pixel: CGFloat) {
    let red: [CGColor], fur: CGColor
    switch look {
    case .light: (red, fur) = ([srgb(240, 58, 64), srgb(178, 14, 36)], srgb(250, 250, 250))
    case .dark: (red, fur) = ([srgb(255, 90, 92), srgb(205, 34, 52)], srgb(236, 236, 240))
    case .tinted: (red, fur) = ([srgb(255, 255, 255, 0.55), srgb(255, 255, 255, 0.55)], .white)
    }
    let body = CGMutablePath()
    body.move(to: CGPoint(x: 74, y: 140))
    body.addCurve(to: CGPoint(x: 236, y: 30), control1: CGPoint(x: 84, y: 72), control2: CGPoint(x: 150, y: 26))
    body.addCurve(to: CGPoint(x: 336, y: 104), control1: CGPoint(x: 300, y: 34), control2: CGPoint(x: 328, y: 66))
    body.addCurve(to: CGPoint(x: 262, y: 120), control1: CGPoint(x: 312, y: 88), control2: CGPoint(x: 276, y: 92))
    body.closeSubpath()
    ctx.saveGState()
    if look == .light { ctx.setShadow(offset: CGSize(width: 0, height: -10 * pixel), blur: 24 * pixel, color: srgb(0, 30, 10, 0.35)) }
    fill(ctx, body, red, top: 26, bottom: 140)
    ctx.restoreGState()
    // Viền lông hơi nghiêng lên bên phải, phủ góc trái khung quét.
    let band = rounded([CGPoint(x: 52, y: 132), CGPoint(x: 278, y: 106), CGPoint(x: 286, y: 168), CGPoint(x: 60, y: 194)], radius: 28)
    ctx.saveGState()
    if look == .light { ctx.setShadow(offset: CGSize(width: 0, height: -6 * pixel), blur: 14 * pixel, color: srgb(0, 30, 10, 0.3)) }
    ctx.addPath(band)
    ctx.setFillColor(fur)
    ctx.fillPath()
    ctx.restoreGState()
    ctx.setFillColor(fur)
    ctx.fillEllipse(in: CGRect(x: 312, y: 80, width: 64, height: 64))
}

// MARK: - Tết

/// Cánh đào bay thưa trên nền đỏ, cùng chỗ tuyết của bản Giáng sinh (tránh trang giấy).
func drawPetals(_ ctx: CGContext) {
    let petals: [(CGFloat, CGFloat, CGFloat, CGFloat)] = [
        (96, 430, 13, 20), (72, 580, 9, 140), (120, 720, 14, 70), (80, 880, 10, 200), (220, 950, 12, 30),
        (370, 968, 9, 110), (530, 940, 13, 160), (690, 970, 10, 50), (830, 940, 12, 120), (945, 830, 9, 80),
        (910, 670, 14, 10), (958, 510, 10, 150), (915, 350, 12, 60), (952, 210, 9, 100), (820, 84, 12, 30),
        (660, 58, 9, 170), (520, 96, 11, 90),
    ]
    ctx.saveGState()
    for (x, y, r, angle) in petals {
        ctx.saveGState()
        ctx.translateBy(x: x, y: y)
        ctx.rotate(by: angle * .pi / 180)
        ctx.setFillColor(srgb(255, 196, 214, r > 11 ? 0.8 : 0.62))
        ctx.fillEllipse(in: CGRect(x: -r * 0.62, y: -r, width: r * 1.24, height: r * 2))
        ctx.restoreGState()
    }
    ctx.restoreGState()
}

/// Một bông đào năm cánh: cánh tròn hồng nhạt ngoài, đậm dần vào nhụy; nhụy đỏ thẫm có chấm phấn vàng.
func drawBlossom(_ ctx: CGContext, at center: CGPoint, radius r: CGFloat, turn: CGFloat, look: Look) {
    let outer: CGColor, inner: CGColor, heart: CGColor?, pollen: CGColor?
    switch look {
    case .light: (outer, inner, heart, pollen) = (srgb(255, 214, 228), srgb(246, 120, 158), srgb(186, 22, 70), srgb(255, 218, 90))
    case .dark: (outer, inner, heart, pollen) = (srgb(255, 200, 220), srgb(250, 128, 168), srgb(206, 40, 92), srgb(255, 222, 110))
    case .tinted: (outer, inner, heart, pollen) = (srgb(255, 255, 255, 0.95), srgb(255, 255, 255, 0.7), nil, nil)
    }
    let petals = CGMutablePath()
    for i in 0..<5 {
        let angle = turn + CGFloat(i) * 2 * .pi / 5
        let t = CGAffineTransform(translationX: center.x, y: center.y).rotated(by: angle)
        // Cánh: hình giọt tròn đầu, gốc thu nhỏ vào nhụy, đầu cánh hơi lõm như cánh đào.
        let petal = CGMutablePath()
        petal.move(to: CGPoint(x: 0, y: 0))
        petal.addCurve(to: CGPoint(x: -r * 0.06, y: -r), control1: CGPoint(x: -r * 0.58, y: -r * 0.3),
                       control2: CGPoint(x: -r * 0.62, y: -r * 0.98))
        petal.addQuadCurve(to: CGPoint(x: r * 0.06, y: -r), control: CGPoint(x: 0, y: -r * 0.9))
        petal.addCurve(to: CGPoint(x: 0, y: 0), control1: CGPoint(x: r * 0.62, y: -r * 0.98),
                       control2: CGPoint(x: r * 0.58, y: -r * 0.3))
        petal.closeSubpath()
        petals.addPath(petal, transform: t)
    }
    ctx.saveGState()
    ctx.addPath(petals)
    ctx.clip()
    let gradient = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB), colors: [inner, outer] as CFArray,
                              locations: [0, 1])!
    ctx.drawRadialGradient(gradient, startCenter: center, startRadius: r * 0.12, endCenter: center, endRadius: r,
                           options: [.drawsAfterEndLocation])
    ctx.restoreGState()
    if let heart {
        ctx.setFillColor(heart)
        ctx.fillEllipse(in: CGRect(x: center.x - r * 0.2, y: center.y - r * 0.2, width: r * 0.4, height: r * 0.4))
    }
    if let pollen {
        ctx.setFillColor(pollen)
        for i in 0..<7 {
            let angle = turn + CGFloat(i) * 2 * .pi / 7
            let p = CGPoint(x: center.x + cos(angle) * r * 0.3, y: center.y + sin(angle) * r * 0.3)
            ctx.fillEllipse(in: CGRect(x: p.x - r * 0.065, y: p.y - r * 0.065, width: r * 0.13, height: r * 0.13))
        }
    }
}

/// Cành đào nở hoa vắt qua góc trái khung quét (chỗ mũ Noel của bản Giáng sinh): cành nâu cong lên phải, một nhánh con,
/// bốn bông và hai nụ.
func drawPeachBranch(_ ctx: CGContext, look: Look, pixel: CGFloat) {
    let wood: [CGColor], bud: CGColor
    switch look {
    case .light: (wood, bud) = ([srgb(122, 70, 40), srgb(78, 40, 22)], srgb(232, 72, 120))
    case .dark: (wood, bud) = ([srgb(168, 112, 74), srgb(122, 76, 48)], srgb(246, 104, 150))
    case .tinted: (wood, bud) = ([srgb(255, 255, 255, 0.5), srgb(255, 255, 255, 0.5)], srgb(255, 255, 255, 0.8))
    }
    let branch = CGMutablePath()
    branch.move(to: CGPoint(x: -30, y: 272))
    branch.addCurve(to: CGPoint(x: 250, y: 100), control1: CGPoint(x: 52, y: 200), control2: CGPoint(x: 148, y: 124))
    branch.addCurve(to: CGPoint(x: 488, y: 40), control1: CGPoint(x: 336, y: 76), control2: CGPoint(x: 420, y: 46))
    let twig = CGMutablePath()
    twig.move(to: CGPoint(x: 176, y: 136))
    twig.addCurve(to: CGPoint(x: 196, y: 36), control1: CGPoint(x: 170, y: 100), control2: CGPoint(x: 178, y: 62))
    let shadow = look == .light ? srgb(60, 0, 4, 0.4) : nil
    ctx.saveGState()
    if let shadow { ctx.setShadow(offset: CGSize(width: 0, height: -8 * pixel), blur: 18 * pixel, color: shadow) }
    let wood1 = branch.copy(strokingWithWidth: 30, lineCap: .round, lineJoin: .round, miterLimit: 10)
    let wood2 = twig.copy(strokingWithWidth: 18, lineCap: .round, lineJoin: .round, miterLimit: 10)
    let woodPath = CGMutablePath()
    woodPath.addPath(wood1)
    woodPath.addPath(wood2)
    fill(ctx, woodPath, wood, top: 20, bottom: 270)
    ctx.restoreGState()
    ctx.saveGState()
    if let shadow { ctx.setShadow(offset: CGSize(width: 0, height: -8 * pixel), blur: 18 * pixel, color: shadow) }
    ctx.beginTransparencyLayer(auxiliaryInfo: nil)
    drawBlossom(ctx, at: CGPoint(x: 120, y: 178), radius: 86, turn: 0.2, look: look)
    drawBlossom(ctx, at: CGPoint(x: 290, y: 94), radius: 72, turn: -0.35, look: look)
    drawBlossom(ctx, at: CGPoint(x: 188, y: 50), radius: 48, turn: 0.6, look: look)
    drawBlossom(ctx, at: CGPoint(x: 432, y: 54), radius: 52, turn: 0.1, look: look)
    ctx.setFillColor(bud)
    for (x, y, r) in [(CGFloat(500), CGFloat(38), CGFloat(18)), (364, 128, 16)] {
        ctx.fillEllipse(in: CGRect(x: x - r * 0.8, y: y - r, width: r * 1.6, height: r * 2))
    }
    ctx.endTransparencyLayer()
    ctx.restoreGState()
}

// MARK: - Xuất ảnh

func bitmap(_ size: Int, opaque: Bool = false, draw: (CGContext) -> Void) -> CGImage {
    let info = opaque ? CGImageAlphaInfo.noneSkipLast.rawValue : CGImageAlphaInfo.premultipliedLast.rawValue
    let ctx = CGContext(data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: info)!
    ctx.interpolationQuality = .high
    ctx.translateBy(x: 0, y: CGFloat(size))
    ctx.scaleBy(x: 1, y: -1)
    draw(ctx)
    return ctx.makeImage()!
}

func png(_ image: CGImage) -> Data {
    let data = NSMutableData()
    let dest = CGImageDestinationCreateWithData(data, UTType.png.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(dest, image, nil)
    CGImageDestinationFinalize(dest)
    return data as Data
}

/// iOS: tràn ô, iOS tự bo góc. Bản sáng không có kênh trong suốt.
func iosIcon(_ look: Look, season: Season = .standard) -> CGImage {
    bitmap(1024, opaque: look == .light) { ctx in drawArt(ctx, look: look, pixel: 1, season: season) }
}

/// Contents.json của bộ icon iPhone: bản sáng, tối, tô màu.
func iosIconSet(_ stem: String) -> Data {
    func entry(_ file: String, _ appearance: String?) -> String {
        let look = appearance.map { #"      "appearances" : [ { "appearance" : "luminosity", "value" : "\#($0)" } ],\#n"# } ?? ""
        return "    {\n\(look)      \"filename\" : \"\(file)\",\n      \"idiom\" : \"universal\",\n      \"platform\" : \"ios\",\n      \"size\" : \"1024x1024\"\n    }"
    }
    let images = [entry("\(stem).png", nil), entry("\(stem)_dark.png", "dark"), entry("\(stem)_tinted.png", "tinted")]
    return Data("{\n  \"images\" : [\n\(images.joined(separator: ",\n"))\n  ],\n  \"info\" : {\n    \"author\" : \"xcode\",\n    \"version\" : 1\n  }\n}\n".utf8)
}

/// Mac (và Windows, trang tải): thân 824/1024 bo góc liên tục giữa ô, bóng đổ nhẹ, như lưới icon macOS 11+.
func macIcon(_ size: Int, season: Season = .standard) -> CGImage {
    bitmap(size) { ctx in
        let k = CGFloat(size) / Art.size
        ctx.scaleBy(x: k, y: k)
        let body = CGRect(x: 100, y: 100, width: 824, height: 824)
        let shape = RoundedRectangle(cornerRadius: 185.4, style: .continuous).path(in: body).cgPath
        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -10 * k), blur: 24 * k, color: srgb(0, 0, 0, 0.3))
        ctx.addPath(shape)
        let base: CGColor = switch season {
        case .christmas: srgb(12, 88, 50)
        case .tet: srgb(164, 16, 24)
        case .standard: srgb(24, 152, 86)
        }
        ctx.setFillColor(base)
        ctx.fillPath()
        ctx.restoreGState()
        ctx.addPath(shape)
        ctx.clip()
        ctx.translateBy(x: 100, y: 100)
        ctx.scaleBy(x: 824 / Art.size, y: 824 / Art.size)
        drawArt(ctx, look: .light, pixel: k * 824 / Art.size, season: season)
    }
}

/// Contents.json của bộ icon Mac: 16–512 điểm, mỗi cỡ hai mật độ.
func macIconSet(_ stem: String) -> Data {
    let rows = [16, 32, 128, 256, 512].flatMap { point in
        [(point, 1), (point, 2)].map { point, scale in
            #"    { "idiom" : "mac", "scale" : "\#(scale)x", "size" : "\#(point)x\#(point)", "filename" : "\#(stem)_\#(point * scale).png" }"#
        }
    }
    return Data("{\n  \"images\" : [\n\(rows.joined(separator: ",\n"))\n  ],\n  \"info\" : { \"author\" : \"xcode\", \"version\" : 1 }\n}\n".utf8)
}

/// .ico nhiều cỡ, mỗi cỡ là một PNG (Windows Vista trở lên đọc được).
func ico(_ sizes: [Int]) -> Data {
    let images = sizes.map { png(macIcon($0)) }
    var head = Data(), body = Data()
    func le16(_ v: Int) -> Data { withUnsafeBytes(of: UInt16(v).littleEndian) { Data($0) } }
    func le32(_ v: Int) -> Data { withUnsafeBytes(of: UInt32(v).littleEndian) { Data($0) } }
    head += le16(0) + le16(1) + le16(sizes.count)
    var offset = 6 + 16 * sizes.count
    for (size, data) in zip(sizes, images) {
        head += Data([UInt8(size % 256), UInt8(size % 256), 0, 0]) + le16(1) + le16(32) + le32(data.count) + le32(offset)
        body += data
        offset += data.count
    }
    return head + body
}

// MARK: - Android: adaptive icon vector

/// Đổi toạ độ 1024 sang khung 108 dp: khung quét vừa vùng an toàn 66 dp (21–87).
func dp(_ v: CGFloat) -> String { String(format: "%.2f", 22 + (v - Art.frame.minX) * 64 / Art.frame.width) }
func dpLen(_ v: CGFloat) -> String { String(format: "%.2f", v * 64 / Art.frame.width) }

func androidForeground() -> String {
    let p = Art.page, pr = dpLen(Art.pageRadius)
    let pagePath = "M\(dp(p.minX + Art.pageRadius)),\(dp(p.minY))H\(dp(p.maxX - Art.pageRadius))"
        + "A\(pr),\(pr) 0,0 1 \(dp(p.maxX)),\(dp(p.minY + Art.pageRadius))V\(dp(p.maxY - Art.pageRadius))"
        + "A\(pr),\(pr) 0,0 1 \(dp(p.maxX - Art.pageRadius)),\(dp(p.maxY))H\(dp(p.minX + Art.pageRadius))"
        + "A\(pr),\(pr) 0,0 1 \(dp(p.minX)),\(dp(p.maxY - Art.pageRadius))V\(dp(p.minY + Art.pageRadius))"
        + "A\(pr),\(pr) 0,0 1 \(dp(p.minX + Art.pageRadius)),\(dp(p.minY))Z"
    let lines = Art.boundaries.map { line in "M" + line.map { "\(dp($0.x)),\(dp($0.y))" }.joined(separator: " L") }.joined()
    let parcel = "M" + Art.parcel.map { "\(dp($0.x)),\(dp($0.y))" }.joined(separator: " L") + "Z"
    let (l, r, t, b, a) = (Art.frame.minX, Art.frame.maxX, Art.frame.minY, Art.frame.maxY, Art.arm)
    let frame = [(l, t, a, a), (r, t, -a, a), (l, b, a, -a), (r, b, -a, -a)].map { x, y, dx, dy in
        "M\(dp(x)),\(dp(y + dy)) L\(dp(x)),\(dp(y)) L\(dp(x + dx)),\(dp(y))"
    }.joined()
    return """
    <?xml version="1.0" encoding="utf-8"?>
    <!-- Sinh bởi scripts/make-icon.swift: trang có bản đồ thửa, một thửa tô cam, khung quét. -->
    <vector xmlns:android="http://schemas.android.com/apk/res/android"
        xmlns:aapt="http://schemas.android.com/aapt"
        android:width="108dp" android:height="108dp"
        android:viewportWidth="108" android:viewportHeight="108">
        <path android:fillColor="#FFFFFF" android:pathData="\(pagePath)"/>
        <group>
            <clip-path android:pathData="\(pagePath)"/>
            <path android:strokeColor="#C6E2D0" android:strokeWidth="\(dpLen(Art.boundaryWidth))"
                android:strokeLineCap="round" android:strokeLineJoin="round" android:pathData="\(lines)"/>
        </group>
        <path android:pathData="\(parcel)">
            <aapt:attr name="android:fillColor">
                <gradient android:type="linear" android:startX="0" android:startY="\(dp(380))" android:endX="0"
                    android:endY="\(dp(652))" android:startColor="#FF9A00" android:endColor="#FF4E3A"/>
            </aapt:attr>
        </path>
        <path android:strokeColor="#FFFFFF" android:strokeWidth="\(dpLen(Art.frameWidth))"
            android:strokeLineCap="round" android:strokeLineJoin="round" android:pathData="\(frame)"/>
    </vector>

    """
}

func androidBackground() -> String {
    """
    <?xml version="1.0" encoding="utf-8"?>
    <!-- Sinh bởi scripts/make-icon.swift: nền xanh lá chuyển màu từ trên xuống. -->
    <vector xmlns:android="http://schemas.android.com/apk/res/android"
        xmlns:aapt="http://schemas.android.com/aapt"
        android:width="108dp" android:height="108dp"
        android:viewportWidth="108" android:viewportHeight="108">
        <path android:pathData="M0,0h108v108h-108z">
            <aapt:attr name="android:fillColor">
                <gradient android:type="linear" android:startX="0" android:startY="0" android:endX="0" android:endY="108"
                    android:startColor="#52D67A" android:endColor="#189856"/>
            </aapt:attr>
        </path>
    </vector>

    """
}

// MARK: - Ghi file

func write(_ data: Data, _ relative: String) {
    let url = root.appendingPathComponent(relative)
    try! data.write(to: url)
    print(relative)
}

let mac = "App/macOS/Assets.xcassets/AppIcon.appiconset"
for size in [16, 32, 64, 128, 256, 512, 1024] { write(png(macIcon(size)), "\(mac)/icon_\(size).png") }
let ios = "App/iOS/Assets.xcassets/AppIcon.appiconset"
write(png(iosIcon(.light)), "\(ios)/icon_1024.png")
write(png(iosIcon(.dark)), "\(ios)/icon_1024_dark.png")
write(png(iosIcon(.tinted)), "\(ios)/icon_1024_tinted.png")
write(ico([16, 24, 32, 48, 64, 128, 256]), "App/Windows/SmartDoc.App/Assets/SmartDoc.ico")
write(Data(androidForeground().utf8), "App/Android/app/src/main/res/drawable/ic_launcher_fg.xml")
write(Data(androidBackground().utf8), "App/Android/app/src/main/res/drawable/ic_launcher_bg.xml")
write(png(macIcon(128)), "site/assets/icon-128.png")
let christmas = "App/iOS/Assets.xcassets/AppIcon-GiangSinh.appiconset"
try! FileManager.default.createDirectory(at: root.appendingPathComponent(christmas), withIntermediateDirectories: true)
write(png(iosIcon(.light, season: .christmas)), "\(christmas)/icon_giang_sinh.png")
write(png(iosIcon(.dark, season: .christmas)), "\(christmas)/icon_giang_sinh_dark.png")
write(png(iosIcon(.tinted, season: .christmas)), "\(christmas)/icon_giang_sinh_tinted.png")
write(iosIconSet("icon_giang_sinh"), "\(christmas)/Contents.json")
let macChristmas = "App/macOS/Assets.xcassets/AppIcon-GiangSinh.appiconset"
try! FileManager.default.createDirectory(at: root.appendingPathComponent(macChristmas), withIntermediateDirectories: true)
for size in [16, 32, 64, 128, 256, 512, 1024] {
    write(png(macIcon(size, season: .christmas)), "\(macChristmas)/icon_giang_sinh_\(size).png")
}
write(macIconSet("icon_giang_sinh"), "\(macChristmas)/Contents.json")
let tet = "App/iOS/Assets.xcassets/AppIcon-Tet.appiconset"
try! FileManager.default.createDirectory(at: root.appendingPathComponent(tet), withIntermediateDirectories: true)
write(png(iosIcon(.light, season: .tet)), "\(tet)/icon_tet.png")
write(png(iosIcon(.dark, season: .tet)), "\(tet)/icon_tet_dark.png")
write(png(iosIcon(.tinted, season: .tet)), "\(tet)/icon_tet_tinted.png")
write(iosIconSet("icon_tet"), "\(tet)/Contents.json")
let macTet = "App/macOS/Assets.xcassets/AppIcon-Tet.appiconset"
try! FileManager.default.createDirectory(at: root.appendingPathComponent(macTet), withIntermediateDirectories: true)
for size in [16, 32, 64, 128, 256, 512, 1024] {
    write(png(macIcon(size, season: .tet)), "\(macTet)/icon_tet_\(size).png")
}
write(macIconSet("icon_tet"), "\(macTet)/Contents.json")
