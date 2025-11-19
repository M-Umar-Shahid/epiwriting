-- Supabase Schema for Crohn's Disease Hospitalization Records
-- This schema supports structured queries, hybrid queries, and semantic search

-- Enable the vector extension (required for pgvector)
CREATE EXTENSION IF NOT EXISTS vector;

-- Create the crohns_hospitalizations table
CREATE TABLE IF NOT EXISTS crohns_hospitalizations (
    id BIGSERIAL PRIMARY KEY,
    year INT NOT NULL,
    month TEXT NOT NULL,
    region TEXT NOT NULL,
    state TEXT NOT NULL,
    main_procedure TEXT NOT NULL,
    hospitalizations INT,
    patients INT,
    avg_age FLOAT,
    avg_stay FLOAT,
    avg_hosp_amount FLOAT,
    avg_icu_amount FLOAT,
    deaths FLOAT,
    readmissions INT,
    -- Full text representation of all fields for semantic queries and OpenAI analysis
    text_representation TEXT,
    -- Vector embedding for semantic search (256 dimensions for text-embedding-3-large)
    procedure_embedding VECTOR(256),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create indexes for fast SQL queries
CREATE INDEX IF NOT EXISTS idx_state_year ON crohns_hospitalizations(state, year);
CREATE INDEX IF NOT EXISTS idx_region_state ON crohns_hospitalizations(region, state);
CREATE INDEX IF NOT EXISTS idx_month_year ON crohns_hospitalizations(month, year);
CREATE INDEX IF NOT EXISTS idx_procedure ON crohns_hospitalizations(main_procedure);
CREATE INDEX IF NOT EXISTS idx_year ON crohns_hospitalizations(year);

-- Create vector index for semantic/hybrid queries (HNSW for fast approximate nearest neighbor search)
CREATE INDEX IF NOT EXISTS idx_vector ON crohns_hospitalizations 
USING hnsw (procedure_embedding vector_cosine_ops);

-- Optional: Create a composite index for common query patterns
CREATE INDEX IF NOT EXISTS idx_state_year_procedure ON crohns_hospitalizations(state, year, main_procedure);

-- Add comments for documentation
COMMENT ON TABLE crohns_hospitalizations IS 'Hospitalization records for Crohn''s disease with vector embeddings for semantic search';
COMMENT ON COLUMN crohns_hospitalizations.text_representation IS 'Full text representation of all record fields, normalized and formatted for semantic queries and OpenAI analysis';
COMMENT ON COLUMN crohns_hospitalizations.procedure_embedding IS 'Vector embedding (256 dimensions) generated using text-embedding-3-large for semantic search';

