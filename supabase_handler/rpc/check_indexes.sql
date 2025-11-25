-- Check Vector Indexes for All Tables
-- Run this in Supabase SQL Editor to see which indexes exist and what operator class they use

SELECT 
    schemaname,
    tablename,
    indexname,
    indexdef
FROM pg_indexes
WHERE tablename LIKE 'crohns_%'
  AND indexname = 'idx_vector'
ORDER BY tablename;

-- Also check if indexes are being used (this will show if they're valid)
SELECT 
    i.relname AS index_name,
    t.relname AS table_name,
    am.amname AS index_type,
    opc.opcname AS operator_class
FROM pg_index idx
JOIN pg_class i ON i.oid = idx.indexrelid
JOIN pg_class t ON t.oid = idx.indrelid
JOIN pg_am am ON am.oid = i.relam
JOIN pg_opclass opc ON opc.oid = idx.indclass[0]
WHERE t.relname LIKE 'crohns_%'
  AND i.relname = 'idx_vector'
ORDER BY t.relname;

