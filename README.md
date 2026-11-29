# deco-mcp

An [MCP](https://modelcontextprotocol.io) server for TP-Link Deco mesh routers. It lets an AI assistant answer "why is my network slow?" from real data: what each Deco unit reports, which client is using the bandwidth, and where along the path packets are lost.

It talks to the Deco's local web API through [tplinkrouterc6u](https://github.com/AlexandrErohin/TP-Link-Archer-C6U), so nothing goes through TP-Link's cloud. Tested on a Deco BE25; see that library's list for other supported Deco models.

## Tools

| Tool | What it returns |
|---|---|
| `deco_status` | WAN IP and gateway, Deco CPU/memory, and per unit: role, internet state, backhaul signal, client count, firmware |
| `deco_clients` | Connected clients with live download/upload rates, busiest first |
| `net_diagnose` | Packet loss and latency to the first two hops, 8.8.8.8 and 1.1.1.1, plus Apple's `networkQuality` speed test on macOS. Doesn't need the Deco login, so it still works when the router doesn't |

All tools are read-only.

## Setup

Requires Python 3.10+ and the Deco's **local** admin password (the one for the web page at `https://192.168.68.1`, not your TP-Link ID).

Give the server the password one of two ways:

- **macOS Keychain** (recommended):
  ```sh
  security add-generic-password -s deco-mcp -a admin -w
  ```
  It prompts for the password, so it never lands in your shell history. Run it in a regular terminal: inside a non-interactive shell (such as an AI assistant's `!` command) the prompt gets no input and stores an empty password.
- **Environment variable:** `DECO_PASSWORD`.

### Claude Code

```sh
claude mcp add deco -- uvx --from git+https://github.com/oscnord/deco-mcp deco-mcp
```

### Other MCP clients

```json
{
  "mcpServers": {
    "deco": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/oscnord/deco-mcp", "deco-mcp"]
    }
  }
}
```

## Configuration

| Variable | Default | |
|---|---|---|
| `DECO_HOST` | `https://192.168.68.1` | Address of the main Deco |
| `DECO_PASSWORD` | | Local admin password; overrides the Keychain |
| `DECO_KEYCHAIN_SERVICE` | `deco-mcp` | Keychain item to read on macOS |

## Notes

- The Deco web interface allows one logged-in session at a time. Each tool call logs in and out again, so it signs you out of an open browser session.
- The Deco uses a self-signed certificate, so TLS verification is off for this connection.

## Development

```sh
python3 -m venv .venv && .venv/bin/pip install -e .
npx @modelcontextprotocol/inspector .venv/bin/deco-mcp
```

## License

GPL-3.0-or-later, matching tplinkrouterc6u.
