<p align="center">
  <img src="custom_components/dometic_cfx/brand/icon@2x.png" alt="" width="128">
</p>

<h1 align="center">Dometic CFX Local</h1>

<p align="center">
  Lokale Steuerung der älteren Dometic-CFX-Kühlboxen mit WLAN-Hotspot – ohne Cloud, ohne App.
</p>

<p align="center"><a href="README.md">English</a> · <b>Deutsch</b></p>

<p align="center">
  <a href="https://github.com/dionysm/cfx/releases"><img src="https://img.shields.io/github/v/release/dionysm/cfx?style=flat-square&label=Version" alt="Version"></a>
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5?style=flat-square" alt="HACS Custom"></a>
  <a href="https://github.com/dionysm/cfx/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/dionysm/cfx/validate.yml?style=flat-square&label=Validierung" alt="Validierung"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.1%2B-41BDF5?style=flat-square" alt="Home Assistant 2025.1+">
</p>

---

## Funktionen

- 🌡️ **Ist- und Solltemperatur**, Solltemperatur von −22 bis 10 °C einstellen
- ⏻ **Ein/Aus** als Klima-Modus (Aus / Kühlen)
- ⚙️ **Kompressor-Status** – läuft er gerade?
- 🔋 **Batteriewächter** Low / Medium / High
- 🩺 **Verbindungs-Diagnose** – zeigt, *warum* die Box gerade nicht antwortet
- 🏠 **Komplett lokal** über das TCP-Protokoll der Dometic-App (Port 6378)

> [!IMPORTANT]
> Nur für die **alten** CFX-Modelle mit eigenem WLAN-Hotspot (`CFX_XXXXXXXX`,
> TI-SimpleLink CC3200). **Nicht** für die CFX3 mit Bluetooth/Cloud.

## Installation

### Über HACS (empfohlen)

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=dionysm&repository=cfx&category=integration)

1. Auf den Button klicken – oder in HACS unter **⋮ → Benutzerdefinierte Repositories**
   `https://github.com/dionysm/cfx` als *Integration* hinzufügen.
2. **Dometic CFX Local** herunterladen.
3. Home Assistant neu starten.

### Manuell

`custom_components/dometic_cfx/` nach `/config/custom_components/` kopieren und
Home Assistant neu starten.

## Einrichtung

