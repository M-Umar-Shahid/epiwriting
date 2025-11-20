-- Supabase Schema for Crohn's Disease Outpatients Drug Distribution Records
-- This schema supports structured queries, hybrid queries, and semantic search

-- Enable the vector extension (required for pgvector)
CREATE EXTENSION IF NOT EXISTS vector;

-- Create the crohns_outpatients_drug_distribution table
CREATE TABLE IF NOT EXISTS crohns_outpatients_drug_distribution (
    id BIGSERIAL PRIMARY KEY,
    year INT NOT NULL,
    month TEXT NOT NULL,
    region TEXT NOT NULL,
    state TEXT NOT NULL,
    icd_description TEXT NOT NULL,
    drug TEXT NOT NULL,
    sku TEXT NOT NULL,
    gender TEXT NOT NULL,
    patients INT,
    dispensed_units FLOAT,
    -- Full text representation of all fields for semantic queries and OpenAI analysis
    text_representation TEXT,
    -- Vector embedding for semantic search (256 dimensions for text-embedding-3-large)
    procedure_embedding VECTOR(256),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create indexes for fast SQL queries
CREATE INDEX IF NOT EXISTS idx_state_year ON crohns_outpatients_drug_distribution(state, year);
CREATE INDEX IF NOT EXISTS idx_region_state ON crohns_outpatients_drug_distribution(region, state);
CREATE INDEX IF NOT EXISTS idx_month_year ON crohns_outpatients_drug_distribution(month, year);
CREATE INDEX IF NOT EXISTS idx_drug ON crohns_outpatients_drug_distribution(drug);
CREATE INDEX IF NOT EXISTS idx_icd_description ON crohns_outpatients_drug_distribution(icd_description);
CREATE INDEX IF NOT EXISTS idx_gender ON crohns_outpatients_drug_distribution(gender);
CREATE INDEX IF NOT EXISTS idx_year ON crohns_outpatients_drug_distribution(year);

-- Create vector index for semantic/hybrid queries (HNSW for fast approximate nearest neighbor search)
CREATE INDEX IF NOT EXISTS idx_vector ON crohns_outpatients_drug_distribution 
USING hnsw (procedure_embedding vector_cosine_ops);

-- Optional: Create a composite index for common query patterns
CREATE INDEX IF NOT EXISTS idx_state_year_drug ON crohns_outpatients_drug_distribution(state, year, drug);

-- Add comments for documentation
COMMENT ON TABLE crohns_outpatients_drug_distribution IS 'Outpatient drug distribution records for Crohn''s disease with vector embeddings for semantic search';
COMMENT ON COLUMN crohns_outpatients_drug_distribution.text_representation IS 'Full text representation of all record fields, normalized and formatted for semantic queries and OpenAI analysis';
COMMENT ON COLUMN crohns_outpatients_drug_distribution.procedure_embedding IS 'Vector embedding (256 dimensions) generated using text-embedding-3-large for semantic search';

