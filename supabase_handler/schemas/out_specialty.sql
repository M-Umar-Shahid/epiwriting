-- Supabase Schema for Crohn's Disease Out Specialty Records
-- This schema supports structured queries, hybrid queries, and semantic search

-- Enable the vector extension (required for pgvector)
CREATE EXTENSION IF NOT EXISTS vector;

-- Create the crohns_out_specialty table
CREATE TABLE IF NOT EXISTS crohns_out_specialty (
    id BIGSERIAL PRIMARY KEY,
    year INT NOT NULL,
    month TEXT NOT NULL,
    region TEXT NOT NULL,
    state TEXT NOT NULL,
    icd_description TEXT NOT NULL,
    gender TEXT NOT NULL,
    specialty TEXT NOT NULL,
    patients INT,
    new_patients INT,
    procedures INT,
    avg_age FLOAT,
    -- Full text representation of all fields for semantic queries and OpenAI analysis
    text_representation TEXT,
    -- Vector embedding for semantic search (256 dimensions for text-embedding-3-large)
    procedure_embedding VECTOR(256),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create indexes for fast SQL queries
CREATE INDEX IF NOT EXISTS idx_state_year ON crohns_out_specialty(state, year);
CREATE INDEX IF NOT EXISTS idx_region_state ON crohns_out_specialty(region, state);
CREATE INDEX IF NOT EXISTS idx_month_year ON crohns_out_specialty(month, year);
CREATE INDEX IF NOT EXISTS idx_specialty ON crohns_out_specialty(specialty);
CREATE INDEX IF NOT EXISTS idx_icd_description ON crohns_out_specialty(icd_description);
CREATE INDEX IF NOT EXISTS idx_gender ON crohns_out_specialty(gender);
CREATE INDEX IF NOT EXISTS idx_year ON crohns_out_specialty(year);

-- Create vector index for semantic/hybrid queries (HNSW for fast approximate nearest neighbor search)
CREATE INDEX IF NOT EXISTS idx_vector ON crohns_out_specialty 
USING hnsw (procedure_embedding vector_cosine_ops);

-- Optional: Create a composite index for common query patterns
CREATE INDEX IF NOT EXISTS idx_state_year_specialty ON crohns_out_specialty(state, year, specialty);

-- Add comments for documentation
COMMENT ON TABLE crohns_out_specialty IS 'Out specialty records for Crohn''s disease with vector embeddings for semantic search';
COMMENT ON COLUMN crohns_out_specialty.text_representation IS 'Full text representation of all record fields, normalized and formatted for semantic queries and OpenAI analysis';
COMMENT ON COLUMN crohns_out_specialty.procedure_embedding IS 'Vector embedding (256 dimensions) generated using text-embedding-3-large for semantic search';

