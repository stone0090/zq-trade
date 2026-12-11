"""Additive migration: monitoring membership is independent of legacy paper positions."""

def migrate(conn):
    from web.database import _ensure_column
    for name, definition in {
        'monitoring_state': 'TEXT', 'scan_classification': "TEXT DEFAULT 'none'",
        'last_scan_success_at': 'TEXT', 'next_scan_at': 'TEXT',
        'scan_failures': 'INTEGER NOT NULL DEFAULT 0', 'scan_error': 'TEXT',
    }.items():
        _ensure_column(conn, 'stocks', name, definition)
    conn.execute("""UPDATE stocks SET monitoring_state=CASE
        WHEN watch_status IN ('idle','watching','focused','holding') THEN 'enabled'
        WHEN watch_status='pending' THEN 'paused' WHEN watch_status='removed' THEN 'archived'
        ELSE NULL END WHERE end_date IS NULL AND monitoring_state IS NULL""")
    _ensure_column(conn, 'analysis_tasks', 'purpose', "TEXT NOT NULL DEFAULT 'analysis'")
    _ensure_column(conn, 'analysis_tasks', 'scan_run_id', 'TEXT')
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS scan_runs (
        id TEXT PRIMARY KEY, source TEXT NOT NULL, started_at TEXT NOT NULL,
        total INTEGER NOT NULL DEFAULT 0, submitted INTEGER NOT NULL DEFAULT 0,
        skipped INTEGER NOT NULL DEFAULT 0, errors INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS scan_results (
        id TEXT PRIMARY KEY, stock_id TEXT REFERENCES stocks(id) ON DELETE SET NULL,
        task_id TEXT NOT NULL UNIQUE, symbol TEXT NOT NULL, market TEXT NOT NULL,
        classification TEXT NOT NULL, data_time TEXT NOT NULL, price REAL NOT NULL,
        engine TEXT NOT NULL, schema_version INTEGER NOT NULL, result_json TEXT NOT NULL,
        chart_path TEXT, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS opportunities (
        id TEXT PRIMARY KEY, stock_id TEXT REFERENCES stocks(id) ON DELETE SET NULL,
        symbol TEXT NOT NULL, market TEXT NOT NULL, direction TEXT NOT NULL,
        fingerprint TEXT NOT NULL, result_id TEXT NOT NULL REFERENCES scan_results(id),
        latest_result_id TEXT NOT NULL REFERENCES scan_results(id),
        active INTEGER NOT NULL DEFAULT 1, validity TEXT NOT NULL DEFAULT 'active',
        review_state TEXT NOT NULL DEFAULT 'new', created_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL, expired_at TEXT
    );
    CREATE TABLE IF NOT EXISTS notification_outbox (
        id TEXT PRIMARY KEY, opportunity_id TEXT NOT NULL UNIQUE REFERENCES opportunities(id),
        state TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
        next_attempt_at TEXT NOT NULL, created_at TEXT NOT NULL, sent_at TEXT,
        last_error TEXT, claimed_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_scan_due ON stocks(monitoring_state,next_scan_at);
    CREATE INDEX IF NOT EXISTS idx_outbox_due ON notification_outbox(state,next_attempt_at);
    CREATE INDEX IF NOT EXISTS idx_opportunity_created ON opportunities(created_at);
    """)
    for table in ('scan_results','opportunities'):
        _ensure_column(conn,table,'strategy_mode',"TEXT NOT NULL DEFAULT 'standard'")
        _ensure_column(conn,table,'setup_episode_id',"TEXT NOT NULL DEFAULT 'continuous-rule-setup'")
        _ensure_column(conn,table,'policy_version',"TEXT NOT NULL DEFAULT 'legacy'")
    conn.execute('DROP INDEX IF EXISTS idx_opportunity_active')
    # Preserve explicit identities in pre-migration snapshots; legacy records
    # without a mode remain standard. This does not requalify historical alerts.
    import json
    for row in conn.execute("SELECT id,result_json FROM scan_results WHERE policy_version='legacy'").fetchall():
        try:result=json.loads(row['result_json'])
        except (ValueError,TypeError):continue
        mode=result.get('mode','standard')
        if mode not in ('standard','intent'):mode='unknown'
        episode=result.get('setup_episode_id') or result.get('opportunity_key') or 'continuous-rule-setup'
        if not isinstance(episode,str) or not episode or len(episode)>256:episode='continuous-rule-setup'
        conn.execute('UPDATE scan_results SET strategy_mode=?,setup_episode_id=? WHERE id=?',(mode,episode,row['id']))
    conn.execute("""UPDATE opportunities SET strategy_mode=(SELECT strategy_mode FROM scan_results WHERE id=result_id),
        setup_episode_id=(SELECT setup_episode_id FROM scan_results WHERE id=result_id)
        WHERE policy_version='legacy'""")
    conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_opportunity_mode_episode ON opportunities(stock_id,strategy_mode,direction,setup_episode_id) WHERE active=1')

    from web.services.opportunity_horizon import migrate as migrate_horizon
    migrate_horizon(conn)
