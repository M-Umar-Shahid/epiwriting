-- RPC Function for Fetching Records from crohns_outpatients
-- Supports filtering by state, region, year, month with pagination
-- Run this SQL in your Supabase SQL Editor

CREATE OR REPLACE FUNCTION fetch_crohns_outpatients(
  p_state TEXT[] DEFAULT NULL,  -- Array of state abbreviations (e.g., ARRAY['sp', 'rj'])
  p_region TEXT DEFAULT NULL,
  p_year_min INT DEFAULT NULL,
  p_year_max INT DEFAULT NULL,
  p_month TEXT DEFAULT NULL,
  p_limit INT DEFAULT 1000,
  p_offset INT DEFAULT 0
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
  created_at timestamp with time zone
)
LANGUAGE plpgsql
AS $$
BEGIN
  -- Set statement timeout to prevent long-running queries
  SET LOCAL statement_timeout = '60s';
  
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
    ch.created_at
  FROM crohns_outpatients ch
  WHERE
    (p_state IS NULL OR ch.state = ANY(p_state))
    AND (p_region IS NULL OR ch.region = p_region)
    AND (p_year_min IS NULL OR ch.year >= p_year_min)
    AND (p_year_max IS NULL OR ch.year <= p_year_max)
    AND (p_month IS NULL OR ch.month = p_month)
  ORDER BY ch.id
  LIMIT p_limit
  OFFSET p_offset;
END;
$$;

