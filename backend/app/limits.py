"""Protects the credit. The link is public, so anyone could ask all day."""

import threading
import time
from collections import defaultdict, deque


class Limits:
    """A limit for each visitor per hour, and one limit for everybody per day."""

    def __init__(self, per_visitor, per_day, clock=time.time):
        self.per_visitor, self.per_day, self.clock = per_visitor, per_day, clock
        self.visits = defaultdict(deque)
        self.day, self.used = None, 0
        self.lock = threading.Lock()

    def start_from(self, used):
        """After a restart, carry on from the count that was saved in the history."""
        with self.lock:
            self.day, self.used = int(self.clock() // 86400), used

    def allow(self, visitor):
        """None if the visitor may ask. If not, the reason in plain words."""
        with self.lock:
            now = self.clock()
            today = int(now // 86400)
            if today != self.day:
                self.day, self.used = today, 0
                self.visits.clear()
            if self.used >= self.per_day:
                return "The daily limit is used up. The example questions still work. New questions open again tomorrow."
            recent = self.visits[visitor]
            while recent and now - recent[0] > 3600:
                recent.popleft()
            if len(recent) >= self.per_visitor:
                return "You have asked a lot of questions this hour. The example questions still work."
            recent.append(now)
            self.used += 1
            return None
