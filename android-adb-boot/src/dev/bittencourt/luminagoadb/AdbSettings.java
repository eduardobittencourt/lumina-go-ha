package dev.bittencourt.luminagoadb;

import android.content.ContentResolver;
import android.content.Context;
import android.provider.Settings;
import android.util.Log;

final class AdbSettings {
    static final String TAG = "LuminaGoAdbBoot";

    private AdbSettings() {}

    static void enable(Context context, String reason) {
        ContentResolver resolver = context.getContentResolver();
        try {
            Settings.Global.putInt(resolver, "adb_enabled", 1);
            Settings.Global.putInt(resolver, "adb_wifi_enabled", 1);
            Log.i(TAG, "Enabled adb_wifi_enabled=1 (" + reason + ")");
        } catch (SecurityException err) {
            Log.e(TAG, "WRITE_SECURE_SETTINGS permission not granted", err);
        }
    }
}
