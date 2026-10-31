/* Luma3DS ControlService ABI, verified against LumaTeam/Luma3DS csvc.s.
 * Existing CFW interface only; no kernel or sysmodule patch is installed. */
.text
.align 2
.arm
.global fm_luma_control_service
.type fm_luma_control_service, %function
fm_luma_control_service:
 svc 0xb0
 bx lr
.size fm_luma_control_service, .-fm_luma_control_service
