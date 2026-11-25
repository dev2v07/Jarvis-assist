"""One-off, documented restore of the early «JARVIS CHAT» history.

Source (read only, never modified):
    backend/backups/phase4_baseline_20261115_204813/jarvis_state.sqlite3
    backend/backups/2026-11-15_00-32-21/uploads/chat-media/  (media files)
Target:
    backend/data/jarvis_state.sqlite3   (chat_id 'default' only)
    backend/uploads/chat-media/          (new files only, never overwritten)

Rules enforced by this script:
* refuses to run while a ``-wal`` with content exists next to the target or
  the target was modified after the verification backup;
* inserts rows only for ids that do not exist yet (no UPDATE, no DELETE);
* aborts the whole transaction on any conflict;
* copies a media file only if the destination does not exist;
* verifies counts and ``PRAGMA integrity_check`` afterwards.

Usage:  python restore_jarvis_chat_history.py --dry-run | --apply --backup <verified copy>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE_DB = ROOT / "backend" / "backups" / "phase4_baseline_20261115_204813" / "jarvis_state.sqlite3"
SOURCE_MEDIA = ROOT / "backend" / "backups" / "2026-11-15_00-32-21" / "uploads" / "chat-media"
TARGET_DB = ROOT / "backend" / "data" / "jarvis_state.sqlite3"
TARGET_MEDIA = ROOT / "backend" / "uploads" / "chat-media"
CHAT_ID = "default"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan() -> dict:
    src = sqlite3.connect(f"file:{SOURCE_DB.as_posix()}?mode=ro&immutable=1", uri=True)
    dst = sqlite3.connect(f"file:{TARGET_DB.as_posix()}?mode=ro", uri=True)
    try:
        messages = src.execute(
            "SELECT id, chat_id, role, content, attachments_json, reply_to, created_at "
            "FROM chat_messages WHERE chat_id=? ORDER BY created_at, rowid", (CHAT_ID,)
        ).fetchall()
        ids = [m[0] for m in messages]
        marks = ",".join("?" * len(ids))
        reactions = src.execute(
            f"SELECT message_id, reaction, actor, created_at FROM chat_reactions WHERE message_id IN ({marks})", ids
        ).fetchall()
        attachments = src.execute(
            "SELECT attachment_id, message_id, original_name, stored_path, media_type, size, created_at "
            f"FROM chat_attachments WHERE message_id IN ({marks})", ids
        ).fetchall()
        existing_ids = {r[0] for r in dst.execute(f"SELECT id FROM chat_messages WHERE id IN ({marks})", ids)}
        att_ids = [a[0] for a in attachments]
        att_marks = ",".join("?" * len(att_ids)) or "''"
        existing_att = {r[0] for r in dst.execute(
            f"SELECT attachment_id FROM chat_attachments WHERE attachment_id IN ({att_marks})", att_ids)}
        # Reactions survive message deletion (FK not enforced), so some may
        # already be in the target.  Identical rows are reported separately;
        # any same-key row with different data is a conflict.
        target_reactions = {
            (r[0], r[1], r[2]): tuple(r)
            for r in dst.execute(
                f"SELECT message_id, reaction, actor, created_at FROM chat_reactions WHERE message_id IN ({marks})", ids
            )
        }
        identical_reactions = [r for r in reactions if target_reactions.get(tuple(r[:3])) == tuple(r)]
        conflicting_reactions = [
            r for r in reactions
            if tuple(r[:3]) in target_reactions and target_reactions[tuple(r[:3])] != tuple(r)
        ]
        newest_restored = max(m[6] for m in messages)
        oldest_current = dst.execute(
            "SELECT min(created_at) FROM chat_messages WHERE chat_id=?", (CHAT_ID,)
        ).fetchone()[0]
        session = dst.execute("SELECT id, title FROM chat_sessions WHERE id=?", (CHAT_ID,)).fetchone()
    finally:
        src.close()
        dst.close()
    media = []
    for a in attachments:
        name = Path(a[3]).name
        source = SOURCE_MEDIA / name
        target = TARGET_MEDIA / name
        media.append({
            "name": name,
            "source_exists": source.is_file(),
            "target_exists": target.is_file(),
            "size_ok": source.is_file() and source.stat().st_size == int(a[5] or 0),
        })
    return {
        "messages": messages,
        "reactions": reactions,
        "attachments": attachments,
        "media": media,
        "conflicting_message_ids": sorted(existing_ids),
        "conflicting_attachment_ids": sorted(existing_att),
        "reactions_already_present_identical": identical_reactions,
        "conflicting_reactions": conflicting_reactions,
        "newest_restored": newest_restored,
        "oldest_current": oldest_current,
        "session": session,
    }


def check(p: dict, skip_identical_reactions: bool = False) -> list[str]:
    problems = []
    if p["conflicting_message_ids"]:
        problems.append(f"{len(p['conflicting_message_ids'])} message ids already exist")
    if p["conflicting_reactions"]:
        problems.append(f"{len(p['conflicting_reactions'])} reactions conflict with different data")
    if p["reactions_already_present_identical"] and not skip_identical_reactions:
        problems.append(
            f"{len(p['reactions_already_present_identical'])} of {len(p['reactions'])} reactions already "
            "exist identically in the target (orphans of the deleted messages); owner decision needed"
        )
    if p["conflicting_attachment_ids"]:
        problems.append(f"{len(p['conflicting_attachment_ids'])} attachment ids already exist")
    if p["oldest_current"] and p["newest_restored"] >= p["oldest_current"]:
        problems.append("time ranges overlap")
    if not p["session"]:
        problems.append("target chat 'default' does not exist")
    missing = [m["name"] for m in p["media"] if not m["source_exists"] or not m["size_ok"]]
    if missing:
        problems.append(f"{len(missing)} media files missing/size mismatch in backup")
    if any(m["target_exists"] for m in p["media"]):
        problems.append("some media files already exist in uploads (would not overwrite)")
    wal = Path(str(TARGET_DB) + "-wal")
    if wal.exists() and wal.stat().st_size > 0:
        problems.append("target has an unmerged -wal (Jarvis running?)")
    return problems


def apply(p: dict, backup: Path) -> dict:
    check_conn = sqlite3.connect(f"file:{backup.as_posix()}?mode=ro", uri=True)
    try:
        if check_conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("verification backup failed integrity_check")
        backup_count = check_conn.execute("SELECT count(*) FROM chat_messages").fetchone()[0]
    finally:
        check_conn.close()
    conn = sqlite3.connect(str(TARGET_DB))
    try:
        before = conn.execute("SELECT count(*) FROM chat_messages").fetchone()[0]
        if before != backup_count:
            raise SystemExit("target changed after the verification backup; aborting")
        copied: list[Path] = []
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.executemany(
                "INSERT INTO chat_messages (id, chat_id, role, content, attachments_json, reply_to, created_at, source) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'chat')",
                p["messages"],
            )
            # Owner decision 2026-11-24: reactions already present as identical
            # rows are kept as they are (not re-inserted).
            present = {tuple(r) for r in p["reactions_already_present_identical"]}
            new_reactions = [r for r in p["reactions"] if tuple(r) not in present]
            conn.executemany(
                "INSERT INTO chat_reactions (message_id, reaction, actor, created_at) VALUES (?, ?, ?, ?)",
                new_reactions,
            )
            conn.executemany(
                "INSERT INTO chat_attachments (attachment_id, message_id, original_name, stored_path, media_type, size, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                p["attachments"],
            )
            TARGET_MEDIA.mkdir(parents=True, exist_ok=True)
            for m in p["media"]:
                target = TARGET_MEDIA / m["name"]
                if target.exists():
                    raise RuntimeError(f"refusing to overwrite {target.name}")
                shutil.copy2(SOURCE_MEDIA / m["name"], target)
                copied.append(target)
                if _sha(target) != _sha(SOURCE_MEDIA / m["name"]):
                    raise RuntimeError(f"copy mismatch {target.name}")
            conn.commit()
        except BaseException:
            conn.rollback()
            for target in copied:
                target.unlink(missing_ok=True)
            raise
        after = conn.execute("SELECT count(*) FROM chat_messages").fetchone()[0]
        default_count = conn.execute("SELECT count(*) FROM chat_messages WHERE chat_id=?", (CHAT_ID,)).fetchone()[0]
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    return {"before": before, "after": after, "default_after": default_count,
            "integrity": integrity, "media_copied": len(p["media"]),
            "reactions_inserted": len(new_reactions)}


EXPECTED = {"messages": 49, "reactions": 5, "attachments": 64}
TABLES = {
    "chat_messages": "id",
    "chat_reactions": "message_id",
    "chat_attachments": "message_id",
    "chat_pins": "message_id",
    "chat_sessions": "id",
    "chat_session_modes": "chat_id",
}


def fingerprint(db: Path, exclude_message_ids: set[str]) -> dict:
    """SHA-256 of every row of every chat table, excluding restored message ids."""
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        out = {}
        for table, key in TABLES.items():
            rows = conn.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
            if table in ("chat_messages",):
                rows = [r for r in rows if r[0] not in exclude_message_ids]
            elif table in ("chat_reactions", "chat_attachments", "chat_pins"):
                col = 0 if table != "chat_attachments" else 1
                rows = [r for r in rows if r[col] not in exclude_message_ids]
            digest = hashlib.sha256(repr(rows).encode("utf-8")).hexdigest()
            out[table] = {"rows": len(rows), "sha256": digest}
        return out
    finally:
        conn.close()


def reference_problems(p: dict) -> list[str]:
    problems = []
    ids = {m[0] for m in p["messages"]}
    att_ids = {a[0] for a in p["attachments"]}
    for a in p["attachments"]:
        if a[1] not in ids:
            problems.append(f"attachment {a[0]} points to a message outside the restored set")
        if Path(a[3]).parent.resolve() != TARGET_MEDIA.resolve():
            problems.append(f"attachment {a[0]} stored_path is not in uploads/chat-media")
    for r in p["reactions"]:
        if r[0] not in ids:
            problems.append(f"reaction on unknown message {r[0]}")
    for m in p["messages"]:
        try:
            listed = json.loads(m[4] or "[]")
        except ValueError:
            problems.append(f"message {m[0]} has invalid attachments_json")
            continue
        for item in listed:
            if isinstance(item, dict) and item.get("attachment_id") and item["attachment_id"] not in att_ids:
                problems.append(f"message {m[0]} references missing attachment {item['attachment_id']}")
    return problems


def already_restored(p: dict) -> bool:
    """True when every source row is already present identically (idempotent re-run)."""
    if len(p["conflicting_message_ids"]) != len(p["messages"]):
        return False
    if len(p["conflicting_attachment_ids"]) != len(p["attachments"]):
        return False
    conn = sqlite3.connect(f"file:{TARGET_DB.as_posix()}?mode=ro", uri=True)
    try:
        for m in p["messages"]:
            row = conn.execute(
                "SELECT id, chat_id, role, content, attachments_json, reply_to, created_at FROM chat_messages WHERE id=?",
                (m[0],),
            ).fetchone()
            if tuple(row or ()) != tuple(m):
                return False
    finally:
        conn.close()
    return all(
        (TARGET_MEDIA / m["name"]).is_file()
        and _sha(TARGET_MEDIA / m["name"]) == _sha(SOURCE_MEDIA / m["name"])
        for m in p["media"]
    )


def verify_after(p: dict) -> list[str]:
    problems = []
    conn = sqlite3.connect(f"file:{TARGET_DB.as_posix()}?mode=ro", uri=True)
    try:
        for m in p["messages"]:
            row = conn.execute(
                "SELECT id, chat_id, role, content, attachments_json, reply_to, created_at FROM chat_messages WHERE id=?",
                (m[0],),
            ).fetchone()
            if tuple(row or ()) != tuple(m):
                problems.append(f"message {m[0]} differs from source")
        linked = 0
        for r in p["reactions"]:
            row = conn.execute(
                "SELECT m.id, m.chat_id FROM chat_reactions r JOIN chat_messages m ON m.id = r.message_id "
                "WHERE r.message_id=? AND r.reaction=? AND r.actor=? AND r.created_at=?", r
            ).fetchone()
            if row is None or row[1] != CHAT_ID:
                problems.append(f"reaction {r[:2]} not linked to a restored JARVIS CHAT message")
            else:
                linked += 1
        p["reactions_linked"] = linked
        dupes = conn.execute(
            "SELECT message_id, reaction, actor, count(*) FROM chat_reactions GROUP BY 1,2,3 HAVING count(*)>1"
        ).fetchall()
        if dupes:
            problems.append(f"duplicate reactions: {dupes}")
        ids = [m[0] for m in p["messages"]]
        marks = ",".join("?" * len(ids))
        order = [r[0] for r in conn.execute(
            f"SELECT id FROM chat_messages WHERE id IN ({marks}) ORDER BY created_at, rowid", ids)]
        if order != ids:
            problems.append("restored message order differs from source")
        if conn.execute(
            "SELECT count(*) FROM chat_messages WHERE chat_id=? AND created_at > ? AND created_at < ?",
            (CHAT_ID, p["newest_restored"], p["oldest_current"] or "9999"),
        ).fetchone()[0]:
            problems.append("unexpected rows between restored and current history")
        dup_att = conn.execute(
            "SELECT attachment_id, count(*) FROM chat_attachments GROUP BY 1 HAVING count(*)>1").fetchall()
        if dup_att:
            problems.append(f"duplicate attachments: {dup_att}")
        orphan_att = conn.execute(
            "SELECT count(*) FROM chat_attachments a WHERE NOT EXISTS "
            "(SELECT 1 FROM chat_messages m WHERE m.id=a.message_id)").fetchone()[0]
        if orphan_att:
            problems.append(f"{orphan_att} attachments without a message")
        for a in p["attachments"]:
            row = conn.execute(
                "SELECT attachment_id, message_id, original_name, stored_path, media_type, size, created_at "
                "FROM chat_attachments WHERE attachment_id=?", (a[0],)
            ).fetchone()
            if tuple(row or ()) != tuple(a):
                problems.append(f"attachment {a[0]} differs from source")
            path = Path(a[3])
            if not path.is_file() or path.stat().st_size != int(a[5] or 0):
                problems.append(f"attachment file {path.name} missing or wrong size")
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            problems.append("integrity_check failed")
        # Pre-existing orphan reactions (messages deleted long ago, FK not
        # enforced) are left untouched by owner decision; anything else, or
        # an orphan pointing at a restored message, is a problem.
        restored = {m[0] for m in p["messages"]}
        p["preexisting_orphan_reactions"] = []
        for table, rowid, parent, _fk in conn.execute("PRAGMA foreign_key_check").fetchall():
            if table != "chat_reactions":
                problems.append(f"foreign key violation in {table} row {rowid} -> {parent}")
                continue
            message_id = conn.execute("SELECT message_id FROM chat_reactions WHERE rowid=?", (rowid,)).fetchone()[0]
            if message_id in restored:
                problems.append(f"reaction on restored message {message_id} not linked")
            else:
                p["preexisting_orphan_reactions"].append(message_id)
    finally:
        conn.close()
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--skip-identical-reactions", action="store_true",
                        help="owner-approved: keep reactions that already exist identically")
    args = parser.parse_args()
    p = plan()
    if already_restored(p):
        print(json.dumps({"status": "already_restored", "verify": verify_after(p)}, ensure_ascii=False))
        return 0
    problems = check(p, args.skip_identical_reactions) + reference_problems(p)
    for key, expected in EXPECTED.items():
        if len(p[key]) != expected:
            problems.append(f"{key}: expected {expected}, found {len(p[key])}")
    summary = {
        "messages": len(p["messages"]),
        "user_messages": sum(1 for m in p["messages"] if m[2] == "user"),
        "reactions": len(p["reactions"]),
        "attachments": len(p["attachments"]),
        "range": [p["messages"][0][6], p["newest_restored"]],
        "oldest_current_default": p["oldest_current"],
        "problems": problems,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if not args.apply:
        return 0 if not problems else 1
    if problems:
        print("ABORT: plan is not unambiguous")
        return 1
    if not args.backup or not args.backup.is_file():
        print("ABORT: --backup <verified copy of the current DB> is required")
        return 1
    restored_ids = {m[0] for m in p["messages"]}
    # The live DB must be exactly the verified backup (nothing written since).
    if fingerprint(TARGET_DB, set()) != fingerprint(args.backup, set()):
        print("ABORT: live database differs from the verification backup")
        return 1
    before_fp = fingerprint(TARGET_DB, restored_ids)
    result = apply(p, args.backup)
    after_fp = fingerprint(TARGET_DB, restored_ids)
    result["existing_data_unchanged"] = before_fp == after_fp
    result["existing_fingerprint"] = after_fp
    result["verify_problems"] = verify_after(p)
    result["reactions_linked"] = p.get("reactions_linked", 0)
    result["preexisting_orphan_reactions_untouched"] = p.get("preexisting_orphan_reactions", [])
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["existing_data_unchanged"] and not result["verify_problems"] else 2


if __name__ == "__main__":
    sys.exit(main())
