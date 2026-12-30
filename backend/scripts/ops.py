"""Operational CLI helper for backup, verify, restore, reindex, and seed."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal
from app.models.knowledge_base import KnowledgeBase
from app.services.backup import create_backup, restore_backup, verify_backup
from app.services.indexing import reindex_knowledge_base
from app.services.seed import seed_database


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python scripts/ops.py <seed|backup|verify|restore|reindex> [arg]")
        sys.exit(1)

    cmd = sys.argv[1]
    db = SessionLocal()
    try:
        if cmd == "seed":
            print(json.dumps(seed_database(db), indent=2))
        elif cmd == "backup":
            label = sys.argv[2] if len(sys.argv) > 2 else "cli"
            print(json.dumps(create_backup(db, label=label), indent=2))
        elif cmd == "verify":
            print(json.dumps(verify_backup(sys.argv[2]), indent=2))
        elif cmd == "restore":
            print(json.dumps(restore_backup(sys.argv[2]), indent=2))
        elif cmd == "reindex":
            kb = db.get(KnowledgeBase, sys.argv[2])
            if not kb:
                print(f"KnowledgeBase '{sys.argv[2]}' not found", file=sys.stderr)
                sys.exit(1)
            print(json.dumps(reindex_knowledge_base(db, kb), indent=2))
        else:
            print(f"Unknown command: {cmd}", file=sys.stderr)
            sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
