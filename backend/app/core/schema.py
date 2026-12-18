"""SQLite 建表 DDL（DC-1～DC-7、NFR-2.2）。

共 13 张表：12 张业务支撑表 + 1 张知识库集合版本指针表。
所有语句均为 `CREATE TABLE IF NOT EXISTS` / `CREATE INDEX IF NOT EXISTS`，
脚本可重复执行（幂等）。
"""

from __future__ import annotations

TABLE_NAMES = [
    "patrol_record",
    "photo_asset",
    "hazard_finding",
    "risk_assessment",
    "risk_adjustment",
    "regulation_clause",
    "work_order",
    "text_version",
    "chat_message",
    "chain_step_log",
    "operation_log",
    "daily_sequence",
    "kb_collection_meta",
    "patrol_video",
]

DDL_STATEMENTS = [
    # 1. 巡护记录主表（DC-1）
    """
    CREATE TABLE IF NOT EXISTS patrol_record (
        record_id       TEXT PRIMARY KEY,
        inspector       TEXT NOT NULL,
        location        TEXT NOT NULL,
        remark          TEXT,
        patrol_time     TEXT NOT NULL,
        status          TEXT NOT NULL CHECK (status IN ('待处理','处理中','已完成','部分完成','失败')),
        risk_level      TEXT CHECK (risk_level IN ('高','中','低','无')),
        hazard_count    INTEGER NOT NULL DEFAULT 0,
        clause_status   TEXT CHECK (clause_status IN ('hit','miss','degraded')),
        export_status   TEXT NOT NULL DEFAULT 'none',
        degraded_steps  TEXT,
        failure_reason  TEXT,
        created_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL
    )
    """,
    # 2. 现场照片（DC-1-8、FR-3.7）
    """
    CREATE TABLE IF NOT EXISTS photo_asset (
        photo_id        TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        seq             INTEGER NOT NULL,
        file_name       TEXT NOT NULL,
        original_path   TEXT NOT NULL,
        annotated_path  TEXT,
        width           INTEGER,
        height          INTEGER,
        parse_status    TEXT NOT NULL DEFAULT 'ok' CHECK (parse_status IN ('ok','failed','skipped')),
        parse_note      TEXT,
        UNIQUE (record_id, seq)
    )
    """,
    # 3. 隐患条目（DC-2）
    """
    CREATE TABLE IF NOT EXISTS hazard_finding (
        hazard_id       TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        photo_id        TEXT NOT NULL REFERENCES photo_asset(photo_id) ON DELETE CASCADE,
        category        TEXT NOT NULL CHECK (category IN ('河道漂浮垃圾','堤岸破损','排污口','岸边违规堆物','河道违建')),
        confidence      REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
        bbox_json       TEXT,
        area_ratio      REAL,
        target_count    INTEGER,
        position_desc   TEXT,
        hazard_status   TEXT NOT NULL CHECK (hazard_status IN ('正式隐患','疑似隐患')),
        sort_no         INTEGER NOT NULL DEFAULT 0
    )
    """,
    # 4. 风险判定（DC-3）
    """
    CREATE TABLE IF NOT EXISTS risk_assessment (
        risk_id         TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL UNIQUE REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        system_level    TEXT NOT NULL CHECK (system_level IN ('高','中','低','无')),
        effective_level TEXT NOT NULL CHECK (effective_level IN ('高','中','低','无')),
        rule_text       TEXT NOT NULL,
        decided_at      TEXT NOT NULL,
        decision_source TEXT NOT NULL DEFAULT '系统自动' CHECK (decision_source IN ('系统自动','人工调整')),
        needs_review    INTEGER NOT NULL DEFAULT 0
    )
    """,
    # 5. 人工调整记录（DC-3-5、FR-5.7）
    """
    CREATE TABLE IF NOT EXISTS risk_adjustment (
        adjust_id       TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        level           TEXT NOT NULL CHECK (level IN ('高','中','低','无')),
        operator        TEXT NOT NULL,
        reason          TEXT NOT NULL,
        adjusted_at     TEXT NOT NULL
    )
    """,
    # 6. 法规依据快照（DC-4）
    """
    CREATE TABLE IF NOT EXISTS regulation_clause (
        clause_ref_id   TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        clause_no       TEXT NOT NULL,
        law_name        TEXT NOT NULL,
        clause_text     TEXT NOT NULL,
        match_note      TEXT,
        score           REAL,
        sort_no         INTEGER NOT NULL,
        verified        INTEGER NOT NULL DEFAULT 1
    )
    """,
    # 7. 巡护工单（DC-5）
    """
    CREATE TABLE IF NOT EXISTS work_order (
        work_order_no   TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL UNIQUE REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        current_version INTEGER NOT NULL DEFAULT 1,
        generated_at    TEXT NOT NULL,
        snapshot_json   TEXT NOT NULL
    )
    """,
    # 8. 文本版本：工单/简报/建议共用（DC-5-4、DC-6-1）
    """
    CREATE TABLE IF NOT EXISTS text_version (
        version_id      TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        target          TEXT NOT NULL CHECK (target IN ('suggestions','work_order','briefing')),
        version         INTEGER NOT NULL,
        content_text    TEXT NOT NULL,
        is_current      INTEGER NOT NULL DEFAULT 1,
        origin          TEXT NOT NULL CHECK (origin IN ('auto','regenerate','chat_adopt','manual')),
        char_count      INTEGER,
        created_at      TEXT NOT NULL,
        UNIQUE (record_id, target, version)
    )
    """,
    # 9. 追问对话（FR-10）
    """
    CREATE TABLE IF NOT EXISTS chat_message (
        message_id      TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        question        TEXT NOT NULL,
        intent          TEXT NOT NULL,
        answer_text     TEXT NOT NULL,
        adoptable_target TEXT,
        adoptable_text  TEXT,
        adopted         INTEGER NOT NULL DEFAULT 0,
        created_at      TEXT NOT NULL
    )
    """,
    # 10. 链路步骤留痕（FR-9.6）
    """
    CREATE TABLE IF NOT EXISTS chain_step_log (
        step_id         TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        seq             INTEGER NOT NULL CHECK (seq BETWEEN 1 AND 6),
        name            TEXT NOT NULL,
        status          TEXT NOT NULL CHECK (status IN ('running','success','degraded','failed')),
        started_at      TEXT NOT NULL,
        finished_at     TEXT NOT NULL,
        duration_ms     INTEGER NOT NULL,
        summary         TEXT,
        UNIQUE (record_id, seq)
    )
    """,
    # 11. 关键操作留痕（NFR-4.3）
    """
    CREATE TABLE IF NOT EXISTS operation_log (
        op_id           TEXT PRIMARY KEY,
        record_id       TEXT,
        op_type         TEXT NOT NULL,
        operator        TEXT NOT NULL,
        result          TEXT NOT NULL CHECK (result IN ('success','failed')),
        detail          TEXT,
        created_at      TEXT NOT NULL
    )
    """,
    # 12. 工单编号流水（FR-6.2）
    """
    CREATE TABLE IF NOT EXISTS daily_sequence (
        seq_date        TEXT PRIMARY KEY,
        last_seq        INTEGER NOT NULL
    )
    """,
    # 13. 现场短视频（随巡护记录上传）
    """
    CREATE TABLE IF NOT EXISTS patrol_video (
        video_id        TEXT PRIMARY KEY,
        record_id       TEXT NOT NULL REFERENCES patrol_record(record_id) ON DELETE CASCADE,
        file_name       TEXT NOT NULL,
        original_path   TEXT NOT NULL,
        size_bytes      INTEGER,
        duration_seconds REAL,
        analysis_json   TEXT,
        created_at      TEXT NOT NULL
    )
    """,
    # 14. 知识库集合版本指针（design §2.1.3.3 原子切换）
    """
    CREATE TABLE IF NOT EXISTS kb_collection_meta (
        meta_key        TEXT PRIMARY KEY,
        meta_value      TEXT NOT NULL,
        updated_at      TEXT NOT NULL
    )
    """,
    # ---- 查询索引（4 个业务索引 + 2 个关联索引）----
    "CREATE INDEX IF NOT EXISTS idx_record_time ON patrol_record(patrol_time DESC)",
    "CREATE INDEX IF NOT EXISTS idx_record_risk ON patrol_record(risk_level)",
    "CREATE INDEX IF NOT EXISTS idx_record_status ON patrol_record(status)",
    "CREATE INDEX IF NOT EXISTS idx_record_location ON patrol_record(location)",
    "CREATE INDEX IF NOT EXISTS idx_hazard_record ON hazard_finding(record_id)",
    "CREATE INDEX IF NOT EXISTS idx_chat_record ON chat_message(record_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_video_record ON patrol_video(record_id)",
]