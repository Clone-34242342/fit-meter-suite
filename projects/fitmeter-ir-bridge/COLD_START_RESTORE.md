# Native EEPROM cold-start restore (bridge 1.73)

The PC and 3DS normal-mode adapters restore current-day steps and calorie totals
from the 65,536-byte EEPROM through the original firmware history reader (524B).
Previously the adapter entered normal tasks with zero live counters, then called
the clock setter before restoring history cursors. The save could contain valid
Mario totals while the live display started at zero.

Startup now sets the virtual RTC, retains the firmware clock-valid record, reads
the daily totals, checks their date against the hardware clock, and resumes native
history bookkeeping (3FF5 and 4A0D). Previous-day totals remain in history while
today starts at zero. Empty/malformed date records never restore FF sentinels as
steps. Circular date records may cross the end of their EEPROM region.

No activity.json, PTM import, or host-provided --steps seed is required for this
restore. The 3DS game-profile RPC still accepts its old steps field for protocol
compatibility, but ignores it. source.txt stores only which EEPROM file to open:
0 selects emulated-meter.eeprom.bin; 1 selects mario-meter.eeprom.bin. It contains
no activity totals. Missing source.txt selects the normal profile.

Native startup adds resume/date bookkeeping, so the entire EEPROM need not stay
byte-identical after a boot. Tests protect existing minute samples, portraits,
registration and user records, and independently read totals/history through the
original firmware commands after saving and restarting.

Offline regression uses the actual 3DS engine compiled for the host, a private
user-supplied save, and the original firmware. Seven consecutive fresh processes
restore the same-day totals; a next-day boot resets today's totals while retaining
old history; an empty EEPROM does not become 65,535 steps. No private fixture or
firmware is included in the public source. Set FITMETER_RESTORE_FIXTURE to a local
save and FITMETER_RESTORE_CLOCK to a matching ISO local date/time when running
computer/test_cold_restore.py. Physical Wii U sync is a separate verification.

## Verified local installation

Bridge 1.73 was installed and the complete 3DS homebrew process relaunched twice.
Both starts reported 3,279 live steps and native calorie total 15 from the Mario
EEPROM, with no PTM import or host step seed. The second start also retained the
Mario source selection without a source RPC. These are application cold starts
on the physical 3DS, not a claim of two console power cycles or a Wii U sync.
Both pre-update SD saves were backed up and CRC/readback verified.

Validation: 45 bridge tests passed; 24 Mario tests passed and one was skipped.
An additional PC EEPROM-only launch retained 3,279 steps without activity.json.
All three Linux AppImages passed their packaged self-tests.
