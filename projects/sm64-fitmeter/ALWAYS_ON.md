# Mario meter always-on display

The Mario companion invokes the native lab with `--keep-display-awake` by
default. Only in normal UI modes 6 through 16, immediately before original ROM
housekeeping at `7AF6`, the host refreshes the idle countdown at RAM `F81E` to
1200 ticks. The original LCD drawing, portrait selection/animation, and button
handlers continue running. There are no fake button presses and no changes to
the firmware image or EEPROM for this policy.

The standalone PC emulator does not pass this option and retains the native
sleep behavior. Initial wake still executes normally. The host does not refresh
the connection-mode countdown (mode 19) or change IR deadlines.

Offline regression compares both modes after 130 simulated seconds: the default
native LCD has gone to sleep; Mario's stays enabled. After that deadline, native
LCD frames continue changing. A separate test verifies the original Connecting
→ failure → normal-screen timeout completes in less than 15 simulated seconds
with the option enabled. Physical IR is not involved.
