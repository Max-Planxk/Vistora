"""Offline execution of Vistora's plain-Python notebooks.

Only run trusted notebooks from this repository. This runner is intentionally
limited to ordinary Python cells (not IPython magic or shell commands). It
preserves notebook files byte-for-byte and prints cell outputs to the log.
"""
import json
from pathlib import Path
import sys


def run(path):
    path = Path(path).resolve()
    notebook = json.loads(path.read_text(encoding="utf-8"))
    # All four Vistora notebooks use regular Python plus display().
    namespace = {"__name__": "__main__", "display": print}
    code_count = 0
    for index, cell in enumerate(notebook["cells"], 1):
        if cell["cell_type"] != "code":
            continue
        code_count += 1
        source = "".join(cell["source"])
        print(f"Cell {index}: {source.splitlines()[0][:90] if source.splitlines() else '(empty)'}", flush=True)
        exec(compile(source, f"{path.name}:cell-{index}", "exec"), namespace)
    print(f"PASSED {path.name}: {code_count} code cells", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/run_notebook.py notebooks/02_data_preprocessing.ipynb")
    run(sys.argv[1])
