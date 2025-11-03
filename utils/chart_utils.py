"""
Chart utility functions for Plotly visualizations
Handles all chart type generation logic
"""

import plotly.express as px
import plotly.graph_objects as go
from typing import Dict, Any, Optional


def create_chart(chart_config: Dict[str, Any]) -> Optional[go.Figure]:
    """
    Create a Plotly chart based on configuration
    
    Args:
        chart_config: Dictionary with chart specifications from GPT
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
        Plotly Figure object or None if creation fails
    """
    if not chart_config:
        return None
    
    chart_type = chart_config.get("chart_type", "").lower()
    
    try:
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
            return None
    except Exception as e:
        print(f"Error creating {chart_type} chart: {e}")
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
    Validate chart configuration
    
    Args:
        config: Chart configuration dictionary
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not config:
        return False, "Empty chart configuration"
    
    chart_type = config.get("chart_type", "").lower()
    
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

