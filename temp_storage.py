"""Clean only owned, rebuildable working files."""
from pathlib import Path
import shutil

def cleanup_transients(data):
 data=Path(data).resolve()
 # Never remove projects, source assets, extraction folders or persistent caches.
 for name in ('native-builds',):
  target=(data/name).resolve()
  if target.is_relative_to(data) and target.is_dir():shutil.rmtree(target,ignore_errors=True)
