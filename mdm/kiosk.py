#!/usr/bin/env python3
"""Turn an enrolled, supervised wall iPad into a panel-only device through NanoMDM (no taps on the iPad).

usage: kiosk.py --udid <UDID> --floor ylakerta|alakerta --mode safari|webclip|apps [--dry-run]
env:   MDM_URL (default https://mdm.home.arpa), NANOMDM_API_KEY
Sends, in order:
  1. Settings: DeviceName "iPad Yläkerta"/"iPad Alakerta" (the bridge maps HA sensors by this name)
  2. InstallProfile "Koti paneeli": restrictions that hide every built-in app except Safari/Settings, no app
     installs, no Game Center/iTunes/Books stores; plus, by mode,
       safari:  Single App Mode (App Lock) to Safari, auto-lock off. Safari reopens the panel after any restart.
       webclip: full-screen "Koti" web clip, home screen with only that icon in the dock. No auto-relaunch.
       apps:    app hiding only. For iOS 12, which shows a light status bar over an MDM web clip and honours the page's
                black-translucent only on a clip made in Safari (Share > Add to Home Screen), so that clip is made by hand.
iOS 12 cannot delete built-in apps; hiding is the most MDM can do. Remove the profile (RemoveProfile
koti.mdm.kiosk) to undo everything; nothing here is irreversible.
"""
import argparse
import base64
import os
import plistlib
import ssl
import urllib.request
import uuid

HA = "http://homeassistant.local:8123"
PANEL = {"ylakerta": "/local/panel/index.html", "alakerta": "/local/panel-next/index.html"}
NAME = {"ylakerta": "iPad Yläkerta", "alakerta": "iPad Alakerta"}
# Built-in iPad apps on iOS 12 (and the ones that came with later iPadOS, harmless if absent).
HIDE = [
    "com.apple.AppStore", "com.apple.mobilecal", "com.apple.mobilenotes", "com.apple.reminders", "com.apple.Maps",
    "com.apple.mobiletimer", "com.apple.mobileslideshow", "com.apple.camera", "com.apple.facetime",
    "com.apple.MobileSMS", "com.apple.mobilemail", "com.apple.Music", "com.apple.tv", "com.apple.videos",
    "com.apple.iBooks", "com.apple.podcasts", "com.apple.news", "com.apple.MobileAddressBook",
    "com.apple.DocumentsApp", "com.apple.mobileme.fmip1", "com.apple.findmy", "com.apple.Home", "com.apple.tips",
    "com.apple.measure", "com.apple.stocks", "com.apple.VoiceMemos", "com.apple.iCloudDriveApp",
    "com.apple.gamecenter", "com.apple.shortcuts", "com.apple.freeform", "com.apple.weather",
    "com.apple.Magnifier", "com.apple.Translate", "com.apple.journal", "com.apple.Passwords",
    # Visible on iPadOS 17.7 (Alakerta, listed over USB with `ideviceinstaller list --system`):
    # (com.apple.appleseed.FeedbackAssistant is also there, but iOS rejects the whole profile if it is listed.)
    "com.apple.Photo-Booth", "com.apple.Health", "com.apple.MobileStore", "com.apple.PreviewShell",
]
ICON = HA + "/static/icons/favicon-apple-180x180.png"  # HA's own app icon; without Icon the web clip is blank


def icon():
    with urllib.request.urlopen(ICON, timeout=10) as r:
        data = r.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "icon is not a PNG"
    return data


def uid():
    return str(uuid.uuid4()).upper()


def kiosk_profile(floor, mode):
    restr = {
        "PayloadType": "com.apple.applicationaccess",
        "PayloadIdentifier": "koti.mdm.kiosk.restrictions",
        "PayloadUUID": uid(),
        "PayloadVersion": 1,
        "blacklistedAppBundleIDs": HIDE,
        "allowAppInstallation": False,
        "allowUIAppInstallation": False,
        "allowAppRemoval": False,
        "allowGameCenter": False,
        "allowiTunes": False,
        "allowBookstore": False,
        "allowNews": False,
        "allowPodcasts": False,
        "allowAutomaticAppDownloads": False,
    }
    payloads = [restr]
    url = HA + PANEL[floor]
    if mode == "apps":
        pass
    elif mode == "safari":
        payloads.append({
            "PayloadType": "com.apple.app.lock",
            "PayloadIdentifier": "koti.mdm.kiosk.applock",
            "PayloadUUID": uid(),
            "PayloadVersion": 1,
            "App": {"Identifier": "com.apple.mobilesafari", "Options": {"DisableAutoLock": True}},
        })
    else:
        payloads.append({
            "PayloadType": "com.apple.webClip.managed",
            "PayloadIdentifier": "koti.mdm.kiosk.webclip",
            "PayloadUUID": uid(),
            "PayloadVersion": 1,
            "Label": "Koti",
            "URL": url,
            "FullScreen": True,
            "IsRemovable": False,
            "Precomposed": True,
            "Icon": icon(),
        })
        payloads.append({
            "PayloadType": "com.apple.homescreenlayout",
            "PayloadIdentifier": "koti.mdm.kiosk.layout",
            "PayloadUUID": uid(),
            "PayloadVersion": 1,
            "Dock": [{"Type": "WebClip", "URL": url}],
            "Pages": [[{"Type": "Application", "BundleID": "com.apple.mobilesafari"},
                       {"Type": "Application", "BundleID": "com.apple.Preferences"}]],
        })
    return {
        "PayloadType": "Configuration",
        "PayloadIdentifier": "koti.mdm.kiosk",
        "PayloadUUID": uid(),
        "PayloadVersion": 1,
        "PayloadDisplayName": "Koti paneeli",
        "PayloadOrganization": "Koti",
        "PayloadContent": payloads,
    }


def command(request_type, **fields):
    cmd = {"RequestType": request_type}
    cmd.update(fields)
    return plistlib.dumps({"Command": cmd, "CommandUUID": uid()})


def enqueue(udid, body, dry):
    if dry:
        print(plistlib.loads(body)["Command"]["RequestType"], len(body), "bytes (dry run)")
        return
    url = os.environ.get("MDM_URL", "https://mdm.home.arpa") + "/v1/enqueue/" + udid
    auth = base64.b64encode(("nanomdm:" + os.environ["NANOMDM_API_KEY"]).encode()).decode()
    req = urllib.request.Request(url, data=body, method="PUT", headers={"Authorization": "Basic " + auth})
    ctx = ssl._create_unverified_context()  # Caddy's internal CA; LAN only
    with urllib.request.urlopen(req, context=ctx, timeout=15) as r:
        print(r.status, r.read()[:300].decode(errors="replace"))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--udid", required=True)
    a.add_argument("--floor", required=True, choices=list(PANEL))
    a.add_argument("--mode", required=True, choices=["safari", "webclip", "apps"])
    a.add_argument("--dry-run", action="store_true")
    o = a.parse_args()
    enqueue(o.udid, command("Settings", Settings=[{"Item": "DeviceName", "DeviceName": NAME[o.floor]}]), o.dry_run)
    prof = plistlib.dumps(kiosk_profile(o.floor, o.mode))
    enqueue(o.udid, command("InstallProfile", Payload=prof), o.dry_run)


if __name__ == "__main__":
    main()
