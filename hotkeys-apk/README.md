# Network Hotkeys – Android app

Capacitor wrapper around `../hotkeys-mobile/index.html` (copied to `www/`).

Install: copy `../dist/NetworkHotkeys-debug.apk` to the tablet, open it, allow "install unknown apps".

Rebuild (needs JDK 17+, Android SDK 34):
```bash
cd hotkeys-apk && npm install
cp ../hotkeys-mobile/index.html www/index.html
npx cap sync android && cd android && ./gradlew assembleDebug
```
Output: `android/app/build/outputs/apk/debug/app-debug.apk` (debug-signed, for sideloading).
