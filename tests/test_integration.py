"""End-to-end tests against a mocked Atomberg API."""

from __future__ import annotations

import copy
from datetime import UTC, date, time
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.atomberg_home import sleep_window
from custom_components.atomberg_home.const import DOMAIN

from .conftest import ANALYTICS, BASE, DEV, DEVICES, FAN, LOCK, STATE

DATA = {"api_key": "k", "refresh_token": "r"}


def _calls(mock, path):
    return [c for c in mock.mock_calls if c[1].path.endswith(path)]


def _eid(hass: HomeAssistant, platform: str, device_id: str, key: str) -> str:
    """Find an entity by unique id; generated entity ids differ between HA versions."""
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{device_id}_{key}"
    )
    assert entity_id, f"{platform} {key} is not registered"
    return entity_id


async def _cloud_flow(hass: HomeAssistant):
    """Start setup and choose the Atomberg account route."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "cloud"}
    )


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, data=DATA, unique_id="x", options={"local_udp": False}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow(hass: HomeAssistant, api_mock) -> None:
    result = await _cloud_flow(hass)
    assert result["type"] is FlowResultType.FORM
    # The new entry is set up straight away; don't open the real UDP port.
    with patch("custom_components.atomberg_home.local.LocalDevices.start"):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
        # Several devices on the account: pick which ones to load.
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "devices"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"devices": []}
        )
        assert result["errors"] == {"base": "no_devices_selected"}
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"devices": [DEV]}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["access_token"] == "acc"
    assert result["options"] == {"devices": [DEV]}
    # Only the purifier is loaded; the fan and lock are left out.
    assert hass.states.get(_eid(hass, "sensor", DEV, "tank_tds")) is not None
    assert not hass.states.async_entity_ids("fan")


async def test_config_flow_groups_by_wifi(hass: HomeAssistant, api_mock) -> None:
    """Devices on several Wi-Fi networks: pick the network first, then devices."""
    wifi = {DEV: "Home A", FAN: "Home B"}  # the lock reports no Wi-Fi name
    devices = copy.deepcopy(DEVICES)
    for d in devices["message"]["devices_list"]:
        if d["device_id"] in wifi:
            d["metadata"] = {"ssid": wifi[d["device_id"]]}
    api_mock.clear_requests()
    api_mock.get(
        f"{BASE}/get_access_token",
        json={"status": "Success", "message": {"access_token": "acc"}},
    )
    api_mock.get(f"{BASE}/get_list_of_devices", json=devices)
    api_mock.get(f"{BASE}/get_device_state", json=STATE)
    api_mock.get(f"{BASE}/get_device_analytics", json=ANALYTICS)

    def options(result, key):
        return result["data_schema"].schema[key].config["options"]

    result = await _cloud_flow(hass)
    with patch("custom_components.atomberg_home.local.LocalDevices.start"):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
        assert result["step_id"] == "networks"
        assert [o["label"] for o in options(result, "networks")] == [
            "Home A: Kitchen Purifier",
            "Home B: Bedroom Fan",
            "Unknown Wi-Fi: Front Door",
        ]
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": []}
        )
        assert result["errors"] == {"base": "no_networks_selected"}
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": ["Home A"]}
        )
        assert result["step_id"] == "devices"
        assert [o["value"] for o in options(result, "devices")] == [DEV]
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {"devices": [DEV]}
    assert not hass.states.async_entity_ids("fan")

    # Configure still offers every device, labelled with its network.
    entry = result["result"]
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert [o["label"] for o in options(result, "devices")] == [
        "Home A: Kitchen Purifier (Water purifier, Kitchen)",
        "Home B: Bedroom Fan (Fan, Bedroom)",
        "Unknown Wi-Fi: Front Door (Lock)",
    ]


async def test_options_deselect_removes_device(hass: HomeAssistant, api_mock) -> None:
    from homeassistant.helpers import device_registry as dr

    entry = await _setup(hass)
    registry = dr.async_get(hass)
    fan_entry = er.async_get(hass).async_get(_eid(hass, "fan", FAN, "fan"))
    assert registry.async_get(fan_entry.device_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "cloud"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "devices": [DEV, LOCK],
            "scan_interval": 20,
            "analytics_interval": 6,
            "local_udp": False,
        },
    )
    await hass.async_block_till_done()
    assert entry.options["devices"] == [DEV, LOCK]
    assert registry.async_get(fan_entry.device_id) is None
    assert not hass.states.async_entity_ids("fan")


async def test_config_flow_bad_auth(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(
        f"{BASE}/get_access_token",
        status=401,
        json={"status": "Error", "message": "bad"},
    )
    result = await _cloud_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
    assert result["errors"] == {"base": "invalid_auth"}


async def test_entities(hass: HomeAssistant, api_mock) -> None:
    entry = await _setup(hass)

    assert hass.states.get(_eid(hass, "sensor", DEV, "input_tds")).state == "412.0"
    assert hass.states.get(_eid(hass, "sensor", DEV, "tank_tds")).state == "96.5"
    assert (
        hass.states.get(_eid(hass, "sensor", DEV, "current_mode")).state == "adaptive"
    )
    choke = hass.states.get(_eid(hass, "sensor", DEV, "choking_faults"))
    assert choke.state == "RO_CHOKE, POST_RO_CHOKE"
    assert choke.attributes["descriptions"][0] == "RO membrane choked"
    assert hass.states.get(_eid(hass, "sensor", DEV, "system_faults")).state == "ok"
    assert hass.states.get(_eid(hass, "sensor", DEV, "water_saved")).state == "1284.5"
    assert (
        hass.states.get(_eid(hass, "binary_sensor", DEV, "filter_choke")).state == "on"
    )
    assert (
        hass.states.get(_eid(hass, "binary_sensor", DEV, "valve_fault")).state == "off"
    )
    assert (
        hass.states.get(_eid(hass, "binary_sensor", DEV, "system_problem")).state
        == "off"
    )
    assert hass.states.get(_eid(hass, "select", DEV, "mode")).state == "adaptive"
    assert (
        hass.states.get(_eid(hass, "select", DEV, "fallback_mode")).state
        == "tastetune_75_125"
    )
    assert hass.states.get(_eid(hass, "number", DEV, "tds_threshold")).state == "180"
    assert hass.states.get(_eid(hass, "switch", DEV, "sleep_mode")).state == "on"
    assert hass.states.get(_eid(hass, "switch", DEV, "idle_sleep")).state == "off"

    # Quota: setup used token + device list + state + analytics = 4 calls (all devices).
    assert len(api_mock.mock_calls) == 4
    # Access token was cached into the entry.
    assert entry.data["access_token"] == "acc"


async def test_commands(hass: HomeAssistant, api_mock) -> None:
    await _setup(hass)

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": _eid(hass, "select", DEV, "mode"), "option": "vacay"},
        blocking=True,
    )
    sent = _calls(api_mock, "send_command")
    assert sent[-1][2] == {"device_id": DEV, "command": {"mode": 10}}
    # Optimistic update, no extra poll.
    assert hass.states.get(_eid(hass, "select", DEV, "mode")).state == "vacay"
    assert len(_calls(api_mock, "get_device_state")) == 1

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": _eid(hass, "number", DEV, "tds_threshold"), "value": 220},
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {"tds_threshold": 220}

    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": _eid(hass, "switch", DEV, "sleep_mode")},
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {"sleep_mode": 0}

    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": _eid(hass, "switch", DEV, "sleep_mode")},
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {
        "sleep_mode": 1,
        "start_utc": 63000,
        "stop_utc": 88200,
    }


def test_sleep_window_roundtrip() -> None:
    ist = ZoneInfo("Asia/Kolkata")
    d = date(2026, 12, 7)
    # 23:00 IST = 17:30 UTC = 63000 s
    assert sleep_window.to_api(time(23, 0), ist, d) == 63000
    assert sleep_window.from_api(63000, ist, d) == time(23, 0)
    # Raw epoch values work too (only time of day is used).
    assert sleep_window.from_api(1767304800, UTC, d) == time(22, 0)
    assert sleep_window.from_api(None, ist) is None


async def test_fan_and_lock(hass: HomeAssistant, api_mock) -> None:
    await _setup(hass)
    fan = hass.states.get(_eid(hass, "fan", FAN, "fan"))
    assert fan.state == "on"
    assert fan.attributes["percentage"] == 66  # speed 4 of 6
    light = hass.states.get(_eid(hass, "light", FAN, "fan_light"))
    assert light.state == "on"
    assert light.attributes["color_temp_kelvin"] == 6500
    assert light.attributes["brightness"] == 204
    assert hass.states.get(_eid(hass, "select", FAN, "fan_timer")).state == "1h"
    assert hass.states.get(_eid(hass, "sensor", FAN, "timer_remaining")).state == "48"
    assert hass.states.get(_eid(hass, "sensor", FAN, "fan_energy")).state == "41.2"

    await hass.services.async_call(
        "fan",
        "set_percentage",
        {"entity_id": _eid(hass, "fan", FAN, "fan"), "percentage": 100},
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2] == {
        "device_id": FAN,
        "command": {"speed": 6},
    }
    await hass.services.async_call(
        "light",
        "turn_on",
        {
            "entity_id": _eid(hass, "light", FAN, "fan_light"),
            "color_temp_kelvin": 3900,
            "brightness_pct": 50,
        },
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {
        "brightness": 50,
        "light_mode": "daylight",
    }
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": _eid(hass, "select", FAN, "fan_timer"), "option": "6h"},
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {"timer": 4}
    assert hass.states.get(_eid(hass, "sensor", FAN, "timer_remaining")).state == "360"

    # Lock
    assert hass.states.get(_eid(hass, "sensor", LOCK, "battery")).state == "87"
    assert hass.states.get(_eid(hass, "sensor", LOCK, "unlocks")).state == "412"
    assert hass.states.get(_eid(hass, "binary_sensor", LOCK, "auto_lock")).state == "on"
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": _eid(hass, "button", LOCK, "guest_pin")},
        blocking=True,
    )
    pin = _calls(api_mock, "get_lock_dynamic_pin")[-1]
    assert pin[2] == {"device_id": LOCK}
    from homeassistant.components import persistent_notification as pn

    texts = [n["message"] for n in pn._async_get_or_create_notifications(hass).values()]
    assert any("0482913455" in t for t in texts)

    lock = er.async_get(hass).async_get(_eid(hass, "sensor", LOCK, "battery"))
    resp = await hass.services.async_call(
        DOMAIN,
        "create_guest_pin",
        {"device_id": lock.device_id},
        blocking=True,
        return_response=True,
    )
    assert resp["pin"] == "0482913455"


def test_local_udp_decoding() -> None:
    from custom_components.atomberg_home.local import LocalFans

    got = []
    lf = LocalFans(lambda d, s: got.append((d, s)))
    lf.handle(b"6867258b9d78I1", "192.0.2.50")
    assert lf.ip_for("6867258B9D78") == "192.0.2.50"
    # power on (0x10), led (0x20), speed 3, brightness 60 (0x3C00), cool (0x08) + warm (0x8000)
    value = 0x10 | 0x20 | 3 | (60 << 8) | 0x08 | 0x8000
    payload = (
        '{"device_id":"6867258b9d78","message_id":"m1","state_string":"%d,1,B,END"}'
        % value
    )
    lf.handle(payload.encode().hex().encode(), "192.0.2.50")
    lf.handle(payload.encode().hex().encode(), "192.0.2.50")  # duplicate ignored
    assert len(got) == 1
    dev, st = got[0]
    assert dev == "6867258b9d78"
    assert st["power"] and st["led"] and not st["sleep_mode"]
    assert st["last_recorded_speed"] == 3
    assert st["last_recorded_brightness"] == 60
    assert st["last_recorded_color"] == "daylight"


async def test_fan_command_goes_local_when_seen(hass: HomeAssistant, api_mock) -> None:
    entry = await _setup(hass)
    coordinator = entry.runtime_data
    from custom_components.atomberg_home.local import LocalFans

    sent = []

    class FakeTransport:
        def sendto(self, data, addr):
            sent.append((data, addr))

    coordinator.local = LocalFans(coordinator._on_local_state)
    coordinator.local._transport = FakeTransport()
    coordinator.local.handle(b"6867258b9d78I1", "192.0.2.50")
    before = len(_calls(api_mock, "send_command"))
    await hass.services.async_call(
        "fan", "turn_off", {"entity_id": _eid(hass, "fan", FAN, "fan")}, blocking=True
    )
    assert sent == [(b'{"power": false}', ("192.0.2.50", 5600))]
    assert len(_calls(api_mock, "send_command")) == before  # no cloud call, no quota
    assert hass.states.get(_eid(hass, "fan", FAN, "fan")).state == "off"

    # A UDP state broadcast updates HA immediately.
    value = 0x10 | 0x20 | 2
    msg = (
        '{"device_id":"6867258b9d78","message_id":"x","state_string":"%d,END"}' % value
    )
    coordinator.local.handle(msg.encode().hex().encode(), "192.0.2.50")
    await hass.async_block_till_done()
    assert hass.states.get(_eid(hass, "fan", FAN, "fan")).state == "on"
    assert hass.states.get(_eid(hass, "fan", FAN, "fan")).attributes["percentage"] == 33


def _purifier_state_string(bypass: int = 0) -> str:
    vals = ["0"] * 61
    vals[17] = "1"  # mode ADAPTIVE
    vals[6] = "212"  # input TDS
    vals[41] = "48"  # output TDS shown by the app
    vals[16] = "600000"
    vals[19] = "1555100"  # lifetime mL
    vals[26] = "143640"  # UV seconds -> 39.9 h
    vals[44] = "933613"
    vals[45] = str(bypass)
    return ",".join(vals)


def test_local_purifier_decoding() -> None:
    from custom_components.atomberg_home.local import LocalDevices

    got = []
    ld = LocalDevices(lambda d, s: got.append((d, s)), purifiers={"A0764EE4210C"})
    msg = '{"device_id":"a0764ee4210c","message_id":"p1","state_string":"%s"}' % (
        _purifier_state_string(1)
    )
    ld.handle(msg.encode().hex().encode(), "192.0.2.149")
    noise = '{"device_id":"a0764ee4210c","message_id":"p2","state_string":"No command detected in the message"}'
    ld.handle(noise.encode().hex().encode(), "192.0.2.149")
    assert len(got) == 1
    st = got[0][1]
    assert st["bypass_water_check"] is True
    assert st["mode"] == 1 and st["input_tds"] == 212 and st["tank_tds"] == 48
    assert st["local_uv_runtime_hours"] == 39.9
    assert st["local_lifetime_liters"] == 1555.1
    assert st["local_water_saved_liters"] == round(
        (3 * 600000 + 1.5 * 933613) / 1000, 2
    )


async def test_skip_flow_check_local(hass: HomeAssistant, api_mock) -> None:
    from custom_components.atomberg_home.local import LocalDevices

    sent = []

    class FakeTransport:
        def sendto(self, data, addr):
            sent.append((data, addr))

        def close(self):
            pass

    async def fake_start(self, port=5625):
        self._transport = FakeTransport()

    entry = MockConfigEntry(
        domain=DOMAIN, data=DATA, unique_id="x", options={"local_udp": True}
    )
    entry.add_to_hass(hass)
    with patch.object(LocalDevices, "start", fake_start):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    coordinator = entry.runtime_data
    sw = _eid(hass, "switch", DEV, "skip_flow_check")
    assert hass.states.get(sw).state == "unavailable"  # not heard on the LAN yet

    msg = '{"device_id":"%s","message_id":"q1","state_string":"%s"}' % (
        DEV,
        _purifier_state_string(0),
    )
    coordinator.local.handle(msg.encode().hex().encode(), "192.0.2.149")
    await hass.async_block_till_done()
    assert hass.states.get(sw).state == "off"
    assert (
        hass.states.get(_eid(hass, "sensor", DEV, "lifetime_consumption")).state
        == "1555.1"
    )
    assert hass.states.get(_eid(hass, "sensor", DEV, "uv_runtime")).state == "39.9"

    before = len(_calls(api_mock, "send_command"))
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": sw}, blocking=True
    )
    assert sent == [(b'{"bypass_water_check": true}', ("192.0.2.149", 5600))]
    assert len(_calls(api_mock, "send_command")) == before  # never goes to the cloud
    assert hass.states.get(sw).state == "on"

    # A cloud poll must not wipe the local-only value.
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(sw).state == "on"


async def test_purifier_local_state_is_requested(hass: HomeAssistant, api_mock) -> None:
    """Purifiers stay silent until commanded, so ask for the status when one appears."""
    from custom_components.atomberg_home.local import LocalDevices

    sent = []

    class FakeTransport:
        def sendto(self, data, addr):
            sent.append((data, addr))

        def close(self):
            pass

    async def fake_start(self, port=5625):
        self._transport = FakeTransport()

    entry = MockConfigEntry(
        domain=DOMAIN, data=DATA, unique_id="x", options={"local_udp": True}
    )
    entry.add_to_hass(hass)
    with patch.object(LocalDevices, "start", fake_start):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert sent == []  # not heard yet

    # First beacon: ask for the status.
    request = (b'{"read": 1}', ("192.0.2.149", 5600))
    beacon = f"{DEV}_W2".encode()
    coordinator.local.handle(beacon, "192.0.2.149")
    assert sent == [request]
    coordinator.local.handle(beacon, "192.0.2.149")
    assert sent == [request]  # beacons come every second; don't flood

    # No answer (lost packet): ask again after a while, then wait longer.
    asked_at, tries = coordinator._local_asked[DEV]
    coordinator._local_asked[DEV] = (asked_at - 11, tries)
    coordinator.local.handle(beacon, "192.0.2.149")
    assert sent == [request] * 2
    asked_at, tries = coordinator._local_asked[DEV]
    coordinator._local_asked[DEV] = (asked_at - 11, tries)
    coordinator.local.handle(beacon, "192.0.2.149")
    assert sent == [request] * 2

    # A fan beacon never triggers a request.
    coordinator.local.handle(f"{FAN}I1".encode(), "192.0.2.50")
    assert sent == [request] * 2

    # Answered: quiet until the status is old.
    msg = '{"device_id":"%s","message_id":"r1","state_string":"%s"}' % (
        DEV,
        _purifier_state_string(0),
    )
    coordinator.local.handle(msg.encode().hex().encode(), "192.0.2.149")
    coordinator.data[DEV].state["tds_threshold"] = 180
    coordinator.local.handle(beacon, "192.0.2.149")
    assert sent == [request] * 2
    coordinator.data[DEV].state["local_seen_at"] = 0
    coordinator.local.handle(beacon, "192.0.2.149")
    assert sent == [request] * 3

    # Reads unanswered twice: also re-send the threshold it already has.
    coordinator._local_asked[DEV] = (0.0, 2)
    coordinator.local.handle(beacon, "192.0.2.149")
    assert sent[-2:] == [request, (b'{"tds_threshold": 180}', ("192.0.2.149", 5600))]


async def test_purifier_heard_before_first_poll(hass: HomeAssistant, api_mock) -> None:
    """A purifier heard while setup is still loading must be asked afterwards."""
    from custom_components.atomberg_home.local import LocalDevices

    sent = []

    class FakeTransport:
        def sendto(self, data, addr):
            sent.append(data)

        def close(self):
            pass

    async def fake_start(self, port=5625):
        self._transport = FakeTransport()
        self.handle(f"{DEV}_W2".encode(), "192.0.2.149")

    entry = MockConfigEntry(
        domain=DOMAIN, data=DATA, unique_id="x", options={"local_udp": True}
    )
    entry.add_to_hass(hass)
    with patch.object(LocalDevices, "start", fake_start):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    entry.runtime_data.local.handle(f"{DEV}_W2".encode(), "192.0.2.149")
    assert sent == [b'{"read": 1}']


# Counters read from a real W2; the app showed the percentages below that day.
_W2_COUNTERS = {
    16: "846206.75",
    19: "1555062",
    24: "775670",
    25: "779045",
    26: "143650",
    27: "82648",
    29: "7844",
    40: "2100429.00",
    44: "441197.81",
}


def _w2_state_string(**changes: str) -> str:
    vals = ["0"] * 61
    for idx, value in {
        **_W2_COUNTERS,
        **{int(k[1:]): v for k, v in changes.items()},
    }.items():
        vals[idx] = value
    return ",".join(vals)


def test_filter_health_matches_the_app() -> None:
    from custom_components.atomberg_home.local import decode_purifier_state

    state = decode_purifier_state(_w2_state_string())
    assert state["local_filter_health"] == {
        "pre_filter": 92,
        "sediment_filter": 92,
        "pre_carbon_filter": 92,
        "ro_membrane": 97,
        "uf_membrane": 94,
        "uv_lamp": 100,
        "pump": 99,
        "alkaliser": 88,
    }
    assert state["local_tank_level_liters"] == 7.84


def test_filter_health_limits() -> None:
    from custom_components.atomberg_home.local import decode_purifier_state

    # New unit: uses the plain RO/UF counters until 100 scaled litres.
    new = decode_purifier_state(
        _w2_state_string(_40="0", _44="0", _24="500000", _25="250000")
    )["local_filter_health"]
    assert new["pre_filter"] == 95  # (2 * 500 + 250) / 25000
    assert new["ro_membrane"] == 96  # 500 / 12500
    # Worn out: never below zero.
    worn = decode_purifier_state(_w2_state_string(_19="99000000"))
    assert worn["local_filter_health"]["alkaliser"] == 0
    # A value the purifier didn't send is left out, not shown as 0 or 100.
    missing = decode_purifier_state(_w2_state_string(_27="?"))
    assert "pump" not in missing["local_filter_health"]


async def test_filter_health_entities(hass: HomeAssistant, api_mock) -> None:
    from custom_components.atomberg_home.local import LocalDevices

    entry = MockConfigEntry(
        domain=DOMAIN, data=DATA, unique_id="x", options={"local_udp": True}
    )
    entry.add_to_hass(hass)
    with patch.object(LocalDevices, "start"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    coordinator = entry.runtime_data
    ro = _eid(hass, "sensor", DEV, "health_ro_membrane")
    assert hass.states.get(ro).state == "unknown"
    msg = '{"device_id":"%s","message_id":"h1","state_string":"%s"}' % (
        DEV,
        _w2_state_string(),
    )
    coordinator.local.handle(msg.encode().hex().encode(), "192.0.2.149")
    await hass.async_block_till_done()
    assert hass.states.get(ro).state == "97"
    assert hass.states.get(_eid(hass, "sensor", DEV, "tank_level")).state == "7.84"
    # A cloud poll must not wipe them.
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ro).state == "97"


async def _setup_with_local_status(hass: HomeAssistant, message_id: str, **changes):
    from custom_components.atomberg_home.local import LocalDevices

    entry = MockConfigEntry(
        domain=DOMAIN, data=DATA, unique_id="x", options={"local_udp": True}
    )
    entry.add_to_hass(hass)
    with patch.object(LocalDevices, "start"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    await _local_status(hass, entry, message_id, **changes)
    return entry


async def _local_status(hass: HomeAssistant, entry, message_id: str, **changes) -> None:
    msg = '{"device_id":"%s","message_id":"%s","state_string":"%s"}' % (
        DEV,
        message_id,
        _w2_state_string(**changes),
    )
    entry.runtime_data.local.handle(msg.encode().hex().encode(), "192.0.2.149")
    await hass.async_block_till_done()


async def test_filter_replaced_button(hass: HomeAssistant, api_mock) -> None:
    entry = await _setup_with_local_status(hass, "b1")
    pre = _eid(hass, "sensor", DEV, "health_pre_filter")
    sediment = _eid(hass, "sensor", DEV, "health_sediment_filter")
    assert hass.states.get(pre).state == "92"
    assert hass.states.get(pre).attributes["replaced_at"] is None

    with patch.object(entry.runtime_data.local, "send") as send:
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": _eid(hass, "button", DEV, "replaced_pre_filter")},
            blocking=True,
        )
    send.assert_not_called()  # nothing goes to the purifier
    assert not _calls(api_mock, "send_command")
    assert hass.states.get(pre).state == "100"
    assert hass.states.get(pre).attributes["replaced_at"]
    # Only that part changes, even though the pre-filters share a counter.
    assert hass.states.get(sediment).state == "92"

    # 2500 more litres: 10% of its life used since the replacement.
    await _local_status(hass, entry, "b2", _40="4600429")
    assert hass.states.get(pre).state == "90"
    assert hass.states.get(sediment).state == "82"


async def test_filter_replaced_survives_restart(
    hass: HomeAssistant, api_mock, hass_storage
) -> None:
    entry = await _setup_with_local_status(hass, "c1")
    # A purifier from another account, saved after this one was set up.
    hass_storage["atomberg_home.filter_replacements"] = {
        "version": 1,
        "minor_version": 1,
        "key": "atomberg_home.filter_replacements",
        "data": {"other": {"pump": {"at": 1, "counters": {}, "previous": None}}},
    }
    await entry.runtime_data.async_filter_replaced(DEV, "alkaliser")
    stored = hass_storage["atomberg_home.filter_replacements"]["data"]
    assert "pump" in stored["other"]
    assert stored[DEV]["alkaliser"]["counters"]["19"] == 1555062

    # Removing and adding the integration again keeps it too.
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    await _setup_with_local_status(hass, "c2")
    assert hass.states.get(_eid(hass, "sensor", DEV, "health_alkaliser")).state == "100"


async def test_reset_filter_service_and_undo(hass: HomeAssistant, api_mock) -> None:
    entry = await _setup_with_local_status(hass, "d1")
    sensor = _eid(hass, "sensor", DEV, "health_uf_membrane")
    purifier = er.async_get(hass).async_get(sensor).device_id
    lock = er.async_get(hass).async_get(_eid(hass, "sensor", LOCK, "battery")).device_id

    async def reset(device: str = purifier, **extra) -> None:
        await hass.services.async_call(
            DOMAIN,
            "reset_filter",
            {"device_id": device, "part": "uf_membrane", **extra},
            blocking=True,
        )

    with pytest.raises(HomeAssistantError):
        await reset(undo=True)  # nothing to undo
    with pytest.raises(HomeAssistantError):
        await reset(device=lock)
    await reset()
    assert hass.states.get(sensor).state == "100"
    await _local_status(hass, entry, "d2", _25="1979045")  # +1200 L = 10%
    assert hass.states.get(sensor).state == "90"
    await reset()  # pressed by mistake
    assert hass.states.get(sensor).state == "100"
    await reset(undo=True)
    assert hass.states.get(sensor).state == "90"
    await reset(undo=True)
    assert hass.states.get(sensor).state == "84"  # original: 1979 of 12000 L


async def test_filter_replaced_needs_a_local_status(
    hass: HomeAssistant, api_mock
) -> None:
    from custom_components.atomberg_home.local import LocalDevices

    entry = MockConfigEntry(
        domain=DOMAIN, data=DATA, unique_id="x", options={"local_udp": True}
    )
    entry.add_to_hass(hass)
    with patch.object(LocalDevices, "start"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    button = _eid(hass, "button", DEV, "replaced_pump")
    assert hass.states.get(button).state == "unavailable"
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.async_filter_replaced(DEV, "pump")


async def test_dashboard_cards_registered(hass: HomeAssistant) -> None:
    """The bundled cards file is served and added to every dashboard."""
    from unittest.mock import AsyncMock, MagicMock  # noqa: PLC0415

    from custom_components.atomberg_home import (  # noqa: PLC0415
        CARDS_FILE,
        CARDS_URL,
        _async_register_cards,
    )

    assert CARDS_FILE.is_file()
    hass.http = MagicMock(async_register_static_paths=AsyncMock())
    hass.config.components.add("frontend")
    with patch(
        "homeassistant.components.frontend.add_extra_js_url"
    ) as add_js:
        await _async_register_cards(hass)
    paths = hass.http.async_register_static_paths.call_args[0][0]
    assert paths[0].url_path == CARDS_URL
    assert add_js.call_args[0][1].startswith(f"{CARDS_URL}?v=")


async def test_dashboard_cards_skipped_without_frontend(hass: HomeAssistant) -> None:
    from custom_components.atomberg_home import _async_register_cards  # noqa: PLC0415

    hass.http = None
    await _async_register_cards(hass)  # no error


# --- Local-only setup (no Atomberg account) ---------------------------------

_FOUND = {
    DEV: {"ip": "192.0.2.149", "series": "_W2"},
    FAN: {"ip": "192.0.2.50", "series": "R1"},
}


def _fake_lan(sent: list):
    """A LocalDevices.start that hears both devices; the purifier answers reads."""

    async def fake_start(self, port=5625):
        owner = self

        class FakeTransport:
            def sendto(self, data, addr):
                sent.append((data, addr))
                if data == b'{"read": 1}':
                    msg = '{"device_id":"%s","message_id":"%s","state_string":"%s"}' % (
                        DEV,
                        f"m{len(sent)}",
                        _purifier_state_string(0),
                    )
                    owner.handle(msg.encode().hex().encode(), addr[0])

            def close(self):
                pass

        self._transport = FakeTransport()
        self.handle(f"{DEV}_W2".encode(), "192.0.2.149")
        self.handle(f"{FAN}R1".encode(), "192.0.2.50")

    return fake_start


async def test_local_config_flow(hass: HomeAssistant, aioclient_mock) -> None:
    from custom_components.atomberg_home.local import LocalDevices

    sent: list = []
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with (
        patch("custom_components.atomberg_home.config_flow.discover", return_value={}),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "local"}
        )
    assert result["errors"] == {"base": "no_local_devices"}
    with (
        patch(
            "custom_components.atomberg_home.config_flow.discover", return_value=_FOUND
        ),
        patch.object(LocalDevices, "start", _fake_lan(sent)),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["step_id"] == "local"
        labels = [
            o["label"]
            for o in result["data_schema"].schema["devices"].config["options"]
        ]
        assert labels == [
            f"Fan R1 ({FAN}, 192.0.2.50)",
            f"Water purifier W2 ({DEV}, 192.0.2.149)",
        ]
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"devices": [DEV, FAN]}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "connection": "local",
        "local_devices": [
            {"device_id": DEV, "device_type": "water_purifier", "series": "W2"},
            {"device_id": FAN, "device_type": "fan", "series": "R1"},
        ],
    }
    # Readings arrive over the LAN; the Atomberg API is never called.
    assert not aioclient_mock.mock_calls
    assert hass.states.get(_eid(hass, "sensor", DEV, "input_tds")).state == "212"
    assert hass.states.get(_eid(hass, "sensor", DEV, "health_pre_filter")) is not None
    assert hass.states.get(_eid(hass, "binary_sensor", DEV, "online")).state == "on"
    assert hass.states.get(_eid(hass, "fan", FAN, "fan")) is not None
    # Cloud-only entities are left out.
    reg = er.async_get(hass)
    assert hass.states.get(_eid(hass, "binary_sensor", DEV, "filter_choke")).state == "off"
    assert hass.states.get(_eid(hass, "sensor", DEV, "system_faults")).state == "ok"
    assert not reg.async_get_entity_id("sensor", DOMAIN, f"{FAN}_fan_energy")

    # Commands go straight to the device.
    sent.clear()
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": _eid(hass, "select", DEV, "mode"), "option": "ro_only"},
        blocking=True,
    )
    assert sent[0] == (b'{"mode": 0}', ("192.0.2.149", 5600))

    # A second local setup is refused.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "local"}
    )
    assert result["type"] is FlowResultType.ABORT


async def test_local_device_unheard_raises(hass: HomeAssistant) -> None:
    from custom_components.atomberg_home.local import LocalDevices

    async def silent_start(self, port=5625):
        class T:
            def sendto(self, data, addr):
                pass

            def close(self):
                pass

        self._transport = T()

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local",
        data={
            "connection": "local",
            "local_devices": [{"device_id": FAN, "device_type": "fan", "series": "R1"}],
        },
    )
    entry.add_to_hass(hass)
    with patch.object(LocalDevices, "start", silent_start):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert hass.states.get(_eid(hass, "binary_sensor", FAN, "online")).state == "off"
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "fan", "turn_on", {"entity_id": _eid(hass, "fan", FAN, "fan")}, blocking=True
        )


async def test_switch_cloud_setup_to_local(hass: HomeAssistant, api_mock) -> None:
    from custom_components.atomberg_home.local import LocalDevices

    entry = await _setup(hass)
    tds_entity = _eid(hass, "sensor", DEV, "tank_tds")
    result = await hass.config_entries.options.async_init(entry.entry_id)
    sent: list = []
    api_mock.clear_requests()
    with patch.object(LocalDevices, "start", _fake_lan(sent)):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                "devices": [DEV, FAN, LOCK],
                "scan_interval": 20,
                "analytics_interval": 6,
                "local_udp": False,
                "go_local": True,
            },
        )
        await hass.async_block_till_done()
    assert entry.data["connection"] == "local"
    assert "api_key" not in entry.data
    assert entry.unique_id == "local"
    assert sorted(d["device_id"] for d in entry.data["local_devices"]) == sorted([DEV, FAN])
    # Same entities as before (names and history kept), now fed locally.
    assert _eid(hass, "sensor", DEV, "tank_tds") == tds_entity
    assert hass.states.get(tds_entity).state == "48"
    assert not _calls(api_mock, "get_device_state")


async def test_switch_to_local_while_not_loaded(
    hass: HomeAssistant, api_mock
) -> None:
    """Quota used up, so the account entry can't load: switching still keeps devices."""
    from custom_components.atomberg_home.local import LocalDevices

    entry = await _setup(hass)
    tds_entity = _eid(hass, "sensor", DEV, "tank_tds")
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    sent: list = []
    with patch.object(LocalDevices, "start", _fake_lan(sent)):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                "scan_interval": 20,
                "analytics_interval": 6,
                "local_udp": False,
                "go_local": True,
            },
        )
        await hass.async_block_till_done()
    assert entry.data["connection"] == "local"
    assert sorted(d["device_id"] for d in entry.data["local_devices"]) == sorted(
        [DEV, FAN]
    )
    # It starts straight away, now without the account.
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert _eid(hass, "sensor", DEV, "tank_tds") == tds_entity
    assert hass.states.get(tds_entity).state == "48"


