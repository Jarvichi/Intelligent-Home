"""Data providers. A provider is a module with TOPIC (str), DESCRIPTION (str), get(ha, params, now) -> dict and card(ha, now) -> UI rows or None.
Registered in hub.PROVIDERS. Providers only READ; they never call a Home Assistant service that changes anything."""
