"""Per-installation cryptographic identity generator (no shared secrets in ISO)."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def ensure_instance_identity(identity_file: Path) -> dict[str, Any]:
    path = Path(identity_file)
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))

    path.parent.mkdir(parents=True, exist_ok=True)
    instance_id = str(uuid.uuid4())
    nonce = secrets.token_bytes(32)
    fingerprint = hashlib.sha256(instance_id.encode("utf-8") + b":" + nonce).hexdigest()
    identity = {
        "instance_id": instance_id,
        "fingerprint": fingerprint,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, json.dumps(identity, indent=2).encode("utf-8"))
    finally:
        os.close(fd)
    return identity
