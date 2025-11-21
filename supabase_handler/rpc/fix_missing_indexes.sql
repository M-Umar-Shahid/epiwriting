-- Fix Missing Indexes: Create indexes for tables that don't have them
-- Run this in Supabase SQL Editor

-- First, check which tables are missing indexes
SELECT 
    'MISSING INDEXES CHECK' AS status,
    tablename,
    CASE 
        WHEN EXISTS (
            SELECT 1 FROM pg_indexes i 
            WHERE i.tablename = t.tablename 
            AND i.indexname = 'idx_vector'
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

-- Now create indexes for tables that don't have them
DO $$
DECLARE
    table_name text;
    has_index boolean;
BEGIN
    FOR table_name IN 
        SELECT unnest(ARRAY[
            'crohns_hospitalizations',
            'crohns_outpatients',
            'crohns_outpatients_drug_distribution',
            'crohns_out_specialty',
            'crohns_ans_hospitalizations'
        ])
    LOOP
        -- Check if index exists
        SELECT EXISTS (
            SELECT 1 
            FROM pg_indexes 
            WHERE tablename = table_name 
            AND indexname = 'idx_vector'
        ) INTO has_index;
        
        IF NOT has_index THEN
            BEGIN
                EXECUTE format('CREATE INDEX idx_vector ON %I USING hnsw (procedure_embedding vector_cosine_ops)', table_name);
                RAISE NOTICE '✅ Created index for table: %', table_name;
            EXCEPTION
                WHEN SQLSTATE '42P07' THEN
                    RAISE NOTICE '⚠️  Index already exists for table: % (skipping)', table_name;
                WHEN OTHERS THEN
                    RAISE WARNING '❌ Error creating index for table: % - %', table_name, SQLERRM;
            END;
        ELSE
            RAISE NOTICE '✅ Index already exists for table: %', table_name;
        END IF;
    END LOOP;
END $$;

-- Final verification
SELECT 
    'FINAL STATUS' AS status,
    tablename,
    indexname,
    CASE 
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Cosine (Correct)'
        WHEN indexdef LIKE '%vector_l2_ops%' THEN '❌ L2 (Wrong!)'
        ELSE '❓ Unknown'
    END AS index_type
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

