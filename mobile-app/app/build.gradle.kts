plugins {
    id("com.android.application")
}

android {
    namespace = "com.huanghe.patrol"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.huanghe.patrol"
        minSdk = 24
        targetSdk = 34
        versionCode = 1
        versionName = "1.0"

        // 默认后端地址，留空则首次启动进入地址填写页；
        // 公网隧道地址每次重启会变，进入系统后长按页面即可修改，无需重新打包。
        buildConfigField("String", "DEFAULT_URL", "\"\"")
    }

    buildFeatures {
        buildConfig = true
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation("androidx.appcompat:appcompat:1.7.0")
    // 给webkit加上排除，剔除它自带的旧kotlin jdk8包
    implementation("androidx.webkit:webkit:1.11.0") {
        exclude(group = "org.jetbrains.kotlin", module = "kotlin-stdlib-jdk7")
        exclude(group = "org.jetbrains.kotlin", module = "kotlin-stdlib-jdk8")
    }
}

// 全局排除旧的jdk7/jdk8 stdlib包
configurations.all {
    exclude(group = "org.jetbrains.kotlin", module = "kotlin-stdlib-jdk7")
    exclude(group = "org.jetbrains.kotlin", module = "kotlin-stdlib-jdk8")
}
