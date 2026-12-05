# Changelog

## 0.1.1 (2026-12-05)

- README: the charger figure says it switched off above the 60 % upper limit; "Not published" names what `ha/` does
  publish. The export script now pins the figure links itself.

## 0.1.0 (2026-12-05)

First public release, exported from the private home repository.

- Panel page (ES5, one file) with floors, areas and labels from Home Assistant, swipe between floors, detail
  sheets and release notes.
- Render test against an invented demo house, three viewports, 800 ms first-render budget.
- MDM: NanoMDM, SCEP and Caddy compose file, enrollment profile builder, kiosk profile, battery bridge.
- Home Assistant: charger logic for the wall iPad, iPad battery sensors fed by the MDM bridge, panel telemetry
  script.
- Data: first-render times per iPad model and one day of battery and charger readings.
