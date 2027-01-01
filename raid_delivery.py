import asyncio
from dataclasses import dataclass

from nonebot.adapters.onebot.v11 import MessageSegment

WINDOW_SECONDS = 5.0


@dataclass
class Frame:
    received: float
    source_group: int
    task: asyncio.Task


class CardWindow:
    def __init__(self):
        self.frames = {}
        self.pending = set()

    def expire(self, key, frame):
        if self.frames.get(key) is frame:
            del self.frames[key]

    async def produce(self, create, event, code):
        image = await create(event, code)
        if image is not None:
            return MessageSegment.image(image, cache=True)

    def acquire(self, event, code, received, create):
        key = event.self_id, code
        frame = self.frames.get(key)
        if frame and event.group_id != frame.source_group and received - frame.received < WINDOW_SECONDS:
            return frame.task, True
        loop = asyncio.get_running_loop()
        task = loop.create_task(self.produce(create, event, code))
        frame = Frame(received, event.group_id, task)
        self.frames[key] = frame
        timer = loop.call_at(received + WINDOW_SECONDS, self.expire, key, frame)

        def completed(done):
            if done.cancelled() or done.exception() or done.result() is None:
                timer.cancel()
                self.expire(key, frame)

        task.add_done_callback(completed)
        return task, False
