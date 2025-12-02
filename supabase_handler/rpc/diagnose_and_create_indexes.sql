-- Diagnose and Create Missing Indexes
-- Run this in Supabase SQL Editor

-- STEP 1: Check current status of all tables
SELECT 
    'CURRENT STATUS' AS step,
    t.tablename,
    CASE 
        WHEN EXISTS (
            SELECT 1 
            FROM pg_index i
            JOIN pg_class c ON c.oid = i.indexrelid
            JOIN pg_class t2 ON t2.oid = i.indrelid
            WHERE t2.relname = t.tablename
            AND c.relname = 'idx_vector'
        ) THEN '✅ Has Index'
        ELSE '❌ Missing Index'
    END AS index_status,
    CASE 
        WHEN EXISTS (
            SELECT 1 
            FROM information_schema.columns c
            WHERE c.table_name = t.tablename
            AND c.column_name = 'procedure_embedding'
        ) THEN '✅ Has Column'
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

-- STEP 2: Create missing indexes with detailed error reporting
DO $$
DECLARE
    table_name text;
    index_exists boolean;
    idx_oid oid;
    error_msg text;
BEGIN
    FOR table_name IN 
        SELECT unnest(ARRAY[
            'crohns_outpatients',
            'crohns_outpatients_drug_distribution',
            'crohns_out_specialty',
            'crohns_ans_hospitalizations'
        ])
    LOOP
        -- Check if index exists
        SELECT 
            EXISTS (
                SELECT 1 
                FROM pg_index i
                JOIN pg_class c ON c.oid = i.indexrelid
                JOIN pg_class t ON t.oid = i.indrelid
                WHERE t.relname = table_name
                AND c.relname = 'idx_vector'
            ),
            i.indexrelid
        INTO index_exists, idx_oid
        FROM pg_index i
        JOIN pg_class c ON c.oid = i.indexrelid
        JOIN pg_class t ON t.oid = i.indrelid
        WHERE t.relname = table_name
        AND c.relname = 'idx_vector'
        LIMIT 1;
        
        IF index_exists THEN
            RAISE NOTICE '✅ Index already exists for table: %', table_name;
        ELSE
            BEGIN
                RAISE NOTICE 'Creating index for table: %...', table_name;
                EXECUTE format('CREATE INDEX idx_vector ON %I USING hnsw (procedure_embedding vector_cosine_ops)', table_name);
                RAISE NOTICE '✅ Successfully created index for table: %', table_name;
            EXCEPTION
                WHEN SQLSTATE '42P07' THEN
                    RAISE WARNING '⚠️  Index already exists for table: % (but check didn''t find it)', table_name;
                WHEN OTHERS THEN
                    GET STACKED DIAGNOSTICS error_msg = MESSAGE_TEXT;
                    RAISE WARNING '❌ Error creating index for table: % - Error: % (SQLSTATE: %)', 
                        table_name, error_msg, SQLSTATE;
            END;
        END IF;
    END LOOP;
END $$;

-- STEP 3: Final verification
SELECT 
    'FINAL VERIFICATION' AS step,
    tablename,
    CASE 
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Cosine (Correct)'
        WHEN indexdef LIKE '%vector_l2_ops%' THEN '❌ L2 (Wrong!)'
        WHEN indexdef IS NOT NULL THEN '❓ Unknown Type'
        ELSE '❌ Missing'
    END AS status,
    indexdef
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

-- If some are still missing, show all indexes (including wrong names)
SELECT 
    'ALL INDEXES (including wrong names)' AS step,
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
AND indexdef LIKE '%procedure_embedding%'
ORDER BY tablename, indexname;

