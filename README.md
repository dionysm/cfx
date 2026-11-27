# Dometic CFX (alt) in Home Assistant

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=dionysm&repository=cfx&category=integration)
[![Integration hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=dometic_cfx)

Eigene Integration `dometic_cfx` für die **alte** Dometic CFX mit eigenem
WLAN-Hotspot (`CFX_XXXXXXXX`, TI-SimpleLink-Modul CC3200). Nicht für die CFX3.
Läuft lokal, ohne Cloud, über das TCP-Protokoll der Dometic-App (Port 6378).

## Aufbau

Die Kühlbox spannt nur ihr eigenes WLAN auf und kann sich in kein anderes
Netz einbuchen. Ein Rechner im Heimnetz (hier ein Proxmox-Host mit WLAN-Karte)
hängt deshalb als Client im WLAN der Box und leitet per NAT weiter:

```
HA ── Router ── Proxmox 192.168.178.5 ── wlo1 (192.168.1.x) ── CFX 192.168.1.1
     Route 192.168.1.0/24 → Proxmox     NAT (MASQUERADE)        TCP 6378
```

- Router (z. B. FritzBox): statische Route `192.168.1.0/24` → Proxmox.
- Box: `192.168.1.1`, Port **6378** = App-Protokoll, Port 80 = TI-Webinterface.

### Proxmox dauerhaft einrichten

```sh
# WLAN der Box (SSID und Passwort aus der Anleitung der Box)
cat > /etc/wpa_supplicant/wpa_supplicant-wlo1.conf <<'EOF'
network={
    ssid="CFX_XXXXXXXX"
    psk="PASSWORT"
}
EOF
systemctl enable --now wpa_supplicant@wlo1

# IP per DHCP und NAT
cat >> /etc/network/interfaces <<'EOF'

auto wlo1
iface wlo1 inet dhcp
    post-up iptables -t nat -C POSTROUTING -o wlo1 -j MASQUERADE 2>/dev/null || iptables -t nat -A POSTROUTING -o wlo1 -j MASQUERADE
EOF

# Weiterleitung
echo "net.ipv4.ip_forward=1" > /etc/sysctl.d/99-cfx.conf
sysctl --system
```

**Achtung:** Nach einem Stromausfall schaltet die Box ihr WLAN **nicht** selbst
wieder ein. WLAN an der Box einschalten; Proxmox verbindet sich dann von selbst.

## Installation

**HACS:** Oben auf „In HACS öffnen“ klicken, oder HACS → Benutzerdefinierte
Repositories → `https://github.com/dionysm/cfx`, Typ *Integration* →
„Dometic CFX (alt, WLAN)“ installieren → HA neu starten.

**Manuell:** `custom_components/dometic_cfx/` nach
`/config/custom_components/dometic_cfx/` kopieren und HA neu starten.

Danach: Einstellungen → Geräte & Dienste → Integration hinzufügen →
**Dometic CFX (alt)**, Host `192.168.1.1`, Port `6378`.

## Entitäten

| Entität | Inhalt |
|---|---|
| `climate.dometic_cfx` | Soll/Ist, Modus Aus/Kühlen, −22 bis 10 °C |
| `sensor.dometic_cfx_temperatur` | Ist-Temperatur, Attribut `raw` = Antwort als Hex |
| `binary_sensor.dometic_cfx_kompressor` | Kompressor läuft |
| `select.dometic_cfx_batteriewachter` | Low / Medium / High |
| `sensor.dometic_cfx_verbindung` | Diagnose: verbunden / abgelehnt / nicht erreichbar / ungültige Antwort, mit letztem Erfolg, Fehlversuchen und nächstem Versuch |

Ist die Box beim Start von HA nicht erreichbar, wird die Integration trotzdem
geladen. Die Entitäten sind dann „nicht verfügbar“, der Sensor *Verbindung*
zeigt den Grund.

## Verbindung (ab v0.4.0)

- **Eine dauerhafte TCP-Verbindung** statt einer neuen pro Abfrage. Der
  CC3200 in der Box hat nur sehr wenige Sockets; viele kurze Verbindungen
  standen im Verdacht, den App-Dienst zu blockieren („Connection refused“).
- Abfrage alle **60 s**. Bricht eine wiederverwendete Verbindung ab, wird
  einmal sofort neu verbunden.
- Ist die Box nicht erreichbar, wartet die Integration immer länger:
  30 s → 60 s → 120 s → 300 s. Sobald sie antwortet, wieder 60 s.
- Bytes außerhalb einer Antwort werden verworfen, gelesen wird ab dem
  Antwort-Header `0xCC`.

Werte in `const.py`: `SCAN_INTERVAL_SECONDS`, `BACKOFF_SECONDS`,
`IO_TIMEOUT_SECONDS`.

## Protokoll (Kurzfassung, Details in `protocol.py`)

- Anfrage 15 Bytes `33 <cmd> 0c … <chk>`, Antwort 20 Bytes `cc 00 11 … <chk>`.
  `chk` = Summe aller Bytes davor mod 256.
- cmd `00` Status, `01` Solltemp (Byte 3), `03` Batteriewächter (Byte 5),
  `04` Einheit (Byte 6, 1 = °F), `05` Power (Byte 7).
- Antwort: Byte 3 Soll, Byte 11 Ist (jeweils Wert − 50), Byte 5 Batteriewächter,
  Byte 6 Einheit, Byte 7 Power, Byte 13 Bit 1 Kompressor.
- Unbekannt: Bytes 8–10 und Byte 14. Byte 10 wechselt (`0e`/`0c`),
  vermutlich Spannung oder Quelle.
- Der Temperaturalarm lebt nur in der App, nicht in der Box.

## Fehlerbilder

**Integration fehlt unter „Integration hinzufügen“.** HA-Log prüfen. `Error
parsing manifest.json … zero-length` heißt: `manifest.json` ist leer.

**Entitäten „nicht verfügbar“.** Auf dem Proxmox-Host testen:
```sh
iw dev wlo1 link                 # mit CFX_… verbunden?
ping -c2 192.168.1.1
nc -vz 192.168.1.1 6378
```
- *Not connected* / kein Ping: WLAN an der Box aus (nach Stromausfall) oder
  Proxmox nicht verbunden: `systemctl restart wpa_supplicant@wlo1`.
- *Connection refused* bei funktionierendem Ping: Der App-Dienst der Box hängt.
  Kommt manchmal nach einiger Zeit von selbst wieder; sonst Box 20 s
  stromlos machen und WLAN wieder einschalten.
- **Im Webinterface nichts ändern**, auch nicht die Uhrzeit. Danach meldet es
  „System may require reset“.

## Offen

1. HA meldet veraltete Climate-Attribute (`_attr_temperature_unit`,
   `current_temperature`, `target_temperature`). Sie funktionieren bis
   HA 2027.11 und müssen bis dahin auf die `native_*`-Varianten umgestellt werden.
2. Bytes 8–10 und 14 dekodieren, wenn die Box an 12 V läuft.
3. Beobachten, ob die dauerhafte Verbindung die Dometic-App aussperrt (falls
   die Box nur einen Client zulässt).
