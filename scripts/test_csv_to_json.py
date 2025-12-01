"""
Test script to convert CSV to JSON format
Extracts only 10 rows for testing purposes
"""

import csv
import json
import os
import sys
from pathlib import Path


def csv_to_json(csv_file_path: str, disease_name: str, output_file: str = None, limit_rows: int = 10):
    """
    Convert CSV file to JSON format matching the expected structure
    
    Args:
        csv_file_path: Path to the CSV file
        disease_name: Name of the disease (will be the top-level key in JSON)
        output_file: Optional output file path (default: same name as CSV but .json)
        limit_rows: Number of rows to extract (default: 10 for testing)
    """
    # Read CSV file with semicolon delimiter
    print(f"Reading CSV file: {csv_file_path}")
    
    rows = []
    with open(csv_file_path, 'r', encoding='utf-8') as f:
        # Use csv.reader with semicolon delimiter
        reader = csv.DictReader(f, delimiter=';')
        
        # Extract limited number of rows
        for i, row in enumerate(reader):
            if i >= limit_rows:
                break
            
            # Clean the row - remove None values and convert to proper types
            cleaned_row = {}
            for key, value in row.items():
                # Strip whitespace from keys and values
                clean_key = key.strip() if key else key
                clean_value = value.strip() if value and isinstance(value, str) else value
                
                # Skip empty values or convert to None
                if clean_value == '' or clean_value is None:
                    cleaned_row[clean_key] = ""
                else:
                    # Try to convert numeric values
                    try:
                        # Check if it's a float (has decimal point)
                        if '.' in str(clean_value):
                            cleaned_row[clean_key] = float(clean_value)
                        else:
                            cleaned_row[clean_key] = int(clean_value)
                    except (ValueError, TypeError):
                        # Keep as string if conversion fails
                        cleaned_row[clean_key] = clean_value
            
            rows.append(cleaned_row)
    
    print(f"Extracted {len(rows)} rows from CSV")
    
    # Create JSON structure with disease name as top-level key
    json_data = {
        disease_name: rows
    }
    
    # Determine output file path
    if output_file is None:
        csv_path = Path(csv_file_path)
        output_file = csv_path.parent / f"{csv_path.stem}_test.json"
    
    # Write JSON file
    print(f"Writing JSON file: {output_file}")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, indent=2, ensure_ascii=False)
    
    print(f"✓ Successfully created JSON file with {len(rows)} records")
    print(f"  Disease name: {disease_name}")
    print(f"  Output file: {output_file}")
    
    return output_file


def main():
    """Main function for testing"""
    # Default test file
    csv_file = "data/Dengue/EW ANS Hospitalizations - Dengue.csv"
    disease_name = "Dengue"
    
    # Check if file exists
    if not os.path.exists(csv_file):
        print(f"Error: CSV file not found: {csv_file}")
        print("\nUsage:")
        print("  python scripts/test_csv_to_json.py")
        print("  python scripts/test_csv_to_json.py --file path/to/file.csv --disease DiseaseName")
        sys.exit(1)
    
    # Convert CSV to JSON
    output_file = csv_to_json(
        csv_file_path=csv_file,
        disease_name=disease_name,
        limit_rows=10  # Extract only 10 rows for testing
    )
    
    print(f"\n✓ Test completed! Check the output file: {output_file}")
    
    # Print a sample of the JSON
    print("\nSample of generated JSON:")
    print("=" * 60)
    with open(output_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
        # Print first record
        if disease_name in data and len(data[disease_name]) > 0:
            print(json.dumps({disease_name: [data[disease_name][0]]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

