-- Check Tables and Create Indexes
-- Run this in Supabase SQL Editor

-- STEP 1: Check which tables exist and have the procedure_embedding column
SELECT 
    'TABLE STATUS' AS step,
    t.tablename,
    CASE 
        WHEN EXISTS (
            SELECT 1 
            FROM information_schema.tables 
            WHERE table_name = t.tablename
            AND table_schema = 'public'
        ) THEN '✅ Table Exists'
        ELSE '❌ Table Missing'
    END AS table_status,
    CASE 
        WHEN EXISTS (
            SELECT 1 
            FROM information_schema.columns c
            WHERE c.table_name = t.tablename
            AND c.table_schema = 'public'
            AND c.column_name = 'procedure_embedding'
        ) THEN '✅ Has Column'
        ELSE '❌ Missing Column'
    END AS column_status,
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
    END AS index_status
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

-- STEP 2: Create indexes only for tables that have the column
DO $$
DECLARE
    tbl_name text;
    has_column boolean;
    has_index boolean;
    error_msg text;
BEGIN
    FOR tbl_name IN 
        SELECT unnest(ARRAY[
            'crohns_outpatients',
            'crohns_outpatients_drug_distribution',
            'crohns_out_specialty',
            'crohns_ans_hospitalizations'
        ])
    LOOP
        -- Check if table has the column
        SELECT EXISTS (
            SELECT 1 
            FROM information_schema.columns c
            WHERE c.table_name = tbl_name
            AND c.table_schema = 'public'
            AND c.column_name = 'procedure_embedding'
        ) INTO has_column;
        
        IF NOT has_column THEN
            RAISE WARNING '⚠️  Table % does not have procedure_embedding column - skipping', tbl_name;
            CONTINUE;
        END IF;
        
        -- Check if index exists
        SELECT EXISTS (
            SELECT 1 
            FROM pg_index i
            JOIN pg_class c ON c.oid = i.indexrelid
            JOIN pg_class t ON t.oid = i.indrelid
            WHERE t.relname = tbl_name
            AND c.relname = 'idx_vector'
        ) INTO has_index;
        
        IF has_index THEN
            RAISE NOTICE '✅ Index already exists for table: %', tbl_name;
        ELSE
            BEGIN
                RAISE NOTICE 'Creating index for table: %...', tbl_name;
                EXECUTE format('CREATE INDEX idx_vector ON %I USING hnsw (procedure_embedding vector_cosine_ops)', tbl_name);
                RAISE NOTICE '✅ Successfully created index for table: %', tbl_name;
            EXCEPTION
                WHEN SQLSTATE '42P07' THEN
                    RAISE WARNING '⚠️  Index already exists for table: %', tbl_name;
                WHEN OTHERS THEN
                    GET STACKED DIAGNOSTICS error_msg = MESSAGE_TEXT;
                    RAISE WARNING '❌ Error creating index for table: % - Error: % (SQLSTATE: %)', 
                        tbl_name, error_msg, SQLSTATE;
            END;
        END IF;
    END LOOP;
END $$;

-- STEP 3: Final verification - show all indexes
SELECT 
    'FINAL STATUS' AS step,
    tablename,
    indexname,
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

