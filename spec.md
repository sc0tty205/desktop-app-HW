# App name
- Earthquake Shake-Down

## Platform
- The app is a native desktop application written in Python.
- Use the Tkinter standard library for the window, menus, controls, dialogs, canvas, and event loop.
- Use a 2D rigid-body physics library if available in the project environment, or implement an intentionally limited 2D simulation in Python. The app must not depend on JavaScript or a web browser.
- Run on desktop operating systems supported by the Python installation and Tkinter.

## Purpose
- Build a tower from columns, beams, and braces, set it on a shake table, and turn up the shaking until it falls. The Python simulation handles gravity, collisions, joints, and tower collapse.

## Inputs
- Building pieces (columns, beams, braces, and floor masses) that the user places on the shake table, with joints that break when overloaded.
- A shake table that moves back and forth with an amplitude and frequency set with Tkinter controls, or a button that starts a built-in earthquake ground motion.
- A cost for each piece and a total cost.
- A score: the strongest shaking the building survived for 10 seconds without any floor touching the ground.

## Application Structure
- Create a Tkinter `Tk` root window with a named application title.
- Use a Tkinter `Canvas` for the 2D table, tower, pieces, joints, floor, and visual status indicators.
- Use Tkinter widgets such as `Frame`, `Label`, `Button`, `Entry`, `Scale`, `Radiobutton`, and `Combobox` for controls.
- Use Tkinter's event loop and scheduled callbacks to advance and redraw the physics simulation.
- Keep physics state, UI state, and drawing separate enough that UI widgets do not perform simulation calculations directly.
- Provide clear placement, test, reset, and stop actions in the control panel.
- Provide native project-file actions to save and reopen piece layouts and shake-test settings across sessions.
- Export test summaries in CSV and Excel workbook formats.

## Calculations
- Use a 2D rigid-body physics implementation in Python to simulate gravity, collisions, and tower collapse.
- Convert the simulation's world units to canvas pixels consistently and redraw through the Tkinter canvas.
- A joint breaks when its force exceeds a breaking strength set in the app.
- Shake-table position: `x(t) = A sin(2πft)`.
- Peak acceleration for shake-table testing: `a = A(2πf)²`.
- For earthquake tests, use the largest absolute acceleration in the selected record.
- The building fails if any floor touches the ground during the 10-second test.
- Total cost is the sum of every placed building piece's cost.
- Score is the strongest shaking the building survives for 10 seconds without any floor touching the ground.
- Drop-test fall time: `t = √(2h/g)`.
- Measured shake-table frequency: `f = 10/T`.
- Measured shake-table amplitude is half the distance between its two extreme positions.

## Outputs
- An animated 2D Tkinter Canvas view of the tower and shake table while the test runs.
- The selected shake-table settings or earthquake record, plus elapsed test time in seconds.
- A status message showing whether the tower survived 10 seconds or collapsed.
- A visual indication of broken joints and whether a floor touched the ground.
- The tower's total cost, in dollars.
- The strongest shaking the tower survived, shown as peak acceleration in m/s².
- Project files preserve each piece's type, position, and orientation plus the shake and drop-test settings.
- Result exports include the selected settings, piece inventory and cost, test status, elapsed time, survival score, joint and floor-contact outcomes, and available validation measurements.

## Look and feel
- Use a clean, game-like Tkinter layout with clear labels and readable text.
- Show the shake table and tower in a large 2D simulation area.
- Place the piece-selection controls beside the simulation area on a large desktop window.
- Put shake settings, test controls, total cost, and score in a clearly labeled control panel.
- When the app first opens, show an empty shake table, the available building pieces, and a short instruction telling the user how to start building.
- Keep the physics behavior deterministic for the same starting state and test settings.
- Keep the shaking stopped until the user starts a test. Include clear buttons to start, reset, and test the tower again.
- Use a resizable desktop window and arrange or resize Tkinter frames and canvas content as practical for smaller windows.
- Use mouse-friendly controls and conventional Tkinter keyboard behavior.

## Validation
- Add a drop-test mode that drops a single block from a known height and compares the measured fall time with `t = sqrt(2h/g)`.
- Add a 10-cycle table-motion measurement that compares the measured frequency and amplitude with the entered settings.
- Display measured and calculated values so the user can compare them.
- A building piece placed 8 squares (4 m) above the floor falls in approximately 0.9 seconds; the drop result should be within the app's stated measurement tolerance.
- Mark broken joints visibly and show floor contact as a distinct failure state.
- Saving and reopening a project restores its pieces and settings; CSV and Excel exports contain readable result data.

