# Ford Connect

Home Assistant integration for Ford vehicles over Ford's FordConnect Query
API, built on [aiofordconnect](https://github.com/darkrain-nl/aiofordconnect).
It reads the vehicle's telemetry from Ford's cloud; it cannot lock, start
or otherwise control the vehicle.

> [!NOTE]
> This is a personal project, built and tested on a single car, a Ford
> Puma Gen-E (fully electric). Other models and engine types are
> untested, and Ford may report some values differently for them.

## Use cases

- Charge to a target: follow the state of charge and the next departure
  set in the FordPass app, and start or stop a home charger from an
  automation.
- Know whether the car is plugged in, locked and closed before you go to
  bed.
- See where the car is parked on a map.

## Requirements

- Home Assistant 2026.12 or newer.
- A Ford vehicle with a connected modem, registered to your FordPass
  account.
- An application in the [Ford Developer Portal](https://developer.ford.com/apis/fordconnect-query)
  with access to the FordConnect Query API, and with
  `<your Home Assistant URL>/auth/ford_connect/callback` as a redirect
  URL. The URL must be the one you open Home Assistant with in the browser
  you sign in from.

<!-- ha-marketplace:exclude-start -->
## Installation

Install Ford Connect from the Home Assistant Marketplace:

1. [Open Ford Connect in your Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=darkrain-nl&repository=ford-connect&category=integration).
   Ford Connect is not in the Marketplace catalog, so this adds it as a
   custom repository, which needs GitHub connected to the Marketplace.
2. Select **Install**.
3. Set it up from the step the Marketplace offers, or add the
   integration from **Settings > Devices & services**.

An update takes effect after a restart; Home Assistant asks for one
under **Settings > Repairs**.

Manual install: copy `custom_components/ford_connect` into your
configuration directory's `custom_components` folder and restart.
<!-- ha-marketplace:exclude-end -->

## Configuration

Adding the integration asks for the client ID and client secret of your
Ford application, then sends you to Ford to sign in and give consent for
one vehicle. Each vehicle is identified by its VIN, so it can only be
added once.

Ford's consent lasts one year. Two weeks before it runs out, a repair
under **Settings > Repairs** asks you to sign in again; the vehicle keeps
updating until then. If Ford rejects the sign-in earlier, Home Assistant
asks for it under **Settings > Devices & services**.

### Changing the client secret or the Ford application

Home Assistant stores the client ID and secret as application
credentials. These cannot be edited, and cannot be deleted while an
entry uses them. A new secret, or a new Ford application, therefore
goes in as a second set of credentials:

1. Go to **Settings > Devices & services**, open the menu in the top
   right and choose **Application credentials**. Add the new client ID
   and secret for **Ford Connect**. For a new Ford application, first
   add your Home Assistant URL followed by `/auth/ford_connect/callback`
   as its redirect URL in the Ford Developer Portal.
2. Open the Ford Connect entry and choose **Reconfigure**. Reauth, from
   **Settings > Repairs** or a failed sign-in, works the same way.
3. Pick the new credentials when asked, then sign in with Ford. With
   only one set of credentials there is no choice: that one is used.
4. Delete the old credentials under **Application credentials**; no
   entry uses them any more.

The entry, its entities and their history stay. The vehicle must be the
same one; signing in for another vehicle aborts. Reconfigure also reads
the vehicle's details again, such as make, model and engine type.

## Entities

The integration adds one device for the vehicle, named after it, with
its VIN as serial number.

Only entities the vehicle supports are added: when it is set up, the
integration checks which values the vehicle reports. A value the
vehicle stops reporting later leaves its entity without a state; one it
starts reporting appears after a reload.

Battery, charging, departure and trip entities need a known engine type,
currently only battery electric (`BEV`). For any other engine type the
integration adds only the values every vehicle shares and shows a
repair under **Settings > Repairs** naming the engine type. Please
[open an issue](https://github.com/darkrain-nl/ford-connect/issues) with
it and your diagnostics so it can be supported.

### Sensors

- **State of charge**: the high-voltage battery, in percent.
- **Range**: the electric range the vehicle estimates.
- **Maximum range**: the range the vehicle estimates for a full battery.
- **Energy remaining**: the usable energy left in the high-voltage
  battery, in kWh.
- **Battery temperature**: the high-voltage battery's temperature.
- **Battery power**: the power going into the high-voltage battery,
  positive while charging and negative while it supplies the car. Next
  to **Charging power** it shows what the car uses itself, such as
  battery heating.
- **Charge status**: the charging state as the vehicle shows it.
- **Charging power**: the charger's output, its voltage times its
  current.
- **Time to full charge**: when the battery will be full, while it is
  charging.
- **Next departure**: the next enabled departure time from the FordPass
  app, or unknown when departure times are off.
- **Next departure preconditioning**: the preconditioning level set for
  the next departure: `off`, `low`, `medium` or `high`.
- **Preconditioning**: what the car conditions right now: `off`,
  `cabin_conditioning` or `battery_conditioning`.
- **Cabin temperature**: the temperature inside the car. Ford reports
  it only while the car preconditions; otherwise it is unknown.
- **Odometer**: never goes down. A reading of zero or lower than the
  last one is ignored, as the API sometimes sends one.
- **Outside temperature**.
- **Ignition**: `off`, `accessory` or `on`.
- **Gear lever**: such as `park`, `reverse`, `neutral` or `drive`.
- **Trip range regenerated**: the range won back by regenerative
  braking on the current or last trip.

Diagnostic sensors:

- **Actual state of charge**: the battery's real state of charge, next
  to the displayed one in **State of charge**.
- **Charge station power type**: `ac_basic`, `ac_smart`, `dc_fast` or
  `wireless`.
- **Charge station communication**: the link between the car and the
  charge station, such as `station_ready`, `charging` or
  `charging_paused`.

- **12 V battery**: the state of charge of the 12 V battery.
- **12 V battery voltage**.
- **Tire pressure front left, front right, rear left, rear right**: one
  per wheel the vehicle reports.
- **Last update**: when Ford last received data from the vehicle.

In automations, use the state value of **Charge status** rather than the
name shown in the UI:

| Value | Shown as |
| :--- | :--- |
| `not_plugged_in` | Not plugged in |
| `in_progress` | Charging |
| `scheduled` | Scheduled |
| `paused` | Paused |
| `stopped` | Stopped |
| `completed` | Completed |
| `fault` | Fault |
| `station_not_compatible` | Station not compatible |
| `station_not_detected` | Station not detected |
| `discharging` | Discharging |
| `not_ready` | Not ready |

### Binary sensors

- **Lock**: on when the vehicle is unlocked.
- **Doors**: on when any door, including the tailgate, is open.
- **Hood**: on when the hood is open.
- **Windows**: on when any window is open.
- **Plug**: on when a charging cable is connected.
- **Tire pressure**: on when a tire pressure is low or the tire pressure
  system reports a fault.

### Calendar

**Departures**: every enabled departure time from the FordPass app, as
an event without duration, from today on. Ford does not report actual
departures, so earlier days stay empty. The description names the
preconditioning level when one is set. Empty when departure times are
off.

### Device tracker

The vehicle's last GPS position.

## Data updates

The integration polls Ford every 60 seconds. The vehicle itself reports
about every 5 minutes while awake, every minute while DC fast charging,
and stops about 30 minutes after it is switched off when it is not
plugged in. Values then stay at the last report: check **Last update**
to see how old they are.

Not every value is sent with every report. The lock, doors, windows,
hood, tires and the 12 V state of charge are often only sent on events
such as locking or switching off, so they can be hours older than
**Last update**, for example while the vehicle charges. The debug log
names the values that lag behind.

Ford limits how often its API may be called, and now and then refuses
a poll or fails one with a server error. A single refused or failed
poll keeps the last values. When two polls in a row fail, the entities
become unavailable; after two refusals the integration tries again
after 30 seconds.

Ford sometimes sends an incomplete departure schedule for a few minutes,
for example just before a drive. When departures disappear, the last
schedule is kept until they have been gone for 10 minutes. Switching a
departure off in the FordPass app therefore shows up 10 minutes later.
New and changed times show up right away.

## Known limitations

- Doors and windows are reported together: the API does not tell the
  doors on one side apart from those on the other.
- Running this integration next to another one that uses the same Ford
  application shares its rate limit, and polls may be refused.

## Troubleshooting

### Signing in ends on an error page from Ford

Check that the redirect URL of your Ford application matches
`<your Home Assistant URL>/auth/ford_connect/callback` exactly, with the
URL you opened Home Assistant with.

### Reporting an issue

Download the diagnostics from the integration entry's menu and attach
them to your issue. They hold the vehicle's details and latest
telemetry as Ford sends them, including values the integration does not
use yet, plus the token's expiry and the last update error. Tokens, the
VIN, the vehicle ID and the location are left out.

### Debug logging

Enable debug logging from the integration entry's menu, reproduce the
problem, then disable it to download the log. It shows each request to
Ford with its status and duration, rate limit responses, which values
the vehicle did not report or has not updated for over an hour, the
departure times whenever they change, and what the integration decided
at setup. Tokens, the VIN and the location are not logged.

## Removing the integration

Remove it from **Settings > Devices & services** like any other
integration. You can also remove the application credentials under
**Settings > Devices & services > Application credentials**.

## Development

```shell
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

See [RELEASING.md](RELEASING.md) for how to publish a release.
