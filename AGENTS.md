# Contributor guidance

- Keep the integration self-contained in `custom_components/lumina_go` with no external daemon requirements.
- Never allow destructive/factory commands (`FACTORY_RESET`, `CLR_DATA`, `STRESS_TEST`, etc.) or arbitrary shell command execution from Home Assistant services.
- Keep blocking crypto/socket operations off Home Assistant's event loop (`asyncio.to_thread`).
- Redact private keys, host addresses, MAC addresses, and UDNs in diagnostics and logs.
- Run `pytest`, `ruff check .`, and `bandit -r custom_components/lumina_go` before finishing any change.
