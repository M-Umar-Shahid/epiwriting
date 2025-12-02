-- Verify All Indexes - Check All Schemas
-- Run this in Supabase SQL Editor

-- Method 1: Using pg_indexes (what you've been using)
SELECT 
    'pg_indexes view' AS method,
    schemaname,
    tablename,
    indexname,
    CASE 
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Cosine (Correct)'
        WHEN indexdef LIKE '%vector_l2_ops%' THEN '❌ L2 (Wrong!)'
        ELSE '❓ Unknown'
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
ORDER BY schemaname, tablename;

-- Method 2: Using pg_index directly (more reliable, checks all schemas)
SELECT 
    'pg_index direct' AS method,
    n.nspname as schema_name,
    t.relname as table_name,
    c.relname as index_name,
    CASE 
        WHEN pg_get_indexdef(i.indexrelid) LIKE '%vector_cosine_ops%' THEN '✅ Cosine (Correct)'
        WHEN pg_get_indexdef(i.indexrelid) LIKE '%vector_l2_ops%' THEN '❌ L2 (Wrong!)'
        ELSE '❓ Unknown'
    END AS status,
    pg_get_indexdef(i.indexrelid) as index_definition
FROM pg_index i
JOIN pg_class c ON c.oid = i.indexrelid
JOIN pg_class t ON t.oid = i.indrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE t.relname IN (
    'crohns_hospitalizations',
    'crohns_outpatients',
    'crohns_outpatients_drug_distribution',
    'crohns_out_specialty',
    'crohns_ans_hospitalizations'
)
AND c.relname = 'idx_vector'
ORDER BY n.nspname, t.relname;

