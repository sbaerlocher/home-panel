# Checks for tools/generate.py. Run: python3 tools/test_generate.py
import contextlib
import io
import os
import tempfile

import yaml

from generate import icon_ref, card_to_widget, span, generate, slug, load_icons, main, load_dashboard, device_name


def test_icon_ref():
    assert icon_ref("mdi:weather-partly-cloudy") == "${mdi_weather_partly_cloudy}"


def test_mapping():
    w = []
    assert card_to_widget({"type": "light", "entity": "light.wohnzimmer_wohnzimmer", "name": "Wohnzimmer", "icon": "mdi:sofa"}, "c", w) == \
        ("dimmer", {"label": "Wohnzimmer", "icon": "${mdi_sofa}", "entity": "light.wohnzimmer_wohnzimmer"})
    assert card_to_widget({"type": "tile", "entity": "switch.x", "icon": "mdi:power"}, "c", w) == \
        ("toggle", {"label": "switch.x", "icon": "${mdi_power}", "entity": "switch.x"})
    assert card_to_widget({"type": "tile", "entity": "cover.storen", "name": "Storen"}, "c", w)[0] == "cover"
    assert card_to_widget({"type": "media-control", "entity": "media_player.wz"}, "c", w) == ("media", {"entity": "media_player.wz"})
    assert card_to_widget({"type": "entity", "entity": "sensor.tiefenau_abfahrt_panel", "icon": "mdi:bus"}, "c", w) == \
        ("info", {"icon": "${mdi_bus}", "entity": "sensor.tiefenau_abfahrt_panel"})
    assert card_to_widget({"type": "sensor", "entity": "sensor.feuchte", "icon": "mdi:thermometer", "unit": "%"}, "c", w)[1]["unit"] == "%%"
    assert card_to_widget({"type": "clock", "clock_size": "medium"}, "c", w) == ("clock", {"style": "text_title"})
    assert card_to_widget({"type": "clock", "clock_size": "large"}, "c", w) == ("clock", {})
    assert card_to_widget({"type": "clock", "clock_size": "small"}, "c", w) == ("clock", {"style": "text_value"})
    assert w == []


def test_button():
    w = []
    assert card_to_widget({"type": "button", "name": "Alle Lichter aus", "icon": "mdi:lightbulb-group-off",
                           "tap_action": {"action": "perform-action", "perform_action": "light.turn_off",
                                          "target": {"entity_id": "light.alle_raume"}}}, "c", w) == \
        ("action", {"label": "Alle Lichter aus", "icon": "${mdi_lightbulb_group_off}", "entity": "light.alle_raume", "action": "light.turn_off"})
    assert card_to_widget({"type": "button", "entity": "scene.wohnzimmer_wohnzimmer_hell", "name": "Wohnz. hell", "icon": "mdi:sofa"}, "c", w)[1] == \
        {"label": "Wohnz. hell", "icon": "${mdi_sofa}", "entity": "scene.wohnzimmer_wohnzimmer_hell"}
    assert card_to_widget({"type": "button", "icon": "mdi:sofa", "tap_action": {"perform_action": "light.turn_off",
                           "target": {"entity_id": ["light.a", "light.b"]}}}, "c", w) is None
    assert len(w) == 1


def test_navigate():
    w = []
    nav = {"type": "button", "name": "Szenen", "icon": "mdi:palette",
           "tap_action": {"action": "navigate", "navigation_path": "/casa-panel/szenen"}}
    assert card_to_widget(nav, "c", w) == ("action", {"label": "Szenen", "icon": "${mdi_palette}", "target_page": "szenen"})
    for path in ("/casa-panel/szenen/", "/casa-panel/szenen?edit=1", "#szenen"):
        assert card_to_widget({**nav, "tap_action": {"action": "navigate", "navigation_path": path}}, "c", w)[1]["target_page"] == "szenen"
    no_name = {"type": "button", "icon": "mdi:arrow-left", "entity": "scene.x",
               "tap_action": {"action": "navigate", "navigation_path": "/casa-panel/start"}}
    assert card_to_widget(no_name, "c", w) == ("action", {"label": "start", "icon": "${mdi_arrow_left}", "target_page": "start"})
    assert w == []
    for tap in ({"action": "navigate"}, {"action": "navigate", "navigation_path": ""}):
        assert card_to_widget({"type": "button", "icon": "mdi:sofa", "tap_action": tap}, "c", w) is None
    assert len(w) == 2 and "navigation_path" in w[-1]
    assert card_to_widget({"type": "button", "tap_action": {"action": "navigate", "navigation_path": "/x/y"}}, "c", w) is None  # icon required


