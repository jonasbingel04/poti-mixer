import time
import serial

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
        x = int(part)
        if x > 1023:
            return None
        output.append(x)
    return output

class SerialReader:
    def __init__(self, port: str, baudrate: int, expected_count: int | None = None, timeout: float = 1.0, retry_interval: float = 2.0) :
        self.port = port
        self.baudrate = baudrate
        self.expected_count = expected_count
        self.timeout = timeout
        self.retry_interval = retry_interval
        self.connection = None
        self._running = True

    @property
    def connected(self) -> bool:
        return self.connection is not None

    def connect(self) -> bool:
        try:
            self.connection = serial.Serial(self.port, self.baudrate, timeout=self.timeout)
        except serial.SerialException as e:
            print(f"Connection to {self.port} failed: {e}")
            self.connection = None
            return False

        print(f"Connected to {self.port}")
        return True


    def read(self) -> list[int] | None:
        while not self.connected:
            if not self._running:
                return None
            if self.connect():
                break
            self._wait(self.retry_interval)

        conn = self.connection
        if conn is None:
            return None

        try:
            line = conn.readline()
        except serial.SerialException as e:
            print(f"Lost connection to {self.port}: {e}")
            self.close()
            return None
        return parse_line(line, self.expected_count)

    def stop(self) -> None:
        self._running = False
        self.close()


    def close(self) -> None:
        if self.connection is None:
            return
        try:
            self.connection.close()
        except serial.SerialException as e:
            pass
        self.connection = None

    def _wait(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while self._running and time.monotonic() < end:
            time.sleep(0.1)

    def __enter__(self) -> "SerialReader":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


if __name__ == "__main__":
    # Testlauf: python -m mixer.serial_reader  (Strg+C zum Beenden)
    with SerialReader("COM7", 115200, expected_count=4) as reader:
        try:
            while True:
                values = reader.read()
                if values is not None:
                    print(values)
        except KeyboardInterrupt:
            print("\nBeendet")