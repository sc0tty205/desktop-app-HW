import csv
import json
import math
import tkinter as tk
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional
from xml.etree import ElementTree as ET


G = 9.81
GRID_SPACING = 20
METERS_PER_GRID_SQUARE = 0.5
PIXELS_PER_METER = GRID_SPACING / METERS_PER_GRID_SQUARE
MAX_PIECE_SPEED_METERS_PER_SECOND = 20
EARTHQUAKE_RECORD = [
    0.00, 0.08, 0.16, 0.31, 0.48, 0.62, 0.74, 0.82,
    0.71, 0.55, 0.38, 0.21, -0.04, -0.29, -0.51, -0.68,
    -0.75, -0.64, -0.46, -0.25, 0.02, 0.34, 0.61, 0.72,
    0.56, 0.39, 0.18, -0.08, -0.36, -0.58, -0.67, -0.49,
    -0.21, 0.11, 0.43, 0.58, 0.44, 0.24, 0.05, -0.12,
    -0.30, -0.38, -0.31, -0.16, 0.02, 0.17, 0.26, 0.21,
    0.12, 0.03, -0.06, -0.11, -0.08, -0.03,
]

PIECE_TYPES = {
    "column": {"name": "Column", "price": 50, "width": 18, "height": 86,
               "strength": 500, "color": "#ed7a35", "detail": "500 N"},
    "beam": {"name": "Beam", "price": 40, "width": 86, "height": 18,
             "strength": 400, "color": "#3e9aaa", "detail": "400 N"},
    "brace": {"name": "Brace", "price": 30, "width": 82, "height": 12,
               "strength": 300, "color": "#16324a", "detail": "300 N"},
    "brace-opposite": {"name": "Brace Opposite", "price": 30, "width": 82, "height": 12,
                       "strength": 300, "color": "#16324a", "detail": "300 N"},
    "mass": {"name": "Floor mass", "price": 25, "width": 48, "height": 30,
             "strength": math.inf, "color": "#647789", "detail": "20 kg"},
}

PROJECT_FORMAT = "earthquake-shake-down"
PROJECT_VERSION = 1
MOTION_MODES = ("Sinusoidal shake", "Wasatch Front earthquake record")
SPREADSHEET_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"


def make_project_data(pieces, amplitude, frequency, motion_mode, drop_height):
    return {
        "format": PROJECT_FORMAT,
        "version": PROJECT_VERSION,
        "settings": {
            "amplitude": amplitude,
            "frequency": frequency,
            "motion_mode": motion_mode,
            "drop_height": drop_height,
        },
        "pieces": [
            {"kind": piece.kind, "x": piece.x, "y": piece.y, "angle": piece.angle}
            for piece in pieces
        ],
    }


def parse_project_data(data):
    if not isinstance(data, dict):
        raise ValueError("Project data must be a JSON object.")
    version = data.get("version")
    if (data.get("format") != PROJECT_FORMAT or isinstance(version, bool) or
            not isinstance(version, int) or version != PROJECT_VERSION):
        raise ValueError("This project format or version is not supported.")

    settings = data.get("settings")
    if not isinstance(settings, dict):
        raise ValueError("Project settings are missing or invalid.")

    def finite_number(value, description):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{description} must be a number.")
        try:
            number = float(value)
        except OverflowError as error:
            raise ValueError(f"{description} must be finite.") from error
        if not math.isfinite(number):
            raise ValueError(f"{description} must be finite.")
        return number

    def number_setting(name, minimum, maximum):
        value = settings.get(name)
        number = finite_number(value, f"Project setting '{name}'")
        if not minimum <= number <= maximum:
            raise ValueError(f"Project setting '{name}' is outside its supported range.")
        return number

    amplitude = number_setting("amplitude", 0.05, 1.0)
    frequency = number_setting("frequency", 0.1, 5.0)
    drop_height = number_setting("drop_height", 0.25, 5.0)
    motion_mode = settings.get("motion_mode")
    if not isinstance(motion_mode, str) or motion_mode not in MOTION_MODES:
        raise ValueError("Project motion mode is not supported.")

    serialized_pieces = data.get("pieces")
    if not isinstance(serialized_pieces, list):
        raise ValueError("Project pieces must be a list.")
    pieces = []
    for index, serialized_piece in enumerate(serialized_pieces, start=1):
        if not isinstance(serialized_piece, dict):
            raise ValueError(f"Project piece {index} is invalid.")
        kind = serialized_piece.get("kind")
        if not isinstance(kind, str) or kind not in PIECE_TYPES:
            raise ValueError(f"Project piece {index} has an unsupported type.")
        coordinates = []
        for coordinate in ("x", "y", "angle"):
            description = f"Project piece {index} has an invalid {coordinate}"
            coordinates.append(finite_number(serialized_piece.get(coordinate), description))
        piece = Piece(kind, coordinates[0], coordinates[1], angle=coordinates[2])
        piece.original_position = (piece.x, piece.y, piece.angle)
        pieces.append(piece)

    return pieces, {
        "amplitude": amplitude,
        "frequency": frequency,
        "motion_mode": motion_mode,
        "drop_height": drop_height,
    }


def write_project_file(path, data):
    with open(path, "w", encoding="utf-8") as project_file:
        json.dump(data, project_file, indent=2)


def read_project_file(path):
    with open(path, "r", encoding="utf-8") as project_file:
        return parse_project_data(json.load(project_file))


