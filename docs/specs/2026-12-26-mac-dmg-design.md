# Biddut Meter: macOS DMG, তারপর Android APK

## উদ্দেশ্য
Mac-এ app চালিয়ে দেখা। এরপর বাসার বিদ্যুৎ bill calculator হিসেবে APK।

## ধাপ ১: macOS
- একই Python codebase থেকে `Biddut Meter.app` ও `.dmg` (Apple Silicon)।
- Dashboard, budget alert, history, House calculator থাকবে।
- Mac-এ CPU/GPU watt হবে estimate।
- Windows-এর behavior বদলাবে না।
- Code signing/notarization নেই।

## ধাপ ২: Android APK (পরে)
- শুধু বাসার bill calculator: appliance, ঘণ্টা, June 2026 tariff (residential ও commercial), offline।

## Approaches (APK)
- Web screen + Android wrapper: SDK আছে, দ্রুত, ছোট app; native-এর মতো না-ও লাগতে পারে। **এটাই নেওয়া হলো** (প্রস্তাবিত, আপত্তি ওঠেনি)।
- Flutter: দেখতে ভালো, কিন্তু install নেই এবং কাজ বেশি।

## বাদ
PC app-এর data phone-এ দেখা, store-এ publish, website-এ download link।
