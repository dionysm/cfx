<p align="center">
  <img src="custom_components/dometic_cfx/brand/icon@2x.png" alt="" width="128">
</p>

<h1 align="center">Dometic CFX Local</h1>

<p align="center">
  Local control of the older Dometic CFX fridge/freezers with a built-in WiFi hotspot – no cloud, no app.
</p>

<p align="center"><b>English</b> · <a href="README.de.md">Deutsch</a></p>

<p align="center">
  <a href="https://github.com/dionysm/cfx/releases"><img src="https://img.shields.io/github/v/release/dionysm/cfx?style=flat-square&label=Release" alt="Release"></a>
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5?style=flat-square" alt="HACS Custom"></a>
  <a href="https://github.com/dionysm/cfx/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/dionysm/cfx/validate.yml?style=flat-square&label=Validation" alt="Validation"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.1%2B-41BDF5?style=flat-square" alt="Home Assistant 2025.1+">
</p>

---

## Features

- 🌡️ **Current and target temperature**, set the target from −22 to 10 °C
- ⏻ **On/off** as climate mode (Off / Cool)
- ⚙️ **Compressor state** – is it running right now?
- 🔋 **Battery protection** Low / Medium / High
- 🩺 **Connection diagnostics** – tells you *why* the cooler is not answering
- 🏠 **Fully local**, using the TCP protocol of the Dometic app (port 6378)

> [!IMPORTANT]
> Only for the **older** CFX models with their own WiFi hotspot (`CFX_XXXXXXXX`,
> TI SimpleLink CC3200). **Not** for the CFX3 series (Bluetooth/cloud).

## Installation

### HACS (recommended)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=dionysm&repository=cfx&category=integration)

1. Click the button – or in HACS go to **⋮ → Custom repositories** and add
   `https://github.com/dionysm/cfx` as an *Integration*.
2. Download **Dometic CFX Local**.
3. Restart Home Assistant.

### Manual

Copy `custom_components/dometic_cfx/` to `/config/custom_components/` and restart
Home Assistant.

## Setup

[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=dometic_cfx)

**Settings → Devices & services → Add integration → Dometic CFX Local**

| Field | Default |
|---|---|
| IP address | `192.168.1.1` |
| Port | `6378` |

If the cooler is unreachable when Home Assistant starts, the integration still
loads. The entities show as unavailable and the **Connection** sensor tells you why.

## Entities

| Entity | Description |
|---|---|
| `climate.dometic_cfx` | Current/target temperature, mode Off/Cool |
| `sensor.dometic_cfx_temperatur` | Current temperature (attribute `raw` = raw reply as hex) |
| `binary_sensor.dometic_cfx_kompressor` | Compressor running |
| `select.dometic_cfx_batteriewachter` | Low / Medium / High |
| `sensor.dometic_cfx_verbindung` | Diagnostics: *Connected*, *Refused*, *Unreachable*, *Invalid answer* – with last success, failed attempts and next try |

Entity IDs follow your Home Assistant language; the ones above are from a German setup.

## Network: bringing the cooler onto your LAN

The cooler **only runs its own WiFi** and cannot join another network. A machine
with a WiFi card (here a Proxmox host) therefore joins the cooler's WiFi as a
client and forwards it into your home network via NAT:

```text
 Home Assistant ──► Router ──► Proxmox (LAN) ══ WiFi ══► CFX 192.168.1.1:6378
                    static         NAT / MASQUERADE
                    route 192.168.1.0/24 → Proxmox
```

<details>
<summary><b>Set up the bridge permanently on Debian/Proxmox</b></summary>

```sh
# 1. The cooler's WiFi (SSID and password are in the cooler's manual)
cat > /etc/wpa_supplicant/wpa_supplicant-wlo1.conf <<'EOF'
network={
    ssid="CFX_XXXXXXXX"
    psk="PASSWORD"
}
EOF
systemctl enable --now wpa_supplicant@wlo1

# 2. DHCP and NAT
cat >> /etc/network/interfaces <<'EOF'

auto wlo1
iface wlo1 inet dhcp
    post-up iptables -t nat -C POSTROUTING -o wlo1 -j MASQUERADE 2>/dev/null || iptables -t nat -A POSTROUTING -o wlo1 -j MASQUERADE
EOF

# 3. IP forwarding
echo "net.ipv4.ip_forward=1" > /etc/sysctl.d/99-cfx.conf
sysctl --system
```

On your router, add a static route `192.168.1.0/24` → the bridge machine's IP.

</details>

> [!WARNING]
> After a power cut the cooler does **not** turn its WiFi back on by itself.
> Switch WiFi on at the cooler – the bridge reconnects automatically.

## Troubleshooting

The **Connection** sensor shows where it fails:

| State | Meaning | Fix |
|---|---|---|
| **Unreachable** | Cooler WiFi off or bridge disconnected | Turn WiFi on at the cooler; `systemctl restart wpa_supplicant@wlo1` |
| **Refused** | The cooler's app service hangs (WiFi is up) | Often recovers by itself; otherwise unplug the cooler for 20 s, then turn WiFi back on |
| **Invalid answer** | Cooler answers in an unexpected format | Post the `raw` attribute in an issue |

<details>
<summary><b>Checks on the bridge</b></summary>

```sh
iw dev wlo1 link            # connected to CFX_…?
ping -c2 192.168.1.1        # cooler reachable?
nc -vz 192.168.1.1 6378     # app service open?
```

</details>

> [!CAUTION]
> Do **not change anything** in the cooler's web interface (port 80), not even
> the time – it then reports "System may require reset".

## How it works

<details>
<summary><b>Connection handling</b></summary>

- One **long-lived TCP connection** instead of a new one per poll – the CC3200
  inside the cooler has very few sockets.
- Polls every **60 s**; if a connection drops, it reconnects once right away.
- While the cooler is gone, it waits longer each time: **30 → 60 → 120 → 300 s**.
- Reading resyncs on the reply header `0xCC`.

Tunable in `const.py`: `SCAN_INTERVAL_SECONDS`, `BACKOFF_SECONDS`, `IO_TIMEOUT_SECONDS`.

</details>

<details>
<summary><b>Protocol</b></summary>

| | Layout |
|---|---|
| Request (15 bytes) | `33 <cmd> 0c … <chk>` |
| Reply (20 bytes) | `cc 00 11 … <chk>` |
| Checksum | sum of all preceding bytes mod 256 |

| cmd | Function | Byte |
|---|---|---|
| `00` | Status | – |
| `01` | Target temperature | 3 |
| `03` | Battery protection | 5 |
| `04` | Unit (1 = °F) | 6 |
| `05` | On/off | 7 |

Reply: byte 3 target, byte 11 current (each value − 50), byte 5 battery
protection, byte 6 unit, byte 7 on/off, byte 13 bit 1 compressor. Bytes 8–10 and
14 are still unknown (probably voltage/power source). The temperature alarm only
lives in the app, not in the cooler.

</details>

## Known limitations

- If the cooler only allows one client, the long-lived connection may lock out
  the Dometic app.
- Reply bytes 8–10 and 14 are not decoded yet.

## License

[MIT](LICENSE) – Dometic is a trademark of Dometic Group. This is an unofficial
project and is not affiliated with Dometic.
