-- Quick Check: See which indexes exist for all tables
-- Run this in Supabase SQL Editor

SELECT 
    tablename,
    indexname,
    CASE 
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Cosine (Correct)'
        WHEN indexdef LIKE '%vector_l2_ops%' THEN '❌ L2 (Wrong!)'
        ELSE '❓ Unknown or Missing'
    END AS index_type,
    indexdef
FROM pg_indexes
WHERE tablename IN (
    'crohns_hospitalizations',
    'crohns_outpatients',
    'crohns_outpatients_drug_distribution',
    'crohns_out_specialty',
    'crohns_ans_hospitalizations'
)
AND (indexname = 'idx_vector' OR indexname IS NULL)
ORDER BY tablename;

-- Also check if tables exist and have the embedding column
SELECT 
    t.tablename,
    CASE 
        WHEN EXISTS (
            SELECT 1 FROM pg_indexes i 
            WHERE i.tablename = t.tablename 
            AND i.indexname = 'idx_vector'
        ) THEN 'Has Index'
        ELSE '❌ Missing Index'
    END AS index_status,
    CASE 
        WHEN EXISTS (
            SELECT 1 FROM information_schema.columns c
            WHERE c.table_name = t.tablename
            AND c.column_name = 'procedure_embedding'
        ) THEN 'Has Embedding Column'
        ELSE '❌ Missing Column'
    END AS column_status
FROM (
    SELECT unnest(ARRAY[
        'crohns_hospitalizations',
        'crohns_outpatients',
        'crohns_outpatients_drug_distribution',
        'crohns_out_specialty',
        'crohns_ans_hospitalizations'
    ]) AS tablename
) t
ORDER BY t.tablename;

