plugins {
    alias(libs.plugins.android.application)
}

android {
    namespace = "com.example.app"
    defaultConfig {
        applicationId = "com.example.app"
        versionName = "2.3.1"
    }
}

val sentryVersion = "7.14.0"

dependencies {
    implementation(platform(libs.firebase.bom))
    implementation(libs.bundles.firebase)
    implementation(libs.appsflyer)
    implementation("com.google.android.gms:play-services-ads:23.4.0")
    implementation("io.sentry:sentry-android:$sentryVersion")
    implementation("com.squareup.okhttp3:okhttp:${okhttpVersion}")
    "playImplementation"("com.android.billingclient:billing:7.1.1")
    playImplementation("com.revenuecat.purchases:purchases:8.8.0")
    debugImplementation("com.squareup.leakcanary:leakcanary-android:2.14")
    testImplementation(libs.junit)
    kapt("com.google.dagger:dagger-compiler:2.52")
    // implementation("com.facebook.android:facebook-android-sdk:17.0.0")
    if (project.hasProperty("withTelemetry")) {
        implementation("com.onesignal:OneSignal:5.1.0")
    }
    implementation(fileTree(mapOf("dir" to "libs", "include" to listOf("*.aar"))))
    implementation(project(":shared"))
}
