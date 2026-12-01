# Setup

Install IH Transport and open its panel from Home Assistant. Access is restricted to administrators. Credentials belong in add-on settings, not in the transport page or the repository.

## Trains

Enter the existing Realtime Trains token in `rtt_api_token` and select its type (access or refresh) in the add-on settings. If an access-token request is rejected, Transport also tries the documented refresh-token exchange once. The existing Home Assistant secret is not automatically passed to the add-on. Search for station names in the Trains tab or when adding a saved route. Station names and codes come from a public directory downloaded in full and cached locally for 30 days. Individual station searches and credentials are not sent to the directory provider, and the download does not use the Realtime Trains request allowance. An internet connection is needed the first time; the last cached directory is used if a later refresh fails. Searches are on demand, cached for at least three minutes and shared across screens. The add-on keeps a persistent request budget of 9 per minute, 90 per hour and 900 per day; this leaves headroom below the provider's published limits of 10, 100 and 1,000 respectively. Other applications using the same account do not share this local budget. If Realtime Trains returns a rate limit response, the add-on honours its retry delay and shows cached results when available.

## Cars and flights

The Cars tab displays the existing Overview / Cars dashboard using its live card configuration and Home Assistant session, including its vehicle tabs, charging history and available actions. Polestar data comes from the existing car card and its configured vehicle integration. It requires that dashboard and its custom cards to be installed; if they cannot be loaded, the tab offers a retry. Vehicle names, registration numbers and entity mappings stay in the existing private dashboard configuration. Charging totals use the sessions available on the dashboard history sensor; if the sensor only contains a subset of the recorded sessions, totals are marked unavailable rather than presented as complete.

In the Settings tab, use Add flight and search by name or entity ID to choose entities supplied by existing Home Assistant integrations. Suggestions show the entity ID and current state. The add-on does not yet obtain flight data from a provider or discover vehicle accounts automatically.

## Bus dashboard

The Buses tab displays the views from the existing Home Assistant dashboard named Transport, including live status, the weekly timetable, journey history and bus-type controls. It reads the dashboard configuration through the signed-in Home Assistant session; route details and entity IDs remain in Home Assistant. The shared house table card must be installed. The settings below are for the optional bus-runner handover.

## Move buses from IH Jobs

1. Set IH Jobs' `files_token` and enable its internal HTTP port. Set `jobs_url` and the matching `jobs_token` in Transport's add-on settings. Keep both add-ons running.
2. Switch the IH Jobs `bus_watch` job off and ensure any older host bus loop is also stopped. Transport starts with `bus_mode` disabled. Never run two live bus writers.
3. Open Transport inside Home Assistant as an administrator and open **Settings**, choose **Move the bus job from IH Jobs**, then **Import from IH Jobs**. It copies the supported route settings, route files, history, sessions, type cache and manual type answers. The import refuses to overwrite Transport bus data.
4. Enter the Bus Open Data API key as `bods_api_key` in Transport's add-on settings. Review the route settings in the Settings tab. The existing output entity IDs are retained. Create a bus journey card and choose those existing entity IDs to display them.
5. Set `bus_mode` to `preview` and review the runner status. Preview does not publish HA states. When ready, set it to `live`; the add-on checks the IH Jobs status before every live pass and blocks if the old job is live or its status is unavailable. Leave IH Jobs accessible for this check. Use normal add-on controls to apply setting changes.

Custom feed, fleet and webhook URLs are not imported because they can contain credentials. The runner uses the default BODS feed and vehicle lookup; any custom webhook or fleet integration requires separate work before switching over. The IH Jobs dashboard generator can remain enabled because it reads the same output entities. Import is a snapshot: do not change bus answers in Jobs after taking the final snapshot.

## Private API

The unpublished port 8864 offers `GET /healthz` and a bearer-token-protected read-only API. Set a nonempty `api_token` before using it. The administrative panel is served through Home Assistant ingress on port 8865.

## Station data attribution

Station names and CRS codes are downloaded from [UK railway stations](https://github.com/davwheat/uk-railway-stations), by davwheat, based on [Trainline EU station data](https://github.com/trainline-eu/stations) and its listed sources. The data is licensed under the [Open Database License](STATION-DATA-LICENCE.txt). The locally cached copy contains only names and CRS codes.