def test_local_fault_decoding() -> None:
    from custom_components.atomberg_home.local import decode_purifier_state

    vals = _purifier_state_string(0).split(",")
    vals[22] = "9"  # RO + alkaliser choked
    vals[23] = str(1 << 14 | 1 << 15)  # no water, valve 3
    vals[42] = "0"
    vals[51] = "1"
    st = decode_purifier_state(",".join(vals))
    choking, system = st["choking_faults"], st["system_faults"]
    assert choking["codes"] == ["RO_CHOKE", "POST_RO_CHOKE"]
    assert choking["filter_choke"] and choking["sv_fault"]
    assert system["codes"] == ["NO_WATER", "SV3_FAULT", "TANK_FULL"]
    assert not system["healthy"]
    assert st["diagnostic_faults"]["healthy"]

    # Healthy, tank not full; values from bit 26 up are ignored like the app does.
    vals[22], vals[23], vals[51] = "0", str(1 << 26), "0"
    st = decode_purifier_state(",".join(vals))
    assert st["choking_faults"]["healthy"] and not st["choking_faults"]["filter_choke"]
    assert st["system_faults"]["codes"] == []
    assert st["system_faults"]["unknown_bits"] == 1 << 26


async def test_local_fault_entities(hass: HomeAssistant) -> None:
    from custom_components.atomberg_home.local import LocalDevices

    sent: list = []
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local",
        data={
            "connection": "local",
            "local_devices": [
                {"device_id": DEV, "device_type": "water_purifier", "series": "W2"}
            ],
        },
    )
    entry.add_to_hass(hass)
    with patch.object(LocalDevices, "start", _fake_lan(sent)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    vals = _purifier_state_string(0).split(",")
    vals[22], vals[23], vals[51] = "1", str(1 << 14), "1"
    msg = '{"device_id":"%s","message_id":"f1","state_string":"%s"}' % (
        DEV,
        ",".join(vals),
    )
    entry.runtime_data.local.handle(msg.encode().hex().encode(), "192.0.2.149")
    await hass.async_block_till_done()
    state = lambda key: hass.states.get(_eid(hass, "binary_sensor", DEV, key)).state  # noqa: E731
    assert state("filter_choke") == "on"
    assert state("no_water") == "on"
    assert state("tank_full") == "on"
    assert state("system_problem") == "on"
    assert state("valve_fault") == "off"
    assert hass.states.get(_eid(hass, "sensor", DEV, "choking_faults")).state == "RO_CHOKE"


async def test_filling_follows_the_purifier_state(hass: HomeAssistant, api_mock) -> None:
    """Position 13 is 1 while the purifier fills its tank (seen live on a W2)."""
    entry = await _setup_with_local_status(hass, "f1", _13="1", _29="9295")
    filling = _eid(hass, "binary_sensor", DEV, "filling")
    assert hass.states.get(filling).state == "on"
    # Over the rated 8 L: the level keeps rising while filling.
    assert hass.states.get(_eid(hass, "sensor", DEV, "tank_level")).state == "9.29"
    await _local_status(hass, entry, "f2", _13="0")
    assert hass.states.get(filling).state == "off"
    # A cloud poll must not wipe it.
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(filling).state == "off"


async def test_refresh_button_reads_locally(hass: HomeAssistant, api_mock) -> None:
    entry = await _setup_with_local_status(hass, "r1")
    button = _eid(hass, "button", DEV, "refresh")
    assert hass.states.get(button).state != "unavailable"
    with patch.object(entry.runtime_data.local, "send", return_value=True) as send:
        await hass.services.async_call(
            "button", "press", {"entity_id": button}, blocking=True
        )
    send.assert_called_once_with(DEV, {"read": 1})
    assert not _calls(api_mock, "send_command")
