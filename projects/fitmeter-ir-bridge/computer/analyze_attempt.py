"""Explain observed stages without guessing optical reception or device UI state."""
def analyze(result,operation):
    plan=result.get('plan',{});trace=plan.get('trace',[]);sent=[e for e in trace if e['direction']=='TX'];received=[e for e in trace if e['direction']=='RX'];writes=[];reads=[]
    for event in sent:
        p=bytes.fromhex(event['hex'])
        if len(p)>=10 and not p[2]&0x80 and p[5]==0xf4:
            (writes if p[6]&0x80 else reads).append({'command':f'{p[6]:02X}','bank':int.from_bytes(p[7:9],'big'),'at_ms':event['at_ms']})
    stage=plan.get('stage','transport_error')
    findings=[]
    if stage=='connect_failed':findings.append('No connection was confirmed. No requested write was sent.' if not writes else 'Connection was not confirmed; inspect the recorded write sequence.')
    elif stage=='identity_seen_exchange_incomplete':findings.append('A CRC-valid identity reply arrived, but the full identity exchange did not finish.')
    elif stage=='operation_write_failed':findings.append('A buffered write failed to complete its acknowledgement exchange. The last write command is recorded below.')
    elif stage=='operation_readback_failed':findings.append('Writes were acknowledged, but the requested readback failed or differed. Do not report registration/clock success.')
    elif stage=='operation_acknowledged_and_data_readback':findings.append('All buffered writes were acknowledged and the pairing identity or clock readback matched. Registration finalization and visible device state still need observation.')
    elif stage=='reset_command_acknowledged':findings.append('The reset payload was acknowledged. This alone does not prove the later erase completed.')
    elif stage=='reset_command_failed':findings.append('The reset exchange did not complete. Check whether the request or data acknowledgement was missing.')
    elif plan.get('ok'):findings.append('The reported protocol exchange completed. The trace is retained for independent review.')
    if stage in ('connect_failed','transport_error'):findings.append('The evidence does not distinguish optical transmit failure from a missed/late reply.')
    return {'operation':operation,'stage':stage,'protocol_exchange_ok':bool(plan.get('ok')),'application_writes_sent':writes,'read_commands_sent':reads,'tx_frames':len(sent),'rx_frames':len(received),'trace_dropped_bytes':plan.get('trace_dropped_bytes'),'last_tx':sent[-1] if sent else None,'last_rx':received[-1] if received else None,'findings':findings,'physical_ui_success_confirmed':False}
