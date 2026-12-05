"""Checks the kiosk profile kiosk.py would send, without an MDM server or Home Assistant. Run: python3 test_kiosk.py"""
import plistlib, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mdm"))
import kiosk

kiosk.icon = lambda: b"\x89PNG\r\n\x1a\n" + b"0" * 10   # no network in the test
types = lambda prof: [p["PayloadType"] for p in prof["PayloadContent"]]

# apps mode (iOS 12): restrictions only, so a hand-made home-screen clip keeps its dark status bar
assert types(kiosk.kiosk_profile("ylakerta", "apps")) == ["com.apple.applicationaccess"]
# webclip mode: restrictions, a full-screen clip with an icon, and a home screen layout
prof = kiosk.kiosk_profile("alakerta", "webclip")
clip = next(p for p in prof["PayloadContent"] if p["PayloadType"] == "com.apple.webClip.managed")
assert clip["FullScreen"] and clip["Icon"].startswith(b"\x89PNG") and clip["URL"].endswith("/local/panel-next/index.html")
assert "com.apple.homescreenlayout" in types(prof)
# the hide list keeps Safari and Settings, and never lists the one bundle id iOS rejects the whole profile for
restr = prof["PayloadContent"][0]["blacklistedAppBundleIDs"]
assert "com.apple.mobilesafari" not in restr and "com.apple.Preferences" not in restr
assert "com.apple.appleseed.FeedbackAssistant" not in restr and "com.apple.shortcuts" in restr
# the profile serialises to a plist the MDM can send
assert plistlib.loads(kiosk.command("InstallProfile", Payload=plistlib.dumps(prof)))["Command"]["RequestType"] == "InstallProfile"
print("kiosk profile ok")
