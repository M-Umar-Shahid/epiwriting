-- Simple Script: Create Indexes for All Tables
-- Run this in Supabase SQL Editor
-- This will create indexes for all 4 remaining tables

-- Create index for crohns_outpatients
DO $$
BEGIN
    EXECUTE 'CREATE INDEX idx_vector ON crohns_outpatients USING hnsw (procedure_embedding vector_cosine_ops)';
    RAISE NOTICE '✅ crohns_outpatients: Index created';
EXCEPTION
    WHEN SQLSTATE '42P07' THEN
        RAISE NOTICE '✅ crohns_outpatients: Index already exists';
    WHEN OTHERS THEN
        RAISE WARNING '❌ crohns_outpatients: %', SQLERRM;
END $$;

-- Create index for crohns_outpatients_drug_distribution
DO $$
BEGIN
    EXECUTE 'CREATE INDEX idx_vector ON crohns_outpatients_drug_distribution USING hnsw (procedure_embedding vector_cosine_ops)';
    RAISE NOTICE '✅ crohns_outpatients_drug_distribution: Index created';
EXCEPTION
    WHEN SQLSTATE '42P07' THEN
        RAISE NOTICE '✅ crohns_outpatients_drug_distribution: Index already exists';
    WHEN OTHERS THEN
        RAISE WARNING '❌ crohns_outpatients_drug_distribution: %', SQLERRM;
END $$;

-- Create index for crohns_out_specialty
DO $$
BEGIN
    EXECUTE 'CREATE INDEX idx_vector ON crohns_out_specialty USING hnsw (procedure_embedding vector_cosine_ops)';
    RAISE NOTICE '✅ crohns_out_specialty: Index created';
EXCEPTION
    WHEN SQLSTATE '42P07' THEN
        RAISE NOTICE '✅ crohns_out_specialty: Index already exists';
    WHEN OTHERS THEN
        RAISE WARNING '❌ crohns_out_specialty: %', SQLERRM;
END $$;

-- Create index for crohns_ans_hospitalizations
DO $$
BEGIN
    EXECUTE 'CREATE INDEX idx_vector ON crohns_ans_hospitalizations USING hnsw (procedure_embedding vector_cosine_ops)';
    RAISE NOTICE '✅ crohns_ans_hospitalizations: Index created';
EXCEPTION
    WHEN SQLSTATE '42P07' THEN
        RAISE NOTICE '✅ crohns_ans_hospitalizations: Index already exists';
    WHEN OTHERS THEN
        RAISE WARNING '❌ crohns_ans_hospitalizations: %', SQLERRM;
END $$;

-- Final check
SELECT 
    tablename,
    CASE 
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Cosine (Correct)'
        ELSE '❌ Missing or Wrong'
    END AS status
FROM pg_indexes
WHERE tablename IN (
    'crohns_hospitalizations',
    'crohns_outpatients',
    'crohns_outpatients_drug_distribution',
    'crohns_out_specialty',
    'crohns_ans_hospitalizations'
)
AND indexname = 'idx_vector'
ORDER BY tablename;

