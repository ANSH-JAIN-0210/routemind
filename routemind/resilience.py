"""Local, thread-safe circuit-breaker for provider availability signals."""
from threading import Lock
import time

class Breaker:
    def __init__(self,threshold=3,cooldown=30,clock=time.monotonic):
        if threshold<1 or cooldown<=0: raise ValueError("invalid breaker")
        self.threshold=threshold;self.cooldown=cooldown;self.clock=clock
        self.lock=Lock();self.models={}
    def acquire(self,model):
        with self.lock:
            failures,until,probe=self.models.get(model,(0,0.,False))
            if failures<self.threshold:return True
            if self.clock()<until or probe:return False
            self.models[model]=(failures,until,True);return True
    def complete(self,model,ok):
        with self.lock:
            failures,until,probe=self.models.get(model,(0,0.,False))
            if ok:self.models[model]=(0,0.,False)
            else:
                failures+=1
                self.models[model]=(failures,self.clock()+self.cooldown if failures>=self.threshold else 0.,False)
    def status(self,model):
        with self.lock:
            failures,until,probe=self.models.get(model,(0,0.,False))
            return "closed" if failures<self.threshold else ("open" if self.clock()<until else "half_open")
