-- Fix Vector Index for crohns_outpatients_drug_distribution
-- This table is timing out - likely missing index or wrong operator class
-- 
-- Run this SQL in your Supabase SQL Editor

-- Step 1: Check current status
SELECT 
    'BEFORE FIX' AS status,
    tablename,
    indexname,
    CASE 
        WHEN indexdef LIKE '%vector_l2_ops%' THEN 'L2 (Euclidean) ✅'
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN 'Cosine ❌ (Wrong!)'
        ELSE 'Missing or Unknown'
    END AS index_type
FROM pg_indexes
WHERE tablename = 'crohns_outpatients_drug_distribution'
  AND indexname = 'idx_vector';

-- Step 2: Drop the old index if it exists (might be wrong type or missing)
-- Get the index OID to drop it safely (handles multiple indexes with same name)
DO $$
DECLARE
    idx_oid oid;
BEGIN
    -- Find the index for this specific table
    SELECT indexrelid INTO idx_oid
    FROM pg_index i
    JOIN pg_class t ON t.oid = i.indrelid
    WHERE t.relname = 'crohns_outpatients_drug_distribution'
      AND EXISTS (
          SELECT 1 FROM pg_class c 
          WHERE c.oid = i.indexrelid 
          AND c.relname = 'idx_vector'
      );
    
    -- Drop it if found
    IF idx_oid IS NOT NULL THEN
        EXECUTE 'DROP INDEX IF EXISTS ' || idx_oid::regclass;
    END IF;
END $$;

-- Step 3: Create new index with vector_l2_ops for Euclidean distance (<->)
-- This is REQUIRED for the <-> operator used in RPC functions
-- Using optimized parameters for large tables:
--   m = 16: Higher connectivity (better for large datasets, slower to build)
--   ef_construction = 100: Higher construction quality (better accuracy, slower to build)
CREATE INDEX idx_vector ON crohns_outpatients_drug_distribution 
USING hnsw (procedure_embedding vector_l2_ops)
WITH (m = 16, ef_construction = 100);

-- Step 4: Verify the index was created correctly
SELECT 
    'AFTER FIX' AS status,
    tablename,
    indexname,
    CASE 
        WHEN indexdef LIKE '%vector_l2_ops%' THEN 'L2 (Euclidean) ✅'
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN 'Cosine ❌ (Still wrong!)'
        ELSE 'Unknown'
    END AS index_type,
    indexdef
FROM pg_indexes
WHERE tablename = 'crohns_outpatients_drug_distribution'
  AND indexname = 'idx_vector';
