"""Time the check stage alone on a saved run (MF-10 re-measure). Use with a cold GREATTEST_CACHE."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from testing import campaign
from understand.model_store import ModelStore

folder = Path(sys.argv[1] if len(sys.argv) > 1 else r"outputs\mf10_run2\target_agent")
ctx = {
    "folder": folder,
    "store": ModelStore.load(folder / "model_v0.json"),
    "rubric": json.loads((folder / "rubric.json").read_text(encoding="utf-8")),
    "test_specs": json.loads((folder / "test_specs.json").read_text(encoding="utf-8")),
    "traces": [json.loads(p.read_text(encoding="utf-8")) for p in sorted((folder / "traces").glob("*.json"))],
    "use_llm": True,
}
t = time.time()
print(campaign.run(ctx))
print(f"check stage: {time.time() - t:.1f}s for {len(ctx['traces'])} traces")
