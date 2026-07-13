import json
import os
import re
import sys
from collections import Counter
from pathlib import Path


def main() -> int:
    payload = json.load(sys.stdin)
    artifact_dir = Path(os.environ["PITSTOP_ARTIFACT_DIR"])
    artifact_dir.mkdir(parents=True, exist_ok=True)

    text = payload["text"]
    top_n = payload.get("top_words", 10)

    words = re.findall(r"[\w'-]+", text.lower())
    stats = {
        "chars": len(text),
        "words": len(words),
        "lines": text.count("\n") + 1,
        "unique_words": len(set(words)),
        "top_words": [
            {"word": word, "count": count}
            for word, count in Counter(words).most_common(top_n)
        ],
    }

    (artifact_dir / "stats.json").write_text(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
