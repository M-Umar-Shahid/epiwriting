# RPC Functions for Fetching Records with Filters

This directory contains SQL files to create RPC (Remote Procedure Call) functions for efficiently fetching filtered records from all Crohn's disease tables.

## What are These Functions?

These RPC functions allow you to fetch records from tables with database-level filtering, which is **much faster** than fetching all records and filtering in Python. They support:

- **State filtering**: Single state or array of states
- **Region filtering**: Filter by region name
- **Year filtering**: Single year or year range (min/max)
- **Month filtering**: Filter by month name
- **Pagination**: Limit and offset for efficient batch fetching

## Why Do I Need These?

**Without RPC functions:**
- Your code fetches ALL records from the database
- Applies filters in Python
- Uses pagination with multiple API calls
- **Slower** and uses more bandwidth

**With RPC functions:**
- Database applies filters directly
- Only returns matching records
- Efficient pagination at database level
- **Much faster** - especially with large datasets

## Setup Instructions

1. **Open Supabase SQL Editor**
   - Go to your Supabase project dashboard
   - Navigate to SQL Editor

2. **Run each SQL file**
   - Copy the contents of each `.sql` file
   - Paste into SQL Editor
   - Click "Run" to create the function

3. **Files to run (in any order):**
   - `fetch_hospitalizations.sql` → Creates `fetch_crohns_hospitalizations()`
   - `fetch_outpatients.sql` → Creates `fetch_crohns_outpatients()`
   - `fetch_outpatients_drug_distribution.sql` → Creates `fetch_crohns_outpatients_drug_distribution()`
   - `fetch_out_specialty.sql` → Creates `fetch_crohns_out_specialty()`
   - `fetch_ans_hospitalizations.sql` → Creates `fetch_crohns_ans_hospitalizations()`

## Function Parameters

All functions accept the same parameters:

- `p_state` (TEXT[]): Array of state abbreviations (e.g., `ARRAY['sp', 'rj']`) or `NULL` for all states
- `p_region` (TEXT): Region name or `NULL` for all regions
- `p_year_min` (INT): Minimum year (inclusive) or `NULL` for no minimum
- `p_year_max` (INT): Maximum year (inclusive) or `NULL` for no maximum
- `p_month` (TEXT): Month name or `NULL` for all months
- `p_limit` (INT): Maximum number of records to return (default: 1000)
- `p_offset` (INT): Number of records to skip (default: 0)

## Usage Examples

### Fetch all records from São Paulo
```sql
SELECT * FROM fetch_crohns_hospitalizations(
  p_state => ARRAY['sp'],
  p_limit => 1000,
  p_offset => 0
);
```

### Fetch records from multiple states in a year range
```sql
SELECT * FROM fetch_crohns_outpatients(
  p_state => ARRAY['sp', 'rj', 'mg'],
  p_year_min => 2020,
  p_year_max => 2023,
  p_limit => 500,
  p_offset => 0
);
```

### Fetch records by region and month
```sql
SELECT * FROM fetch_crohns_hospitalizations(
  p_region => 'Sudeste',
  p_month => 'January',
  p_limit => 1000,
  p_offset => 0
);
```

## Usage in Code

Once created, your Python code (`sql_query.py`) will automatically use these RPC functions when fetching records. The code will:

1. Try to use the RPC function first (fast, database-level filtering)
2. Fall back to direct table queries if RPC function doesn't exist (slower)

## Notes

- All functions return records ordered by `id`
- State values must be lowercase 2-letter abbreviations (e.g., 'sp', 'rj')
- The functions support efficient pagination with `limit` and `offset`
- Maximum records per query is capped at 10,000 in the application code
- All filters are optional - pass `NULL` to ignore a filter


