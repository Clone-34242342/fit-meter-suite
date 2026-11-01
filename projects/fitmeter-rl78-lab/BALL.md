# Classic Ball PC prototype: Gallery 2 reference

Click **Ball — offline PC game** in the PC emulator. The game is an independent
PC prototype: Python owns the frame-step game state; Qt provides the window and
audio output. It is **not executing in the RL78 emulator** and is not a RAM/IR
payload. The separate Hello World button does execute native RL78 instructions
in emulated RAM. These two mechanisms must not be confused.

The first Ball prototype used guessed curves and random landing lanes. Those
rules have been replaced with data measured from the user's **Classic black
juggler** in Game & Watch Gallery 2. No Modern/Yoshi art is used.

## Controls and menus

The ball selector and **New game** are above the display, outside its scaling
area. The LCD QLabel ignores its pixmap's size hint to prevent layout expansion
from pushing controls off screen.

- Boot/game-over menu: left selects **Game A (two balls)**, right selects
  **Game B (three balls)**, and center starts the selected game.
- A visible selector also provides **one-ball practice**. Keys **1/2/3** select
  counts and **N** starts/restarts. Practice has no claimed Nintendo counterpart.
- Playing: Left arrow/Z and Right arrow/C move the paired hands one position;
  Down arrow/X or the center button sleeps/wakes the game. Repeat keydown events
  do not add movements. Sleeping freezes gameplay and blanks the entire LCD.
- After a missed ball: show Game Over for **10 seconds**, then sleep. Center
  starts a new game, including after this automatic sleep. Selecting A/B wakes
  the menu and restarts its 10-second idle timeout.
- **Gray ghost positions** shows the inactive character poses and ball nodes in
  LCD shade 1; the active figure/balls use shade 3. The LCD format supports four
  shades; this scene uses background 0, ghost 1 and active 3.
- **Sound** enables finite movement beeps. **Test beeps** plays all three pitches.

## Measured reference behavior

The optional tools use the local DMG ROM whose SHA-256 is
`68653fc5d9fac5e7cf19861145ad5b4a545865a7570fbfdd75df67621d6723f2`.
This is the local file labeled `Game & Watch Gallery 2 (U) [S].gbc`; that filename
extension does not make it the later Color revision. A different Color ROM was
also found locally, but is not the revision validated by these tools.

An in-memory `20` at bank 0 address `01EE` enters the documented debug menu.
The original file and save are never changed. In this menu **BALL 1 is Classic**;
BALL 2 is Modern. Classic with KINOKO selects A; FLOWER selects B. The public
extractor checks the ROM hash and verifies the two/three active-ball states.
No downloaded unlock save was needed.

The model follows the reference's three fixed trajectories, containing 12, 10
and 8 positions. The source position tables are ball centers in Game Boy pixels.
One ball moves per beat in round-robin order; all balls do not advance together.
A two-ball game starts at 25 Game Boy frames per beat; B starts at 15. A catch
scores 1 in A and 10 in B. An arriving ball can still be caught during its endpoint
window, including by a late hand movement before that ball's next update. The
first uncaught ball ends the game rather than granting three invented lives.

Both native speed tables are retained in `assets/ball-classic/reference.json`.
They accelerate and ease back at milestones, rather than decreasing forever.
For example, A uses 9 frames per beat at score 90 and 15 at score 100; B uses
10 at score 900 and 14 at score 1000. The two extra native timing-entry fields
are preserved, but their full higher-level behavior is not claimed as decoded.
The comparison below covers the stated score ranges, not every possible score.
One-ball practice uses A's timing with twice as many frames per beat to preserve
A's per-ball flight time while removing the other ball.

Timing uses the Game Boy frame period `70224 / 4194304` seconds. Boot positions
and initial partial intervals correspond to the active reference scene captured
40 frames after launching from the debug menu; the complete original intro and
crush animations are not emulated. The new boot/game-over menus and sleep timeout
are user-requested additions.

## Sprites, gray positions and scaling

