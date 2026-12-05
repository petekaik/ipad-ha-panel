"""Writes tests/fixture.json: an invented two-floor demo house in the shape of Home Assistant's WebSocket answers.
The render test serves it from a stub socket, so no real home is needed or described. Run: python3 tests/demo_fixture.py"""
import json
from pathlib import Path

T = "2026-12-01T12:00:00+00:00"
FLOORS = [("alakerta", "Alakerta", 0), ("ylakerta", "Yläkerta", 1)]
AREAS = [("olohuone", "Olohuone", "alakerta"), ("keittio", "Keittiö", "alakerta"),
         ("makuuhuone", "Makuuhuone", "ylakerta"), ("tyohuone", "Työhuone", "ylakerta"), ("piha", "Piha", None)]
states, ents = [], []


def add(eid, state, area=None, labels=(), **attrs):
    states.append({"entity_id": eid, "state": state, "attributes": attrs, "last_changed": T, "last_reported": T,
                   "last_updated": T, "context": {"id": "x", "parent_id": None, "user_id": None}})
    e = {"ei": eid, "pl": "demo", "lb": list(labels)}
    if area:
        e["ai"] = area
    ents.append(e)


dim = dict(supported_color_modes=["brightness"], color_mode="brightness", supported_features=32)
add("light.olohuone_katto", "on", "olohuone", brightness=180, friendly_name="Katto", **dim)
add("light.olohuone_lukuvalo", "off", "olohuone", brightness=None, friendly_name="Lukuvalo", **dim)
add("light.keittio_katto", "off", "keittio", brightness=None, friendly_name="Katto", **dim)
add("light.keittio_tyotaso", "on", "keittio", brightness=255, friendly_name="Työtaso", **dim)
add("light.makuuhuone_katto", "off", "makuuhuone", brightness=None, friendly_name="Katto", **dim)
add("light.tyohuone_poyta", "on", "tyohuone", brightness=120, friendly_name="Pöytä", **dim)
add("light.piha_valot", "off", "piha", brightness=None, friendly_name="Pihavalot", **dim)
add("cover.olohuone_verho", "open", "olohuone", current_position=100, device_class="shade", friendly_name="Verho",
    supported_features=15)
add("cover.makuuhuone_verho", "closed", "makuuhuone", current_position=0, device_class="shade", friendly_name="Verho",
    supported_features=15)
add("media_player.olohuone_kaiutin", "playing", "olohuone", volume_level=0.3, is_volume_muted=False,
    media_title="Demo", source="Radio", source_list=["Radio", "TV"], friendly_name="Kaiutin", supported_features=152463)
add("climate.makuuhuone_lattia", "heat", "makuuhuone", current_temperature=22.5, temperature=23, min_temp=5,
    max_temp=40, hvac_modes=["off", "heat"], friendly_name="Lattialämmitys", supported_features=1)
for a, t in (("olohuone", 21.4), ("keittio", 22.0), ("makuuhuone", 20.8), ("tyohuone", 21.9), ("piha", -3.2)):
    add(f"sensor.{a}_lampotila", str(t), a, device_class="temperature", unit_of_measurement="°C",
        state_class="measurement", friendly_name="Lämpötila")
add("switch.tyohuone_tuuletin", "off", "tyohuone", ["paneeli"], friendly_name="Tuuletin")
add("weather.koti", "cloudy", temperature=-3.2, temperature_unit="°C", humidity=85, friendly_name="Sää")
add("person.asukas_a", "home", friendly_name="Asukas A")
add("person.asukas_b", "not_home", friendly_name="Asukas B")
add("alarm_control_panel.koti", "disarmed", friendly_name="Hälytys", supported_features=3)
add("script.paneeli_telemetria", "off", friendly_name="Paneelin telemetria")

fx = {
    "get_states": states,
    "config/floor_registry/list": [{"aliases": [], "floor_id": f, "icon": None, "level": lv, "name": n} for f, n, lv in FLOORS],
    "config/area_registry/list": [{"aliases": [], "area_id": a, "floor_id": f, "icon": None, "labels": [], "name": n,
                                   "picture": None} for a, n, f in AREAS],
    "config/entity_registry/list_for_display": {"entity_categories": {"0": "config", "1": "diagnostic"}, "entities": ents},
    "config/device_registry/list": [],
}
Path(__file__).with_name("fixture.json").write_text(json.dumps(fx, ensure_ascii=False, indent=1) + "\n")
print(f"fixture.json: {len(states)} entities, {len(AREAS)} areas, {len(FLOORS)} floors")
