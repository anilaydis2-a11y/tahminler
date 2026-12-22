"""Record digests after daily data download, before the new production run."""
from datetime import datetime, timezone
from pathlib import Path
from rc1 import sha
from result_coverage import atomic


def snapshot():
    files = sorted(Path("data").glob("*.csv")) + [
        Path(p) for p in ("team_aliases.json","config.rc1.json","pitch_leagues.json",
                          "package3_archive/protocol.json","package4_archive/protocol.json")]
    atomic(Path("docs/rc3-inputs.json"),dict(utc=datetime.now(timezone.utc).isoformat(),
           sha256={str(p):sha(p) for p in files},scope="Input hashes only. Not training snapshots."))


if __name__=="__main__":
    snapshot()
