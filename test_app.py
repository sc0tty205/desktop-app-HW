import csv
import math
import tempfile
import unittest
import zipfile
from types import SimpleNamespace
from xml.etree import ElementTree as ET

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

    def cget(self, key):
        return self.text if key == "text" else None


class FakeHeight:
    def get(self):
        return 4.0


class FakeValue:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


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
        self.assertLessEqual(abs(measured - expected), 0.12)
        self.assertIn("Within the 0.12 s check tolerance.", simulation.drop_status_label.text)


class MotionMeasurementTestCase(unittest.TestCase):
    def test_ten_cycle_measurement_completes_at_default_frequency(self):
        simulation = app.ShakeDownApp.__new__(app.ShakeDownApp)
        simulation.root = FakeRoot()
        simulation.last_frame = simulation.root.tk.now
        simulation.running = True
        simulation.start_time = simulation.root.tk.now
        simulation.elapsed = 0.0
        simulation.amplitude_var = FakeValue(0.30)
        simulation.frequency_var = FakeValue(1.0)
        simulation.motion_var = FakeValue("Sinusoidal shake")
        simulation.motion_tracking = True
        simulation.table_motion_start = simulation.root.tk.now
        simulation.table_previous_sign = 0
        simulation.table_half_cycles = 0
        simulation.table_min = 0.0
        simulation.table_max = 0.0
        simulation.drop_block = None
        simulation.pieces = []
        simulation.joints = []
        simulation.acceleration_history = []
        simulation.result_labels = {
            key: FakeLabel()
            for key in ("Elapsed time", "Strongest survived", "Status", "Floor touching ground")
        }
        simulation.elapsed_label = FakeLabel()
        simulation.start_button = FakeLabel()
        simulation.status_label = FakeLabel()
        simulation.strongest_survived = None
        simulation.test_peak_acceleration = 0.0
        simulation.paused_elapsed = 0.0
        simulation.floor_touching = False
        simulation.earthquake_velocity = 0.0
        simulation.earthquake_displacement = 0.0
        simulation.get_canvas_size = lambda: (900, 600)
        simulation.table_geometry = lambda: (450, 480, 720)
        simulation.ground_y = lambda: 565
        simulation.draw_scene = lambda: None
        simulation.resolve_physics = lambda _dt: None
        simulation.floor_has_touched_ground = lambda: False
        simulation.motion_measure_label = FakeLabel()

        for _ in range(1000):
            simulation.root.tk.now += 0.016
            simulation.animate()
            if not simulation.running:
                break

        self.assertFalse(simulation.motion_tracking)
        self.assertRegex(simulation.motion_measure_label.text, r"Amplitude: [0-9.]+ m")
        self.assertRegex(simulation.motion_measure_label.text, r"Frequency: [0-9.]+ Hz")
        self.assertRegex(simulation.motion_measure_label.text, r"10 cycles: 10\.000 s")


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


class FileFeatureTestCase(unittest.TestCase):
    def test_project_data_round_trips_piece_positions_and_settings(self):
        source_piece = app.Piece("beam", 320.0, 180.0, angle=12.5)
        data = app.make_project_data(
            [source_piece], 0.45, 1.7, "Sinusoidal shake", 3.25
        )

        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/project.json"
            app.write_project_file(path, data)
            pieces, settings = app.read_project_file(path)

        self.assertEqual(len(pieces), 1)
        self.assertEqual(
            (pieces[0].kind, pieces[0].x, pieces[0].y, pieces[0].angle),
            ("beam", 320.0, 180.0, 12.5),
        )
        self.assertEqual(pieces[0].original_position, (320.0, 180.0, 12.5))
        self.assertEqual(settings, {
            "amplitude": 0.45,
            "frequency": 1.7,
            "motion_mode": "Sinusoidal shake",
            "drop_height": 3.25,
        })

    def test_project_data_rejects_invalid_piece_and_settings(self):
        data = app.make_project_data([], 0.3, 1.0, "Sinusoidal shake", 2.0)
        data["pieces"] = [{"kind": "unknown", "x": 0, "y": 0, "angle": 0}]

        with self.assertRaisesRegex(ValueError, "unsupported type"):
            app.parse_project_data(data)

        data["pieces"] = []
        data["settings"]["frequency"] = 0
        with self.assertRaisesRegex(ValueError, "supported range"):
            app.parse_project_data(data)

    def test_csv_export_writes_unicode_and_numeric_values(self):
        rows = [["Field", "Value"], ["Status", "Floor touched · Yes"], ["Count", 3]]
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/results.csv"
            app.write_csv_file(path, rows)

            with open(path, encoding="utf-8-sig", newline="") as exported:
                self.assertEqual(list(csv.reader(exported)), [
                    ["Field", "Value"],
                    ["Status", "Floor touched · Yes"],
                    ["Count", "3"],
                ])

    def test_excel_export_is_a_valid_workbook_with_result_cells(self):
        rows = [["Field", "Value"], ["Status", "Collapsed · <floor>"], ["Count", 3]]
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/results.xlsx"
            app.write_xlsx_file(path, rows)

            with zipfile.ZipFile(path) as workbook:
                self.assertIsNone(workbook.testzip())
                workbook_xml = ET.fromstring(workbook.read("xl/workbook.xml"))
                namespace = {"sheet": app.SPREADSHEET_NS}
                self.assertEqual(
                    workbook_xml.find("sheet:sheets/sheet:sheet", namespace).get("name"),
                    "Results",
                )
                sheet = ET.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
                cells = {
                    cell.get("r"): "".join(cell.itertext())
                    for cell in sheet.findall(".//sheet:c", namespace)
                }
                self.assertIn("Collapsed · <floor>", cells["B2"])
                self.assertEqual(cells["B3"], "3")

    def test_result_export_includes_current_project_and_test_values(self):
        simulation = app.ShakeDownApp.__new__(app.ShakeDownApp)
        simulation.pieces = [app.Piece("beam", 200, 200), app.Piece("mass", 200, 160)]
        simulation.motion_var = FakeValue("Sinusoidal shake")
        simulation.amplitude_var = FakeValue(0.3)
        simulation.frequency_var = FakeValue(1.0)
        simulation.drop_height_var = FakeValue(4.0)
        simulation.result_labels = {"Status": FakeLabel()}
        simulation.result_labels["Status"].text = "Survived 10 seconds"
        simulation.drop_status_label = FakeLabel()
        simulation.drop_status_label.text = "Within tolerance"
        simulation.elapsed = 10.0
        simulation.strongest_survived = 5.2
        simulation.broken_joint_count = 1
        simulation.floor_touching = False
        simulation.last_drop_height = 4.0
        simulation.drop_measured_time = 0.912
        simulation.motion_measurement = {
            "amplitude": 0.3,
            "frequency": 1.0,
            "duration": 10.0,
        }

        rows = simulation.get_export_rows()
        values = {(row[0], row[1]): row[2] for row in rows[1:]}

        self.assertEqual(values[("Project", "Total cost")], 65)
        self.assertEqual(values[("Project", "Piece inventory")], "Beam: 1, Floor mass: 1")
        self.assertEqual(values[("Test results", "Status")], "Survived 10 seconds")
        self.assertEqual(values[("Test results", "Broken joints")], 1)
        self.assertAlmostEqual(values[("Drop validation", "Measured fall time")], 0.912)
        self.assertAlmostEqual(values[("Motion validation", "Measured frequency")], 1.0)


if __name__ == "__main__":
    unittest.main()
