package com.example.app

import com.google.android.gms.ads.MobileAds
import com.google.android.gms.ads.RequestConfiguration

class App {
    fun setup() {
        // setTagForChildDirectedTreatment(false) is only a comment here
        val config = RequestConfiguration.Builder()
            .setTagForChildDirectedTreatment(RequestConfiguration.TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE)
            .setMaxAdContentRating(RequestConfiguration.MAX_AD_CONTENT_RATING_G)
            .build()
        MobileAds.setRequestConfiguration(config)
    }
}
