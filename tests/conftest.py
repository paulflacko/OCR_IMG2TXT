import os
import sys
import tempfile
from pathlib import Path

# Tests nie mit den echten Benutzer-Einstellungen laufen lassen
os.environ["OCR_SETTINGS_DIR"] = tempfile.mkdtemp(prefix="ocr-test-settings-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import i18n  # noqa: E402

i18n.set_language("de")
