import logging
import time

import serial

log = logging.getLogger(__name__)

MAX_VALUE = 1023


def parse_line(raw: bytes, expected_count: int | None = None) -> list[int] | None:
    raw = raw.strip()
    if raw == b"":
        return None

    parts = raw.split(b"|")
    if expected_count is not None and len(parts) != expected_count:
        return None

    output = []
    for part in parts:
        if not part.isdigit():
            return None
        value = int(part)
        if value > MAX_VALUE:
            return None
        output.append(value)
    return output


class SerialReader:
    def __init__(self, port: str, baudrate: int,
                 expected_count: int | None = None,
                 timeout: float = 1.0,
                 retry_interval: float = 2.0):
        self.port = port
        self.baudrate = baudrate
        self.expected_count = expected_count
        self.timeout = timeout
        self.retry_interval = retry_interval
        self.conn: serial.Serial | None = None
        self._running = True
        self._next_retry = 0.0
        self._failing = False

    @property
    def connected(self) -> bool:
        return self.conn is not None

    def connect(self) -> bool:
        try:
            self.conn = serial.Serial(self.port, self.baudrate, timeout=self.timeout)
        except serial.SerialException as e:
            self.conn = None
            if not self._failing:
                log.warning("Could not connect to %s: %s – retrying", self.port, e)
                self._failing = True
            return False
        self._failing = False
        log.info("Connected to %s", self.port)
        return True

    def read(self) -> list[int] | None:
        if not self.connected:
            if not self._running or time.monotonic() < self._next_retry:
                self._wait(0.2)
                return None
            if not self.connect():
                self._next_retry = time.monotonic() + self.retry_interval
                return None

        conn = self.conn
        if conn is None:
            return None
        try:
            line = conn.readline()
        except serial.SerialException as e:
            log.warning("Lost connection to %s: %s", self.port, e)
            self.close()
            return None
        return parse_line(line, self.expected_count)

    def stop(self) -> None:
        self._running = False
        self.close()

    def close(self) -> None:
        if self.conn is None:
            return
        try:
            self.conn.close()
        except serial.SerialException:
            pass
        self.conn = None

    def _wait(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while self._running and time.monotonic() < end:
            time.sleep(0.1)

    def __enter__(self) -> "SerialReader":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


if __name__ == "__main__":
    with SerialReader("COM5", 115200, expected_count=4) as reader:
        try:
            while True:
                values = reader.read()
                if values is not None:
                    print(values)
        except KeyboardInterrupt:
            print("\nStopped")