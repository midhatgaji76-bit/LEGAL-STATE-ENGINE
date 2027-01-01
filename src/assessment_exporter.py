import json
from pathlib import Path
from typing import Any


def export_assessment(
    assessment: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """
    Export an assessment result to a JSON file.
    """

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            assessment,
            file,
            indent=2,
            ensure_ascii=False,
        )

    return path