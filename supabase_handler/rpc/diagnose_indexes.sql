-- Diagnostic Script: Check Vector Indexes and Table Sizes
-- Run this in Supabase SQL Editor to diagnose why drug_distribution is timing out

-- 1. Check if indexes exist and what operator class they use
SELECT 
    t.tablename,
    i.indexname,
    CASE 
        WHEN i.indexdef LIKE '%vector_l2_ops%' THEN 'L2 (Euclidean) ✅'
        WHEN i.indexdef LIKE '%vector_cosine_ops%' THEN 'Cosine ❌ (Wrong for <->)'
        ELSE 'Unknown'
    END AS index_type,
    i.indexdef
FROM pg_indexes i
JOIN pg_tables t ON t.tablename = i.tablename
WHERE i.tablename LIKE 'crohns_%'
  AND i.indexname = 'idx_vector'
ORDER BY i.tablename;

-- 2. Check table sizes (number of records)
SELECT 
    schemaname,
    tablename,
    n_live_tup AS row_count,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS total_size
FROM pg_stat_user_tables
WHERE tablename LIKE 'crohns_%'
ORDER BY n_live_tup DESC;

-- 3. Check how many records have embeddings (NULL embeddings can't use index)
SELECT 
    'crohns_hospitalizations' AS table_name,
    COUNT(*) AS total_records,
    COUNT(procedure_embedding) AS records_with_embeddings,
    COUNT(*) - COUNT(procedure_embedding) AS records_without_embeddings
FROM crohns_hospitalizations
UNION ALL
SELECT 
    'crohns_outpatients',
    COUNT(*),
    COUNT(procedure_embedding),
    COUNT(*) - COUNT(procedure_embedding)
FROM crohns_outpatients
UNION ALL
SELECT 
    'crohns_outpatients_drug_distribution',
    COUNT(*),
    COUNT(procedure_embedding),
    COUNT(*) - COUNT(procedure_embedding)
FROM crohns_outpatients_drug_distribution
UNION ALL
SELECT 
    'crohns_out_specialty',
    COUNT(*),
    COUNT(procedure_embedding),
    COUNT(*) - COUNT(procedure_embedding)
FROM crohns_out_specialty
UNION ALL
SELECT 
    'crohns_ans_hospitalizations',
    COUNT(*),
    COUNT(procedure_embedding),
    COUNT(*) - COUNT(procedure_embedding)
FROM crohns_ans_hospitalizations
ORDER BY total_records DESC;

-- 4. Check index usage statistics (if available)
SELECT 
    schemaname,
    tablename,
    indexname,
    idx_scan AS index_scans,
    idx_tup_read AS tuples_read,
    idx_tup_fetch AS tuples_fetched
FROM pg_stat_user_indexes
WHERE tablename LIKE 'crohns_%'
  AND indexname = 'idx_vector'
ORDER BY tablename;

