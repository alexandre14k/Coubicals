from dataclasses import dataclass
from queue import Empty,SimpleQueue
from typing import Any
@dataclass(frozen=True)
class TailMessage:
    topic:str
    payload:Any=None
class TailQueue:
    def __init__(self):
        self.queue=SimpleQueue()
    def post(self,topic,payload=None):
        self.queue.put(TailMessage(topic,payload))
    def take(self):
        try:
            return self.queue.get_nowait()
        except Empty:
            return None
    def drain(self,limit=100):
        messages=[]
        while len(messages) < limit:
            message=self.take()
            if message is None:
                break
            messages.append(message)
        return messages