def test_navigate_target_check():
    nav = lambda p: {"type": "button", "name": "Go", "icon": "mdi:sofa",
                     "tap_action": {"action": "navigate", "navigation_path": p}}
    dash = {"views": [{"path": "start", "cards": [nav("/casa-panel/szenen"), nav("/casa-panel/gibtsnicht")]},
                      {"path": "szenen", "cards": [nav("/casa-panel/start")]}]}
    out, w = generate(dash, "demo", {"mdi_sofa"})
    assert 'target_page: "szenen"' in out and 'target_page: "gibtsnicht"' in out
    assert [m for m in w if "is no generated page" in m] == \
        ["views[0].cards[1] (type: button): target_page gibtsnicht is no generated page"]


def test_span_and_skips():
    # The panel grid has two columns: Lovelace columns < 12 take one, the rest both.
    assert span({"type": "button", "grid_options": {"columns": 6}}) == 1
    assert span({"type": "button", "grid_options": {"columns": 12}}) == 2
    assert span({"type": "button"}) == 2
    w = []
    assert card_to_widget({"type": "picture", "image": "x.png"}, "views[0].cards[3]", w) is None
    assert w[-1].startswith("views[0].cards[3] (type: picture): ")
    assert card_to_widget({"type": "tile", "entity": "light.x"}, "c", w) is None          # icon required
    n = len(w)
    assert card_to_widget({"type": "entity", "entity": "sensor.x", "icon": "mdi:bus", "visibility": [{"condition": "state"}]}, "c", w) is not None
    assert len(w) == n + 1 and "visibility" in w[-1]


def test_review_fixes():
    w = []
    btn = lambda tap, **kw: card_to_widget({"type": "button", "icon": "mdi:sofa", "entity": "light.x", "tap_action": tap, **kw}, "c", w)
    # legacy `service` key is read, unsupported actions are skipped, plain toggle on a light is skipped
    assert btn({"action": "call-service", "service": "light.turn_off"})[1]["action"] == "light.turn_off"
    for tap in ({"action": "navigate"}, {"action": "more-info"}, {"action": "toggle"}):
        assert btn(tap) is None
    assert len(w) == 3
    # target wins over the display entity
    assert btn({"perform_action": "script.turn_on", "target": {"entity_id": "script.nacht"}})[1]["entity"] == "script.nacht"
    # `$` is escaped in label and unit
    assert btn({"perform_action": "a.b"}, name="Preis $strom")[1]["label"] == "Preis $$strom"
    assert card_to_widget({"type": "sensor", "entity": "sensor.x", "icon": "mdi:bus", "unit": "$"}, "c", w)[1]["unit"] == "$$"
    # clock visibility is reported
    n = len(w)
    card_to_widget({"type": "clock", "visibility": [{"condition": "state"}]}, "c", w)
    assert len(w) == n + 1
    # page ids: collisions, reserved keys, empty slug, leading digit; bad views and sections; empty heading
    out, w = generate({"views": [{"title": "Licht"}, {"title": "Licht"}, {"title": "Theme"}, {"title": "日本"},
                                 {"title": "2OG"}, "ruhe", {"title": "S", "visible": [1], "sections": [None, {"visibility": [1]}]},
                                 {"title": "H", "cards": [{"type": "heading"}, {"type": "heading", "heading": "Echt"}]}]},
                      "demo", set())
    for pid in ("licht", "licht_2", "theme_2", "view_3", "v2og"):
        assert f'  {pid}: !include' in out, pid
    assert 'id: "h", title: "Echt"' in out
    for text in ("views[5]", "views[6]: visible", "sections[0]", "sections[1]: visibility", "no text"):
        assert any(text in m for m in w), text
    # HA tags are ignored and reported instead of failing the load
    data, tw = load_dashboard("views:\n  - path: a\n    cards: !include cards.yaml\n  - !secret x\n")
    assert data["views"][0]["cards"] is None and len(tw) == 2 and any("!include" in t for t in tw)
    # device name
    assert device_name("flur-panel") == "flur-panel"
    try:
        device_name("Flur: Panel")
        assert False
    except Exception as e:
        assert "lowercase" in str(e)


