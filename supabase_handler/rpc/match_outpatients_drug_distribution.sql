-- RPC Function for Vector Similarity Search on crohns_outpatients_drug_distribution
-- Uses Cosine Similarity (<=>) for efficient database-level vector similarity search
-- Run this SQL in your Supabase SQL Editor

CREATE OR REPLACE FUNCTION match_crohns_outpatients_drug_distribution(
  query_embedding vector(256),  -- 256 dimensions for text-embedding-3-small
  match_count int DEFAULT 10
)
RETURNS TABLE (
  id bigint,
  year int,
  month text,
  region text,
  state text,
  icd_description text,
  drug text,
  sku text,
  gender text,
  patients int,
  dispensed_units float,
  text_representation text,
  similarity float
)
LANGUAGE plpgsql
SET statement_timeout TO '600s'
AS $$
BEGIN
  RETURN QUERY
  SELECT
    ch.id,
    ch.year,
    ch.month,
    ch.region,
    ch.state,
    ch.icd_description,
    ch.drug,
    ch.sku,
    ch.gender,
    ch.patients,
    ch.dispensed_units,
    ch.text_representation,
    -- Convert cosine distance to similarity score
    -- Cosine distance (<=>) ranges from 0 (identical) to 2 (opposite)
    -- Similarity = 1 - distance, so 1.0 = identical, -1.0 = opposite
    1.0 - (ch.procedure_embedding <=> query_embedding) as similarity
  FROM crohns_outpatients_drug_distribution ch
  WHERE ch.procedure_embedding IS NOT NULL
  ORDER BY ch.procedure_embedding <=> query_embedding  -- <=> is cosine distance operator
  LIMIT match_count;
END;
$$;

