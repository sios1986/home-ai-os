"""Encrypted-at-rest secrets store backed by Fernet symmetric encryption."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from cryptography.fernet import Fernet

from app.db.migrations import utc_now_iso


class SecretsStore:
    def __init__(self, key_file: Path) -> None:
        self.key_file = Path(key_file)
        self._fernet = self._load_or_create_fernet()

    def _load_or_create_fernet(self) -> Fernet:
        self.key_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.key_file.exists():
            key = Fernet.generate_key()
            fd = os.open(
                str(self.key_file),
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            try:
                os.write(fd, key)
            finally:
                os.close(fd)
        else:
            key = self.key_file.read_bytes().strip()
        return Fernet(key)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")

    def set_secret(
        self,
        conn: sqlite3.Connection,
        name: str,
        value: str,
        updated_by: int | None,
    ) -> None:
        ciphertext = self.encrypt(value)
        conn.execute(
            """
            INSERT INTO secrets (name, ciphertext, updated_by, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                ciphertext = excluded.ciphertext,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (name, ciphertext, updated_by, utc_now_iso()),
        )

    def get_secret(self, conn: sqlite3.Connection, name: str) -> str | None:
        row = conn.execute(
            "SELECT ciphertext FROM secrets WHERE name = ?", (name,)
        ).fetchone()
        if row is None:
            return None
        return self.decrypt(row["ciphertext"])

    def list_secret_metadata(self, conn: sqlite3.Connection) -> list[dict[str, object]]:
        rows = conn.execute(
            "SELECT name, updated_by, updated_at FROM secrets ORDER BY name"
        ).fetchall()
        return [
            {
                "name": row["name"],
                "updated_by": row["updated_by"],
                "updated_at": row["updated_at"],
                "masked": True,
            }
            for row in rows
        ]
