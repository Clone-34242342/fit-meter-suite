# Ball: original offline PC recreation

Click **Ball — offline PC game** in the PC emulator. A separate 96 × 64 LCD-style
window opens. It never connects to the 3DS, sends IR, or imports/changes meter
EEPROM data. You may also run `python3 ball_window.py` with PyQt5 installed; this
standalone entry needs no Nintendo ROM or Fit Meter firmware.

This is original Python game code inspired by Ball. It is not Nintendo's SM5A
program, a ROM emulator, an exact timing reproduction, or an RL78 payload. The
user-supplied `gnw_ball` archive has not been embedded or used to claim exact
original rules. The meter firmware remains a separate running application.

## Controls

- Left arrow or Z: shift both hands one position left.
- Right arrow or C: shift both hands one position right.
- Down arrow or X / center button: sleep/wake. Sleeping blanks the LCD and freezes
  gameplay; it does not advance balls or charge misses.
- On-screen buttons provide the same controls.
- New game restarts in mode A (two balls) or B (three balls).

Input uses immediate Qt press/release events rather than the pedometer firmware's
button polling/debounce. The game timer requests 4 ms updates and display refresh
is limited to roughly 60 Hz. These are host scheduling targets, not a measured
250 Hz physical-device polling guarantee. Auto-repeat presses do not add moves.
Ball keys are isolated from the main meter window's application event filter.

## Explicit game rules and math

There are three paired hand positions. Left hand X is 10/18/26 and right hand X
is 70/78/86. Each flight has twelve discrete phases. For phase k in 0..12, the
horizontal position is `x0 + (x1-x0)*k//12` and the vertical position is
`49 - 4*k*(12-k)*(29+2*target_lane)//144`. These are chosen integer animation
curves, not measured gravity or reverse-engineered Nintendo constants.

At phase twelve, the correct hand position catches the ball and scores one point.
Its direction reverses and a deterministic LCG chooses the next target lane:
`seed = (1664525*seed + 1013904223) mod 2^32`, lane `(seed >> 16) mod 3`.
The phase interval starts at 240 ms, drops 10 ms every ten catches and stops at
80 ms. Three misses end the game; each miss has a 600 ms pause and restaggers the
balls. These are this recreation's rules, not attributed to Nintendo's ROM.

The pure game model is in `ball_game.py`; Qt rendering, input and local records
are in `ball_window.py`. High scores and timestamped game events go into a `ball`
subdirectory of the PC emulator's state folder. Standalone default:
`~/.local/share/fitmeter-suite/ball/`. No native meter step/calorie/history file is
read or overwritten.

## Verification

Five deterministic tests cover 100 successful catches and speed progression,
three misses/game over/restart, immediate edge-triggered movement, sleep freezing
and blanking, and equivalent elapsed-time partitions. A Qt integration check
opens the game from the emulator, exercises Z/C/X and confirms inputs do not leak
into the native meter. Native Ball execution on RL78/physical hardware remains
unimplemented; this PC game does not demonstrate an IR loader.
