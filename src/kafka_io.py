"""Gui anh va nhan ket qua qua Kafka cho Lab 5."""

import json
import os
import time

from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import KafkaError


MAX_MESSAGE_BYTES = 5 * 1024 * 1024


def _headers(record):
    return {name: value.decode("utf-8") for name, value in record.headers}


def serve(bootstrap, handler, stop=None):
    """Nhan anh, xu ly, gui ket qua roi moi goi after_send."""
    while stop is None or not stop.is_set():
        consumer = producer = None
        try:
            consumer = KafkaConsumer(
                "send_image", bootstrap_servers=bootstrap, group_id="lab5-server",
                auto_offset_reset="latest", max_partition_fetch_bytes=MAX_MESSAGE_BYTES,
                bootstrap_timeout_ms=3000,
            )
            producer = KafkaProducer(bootstrap_servers=bootstrap, max_request_size=MAX_MESSAGE_BYTES,
                                     bootstrap_timeout_ms=3000)
            print(f"Kafka consumer da ket noi {bootstrap}", flush=True)
            while stop is None or not stop.is_set():
                for records in consumer.poll(timeout_ms=1000).values():
                    for record in records:
                        client_id = seq = None
                        room_id = ""
                        try:
                            client_id = record.key.decode("utf-8")
                            seq = int(dict(record.headers)["seq"].decode("utf-8"))
                            fields = _headers(record)
                            room_id = fields.get("room_id", "")
                            meta = {"client_id": client_id, "seq": seq, "room_id": room_id,
                                    "source": fields.get("source", ""),
                                    "prev_timing": json.loads(fields["prev_timing"]) if "prev_timing" in fields else None}
                            result, after_send = handler(record.value, meta)
                            result = {**result, "client_id": client_id, "seq": seq, "room_id": room_id}
                            producer.send("receive_result", key=record.key,
                                          value=json.dumps(result, default=str).encode("utf-8"))
                            producer.flush()
                            if after_send:
                                after_send()
                        except KafkaError:
                            raise
                        except Exception as e:
                            print(f"Kafka: bo qua thong diep loi: {e}")
                            if client_id is not None and seq is not None:
                                result = {"status": "error", "error": str(e),
                                          "client_id": client_id, "seq": seq, "room_id": room_id}
                                try:
                                    producer.send("receive_result", key=record.key,
                                                  value=json.dumps(result, default=str).encode("utf-8"))
                                    producer.flush()
                                except KafkaError:
                                    raise
                                except Exception:
                                    pass
        except KafkaError as e:
            if stop is not None and stop.is_set():
                break
            print(f"Kafka: loi ket noi {bootstrap}: {e}, thu lai sau 5 giay")
            if stop is None:
                time.sleep(5)
            else:
                stop.wait(5)
        finally:
            if consumer is not None:
                consumer.close()
            if producer is not None:
                producer.close()


class KafkaClient:
    def __init__(self, bootstrap, client_id):
        self.client_id = client_id
        self.consumer = self.producer = None
        deadline = time.monotonic() + 10
        try:
            self.consumer = KafkaConsumer(
                "receive_result", bootstrap_servers=bootstrap,
                group_id=f"lab5-{client_id}-{os.getpid()}-{int(time.time())}",
                auto_offset_reset="latest", enable_auto_commit=False,
                bootstrap_timeout_ms=3000,
            )
            self.producer = KafkaProducer(bootstrap_servers=bootstrap,
                                          max_request_size=MAX_MESSAGE_BYTES,
                                          bootstrap_timeout_ms=3000)
            while not self.consumer.assignment():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError(f"Khong ket noi duoc Kafka {bootstrap}")
                self.consumer.poll(timeout_ms=min(500, max(1, int(remaining * 1000))))
            self.consumer.seek_to_end()
            for partition in self.consumer.assignment():
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise RuntimeError(f"Khong ket noi duoc Kafka {bootstrap}")
                    if self.consumer.position(partition, timeout_ms=max(1, int(remaining * 1000))) is not None:
                        break
        except (KafkaError, RuntimeError) as e:
            self.close()
            raise RuntimeError(f"Khong ket noi duoc Kafka {bootstrap}: {e}") from e

    def request(self, jpeg, seq, room_id, source, prev_timing, timeout):
        headers = [("seq", str(seq).encode("ascii")),
                   ("room_id", room_id.encode("utf-8")),
                   ("source", source.encode("utf-8"))]
        if prev_timing is not None:
            headers.append(("prev_timing", json.dumps(prev_timing).encode("utf-8")))
        try:
            self.producer.send("send_image", value=jpeg, key=self.client_id.encode("utf-8"), headers=headers)
            self.producer.flush()
        except KafkaError as e:
            raise RuntimeError(f"Gui anh qua Kafka loi: {e}") from e
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = max(1, int((deadline - time.monotonic()) * 1000))
            try:
                batches = self.consumer.poll(timeout_ms=min(500, remaining))
            except KafkaError as e:
                raise RuntimeError(f"Nhan ket qua Kafka loi: {e}") from e
            for records in batches.values():
                for record in records:
                    result = json.loads(record.value.decode("utf-8"))
                    if result.get("client_id") == self.client_id and result.get("seq") == seq:
                        return result
        raise TimeoutError(f"Het thoi gian cho ket qua Kafka cho frame {seq}")

    def close(self):
        if self.consumer is not None:
            self.consumer.close()
        if self.producer is not None:
            self.producer.close()
