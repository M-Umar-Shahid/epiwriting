-- Create Missing Indexes for Remaining Tables
-- Run this in Supabase SQL Editor

-- Create indexes one by one, checking if they exist first
DO $$
DECLARE
    table_name text;
    index_exists boolean;
BEGIN
    FOR table_name IN 
        SELECT unnest(ARRAY[
            'crohns_outpatients',
            'crohns_outpatients_drug_distribution',
            'crohns_out_specialty',
            'crohns_ans_hospitalizations'
        ])
    LOOP
        -- Check if index exists for this specific table
        SELECT EXISTS (
            SELECT 1 
            FROM pg_index i
            JOIN pg_class c ON c.oid = i.indexrelid
            JOIN pg_class t ON t.oid = i.indrelid
            WHERE t.relname = table_name
            AND c.relname = 'idx_vector'
        ) INTO index_exists;
        
        IF NOT index_exists THEN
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

-- Verify all indexes were created
SELECT 
    tablename,
    CASE 
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Cosine (Correct)'
        ELSE '❌ Wrong or Missing'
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

