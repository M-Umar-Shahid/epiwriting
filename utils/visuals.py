"""
Dataframe utilities for Epiwriting application
Handles conversion of data to tabular formats
"""

import pandas as pd
from io import StringIO
import chainlit as cl
from typing import Optional, Dict, List, Any


def csv_to_cl_dataframe(csv_text: str, max_rows: int = 100) -> Optional[cl.Dataframe]:
    """
    Convert CSV text to a Chainlit Dataframe element
    
    Args:
        csv_text: CSV formatted text
        max_rows: Maximum number of rows to display (default 100)
        
    Returns:
        cl.Dataframe object or None if conversion fails
    """
    try:
        df = pd.read_csv(StringIO(csv_text))
        df = df.head(max_rows)
        return cl.Dataframe(
            name="data_table",
            value=df,
            display="inline"
        )
    except Exception as e:
        print(f"CSV dataframe conversion error: {e}")
        return None


def dict_to_cl_dataframe(data: List[Dict[str, Any]], max_rows: int = 100) -> Optional[cl.Dataframe]:
    """
    Convert list of dictionaries to Chainlit Dataframe
    
    Args:
        data: List of dictionaries with consistent keys
        max_rows: Maximum number of rows to display (default 100)
        
    Returns:
        cl.Dataframe object or None if conversion fails
    """
    try:
        df = pd.DataFrame(data)
        df = df.head(max_rows)
        return cl.Dataframe(
            name="data_table",
            value=df,
            display="inline"
        )
    except Exception as e:
        print(f"Dictionary to dataframe conversion error: {e}")
        return None


def is_tabular_data(data_text: str) -> bool:
    """
    Check if data text appears to be in tabular format
    
    Args:
        data_text: Text data to check
        
    Returns:
        True if data appears to be tabular (CSV-like)
    """
    if not data_text.strip():
        return False
    
    # Check for common CSV indicators
    indicators = [
        data_text.strip().startswith(("id,", "name,", "date,", "\"")),
        "\t" in data_text,  # Tab-separated
        "," in data_text[:100],  # Comma in first 100 chars
    ]
    
    return any(indicators)


def format_dataframe_for_display(df: pd.DataFrame, title: str = "Data Table") -> cl.Dataframe:
    """
    Format pandas DataFrame for Chainlit display with nice formatting
    
    Args:
        df: Pandas DataFrame
        title: Title for the dataframe
        
    Returns:
        cl.Dataframe element
    """
    # Clean column names
    df.columns = df.columns.str.strip().str.replace('_', ' ').str.title()
    
    # Sort by first column if it exists
    if len(df.columns) > 0:
        df = df.sort_values(by=df.columns[0])
    
    return cl.Dataframe(
        name=title.lower().replace(' ', '_'),
        value=df,
        display="inline"
    )


def extract_tabular_data_from_text(text: str) -> Optional[pd.DataFrame]:
    """
    Attempt to extract tabular data from various text formats
    
    Args:
        text: Text containing potential tabular data
        
    Returns:
        Pandas DataFrame or None if extraction fails
    """
    try:
        # Try CSV first
        if ',' in text:
            return pd.read_csv(StringIO(text))
        
        # Try TSV
        if '\t' in text:
            return pd.read_csv(StringIO(text), sep='\t')
        
        # Try whitespace-separated
        if '  ' in text:  # Multiple spaces
            return pd.read_csv(StringIO(text), delim_whitespace=True)
        
        return None
    except Exception as e:
        print(f"Failed to extract tabular data: {e}")
        return None


def get_dataframe_summary(df: pd.DataFrame) -> str:
    """
    Get a text summary of a dataframe
    
    Args:
        df: Pandas DataFrame
        
    Returns:
        Summary string
    """
    summary_parts = [
        f"**Dataframe Summary:**",
        f"- Rows: {len(df)}",
        f"- Columns: {len(df.columns)}",
        f"- Columns: {', '.join(df.columns[:5])}{'...' if len(df.columns) > 5 else ''}"
    ]
    
    return "\n".join(summary_parts)

