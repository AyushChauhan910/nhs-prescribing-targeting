"""python run.py all | download | build | analyse"""

import runpy
import sys

sys.path.insert(0, "src")

from nhsrx import download, pipeline  # noqa: E402

step = sys.argv[1] if len(sys.argv) > 1 else "all"
if step in ("all", "download"):
    failures = download.run()
    if failures:
        sys.exit(f"{len(failures)} downloads failed; run again to retry them")
if step in ("all", "build"):
    pipeline.run()
if step in ("all", "analyse"):
    runpy.run_path("scripts/phase2.py", run_name="__main__")
    runpy.run_path("scripts/phase3.py", run_name="__main__")
    runpy.run_path("scripts/phase5.py", run_name="__main__")  # needs the test to have run
    runpy.run_path("scripts/phase6.py", run_name="__main__")  # so does this
    runpy.run_path("scripts/phase7.py", run_name="__main__")  # and this
    runpy.run_path("scripts/phase8.py", run_name="__main__")  # and this
    runpy.run_path("scripts/phase9.py", run_name="__main__")  # exploratory
    runpy.run_path("scripts/carry_over_check.py", run_name="__main__")  # exploratory