`gallery2_reference.py` reconstructs the original background plus OAM sprites,
excluding moving balls, and extracts three juggler poses. Original Game Boy
playfield coordinates map with `x = 8 + floor(source_x/2)` and
`y = floor((source_y-8)/2)`. The reduction preserves thin ink and enclosed white
details such as the eyes. This is a deliberate reduction to the Fit Meter's
96×64 pixels, not pixel-identical Game Boy output. The moving ball has a reduced
four-pixel silhouette; source node positions are retained separately.

The pose graphics and wave data derive from the user's Nintendo game. They are
not newly drawn public-domain artwork or GPL-licensed Nintendo assets. Original
integration/model code retains its own source license. No game ROM, unlock save,
full screen recording or Game Boy emulator is bundled with Ball's runtime.

## Sound and clock

The reference audio driver at `190B` writes the Game Boy wave-channel period
registers. Captured movement periods are `07CC`, `07D8` and `07E0`, giving about
**1260.31 Hz**, **1638.4 Hz** and **2048 Hz** using `65536/(2048-period)`. A movement
beep lasts approximately one Game Boy frame. The extractor reads the reference
wave RAM; the host synthesizer queues finite PCM notes from that 32-sample wave.
This preserves per-ball pitches and rhythmic event timing. It does not emulate
the complete Game Boy APU, DAC, speaker response or every loss sound/animation.
Short host fades suppress clicks. There is no indefinitely sustained tone.

The top-right LCD clock shows **HH:MM:SS**. When launched from the PC meter window,
Ball reads that virtual meter's `.rtc.json` time anchor, including its sync-set
time and elapsed wall time. Ball does not write or resynchronize that clock.
Standalone launch falls back to the computer clock. Sleep blanks the clock too;
time continues to pass independently of paused gameplay.

## Reproduction and validation

The optional development tools require **PyBoy 2.9.0**, not the shipped game:

```sh
python3 gallery2_reference.py --rom /path/to/your/verified/game.gb --output /tmp/ball-reference
python3 validate_gallery_ball.py --rom /path/to/your/verified/game.gb --frames 18000 --output /tmp/ball-validation.json
python3 ball_assets.py
```

Both tools copy the ROM into a temporary directory to avoid reading/writing the
user's adjacent save files. The extractor uses actual RAM/OAM/VRAM and audio
register observations. Its three poses, 30 nodes, speed tables and audio fields
reproduce the bundled reference data exactly.

The CPU-running reference comparison passed **18,000 frames in A (129 points)**
and **18,000 in B (1,620 points)**, comparing every ball path/phase/direction and
the score. It uses the original ROM's player position as input to isolate game
logic from input-device timing. This is not a complete visual/audio equivalence
proof and does not establish physical Fit Meter behavior.

Eight model tests and two Qt/audio tests cover scheduling, speed resets, late
catches, one/two/three-ball selection, sleep, ghost shades, clock placement,
finite/different notes, visible controls, restart and 10-second menu sleep.
The main-emulator integration check also verifies that Ball input does not leak
into the stock meter's application-wide keyboard filter.

Sources: [PyBoy documentation](https://docs.pyboy.dk/),
[documented debug-menu code](https://gamehacking.org/game/10861), and direct
execution/inspection of the user's ROM. TCRF was requested as a reference but
could not be retrieved by the browsing tool; the menu was verified locally.

## Eventual native RAM version

The current Python/Qt program is a design/test reference, not something we can
send directly to an RL78. Its pure frame-step model, data tables and UI are kept
separate so a native implementation can be compared against the same fixtures.
`assets-native.bin` is a **1,708-byte asset-only export**: three RLE ink masks,
three paths, speed tables, wave data, periods and frame-clock ratio. It contains
no executable code and is not an upload image.

A native renderer could stream LCD pages or tiles using a small scratch buffer;
it need not allocate this PC preview's byte-per-pixel image. EEPROM could hold
assets if a verified loader/storage layout is developed. Game code, working
state, stack, clock/button/audio service and a loading/execution mechanism still
need a measured native implementation. No total RAM-fit or physical IR-loader
claim is made. Normal meter saves and the 3DS are untouched by this PC game.

High scores and event logs live under the PC emulator's `ball` state directory;
version-2 scores are separated by ball count in `scores-v2.json`. Standalone use:
`python3 ball_window.py`, default state `~/.local/share/fitmeter-suite/ball/`.