def write_csv_file(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as output:
        csv.writer(output).writerows(rows)


def _column_name(index):
    name = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _worksheet_xml(rows):
    worksheet = ET.Element(f"{{{SPREADSHEET_NS}}}worksheet")
    sheet_data = ET.SubElement(worksheet, f"{{{SPREADSHEET_NS}}}sheetData")
    for row_index, values in enumerate(rows, start=1):
        row_element = ET.SubElement(
            sheet_data, f"{{{SPREADSHEET_NS}}}row", {"r": str(row_index)}
        )
        for column_index, value in enumerate(values, start=1):
            if value is None:
                continue
            cell = ET.SubElement(
                row_element,
                f"{{{SPREADSHEET_NS}}}c",
                {"r": f"{_column_name(column_index)}{row_index}"},
            )
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                cell.set("t", "inlineStr")
                inline_string = ET.SubElement(cell, f"{{{SPREADSHEET_NS}}}is")
                text = ET.SubElement(inline_string, f"{{{SPREADSHEET_NS}}}t")
                text.text = str(value)
            else:
                if isinstance(value, float) and not math.isfinite(value):
                    raise ValueError("Spreadsheet values must be finite numbers.")
                number = ET.SubElement(cell, f"{{{SPREADSHEET_NS}}}v")
                number.text = format(value, ".15g") if isinstance(value, float) else str(value)
    return ET.tostring(worksheet, encoding="utf-8", xml_declaration=True)


def write_xlsx_file(path, rows):
    ET.register_namespace("", SPREADSHEET_NS)
    ET.register_namespace("r", OFFICE_REL_NS)

    content_types = ET.Element(f"{{{CONTENT_TYPES_NS}}}Types")
    ET.SubElement(content_types, f"{{{CONTENT_TYPES_NS}}}Default", {
        "Extension": "rels",
        "ContentType": "application/vnd.openxmlformats-package.relationships+xml",
    })
    ET.SubElement(content_types, f"{{{CONTENT_TYPES_NS}}}Default", {
        "Extension": "xml",
        "ContentType": "application/xml",
    })
    ET.SubElement(content_types, f"{{{CONTENT_TYPES_NS}}}Override", {
        "PartName": "/xl/workbook.xml",
        "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    })
    ET.SubElement(content_types, f"{{{CONTENT_TYPES_NS}}}Override", {
        "PartName": "/xl/worksheets/sheet1.xml",
        "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
    })

    package_relationships = ET.Element(f"{{{PACKAGE_REL_NS}}}Relationships")
    ET.SubElement(package_relationships, f"{{{PACKAGE_REL_NS}}}Relationship", {
        "Id": "rId1",
        "Type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument",
        "Target": "xl/workbook.xml",
    })

    workbook = ET.Element(f"{{{SPREADSHEET_NS}}}workbook")
    sheets = ET.SubElement(workbook, f"{{{SPREADSHEET_NS}}}sheets")
    ET.SubElement(sheets, f"{{{SPREADSHEET_NS}}}sheet", {
        "name": "Results",
        "sheetId": "1",
        f"{{{OFFICE_REL_NS}}}id": "rId1",
    })

    workbook_relationships = ET.Element(f"{{{PACKAGE_REL_NS}}}Relationships")
    ET.SubElement(workbook_relationships, f"{{{PACKAGE_REL_NS}}}Relationship", {
        "Id": "rId1",
        "Type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet",
        "Target": "worksheets/sheet1.xml",
    })

    parts = {
        "[Content_Types].xml": ET.tostring(content_types, encoding="utf-8", xml_declaration=True),
        "_rels/.rels": ET.tostring(
            package_relationships, encoding="utf-8", xml_declaration=True
        ),
        "xl/workbook.xml": ET.tostring(workbook, encoding="utf-8", xml_declaration=True),
        "xl/_rels/workbook.xml.rels": ET.tostring(
            workbook_relationships, encoding="utf-8", xml_declaration=True
        ),
        "xl/worksheets/sheet1.xml": _worksheet_xml(rows),
    }
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as workbook_file:
        for name, content in parts.items():
            workbook_file.writestr(name, content)


@dataclass
class Piece:
    kind: str
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    angle: float = 0.0
    dynamic: bool = False
    broken: bool = False
    item_id: Optional[int] = None
    original_position: tuple = field(default=(0.0, 0.0, 0.0))


@dataclass
class Joint:
    first: Piece
    second: Piece
    strength: float
    broken: bool = False


@dataclass
class DropBlock:
    x: float
    y: float
    start_y: float
    impact_y: float
    started_at: float


class ShakeDownApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Earthquake Shake-Down")
        self.root.geometry("1280x820")
        self.root.minsize(980, 720)

        self.selected_kind: Optional[str] = None
        self.pieces: list[Piece] = []
        self.joints: list[Joint] = []
        self.running = False
        self.dragging: Optional[Piece] = None
        self.drag_offset = (0.0, 0.0)
        self.drag_start_position = (0.0, 0.0)
        self.drag_moved = False
        self.start_time = 0.0
        self.elapsed = 0.0
        self.paused_elapsed = 0.0
        self.strongest_survived: Optional[float] = None
        self.test_peak_acceleration: Optional[float] = None
        self.broken_joint_count = 0
        self.floor_touching = False
        self.table_x = 400
        self.table_width = 720
        self.table_y = 0
        self.acceleration_history: list[tuple[float, float]] = []
        self.earthquake_velocity = 0.0
        self.earthquake_displacement = 0.0
        self.drop_block: Optional[DropBlock] = None
        self.drop_height = 2.0
        self.last_drop_height: Optional[float] = None
        self.drop_measured_time: Optional[float] = None
        self.motion_tracking = False
        self.motion_measurement: Optional[dict[str, float]] = None
        self.table_motion_start = 0.0
        self.table_previous_sign = 0
        self.table_half_cycles = 0
        self.table_min = 0.0
        self.table_max = 0.0
        self.last_frame = 0.0
        self.current_project_path: Optional[str] = None

        self.configure_styles()
        self.build_ui()
        self.build_file_menu()
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.root.bind("<Configure>", self.on_resize)
        self.root.after(16, self.animate)

    def configure_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background="#f4f1e7")
        style.configure("Card.TFrame", background="#fffdf7")
        style.configure("TLabel", background="#fffdf7", foreground="#16324a")
        style.configure("Title.TLabel", font=("TkDefaultFont", 18, "bold"),
                        background="#fffdf7", foreground="#16324a")
        style.configure("Heading.TLabel", font=("TkDefaultFont", 11, "bold"),
                        background="#fffdf7", foreground="#16324a")
        style.configure("Muted.TLabel", foreground="#647789", background="#fffdf7")
        style.configure("Primary.TButton", font=("TkDefaultFont", 10, "bold"),
                        padding=(10, 7), foreground="white", background="#ed7a35")
        style.map("Primary.TButton", background=[("active", "#b75424")])
        style.configure("Secondary.TButton", padding=(8, 7))

    def build_file_menu(self):
        modifier = "⌘" if self.root.tk.call("tk", "windowingsystem") == "aqua" else "Ctrl"
        menu_bar = tk.Menu(self.root)
        file_menu = tk.Menu(menu_bar, tearoff=False)
        file_menu.add_command(label="Open Project...", command=self.open_project,
                              accelerator=f"{modifier}+O")
        file_menu.add_command(label="Save Project", command=self.save_project,
                              accelerator=f"{modifier}+S")
        file_menu.add_command(label="Save Project As...", command=self.save_project_as)
        file_menu.add_separator()
        file_menu.add_command(
            label="Export Results as CSV...",
            command=lambda: self.export_results("csv"),
        )
        file_menu.add_command(
            label="Export Results as Excel...",
            command=lambda: self.export_results("xlsx"),
        )
        menu_bar.add_cascade(label="File", menu=file_menu)
        self.root.configure(menu=menu_bar)
        if modifier == "⌘":
            self.root.bind("<Command-o>", self.open_project)
            self.root.bind("<Command-s>", self.save_project)
        else:
            self.root.bind("<Control-o>", self.open_project)
            self.root.bind("<Control-s>", self.save_project)

    def save_project(self, _event=None):
        if self.running:
            messagebox.showwarning(
                "Test in progress", "Pause the test before saving a project.", parent=self.root
            )
            return
        if self.current_project_path:
            self.write_project(self.current_project_path)
        else:
            self.save_project_as()

    def save_project_as(self, _event=None):
        if self.running:
            messagebox.showwarning(
                "Test in progress", "Pause the test before saving a project.", parent=self.root
            )
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save Project",
            defaultextension=".json",
            filetypes=[("Shake-Down project (*.json)", "*.json"), ("All files", "*.*")],
        )
        if path:
            self.write_project(path)

    def write_project(self, path):
        try:
            data = make_project_data(
                self.pieces,
                self.amplitude_var.get(),
                self.frequency_var.get(),
                self.motion_var.get(),
                self.drop_height_var.get(),
            )
            write_project_file(path, data)
        except (OSError, TypeError, ValueError, tk.TclError) as error:
            messagebox.showerror("Could not save project", str(error), parent=self.root)
            return
        self.current_project_path = str(path)
        self.root.title(f"Earthquake Shake-Down — {Path(path).name}")

    def open_project(self, _event=None):
        if self.running:
            messagebox.showwarning(
                "Test in progress", "Pause the test before opening a project.", parent=self.root
            )
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Open Project",
            filetypes=[("Shake-Down project (*.json)", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            pieces, settings = read_project_file(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not open project", str(error), parent=self.root)
            return

        self.clear()
        self.pieces = pieces
        self.drop_height = settings["drop_height"]
        self.amplitude_var.set(settings["amplitude"])
        self.frequency_var.set(settings["frequency"])
        self.motion_var.set(settings["motion_mode"])
        self.drop_height_var.set(settings["drop_height"])
        self.motion_changed()
        self.update_drop_expected()
        self.rebuild_joints()
        self.update_inventory()
        self.draw_scene()
        self.current_project_path = str(path)
        self.root.title(f"Earthquake Shake-Down — {Path(path).name}")

    def export_results(self, file_format):
        if file_format == "csv":
            extension = ".csv"
            file_type = ("CSV file (*.csv)", "*.csv")
        elif file_format == "xlsx":
            extension = ".xlsx"
            file_type = ("Excel workbook (*.xlsx)", "*.xlsx")
        else:
            raise ValueError(f"Unsupported export format: {file_format}")

        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export Results",
            defaultextension=extension,
            filetypes=[file_type, ("All files", "*.*")],
        )
        if not path:
            return
        try:
            rows = self.get_export_rows()
            if file_format == "csv":
                write_csv_file(path, rows)
            else:
                write_xlsx_file(path, rows)
        except (OSError, ValueError, csv.Error, tk.TclError) as error:
            messagebox.showerror("Could not export results", str(error), parent=self.root)
            return
        messagebox.showinfo("Results exported", f"Results saved to:\n{path}", parent=self.root)

    def get_export_rows(self):
        piece_counts = {kind: 0 for kind in PIECE_TYPES}
        total_cost = 0
        for piece in self.pieces:
            piece_counts[piece.kind] += 1
            total_cost += PIECE_TYPES[piece.kind]["price"]
        inventory = ", ".join(
            f"{PIECE_TYPES[kind]['name']}: {count}"
            for kind, count in piece_counts.items()
            if count
        ) or "No pieces"
        measured_drop_height = (
            self.last_drop_height
            if self.last_drop_height is not None
            else self.drop_height_var.get()
        )

        rows = [
            ["Category", "Field", "Value", "Unit"],
            ["Project", "Piece count", len(self.pieces), "pieces"],
            ["Project", "Piece inventory", inventory, ""],
            ["Project", "Total cost", total_cost, "USD"],
            ["Test settings", "Motion mode", self.motion_var.get(), ""],
            ["Test settings", "Amplitude", self.amplitude_var.get(), "m"],
            ["Test settings", "Frequency", self.frequency_var.get(), "Hz"],
            ["Test settings", "Drop-test height", self.drop_height_var.get(), "m"],
            ["Test results", "Status", self.result_labels["Status"].cget("text"), ""],
            ["Test results", "Elapsed time", self.elapsed, "s"],
            ["Test results", "Strongest survived", self.strongest_survived or "", "m/s^2"],
            ["Test results", "Broken joints", self.broken_joint_count, "joints"],
            ["Test results", "Floor touching ground", "Yes" if self.floor_touching else "No", ""],
            ["Drop validation", "Measured test height",
             self.last_drop_height if self.last_drop_height is not None else "", "m"],
            ["Drop validation", "Calculated fall time",
             math.sqrt(2 * measured_drop_height / G), "s"],
            ["Drop validation", "Measured fall time",
             self.drop_measured_time if self.drop_measured_time is not None else "", "s"],
            ["Drop validation", "Status", self.drop_status_label.cget("text"), ""],
        ]
        if self.motion_measurement is None:
            rows.extend([
                ["Motion validation", "Measured amplitude", "", "m"],
                ["Motion validation", "Measured frequency", "", "Hz"],
                ["Motion validation", "10-cycle duration", "", "s"],
            ])
        else:
            rows.extend([
                ["Motion validation", "Measured amplitude",
                 self.motion_measurement["amplitude"], "m"],
                ["Motion validation", "Measured frequency",
                 self.motion_measurement["frequency"], "Hz"],
                ["Motion validation", "10-cycle duration",
                 self.motion_measurement["duration"], "s"],
            ])
        return rows

    def build_ui(self):
        root_frame = tk.Frame(self.root, bg="#f4f1e7")
        root_frame.pack(fill="both", expand=True, padx=16, pady=12)

        header = tk.Frame(root_frame, bg="#f4f1e7")
        header.pack(fill="x", pady=(0, 8))
        tk.Label(header, text="Earthquake Shake-Down", font=("TkDefaultFont", 20, "bold"),
                 fg="#16324a", bg="#f4f1e7").pack(side="left")
        tk.Label(header, text="2D structural simulation", fg="#647789",
                 bg="#f4f1e7").pack(side="left", padx=(10, 0), pady=(8, 0))
        self.status_label = tk.Label(header, text="Stopped · Ready to build",
                                     fg="#3f865d", bg="#eef5ef",
                                     font=("TkDefaultFont", 9, "bold"),
                                     padx=10, pady=5)
        self.status_label.pack(side="right")

        main = tk.Frame(root_frame, bg="#f4f1e7")
        main.pack(fill="both", expand=True)

        left = ttk.Frame(main, style="Card.TFrame")
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        left_inner = ttk.Frame(left, style="Card.TFrame")
        left_inner.pack(fill="both", expand=True, padx=12, pady=12)

        canvas_header = ttk.Frame(left_inner, style="Card.TFrame")
        canvas_header.pack(fill="x")
        ttk.Label(canvas_header, text="Tower and shake table", style="Heading.TLabel").pack(side="left")
        ttk.Label(
            canvas_header,
            text=f"Scale: 1 square = {METERS_PER_GRID_SQUARE:g} m",
            style="Muted.TLabel",
        ).pack(side="right")

        self.canvas = tk.Canvas(left_inner, height=470, bg="#edf5f3",
                                highlightthickness=1, highlightbackground="#bed0d1")
        self.canvas.pack(fill="both", expand=True, pady=(8, 8))
        self.elapsed_label = ttk.Label(canvas_header, text="Elapsed 0.0 s",
                                       style="Muted.TLabel")
        self.elapsed_label.pack(side="right", padx=(16, 16))

        plot_frame = ttk.Frame(left_inner, style="Card.TFrame")
        plot_frame.pack(fill="x")
        ttk.Label(plot_frame, text="Horizontal acceleration history",
                  style="Heading.TLabel").pack(anchor="w")
        self.plot = tk.Canvas(plot_frame, height=110, bg="#fffdf7",
                              highlightthickness=1, highlightbackground="#d8ded8")
        self.plot.pack(fill="x", pady=(5, 0))

        right = ttk.Frame(main, style="TFrame")
        right.pack(side="right", fill="y")
        right.configure(width=350)
        right.pack_propagate(False)

        pieces_card = self.make_card(right, "Building pieces")
        piece_grid = tk.Frame(pieces_card, bg="#fffdf7")
        piece_grid.pack(fill="x", padx=10, pady=(2, 8))
        self.piece_buttons = {}
        for kind, details in PIECE_TYPES.items():
            button = tk.Button(
                piece_grid, text=f"{details['name']}\n${details['price']} · {details['detail']}",
                font=("TkDefaultFont", 9), wraplength=150, justify="left",
                relief="solid", borderwidth=1, bg="#fffdf7", fg="#16324a",
                activebackground="#edf5f3", cursor="hand2",
                command=lambda k=kind: self.select_piece(k),
            )
            button.pack(fill="x", pady=2)
            self.piece_buttons[kind] = button

        shake_card = self.make_card(right, "Shake settings")
        tk.Label(shake_card, text="Amplitude", fg="#647789", bg="#fffdf7").pack(anchor="w", padx=10)
        self.amplitude_var = tk.DoubleVar(value=0.30)
        self.amplitude_scale = tk.Scale(shake_card, from_=0.05, to=1.0, resolution=0.05,
                                        orient="horizontal", variable=self.amplitude_var,
                                        command=self.update_motion_labels)
        self.amplitude_scale.pack(fill="x", padx=8)
        tk.Label(shake_card, text="Frequency", fg="#647789", bg="#fffdf7").pack(anchor="w", padx=10)
        self.frequency_var = tk.DoubleVar(value=1.0)
        self.frequency_scale = tk.Scale(shake_card, from_=0.1, to=5.0, resolution=0.1,
                                        orient="horizontal", variable=self.frequency_var,
                                        command=self.update_motion_labels)
        self.frequency_scale.pack(fill="x", padx=8)
        tk.Label(shake_card, text="Motion mode", fg="#647789", bg="#fffdf7").pack(anchor="w", padx=10)
        self.motion_var = tk.StringVar(value="Sinusoidal shake")
        motion_combo = ttk.Combobox(shake_card, textvariable=self.motion_var, state="readonly",
                                    values=["Sinusoidal shake", "Wasatch Front earthquake record"])
        motion_combo.pack(fill="x", padx=10, pady=(2, 8))
        motion_combo.bind("<<ComboboxSelected>>", self.motion_changed)

        control_row = tk.Frame(shake_card, bg="#fffdf7")
        control_row.pack(fill="x", padx=10, pady=(0, 8))
        self.start_button = tk.Button(control_row, text="Start test", command=self.toggle_test,
                                      bg="#ed7a35", fg="white", font=("TkDefaultFont", 9, "bold"),
                                      relief="flat", padx=8)
        self.start_button.pack(side="left", fill="x", expand=True, padx=(0, 4))
        tk.Button(control_row, text="Reset", command=self.reset, relief="solid",
                  bg="#fffdf7", padx=8).pack(side="left", padx=2)
        tk.Button(control_row, text="Clear", command=self.clear, relief="solid",
                  bg="#fffdf7", padx=8).pack(side="left", padx=2)

        results_card = self.make_card(right, "Results")
        self.result_labels = {}
        for label in ["Status", "Elapsed time", "Total cost", "Strongest survived",
                      "Broken joints", "Floor touching ground"]:
            row = tk.Frame(results_card, bg="#fffdf7")
            row.pack(fill="x", padx=10, pady=2)
            tk.Label(row, text=label, fg="#647789", bg="#fffdf7",
                     anchor="w").pack(side="left")
            value = tk.Label(row, text="—", fg="#16324a", bg="#fffdf7",
                             font=("TkDefaultFont", 9, "bold"), anchor="e")
            value.pack(side="right")
            self.result_labels[label] = value
        self.result_labels["Status"].configure(text="Ready to build")
        self.result_labels["Elapsed time"].configure(text="0.0 s")
        self.result_labels["Total cost"].configure(text="$0")
        self.result_labels["Strongest survived"].configure(text="— m/s²")
        self.result_labels["Broken joints"].configure(text="0")
        self.result_labels["Floor touching ground"].configure(text="No")

        validation_card = self.make_card(right, "Physics validation")
        tk.Label(validation_card, text="Known height (m)", fg="#647789",
                 bg="#fffdf7").pack(anchor="w", padx=10)
        self.drop_height_var = tk.DoubleVar(value=2.0)
        drop_entry = tk.Entry(validation_card, textvariable=self.drop_height_var)
        drop_entry.pack(fill="x", padx=10)
        drop_entry.bind("<KeyRelease>", self.update_drop_expected)
        self.drop_expected_label = tk.Label(validation_card, text="Expected fall time: 0.639 s",
                                            fg="#647789", bg="#fffdf7")
        self.drop_expected_label.pack(anchor="w", padx=10, pady=(4, 0))
        self.drop_measured_label = tk.Label(validation_card, text="Measured: —",
                                            fg="#647789", bg="#fffdf7")
        self.drop_measured_label.pack(anchor="w", padx=10)
        self.drop_status_label = tk.Label(validation_card, text="Set a height, then drop a block.",
                                          fg="#647789", bg="#fffdf7", wraplength=330)
        self.drop_status_label.pack(anchor="w", padx=10)
        tk.Button(validation_card, text="Run drop test", command=self.run_drop_test,
                  bg="#fffdf7", relief="solid").pack(anchor="w", padx=10, pady=(4, 8))
        self.motion_measure_label = tk.Label(
            validation_card,
            text="Amplitude: —  Frequency: —\n10 cycles: —",
            fg="#647789", bg="#fffdf7", justify="left",
        )
        self.motion_measure_label.pack(anchor="w", padx=10, pady=(0, 8))

        self.draw_scene()
        self.update_inventory()

    def make_card(self, parent, title):
        card = ttk.Frame(parent, style="Card.TFrame", relief="solid", borderwidth=1)
        card.pack(fill="x", pady=(0, 8))
        ttk.Label(card, text=title, style="Heading.TLabel").pack(anchor="w", padx=10, pady=(8, 4))
        return card

    def select_piece(self, kind):
        if self.running:
            return
        self.selected_kind = None if self.selected_kind == kind else kind
        for piece_kind, button in self.piece_buttons.items():
            selected = piece_kind == self.selected_kind
            button.configure(relief="solid", borderwidth=3 if selected else 1,
                             bg="#edf5f3" if selected else "#fffdf7")
        if self.selected_kind:
            self.result_labels["Status"].configure(text=f"{PIECE_TYPES[kind]['name']} selected — click the table")
        else:
            self.update_status_for_build()

    def get_canvas_size(self):
        width = max(600, self.canvas.winfo_width())
        height = max(470, self.canvas.winfo_height())
        return width, height

    def table_geometry(self):
        width, height = self.get_canvas_size()
        table_width = min(720, width - 80)
        table_x = width / 2
        table_y = height - 104
        return table_x, table_y, table_width

    def ground_y(self):
        return self.get_canvas_size()[1] - 35

    def draw_scene(self):
        self.canvas.delete("all")
        width, height = self.get_canvas_size()
        self.table_x, self.table_y, self.table_width = self.table_geometry()

        self.canvas.create_text(
            12, 12, text=f"Scale: 1 square = {METERS_PER_GRID_SQUARE:g} m",
            anchor="nw", fill="#647789", font=("TkDefaultFont", 8),
        )
        grid_color = "#dde9e7"
        for x in range(GRID_SPACING, int(width), GRID_SPACING):
            self.canvas.create_line(x, 0, x, height - 35, fill=grid_color)
        for y in range(GRID_SPACING, int(height - 35), GRID_SPACING):
            self.canvas.create_line(0, y, width, y, fill=grid_color)

        left = self.table_x - self.table_width / 2
        right = self.table_x + self.table_width / 2
        top = self.table_y
        deck_y = top + 12
        self.canvas.create_rectangle(left - 8, top - 4, right + 8, deck_y + 18,
                                     fill="#16324a", outline="#16324a")
        self.canvas.create_rectangle(left - 12, deck_y - 4, right + 12, deck_y + 8,
                                     fill="#3e9aaa", outline="#16324a")
        self.canvas.create_line(left - 20, deck_y + 18, right + 20, deck_y + 18,
                                fill="#647789", width=3)

        ground = self.ground_y()
        self.canvas.create_rectangle(0, ground - 8, width, height,
                                     fill="#dce6dd", outline="")
        self.canvas.create_line(0, ground - 8, width, ground - 8,
                                fill="#647789", width=3)

        if not self.pieces:
            box_x = width / 2
            self.canvas.create_rectangle(box_x - 150, 40, box_x + 150, 112,
                                         fill="#fffdf7", outline="#d8ded8")
            self.canvas.create_text(box_x, 61, text="Start by choosing a piece",
                                    fill="#16324a", font=("TkDefaultFont", 10, "bold"))
            self.canvas.create_text(box_x, 84,
                                    text="Place columns, beams, braces, and floor masses.",
                                    fill="#647789", font=("TkDefaultFont", 9))

        for piece in self.pieces:
            self.draw_piece(piece)
        self.draw_drop_block()
        self.draw_plot()

    def draw_piece(self, piece):
        details = PIECE_TYPES[piece.kind]
        width = details["width"]
        height = details["height"]
        angle = piece.angle
        outline = "#c85850" if piece.broken else "#16324a"

        if piece.kind in ("brace", "brace-opposite"):
            sign = -1 if piece.kind == "brace" else 1
            dx = width / 2
            dy = sign * height / 2 + sign * 18
            coords = (piece.x - dx, piece.y - 12, piece.x + dx, piece.y + 12)
            item = self.canvas.create_line(*coords, fill=details["color"],
                                           width=10, smooth=True,
                                           capstyle=tk.PROJECTING)
            piece.item_id = item
        else:
            item = self.canvas.create_rectangle(
                piece.x - width / 2, piece.y - height / 2,
                piece.x + width / 2, piece.y + height / 2,
                fill=details["color"], outline=outline, width=2,
            )
            piece.item_id = item
            if piece.kind == "column":
                self.canvas.create_line(piece.x - width / 4, piece.y - height / 2 + 8,
                                        piece.x - width / 4, piece.y + height / 2 - 8,
                                        fill="#fffdf7", width=2)

    def on_canvas_click(self, event):
        if self.running:
            return
        piece = self.find_piece_at(event.x, event.y)
        if piece:
            self.dragging = piece
            self.drag_offset = (event.x - piece.x, event.y - piece.y)
            self.drag_start_position = (event.x, event.y)
            self.drag_moved = False
            return

        if not self.selected_kind:
            return
        table_x, table_y, table_width = self.table_geometry()
        left = table_x - table_width / 2
        right = table_x + table_width / 2
        if not (left <= event.x <= right and 36 <= event.y <= table_y):
            self.result_labels["Status"].configure(text="Place pieces on the shake table")
            return

        details = PIECE_TYPES[self.selected_kind]
        x = max(left + details["width"] / 2,
                min(right - details["width"] / 2,
                    round(event.x / GRID_SPACING) * GRID_SPACING))
        y = max(36 + details["height"] / 2,
                min(table_y - details["height"] / 2,
                    round(event.y / GRID_SPACING) * GRID_SPACING))
        candidate = Piece(self.selected_kind, x, y)
        if self.piece_overlaps(candidate):
            self.result_labels["Status"].configure(text="Pieces cannot overlap")
            return
        candidate.original_position = (x, y, candidate.angle)
        if candidate.kind in ("brace", "brace-opposite"):
            candidate.angle = -38 if candidate.kind == "brace" else 38
        self.pieces.append(candidate)
        self.rebuild_joints()
        self.selected_kind = None
        for button in self.piece_buttons.values():
            button.configure(relief="solid", borderwidth=1, bg="#fffdf7")
        self.draw_scene()
        self.update_inventory()

    def find_piece_at(self, x, y):
        for piece in reversed(self.pieces):
            details = PIECE_TYPES[piece.kind]
            if abs(x - piece.x) <= details["width"] / 2 + 5 and \
               abs(y - piece.y) <= details["height"] / 2 + 5:
                return piece
        return None

    def piece_bounds(self, piece):
        details = PIECE_TYPES[piece.kind]
        return (piece.x - details["width"] / 2,
                piece.y - details["height"] / 2,
                piece.x + details["width"] / 2,
                piece.y + details["height"] / 2)

    def piece_overlaps(self, candidate):
        first = self.piece_bounds(candidate)
        for piece in self.pieces:
            if piece is candidate:
                continue
            second = self.piece_bounds(piece)
            if (first[0] < second[2] and first[2] > second[0] and
                    first[1] < second[3] and first[3] > second[1]):
                return True
        return False

    def on_canvas_drag(self, event):
        if self.running or not self.dragging:
            return
        piece = self.dragging
        if math.hypot(
            event.x - self.drag_start_position[0],
            event.y - self.drag_start_position[1],
        ) >= 3:
            self.drag_moved = True
        table_x, table_y, table_width = self.table_geometry()
        details = PIECE_TYPES[piece.kind]
        left = table_x - table_width / 2
        right = table_x + table_width / 2
        x = max(left + details["width"] / 2,
                min(right - details["width"] / 2, event.x - self.drag_offset[0]))
        y = max(36 + details["height"] / 2,
                min(table_y - details["height"] / 2, event.y - self.drag_offset[1]))
        old_x, old_y = piece.x, piece.y
        piece.x, piece.y = x, y
        if self.piece_overlaps(piece):
            piece.x, piece.y = old_x, old_y
        self.draw_scene()

    def on_canvas_release(self, event):
        if self.dragging:
            if math.hypot(
                event.x - self.drag_start_position[0],
                event.y - self.drag_start_position[1],
            ) >= 3:
                self.drag_moved = True
            if not self.drag_moved and self.dragging in self.pieces:
                self.pieces.remove(self.dragging)
            self.dragging = None
            self.drag_offset = (0.0, 0.0)
            self.drag_start_position = (0.0, 0.0)
            self.drag_moved = False
            self.rebuild_joints()
            self.draw_scene()
            self.update_inventory()

    def rebuild_joints(self):
        self.joints = []
        for i, first in enumerate(self.pieces):
            for second in self.pieces[i + 1:]:
                dx = abs(first.x - second.x)
                dy = abs(first.y - second.y)
                if dx < 130 and dy < 130:
                    first_bounds = self.piece_bounds(first)
                    second_bounds = self.piece_bounds(second)
                    gap_x = max(first_bounds[0] - second_bounds[2],
                                second_bounds[0] - first_bounds[2], 0)
                    gap_y = max(first_bounds[1] - second_bounds[3],
                                second_bounds[1] - first_bounds[3], 0)
                    if gap_x <= 16 and gap_y <= 16:
                        strength = min(PIECE_TYPES[first.kind]["strength"],
                                       PIECE_TYPES[second.kind]["strength"])
                        self.joints.append(Joint(first, second, strength))

    def update_inventory(self):
        counts = {kind: 0 for kind in PIECE_TYPES}
        total = 0
        cost = 0
        for piece in self.pieces:
            counts[piece.kind] += 1
            total += 1
            cost += PIECE_TYPES[piece.kind]["price"]
        counts["brace"] += counts["brace-opposite"]
        counts["brace-opposite"] = 0

        self.result_labels["Total cost"].configure(text=f"${cost}")
        self.result_labels["Broken joints"].configure(text=str(self.broken_joint_count))
        if total == 0:
            self.result_labels["Status"].configure(text="Ready to build")
        else:
            self.result_labels["Status"].configure(text=f"{total} piece{'s' if total != 1 else ''} placed")

    def update_status_for_build(self):
        total = len(self.pieces)
        if total == 0:
            self.result_labels["Status"].configure(text="Ready to build")
        else:
            self.result_labels["Status"].configure(text=f"{total} piece{'s' if total != 1 else ''} placed")

    def update_motion_labels(self, _event=None):
        return

    def motion_changed(self, _event=None):
        earthquake = self.motion_var.get().startswith("Wasatch")
        self.amplitude_scale.configure(state="disabled" if earthquake else "normal")
        self.frequency_scale.configure(state="disabled" if earthquake else "normal")

    def update_drop_expected(self, _event=None):
        try:
            height = max(0.25, min(5.0, float(self.drop_height_var.get())))
        except (tk.TclError, ValueError):
            return
        expected = math.sqrt(2 * height / G)
        self.drop_expected_label.configure(text=f"Expected fall time: {expected:.3f} s")

    def run_drop_test(self):
        try:
            height = max(0.25, min(5.0, float(self.drop_height_var.get())))
        except (tk.TclError, ValueError):
            height = 2.0
        self.drop_height = height
        self.last_drop_height = height
        ground = self.ground_y()
        impact_y = ground - 18
        release_y = impact_y - height * PIXELS_PER_METER
        started_at = float(self.root.tk.call("clock", "milliseconds")) / 1000
        self.drop_block = DropBlock(self.get_canvas_size()[0] / 2,
                                    release_y, release_y, impact_y, started_at)
        self.drop_measured_time = None
        self.drop_measured_label.configure(text="Measured: —")
        self.drop_status_label.configure(text="Block released.")
        self.draw_scene()

    def toggle_test(self):
        if self.running:
            self.running = False
            self.paused_elapsed = self.elapsed
            for piece in self.pieces:
                piece.dynamic = False
            self.start_button.configure(text="Resume test")
            self.status_label.configure(text="Stopped · Ready to build")
            self.result_labels["Status"].configure(text="Simulation stopped")
            return

        if not self.pieces:
            self.result_labels["Status"].configure(text="Place at least one piece")
            return

        if self.paused_elapsed:
            self.start_time = float(self.root.tk.call("clock", "milliseconds")) / 1000 - self.paused_elapsed
            self.running = True
            self.paused_elapsed = 0.0
            self.start_button.configure(text="Pause test")
            self.status_label.configure(text="Test running")
            self.result_labels["Status"].configure(text="Table is shaking")
            return

        for piece in self.pieces:
            piece.original_position = (piece.x, piece.y, piece.angle)
            piece.vx = 0.0
            piece.vy = 0.0
            piece.dynamic = True
        self.broken_joint_count = 0
        self.floor_touching = False
        self.motion_measurement = None
        self.elapsed = 0.0
        self.acceleration_history = []
        self.earthquake_velocity = 0.0
        self.earthquake_displacement = 0.0
        self.rebuild_joints()

        if self.motion_var.get().startswith("Sinusoidal"):
            amplitude = self.amplitude_var.get()
            frequency = self.frequency_var.get()
            self.test_peak_acceleration = amplitude * (2 * math.pi * frequency) ** 2
            self.motion_tracking = True
            self.table_motion_start = float(self.root.tk.call("clock", "milliseconds")) / 1000
            self.table_previous_sign = 0
            self.table_half_cycles = 0
            self.table_min = 0.0
            self.table_max = 0.0
        else:
            self.test_peak_acceleration = max(abs(g) for g in EARTHQUAKE_RECORD) * G
            self.motion_tracking = False

        self.running = True
        self.start_time = float(self.root.tk.call("clock", "milliseconds")) / 1000
        self.start_button.configure(text="Pause test")
        self.status_label.configure(text="Test running")
        self.result_labels["Status"].configure(text="Table is shaking")
        self.result_labels["Floor touching ground"].configure(text="No")

    def reset(self):
        if self.running:
            self.running = False
        for piece in self.pieces:
            piece.x, piece.y, piece.angle = piece.original_position
            piece.vx = 0.0
            piece.vy = 0.0
            piece.dynamic = False
            piece.broken = False
        self.broken_joint_count = 0
        self.elapsed = 0.0
        self.paused_elapsed = 0.0
        self.floor_touching = False
        self.motion_tracking = False
        self.rebuild_joints()
        self.start_button.configure(text="Start test")
        self.status_label.configure(text="Stopped · Ready to build")
        self.result_labels["Status"].configure(text="Pieces reset")
        self.result_labels["Elapsed time"].configure(text="0.0 s")
        self.result_labels["Floor touching ground"].configure(text="No")
        self.update_inventory()
        self.draw_scene()

    def clear(self):
        self.running = False
        self.pieces = []
        self.joints = []
        self.selected_kind = None
        self.paused_elapsed = 0.0
        self.elapsed = 0.0
        self.strongest_survived = None
        self.test_peak_acceleration = None
        self.broken_joint_count = 0
        self.floor_touching = False
        self.acceleration_history = []
        self.drop_block = None
        self.last_drop_height = None
        self.drop_measured_time = None
        self.motion_measurement = None
        self.motion_tracking = False
        self.current_project_path = None
        self.root.title("Earthquake Shake-Down")
        self.start_button.configure(text="Start test")
        self.status_label.configure(text="Stopped · Ready to build")
        self.result_labels["Status"].configure(text="Ready to build")
        self.result_labels["Elapsed time"].configure(text="0.0 s")
        self.result_labels["Strongest survived"].configure(text="— m/s²")
        self.result_labels["Broken joints"].configure(text="0")
        self.result_labels["Floor touching ground"].configure(text="No")
        self.drop_measured_label.configure(text="Measured: —")
        self.drop_status_label.configure(text="Set a height, then drop a block.")
        self.motion_measure_label.configure(text="Amplitude: —  Frequency: —\n10 cycles: —")
        for button in self.piece_buttons.values():
            button.configure(relief="solid", borderwidth=1, bg="#fffdf7")
        self.update_inventory()
        self.draw_scene()

    def floor_has_touched_ground(self):
        ground = self.ground_y()
        for piece in self.pieces:
            if piece.kind not in ("mass", "beam"):
                continue
            _, top, _, bottom = self.piece_bounds(piece)
            if bottom >= ground - 8 or top + (bottom - top) >= ground - 8:
                return True
        return False

    def finish_test(self, survived):
        self.running = False
        self.paused_elapsed = 0.0
        for piece in self.pieces:
            piece.dynamic = False
        self.start_button.configure(text="Test again")
        if survived:
            if (self.test_peak_acceleration is not None and
                    (self.strongest_survived is None or
                     self.test_peak_acceleration > self.strongest_survived)):
                self.strongest_survived = self.test_peak_acceleration
                self.result_labels["Strongest survived"].configure(
                    text=f"{self.strongest_survived:.2f} m/s²")
            self.result_labels["Status"].configure(text="Survived 10 seconds")
            self.status_label.configure(text="Survived")
        else:
            self.floor_touching = True
            self.result_labels["Floor touching ground"].configure(text="Yes")
            self.result_labels["Status"].configure(text="Collapsed · floor touched ground")
            self.status_label.configure(text="Collapsed")

    def animate(self):
        now = float(self.root.tk.call("clock", "milliseconds")) / 1000
        if self.last_frame == 0:
            self.last_frame = now
        dt = min(0.025, max(0.001, now - self.last_frame))
        self.last_frame = now

        if self.drop_block:
            block = self.drop_block
            elapsed = max(0.0, now - block.started_at)
            acceleration = G * PIXELS_PER_METER
            block.y = min(
                block.start_y + 0.5 * acceleration * elapsed ** 2,
                block.impact_y,
            )
            if block.y >= block.impact_y:
                measured = elapsed
                self.drop_measured_time = measured
                expected = math.sqrt(2 * self.drop_height / G)
                difference = measured - expected
                tolerance = 0.12
                self.drop_measured_label.configure(text=f"Measured: {measured:.3f} s")
                if abs(difference) <= tolerance:
                    text = "Within the 0.12 s check tolerance."
                else:
                    text = f"Outside tolerance ({difference:+.3f} s)."
                self.drop_status_label.configure(text=text)
                self.drop_block = None

        if self.running:
            self.elapsed = now - self.start_time
            amplitude = self.amplitude_var.get()
            frequency = self.frequency_var.get()
            displacement = 0.0
            horizontal_acceleration = 0.0

            if self.motion_var.get().startswith("Sinusoidal"):
                displacement = amplitude * PIXELS_PER_METER * math.sin(
                    2 * math.pi * frequency * self.elapsed)
                horizontal_acceleration = -amplitude * (2 * math.pi * frequency) ** 2 * math.sin(
                    2 * math.pi * frequency * self.elapsed)
                self.table_min = min(self.table_min, displacement)
                self.table_max = max(self.table_max, displacement)
                sign = 0 if displacement == 0 else (1 if displacement > 0 else -1)
                if self.motion_tracking:
                    if (self.table_previous_sign != 0 and sign != 0 and
                            sign != self.table_previous_sign):
                        self.table_half_cycles += 1
                    if sign != 0:
                        self.table_previous_sign = sign
                    if (self.table_half_cycles >= 20 or
                            self.elapsed >= 10 / frequency):
                        measured_time = now - self.table_motion_start
                        measured_amplitude = (self.table_max - self.table_min) / 2 / PIXELS_PER_METER
                        measured_frequency = 10 / measured_time
                        self.motion_measurement = {
                            "amplitude": measured_amplitude,
                            "frequency": measured_frequency,
                            "duration": measured_time,
                        }
                        self.motion_measure_label.configure(
                            text=f"Amplitude: {measured_amplitude:.3f} m  "
                                 f"Frequency: {measured_frequency:.3f} Hz\n"
                                 f"10 cycles: {measured_time:.3f} s")
                        self.motion_tracking = False
            else:
                record_position = min(self.elapsed / 10, 1) * (len(EARTHQUAKE_RECORD) - 1)
                lower = math.floor(record_position)
                upper = min(lower + 1, len(EARTHQUAKE_RECORD) - 1)
                fraction = record_position - lower
                acceleration_g = (EARTHQUAKE_RECORD[lower] +
                                  (EARTHQUAKE_RECORD[upper] - EARTHQUAKE_RECORD[lower]) * fraction)
                horizontal_acceleration = acceleration_g * G
                self.earthquake_velocity += horizontal_acceleration * PIXELS_PER_METER * dt
                self.earthquake_displacement += self.earthquake_velocity * dt
                self.earthquake_displacement = max(-130, min(130, self.earthquake_displacement))
                displacement = self.earthquake_displacement

            table_x, table_y, table_width = self.table_geometry()
            for piece in self.pieces:
                if piece.dynamic:
                    piece.vx += horizontal_acceleration * PIXELS_PER_METER * dt * 0.12
                    piece.vy += G * PIXELS_PER_METER * dt
                    piece.vx += displacement * dt * 0.9
                    piece.x += piece.vx * dt
                    piece.y += piece.vy * dt

            self.resolve_physics(dt)
            self.acceleration_history.append((min(self.elapsed, 10), horizontal_acceleration))
            if len(self.acceleration_history) > 201:
                self.acceleration_history.pop(0)

            self.elapsed_label.configure(text=f"Elapsed {self.elapsed:.1f} s")
            self.result_labels["Elapsed time"].configure(text=f"{self.elapsed:.1f} s")
            if self.floor_has_touched_ground():
                self.elapsed = min(self.elapsed, 10)
                self.finish_test(False)
            elif self.elapsed >= 10:
                self.finish_test(True)

        self.draw_scene()
        self.root.after(16, self.animate)

    def resolve_physics(self, dt):
        table_x, table_y, table_width = self.table_geometry()
        ground = self.ground_y()
        left = table_x - table_width / 2
        right = table_x + table_width / 2

        for piece in self.pieces:
            if not piece.dynamic:
                continue
            bounds = self.piece_bounds(piece)
            if bounds[2] > right:
                piece.x -= bounds[2] - right
                piece.vx *= -0.18
            if bounds[0] < left:
                piece.x += left - bounds[0]
                piece.vx *= -0.18
            if bounds[3] >= table_y:
                piece.y -= bounds[3] - table_y
                piece.vy *= -0.08
                piece.vx *= 0.92
            if bounds[3] >= ground - 8:
                piece.y -= bounds[3] - (ground - 8)
                piece.vy *= -0.08
                piece.vx *= 0.88
            piece.vx *= 0.995
            piece.vy *= 0.995
            speed = math.hypot(piece.vx, piece.vy)
            max_speed = MAX_PIECE_SPEED_METERS_PER_SECOND * PIXELS_PER_METER
            if speed > max_speed:
                piece.vx *= max_speed / speed
                piece.vy *= max_speed / speed

        for i, first in enumerate(self.pieces):
            for second in self.pieces[i + 1:]:
                if not first.dynamic and not second.dynamic:
                    continue
                a = self.piece_bounds(first)
                b = self.piece_bounds(second)
                overlap_x = min(a[2], b[2]) - max(a[0], b[0])
                overlap_y = min(a[3], b[3]) - max(a[1], b[1])
                if overlap_x > 0 and overlap_y > 0:
                    if overlap_x < overlap_y:
                        shift = overlap_x / 2
                        if first.x < second.x:
                            first.x -= shift
                            second.x += shift
                        else:
                            first.x += shift
                            second.x -= shift
                        first.vx *= -0.15
                        second.vx *= -0.15
                    else:
                        shift = overlap_y / 2
                        if first.y < second.y:
                            first.y -= shift
                            second.y += shift
                        else:
                            first.y += shift
                            second.y -= shift
                        first.vy *= -0.15
                        second.vy *= -0.15

        for joint in self.joints:
            if joint.broken:
                continue
            distance = math.hypot(joint.first.x - joint.second.x,
                                  joint.first.y - joint.second.y)
            relative_speed = math.hypot(joint.first.vx - joint.second.vx,
                                        joint.first.vy - joint.second.vy)
            force = distance * 0.8 + relative_speed * 4
            if math.isfinite(joint.strength) and force > joint.strength:
                joint.broken = True
                joint.first.broken = True
                joint.second.broken = True
                self.broken_joint_count += 1
                self.result_labels["Broken joints"].configure(
                    text=str(self.broken_joint_count))

    def draw_drop_block(self):
        if not self.drop_block:
            return
        block = self.drop_block
        self.canvas.create_rectangle(block.x - 10, block.y - 10,
                                     block.x + 10, block.y + 10,
                                     fill="#ed7a35", outline="#16324a", width=2)

    def draw_plot(self):
        self.plot.delete("all")
        width = max(300, self.plot.winfo_width())
        height = max(110, self.plot.winfo_height())
        left, right = 45, width - 12
        top, bottom = 12, height - 18
        center = (top + bottom) / 2
        for value in (-8, 0, 8):
            y = center - (value / 8) * (bottom - top) / 2
            self.plot.create_line(left, y, right, y, fill="#d8ded8")
            self.plot.create_text(3, y, text=f"{value:+d}", anchor="w",
                                  fill="#647789", font=("TkDefaultFont", 8))
        self.plot.create_text(left, height - 8, text="0 s", anchor="w",
                              fill="#647789", font=("TkDefaultFont", 8))
        self.plot.create_text((left + right) / 2, height - 8, text="5 s",
                              anchor="center", fill="#647789", font=("TkDefaultFont", 8))
        self.plot.create_text(right, height - 8, text="10 s", anchor="e",
                              fill="#647789", font=("TkDefaultFont", 8))
        if len(self.acceleration_history) < 2:
            self.plot.create_line(left, center, right, center,
                                  fill="#3e9aaa", width=2)
            return
        points = []
        for time, acceleration in self.acceleration_history:
            x = left + (time / 10) * (right - left)
            y = center - (acceleration / 8) * (bottom - top) / 2
            y = max(top, min(bottom, y))
            points.extend((x, y))
        self.plot.create_line(points, fill="#3e9aaa", width=2, smooth=True)

    def on_resize(self, _event=None):
        if hasattr(self, "_resize_after"):
            self.root.after_cancel(self._resize_after)
        self._resize_after = self.root.after(100, self.draw_scene)


def main():
    root = tk.Tk()
    app = ShakeDownApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
