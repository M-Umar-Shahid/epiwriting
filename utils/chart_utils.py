"""
Chart utility functions for Plotly visualizations
Handles all chart type generation logic
"""

import plotly.express as px
import plotly.graph_objects as go
from typing import Dict, Any, Optional


def create_chart(chart_config: Dict[str, Any]) -> Optional[go.Figure]:
    """
    Create a Plotly chart from full Plotly JSON configuration.
    
    This function now handles the new professional chart format that includes:
    - "data": List of Plotly trace objects (direct Plotly format)
    - "layout": Plotly layout object with professional styling
    - "config": Optional Plotly config for interactive toolbar
    
    The chart_config can be in two formats:
    1. NEW FORMAT (preferred): Full Plotly JSON with "data" and "layout" keys
    2. OLD FORMAT (backward compatibility): Simplified format with "chart_type", "x_data", "y_data", etc.
    
    Args:
        chart_config: Dictionary with chart specifications
            NEW FORMAT:
            - data: List of trace objects (Plotly format)
            - layout: Layout object (Plotly format)
            - config: Optional config object for toolbar
            
            OLD FORMAT (for backward compatibility):
            - chart_type: Type of chart (bar, pie, line, scatter, area, heatmap, choropleth)
            - title: Chart title
            - x_data: X-axis data (or labels)
            - y_data: Y-axis data (or values)
            - z_data: Z-axis data (for heatmaps)
            - locations: Location codes (for choropleth)
            - values: Values for locations (for choropleth)
            - labels: Axis labels dict
            - locationmode: Geographic mode (for choropleth)
    
    Returns:
        Plotly Figure object with config attached, or None if creation fails
    """
    if not chart_config:
        return None
    
    try:
        # NEW FORMAT: Check if this is a full Plotly JSON structure
        if "data" in chart_config and "layout" in chart_config:
            # This is the new professional format - create figure directly
            data = chart_config.get("data", [])
            layout = chart_config.get("layout", {})
            config = chart_config.get("config", {})
            
            # Validate pie chart format - pie charts need "labels" and "values", not "x" and "y"
            for i, trace in enumerate(data):
                if trace.get("type") == "pie":
                    # Pie charts must have labels and values
                    if "labels" not in trace or "values" not in trace:
                        print(f"⚠️  Pie chart trace {i} missing 'labels' or 'values', attempting to fix...")
                        # Try to convert x/y to labels/values if present
                        if "x" in trace and "y" in trace:
                            trace["labels"] = trace.pop("x")
                            trace["values"] = trace.pop("y")
                            print(f"   Converted x/y to labels/values for pie chart")
                        else:
                            print(f"   ❌ Cannot fix pie chart - missing required fields")
                            return None
            
            # Create figure from data and layout
            fig = go.Figure(data=data, layout=layout)
            
            # Attach config to figure for interactive toolbar
            # Chainlit extracts config from figure's to_dict() output
            # We'll store it in the figure's metadata so it's available during serialization
            if config:
                # Store config in figure's _config attribute
                # Chainlit's Plotly element will extract this when serializing
                fig._config = config
                # Also store in figure's layout metadata as backup
                # This ensures config is available even if _config isn't read
                # Initialize meta if it doesn't exist or is None
                if not hasattr(fig.layout, 'meta') or fig.layout.meta is None:
                    fig.layout.meta = {}
                fig.layout.meta["config"] = config
            
            print(f"✅ Created Plotly figure with {len(data)} trace(s) using new format")
            if config:
                print(f"   Config attached: displayModeBar={config.get('displayModeBar', False)}")
            return fig
        
        # OLD FORMAT: Backward compatibility with simplified format
        chart_type = chart_config.get("chart_type", "").lower()
        
        if chart_type == "bar":
            return create_bar_chart(chart_config)
        elif chart_type == "pie":
            return create_pie_chart(chart_config)
        elif chart_type == "line":
            return create_line_chart(chart_config)
        elif chart_type == "scatter":
            return create_scatter_chart(chart_config)
        elif chart_type == "area":
            return create_area_chart(chart_config)
        elif chart_type == "heatmap":
            return create_heatmap(chart_config)
        elif chart_type == "choropleth":
            return create_choropleth_map(chart_config)
        else:
            print(f"Unknown chart type: {chart_type}")
            print(f"Chart config keys: {chart_config.keys()}")
            return None
            
    except Exception as e:
        print(f"Error creating chart: {e}")
        import traceback
        print(traceback.format_exc())
        return None


def create_bar_chart(config: Dict[str, Any]) -> go.Figure:
    """Create a bar chart"""
    return px.bar(
        x=config.get("x_data", []),
        y=config.get("y_data", []),
        title=config.get("title", "Bar Chart"),
        labels=config.get("labels", {})
    )


