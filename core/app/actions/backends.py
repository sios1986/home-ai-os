"""Domotics backends: simulated home for safe dev/tests and Home Assistant REST."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.integrations.homeassistant import HomeAssistantClient


class DomoticsBackend(ABC):
    @abstractmethod
    def list_entities(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_state(self, entity_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    def execute_service(self, domain: str, service: str, entity_id: str) -> bool:
        raise NotImplementedError


class SimulatedDomoticsBackend(DomoticsBackend):
    """Safe in-memory simulated home (never touches physical devices)."""

    def __init__(self) -> None:
        self._entities: dict[str, dict[str, Any]] = {
            "light.sala": {
                "entity_id": "light.sala",
                "domain": "light",
                "room": "sala",
                "name_es": "Luz de la sala",
                "name_en": "Living room light",
                "state": "off",
                "sensitive": False,
            },
            "light.cocina": {
                "entity_id": "light.cocina",
                "domain": "light",
                "room": "cocina",
                "name_es": "Luz de la cocina",
                "name_en": "Kitchen light",
                "state": "on",
                "sensitive": False,
            },
            "light.estudio": {
                "entity_id": "light.estudio",
                "domain": "light",
                "room": "estudio",
                "name_es": "Lámpara del estudio",
                "name_en": "Office lamp",
                "state": "off",
                "sensitive": False,
            },
            "light.recamara": {
                "entity_id": "light.recamara",
                "domain": "light",
                "room": "recamara",
                "name_es": "Luz de la recámara",
                "name_en": "Bedroom light",
                "state": "off",
                "sensitive": False,
            },
            "switch.estudio_ventilador": {
                "entity_id": "switch.estudio_ventilador",
                "domain": "switch",
                "room": "estudio",
                "name_es": "Ventilador del estudio",
                "name_en": "Office fan",
                "state": "off",
                "sensitive": False,
            },
            "sensor.sala_temperatura": {
                "entity_id": "sensor.sala_temperatura",
                "domain": "sensor",
                "room": "sala",
                "name_es": "Temperatura de la sala",
                "name_en": "Living room temperature",
                "state": "22.5 °C",
                "sensitive": False,
            },
            "scene.noche": {
                "entity_id": "scene.noche",
                "domain": "scene",
                "room": None,
                "name_es": "Modo noche",
                "name_en": "Night mode",
                "state": "ready",
                "sensitive": False,
            },
            "scene.cine": {
                "entity_id": "scene.cine",
                "domain": "scene",
                "room": None,
                "name_es": "Modo cine",
                "name_en": "Movie mode",
                "state": "ready",
                "sensitive": False,
            },
            "lock.entrada": {
                "entity_id": "lock.entrada",
                "domain": "lock",
                "room": "entrada",
                "name_es": "Cerradura principal",
                "name_en": "Front door lock",
                "state": "locked",
                "sensitive": True,
            },
        }
        self.fail_entities: set[str] = set()

    def list_entities(self) -> list[dict[str, Any]]:
        return [dict(v) for v in self._entities.values()]

    def get_state(self, entity_id: str) -> dict[str, Any] | None:
        if entity_id == "group.all_lights":
            all_off = all(e["state"] == "off" for e in self._entities.values() if e["domain"] == "light")
            return {"entity_id": entity_id, "domain": "homeassistant", "state": "off" if all_off else "on"}
        ent = self._entities.get(entity_id)
        return dict(ent) if ent is not None else None

    def execute_service(self, domain: str, service: str, entity_id: str) -> bool:
        if entity_id in self.fail_entities:
            return False
        if entity_id == "group.all_lights" and service == "turn_off":
            for ent in self._entities.values():
                if ent["domain"] == "light":
                    ent["state"] = "off"
            return True
        ent = self._entities.get(entity_id)
        if ent is None or ent["domain"] != domain:
            return False
        if domain in {"light", "switch"} and service in {"turn_on", "turn_off"}:
            ent["state"] = "on" if service == "turn_on" else "off"
            return True
        if domain == "lock" and service in {"lock", "unlock"}:
            ent["state"] = "locked" if service == "lock" else "unlocked"
            return True
        if domain == "scene" and service == "turn_on":
            ent["state"] = "active"
            return True
        return False


class HomeAssistantDomoticsBackend(DomoticsBackend):
    """Home Assistant REST backend using an encrypted token from secrets_store."""

    def __init__(self, client: HomeAssistantClient, token_getter) -> None:  # type: ignore[no-untyped-def]
        self.client = client
        self.token_getter = token_getter

    def list_entities(self) -> list[dict[str, Any]]:
        token = self.token_getter()
        states = self.client.list_states(token=token)
        out: list[dict[str, Any]] = []
        for s in states:
            eid = str(s.get("entity_id", ""))
            if "." not in eid:
                continue
            domain = eid.split(".", 1)[0]
            if domain not in {"light", "switch", "sensor", "scene", "lock"}:
                continue
            name = str((s.get("attributes") or {}).get("friendly_name", eid))
            out.append(
                {
                    "entity_id": eid,
                    "domain": domain,
                    "room": None,
                    "name_es": name,
                    "name_en": name,
                    "state": str(s.get("state", "unknown")),
                    "sensitive": domain == "lock",
                }
            )
        return out

    def get_state(self, entity_id: str) -> dict[str, Any] | None:
        token = self.token_getter()
        data = self.client.get_state(entity_id, token=token)
        if not data:
            return None
        return {"entity_id": entity_id, "state": str(data.get("state", "unknown"))}

    def execute_service(self, domain: str, service: str, entity_id: str) -> bool:
        token = self.token_getter()
        return self.client.call_service(domain, service, {"entity_id": entity_id}, token=token)
