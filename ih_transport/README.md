# IH Transport

Buses, train departures, cars and selected flights in one place. Add saved train routes, connect car cards to existing Home Assistant entities, and save flights by callsign and optional date (live position through the ih_data hub, from OpenSky). The bus runner can take over the existing IH Jobs bus job while retaining its history and bus-type answers.

Train data comes from Realtime Trains. Searches are made on demand and cached. Car cards show existing entities; flight positions come from the ih_data hub (OpenSky, live position only, no schedules); this add-on does not create vehicle or flight provider accounts.

See [setup and migration](DOCS.md) before enabling the bus runner.
