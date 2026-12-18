"""Gui va nhan mot thong diep de kiem tra Kafka."""

import argparse
import os
import time
from uuid import uuid4

from kafka import KafkaConsumer, KafkaProducer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--kafka", default=os.getenv("LAB5_KAFKA", "localhost:9092"))
    parser.add_argument("--topic", default="TEST")
    args = parser.parse_args()
    producer = None
    consumer = None
    try:
        payload = f"lab5-smoke-{uuid4().hex}".encode("ascii")
        producer = KafkaProducer(bootstrap_servers=args.kafka)
        producer.send(args.topic, payload).get(timeout=10)
        producer.flush(timeout=10)
        consumer = KafkaConsumer(
            args.topic, bootstrap_servers=args.kafka,
            group_id=f"lab5-smoke-{uuid4().hex}", auto_offset_reset="earliest",
        )
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            remaining = max(0, int((deadline - time.monotonic()) * 1000))
            for batch in consumer.poll(timeout_ms=remaining).values():
                if any(message.value == payload for message in batch):
                    print("OK: da gui va nhan thong diep")
                    return 0
        raise TimeoutError("khong nhan duoc thong diep trong 10 giay")
    except Exception as exc:
        print(f"FAIL: {exc}")
        return 1
    finally:
        if consumer is not None:
            consumer.close()
        if producer is not None:
            producer.close()


if __name__ == "__main__":
    raise SystemExit(main())
