"""Idempotent versioned SQLite schema migrations."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

MIGRATIONS: list[tuple[str, str]] = [
    (
        "001_initial_schema",
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            role TEXT NOT NULL CHECK (role IN ('usuario', 'administrador', 'tecnico')),
            password_hash TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL,
            revoked_at TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_by INTEGER,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS secrets (
            name TEXT PRIMARY KEY,
            ciphertext TEXT NOT NULL,
            updated_by INTEGER,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS services (
            name TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            endpoint TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'unknown',
            last_checked_at TEXT,
            meta_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_user_id INTEGER,
            actor_role TEXT NOT NULL,
            action TEXT NOT NULL,
            target TEXT NOT NULL,
            result TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS bootstrap_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            pairing_code_hash TEXT NOT NULL,
            completed_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);
        CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log (created_at);
        """,
    ),
    (
        "002_hardware_samples",
        """
        CREATE TABLE IF NOT EXISTS hardware_samples (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT NOT NULL DEFAULT 'baseline',
            ram_total_bytes INTEGER NOT NULL,
            ram_used_bytes INTEGER NOT NULL,
            ram_avail_bytes INTEGER NOT NULL,
            swap_used_bytes INTEGER NOT NULL,
            ai_budget_bytes INTEGER NOT NULL,
            profile_id TEXT NOT NULL,
            pressure_level TEXT NOT NULL,
            recommended_action TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_hw_samples_created ON hardware_samples (created_at);
        """,
    ),
    (
        "003_setup_state",
        """
        CREATE TABLE IF NOT EXISTS setup_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            current_step TEXT NOT NULL DEFAULT 'bootstrap',
            completed_steps_json TEXT NOT NULL DEFAULT '[]',
            data_json TEXT NOT NULL DEFAULT '{}',
            completed_at TEXT,
            updated_by INTEGER,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL
        );
        """,
    ),
    (
        "004_model_manager",
        """
        CREATE TABLE IF NOT EXISTS model_registry (
            id TEXT PRIMARY KEY,
            ollama_tag TEXT NOT NULL UNIQUE,
            entry_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS model_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            active_model TEXT,
            previous_active_model TEXT,
            updated_by INTEGER,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS model_jobs (
            id TEXT PRIMARY KEY,
            model_tag TEXT NOT NULL,
            job_type TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'cancelled', 'failed')),
            progress_pct INTEGER NOT NULL DEFAULT 0,
            detail TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS model_benchmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model_tag TEXT NOT NULL,
            mode TEXT NOT NULL CHECK (mode IN ('simulated', 'live')),
            first_token_ms REAL NOT NULL,
            tokens_per_sec REAL NOT NULL,
            accuracy_pct REAL NOT NULL,
            unauthorized_actions INTEGER NOT NULL,
            passed INTEGER NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_model_jobs_created ON model_jobs (created_at);
        CREATE INDEX IF NOT EXISTS idx_model_bench_tag ON model_benchmarks (model_tag);
        """,
    ),
    (
        "005_ai_providers",
        """
        CREATE TABLE IF NOT EXISTS ai_providers (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            adapter TEXT NOT NULL CHECK (adapter IN ('openai', 'gemini', 'anthropic', 'openai_compatible', 'remote_ollama')),
            base_url TEXT NOT NULL,
            endpoint_path TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL,
            is_cloud INTEGER NOT NULL DEFAULT 1,
            priority INTEGER NOT NULL DEFAULT 100,
            enabled INTEGER NOT NULL DEFAULT 1,
            timeout_s REAL NOT NULL DEFAULT 15.0,
            max_tokens INTEGER NOT NULL DEFAULT 512,
            temperature REAL NOT NULL DEFAULT 0.2,
            daily_request_limit INTEGER NOT NULL DEFAULT 0,
            daily_token_limit INTEGER NOT NULL DEFAULT 0,
            secret_name TEXT,
            updated_by INTEGER,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS provider_usage (
            provider_id TEXT NOT NULL,
            day_utc TEXT NOT NULL,
            requests_used INTEGER NOT NULL DEFAULT 0,
            tokens_used INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (provider_id, day_utc),
            FOREIGN KEY (provider_id) REFERENCES ai_providers (id) ON DELETE CASCADE
        );
        """,
    ),
    (
        "006_assistant_actions",
        """
        CREATE TABLE IF NOT EXISTS pending_confirmations (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            action_json TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS conversation_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_conv_user ON conversation_history (user_id, id);
        """,
    ),
    (
        "007_integrations",
        """
        CREATE TABLE IF NOT EXISTS integration_states (
            integration_id TEXT PRIMARY KEY,
            enabled INTEGER NOT NULL DEFAULT 0,
            config_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'disabled',
            updated_by INTEGER,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL
        );
        """,
    ),
    (
        "008_updates",
        """
        CREATE TABLE IF NOT EXISTS update_history (
            update_id TEXT PRIMARY KEY,
            kind TEXT NOT NULL CHECK (kind IN ('app', 'catalog')),
            release_id TEXT NOT NULL,
            from_version TEXT NOT NULL,
            to_version TEXT NOT NULL,
            channel TEXT NOT NULL CHECK (channel IN ('stable', 'beta')),
            status TEXT NOT NULL CHECK (status IN ('applied', 'failed', 'rolled_back', 'dry_run')),
            snapshot_dir TEXT NOT NULL DEFAULT '',
            backup_file TEXT NOT NULL DEFAULT '',
            details_json TEXT NOT NULL DEFAULT '{}',
            actor_user_id INTEGER,
            created_at TEXT NOT NULL,
            finished_at TEXT NOT NULL,
            FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS idx_update_history_created ON update_history (created_at);

        CREATE TABLE IF NOT EXISTS maintenance_config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            enabled INTEGER NOT NULL DEFAULT 1,
            channel TEXT NOT NULL DEFAULT 'stable' CHECK (channel IN ('stable', 'beta')),
            window_start TEXT NOT NULL DEFAULT '02:00',
            window_end TEXT NOT NULL DEFAULT '04:00',
            timezone TEXT NOT NULL DEFAULT 'UTC',
            auto_check INTEGER NOT NULL DEFAULT 1,
            auto_apply_catalogs INTEGER NOT NULL DEFAULT 0,
            auto_apply_apps INTEGER NOT NULL DEFAULT 0,
            updated_by INTEGER,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL
        );
        """,
    ),
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_migrations(conn: sqlite3.Connection) -> list[str]:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        );
        """
    )
    applied = {
        row["version"]
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    newly_applied: list[str] = []
    for version, sql in MIGRATIONS:
        if version in applied:
            continue
        conn.executescript(sql)
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (version, utc_now_iso()),
        )
        newly_applied.append(version)
    return newly_applied


def seed_default_services(conn: sqlite3.Connection) -> None:
    defaults = [
        ("caddy", "edge", "http://caddy:80", 1, "unknown", "{}"),
        ("homeassistant", "domotics", "http://homeassistant:8123", 1, "unknown", "{}"),
        ("mosquitto", "mqtt", "mqtt://mosquitto:1883", 1, "unknown", "{}"),
        ("nodered", "automation", "http://nodered:1880", 1, "unknown", "{}"),
        ("ollama", "ai", "http://ollama:11434", 0, "disabled", '{"optional_profile":"ai"}'),
        ("prometheus", "monitoring", "http://prometheus:9090", 0, "disabled", '{"optional_profile":"monitoring"}'),
        ("grafana", "monitoring", "http://grafana:3000", 0, "disabled", '{"optional_profile":"monitoring"}'),
        ("zigbee2mqtt", "protocol", "", 0, "disabled", '{"optional_profile":"protocols"}'),
    ]
    for name, kind, endpoint, enabled, status, meta in defaults:
        conn.execute(
            """
            INSERT OR IGNORE INTO services (name, kind, endpoint, enabled, status, meta_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, kind, endpoint, enabled, status, meta),
        )
