"""Verify publisher-signed Video Rip Studio release records.

Does not download or execute installers.
"""
import json
import re
from nacl.signing import VerifyKey
from nacl.exceptions import BadSignatureError

TRUSTED_PUBLIC_KEY = "54a4d3b06010f6403450dd42e0bd7d1a8a5d608fb2651c85f1f366ac55c314ab"

class ReleaseSignatureError(ValueError):
    pass

def _no_duplicates(pairs):
    result = {}
    for key, val in pairs:
        if key in result:
            raise ReleaseSignatureError("Tekrarlanan imza alanı")
        result[key] = val
    return result

def verify_release(public_key_hex, manifest_bytes, signature_hex, *,
                   version, name, sha256, size):
    try:
        if not isinstance(public_key_hex, str) or not re.fullmatch(r"[0-9a-f]{64}", public_key_hex):
            raise ReleaseSignatureError("Açık anahtar geçersiz")
        if type(manifest_bytes) is not bytes or len(manifest_bytes) > 16384:
            raise ReleaseSignatureError("Manifest boyutu geçersiz")
        if not isinstance(signature_hex, str) or not re.fullmatch(r"[0-9a-f]{128}", signature_hex.strip()):
            raise ReleaseSignatureError("İmza biçimi geçersiz")
        VerifyKey(bytes.fromhex(public_key_hex)).verify(manifest_bytes, bytes.fromhex(signature_hex.strip()))
        record = json.loads(manifest_bytes.decode("ascii"), object_pairs_hook=_no_duplicates)
    except (ValueError, UnicodeError, TypeError, BadSignatureError) as exc:
        raise ReleaseSignatureError("Sürüm imzası doğrulanamadı") from exc
    if (not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version)
            or not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256)
            or type(size) is not int or not 0 < size <= 2*1024**3):
        raise ReleaseSignatureError("Kurulum bilgileri geçersiz")
    expected = dict(schema=1, app="VideoRipStudio", version=version, tag="v"+version,
                    name=name, sha256=sha256, size=size)
    if (record != expected or type(record.get("schema")) is not int
            or type(record.get("size")) is not int
            or name != f"VideoRipStudio-Setup-{version}.exe"):
        raise ReleaseSignatureError("İmzalı kurulum bilgileri eşleşmiyor")
    return True