def create_pie_chart(config: Dict[str, Any]) -> go.Figure:
    """Create a pie chart"""
    return px.pie(
        names=config.get("x_data", []),
        values=config.get("y_data", []),
        title=config.get("title", "Pie Chart")
    )


def create_line_chart(config: Dict[str, Any]) -> go.Figure:
    """Create a line chart"""
    return px.line(
        x=config.get("x_data", []),
        y=config.get("y_data", []),
        title=config.get("title", "Line Chart"),
        labels=config.get("labels", {})
    )


def create_scatter_chart(config: Dict[str, Any]) -> go.Figure:
    """Create a scatter plot"""
    return px.scatter(
        x=config.get("x_data", []),
        y=config.get("y_data", []),
        title=config.get("title", "Scatter Plot"),
        labels=config.get("labels", {})
    )


def create_area_chart(config: Dict[str, Any]) -> go.Figure:
    """Create an area chart"""
    return px.area(
        x=config.get("x_data", []),
        y=config.get("y_data", []),
        title=config.get("title", "Area Chart"),
        labels=config.get("labels", {})
    )


def create_heatmap(config: Dict[str, Any]) -> go.Figure:
    """
    Create a heatmap (2D data visualization)
    Requires z_data as 2D array
    """
    fig = go.Figure(data=go.Heatmap(
        z=config.get("z_data", []),
        x=config.get("x_data", []),
        y=config.get("y_data", []),
        colorscale="Viridis"
    ))
    
    fig.update_layout(
        title=config.get("title", "Heatmap"),
        xaxis_title=config.get("labels", {}).get("x", ""),
        yaxis_title=config.get("labels", {}).get("y", "")
    )
    
    return fig


def create_choropleth_map(config: Dict[str, Any]) -> go.Figure:
    """
    Create a choropleth map (geographic visualization)
    Supports Brazil and USA modes
    """
    locationmode = config.get("locationmode", "Brazil")
    
    if locationmode == "Brazil":
        return px.choropleth(
            locations=config.get("locations", []),
            locationmode="country names",
            color=config.get("values", []),
            title=config.get("title", "Choropleth Map"),
            scope="south america",
            labels={"color": "Value"}
        )
    else:
        # USA or other locations
        return px.choropleth(
            locations=config.get("locations", []),
            locationmode="USA-states",
            color=config.get("values", []),
            title=config.get("title", "Choropleth Map"),
            scope="usa",
            labels={"color": "Value"}
        )


def get_supported_chart_types() -> list:
    """
    Get list of supported chart types
    
    Returns:
        List of chart type strings
    """
    return [
        "bar",
        "pie", 
        "line",
        "scatter",
        "area",
        "heatmap",
        "choropleth"
    ]


def validate_chart_config(config: Dict[str, Any]) -> tuple[bool, str]:
    """
    Validate chart configuration (supports both new and old formats)
    
    Args:
        config: Chart configuration dictionary
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not config:
        return False, "Empty chart configuration"
    
    # NEW FORMAT: Full Plotly JSON with data and layout
    if "data" in config and "layout" in config:
        data = config.get("data", [])
        if not data or not isinstance(data, list):
            return False, "Chart config 'data' must be a non-empty list of trace objects"
        
        # Validate each trace has required fields
        for i, trace in enumerate(data):
            if not isinstance(trace, dict):
                return False, f"Trace {i} must be a dictionary"
            if "type" not in trace:
                return False, f"Trace {i} missing 'type' field"
            
            # Pie charts use "labels" and "values" instead of "x" and "y"
            if trace.get("type") == "pie":
                if "labels" not in trace or "values" not in trace:
                    return False, f"Trace {i} (pie chart) must have 'labels' and 'values' fields"
            # All other chart types need x/y/z data
            elif "x" not in trace and "y" not in trace and "z" not in trace:
                return False, f"Trace {i} must have at least 'x', 'y', or 'z' data"
        
        return True, ""
    
    # OLD FORMAT: Simplified format with chart_type
    chart_type = config.get("chart_type", "").lower()
    
    if not chart_type:
        return False, "Chart config must have either 'data'/'layout' (new format) or 'chart_type' (old format)"
    
    if chart_type not in get_supported_chart_types():
        return False, f"Unsupported chart type: {chart_type}"
    
    # Validate required fields based on chart type
    if chart_type in ["bar", "line", "scatter", "area"]:
        if not config.get("x_data") or not config.get("y_data"):
            return False, f"{chart_type} chart requires x_data and y_data"
    
    elif chart_type == "pie":
        if not config.get("x_data") or not config.get("y_data"):
            return False, "Pie chart requires x_data (names) and y_data (values)"
    
    elif chart_type == "heatmap":
        if not config.get("z_data"):
            return False, "Heatmap requires z_data (2D array)"
    
    elif chart_type == "choropleth":
        if not config.get("locations") or not config.get("values"):
            return False, "Choropleth map requires locations and values"
    
    return True, ""

