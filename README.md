# esphome.wallpanel

ESPHome/LVGL-Firmware für Home-Assistant-Wandpanels. Das Panel zeigt an und meldet, entschieden wird in Home Assistant. Kein eigener C++-Code, nur ESPHome-YAML. Hintergrund und Entscheide: [docs/concept.md](docs/concept.md).

## Aufbau

```
core/
  board/jc4880p443-v3.yaml   Guition JC4880P443 V3 (ESP32-P4 + C6)
  board/esp32-2424s012.yaml  Sunton ESP32-2424S012 (ESP32-C3, rund 240×240)
  board/sdl-480x800.yaml     Vorschau im Fenster auf dem Rechner
  board/sdl-240x240.yaml     Vorschau für das runde Display
  theme.yaml                 Tokens + Stile (neutral, Standard)
  fonts/                     Schriften, Icon-Liste (icons.yaml)
  interfaces.yaml            Schnittstellen zu HA
  status.yaml                Verbindungs-Screen (WLAN, HA)
  widgets/                   Bausteine
themes/sbaerlocher.yaml      alternatives Theme (Rot #9c0001, Space Grotesk)
extras/                      optional: audio, microphone, camera
devices/korridor.yaml        Gerätedatei: welche Bausteine wo
devices/korridor-preview.yaml  dieselbe Gerätedatei mit SDL statt Hardware
devices/eingang.yaml         rundes Panel am Eingang, eine Seite
devices/eingang-preview.yaml   Eingang mit SDL statt Hardware
```

Board und Theme wählt die Gerätedatei per Substitution (`board`, `theme`). Die Vorschau überschreibt `board` und schaltet mit `status_screen: "false"` den Verbindungs-Screen ab.

## Verbindungs-Screen

`core/status.yaml` legt beim Start und bei jedem Verlust von WLAN oder HA-API ein Vollbild über die aktuelle Seite: HA-Icon, Gerätename und Status («WLAN wird verbunden ...», «Kein WLAN», «Home Assistant wird verbunden ...»). Nach dem Start wartet es bis zu 30 s auf das WLAN, bevor es «Kein WLAN» zeigt; bei einem späteren Verlust erscheint «Kein WLAN» sofort. Sobald Home Assistant verbunden ist und Zustände abonniert hat, verschwindet es (ein Log-Viewer allein zählt nicht); darunter liegt die Seite, die HA gewählt hat. Der Screen folgt dem Theme (hell/dunkel). Ist das Hintergrundlicht aus, bleibt er dunkel. Einen Hotspot zur WLAN-Einrichtung gibt es nicht.

## Bausteine

Jeder Baustein ist ein Package, eingebunden per `!include` mit `vars`. Eine Seite ist ein Raster: `rows` listet die Zeilenhöhen, `CONTENT` für die Höhe des Inhalts, `FR(1)` für den Rest der Seite; `columns` ist standardmässig zwei gleich breite Spalten. Gemeinsame vars der übrigen Bausteine: `id` (eindeutig), `page` (id der Seite), `row` (Zeile, Pflicht), `col` (Spalte, Standard `0`), `col_span` (Anzahl Spalten, Standard `1`), `x_align`/`y_align` (Lage in der Zelle, Standard `STRETCH`, bei `clock` `START`/`CENTER`).

| Baustein | Lovelace | vars |
|---|---|---|
| `page` | view | `id`, `title`, `rows`, `columns` |
| `action` | button | `label`, `icon`, `entity` (Skript, Szene), `action` (Standard `homeassistant.turn_on`); mit `target_page` zeigt der Button stattdessen diese Seite, ohne HA |
| `toggle` | tile mit Schalter | `label`, `icon`, `entity` |
| `dimmer` | light | `label`, `icon`, `entity`; Tippen schaltet, lang drücken zeigt den Slider |
| `cover` | tile mit Cover-Features | `label`, `entity` |
| `media` | media-control | `entity` |
| `info` | entity | `icon`, `entity`, `attribute`, `style` |
| `tile` | sensor | `icon`, `entity`, `attribute`, `unit` (`%` als `%%`), `decimals` |
| `clock` | clock | `format` (strftime), `style` |

Icons stehen als `${mdi_*}` in `core/fonts/icons.yaml`; ein neues Icon dort ergänzen. Texte nutzen den Glyphensatz `GF_Latin_Core` (Umlaute, Akzente, `°`).

## Schnittstellen zu Home Assistant

| Richtung | Entität / Aktion | Zweck |
|---|---|---|
| HA → Panel | `light` Hintergrundlicht | Helligkeit, aus (pausiert LVGL) |
| HA → Panel | `select` Seite | Seite anzeigen |
| HA → Panel | `select` Theme | `dunkel` / `hell` |
| HA → Panel | Aktionen `esphome.<name>_wake` / `_sleep` | Bildschirm an / aus |
| Panel → HA | `event` Bedienung | `touch`, `page` |

Nach dem Einbinden in HA in der ESPHome-Integration «Allow the device to perform Home Assistant actions» aktivieren, sonst bleiben alle Buttons ohne Wirkung und ohne Fehlermeldung.

## Voraussetzungen

- ESPHome 2026.12 oder neuer: `python3 -m venv .venv && .venv/bin/pip install esphome`
- Für die Vorschau SDL2 mit `sdl2-config` im `PATH` (Debian/Ubuntu: `libsdl2-dev`, macOS: `brew install sdl2`)
- `cp devices/secrets.example.yaml devices/secrets.yaml` und Werte eintragen. `secrets.yaml` ist gitignored.

