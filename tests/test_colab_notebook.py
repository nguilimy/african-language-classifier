import json
from pathlib import Path


def test_colab_notebook_is_portable_and_has_no_stale_outputs():
    notebook_path = Path(__file__).resolve().parents[1] / "colab_run.ipynb"
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))

    code = "\n".join(
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell["cell_type"] == "code"
    )

    assert "try:\n    from google.colab import drive" in code
    assert "IN_COLAB = False" in code
    assert "zipfile.ZipFile(output" in code
    assert "grep" not in code
    assert all(
        output.get("output_type") != "error"
        for cell in notebook["cells"]
        if cell["cell_type"] == "code"
        for output in cell.get("outputs", [])
    )
