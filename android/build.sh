#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
: "${ANDROID_SDK_ROOT:?Set the Android SDK root}"
sdk="$ANDROID_SDK_ROOT/platforms/android-35/android.jar"
bt="$ANDROID_SDK_ROOT/build-tools/35.0.1"
mkdir -p build/classes build/dex
zxing_sha256=8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82
if [ ! -f build/zxing.jar ]; then
  curl -fsSL https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar -o build/zxing.jar
fi
# Stop if the downloaded library isn't exactly the published ZXing 3.5.3.
echo "$zxing_sha256  build/zxing.jar" | sha256sum -c - || { rm -f build/zxing.jar; exit 1; }
find app/src/main/java -name '*.java' > build/inputs.txt
javac --release 8 -proc:none -cp "$sdk:build/zxing.jar" -d build/classes @build/inputs.txt
"$bt/aapt2" compile --dir app/src/main/res -o build/resources.zip
# A release build takes its version from the tag (DROPBRIDGE_VERSION=1.2.3), so the in-app
# updater can compare versions. The code must match Updater.codeOf: 1.2.3 becomes 10203.
version_args=()
if [ -n "${DROPBRIDGE_VERSION:-}" ]; then
  if ! [[ "$DROPBRIDGE_VERSION" =~ ^([0-9]{1,4})\.([0-9]{1,2})\.([0-9]{1,2})$ ]]; then
    echo "DROPBRIDGE_VERSION must look like 1.2.3" >&2; exit 1
  fi
  code=$(( 10#${BASH_REMATCH[1]} * 10000 + 10#${BASH_REMATCH[2]} * 100 + 10#${BASH_REMATCH[3]} ))
  version_args=(--version-code "$code" --version-name "$DROPBRIDGE_VERSION" --replace-version)
fi
"$bt/aapt2" link -I "$sdk" --manifest app/src/main/AndroidManifest.xml ${version_args[@]+"${version_args[@]}"} -o build/resources.apk build/resources.zip
find build/classes -name '*.class' > build/classes.txt
"$bt/d8" --min-api 23 --lib "$sdk" --output build/dex @build/classes.txt build/zxing.jar
python3 - <<'PY'
import shutil, zipfile
shutil.copyfile('build/resources.apk', 'build/raw.apk')
with zipfile.ZipFile('build/raw.apk','a',zipfile.ZIP_DEFLATED) as z:
 z.write('build/dex/classes.dex','classes.dex')
PY
"$bt/zipalign" -f -p 4 build/raw.apk build/DropBridge-unsigned.apk
