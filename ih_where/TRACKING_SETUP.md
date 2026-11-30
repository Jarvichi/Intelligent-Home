# Setting up tracking inputs for IH Where

IH Where reads existing Home Assistant entities. It does not enroll phones, watches, beacons or receivers, and it does not configure Home Assistant on your behalf. Choose the inputs you have; you do not need to set up every option below.

These instructions describe the configuration available in IH Where 0.2.0. Existing installations can recover previous person names and previously recorded motion mappings from their local database if no `people` setting is supplied; check the recovered entries and explicitly configure any rooms that have not yet recorded motion. New installs must configure people and motion sensors. They must be used with that version of the add-on. Before relying on results, test them with the people and devices involved and check the limitations in [the research note](RESEARCH.md).

## Before you begin

1. Install IH Where, open its **Configuration** tab and set an `api_token` if another service will use its API. Keep the token private.
2. In **Developer Tools → States**, find each household member’s existing home switch or other on/off home-status entity. Add a `people` entry in IH Where’s Configuration tab for each person, such as `person_a=switch.example_home`, replacing the example with the actual person and entity. Supported entity types are `switch`, `binary_sensor` and `input_boolean`; `on` means home and `off` means away. If an entity is unavailable, that person’s home status is unknown. A phone Companion tracker is not automatically substituted.
3. For each device you want to use, check its entity and current state under **Developer Tools → States**. Use the actual entity ID from your installation in the fields below. The entries shown here are examples, not devices IH Where will create.
4. In the add-on Configuration tab, add each `left=right` value as a separate item in its named list. Save the configuration and restart the add-on from its Info tab so it reads the new options. Then open **IH · Where** and check the evidence and timestamps.

Room names are normalised to lowercase keys with underscores; use the same room key throughout. The person in each person-linked mapping must match a name in `people`, in lowercase. Settings that are not needed can remain empty.

## Add or change a room motion sensor

1. Confirm that the sensor is a `binary_sensor` whose state changes between `on` and `off` when movement or occupancy is detected. A sensor's `off` state does not prove that the room is empty.
2. Add a mapping to `room_motion_entities`, for example `office=binary_sensor.office_motion`. This adds a room or replaces a recovered motion sensor for that room. Each room has one configured motion entity; combine multiple sensors into a Home Assistant binary sensor first if needed.
3. Save and restart. Trigger the sensor and look under **Recent room activity** and **Movement timeline**. If it is unavailable, the page identifies the room as having an unavailable sensor.

Motion is anonymous. With several people home, seeing motion in a room does not assign that room to each person.

## Add an existing person-linked room sensor

Use this if a separate, already-configured integration produces a room estimate for a particular person's phone, watch or carried device. A standard Companion app `home`/`not_home` tracker does not report a room and cannot be used for this field.

1. In Developer Tools, verify that the entity's **state is the room name**—for example, `office`—and that it changes as the device moves. The states `unknown`, `unavailable`, `home` and `not_home` are not room reports.
2. Add a mapping to `person_room_entities`, for example `<person>=sensor.example_room`, replacing `<person>` and the entity ID with the household member and their actual sensor.
3. Save and restart. Move the device and check the person's evidence on the Where page. Reports older than `window_min` are ignored; an entity that does not update regularly may therefore disappear even while its room state is unchanged. The device might also be left behind.
4. If more than one configured person-linked source reports different rooms, IH Where returns an unknown room for that person rather than choosing one.

## Add an iBeacon tracked by Home Assistant

This method requires an actual iBeacon associated with one person and Bluetooth receivers visible to Home Assistant. An iPhone, Apple Watch or HomePod should not be assumed to be a ready-made beacon or HA Bluetooth proxy. A stationary clock or other beacon is not evidence of a person's location.

1. Set up [Home Assistant Bluetooth](https://www.home-assistant.io/connectivity/bluetooth/) and [iBeacon Tracker](https://www.home-assistant.io/integrations/ibeacon/), then add the beacon. Position and test the receivers in known rooms. Follow the integration's calibration guidance where applicable; its estimated distance assumes favourable radio conditions.
2. In Developer Tools, find the beacon's **estimated distance** sensor. Check that its state is a recent numeric distance in metres and inspect its `source` attribute. The source identifies the Bluetooth receiver that reported the strongest signal; it can change as the device moves. If there is no usable source or the distance is unavailable, Where cannot use that reading.
3. Add `<person>=sensor.example_beacon_estimated_distance` to `ibeacon_sensors`, replacing both placeholders with the actual person and entity. Associate the beacon with a person only if that person carries it; a phone or beacon left behind can produce an incorrect suggestion.
4. Add a mapping for each reporting receiver to `ibeacon_receivers`, using the **actual source attribute value** on the left and the receiver's room key on the right. For example, if its source is `receiver_office`, add `receiver_office=office`. Do not enter the beacon's own identity in place of the receiver source. Keep identifying device details private.
5. Set `ibeacon_max_distance_m` to the maximum estimated distance you are willing to consider as nearby; the default is `3.0`. This is a filter, not a guarantee that the beacon is in that room. Home Assistant notes that distance is approximate and depends on calibration and radio conditions.
6. Save and restart the add-on. Carry the beacon between mapped receivers, check that HA reports a recent distance and source, and then inspect the person's evidence on the Where page. An unmapped source, stale reading, invalid distance or distance beyond the threshold is ignored. Wi-Fi, another room sensor and iBeacon reports that disagree result in an unknown room.

The iPhone Companion app can also use fixed iBeacons for zone-entry updates, but that is a different arrangement. IH Where does not automatically turn those updates into room locations. See [the research note](RESEARCH.md) before considering it.

## Add Wi-Fi node evidence, if exposed by the router

1. In Developer Tools, inspect the person's tracker entity and its attributes. The tracker must report `home`, and an attribute must actually contain the current connected node. The installed router integration may not expose one; a Wi-Fi connection or band alone is not a room.
2. Add `<person>=device_tracker.example_phone` to `wifi_trackers`. If the node appears in an attribute other than the built-in defaults, add that attribute name to `wifi_node_attributes`.
3. Add `reported_node=room_key` entries to `node_rooms` for the actual node names, save and restart. Verify that the report is recent and that the page shows the corresponding evidence. A node near a room is still only an estimate of the device's location.

## Add HomePod or other media context

If Home Assistant exposes a media player with a `playing` state, add `room_key=media_player.example` to `room_context_entities`, save and restart. Playing media appears under **Recent room activity** as context only. It does not establish that anyone is present, identify a listener or create a person-linked location.

## Try movement route suggestions

1. Add each known adjacent-room connection to `room_links`, such as `kitchen=hall`. Connections work in both directions. Only add connections that reflect the actual layout.
2. Configure a fresh person-linked room, Wi-Fi node or iBeacon input above and the relevant room motion sensors. Anonymous motion alone cannot start a named route.
3. Save and restart. Trigger motion in connected rooms and look under **Possible routes · Test mode**. Suggestions may be withheld when other people are untracked, events overlap, or a path is ambiguous. They are possible explanations, not verified journeys, and never change the location answer.

If nothing appears, check that the person's home switch is on, the device report is fresh and maps to a room, room links and motion sensors are configured, and other residents' status/evidence does not make the route ambiguous. Wait for a new observation; events before the anchor are not a route.
