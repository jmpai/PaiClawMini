"""
EncryptionManager — Optional encryption for PaiClawMini.

Disabled by default on Pi to save CPU cycles.
Install 'cryptography' package to enable: pip install paiclawmini[encryption]
"""

from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger("paiclawmini.security.encryption")


class EncryptionManager:
    """
    Handles encryption/decryption using Fernet (AES-128-CBC).

    Requires the 'cryptography' package (optional dependency).
    """

    def __init__(self, key_dir: str = "~/.paiclawmini/keys"):
        self.key_dir = Path(key_dir).expanduser()
        self.key_dir.mkdir(parents=True, exist_ok=True)
        self._fernet = None

    def _get_fernet(self):
        if self._fernet is None:
            try:
                from cryptography.fernet import Fernet
            except ImportError:
                raise RuntimeError(
                    "Encryption requires the 'cryptography' package. "
                    "Install with: pip install paiclawmini[encryption]"
                )
            key = self._load_or_create_key()
            self._fernet = Fernet(key)
        return self._fernet

    def _load_or_create_key(self) -> bytes:
        from cryptography.fernet import Fernet

        key_path = self.key_dir / "paiclawmini.key"
        if key_path.exists():
            return key_path.read_bytes()

        key = Fernet.generate_key()
        key_path.write_bytes(key)
        os.chmod(str(key_path), 0o600)
        logger.info("Generated new encryption key")
        return key

    def encrypt(self, data: str) -> str:
        return self._get_fernet().encrypt(data.encode()).decode()

    def decrypt(self, encrypted_data: str) -> str:
        return self._get_fernet().decrypt(encrypted_data.encode()).decode()

    def encrypt_file(self, source: str, dest: Optional[str] = None) -> str:
        source_path = Path(source).expanduser()
        dest_path = Path(dest).expanduser() if dest else source_path.with_suffix(source_path.suffix + ".enc")
        data = source_path.read_bytes()
        encrypted = self._get_fernet().encrypt(data)
        dest_path.write_bytes(encrypted)
        return str(dest_path)

    def decrypt_file(self, source: str, dest: Optional[str] = None) -> str:
        source_path = Path(source).expanduser()
        if dest:
            dest_path = Path(dest).expanduser()
        else:
            dest_path = source_path.with_name(source_path.name.replace(".enc", ""))
        data = source_path.read_bytes()
        decrypted = self._get_fernet().decrypt(data)
        dest_path.write_bytes(decrypted)
        return str(dest_path)
