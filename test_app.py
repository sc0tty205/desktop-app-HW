import math
import unittest

import app


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def call(self, *_args):
        return int(self.now * 1000)


class FakeRoot:
    def __init__(self):
        self.tk = FakeClock()

    def after(self, *_args):
        pass


class FakeLabel:
    def __init__(self):
        self.text = ""

    def configure(self, **kwargs):
        self.text = kwargs.get("text", self.text)


class FakeHeight:
    def get(self):
        return 4.0


class DropTestCase(unittest.TestCase):
    def test_four_meter_drop_matches_gravity_with_slow_frames(self):
        simulation = app.ShakeDownApp.__new__(app.ShakeDownApp)
        simulation.root = FakeRoot()
        simulation.last_frame = simulation.root.tk.now
        simulation.running = False
        simulation.get_canvas_size = lambda: (900, 600)
        simulation.ground_y = lambda: 565
        simulation.draw_scene = lambda: None
        simulation.drop_height_var = FakeHeight()
        simulation.drop_measured_label = FakeLabel()
        simulation.drop_status_label = FakeLabel()

        simulation.run_drop_test()
        block = simulation.drop_block
        self.assertAlmostEqual(
            block.impact_y - block.start_y,
            8 * app.GRID_SPACING,
        )

        for _ in range(100):
            simulation.root.tk.now += 0.1
            simulation.animate()
            if simulation.drop_block is None:
                break

        self.assertIsNone(simulation.drop_block)
        expected = math.sqrt(2 * 4.0 / app.G)
        measured = float(simulation.drop_measured_label.text.split()[1])
        self.assertAlmostEqual(measured, expected, delta=0.01)
        self.assertIn("Within the 0.12 s check tolerance.", simulation.drop_status_label.text)


if __name__ == "__main__":
    unittest.main()
