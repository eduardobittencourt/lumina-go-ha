#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}"
BT="$SDK/build-tools/34.0.0"
JAR="$SDK/platforms/android-34/android.jar"
OUT_DIR="${OUT_DIR:-$SCRIPT_DIR/build}"
KEYSTORE="${KEYSTORE:-$OUT_DIR/adbboot.keystore}"
KS_PASS="${KS_PASS:-luminaadbboot}"

rm -rf "$OUT_DIR/classes" "$OUT_DIR/dex"
mkdir -p "$OUT_DIR/classes" "$OUT_DIR/dex"

"$BT/aapt2" link \
  -o "$OUT_DIR/base.apk" \
  --manifest "$SCRIPT_DIR/AndroidManifest.xml" \
  -I "$JAR" \
  --min-sdk-version 30 \
  --target-sdk-version 34 \
  --version-code 1 \
  --version-name 1.0.0

javac -source 11 -target 11 -classpath "$JAR" -d "$OUT_DIR/classes" \
  $(find "$SCRIPT_DIR/src" -name '*.java')

"$BT/d8" --lib "$JAR" --release --min-api 30 --output "$OUT_DIR/dex" \
  $(find "$OUT_DIR/classes" -name '*.class')

cp "$OUT_DIR/base.apk" "$OUT_DIR/unsigned.apk"
(cd "$OUT_DIR/dex" && zip -q -j "$OUT_DIR/unsigned.apk" classes.dex)

"$BT/zipalign" -f 4 "$OUT_DIR/unsigned.apk" "$OUT_DIR/aligned.apk"

if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -keystore "$KEYSTORE" \
    -storepass "$KS_PASS" -keypass "$KS_PASS" \
    -alias adbboot -keyalg RSA -keysize 2048 -validity 36500 \
    -dname "CN=Lumina Go ADB Boot" >/dev/null 2>&1
fi

"$BT/apksigner" sign \
  --ks "$KEYSTORE" --ks-pass "pass:$KS_PASS" --key-pass "pass:$KS_PASS" \
  --out "$OUT_DIR/lumina-adb-boot.apk" "$OUT_DIR/aligned.apk"

"$BT/apksigner" verify "$OUT_DIR/lumina-adb-boot.apk"
ls -lh "$OUT_DIR/lumina-adb-boot.apk"
