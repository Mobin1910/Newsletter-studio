# Legacy Oct-Dec 2026 build (historical baseline)

These scripts produced the Oct-Dec 2026 issue before the desktop application
existed. They are kept unchanged as the visual regression baseline and are
**not** part of the application.

They need the private source files in `legacy_q4/sources/` (never committed):
see the private handoff notes for the exact list and the approved corrections.

```sh
cd legacy_q4
python3 extract_content.py && python3 make_fonts.py && python3 build.py && python3 validate.py
```

The application's renderer (`app/render/`) reuses these scripts' measurements
and techniques; `tools/q4_regression.py` renders the same Q4 sources with the
application for comparison against the legacy output.
