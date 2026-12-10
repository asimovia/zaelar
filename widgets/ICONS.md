# Widget icons

Every built-in widget ships its own icon: `widgets/<id>/icon.svg`, declared in its manifest as `"icon": "icon.svg"`.
The registry turns that into `icon: "/widgets/<id>/icon.svg"` (`registry.icon_url`), the file is served by
`client_files.widget_icon`, and the widget lists draw it as an `<img>`: the phone's Apps page
(`frontend/mobile/app/shell/AppsPane.js`), the side panel's Apps tab (`frontend/side/apps/`) and the apps window
(`frontend/app/components/apps-catalog.js`). A widget without one (every user-made widget today) keeps its letter
tile or the generic apps glyph. Guard: `tests/infrastructure/unit/test_every_builtin_widget_wears_its_own_icon.py`.

## One family

- **Tile**: 48 × 48 viewBox, black ground `#0B0B0F`, corner radius 12, a 1px white hairline at 10 % opacity so the
  tile still reads on a black desk. The tile is part of the SVG: the icon looks the same on every theme.
- **Glyph**: inside the 10–38 box (28 units), centred optically.
- **Silhouette**: white `#F5F5F7` outline, stroke 2.5, round caps and joins. One exception: the magnifier's handle
  is 3.5, because a single line at 2.5 reads thin next to filled shapes.
- **Fill**: the silhouette is filled with the widget's CATEGORY colour.
- **Detail**: inner marks (hands, lines, dots, a play triangle) in the tile's black, stroke 2.5. Black on the
  category colour measures 9–10 : 1, so the detail survives at 28 px.
- **No** gradients, shadows, text or external references; the test rejects scripts, handlers and URLs.

## Palette — one hue per kind of widget

The palette exists once: the dark theme's categorical range, `--hb-c-*` in `frontend/app/core/palette.css` (the
operator's vivid set of 2026-10-28). An SVG drawn as an `<img>` cannot read a CSS variable, so the icons carry those
values as hex, and the guard test fails on any colour outside the range. The tile is black in both themes, so it is
always the DARK values. Each one measures at least 5.2 : 1 against the black tile.

| Kind | Token | Colour | Widgets |
| --- | --- | --- | --- |
| Time | `--hb-c-amber` | `#FFC21A` | agenda, clock, timer |
| Body | `--hb-c-orange` | `#FF8A2A` | activity, cycling |
| People | `--hb-c-green` | `#22E58A` | contactos, mensajeria |
| Places & money | `--hb-c-teal` | `#19D9C4` | map, markets |
| Web | `--hb-c-blue` | `#4C9AFF` | search, results, navegador |
| Files | `--hb-c-violet` | `#AD75FF` | documento, archivos |
| Media | `--hb-c-pink` | `#FF66C4` | musica, youtube, imagenes, fotos |

A new built-in takes the colour of its kind. A widget with no icon of its own (every user-made one) gets the same
black tile on the phone's Widgets page, with its letter in one of these seven, picked from its id. If the range is
retuned in `palette.css`, the icons follow, and the test says which ones.

## Media vocabulary — one icon per purpose (V2-952)

Inside a widget, a control that means the same thing wears the same icon in every widget: the video and music
players, and any widget that plays, queues or saves media. The constants live in `frontend/app/lib/icons.js`; a
widget imports them and never draws its own copy. Text labels appear beside the icon only where there is room
(≥ ~600px); `aria-label` and the tooltip are always there.

| Purpose | Constant |
| --- | --- |
| Home / feed | `HOME_ICON` |
| Search | `SEARCH_ICON` |
| Channels / artists followed | `USERS_ICON` |
| Lists / library | `LIBRARY_ICON` |
| Queue (with a count) | `QUEUE_ICON` |
| Play · pause · previous · next | `PLAY_ICON` · `PAUSE_ICON` · `PREV_ICON` · `NEXT_ICON` |
| Volume · mute | `VOLUME_UP_ICON` · `VOLUME_X_ICON` |
| Repeat all · repeat one · shuffle | `REPEAT_ICON` · `REPEAT_ONE_ICON` · `SHUFFLE_ICON` |
| Captions | `CAPTIONS_ICON` |
| Full screen | `FULLSCREEN_ICON` |
| Watched | `EYE_ICON` |
| Block a source | `BAN_ICON` |
| Autoplay | `AUTOPLAY_ICON` |
| Save to… (a list or the queue) | `LIST_ADD_ICON` |
| Add to the queue | `QUEUE_ADD_ICON` |
| Drag to reorder | `GRIP_ICON` |
| Remove | `TRASH_ICON` |
| Close the player | `CHEVRON_DOWN_ICON` |
| Back | `CHEVRON_LEFT_ICON` |
| Refresh | `REFRESH_ICON` |
