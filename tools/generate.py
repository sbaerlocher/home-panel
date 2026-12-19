"""Proof of concept: turn a Lovelace dashboard (YAML) into a device file.

Usage: python3 tools/generate.py <dashboard.yaml> <name> > devices/<name>.yaml

Each view becomes a `page`, each card a widget from core/widgets, mapped
after the "Bausteine" table in README.md. Cards outside that table are
reported on stderr and skipped, never translated silently.
"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import yaml

# Lovelace card type -> widget. `tile` turns into `cover` for cover entities.
CARD_TO_WIDGET = {
    "light": "dimmer",
    "button": "action",
    "tile": "toggle",
    "media-control": "media",
    "entity": "info",
    "sensor": "tile",
    "clock": "clock",
}
RESERVED_IDS = {"board", "theme", "interfaces", "status"}  # package keys in HEADER
# Lovelace default tap is toggle; for these domains that equals the widget default turn_on.
ACTIVATE_DOMAINS = {"scene", "script", "button"}
NEEDS_LABEL = {"action", "toggle", "dimmer", "cover"}
NEEDS_ICON = {"action", "toggle", "dimmer", "info", "tile"}
CLOCK_STYLE = {"small": "text_value", "medium": "text_title"}  # large = widget default


def icon_ref(icon: str) -> str:
    """mdi:foo-bar -> ${mdi_foo_bar}, the substitution in core/fonts/icons.yaml."""
    return "${" + icon.replace(":", "_").replace("-", "_") + "}"


def esc(text: str) -> str:
    """ESPHome reads `$` as a substitution; `$$` is a literal dollar."""
    return text.replace("$", "$$")


def span(card: dict) -> int:
    """Panel columns a card covers: the panel grid has two, Lovelace twelve."""
    columns = (card.get("grid_options") or {}).get("columns")
    return 1 if isinstance(columns, int) and columns < 12 else 2


def navigate_widget(card: dict, tap: dict, prefix: str, warn: list[str]) -> tuple[str, dict] | None:
    """Button with tap_action navigate -> action showing a page, no HA call.

    The target is the last segment of navigation_path: the dashboard prefix
    (/casa-panel/szenen) carries no information on a panel.
    """
    path = str(tap.get("navigation_path") or "").split("?")[0]
    head, _, fragment = path.partition("#")
    target = slug((head or fragment).rstrip("/").split("/")[-1])
    if not target:
        warn.append(prefix + "navigate without navigation_path, skipped")
        return None
    if not card.get("icon"):
        warn.append(prefix + "no icon, action needs one, skipped")
        return None
    return "action", {"label": esc(card.get("name") or target), "icon": icon_ref(card["icon"]), "target_page": target}


def card_to_widget(card: dict, where: str, warn: list[str]) -> tuple[str, dict] | None:
    """Map one card to (widget, vars) without id/page/grid cell.

    Returns None when the card is skipped; the reason goes to `warn`.
    """
    prefix = f"{where} (type: {card.get('type')}): "
    widget = CARD_TO_WIDGET.get(card.get("type"))
    if widget is None:
        warn.append(prefix + "card type not supported, skipped")
        return None
    if widget == "clock":
        if card.get("visibility"):
            warn.append(prefix + "visibility not supported, widget always shown")
        style = CLOCK_STYLE.get(card.get("clock_size"))
        return widget, ({"style": style} if style else {})

    entity = card.get("entity")
    action = None
    if widget == "action":
        tap = card.get("tap_action") or {}
        if tap.get("action") == "navigate":
            return navigate_widget(card, tap, prefix, warn)
        action = tap.get("perform_action") or tap.get("service")  # `service` is the legacy key
        kind = tap.get("action") or ("perform-action" if action else "toggle")
        if kind == "call-service":
            kind = "perform-action"
        target = (tap.get("target") or {}).get("entity_id")
        if isinstance(target, list):
            warn.append(prefix + "tap_action with several entities not supported, skipped")
            return None
        if kind not in ("perform-action", "toggle") or (kind == "perform-action" and not action):
            warn.append(prefix + f"tap_action {kind} not supported, skipped")
            return None
        entity = (target if action else None) or entity or target
        if not action and entity and entity.split(".")[0] not in ACTIVATE_DOMAINS:
            warn.append(prefix + "toggle needs the toggle widget (tile), skipped")
            return None
    if not entity:
        warn.append(prefix + "no entity, skipped")
        return None
    if widget == "toggle" and entity.startswith("cover."):
        widget = "cover"
    if widget in NEEDS_ICON and not card.get("icon"):
        warn.append(prefix + f"no icon, {widget} needs one, skipped")
        return None

    v = {}
    if widget in NEEDS_LABEL:
        v["label"] = esc(card.get("name") or entity)
    if widget in NEEDS_ICON:
        v["icon"] = icon_ref(card["icon"])
    v["entity"] = entity
    if widget in ("info", "tile") and card.get("attribute"):
        v["attribute"] = card["attribute"]
    if widget == "tile" and card.get("unit"):
        v["unit"] = esc(card["unit"]).replace("%", "%%")
    if action:
        v["action"] = action
    if card.get("visibility"):
        warn.append(prefix + "visibility not supported, widget always shown")
    return widget, v


HEADER = """\
# Generated by tools/generate.py from a Lovelace dashboard. Do not edit by hand, regenerate instead.