DASH = {"views": [
    {"title": "Ruhe", "path": "ruhe", "cards": [
        {"type": "clock", "clock_size": "large"},
        {"type": "entity", "entity": "sensor.tiefenau_abfahrt_panel", "icon": "mdi:bus"}]},
    {"title": "Szenen", "path": "szenen", "type": "sections", "sections": [
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Szenen"},
            {"type": "button", "entity": "scene.wohnzimmer_wohnzimmer_hell", "name": 'Wohnz. "hell": 1',
             "icon": "mdi:sofa", "grid_options": {"columns": 6}},
            {"type": "heading", "heading": "Zweite"}]}]},
    {"title": "Küche & Licht", "cards": [{"type": "entity", "entity": "sensor.x", "icon": "mdi:unknown-icon"}]}]}


def test_generate():
    out, w = generate(DASH, "demo", {"mdi_bus", "mdi_sofa"})
    assert "  name: demo\n" in out and "  board: jc4880p443-v3\n" in out and "  theme: core/theme\n" in out
    assert "  min_version: 2026.12.0\n" in out
    assert "  status: !include ../core/status.yaml\n" in out
    assert '  ruhe: !include { file: ../core/widgets/page.yaml, vars: { id: "ruhe", rows: [CONTENT, CONTENT] } }\n' in out
    assert '  ruhe_1: !include { file: ../core/widgets/clock.yaml, vars: { id: "ruhe_1", page: "ruhe", row: "0", col_span: "2" } }\n' in out
    assert '  ruhe_2: !include { file: ../core/widgets/info.yaml, vars: { id: "ruhe_2", page: "ruhe", row: "1", col_span: "2", icon: "${mdi_bus}", entity: "sensor.tiefenau_abfahrt_panel" } }\n' in out
    assert '  szenen: !include { file: ../core/widgets/page.yaml, vars: { id: "szenen", title: "Szenen", rows: [CONTENT, CONTENT] } }\n' in out
    assert 'szenen_1: !include { file: ../core/widgets/action.yaml, vars: { id: "szenen_1", page: "szenen", row: "1", label: "Wohnz. \\"hell\\": 1"' in out
    assert '  kuche_licht: !include' in out
    assert any("Zweite" in m for m in w)                 # second heading reported
    assert any("mdi_unknown_icon" in m for m in w)       # icon missing in icons.yaml reported, line kept
    assert '"${mdi_unknown_icon}"' in out
    assert out.index("  ruhe:") < out.index("  ruhe_1:") < out.index("  szenen:")

    class Loader(yaml.SafeLoader):
        pass
    Loader.add_constructor("!include", lambda l, n: l.construct_mapping(n, deep=True)
                           if isinstance(n, yaml.MappingNode) else l.construct_scalar(n))
    yaml.load(out, Loader=Loader)                         # output parses as YAML


def test_grid_packing():
    # Two half-width cards share a row, a full-width card takes the next one.
    half = {"type": "button", "entity": "scene.x", "icon": "mdi:sofa", "grid_options": {"columns": 6}}
    full = {"type": "button", "entity": "scene.y", "icon": "mdi:sofa"}
    out, _ = generate({"views": [{"path": "p", "cards": [half, half, full, half]}]}, "demo", {"mdi_sofa"})
    assert 'rows: [CONTENT, CONTENT, CONTENT]' in out
    assert 'vars: { id: "p_1", page: "p", row: "0", label:' in out
    assert 'vars: { id: "p_2", page: "p", row: "0", col: "1", label:' in out
    assert 'vars: { id: "p_3", page: "p", row: "1", col_span: "2", label:' in out
    assert 'vars: { id: "p_4", page: "p", row: "2", label:' in out


def test_slug_and_empty():
    assert slug("start-seite") == "start_seite"
    assert slug("Küche & Licht") == "kuche_licht"
    for bad in ({}, {"views": []}):
        try:
            generate(bad, "demo", set())
            assert False
        except ValueError:
            pass


def test_load_icons():
    icons = load_icons(os.path.join(os.path.dirname(__file__), "..", "core", "fonts", "icons.yaml"))
    assert "mdi_bus" in icons and "mdi_sofa" in icons


def test_main():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "dash.yaml")
        with open(p, "w") as f:
            f.write("views:\n  - path: ruhe\n    cards:\n      - type: clock\n")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            assert main([p, "demo"]) == 0
        assert "ruhe_1: !include" in out.getvalue()
        with open(p, "w") as f:
            f.write("title: leer\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            assert main([p, "demo"]) == 1
        assert out.getvalue() == ""


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
