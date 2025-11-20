-- RPC Function for Vector Similarity Search on crohns_outpatients_drug_distribution
-- Uses Euclidean Distance (<->) for efficient database-level vector similarity search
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
    -- Convert Euclidean distance to similarity score
    -- Using 1 / (1 + distance) to convert distance (lower is better) to similarity (higher is better)
    1.0 / (1.0 + (ch.procedure_embedding <-> query_embedding)) as similarity
  FROM crohns_outpatients_drug_distribution ch
  WHERE ch.procedure_embedding IS NOT NULL
  ORDER BY ch.procedure_embedding <-> query_embedding  -- <-> is Euclidean distance operator
  LIMIT match_count;
END;
$$;

