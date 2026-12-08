class SliderProcessor:
    def __init__(self, threshold: float = 0.015, edge_snap: float = 0.02, invert: bool = False):
        self.threshold = threshold
        self.edge_snap = edge_snap
        self.invert = invert

        self.recorded = []

    def normalize(self, raw: int) -> float:
        value = round(raw/1023, 2)
        if self.invert:
            value = 1.0 - value
        if value + self.edge_snap >= 1.0:
            value = 1.0
        elif value - self.edge_snap <= 0.0:
            value = 0.0
        return value

    def update(self, raw_values: list[int]) -> list[tuple[int, float]]:
        output = []
        if len(self.recorded) != len(raw_values):
            self.recorded = len(raw_values) * [None]

        for i in range(0, len(raw_values)):
            value = self.normalize(raw_values[i])
            if self.recorded[i] is None or self._should_report(self.recorded[i], value):
                output.append((i, value))
                self.recorded[i] = value
        return output

    def _should_report(self, old:float, new:float) -> bool:
        return abs(old - new) > self.threshold or (new == 0 and old != 0) or (new == 1 and old != 1)

    def reset(self) -> None:
        self.recorded = []


if __name__ == "__main__":
    # Test ohne Arduino – erwartete Ergebnisse stehen in den Kommentaren
    p = SliderProcessor()
    print(p.update([512, 1023, 0, 300]))  # alle 4: [(0, 0.5), (1, 1.0), (2, 0.0), (3, 0.29)]
    print(p.update([512, 1023, 0, 300]))  # []
    print(p.update([514, 1021, 0, 300]))  # [] (Rauschen)
    print(p.update([700, 1023, 0, 300]))  # nur Slider 0: [(0, 0.68)]

    # Langsam von oben nach 0 drehen -> am Ende muss (1, 0.0) kommen
    for raw in range(1023, -1, -5):
        changes = p.update([700, raw, 0, 300])
        if changes:
            print(changes)

    # Invertieren
    inv = SliderProcessor(invert=True)
    print(inv.update([0, 1023, 512, 300]))  # [(0, 1.0), (1, 0.0), (2, 0.5), (3, 0.71)]

    # Reset -> danach wird wieder alles gemeldet
    p.reset()
    print(p.update([700, 0, 0, 300]))  # alle 4