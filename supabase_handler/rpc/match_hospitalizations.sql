-- RPC Function for Vector Similarity Search on crohns_hospitalizations
-- Uses Cosine Similarity (<=>) for efficient database-level vector similarity search
-- Run this SQL in your Supabase SQL Editor

CREATE OR REPLACE FUNCTION match_crohns_hospitalizations(
  query_embedding vector(256),  -- 256 dimensions for text-embedding-3-small
  match_count int DEFAULT 10
)
RETURNS TABLE (
  id bigint,
  year int,
  month text,
  region text,
  state text,
  main_procedure text,
  hospitalizations int,
  patients int,
  avg_age float,
  avg_stay float,
  avg_hosp_amount float,
  avg_icu_amount float,
  deaths float,
  readmissions int,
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
    ch.main_procedure,
    ch.hospitalizations,
    ch.patients,
    ch.avg_age,
    ch.avg_stay,
    ch.avg_hosp_amount,
    ch.avg_icu_amount,
    ch.deaths,
    ch.readmissions,
    ch.text_representation,
    -- Convert cosine distance to similarity score
    -- Cosine distance (<=>) ranges from 0 (identical) to 2 (opposite)
    -- Similarity = 1 - distance, so 1.0 = identical, -1.0 = opposite
    1.0 - (ch.procedure_embedding <=> query_embedding) as similarity
  FROM crohns_hospitalizations ch
  WHERE ch.procedure_embedding IS NOT NULL
  ORDER BY ch.procedure_embedding <=> query_embedding  -- <=> is cosine distance operator
  LIMIT match_count;
END;
$$;

