"""Every statement the adapter runs, except the DDL owned by `schema.py`."""

UPSERT_CURRICULUM = """
INSERT INTO curricula (
    curriculum_id, title, version, source, license, root, manifest_hash, installed_at,
    display_json, server_json, capabilities_json, agents_json, reflection_json,
    contracts_json, aliases_json
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (curriculum_id) DO UPDATE SET
    title = excluded.title, version = excluded.version, source = excluded.source,
    license = excluded.license, root = excluded.root,
    manifest_hash = excluded.manifest_hash, display_json = excluded.display_json,
    server_json = excluded.server_json,
    capabilities_json = excluded.capabilities_json,
    agents_json = excluded.agents_json,
    reflection_json = excluded.reflection_json,
    contracts_json = excluded.contracts_json, aliases_json = excluded.aliases_json
"""

MARK_TOPICS_ABSENT = "UPDATE topics SET present = 0 WHERE curriculum_id = ?"
MARK_ITEMS_ABSENT = "UPDATE items SET present = 0 WHERE curriculum_id = ?"
MARK_EVALUATORS_ABSENT = "UPDATE evaluators SET present = 0 WHERE curriculum_id = ?"

UPSERT_TOPIC = """
INSERT INTO topics (curriculum_id, topic_id, title, summary, prereqs_json, position, present)
VALUES (?, ?, ?, ?, ?, ?, 1)
ON CONFLICT (curriculum_id, topic_id) DO UPDATE SET
    title = excluded.title, summary = excluded.summary,
    prereqs_json = excluded.prereqs_json, position = excluded.position, present = 1
"""

UPSERT_ITEM = """
INSERT INTO items (
    curriculum_id, item_id, topic_id, title, difficulty, external_id, position,
    retired, present, statement, workspace, check_json, evaluators_json, claims_json
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
ON CONFLICT (curriculum_id, item_id) DO UPDATE SET
    topic_id = excluded.topic_id, title = excluded.title,
    difficulty = excluded.difficulty, external_id = excluded.external_id,
    position = excluded.position, retired = excluded.retired, present = 1,
    statement = excluded.statement, workspace = excluded.workspace,
    check_json = excluded.check_json, evaluators_json = excluded.evaluators_json,
    claims_json = excluded.claims_json
"""

UPSERT_EVALUATOR = """
INSERT INTO evaluators (
    curriculum_id, evaluator_id, tool, assurance, required, timeout_seconds, position,
    present
) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
ON CONFLICT (curriculum_id, evaluator_id) DO UPDATE SET
    tool = excluded.tool, assurance = excluded.assurance, required = excluded.required,
    timeout_seconds = excluded.timeout_seconds, position = excluded.position, present = 1
"""

SELECT_CURRICULUM = "SELECT * FROM curricula WHERE curriculum_id = ?"
SELECT_TOPICS = """
SELECT * FROM topics WHERE curriculum_id = ? AND present = 1
ORDER BY position, topic_id
"""
SELECT_ITEMS = """
SELECT i.* FROM items AS i
JOIN topics AS t
    ON t.curriculum_id = i.curriculum_id AND t.topic_id = i.topic_id
WHERE i.curriculum_id = ? AND i.present = 1
ORDER BY t.position, i.position, i.item_id
"""
SELECT_EVALUATORS = """
SELECT * FROM evaluators WHERE curriculum_id = ? AND present = 1
ORDER BY position, evaluator_id
"""

SELECT_CURRICULA = """
SELECT cu.curriculum_id, cu.title, cu.version, cu.source, cu.license, cu.root,
       cu.enrolled_at,
       (SELECT COUNT(*) FROM items AS i
        WHERE i.curriculum_id = cu.curriculum_id AND i.present = 1 AND i.retired = 0
       ) AS item_count,
       (SELECT COUNT(*) FROM cards AS c
        JOIN items AS i ON i.curriculum_id = c.curriculum_id AND i.item_id = c.item_id
        WHERE c.curriculum_id = cu.curriculum_id AND i.present = 1
       ) AS done_count
FROM curricula AS cu
ORDER BY cu.curriculum_id
"""

SET_ENROLLED = "UPDATE curricula SET enrolled_at = ? WHERE curriculum_id = ?"

SELECT_CARDS = "SELECT * FROM cards WHERE curriculum_id = ? ORDER BY due_at, item_id"

UPSERT_CARD = """
INSERT INTO cards (
    curriculum_id, item_id, stability, difficulty, reps, lapses, due_at, last_review_at,
    created_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (curriculum_id, item_id) DO UPDATE SET
    stability = excluded.stability, difficulty = excluded.difficulty,
    reps = excluded.reps, lapses = excluded.lapses, due_at = excluded.due_at,
    last_review_at = excluded.last_review_at
"""

SELECT_HISTORY = """
SELECT s.session_id, a.attempt_id, a.curriculum_id, a.item_id, i.title AS item_title,
       a.kind, a.submitted_at, a.grade, a.outcome
FROM attempts AS a
JOIN sessions AS s ON s.session_id = a.session_id
JOIN items AS i ON i.curriculum_id = a.curriculum_id AND i.item_id = a.item_id
ORDER BY a.submitted_at DESC, a.attempt_id DESC
LIMIT ?
"""