## Build

```sh
esphome config devices/korridor.yaml     # Konfiguration prüfen
esphome compile devices/korridor.yaml    # Firmware bauen
```

## SDL-Vorschau

```sh
esphome run devices/korridor-preview.yaml
```

Öffnet ein Fenster mit 480×800, Maus statt Touch. Taste `S` speichert einen Screenshot unter `devices/.esphome/snapshots/`. Der Verbindungs-Screen ist hier aus (`status_screen: "false"`); zum Prüfen seines Layouts vorübergehend auf `"true"` setzen, er zeigt dann «Home Assistant wird verbunden ...». Ohne HA bleiben die Werte leer (`–`). Jede Änderung an Layout, Farben oder Schrift zuerst hier prüfen. Aktueller Stand der Korridor-Seiten, mit Beispielwerten statt HA-Daten: [docs/screenshots/](docs/screenshots/).

## Erster Flash per USB-C

Ersetzt EspControl, einmalig per Kabel.

1. Chip-Revision prüfen: `esptool --chip esp32p4 --port <port> chip-id` muss v3.x zeigen. Bei < v3.0 passt `core/board/jc4880p443-v3.yaml` nicht (`engineering_sample: true` nötig).
2. `esphome compile devices/korridor.yaml`
3. Panel per USB-C (Programmier-Port des P4) anschliessen und flashen, entweder `esphome upload devices/korridor.yaml --device <port>` oder die Datei `devices/.esphome/build/korridor-panel/build/firmware.factory.bin` über web.esphome.io.
4. Erscheint kein Port: ausstecken, **BOOT** gedrückt halten, wieder einstecken, BOOT loslassen.
5. Im Boot-Log prüfen, dass WLAN über den C6 hochkommt. Bootet das Panel in einer Schleife, ist die ESP-Hosted-Firmware auf dem C6 vermutlich zu alt (esphome/esphome#22896).
6. In HA das neue Gerät `korridor-panel` übernehmen und Aktionen erlauben (siehe oben).

## Danach per OTA

```sh
esphome run devices/korridor.yaml --device korridor-panel.local
```

## Als Remote-Package im Device Builder

```yaml
substitutions:
  name: touch-panel
  friendly_name: Touch Panel

packages:
  panel:
    url: https://github.com/sbaerlocher/esphome.wallpanel.git
    ref: main
    files: [devices/korridor.yaml]
```

Die `secrets.yaml` des Device Builders braucht `wifi_ssid`, `wifi_password` und `api_encryption_key`. Dateipfade in den Paketen (Schriften) stehen relativ zur YAML-Datei, die sie deklariert; ESPHome sucht sie dort, wenn sie nicht neben der Hauptdatei liegen.

## Neues Panel

Neue Datei unter `devices/`, `board` und `theme` setzen, neben `interfaces` auch `status: !include ../core/status.yaml` einbinden, Seiten und Bausteine auflisten. Das Grundpaket bleibt unverändert.

## Eingang (rundes Display)

`devices/eingang.yaml` läuft auf dem Sunton ESP32-2424S012 (1.28 Zoll rund, 240×240, ESP32-C3 ohne PSRAM, Strom über USB) und zeigt auf einer Seite Uhrzeit, Busabfahrt, Fensterstatus und «Lichter aus». Die Gerätedatei nutzt das normale Theme und überschreibt nur die Grössen in `substitutions`; `page_pad: "36"` rückt den Inhalt so weit ein, dass er im Kreis liegt. Der Fensterstatus kommt als fertiger Text aus dem HA-Template-Sensor `sensor.fenster_status`; fehlt er, zeigt das Panel `–`. Auf Hardware ist das Board noch nicht geprüft, nur `esphome config`/`compile`.

## Generator (PoC)

Proof of Concept: prüft, ob sich ein Lovelace-Dashboard (YAML) mechanisch in eine Gerätedatei übersetzen lässt. Der Befund ist offen, das Werkzeug ist kein Ersatz für die Gerätedateien von Hand.

```sh
python3 tools/generate.py <dashboard.yaml> <name> > devices/<name>.yaml
esphome config devices/<name>.yaml
```

- Jede View wird eine `page` (id aus `path`, sonst aus `title`), jede Karte ein Baustein nach der Tabelle «Bausteine»; `tile` mit `cover.*` wird `cover`.
- Seitentitel aus der ersten `heading`-Karte der View, weitere Überschriften werden gemeldet.
- Platzierung im Raster: Karten mit `grid_options.columns` unter 12 belegen eine Spalte, zwei davon teilen sich eine Zeile; alle anderen belegen beide Spalten. Alle Zeilen sind `CONTENT`.
- Bekannte Lücken: `style` von `info`, `visibility`, `tap_action` mit `navigate` (`target_page`), `FR(1)`-Zeilen, Karten ausserhalb der Tabelle. Home-Assistant-Tags wie `!include` und `!secret` werden nicht aufgelöst, der Generator meldet sie und ignoriert sie; eine per `!include_dir_list` ausgelagerte Ansicht fehlt also im Ergebnis. Übersprungenes und Fehlendes (z. B. ein Icon, das nicht in `core/fonts/icons.yaml` steht) meldet der Generator auf stderr mit Fundstelle (`views[1].sections[0].cards[3]`).
- Quelle für den echten Lauf ist das YAML-Dashboard `casa-panel` (`dashboards/panel.yaml` in der Home-Assistant-Konfiguration).
- Generierte Gerätedateien nicht committen.

Check: `python3 tools/test_generate.py` (braucht PyYAML).
