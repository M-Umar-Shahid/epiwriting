-- RPC Function for Vector Similarity Search on crohns_outpatients
-- Uses Euclidean Distance (<->) for efficient database-level vector similarity search
-- Run this SQL in your Supabase SQL Editor

CREATE OR REPLACE FUNCTION match_crohns_outpatients(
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
  gender text,
  procedure text,
  patients int,
  new_patients int,
  procedures int,
  avg_age float,
  approved_value float,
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
    ch.gender,
    ch.procedure,
    ch.patients,
    ch.new_patients,
    ch.procedures,
    ch.avg_age,
    ch.approved_value,
    ch.text_representation,
    -- Convert Euclidean distance to similarity score
    -- Using 1 / (1 + distance) to convert distance (lower is better) to similarity (higher is better)
    1.0 / (1.0 + (ch.procedure_embedding <-> query_embedding)) as similarity
  FROM crohns_outpatients ch
  WHERE ch.procedure_embedding IS NOT NULL
  ORDER BY ch.procedure_embedding <-> query_embedding  -- <-> is Euclidean distance operator
  LIMIT match_count;
END;
$$;