### Validation Results
| Validation case | Expected | Result | Status |
|---|---|---|---|
| 4 m drop test | `0.903 s` from `t = sqrt(2h/g)` | `0.912 s` actual elapsed time; within the `0.12 s` tolerance | Pass |
| 10-cycle table motion | `0.300 m`, `1.000 Hz`, `10.000 s` for the default settings | Measured `0.300 m`, `1.000 Hz`, and `10.000 s` | Pass |
| Building-piece fall from 4 m | Approximately `0.9 s`, within `0.12 s` | `0.950 s` (`0.047 s` from calculated time) | Pass |
| Broken joint | Joint is visibly marked | Broken joint rendered with a red outline (`#c85850`) | Pass |
| Floor contact | Contact is reported as a distinct failure | Contact detected; status reports `Collapsed · floor touched ground` | Pass |

Results were measured by running the desktop app's Tkinter code paths with a deterministic clock; native-window visual testing was not performed.

## Out of scope
- The simulation will be 2D; it will not model a building in 3D.
- The app will not check building-code requirements, certify earthquake safety, or replace professional structural engineering analysis.
- The app will not provide advanced structural-analysis results or predict real-world structural performance beyond the 2D physics simulation.
- The app will use fixed building-piece types and assigned costs; it will not support user-defined materials or cost models.
- The app will include only built-in earthquake records and will not support importing, recording, editing, or uploading earthquake data.
- The app will not provide user accounts, multiplayer, leaderboards, cloud storage, or online/shared projects.
- The app will not connect to physical shake-table equipment or use device sensors.
- The app will not include 3D graphics, sound effects, or cinematic presentation.
- The app will not require a web server, HTML rendering, JavaScript, or an internet connection.

## Change log
- Request: Update the specification to describe a Python desktop app using Tkinter.
- Changed: Added Tkinter platform and application structure requirements and replaced web and JavaScript implementation references with Python desktop behavior.
- Works: The specification now consistently describes a native Python desktop app using Tkinter without building the app.

- Request: Build stage 1 as a single-file HTML mockup with every specified input, output, and plot using realistic placeholder values, without calculations.
- Changed: Added a self-contained `index.html` with responsive layout, static tower/table view, building-piece inputs, shake settings, test results, acceleration plot, and tower inventory.
- Works: Verified as a static mockup target; calculations and physics remain intentionally unimplemented.

- Request: Build stage 2 only: add visual piece placement, removal/reset, and live cost and inventory updates to the existing mockup.
- Changed: Updated `index.html` with piece selection, table-placement behavior, per-piece removal, reset, live total cost, piece counts, and inventory totals. No Matter.js physics or test calculations were added.
- Works: Verified through a local HTTP server and static HTML/JavaScript checks. Piece placement, removal, reset, live counts, and cost updates are implemented without physics or later-stage calculations.

- Request: Build stage 3 only: add Matter.js gravity, collisions, visual joints, and sinusoidal shake-table motion to the existing app.
- Changed: Loaded Matter.js, created physical table, ground, and piece bodies, added DOM-to-physics synchronization and nearby-piece constraints, enabled amplitude/frequency controls, and added start/stop elapsed-table motion.
- Works: Static structure checks confirmed Matter.js setup, physical boundaries, piece bodies, joint constraints, amplitude/frequency controls, and sinusoidal motion code. Browser physics interaction remains to be checked by the user.

- Request: Build stage 4 only: add sinusoidal and earthquake test modes, 10-second survival, floor-contact failure, elapsed time, and strongest-survived peak acceleration.
- Changed: Enabled motion selection, added the built-in earthquake acceleration record, calculated sinusoidal and earthquake peak acceleration, added test start/stop-again behavior, detected floor or beam contact with the ground, and updated elapsed, status, floor-contact, and best-score outputs.
- Works: Static structure and local HTTP checks passed. Joint breakage and later-stage validation/polish remain unimplemented.

- Request: Build stage 5 only: complete the validation and polish described in the spec.
- Changed: Added drop-test controls and hand-calculation comparison, 10-cycle table motion measurement outputs, broken-joint visual output, and small-screen validation layout.
- Works: Static structure and local HTTP checks passed. Browser interaction for drop, 10-cycle, and joint behavior remains to be checked by the user.

- Request: Add desktop project saving/opening and CSV or Excel result exports.
- Changed: Added JSON project files for piece layouts and settings, plus CSV and standard-library-generated `.xlsx` exports from the File menu.
- Works: Project file round-trip, CSV content, and `.xlsx` workbook structure and values pass regression tests; Tkinter window interaction was not visually tested.
