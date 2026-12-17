"""Message transport. MqttBus talks to the real ESP32 through a local mosquitto broker on the lab
laptop; LocalBus connects the controller to the emulated device (fake_device.py) in one process,
for tests and rehearsals without hardware. Both deliver into a queue that the caller drains."""
from __future__ import annotations

import json
import queue
from collections import defaultdict


class LocalBus:
    def __init__(self):
        self.subs: dict[str, list[queue.Queue]] = defaultdict(list)
        self.sent: list[tuple[str, dict]] = []

    def subscribe(self, topic: str) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        self.subs[topic].append(q)
        return q

    def publish(self, topic: str, msg: dict | str) -> None:
        data = msg if isinstance(msg, str) else json.dumps(msg)
        self.sent.append((topic, data))
        for q in self.subs.get(topic, []):
            q.put(data)

    def close(self) -> None:
        pass


class MqttBus:
    def __init__(self, host: str = "127.0.0.1", port: int = 1883, client_id: str = "gridsetu-ctl"):
        import paho.mqtt.client as mqtt

        self.subs: dict[str, list[queue.Queue]] = defaultdict(list)
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        self.client.on_message = self._on_message
        self.client.on_connect = self._on_connect
        self.client.connect(host, port, keepalive=10)
        self.client.loop_start()

    def _on_connect(self, client, userdata, flags, rc, props=None):
        for t in self.subs:
            client.subscribe(t, qos=1)

    def _on_message(self, client, userdata, m):
        for q in self.subs.get(m.topic, []):
            q.put(m.payload.decode("utf-8", "replace"))

    def subscribe(self, topic: str) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        self.subs[topic].append(q)
        self.client.subscribe(topic, qos=1)
        return q

    def publish(self, topic: str, msg: dict | str) -> None:
        data = msg if isinstance(msg, str) else json.dumps(msg)
        self.client.publish(topic, data, qos=1)

    def close(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()


def drain(q: queue.Queue) -> list[dict]:
    out = []
    while True:
        try:
            raw = q.get_nowait()
        except queue.Empty:
            return out
        try:
            out.append(json.loads(raw))
        except ValueError:
            continue
