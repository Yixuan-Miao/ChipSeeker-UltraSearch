"""Optional membership-card support. Never store an invitation or print it."""

import getpass
import hashlib
import os
import re
import secrets
import sys
import time


CODE = re.compile(r"CS1(?:-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{4}){7}")


def read_code(image):
    if not image:
        code = getpass.getpass("Card code: ") if sys.stdin.isatty() else sys.stdin.readline(128)
        code = code.strip().upper()
        if not CODE.fullmatch(code):
            raise ValueError("Invalid card format. Use the original image or private stdin.")
        return code
    try:
        import zxingcpp
        from PIL import Image
    except ImportError:
        raise ValueError("Image activation needs zxing-cpp>=2.2 and Pillow>=10. Or use private stdin.") from None
    try:
        with Image.open(image) as source:
            if source.width * source.height > 20_000_000:
                raise ValueError("Use an original ChipSeeker membership card, not a large scan.")
            codes = {qr.text for qr in zxingcpp.read_barcodes(source.convert("RGB"), formats=zxingcpp.BarcodeFormat.QRCode)
                     if CODE.fullmatch(qr.text)}
    except (OSError, Image.DecompressionBombError):
        raise ValueError("Cannot open the card. Use the original image or private stdin.") from None
    if len(codes) != 1:
        raise ValueError("Expected exactly one ChipSeeker card. Use the original PNG or private stdin.")
    return codes.pop()


def _private_key(directory, key_id, create=False):
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    except ImportError:
        raise ValueError("Card authentication needs cryptography>=43 in this Python environment.") from None
    if not re.fullmatch("[a-f0-9]{64}", key_id):
        raise ValueError("Invalid device key identifier.")
    path = directory / ("device-" + key_id + ".key")
    if create:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as out:
                out.write(os.urandom(32))
    try:
        return Ed25519PrivateKey.from_private_bytes(path.read_bytes())
    except (ValueError, OSError):
        raise ValueError("Device key unavailable. Request another slot or use email login.") from None


def headers(directory, config, method, path, body):
    key = _private_key(directory, config["key_id"])
    device = config["device_id"]
    stamp, nonce = str(int(time.time())), secrets.token_hex(16)
    digest = hashlib.sha256(body or b"").hexdigest()
    message = "\n".join(("ChipSeeker/v1", device, method.upper(), path, digest, stamp, nonce))
    signature = key.sign(message.encode()).hex()
    result = {"X-ChipSeeker-Proof": f"{stamp}.{nonce}.{signature}"}
    if device != "activate":
        result["Authorization"] = "Card " + device
    return result


def activate(args, config_path, saved, request):
    base = args.base_url.rstrip("/")
    if base != "https://chipseeker.online" and not re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}", base):
        raise ValueError("Use https://chipseeker.online for card activation.")
    if os.environ.get("CHIPSEEKER_API_KEY") or os.environ.get("CHIPSEEKER_BASE_URL", base).rstrip("/") != base:
        raise ValueError("Resolve existing ChipSeeker environment overrides before activating a card.")
    code = read_code(args.image)
    key_id = hashlib.sha256((base + "\n" + code).encode()).hexdigest()
    if not args.replace and (saved.get("api_key") or (saved.get("device_id") and saved.get("key_id") != key_id)):
        raise ValueError("A different account or credential is configured. Confirm before using --replace.")
    # Persist the random device key before the request so retries cannot spend another slot.
    key = _private_key(config_path.parent, key_id, create=True)
    pending = {"base_url": base, "device_id": "activate", "key_id": key_id}
    result = request("POST", "/api/v1/auth/activate-card", device_auth=pending, base_url=base,
                     payload={"code": code, "public_key": key.public_key().public_bytes_raw().hex()})
    if not re.fullmatch("[a-f0-9]{32}", str(result.get("device", ""))):
        raise ValueError("Invalid activation response. Retry with the same card.")
    pending["device_id"] = result["device"]
    account = request("GET", "/api/v1/quota", device_auth=pending, base_url=base)
    if not account.get("email") or not isinstance(account.get("quota"), dict):
        raise ValueError("Account check failed. Retry with the same card.")
    pending["email"] = account["email"]
    return pending, {"ok": True, "reused": bool(result.get("reused")), "email": account["email"],
                     "membership": account.get("membership"), "quota": account["quota"]}
