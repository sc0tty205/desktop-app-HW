# Earthquake Shake-Down

A native Python/Tkinter desktop app for building and testing a 2D tower on a shake table.

## Requirements

- Python 3.9 or newer.
- Tkinter with Tcl/Tk support.
- No third-party Python packages are required.

If Tkinter is missing:

- **macOS:** Install Python 3.9+ from the official Python installer and ensure its Tcl/Tk support is available.
- **Windows:** Install Python 3.9+ and include the **tcl/tk and IDLE** feature.
- **Debian/Ubuntu Linux:** Install Python and Tkinter with `sudo apt install python3 python3-tk`.

To check that Tkinter is installed, run `python3 -m tkinter` (use `py -m tkinter` on Windows). A small Tk window should open.

## Run

Open a terminal in the project folder, then run:

```sh
python3 app.py
```

On Windows, run:

```powershell
py app.py
```

Use the **File** menu to open or save project JSON files and export results as CSV or Excel workbooks.