"""Core release identity used on platform media and in guest checks."""
import json
from pathlib import Path

VERSION = json.loads((Path(__file__).resolve().parents[1] / 'metadata/release-package.json').read_text())['version']
HEADING = 'BetterCP/M ' + VERSION
KAYPRO_BANNER = HEADING + ' - Kaypro'
