# Matriz de compatibilidad — Integraciones Home AI OS (`v0.5.0`)

Todos los módulos son **opcionales y se activan bajo demanda** para proteger el perfil base de **8 GB RAM**.

| Integración | Tipo | Protocolos | Control local | Internet requerido | Hardware extra | RAM estimada |
|---|---|---|---|---|---|---|
| Tuya / Smart Life | Fabricante | Wi-Fi, Zigbee, BLE | Sí (local opt-in) | No (modo local) | No | ~32 MB |
| Sonoff | Fabricante | Wi-Fi, Zigbee, Matter | Sí | No | Opcional USB Zigbee | ~24 MB |
| TP-Link Tapo | Fabricante | Wi-Fi, Matter, ONVIF/RTSP | Sí | No | No | ~32 MB |
| Shelly | Fabricante | Wi-Fi, LAN, BLE, Matter | Sí (nativo) | No | No | ~16 MB |
| Philips Hue | Fabricante | Zigbee, Matter, LAN | Sí | No | Bridge o USB Zigbee | ~24 MB |
| Aqara | Fabricante | Zigbee, Thread, Matter | Sí | No | Coordinador / Bridge | ~24 MB |
| Xiaomi / Mi Home | Fabricante | Wi-Fi, Zigbee, BLE | Sí | No | No | ~32 MB |
| IKEA Home Smart | Fabricante | Zigbee, Matter, Thread | Sí | No | Coordinador / DIRIGERA | ~24 MB |
| Amazon Alexa | Fabricante | Wi-Fi, Matter | No (cloud) | Sí (opt-in) | No | ~48 MB |
| Google Home | Fabricante | Wi-Fi, Matter, Thread | Parcial (Matter) | Sí (opt-in) | No | ~48 MB |
| Zigbee2MQTT | Protocolo | Zigbee | Sí | No | Coordinador USB | ~256 MB |
| Z-Wave JS UI | Protocolo | Z-Wave | Sí | No | Adaptador USB | ~256 MB |
| Matter Server | Protocolo | Matter, Wi-Fi, Thread | Sí | No | No | ~256 MB |
| OpenThread BR | Protocolo | Thread | Sí | No | Radio 802.15.4 / BR | ~192 MB |
| Bluetooth (BLE) | Protocolo | BLE | Sí | No | Adaptador BT / proxy | ~64 MB |
| Cámaras ONVIF/RTSP | Protocolo | ONVIF, RTSP, LAN | Sí | No | No | ~128 MB |

> **Privacidad:** Ninguna integración en la nube recibe datos domésticos sin autorización explícita del administrador.
