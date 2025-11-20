-- RPC Function for Vector Similarity Search on crohns_hospitalizations
-- Uses Euclidean Distance (<->) for efficient database-level vector similarity search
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
    -- Convert Euclidean distance to similarity score
    -- Using 1 / (1 + distance) to convert distance (lower is better) to similarity (higher is better)
    1.0 / (1.0 + (ch.procedure_embedding <-> query_embedding)) as similarity
  FROM crohns_hospitalizations ch
  WHERE ch.procedure_embedding IS NOT NULL
  ORDER BY ch.procedure_embedding <-> query_embedding  -- <-> is Euclidean distance operator
  LIMIT match_count;
END;
$$;

