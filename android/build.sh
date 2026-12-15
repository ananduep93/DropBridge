#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
: "${ANDROID_SDK_ROOT:?Set the Android SDK root}"
sdk="$ANDROID_SDK_ROOT/platforms/android-35/android.jar"
bt="$ANDROID_SDK_ROOT/build-tools/35.0.1"
mkdir -p build/classes build/dex
if [ ! -f build/zxing.jar ]; then
  curl -fsSL https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar -o build/zxing.jar
fi
find app/src/main/java -name '*.java' > build/inputs.txt
javac --release 8 -proc:none -cp "$sdk:build/zxing.jar" -d build/classes @build/inputs.txt
"$bt/aapt2" compile --dir app/src/main/res -o build/resources.zip
"$bt/aapt2" link -I "$sdk" --manifest app/src/main/AndroidManifest.xml -o build/resources.apk build/resources.zip
find build/classes -name '*.class' > build/classes.txt
"$bt/d8" --min-api 23 --lib "$sdk" --output build/dex @build/classes.txt build/zxing.jar
python3 - <<'PY'
import shutil, zipfile
shutil.copyfile('build/resources.apk', 'build/raw.apk')
with zipfile.ZipFile('build/raw.apk','a',zipfile.ZIP_DEFLATED) as z:
 z.write('build/dex/classes.dex','classes.dex')
PY
"$bt/zipalign" -f -p 4 build/raw.apk build/DropBridge-unsigned.apk