[![Integration hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=dometic_cfx)

**Einstellungen → Geräte & Dienste → Integration hinzufügen → Dometic CFX Local**

| Feld | Standard |
|---|---|
| IP-Adresse | `192.168.1.1` |
| Port | `6378` |

Ist die Box beim Start nicht erreichbar, lädt die Integration trotzdem. Die
Entitäten sind dann „nicht verfügbar“, und der Sensor **Verbindung** nennt den Grund.

## Entitäten

| Entität | Beschreibung |
|---|---|
| `climate.dometic_cfx` | Ist/Soll, Modus Aus/Kühlen |
| `sensor.dometic_cfx_temperatur` | Ist-Temperatur (Attribut `raw` = Rohantwort als Hex) |
| `binary_sensor.dometic_cfx_kompressor` | Kompressor läuft |
| `select.dometic_cfx_batteriewachter` | Low / Medium / High |
| `sensor.dometic_cfx_verbindung` | Diagnose: *Verbunden*, *Abgelehnt*, *Nicht erreichbar*, *Ungültige Antwort* – mit letztem Erfolg, Fehlversuchen und nächstem Versuch |

## Netzwerk: die Box ins Heimnetz holen

Die Kühlbox spannt **nur ihr eigenes WLAN** auf und kann sich in kein anderes
Netz einbuchen. Ein Rechner mit WLAN-Karte (hier ein Proxmox-Host) hängt deshalb
als Client im WLAN der Box und leitet per NAT ins Heimnetz weiter:

```text
 Home Assistant ──► Router ──► Proxmox (LAN) ══ WLAN ══► CFX 192.168.1.1:6378
                    statische      NAT / MASQUERADE
                    Route 192.168.1.0/24 → Proxmox
```

<details>
<summary><b>Brücke auf Debian/Proxmox dauerhaft einrichten</b></summary>

```sh
# 1. WLAN der Box (SSID und Passwort stehen in der Anleitung der Box)
cat > /etc/wpa_supplicant/wpa_supplicant-wlo1.conf <<'EOF'
network={
    ssid="CFX_XXXXXXXX"
    psk="PASSWORT"
}
EOF
systemctl enable --now wpa_supplicant@wlo1

# 2. IP per DHCP und NAT
cat >> /etc/network/interfaces <<'EOF'

auto wlo1
iface wlo1 inet dhcp
    post-up iptables -t nat -C POSTROUTING -o wlo1 -j MASQUERADE 2>/dev/null || iptables -t nat -A POSTROUTING -o wlo1 -j MASQUERADE
EOF

# 3. Weiterleitung
echo "net.ipv4.ip_forward=1" > /etc/sysctl.d/99-cfx.conf
sysctl --system
```

Im Router (z. B. FritzBox) eine statische Route `192.168.1.0/24` → IP des
Brücken-Rechners anlegen.

</details>

> [!WARNING]
> Nach einem Stromausfall schaltet die Box ihr WLAN **nicht** von selbst wieder
> ein. WLAN an der Box einschalten – die Brücke verbindet sich danach automatisch.

## Fehlersuche

Der Sensor **Verbindung** zeigt, wo es hakt:

| Zustand | Bedeutung | Abhilfe |
|---|---|---|
| **Nicht erreichbar** | WLAN der Box aus oder Brücke getrennt | WLAN an der Box einschalten; `systemctl restart wpa_supplicant@wlo1` |
| **Abgelehnt** | App-Dienst der Box hängt (WLAN steht) | kommt oft von selbst wieder; sonst Box 20 s stromlos, danach WLAN einschalten |
| **Ungültige Antwort** | Box antwortet, aber nicht im erwarteten Format | Rohantwort (`raw`) in einem Issue posten |

<details>
<summary><b>Auf der Brücke prüfen</b></summary>

```sh
iw dev wlo1 link            # mit CFX_… verbunden?
ping -c2 192.168.1.1        # Box erreichbar?
nc -vz 192.168.1.1 6378     # App-Dienst offen?
```

</details>

> [!CAUTION]
> Im Webinterface der Box (Port 80) **nichts ändern**, auch nicht die Uhrzeit –
> danach meldet sie „System may require reset“.

## So funktioniert's

<details>
<summary><b>Verbindung</b></summary>

- Eine **dauerhafte TCP-Verbindung** statt einer neuen pro Abfrage – der CC3200
  in der Box hat nur sehr wenige Sockets.
- Abfrage alle **60 s**; bricht eine Verbindung ab, wird einmal sofort neu verbunden.
- Ist die Box weg, wartet die Integration immer länger: **30 → 60 → 120 → 300 s**.
- Lesen synchronisiert sich auf den Antwort-Header `0xCC`.

Einstellbar in `const.py`: `SCAN_INTERVAL_SECONDS`, `BACKOFF_SECONDS`, `IO_TIMEOUT_SECONDS`.

</details>

<details>
<summary><b>Protokoll</b></summary>

| | Aufbau |
|---|---|
| Anfrage (15 Byte) | `33 <cmd> 0c … <chk>` |
| Antwort (20 Byte) | `cc 00 11 … <chk>` |
| Prüfsumme | Summe aller vorherigen Bytes mod 256 |

| cmd | Funktion | Byte |
|---|---|---|
| `00` | Status | – |
| `01` | Solltemperatur | 3 |
| `03` | Batteriewächter | 5 |
| `04` | Einheit (1 = °F) | 6 |
| `05` | Ein/Aus | 7 |

Antwort: Byte 3 Soll, Byte 11 Ist (jeweils Wert − 50), Byte 5 Batteriewächter,
Byte 6 Einheit, Byte 7 Ein/Aus, Byte 13 Bit 1 Kompressor. Bytes 8–10 und 14 sind
noch unbekannt (vermutlich Spannung/Stromquelle). Der Temperaturalarm lebt nur in
der App, nicht in der Box.

</details>

## Bekannte Einschränkungen

- Lässt die Box nur einen Client zu, kann die dauerhafte Verbindung die
  Dometic-App aussperren.
- Bytes 8–10 und 14 der Antwort sind noch nicht entschlüsselt.

## Lizenz

[MIT](LICENSE) – Dometic ist eine Marke der Dometic Group. Dieses Projekt ist
inoffiziell und steht in keiner Verbindung zu Dometic.
