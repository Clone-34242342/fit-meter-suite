"""Keep game input edges visible to the unchanged native 46.875 ms GPIO poll.
Game digital mode seeds the contact history; each edge still crosses native 1203.
"""
from collections import deque
class ButtonInput:
    MIN_DWELL_MS=47
    MAX_PENDING=4
    def __init__(self):self.clear()
    def clear(self):
        self.transitions=deque();self.received=0;self.applied=0;self.ready_ms=0;self.coalesced=0
    def push(self,mask):
        mask=int(mask)&7
        if mask!=self.received:
            self.transitions.append(mask);self.received=mask
            if len(self.transitions)>self.MAX_PENDING:
                self.transitions.popleft();self.transitions.popleft();self.coalesced+=2
            return True
        return False
    def poll(self,virtual_ms,active=True):
        if not active:self.clear();return 0
        if self.transitions and virtual_ms>=self.ready_ms:
            self.applied=self.transitions.popleft();self.ready_ms=virtual_ms+self.MIN_DWELL_MS
        return self.applied
