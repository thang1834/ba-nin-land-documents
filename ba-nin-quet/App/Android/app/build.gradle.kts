import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

// Khóa ký phát hành: file .properties (storeFile, storePassword, keyAlias, keyPassword) ngoài git, chỉ tới bằng
// `banin.signing=<đường dẫn>` trong local.properties hoặc biến môi trường BANIN_QUET_SIGNING. Không có thì bản release chưa ký.
val localProps = Properties().apply { rootProject.file("local.properties").takeIf { it.exists() }?.inputStream()?.use(::load) }

// Cấu hình địa bàn đóng vào APK: `banin.diaBan=<thư mục gốc Bá Nin có scripts/ và data/>` (hoặc biến BANIN_DIA_BAN) → lúc dựng chạy
// `python -X utf8 <gốc>/scripts/xuat_dia_ban_app.py --goc <gốc> --ra build/generated/diaBan/dia_ban/dia_ban.json`. Không khai thì APK
// không kèm cấu hình (app lấy từ máy chủ trung tâm khi ghép nối). Python: `banin.python` (mặc định `python`).
val diaBanDir = layout.buildDirectory.dir("generated/diaBan").get().asFile
val diaBanRoot: String? = localProps.getProperty("banin.diaBan") ?: System.getenv("BANIN_DIA_BAN")
val xuatDiaBan by tasks.registering(Exec::class) {
    val root = diaBanRoot
    onlyIf { root != null }
    val out = File(diaBanDir, "dia_ban/dia_ban.json")
    outputs.file(out)
    outputs.upToDateWhen { false }      // cấu hình Bá Nin đổi ngoài Gradle: xuất lại mỗi lần dựng
    doFirst { out.parentFile.mkdirs() }
    if (root != null) commandLine(localProps.getProperty("banin.python") ?: "python", "-X", "utf8", "$root/scripts/xuat_dia_ban_app.py",
        "--goc", root, "--ra", out.absolutePath)
}
tasks.named("preBuild") { dependsOn(xuatDiaBan) }

// Đăng nhập máy chủ trung tâm bằng Google: `banin.googleServerClientId` (client Web) và `banin.trungTamUrl` lấy ở local.properties, không có
// thì gradle.properties. Client ID trống → app ẩn nút Google (chỉ còn ghép bằng mã QR).
fun baninProp(name: String): String = (localProps.getProperty(name) ?: providers.gradleProperty(name).orNull ?: "").trim()

// "lớn.nhỏ.vá" → mã bản lớn × 10000 + nhỏ × 100 + vá (0.2.0 → 200): số bản tăng thì mã bản tăng. Sai dạng thì dừng dựng.
fun maBan(ten: String): Int {
    val so = ten.split(".").map { it.toIntOrNull() }
    require(so.size == 3 && so.all { it != null && it in 0..99 }) { "Số bản phải dạng lớn.nhỏ.vá, mỗi số 0–99: $ten" }
    return so[0]!! * 10000 + so[1]!! * 100 + so[2]!!
}

val signingProps: Properties? = run {
    val path = localProps.getProperty("banin.signing") ?: System.getenv("BANIN_QUET_SIGNING")
    path?.let(::file)?.takeIf { it.exists() }?.let { f -> Properties().apply { f.inputStream().use(::load) } }
}

android {
    namespace = "com.stephhoang.smartdoc"
    compileSdk = 37

    defaultConfig {
        applicationId = "com.stephhoang.smartdoc.phone"
        minSdk = 26
        targetSdk = 36
        // Số bản ghi MỘT nơi: dòng versionName dưới đây (script phát hành của máy chủ trung tâm đọc đúng dòng này làm số bản).
        // Mỗi bản phát hành chỉ tăng số đó; versionCode tính theo nó nên luôn tăng cùng — Android mới cho cài đè.
        versionName = "0.2.0"
        versionCode = maBan(versionName!!)
        buildConfigField("String", "GOOGLE_SERVER_CLIENT_ID", "\"${baninProp("banin.googleServerClientId")}\"")
        buildConfigField("String", "TRUNG_TAM_URL", "\"${baninProp("banin.trungTamUrl")}\"")
    }

    signingConfigs {
        signingProps?.let { p ->
            create("release") {
                storeFile = file(p.getProperty("storeFile"))
                storePassword = p.getProperty("storePassword")
                keyAlias = p.getProperty("keyAlias")
                keyPassword = p.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfigs.findByName("release")?.let { signingConfig = it }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging {
        resources.excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }

    // Mẫu đơn (docx) và bảng mã loại đất dùng chung với lõi Swift: một nguồn, sửa mẫu là cả ba app đổi theo.
    // Cấu hình địa bàn của Bá Nin (trang Quản trị) xuất lúc dựng vào build/generated/diaBan (task xuatDiaBan).
    sourceSets {
        getByName("main") {
            assets.srcDirs("src/main/assets", "../../../Packages/SmartDocCore/Sources/SmartDocCore/Resources", diaBanDir)
        }
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.exifinterface)
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.ui.tooling.preview)
    implementation(libs.compose.material3)
    implementation(libs.compose.material.icons)
    debugImplementation(libs.compose.ui.tooling)
    implementation(libs.camera.core)
    implementation(libs.camera.camera2)
    implementation(libs.camera.lifecycle)
    implementation(libs.camera.view)
    implementation(libs.mlkit.text)
    implementation(libs.mlkit.barcode)
    implementation(libs.okhttp)
    implementation(libs.play.services.auth)
    implementation(libs.credentials)
    implementation(libs.credentials.play.services.auth)
    implementation(libs.googleid)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.kotlinx.serialization.json)

    testImplementation(libs.junit)
    testImplementation(libs.okhttp.mockwebserver)
    testImplementation(libs.okhttp.tls)
}
