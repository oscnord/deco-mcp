# deco-mcp

[![PyPI](https://img.shields.io/pypi/v/deco-mcp)](https://pypi.org/project/deco-mcp/)
[![License: MIT](https://img.shields.io/pypi/l/deco-mcp)](https://github.com/oscnord/deco-mcp/blob/main/LICENSE)

<!-- mcp-name: io.github.oscnord/deco-mcp -->

An [MCP](https://modelcontextprotocol.io) server for managing a TP-Link Deco mesh network from an AI assistant. It can find what's using your bandwidth, diagnose a slow connection, block devices, set fixed IPs, forward ports and switch guest Wi-Fi on and off. It talks to the Deco over your local network, not TP-Link's cloud.

Tested on a Deco BE25 (firmware 1.1.8). Other models should work but may support fewer features.

## Setup

You need [uv](https://docs.astral.sh/uv/) and two logins:

- the Deco's **admin password**, as used at `https://192.168.68.1`
- the owner's **TP-Link ID**, as used in the Deco app. Only the tools marked 📱 need it.

On macOS, store them in the Keychain. Run this in a regular terminal, since it prompts for each password:

```sh
security add-generic-password -s deco-mcp -a admin -w
security add-generic-password -s deco-mcp-tplink -a you@example.com -w
```

On other systems, set `DECO_PASSWORD`, `DECO_TPLINK_EMAIL` and `DECO_TPLINK_PASSWORD` in your MCP client's config.

Then add the server to Claude Code:

```sh
claude mcp add deco -- uvx deco-mcp
```

Or to any other MCP client:

```json
{
  "mcpServers": {
    "deco": {
      "command": "uvx",
      "args": ["deco-mcp"]
    }
  }
}
```

It's read-only until you set `DECO_ALLOW_WRITES=1` (in Claude Code, add `-e DECO_ALLOW_WRITES=1` before `--`).

## Good to know

- Tools that change something return a preview first and only apply it when called with `confirm=true`.
- Your assistant sees device names, IP and MAC addresses and log lines, but not your passwords.
- The Deco allows one admin session, so using the server signs you out of its web page. Signing in there ends the server's session, and it logs in again on the next call.
- After a refused login the server stops trying, because the Deco locks you out after repeated failures. Fix the password and restart it.

## Tools

📱 uses the Deco app's protocol and needs the TP-Link ID. ✎ changes something and needs `DECO_ALLOW_WRITES=1`. ⚠ deletes something, exposes a device or cuts the network.

### Network and mesh

| Tool | |
|---|---|
| `deco_get_network` | Internet state, WAN/LAN addressing, IPv6, mode, main Deco CPU/memory |
| `deco_list_units` | Each Deco unit: role, IP, mesh/internet status, which Deco it connects through, over which bands and how strong the signal is, firmware |
| `deco_diagnose_path` | Packet loss/latency to the first hops and public resolvers, plus macOS `networkQuality`. Runs on your machine, needs no Deco login |
| `deco_list_port_forwards` 📱 | Port forwarding rules |
| `deco_add_port_forward` 📱✎⚠ / `deco_remove_port_forward` 📱✎⚠ | Expose a LAN device's port to the internet, or stop |
| `deco_set_uplink` 📱✎ | Choose which Deco a satellite connects through, or let it choose |
| `deco_reboot` ✎⚠ | Reboot one unit or the whole mesh |

### Wi-Fi

| Tool | |
|---|---|
| `deco_get_wifi` | Main, guest, IoT and MLO networks per band. With `details` 📱, also the security mode and guest limits. Passwords are never returned |
| `deco_set_wifi_network` 📱✎ | Turn the guest, IoT or MLO network on or off |
| `deco_set_guest_limits` 📱✎ | Turn guest Wi-Fi on for a set time, limit its speed, or remove those limits |
| `deco_get_wifi_channels` 📱 | Channel and channel width per band, and what each width allows |
| `deco_set_wifi_channel` 📱✎ | Change a band's channel width and channel. Wi-Fi drops for up to a minute |

### Clients

| Tool | |
|---|---|
| `deco_list_clients` | Devices with live download/upload rates in kbit/s, busiest first. With `show_deco`, also which Deco each one is on |
| `deco_list_blocked_clients` | Devices blocked from the internet |
| `deco_block_client` ✎ / `deco_unblock_client` ✎ | Block or restore a device's internet access |
| `deco_list_reservations` | Configured fixed IPs |
| `deco_add_reservation` ✎ / `deco_remove_reservation` ✎⚠ | Give a device a fixed IP, or remove it |
| `deco_list_dhcp_leases` 📱 | Addresses handed out right now |

### Security, parental controls and QoS

| Tool | |
|---|---|
| `deco_get_security` 📱 | HomeShield protections and recent security events |
| `deco_get_parental_controls` 📱 | Parental-control profiles |
| `deco_get_qos` 📱 | QoS mode, priorities and bandwidth limits |

### System and settings

| Tool | |
|---|---|
| `deco_get_system_log` | Recent log lines by severity, with optional search |
| `deco_check_firmware` | Installed firmware per unit and whether an update is available |
| `deco_get_speedtest` / `deco_run_speedtest` ✎ | The Deco's own internet speed test |
| `deco_get_time_settings` | Clock and time zone |
| `deco_get_setting` 📱 | One of: DHCP pool, UPnP, SIP ALG, LED, eco mode, Wi-Fi schedule, reboot schedule, auto-update, client isolation, access control, DDNS, IPTV, IPv6 firewall, static routes, VPN client, VPN client servers, VPN server, CWMP, WPS, fast roaming, beamforming |
| `deco_set_switch` 📱✎ | Turn the status LEDs, UPnP, SIP ALG, fast roaming or beamforming on or off |

Not covered yet: editing parental-control profiles, QoS, HomeShield, Wi-Fi names/passwords/schedules, and firmware upgrades.

## Configuration

| Variable | Default | |
|---|---|---|
| `DECO_HOST` | `https://192.168.68.1` | Main Deco, including the scheme |
| `DECO_CERT_FILE` | unset | PEM file with the only certificate to accept from the web API |
| `DECO_ALLOW_WRITES` | unset | `1` registers the write tools |
| `DECO_PASSWORD` | | Local admin password; overrides the Keychain |
| `DECO_TPLINK_EMAIL` / `DECO_TPLINK_PASSWORD` | | Owner's TP-Link ID; overrides the Keychain |
| `DECO_KEYCHAIN_SERVICE` | `deco-mcp` | Keychain item for the admin password |
| `DECO_TPLINK_KEYCHAIN_SERVICE` | `deco-mcp-tplink` | Keychain item for the TP-Link ID |

`deco_diagnose_path` needs `ping` and, for the hop list, `traceroute` (macOS or Linux).

### Pin the Deco's certificate

The Deco's web page uses a self-signed certificate, which isn't verified by default. To accept only your own Deco's, save it and set `DECO_CERT_FILE` to the file's full path:

```sh
openssl s_client -connect 192.168.68.1:443 </dev/null 2>/dev/null | openssl x509 > ~/.deco-mcp.pem
```

Save it again if the certificate changes, for example after a factory reset.

## Development

```sh
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m unittest discover -s tests
npx @modelcontextprotocol/inspector .venv/bin/deco-mcp
```

The app-protocol client was written from a clean-room description of the protocol, not from any existing implementation.

## License

MIT