substitutions:
  name: {name}
  friendly_name: {friendly_name}
  board: jc4880p443-v3
  # core/theme (neutral) or themes/<name>
  theme: core/theme

esphome:
  name: ${{name}}
  friendly_name: ${{friendly_name}}
  min_version: 2026.12.0

packages:
  board: !include ../core/board/${{board}}.yaml
  theme: !include ../${{theme}}.yaml
  interfaces: !include ../core/interfaces.yaml
  status: !include ../core/status.yaml
"""
VAR_ORDER = ("id", "page", "title", "rows", "row", "col", "col_span",
             "label", "icon", "entity", "attribute", "unit", "action", "target_page", "style")


def slug(text: str) -> str:
    """Id-safe name: lowercase ASCII, digits and single underscores."""
    s = unicodedata.normalize("NFKD", text.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def widget_line(widget: str, v: dict) -> str:
    parts = []
    for key in VAR_ORDER:
        if key not in v:
            continue
        # rows is a list of grid sizes (CONTENT, FR(1)) and must stay unquoted.
        value = "[" + ", ".join(v[key]) + "]" if key == "rows" else json.dumps(str(v[key]), ensure_ascii=False)
        parts.append(f"{key}: {value}")
    return f"  {v['id']}: !include {{ file: ../core/widgets/{widget}.yaml, vars: {{ {', '.join(parts)} }} }}\n"


def view_cards(view: dict, i: int, warn: list[str]):
    """(where, card) for masonry `cards` and `sections[].cards` alike."""
    for j, card in enumerate(view.get("cards") or []):
        yield f"views[{i}].cards[{j}]", card
    for k, section in enumerate(view.get("sections") or []):
        if not isinstance(section, dict):
            warn.append(f"views[{i}].sections[{k}]: not a section, skipped")
            continue
        if section.get("visibility"):
            warn.append(f"views[{i}].sections[{k}]: visibility not supported, section always shown")
        for j, card in enumerate(section.get("cards") or []):
            yield f"views[{i}].sections[{k}].cards[{j}]", card


def generate(dashboard: dict, name: str, icons: set[str]) -> tuple[str, list[str]]:
    """Device file text plus warnings. Raises ValueError without views."""
    views = dashboard.get("views") if isinstance(dashboard, dict) else None
    if not isinstance(views, list) or not views:
        raise ValueError("dashboard has no views")
    warn: list[str] = []
    out = [HEADER.format(name=name, friendly_name=name.replace("-", " ").title())]
    used = set(RESERVED_IDS)
    pages, targets = set(), []
    for i, view in enumerate(views):
        if not isinstance(view, dict):
            warn.append(f"views[{i}]: not a view, skipped")
            continue
        if view.get("visible"):
            warn.append(f"views[{i}]: visible not supported, view always shown")
        page = slug(str(view.get("path") or view.get("title") or "")) or f"view_{i}"
        if page[0].isdigit():
            page = "v" + page
        base, n = page, 2
        while page in used:
            page, n = f"{base}_{n}", n + 1
        used.add(page)
        pages.add(page)
        title = None
        widgets = []
        for where, card in view_cards(view, i, warn):
            if not isinstance(card, dict):
                warn.append(f"{where}: not a card, skipped")
                continue
            if card.get("type") == "heading":
                text = str(card.get("heading") or "")
                if not text:
                    warn.append(f"{where} (type: heading): no text, skipped")
                elif title is None:
                    title = text
                else:
                    warn.append(f"{where} (type: heading): \"{card.get('heading', '')}\" skipped, "
                                "only the first heading becomes the page title")
                continue
            mapped = card_to_widget(card, where, warn)
            if mapped:
                widgets.append((where, card, *mapped))
                if "target_page" in mapped[1]:
                    targets.append((f"{where} (type: {card.get('type')})", mapped[1]["target_page"]))

        # Grid placement: row 0 holds the page title, so widgets start below it.
        # ponytail: every row is CONTENT; FR(1) rows that spread the page are left to hand edits.
        row, col = (1 if title else 0), 0
        lines = []
        for n, (where, card, widget, v) in enumerate(widgets, 1):
            cell = {"id": f"{page}_{n}", "page": page}
            if span(card) == 2:
                if col:
                    row, col = row + 1, 0
                cell.update(row=row, col_span=2)
                row += 1
            else:
                cell["row"] = row
                if col:
                    cell["col"] = 1
                    row, col = row + 1, 0
                else:
                    col = 1
            icon = v.get("icon")
            if icon and icon[2:-1] not in icons:
                warn.append(f"{where} (type: {card.get('type')}): icon {icon[2:-1]} missing in core/fonts/icons.yaml")
            lines.append(widget_line(widget, {**cell, **v}))
        rows = max(row + (1 if col else 0), 1)
        page_vars = {"id": page, **({"title": title} if title else {}), "rows": ["CONTENT"] * rows}
        out.append("\n" + widget_line("page", page_vars) + "".join(lines))
    # Checked after all views, so a button may point at a later page.
    for where, target in targets:
        if target not in pages:
            warn.append(f"{where}: target_page {target} is no generated page")
    return "".join(out), warn


def load_icons(path: str) -> set[str]:
    """Substitution names of the icon glyphs, e.g. mdi_bus."""
    with open(path, encoding="utf-8") as f:
        subs = (yaml.safe_load(f) or {}).get("substitutions") or {}
    return {k for k in subs if k.startswith("mdi_")}


class DashboardLoader(yaml.SafeLoader):
    """SafeLoader that ignores Home Assistant tags (!include, !secret, ...) and notes them."""

    def __init__(self, stream):
        super().__init__(stream)
        self.tags: list[str] = []


DashboardLoader.add_multi_constructor(
    "!", lambda loader, suffix, node: loader.tags.append(f"line {node.start_mark.line + 1}: !{suffix}"))


def load_dashboard(stream) -> tuple[object, list[str]]:
    """Parsed dashboard plus a warning per ignored tag."""
    loader = DashboardLoader(stream)
    try:
        data = loader.get_single_data()
    finally:
        loader.dispose()
    return data, [f"{t} not resolved, ignored" for t in loader.tags]


def device_name(value: str) -> str:
    if not re.fullmatch(r"[a-z0-9-]+", value):
        raise argparse.ArgumentTypeError("use lowercase letters, digits and hyphens only")
    return value


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Lovelace dashboard (YAML) -> device file on stdout")
    parser.add_argument("dashboard", help="Lovelace dashboard YAML file")
    parser.add_argument("name", type=device_name, help="device name, e.g. korridor-panel")
    args = parser.parse_args(argv)
    try:
        with open(args.dashboard, encoding="utf-8") as f:
            dashboard, tag_warn = load_dashboard(f)
        text, warn = generate(dashboard, args.name, load_icons(Path(__file__).parent.parent / "core/fonts/icons.yaml"))
        warn = tag_warn + warn
    except (OSError, yaml.YAMLError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    for message in warn:
        print(message, file=sys.stderr)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
