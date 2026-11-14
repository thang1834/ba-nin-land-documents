import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

// Khóa ký phát hành: file .properties (storeFile, storePassword, keyAlias, keyPassword) ngoài git, chỉ tới bằng
// `banin.signing=<đường dẫn>` trong local.properties hoặc biến môi trường BANIN_QUET_SIGNING. Không có thì bản release chưa ký.
val signingProps: Properties? = run {
    val local = Properties().apply { rootProject.file("local.properties").takeIf { it.exists() }?.inputStream()?.use(::load) }
    val path = local.getProperty("banin.signing") ?: System.getenv("BANIN_QUET_SIGNING")
    path?.let(::file)?.takeIf { it.exists() }?.let { f -> Properties().apply { f.inputStream().use(::load) } }
}

android {
    namespace = "com.stephhoang.smartdoc"
    compileSdk = 37

    defaultConfig {
        applicationId = "com.stephhoang.smartdoc.phone"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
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
    sourceSets {
        getByName("main") {
            assets.srcDirs("src/main/assets", "../../../Packages/SmartDocCore/Sources/SmartDocCore/Resources")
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
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.kotlinx.serialization.json)

    testImplementation(libs.junit)
    testImplementation(libs.okhttp.mockwebserver)
    testImplementation(libs.okhttp.tls)
}
