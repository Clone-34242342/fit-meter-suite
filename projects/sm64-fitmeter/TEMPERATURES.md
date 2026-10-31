# Proposed temperatures for every original playable level/area

These are **chosen fictional environment settings**, not canonical Mario weather
or measured real temperatures. Each of the 46 level/area combinations declared
by the pinned SM64CoopDX level scripts has its own explicit entry. Menus and title
screens have no walking Mario; the ending area is included. Rooms sharing one
engine area currently share its baseline (for example, Hazy Maze Cave’s chambers).

Values below are Fahrenheit at **local Y=0**. The existing local climb lapse rate
still subtracts 6.5°C per kilometre (about 1.17°F per 100 m). Course sky-altitude
pressure offsets do not subtract temperature a second time: these baselines
already describe the chosen climate of each sky stage. The modeled sensor range
remains −40..85°C (−40..185°F); an active burning state saturates at its upper
limit independently of these base temperatures. Air near lava is distinct from
the lava’s much hotter material surface. No extra steps or calories are awarded
just because it is hot/cold.

Edit `temperature_profiles.json` to revise these base values, then restart the
Mario companion. Numbers are converted to Celsius tenths before entering the
existing sensor model and original firmware. A maximum 0.09°F quantization
change can occur before the original display’s own unit conversion.

| Level / area | Location | Base °F |
|---|---|---:|
| 4 / 1 | Big Boo’s Haunt — Haunted house and grounds | 58 |
| 5 / 1 | Cool, Cool Mountain — Snowy mountain | 14 |
| 5 / 2 | Cool, Cool Mountain — Ice slide | 23 |
| 6 / 1 | Peach’s Castle — Main floor | 70 |
| 6 / 2 | Peach’s Castle — Upper floors | 72 |
| 6 / 3 | Peach’s Castle — Basement | 66 |
| 7 / 1 | Hazy Maze Cave — Underground cavern | 57 |
| 8 / 1 | Shifting Sand Land — Desert outside | 104 |
| 8 / 2 | Shifting Sand Land — Pyramid interior | 86 |
| 8 / 3 | Shifting Sand Land — Eyerok chamber | 82 |
| 9 / 1 | Bob-omb Battlefield — Battlefield | 73 |
| 10 / 1 | Snowman’s Land — Snowfield | 5 |
| 10 / 2 | Snowman’s Land — Igloo | 20 |
| 11 / 1 | Wet-Dry World — Main basin | 72 |
| 11 / 2 | Wet-Dry World — Downtown | 64 |
| 12 / 1 | Jolly Roger Bay — Bay and cave | 64 |
| 12 / 2 | Jolly Roger Bay — Sunken ship interior | 59 |
| 13 / 1 | Tiny-Huge Island — Huge island | 77 |
| 13 / 2 | Tiny-Huge Island — Tiny island | 80 |
| 13 / 3 | Tiny-Huge Island — Wiggler cavern | 68 |
| 14 / 1 | Tick Tock Clock — Clock interior | 75 |
| 15 / 1 | Rainbow Ride — Rainbow platforms and ship | 40 |
| 16 / 1 | Castle grounds — Castle grounds | 72 |
| 17 / 1 | Bowser in the Dark World — Dark World course | 50 |
| 18 / 1 | Vanish Cap Under the Moat — Under the moat | 55 |
| 19 / 1 | Bowser in the Fire Sea — Fire Sea course | 131 |
| 20 / 1 | The Secret Aquarium — Aquarium | 72 |
| 21 / 1 | Bowser in the Sky — Sky course | 20 |
| 22 / 1 | Lethal Lava Land — Lava field | 113 |
| 22 / 2 | Lethal Lava Land — Volcano interior | 176 |
| 23 / 1 | Dire, Dire Docks — Submarine dock | 66 |
| 23 / 2 | Dire, Dire Docks — Deep sea and tunnel | 52 |
| 24 / 1 | Whomp’s Fortress — Fortress | 70 |
| 25 / 1 | Ending — Ending scene | 72 |
| 26 / 1 | Castle courtyard — Courtyard | 58 |
| 27 / 1 | Princess’s Secret Slide — Secret slide | 68 |
| 28 / 1 | Cavern of the Metal Cap — Metal Cap cavern | 55 |
| 29 / 1 | Tower of the Wing Cap — Wing Cap tower | 55 |
| 30 / 1 | Bowser 1 arena — Dark World battle | 50 |
| 31 / 1 | Wing Mario Over the Rainbow — Cloud platforms | 25 |
| 33 / 1 | Bowser 2 arena — Fire Sea battle | 149 |
| 34 / 1 | Bowser 3 arena — Sky battle | 20 |
| 36 / 1 | Tall, Tall Mountain — Mountain outside | 68 |
| 36 / 2 | Tall, Tall Mountain — Slide upper section | 60 |
| 36 / 3 | Tall, Tall Mountain — Slide middle section | 58 |
| 36 / 4 | Tall, Tall Mountain — Slide lower section | 56 |

Validated against the original 46 playable areas in the pinned engine source.
Included in the alpha.3 AppImage update; alpha.2 predates this table.
