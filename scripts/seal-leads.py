#!/usr/bin/env python3
"""Seal the lead lists: _private/leads-*.js (plain, never committed) -> leads.vault.json (AES-256-GCM, public).

The page asks for the passphrase and decrypts in the browser, so the public site and the public repo
only ever hold the encrypted file. Passphrase: $DIALER_PASSPHRASE or ~/.config/dad-sites/dialer-passphrase.
Run after sync-from-sheets.py (it calls this automatically) or by hand:  python3 scripts/seal-leads.py
"""
import base64, gzip, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

ROOT = Path(__file__).resolve().parent.parent
PRIV = ROOT / "_private"
ITER = 600_000
ORDER = ["pizza", "nail-salons", "hair", "barber", "lashes", "roofers", "plumbers", "hvac", "electricians", "handyman",
         "painters", "deck-builders", "welders", "cnc-shops", "pet-services", "home-services", "food-makers"]

def passphrase() -> str:
    p = os.environ.get("DIALER_PASSPHRASE") or ""
    f = Path.home() / ".config/dad-sites/dialer-passphrase"
    if not p and f.exists(): p = f.read_text().strip()
    if len(p) < 12: sys.exit("No passphrase: set DIALER_PASSPHRASE or put it in ~/.config/dad-sites/dialer-passphrase")
    return p

def salt() -> bytes:  # stays the same between runs so "remember this device" keeps working after a re-sync
    f = PRIV / "vault-salt"
    if not f.exists(): f.write_bytes(os.urandom(16))
    return f.read_bytes()

def main() -> int:
    leads = {}
    for f in sorted(PRIV.glob("leads-*.js")):
        m = re.search(r"window\.LEADS\[\s*['\"]([\w-]+)['\"]\s*\]\s*=\s*(\[.*\])\s*;", f.read_text(encoding="utf-8"), re.S)
        if m: leads[m.group(1)] = json.loads(m.group(2))
    if not leads: sys.exit("No lead files in _private/ (leads-*.js)")
    s = salt()
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=s, iterations=ITER).derive(passphrase().encode())
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, gzip.compress(json.dumps(leads, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0), None)
    b64 = lambda b: base64.b64encode(b).decode()
    (ROOT / "leads.vault.json").write_text(json.dumps({"v": 1, "z": "gzip", "kdf": "PBKDF2-SHA256", "iter": ITER, "salt": b64(s), "iv": b64(iv), "ct": b64(ct)}) + "\n")
    cats = sorted(({"id": k, "count": len(v)} for k, v in leads.items()), key=lambda c: ORDER.index(c["id"]) if c["id"] in ORDER else 999)
    (ROOT / "leads-manifest.json").write_text(json.dumps({"lastUpdated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "vault": "leads.vault.json", "categories": cats}, indent=2) + "\n")
    print(f"sealed {sum(c['count'] for c in cats)} leads in {len(cats)} lists -> leads.vault.json")
    return 0

if __name__ == "__main__":
    sys.exit(main())
