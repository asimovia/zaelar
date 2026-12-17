"""Writing and audio templates shipped with the native widget."""
import json
from pathlib import Path

PRESETS = json.loads(Path(__file__).with_name("manifest.json").read_text(encoding="utf-8"))["presets"]
