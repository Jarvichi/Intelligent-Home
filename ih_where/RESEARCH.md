# Room location research

Research recorded 30 November 2026 for IH Where. This note describes options and their limits; it does not claim that a device, integration or room estimate has been configured or tested in the home.

## What the current observations can tell us

Motion sensors indicate activity in a sensor's detection area. They do not identify the person who caused it, establish that the person is still there, or exclude visitors and other causes. A sequence of events in adjacent rooms may suggest a route, but overlapping movement and missed detections can produce other explanations. A device linked to a person can provide an identity anchor, although the device and owner can be in different rooms.

Research on multi-person sensor fusion distinguishes anonymous motion observations from person-linked observations and uses both to estimate location. Its results do not establish the accuracy of this household's equipment. [Sensor-Data Fusion for Multi-Person Indoor Location Estimation](https://pmc.ncbi.nlm.nih.gov/articles/PMC5677390/)

## iPhones and Apple Watches

The Home Assistant Companion app can provide a phone's location and other sensor data, subject to permissions. These are useful inputs for home/away, but the normal phone location sensor does not itself provide a reliable, continuously updated room. iOS sensor updates occur in particular circumstances and background timing is controlled by iOS. The Companion app can expose some paired-watch information; the presence of an Apple Watch does not automatically give HA a room location. [Companion location](https://companion.home-assistant.io/docs/core/location/), [Companion sensors](https://companion.home-assistant.io/docs/core/sensors/), [Apple Watch overview](https://companion.home-assistant.io/docs/apple-watch/)

Home Assistant's Private BLE Device integration can recognise compatible devices that rotate Bluetooth addresses if their identity resolving key is supplied. Its documentation covers iPhones and Apple Watches and describes home/away, signal strength and estimated distance to the nearest adapter or proxy. Acquiring and configuring such a key, receiving sufficient advertisements, receiver placement, and testing are separate steps. An estimate of distance to a receiver is not a verified room, and a phone may be left behind. [Private BLE Device](https://www.home-assistant.io/integrations/private_ble_device/), [Home Assistant Bluetooth](https://www.home-assistant.io/connectivity/bluetooth/)

## iBeacon: two different arrangements

1. **A person-associated beacon seen by Home Assistant receivers.** The [iBeacon Tracker integration](https://www.home-assistant.io/integrations/ibeacon/) discovers compatible advertisers and provides presence and an estimated distance to the receiver with the strongest signal. Map receivers to rooms only after checking where they are and testing them. Its documentation says distance assumes ideal conditions and should generally be treated as near/far; away detection may take minutes. The reporting receiver can change. A beacon must be uniquely associated with its wearer, not a stationary object, to be person-linked evidence.
2. **A fixed room beacon seen by an iPhone.** The [Companion app supports iBeacons for zone-entry updates](https://companion.home-assistant.io/docs/core/location/#ibeacons). This is zone-oriented functionality, not a guarantee of continuous room-level tracking or timely exit events. Whether it could help here needs a separate practical test; it is not implemented by IH Where.

The iBeacon integration was present in the local HA registry when researched, but the detected entities were associated with a GlanceClock rather than a person. That is an observation from that time, not a claim about current connectivity or receiver coverage. iPhones and Apple Watches should not be assumed to advertise as stable iBeacons without suitable setup.

## HomePods and other room context

A HomePod or other media player reporting playback may be useful room context, but playback can continue with nobody present and does not identify a listener. Do not treat it as person-linked location evidence. Home Assistant documents Bluetooth adapters and supported proxies as its Bluetooth receivers; a HomePod being present in a room does not by itself establish that it is a usable Home Assistant Bluetooth proxy. [Home Assistant Bluetooth](https://www.home-assistant.io/connectivity/bluetooth/)

## Applying the findings in IH Where

The associated implementation separates anonymous room activity from person answers, stops assigning the same latest motion room to everyone, flags unavailable or stale evidence, and returns an unknown room when person-linked sources disagree. It offers optional mappings for extra room motion, media context, person-linked room entities and iBeacon distance sensors with receiver-to-room mappings. Each needs suitable existing HA entities; no device is enrolled automatically. Device reports are aged and treated as fallible, including when motion supports them.

The movement timeline and route suggestions are experimental. Suggestions require configured room connections and a recent person-linked anchor, and are withheld when the simple ambiguity checks fail. They do not change the person answer. They are not a trained multi-person tracking model, and the implementation does not infer identity merely from a motion sequence.

Before depending on these results, compare observations with actual movements across occupied and empty rooms, multiple people, visitors, sleeping, devices left behind, sensor outages and restarts. Measure false positives, missed updates and stale results; do not present invented numeric confidence as measured accuracy. Home Assistant's [Bayesian sensor guidance](https://www.home-assistant.io/integrations/bayesian/) recommends estimating observation probabilities from history rather than choosing them solely to obtain desired outcomes.
