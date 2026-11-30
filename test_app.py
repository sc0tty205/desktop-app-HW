import math
import unittest
from types import SimpleNamespace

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
    def test_building_piece_falls_four_meters_in_gravity_time(self):
        simulation = app.ShakeDownApp.__new__(app.ShakeDownApp)
        ground_y = 500
        simulation.ground_y = lambda: ground_y
        simulation.table_geometry = lambda: (450, 1000, 1000)
        piece = app.Piece(
            "mass",
            300,
            ground_y - 8 - app.PIECE_TYPES["mass"]["height"] / 2 - 4 * app.PIXELS_PER_METER,
            dynamic=True,
        )
        simulation.pieces = [piece]
        simulation.joints = []
        dt = 1 / 60
        peak_speed = 0.0

        for step in range(120):
            piece.vy += app.G * app.PIXELS_PER_METER * dt
            piece.y += piece.vy * dt
            peak_speed = max(peak_speed, math.hypot(piece.vx, piece.vy))
            simulation.resolve_physics(dt)
            if simulation.piece_bounds(piece)[3] >= ground_y - 8:
                elapsed = (step + 1) * dt
                break
        else:
            self.fail("Building piece did not reach the ground")

        expected = math.sqrt(2 * 4.0 / app.G)
        self.assertAlmostEqual(elapsed, expected, delta=0.12)
        self.assertGreater(peak_speed, 20)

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


class PieceInteractionTestCase(unittest.TestCase):
    def make_simulation(self):
        simulation = app.ShakeDownApp.__new__(app.ShakeDownApp)
        piece = app.Piece("beam", 300, 200)
        simulation.running = False
        simulation.pieces = [piece]
        simulation.dragging = None
        simulation.drag_offset = (0.0, 0.0)
        simulation.drag_start_position = (0.0, 0.0)
        simulation.drag_moved = False
        simulation.table_geometry = lambda: (400, 400, 300)
        simulation.rebuild_joints = lambda: None
        simulation.draw_scene = lambda: None
        simulation.update_inventory = lambda: None
        return simulation, piece

    def test_dragging_piece_keeps_it_and_updates_its_position(self):
        simulation, piece = self.make_simulation()
        simulation.on_canvas_click(SimpleNamespace(x=300, y=200))
        simulation.on_canvas_drag(SimpleNamespace(x=350, y=250))
        simulation.on_canvas_release(SimpleNamespace(x=350, y=250))

        self.assertIn(piece, simulation.pieces)
        self.assertEqual((piece.x, piece.y), (350, 250))

    def test_clicking_piece_without_drag_still_removes_it(self):
        simulation, piece = self.make_simulation()
        event = SimpleNamespace(x=300, y=200)
        simulation.on_canvas_click(event)
        simulation.on_canvas_release(event)

        self.assertNotIn(piece, simulation.pieces)


if __name__ == "__main__":
    unittest.main()
