"""Genuine game-written render-cache entries ($0xcabbe057) extracted from a live console save (SARC0009).

Contains:
  - bb7ef593: Jason's Poncho (slot 0x70d4be6a hoodies; states 0x9ed83011 Hood Down, 0xa03cdd16 Hood Up, 0x44e21c90 Base)
  - 7fc9b400: Jason's Backpack / Pack (slot 0x93d8d754; state 0x44e21c90 Base)
  - b8574b4c: Jason's Bag Straps (slot 0x36f78b53 bagstraps; 5 wear states)
"""
import base64
import json
import zlib

_Z = (
    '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'
)

_RAW = json.loads(zlib.decompress(base64.b64decode(_Z)).decode('utf-8'))
ENTRIES = {k: v.encode('utf-8') for k, v in _RAW.items()}
