"""Home AI OS — Stage 14 signed updates, compatibility checks, and catalog updater."""

from updates.catalog_updater import apply_catalog_update, get_catalog_status, rollback_catalog
from updates.checker import check_compatibility, compare_semver, is_within_maintenance_window, parse_semver
from updates.manifest import (
    UpdateManifest,
    canonical_manifest_bytes,
    generate_ed25519_keypair,
    load_trusted_public_keys,
    sign_manifest,
    validate_manifest,
    verify_artifact_sha256,
    verify_manifest_signature,
)

__all__ = [
    "UpdateManifest",
    "apply_catalog_update",
    "canonical_manifest_bytes",
    "check_compatibility",
    "compare_semver",
    "generate_ed25519_keypair",
    "get_catalog_status",
    "is_within_maintenance_window",
    "load_trusted_public_keys",
    "parse_semver",
    "rollback_catalog",
    "sign_manifest",
    "validate_manifest",
    "verify_artifact_sha256",
    "verify_manifest_signature",
]
