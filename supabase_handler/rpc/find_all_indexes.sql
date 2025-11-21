-- Find ALL indexes on procedure_embedding column (any name, any schema)
-- Run this in Supabase SQL Editor

-- Check ALL indexes on these tables (not just idx_vector)
SELECT 
    schemaname,
    tablename,
    indexname,
    indexdef
FROM pg_indexes
WHERE tablename IN (
    'crohns_hospitalizations',
    'crohns_outpatients',
    'crohns_outpatients_drug_distribution',
    'crohns_out_specialty',
    'crohns_ans_hospitalizations'
)
AND (
    indexdef LIKE '%procedure_embedding%'
    OR indexname LIKE '%vector%'
    OR indexname LIKE '%embedding%'
)
ORDER BY tablename, indexname;

-- Also check using pg_index directly (more reliable)
SELECT 
    n.nspname as schema_name,
    t.relname as table_name,
    c.relname as index_name,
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
AND (
    pg_get_indexdef(i.indexrelid) LIKE '%procedure_embedding%'
    OR c.relname LIKE '%vector%'
    OR c.relname LIKE '%embedding%'
)
ORDER BY t.relname, c.relname;

