"""Create a Video Rip Studio Ed25519 publisher key locally.

NEVER commit release.key or print the private seed. Existing keys cannot be overwritten.
"""
import argparse
from pathlib import Path
from nacl.signing import SigningKey

def create_key(destination):
    path = Path(destination).expanduser().absolute()
    path.parent.mkdir(parents=True, exist_ok=True)
    signer = SigningKey.generate()
    with path.open("x", encoding="ascii") as stream:
        stream.write(signer.encode().hex() + "\n")
    return signer.verify_key.encode().hex()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--key-file", required=True)
    args = parser.parse_args()
    print("VIDEO RIP STUDIO PUBLIC KEY:")
    print(create_key(args.key_file))
    print("Private key remains on this computer. Never upload release.key.")
