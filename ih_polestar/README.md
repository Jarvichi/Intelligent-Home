# Intelligent Home - Polestar
Read-only. Reads battery %, range, charging state and odometer of the Polestar 2 and publishes `polestar_*` sensors for the Cars tab. No commands of any kind (no lock, climate or charge control: no source supports them). Location is not read or published. Fixture mode feeds fake values until the car and its Polestar ID login exist.

IH Transport can discover this add-on through the [shared vehicle contract](../ih_vehicle_common/README.md). Fixture readings are explicitly marked as sample data.
