#!/usr/bin/env python3
"""Launch the editable renderer stored beside this file as gzip-compressed Python source."""
from pathlib import Path
import gzip

entry = Path(__file__).resolve()
source_path = entry.with_suffix(entry.suffix + ".gz")
source = gzip.decompress(source_path.read_bytes()).decode("utf-8")
namespace = {"__name__": "__main__", "__file__": str(entry)}
exec(compile(source, str(entry), "exec"), namespace)
