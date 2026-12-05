# ipad-ha-panel

Two old iPads, an iPad Air from 2013 stuck on iOS 12 and a 2018 iPad, run as wall panels for Home Assistant.
App stores no longer offer an iOS 12 client, so the panel is one hand-written web page that still runs on
Safari 12. A small self-hosted MDM locks each iPad to that page, and Home Assistant decides when its charger
plug is on so the battery is not kept at 100 % all year.

## What is here

| Part | What it does | Files |
|---|---|---|
| Panel page | One HTML file, plain ES5, no build step and no framework. Talks to Home Assistant over its WebSocket API. Tabs per floor, tiles per room, taken from HA's floors, areas and labels, so nothing in the page names a home. Swipe between floors, detail sheets, release notes behind ⓘ. | [panel/index.html](panel/index.html) |
| Render test | Playwright loads the page against a stub WebSocket that answers from an invented demo house, in three screen sizes. Fails on any page error, horizontal overflow, request to another origin, unintended service call, or a first render over 800 ms. | [tests/render_test.mjs](tests/render_test.mjs), [tests/demo_fixture.py](tests/demo_fixture.py) |
| Kiosk profile | Sends an MDM profile that hides every built-in app except Safari and Settings, and adds a full-screen web clip of the panel (iPadOS 17) or only the restrictions (iOS 12, where a hand-made clip keeps the dark status bar). | [mdm/kiosk.py](mdm/kiosk.py) |
| MDM server | NanoMDM, SCEP and Caddy in Docker on a home NAS, plus a bridge that asks each iPad for its battery every 30 minutes and posts it to Home Assistant. | [mdm/](mdm/) |
| Charger logic | A template sensor decides whether the charger plug should be on and says why: stale reading, panel offline, emergency (at or below the floor), upper limit, charging up to it, lower limit, cheapest electricity hour, or waiting. An automation makes the plug follow it. | [ha/panel_charger.yaml](ha/panel_charger.yaml) |

The loop that changes this page by itself (an hourly job, a low-cost model building one change a day, gates, a
24-hour canary on one iPad, and automatic rollback) is published separately in
[bounded-home-agents](https://github.com/petekaik/bounded-home-agents). It is linked here, not copied.

## Results so far

| Measure | Value | Source |
|---|---|---|
| First render, iPad Air (2013), iOS 12.5.8 | median 878 ms over 13 boots, 2026-11-21 to 2026-12-05 | [first-render.json#L9](https://github.com/petekaik/ipad-ha-panel/blob/c7216d4eb24f24a58614dab99742382c5b7731e3/data/first-render.json#L9) |
| First render, iPad (2018), iPadOS 17.7.11 | median 506 ms over 18 boots, same period | [first-render.json#L10](https://github.com/petekaik/ipad-ha-panel/blob/c7216d4eb24f24a58614dab99742382c5b7731e3/data/first-render.json#L10) |
| Charger switched off above the upper limit (60 %) | battery 100 %, plug off at 08:18 UTC when the logic went live | [charger-day.json#L21](https://github.com/petekaik/ipad-ha-panel/blob/c7216d4eb24f24a58614dab99742382c5b7731e3/data/charger-day.json#L21), [L48](https://github.com/petekaik/ipad-ha-panel/blob/c7216d4eb24f24a58614dab99742382c5b7731e3/data/charger-day.json#L48) |
| Charger switched on at the floor | battery 25 %, plug on at 11:47 UTC (emergency charge) | [charger-day.json#L30](https://github.com/petekaik/ipad-ha-panel/blob/c7216d4eb24f24a58614dab99742382c5b7731e3/data/charger-day.json#L30), [L49](https://github.com/petekaik/ipad-ha-panel/blob/c7216d4eb24f24a58614dab99742382c5b7731e3/data/charger-day.json#L49) |
| A weak charger lost to the screen | with the plug on, the battery still fell from 25 % to 1 % in 4 hours; after a stronger charger it rose from 1 % to 47 % in 2.5 hours | [charger-day.json#L30-L43](https://github.com/petekaik/ipad-ha-panel/blob/c7216d4eb24f24a58614dab99742382c5b7731e3/data/charger-day.json#L30-L43) |

The median hides a long tail: the slowest boots (8.6 to 159 s) are boots where the page waited on the login
screen or the iPad was asleep. The data files are exported from the private home system's telemetry and history
with a script there, so they record what happened but cannot be checked against the original here.

## Not measured

- How long the charger logic keeps the battery inside its band. There is one day of data so far, and on that
  day the battery was outside the band most of the time (a full battery at start-up, then a charger too weak).
- Whether the "cheapest hour" branch saves anything. It has not fired yet.
- Battery wear. The point of the band is a longer battery life, which takes months to see.

## Run the checks

```
cd tests
npm ci
npx playwright install chromium
python3 demo_fixture.py
node lint.mjs
node render_test.mjs
python3 test_kiosk.py
```

## How it was made

Built with AI agents as co-developers. Agents wrote most of the page, the tests, the MDM scripts and the charger
template. Petteri Kaikkonen chose the architecture (one ES5 file instead of a framework, a self-hosted MDM instead of
a hosted one, the decision kept in one sensor with a reason), set the limits, reviewed every change and decided
what ships. The panel's own text is in Finnish, the language of the home.

## Not published

The private home repository: the rest of the house's configuration and entity names (the few in `ha/` belong
to the panel and its charger), network details, device identifiers and the raw telemetry.
