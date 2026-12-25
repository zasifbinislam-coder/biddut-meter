#!/bin/sh
# Builds android/build/BiddutBill-<version>.apk without Gradle.
# Needs JDK 17 (JAVA_HOME) and the Android SDK (ANDROID_HOME).
set -eu
cd "$(dirname "$0")"
SDK="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
export JAVA_HOME="${JAVA_HOME:-$HOME/.local/jdk-17/Contents/Home}"
export PATH="$JAVA_HOME/bin:$PATH"
BT="$SDK/build-tools/36.0.0"
JAR="$SDK/platforms/android-36/android.jar"
VERSION=1.0.0
# The debug key: fine for your own phone, not for publishing
KEY="${KEYSTORE:-$HOME/.android/debug.keystore}"

rm -rf build
mkdir -p build/classes build/dex
"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" link -I "$JAR" --manifest AndroidManifest.xml -A assets \
    --min-sdk-version 24 --target-sdk-version 36 \
    --version-code 1 --version-name "$VERSION" -o build/base.apk build/res.zip
javac --release 8 -Xlint:-options -cp "$JAR" -d build/classes java/com/zasifbinislam/biddutmeter/*.java
"$BT/d8" --release --min-api 24 --lib "$JAR" --output build/dex build/classes/com/zasifbinislam/biddutmeter/*.class
(cd build/dex && zip -q ../base.apk classes.dex)
"$BT/zipalign" -f 4 build/base.apk build/aligned.apk
"$BT/apksigner" sign --ks "$KEY" --ks-pass pass:android --ks-key-alias androiddebugkey \
    --out "build/BiddutBill-$VERSION.apk" build/aligned.apk
"$BT/apksigner" verify "build/BiddutBill-$VERSION.apk"
echo "Built android/build/BiddutBill-$VERSION.apk"
