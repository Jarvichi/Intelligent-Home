# IH Transport

Buses, train departures, cars and selected flights in one place. Add saved train routes, connect car cards to existing Home Assistant entities, and save flights by callsign and optional date (schedule, terminal, gate and status from AeroDataBox, and live position from OpenSky, both through the ih_data hub). The bus runner can take over the existing IH Jobs bus job while retaining its history and bus-type answers.

Train data comes from Realtime Trains. Searches are made on demand and cached. Car cards show existing entities; flight schedules and positions come from the ih_data hub (AeroDataBox schedules, OpenSky live position); this add-on does not create vehicle or flight provider accounts.

See [setup and migration](DOCS.md) before enabling the bus runner.
