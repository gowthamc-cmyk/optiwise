"""
OptiWise - Smart Beam Saw Optimization Tool (Minimal Version)
Streamlit web application without numpy dependency.
"""

import streamlit as st
import io
import os
import tempfile
import zipfile
from typing import Dict, List, Tuple, Optional
import logging
import csv
import math

# Page configuration
st.set_page_config(
    page_title="OptiWise - Smart Beam Saw Optimization",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

def create_sample_data():
    """Create sample data files for testing."""
    
    # Sample cutlist data
    sample_cutlist_data = """Part ID,Length (mm),Width (mm),Quantity,Material,Grain Sensitive
HY2540189697T001,600,400,1,SF-18MR-SF,0
HY2540189697T002,800,300,1,2614 SF-18MR-2614 SF,0
HY2540189697T003,450,350,1,2614 SF-18MR-2614 SF,1
HY2540189697T004,700,250,1,SF-18BWR-SF,0
HY2540189697T005,550,450,1,2614 SF-18HDHMR-2614 SF,1"""
    
    # Sample core materials data
    sample_core_data = """Core Name,Standard Length (mm),Standard Width (mm),Thickness (mm),Price per SqM,Grade Level
18MR,2440,1220,18,850,1
18BWR,2440,1220,18,950,2
18HDHMR,2440,1220,18,1050,3"""
    
    # Sample laminates data
    sample_laminates_data = """Laminate Name,Price per SqM
SF,120
2614 SF,150"""
    
    return sample_cutlist_data, sample_core_data, sample_laminates_data

def parse_csv_data(csv_text):
    """Parse CSV text into list of dictionaries."""
    lines = csv_text.strip().split('\n')
    if len(lines) < 2:
        return []
    
    # Get headers
    headers = [h.strip() for h in lines[0].split(',')]
    
    # Parse data rows
    data = []
    for line in lines[1:]:
        if line.strip():
            values = [v.strip() for v in line.split(',')]
            if len(values) == len(headers):
                row = dict(zip(headers, values))
                data.append(row)
    
    return data

def validate_parts_data(parts_data):
    """Validate parts data format."""
    required_columns = ['Part ID', 'Length (mm)', 'Width (mm)', 'Quantity', 'Material', 'Grain Sensitive']
    
    if not parts_data:
        return False, "No parts data provided"
    
    # Check if all required columns exist
    first_row = parts_data[0]
    missing_columns = [col for col in required_columns if col not in first_row]
    if missing_columns:
        return False, f"Missing columns: {', '.join(missing_columns)}"
    
    # Validate data types
    for i, part in enumerate(parts_data):
        try:
            float(part['Length (mm)'])
            float(part['Width (mm)'])
            int(part['Quantity'])
            int(part['Grain Sensitive'])
        except (ValueError, KeyError) as e:
            return False, f"Invalid data in row {i+2}: {e}"
    
    return True, "Valid"

def simple_optimization(parts_data, core_data, kerf=4.4):
    """Simple bin packing optimization."""
    # Convert parts data to simple format
    parts = []
    for p in parts_data:
        length = float(p['Length (mm)'])
        width = float(p['Width (mm)'])
        quantity = int(p['Quantity'])
        material = p['Material']
        grain = int(p['Grain Sensitive'])
        
        for _ in range(quantity):
            parts.append({
                'id': p['Part ID'],
                'length': length,
                'width': width,
                'material': material,
                'grain': grain,
                'area': length * width
            })
    
    # Sort parts by area (largest first)
    parts.sort(key=lambda x: x['area'], reverse=True)
    
    # Get board dimensions from core data
    board_length = 2440
    board_width = 1220
    if core_data:
        try:
            board_length = float(core_data[0]['Standard Length (mm)'])
            board_width = float(core_data[0]['Standard Width (mm)'])
        except:
            pass
    
    # Simple bin packing
    boards = []
    unplaced_parts = []
    
    for part in parts:
        placed = False
        
        # Try to place on existing boards
        for board in boards:
            if can_place_part(board, part, kerf, board_length, board_width):
                place_part(board, part, kerf)
                placed = True
                break
        
        # Create new board if needed
        if not placed:
            new_board = {
                'id': f'BOARD_{len(boards) + 1:03d}',
                'parts': [],
                'remaining_length': board_length,
                'remaining_width': board_width,
                'utilization': 0
            }
            
            if can_place_part(new_board, part, kerf, board_length, board_width):
                place_part(new_board, part, kerf)
                boards.append(new_board)
                placed = True
        
        if not placed:
            unplaced_parts.append(part)
    
    return boards, unplaced_parts

def can_place_part(board, part, kerf, board_length, board_width):
    """Check if part can fit on board."""
    part_length = part['length'] + kerf
    part_width = part['width'] + kerf
    
    # Check if part fits in remaining space
    if part_length <= board['remaining_length'] and part_width <= board['remaining_width']:
        return True
    
    # Check rotated if grain allows
    if part['grain'] == 0:  # Can rotate
        if part_width <= board['remaining_length'] and part_length <= board['remaining_width']:
            return True
    
    return False

def place_part(board, part, kerf):
    """Place part on board."""
    board['parts'].append(part)
    
    # Update remaining space (simplified)
    used_area = (part['length'] + kerf) * (part['width'] + kerf)
    board_area = board['remaining_length'] * board['remaining_width']
    
    if board_area > 0:
        board['utilization'] = min(100, (1 - (board_area - used_area) / (2440 * 1220)) * 100)
    
    # Simplified remaining space calculation
    board['remaining_length'] = max(0, board['remaining_length'] - part['length'] - kerf)
    board['remaining_width'] = max(0, board['remaining_width'] - part['width'] - kerf)

def main():
    """Main application function."""
    st.title("⚡ OptiWise - Smart Beam Saw Optimization")
    st.markdown("**Intelligent 2D Cutting Optimization (Simplified Version)**")
    
    # Sidebar navigation
    st.sidebar.title("Navigation")
    page = st.sidebar.selectbox(
        "Choose a page:",
        ["🏠 Home", "📊 Data Input", "⚙️ Optimization", "📋 Results"]
    )
    
    # Initialize session state
    if 'data_loaded' not in st.session_state:
        st.session_state.data_loaded = False
    if 'optimization_complete' not in st.session_state:
        st.session_state.optimization_complete = False
    
    # Route to appropriate page
    if page == "🏠 Home":
        show_home_page()
    elif page == "📊 Data Input":
        show_data_input_page()
    elif page == "⚙️ Optimization":
        show_optimization_page()
    elif page == "📋 Results":
        show_results_page()

def show_home_page():
    """Display the home page with tool overview."""
    st.header("Welcome to OptiWise")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.markdown("""
        ### What is OptiWise?
        
        OptiWise is a beam saw optimization tool for furniture manufacturers. 
        It helps you:
        
        - **Optimize Material Usage**: Minimize waste through smart cutting layouts
        - **Reduce Costs**: Efficient material utilization
        - **Save Time**: Automated optimization calculations
        - **Plan Production**: Clear cutting instructions
        
        ### Key Features
        
        - **Simple Interface**: Easy data input and results viewing
        - **Flexible Input**: Supports CSV data format
        - **Grain Sensitivity**: Handles parts that cannot be rotated
        - **Real-time Results**: Instant optimization feedback
        """)
    
    with col2:
        st.info("""
        **Quick Start:**
        
        1. Go to **Data Input**
        2. Load your cutting data
        3. Run **Optimization**
        4. View **Results**
        """)
        
        # Display sample data download
        st.subheader("Sample Data")
        sample_cutlist, sample_core, sample_laminates = create_sample_data()
        
        st.download_button(
            "Download Sample Cutlist",
            sample_cutlist,
            "sample_cutlist.csv",
            "text/csv"
        )

def show_data_input_page():
    """Display the data input page."""
    st.header("📊 Data Input")
    st.markdown("Enter your cutting data and material specifications")
    
    # Get sample data for placeholders
    sample_cutlist, sample_core, sample_laminates = create_sample_data()
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Parts List")
        parts_text = st.text_area(
            "Parts Data (CSV format)",
            value="",
            height=300,
            placeholder=sample_cutlist,
            help="Format: Part ID, Length (mm), Width (mm), Quantity, Material, Grain Sensitive"
        )
    
    with col2:
        st.subheader("Materials")
        core_text = st.text_area(
            "Core Materials (CSV format)",
            value="",
            height=300,
            placeholder=sample_core,
            help="Format: Core Name, Standard Length (mm), Standard Width (mm), Thickness (mm), Price per SqM, Grade Level"
        )
    
    # Load sample data button
    if st.button("📥 Load Sample Data", type="secondary"):
        st.session_state.sample_parts = sample_cutlist
        st.session_state.sample_core = sample_core
        st.rerun()
    
    # Check if sample data should be loaded
    if hasattr(st.session_state, 'sample_parts'):
        parts_text = st.session_state.sample_parts
        core_text = st.session_state.sample_core
        del st.session_state.sample_parts
        del st.session_state.sample_core
    
    # Process data button
    if st.button("🔄 Process Data", type="primary"):
        if parts_text and core_text:
            with st.spinner("Processing data..."):
                try:
                    # Parse CSV data
                    parts_data = parse_csv_data(parts_text)
                    core_data = parse_csv_data(core_text)
                    
                    # Validate parts data
                    is_valid, message = validate_parts_data(parts_data)
                    
                    if is_valid and parts_data and core_data:
                        # Store data in session state
                        st.session_state.parts_data = parts_data
                        st.session_state.core_data = core_data
                        st.session_state.data_loaded = True
                        
                        st.success(f"✅ Successfully loaded {len(parts_data)} parts and {len(core_data)} core materials")
                        
                        # Show preview
                        st.subheader("Data Preview")
                        col1, col2 = st.columns(2)
                        with col1:
                            st.write("**Parts Sample:**")
                            for i, part in enumerate(parts_data[:3]):
                                st.write(f"• {part['Part ID']}: {part['Length (mm)']}×{part['Width (mm)']}mm")
                            if len(parts_data) > 3:
                                st.write(f"... and {len(parts_data)-3} more parts")
                        
                        with col2:
                            st.write("**Board Size:**")
                            if core_data:
                                st.write(f"• {core_data[0]['Standard Length (mm)']}×{core_data[0]['Standard Width (mm)']}mm")
                        
                        st.rerun()
                    else:
                        st.error(f"❌ Data validation failed: {message}")
                        
                except Exception as e:
                    st.error(f"Error processing data: {e}")
        else:
            st.error("Please provide both parts list and core materials data")

def show_optimization_page():
    """Display the optimization page with settings and execution."""
    st.header("⚙️ Optimization Settings")
    
    # Check if data is loaded
    if not hasattr(st.session_state, 'data_loaded') or not st.session_state.data_loaded:
        st.warning("Please load data first in the 'Data Input' section.")
        return
    
    # Optimization settings
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("Optimization Parameters")
        
        kerf = st.number_input(
            "Kerf Width (mm)",
            min_value=0.0,
            max_value=10.0,
            value=4.4,
            step=0.1,
            help="Saw blade width for cutting calculations"
        )
        
        st.info("This simplified version uses a basic bin packing algorithm for demonstration.")
    
    with col2:
        st.subheader("Data Summary")
        parts_count = len(st.session_state.parts_data)
        total_area = sum(float(p['Length (mm)']) * float(p['Width (mm)']) for p in st.session_state.parts_data)
        
        st.metric("Total Parts", parts_count)
        st.metric("Total Area", f"{total_area/1_000_000:.2f} m²")
    
    # Run optimization
    st.markdown("---")
    
    if st.button("🚀 Run Optimization", type="primary"):
        try:
            with st.spinner("Running optimization..."):
                boards, unplaced_parts = simple_optimization(
                    st.session_state.parts_data,
                    st.session_state.core_data,
                    kerf
                )
                
                # Store results
                st.session_state.optimization_results = {
                    'boards': boards,
                    'unplaced_parts': unplaced_parts,
                    'kerf': kerf
                }
                st.session_state.optimization_complete = True
                
                st.success("✅ Optimization complete!")
                
                # Quick summary
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Boards Used", len(boards))
                with col2:
                    st.metric("Parts Placed", len(st.session_state.parts_data) - len(unplaced_parts))
                with col3:
                    avg_util = sum(b['utilization'] for b in boards) / len(boards) if boards else 0
                    st.metric("Avg Utilization", f"{avg_util:.1f}%")
                
                st.info("Go to the 'Results' page to view detailed optimization results")
                
        except Exception as e:
            st.error(f"Optimization failed: {e}")

def show_results_page():
    """Display optimization results."""
    st.header("📋 Optimization Results")
    
    # Check if optimization is complete
    if not hasattr(st.session_state, 'optimization_complete') or not st.session_state.optimization_complete:
        st.warning("No optimization results available. Please run optimization first.")
        return
    
    results = st.session_state.optimization_results
    boards = results['boards']
    unplaced_parts = results['unplaced_parts']
    
    # Summary metrics
    st.subheader("📊 Summary")
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Boards", len(boards))
    with col2:
        total_parts = len(st.session_state.parts_data)
        placed_parts = total_parts - len(unplaced_parts)
        st.metric("Parts Placed", f"{placed_parts}/{total_parts}")
    with col3:
        avg_utilization = sum(board['utilization'] for board in boards) / len(boards) if boards else 0
        st.metric("Avg Utilization", f"{avg_utilization:.1f}%")
    with col4:
        if unplaced_parts:
            st.metric("Unplaced Parts", len(unplaced_parts), delta=f"-{len(unplaced_parts)}")
        else:
            st.metric("Unplaced Parts", "0", delta="Perfect!")
    
    # Board details
    st.subheader("📦 Board Details")
    
    for i, board in enumerate(boards):
        with st.expander(f"Board {i+1} ({board['utilization']:.1f}% utilized)"):
            st.write(f"**Parts on board:** {len(board['parts'])}")
            for part in board['parts']:
                grain_info = " (Grain sensitive)" if part['grain'] == 1 else ""
                st.write(f"• {part['id']}: {part['length']}×{part['width']}mm{grain_info}")
    
    # Unplaced parts
    if unplaced_parts:
        st.subheader("⚠️ Unplaced Parts")
        st.error(f"{len(unplaced_parts)} parts could not be placed:")
        for part in unplaced_parts:
            st.write(f"• {part['id']}: {part['length']}×{part['width']}mm")
    else:
        st.success("✅ All parts successfully placed!")

if __name__ == "__main__":
    main()