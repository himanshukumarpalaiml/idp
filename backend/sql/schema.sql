-- Phase 1 relational schema for the IDP & RAG platform.
-- SQLAlchemy creates the same tables on startup. This file is the
-- PostgreSQL reference for the report and for a manual psql setup.

CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('admin', 'student', 'teacher')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE documents (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    filename VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    page_count INTEGER,
    status VARCHAR(20) NOT NULL CHECK (status IN ('processing', 'ready', 'failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_documents_user_id ON documents (user_id);

CREATE TABLE ingestion_jobs (
    document_id INTEGER PRIMARY KEY REFERENCES documents (id) ON DELETE CASCADE,
    task_id VARCHAR(100),
    state VARCHAR(20) NOT NULL DEFAULT 'queued',
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE document_pages (
    id SERIAL PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    text TEXT NOT NULL,
    layout_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    tables_markdown JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE INDEX ix_document_pages_document_id ON document_pages (document_id);

CREATE TABLE document_chunks (
    id VARCHAR(36) PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    parent_id VARCHAR(36) NOT NULL,
    content_text TEXT NOT NULL,
    parent_text TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    bounding_box JSONB,
    header_hierarchy JSONB NOT NULL DEFAULT '[]'::jsonb,
    file_name VARCHAR(255) NOT NULL
);

CREATE INDEX ix_document_chunks_document_id ON document_chunks (document_id);
CREATE INDEX ix_document_chunks_page_number ON document_chunks (page_number);
CREATE INDEX ix_document_chunks_parent_id ON document_chunks (parent_id);

CREATE TABLE vector_index_jobs (
    document_id INTEGER PRIMARY KEY REFERENCES documents (id) ON DELETE CASCADE,
    task_id VARCHAR(100),
    state VARCHAR(20) NOT NULL DEFAULT 'queued',
    error TEXT,
    indexed_chunks INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE chat_sessions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_chat_sessions_user_id ON chat_sessions (user_id);
CREATE INDEX ix_chat_sessions_document_id ON chat_sessions (document_id);

CREATE TABLE chat_messages (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES chat_sessions (id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    confidence_score DOUBLE PRECISION,
    sources_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_chat_messages_session_id ON chat_messages (session_id);
