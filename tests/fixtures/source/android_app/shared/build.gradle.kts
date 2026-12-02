kotlin {
    sourceSets {
        commonMain.dependencies {
            implementation("io.ktor:ktor-client-core:3.0.0")
        }
        commonTest.dependencies {
            implementation("org.jetbrains.kotlin:kotlin-test:2.0.21")
        }
        iosMain.dependencies {
            implementation("com.revenuecat.purchases:purchases-kmp-core:1.2.0")
        }
        val jvmMain by getting {
            dependencies {
                implementation("com.mixpanel.android:mixpanel-android:7.5.2")
            }
        }
    }
}
