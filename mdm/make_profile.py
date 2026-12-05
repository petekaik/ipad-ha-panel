#!/usr/bin/env python3
"""Build the wall-iPad enrollment profile (unsigned .mobileconfig) from the live MDM setup.

usage: make_profile.py --env /srv/mdm/.env --wifi wifi.env --topic <push topic>
                       --root caddy/data/caddy/pki/authorities/local/root.crt --out enroll.mobileconfig
Payloads: Caddy root CA (TLS trust), SCEP (device identity), MDM, Wi-Fi (so an erased iPad rejoins by itself).
The output holds the SCEP challenge and the Wi-Fi password: keep it mode 600 next to the .env, never in git.
"""
import argparse
import os
import plistlib
import re
import ssl
import uuid


def read_env(path):
    out = {}
    for line in open(path):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def pem_to_der(path):
    pem = open(path).read()
    m = re.search(r"-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----", pem, re.S)
    return ssl.PEM_cert_to_DER_cert(m.group(0))


def uid():
    return str(uuid.uuid4()).upper()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--env", required=True)
    a.add_argument("--wifi", required=True)
    a.add_argument("--topic", required=True)
    a.add_argument("--root", required=True)
    a.add_argument("--out", required=True)
    o = a.parse_args()
    env, wifi = read_env(o.env), read_env(o.wifi)
    host = env["MDM_IPV4"]
    root_id, scep_id, mdm_id, wifi_id = uid(), uid(), uid(), uid()
    payloads = [
        {
            "PayloadType": "com.apple.security.root",
            "PayloadIdentifier": "koti.mdm.rootca",
            "PayloadUUID": root_id,
            "PayloadVersion": 1,
            "PayloadDisplayName": "Koti MDM CA",
            "PayloadContent": pem_to_der(o.root),
        },
        {
            "PayloadType": "com.apple.security.scep",
            "PayloadIdentifier": "koti.mdm.scep",
            "PayloadUUID": scep_id,
            "PayloadVersion": 1,
            "PayloadDisplayName": "Koti MDM identity",
            "PayloadContent": {
                "URL": f"https://{host}/scep",
                "Challenge": env["SCEP_CHALLENGE"],
                "Keysize": 2048,
                "Key Type": "RSA",
                "Key Usage": 5,
                "Subject": [[["CN", "Koti MDM iPad"]]],
            },
        },
        {
            "PayloadType": "com.apple.mdm",
            "PayloadIdentifier": "koti.mdm.mdm",
            "PayloadUUID": mdm_id,
            "PayloadVersion": 1,
            "PayloadDisplayName": "Koti MDM",
            "ServerURL": f"https://{host}/mdm",
            "CheckInURL": f"https://{host}/mdm",
            "Topic": o.topic,
            "IdentityCertificateUUID": scep_id,
            "SignMessage": True,
            "AccessRights": 8191,
            "CheckOutWhenRemoved": True,
        },
        {
            "PayloadType": "com.apple.wifi.managed",
            "PayloadIdentifier": "koti.mdm.wifi",
            "PayloadUUID": wifi_id,
            "PayloadVersion": 1,
            "PayloadDisplayName": "Wi-Fi " + wifi["WIFI_SSID"],
            "SSID_STR": wifi["WIFI_SSID"],
            "EncryptionType": "WPA",
            "Password": wifi["WIFI_PASS"],
            "AutoJoin": True,
            "HIDDEN_NETWORK": False,
        },
    ]
    profile = {
        "PayloadType": "Configuration",
        "PayloadIdentifier": "koti.mdm.enroll",
        "PayloadUUID": uid(),
        "PayloadVersion": 1,
        "PayloadDisplayName": "Koti seinä-iPad",
        "PayloadOrganization": "Koti",
        "PayloadRemovalDisallowed": False,
        "PayloadContent": payloads,
    }
    fd = os.open(o.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        plistlib.dump(profile, f)
    print("wrote", o.out, "for", host, "topic", o.topic[:30] + "…")


if __name__ == "__main__":
    main()
