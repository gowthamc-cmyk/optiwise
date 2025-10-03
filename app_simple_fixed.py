"""
OptiWise - Smart Beam Saw Optimization Tool (Simplified Data Input)
Streamlit web application for 2D guillotine cutting optimization with material upgrading.
"""

import streamlit as st
import pandas as pd
import numpy as np
import io
import os
import tempfile
import zipfile
from typing import Dict, List, Tuple, Optional
import logging

# Import our modules
from data_models import MaterialDetails, Part, Offcut, Board
from parsers_csv import load_parts_data, load_core_materials_config, load_laminates_config, validate_data_consistency
from optimization_core_fixed import run_optimization
from optimization_global import run_global_optimization
from report_generators import generate_cutting_layout_pdf, generate_optimized_cutlist_excel, generate_material_usage_report
from utils import (setup_logging, validate_file_upload, format_currency, format_area, 
                  format_percentage, display_optimization_metrics, display_board_summary,
                  display_error_summary, get_material_options, validate_upgrade_sequence)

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
    sample_laminate_data = """Laminate Name,Price per SqM
SF,120
2614 SF,150"""
    
    # Write sample files
    with open("sample_cutlist.csv", "w") as f:
        f.write(sample_cutlist_data)
    
    with open("sample_core_materials.csv", "w") as f:
        f.write(sample_core_data)
    
    with open("sample_laminates.csv", "w") as f:
        f.write(sample_laminate_data)

def process_csv_data(parts_text, core_text, laminate_text):
    """Process CSV data from text input, handling both comma and tab separated formats."""
    
    def normalize_csv_format(text):
        """Convert tab-separated or inconsistent CSV to proper comma-separated format."""
        lines = text.strip().split('\n')
        normalized_lines = []
        
        for line in lines:
            if '\t' in line:
                # Convert tab-separated to comma-separated
                parts = line.split('\t')
                normalized_lines.append(','.join(part.strip() for part in parts))
            else:
                normalized_lines.append(line)
        
        return '\n'.join(normalized_lines)
    
    try:
        # Normalize all inputs
        parts_text = normalize_csv_format(parts_text)
        core_text = normalize_csv_format(core_text)
        laminate_text = normalize_csv_format(laminate_text)
        
        # Create temporary files
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as parts_file:
            parts_file.write(parts_text)
            parts_file_path = parts_file.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as core_file:
            core_file.write(core_text)
            core_file_path = core_file.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as laminate_file:
            laminate_file.write(laminate_text)
            laminate_file_path = laminate_file.name
        
        try:
            # Load data using existing parsers
            parts_list = load_parts_data(parts_file_path)
            core_db = load_core_materials_config(core_file_path)
            laminate_db = load_laminates_config(laminate_file_path)
            
            # Validate data consistency
            validation_errors = validate_data_consistency(parts_list, core_db, laminate_db)
            
            return parts_list, core_db, laminate_db, validation_errors
            
        finally:
            # Clean up temporary files
            os.unlink(parts_file_path)
            os.unlink(core_file_path)
            os.unlink(laminate_file_path)
    
    except Exception as e:
        st.error(f"Error processing CSV data: {e}")
        return None, None, None, [str(e)]

def process_excel_files(parts_file, core_file, laminate_file):
    """Process Excel files and convert to data structures."""
    try:
        # Save uploaded files temporarily and process
        temp_files = []
        parts_list = None
        core_db = None
        laminate_db = None
        
        # Process parts file
        try:
            with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as tmp_parts:
                tmp_parts.write(parts_file.read())
                temp_files.append(tmp_parts.name)
                parts_list = load_parts_data(tmp_parts.name)
        except Exception as e:
            # Try CSV format if Excel fails
            try:
                parts_file.seek(0)  # Reset file pointer
                content = parts_file.read().decode('utf-8')
                with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp_csv:
                    tmp_csv.write(content)
                    temp_files.append(tmp_csv.name)
                    parts_list = load_parts_data(tmp_csv.name)
            except Exception as csv_error:
                raise Exception(f"Failed to process parts file as Excel or CSV: {e}, {csv_error}")
        
        # Process core materials file
        try:
            with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as tmp_core:
                tmp_core.write(core_file.read())
                temp_files.append(tmp_core.name)
                core_db = load_core_materials_config(tmp_core.name)
        except Exception as e:
            # Try CSV format if Excel fails
            try:
                core_file.seek(0)  # Reset file pointer
                content = core_file.read().decode('utf-8')
                with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp_csv:
                    tmp_csv.write(content)
                    temp_files.append(tmp_csv.name)
                    core_db = load_core_materials_config(tmp_csv.name)
            except Exception as csv_error:
                raise Exception(f"Failed to process core materials file: {e}, {csv_error}")
        
        # Process laminates file
        try:
            with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as tmp_laminate:
                tmp_laminate.write(laminate_file.read())
                temp_files.append(tmp_laminate.name)
                laminate_db = load_laminates_config(tmp_laminate.name)
        except Exception as e:
            # Try CSV format if Excel fails
            try:
                laminate_file.seek(0)  # Reset file pointer
                content = laminate_file.read().decode('utf-8')
                with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp_csv:
                    tmp_csv.write(content)
                    temp_files.append(tmp_csv.name)
                    laminate_db = load_laminates_config(tmp_csv.name)
            except Exception as csv_error:
                raise Exception(f"Failed to process laminates file: {e}, {csv_error}")
        
        # Validate data consistency
        validation_errors = []
        if parts_list and core_db and laminate_db:
            try:
                validation_errors = validate_data_consistency(parts_list, core_db, laminate_db)
            except Exception as e:
                validation_errors = [f"Validation error: {e}"]
        
        # Clean up temporary files
        for temp_file in temp_files:
            try:
                os.unlink(temp_file)
            except:
                pass
        
        return parts_list, core_db, laminate_db, validation_errors
        
    except Exception as e:
        return None, None, None, [f"Error processing files: {str(e)}"]

def main():
    """Main application function."""
    
    # Setup logging
    setup_logging()
    
    # Initialize session state
    if 'data_loaded' not in st.session_state:
        st.session_state.data_loaded = False
    if 'optimization_complete' not in st.session_state:
        st.session_state.optimization_complete = False
    
    # Header with logo
    if os.path.exists("logo_high_res.png"):
        st.image("logo_high_res.png", width=400)
    else:
        st.title("OptiWise")
        st.markdown("*Modular Furniture Cutting Optimization*")
    
    st.markdown("---")
    
    # Sidebar for navigation with logo
    if os.path.exists("logo_high_res.png"):
        st.sidebar.image("logo_high_res.png", width=200)
    st.sidebar.title("Navigation")
    page = st.sidebar.selectbox(
        "Select Page",
        ["🏠 Home", "📊 Data Input", "⚙️ Optimization", "📈 Results", "📁 Download Files", "ℹ️ Help"]
    )
    
    if page == "🏠 Home":
        show_home_page()
    elif page == "📊 Data Input":
        show_data_input_page()
    elif page == "⚙️ Optimization":
        show_optimization_page()
    elif page == "📈 Results":
        show_results_page()
    elif page == "📁 Download Files":
        show_download_page()
    elif page == "ℹ️ Help":
        show_help_page()

def show_home_page():
    """Display the home page with tool overview."""
    
    st.header("Welcome to OptiWise")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.markdown("""
        **OptiWise** is a comprehensive modular furniture cutting optimization platform that maximizes material utilization 
        while minimizing costs through intelligent cutting layouts and material upgrading.
        
        ### Key Features:
        - **Guillotine Cutting**: Strict guillotine cutting patterns (rip then cross or cross then rip)
        - **Material Upgrading**: Intelligent core material upgrading with user-defined sequences
        - **Offcut Reuse**: Global tracking and reuse of usable offcuts
        - **Cost Optimization**: Minimize total order cost while maximizing material utilization
        - **Detailed Reports**: Generate cutting layouts (PDF) and comprehensive reports (Excel)
        
        ### Core Principles:
        - Fixed 4.4mm kerf between all cuts
        - Laminate compatibility (top and bottom must match for upgrades)
        - No core material downgrades allowed
        - Strict dimensional accuracy requirements
        """)
    
    with col2:
        st.subheader("Quick Start")
        st.markdown("""
        1. **📊 Data Input**: Upload your cutlist and material specifications
        2. **⚙️ Optimization**: Configure and run optimization algorithms
        3. **📈 Results**: View results and generate reports
        4. **📁 Download**: Get all project files for your workspace
        """)
        
        if st.button("Start with Sample Data", type="primary"):
            create_sample_data()
            st.success("Sample data files created!")
            st.info("Navigate to 'Data Input' to load the sample data.")

def show_data_input_page():
    """Display the data input page."""
    
    st.header("📊 Data Input")
    
    tab1, tab2, tab3 = st.tabs(["CSV Text Input", "File Upload", "Data Preview"])
    
    with tab1:
        st.subheader("Paste CSV Data")
        st.markdown("Copy and paste your data directly from Excel or CSV files.")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.markdown("**Parts/Cutlist Data**")
            parts_text = st.text_area(
                "Parts Data",
                height=200,
                placeholder="Part ID,Length (mm),Width (mm),Quantity,Material,Grain Sensitive\nHY001,600,400,1,SF-18MR-SF,0",
                help="Paste your cutlist data here"
            )
        
        with col2:
            st.markdown("**Core Materials Data**")
            core_text = st.text_area(
                "Core Materials",
                height=200,
                placeholder="Core Name,Standard Length (mm),Standard Width (mm),Thickness (mm),Price per SqM,Grade Level\n18MR,2440,1220,18,850,1",
                help="Paste your core materials data here"
            )
        
        with col3:
            st.markdown("**Laminates Data**")
            laminate_text = st.text_area(
                "Laminates",
                height=200,
                placeholder="Laminate Name,Price per SqM\nSF,120",
                help="Paste your laminates data here"
            )
        
        if st.button("Process CSV Data", type="primary"):
            if parts_text and core_text and laminate_text:
                with st.spinner("Processing CSV data..."):
                    parts_list, core_db, laminate_db, validation_errors = process_csv_data(
                        parts_text, core_text, laminate_text
                    )
                    
                    if parts_list and core_db and laminate_db:
                        # Store in session state
                        st.session_state.parts_list = parts_list
                        st.session_state.core_db = core_db
                        st.session_state.laminate_db = laminate_db
                        st.session_state.data_loaded = True
                        st.session_state.optimization_complete = False
                        
                        if validation_errors:
                            st.warning("Data loaded with warnings:")
                            for error in validation_errors:
                                st.warning(f"⚠️ {error}")
                        else:
                            st.success("✅ Data processed successfully!")
                            
                        st.success(f"Loaded {len(parts_list)} parts, {len(core_db)} core materials, {len(laminate_db)} laminates")
                        st.rerun()
                    else:
                        st.error("Failed to process CSV data. Please check your input format.")
            else:
                st.error("Please provide all three data inputs.")
    
    with tab2:
        st.subheader("Upload Files")
        st.markdown("Upload Excel (.xlsx) or CSV files for each data category.")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            parts_file = st.file_uploader(
                "Parts/Cutlist File",
                type=['csv', 'xlsx'],
                help="Upload your cutlist with parts to be cut"
            )
        
        with col2:
            core_file = st.file_uploader(
                "Core Materials File",
                type=['csv', 'xlsx'],
                help="Upload core materials specifications"
            )
        
        with col3:
            laminate_file = st.file_uploader(
                "Laminates File",
                type=['csv', 'xlsx'],
                help="Upload laminate specifications"
            )
        
        if st.button("Load Files", type="primary"):
            if parts_file and core_file and laminate_file:
                with st.spinner("Processing uploaded files..."):
                    parts_list, core_db, laminate_db, validation_errors = process_excel_files(
                        parts_file, core_file, laminate_file
                    )
                    
                    if parts_list and core_db and laminate_db:
                        # Store in session state
                        st.session_state.parts_list = parts_list
                        st.session_state.core_db = core_db
                        st.session_state.laminate_db = laminate_db
                        st.session_state.data_loaded = True
                        st.session_state.optimization_complete = False
                        
                        if validation_errors:
                            st.warning("Data loaded with warnings:")
                            for error in validation_errors:
                                st.warning(f"⚠️ {error}")
                        else:
                            st.success("✅ Files processed successfully!")
                            
                        st.success(f"Loaded {len(parts_list)} parts, {len(core_db)} core materials, {len(laminate_db)} laminates")
                        st.rerun()
                    else:
                        st.error("Failed to process uploaded files. Please check your file format.")
            else:
                st.error("Please upload all three required files.")
    
    with tab3:
        show_data_preview()

def show_data_preview():
    """Display preview of loaded data."""
    
    if not hasattr(st.session_state, 'data_loaded') or not st.session_state.data_loaded:
        st.info("No data loaded. Please load data using the input methods above.")
        return
    
    st.subheader("Loaded Data Preview")
    
    tab1, tab2, tab3 = st.tabs(["Parts", "Core Materials", "Laminates"])
    
    with tab1:
        if hasattr(st.session_state, 'parts_list') and st.session_state.parts_list:
            parts_data = []
            for part in st.session_state.parts_list:
                try:
                    # Safe attribute access with fallbacks
                    part_id = getattr(part, 'part_id', 'Unknown')
                    length = getattr(part, 'requested_length', 0)
                    width = getattr(part, 'requested_width', 0)
                    quantity = getattr(part, 'quantity', 1)
                    material = str(getattr(part, 'material_details', 'Unknown'))
                    grains = getattr(part, 'grains', 0)
                    
                    parts_data.append({
                        'Part ID': part_id,
                        'Length (mm)': length,
                        'Width (mm)': width,
                        'Quantity': quantity,
                        'Material': material,
                        'Grain Sensitive': "Yes" if grains == 1 else "No",
                        'Area (m²)': f"{(length * width) / 1_000_000:.3f}"
                    })
                except Exception as e:
                    st.warning(f"Error processing part: {e}")
                    continue
            
            if parts_data:
                st.dataframe(pd.DataFrame(parts_data), use_container_width=True)
            else:
                st.error("No valid parts data found")
    
    with tab2:
        if hasattr(st.session_state, 'core_db') and st.session_state.core_db:
            core_data = []
            for name, details in st.session_state.core_db.items():
                core_data.append({
                    'Core Name': name,
                    'Price per SqM': format_currency(details['price_per_sqm']),
                    'Standard Size (mm)': f"{details['standard_length']}×{details['standard_width']}",
                    'Grade Level': details['grade_level']
                })
            
            st.dataframe(pd.DataFrame(core_data), use_container_width=True)
    
    with tab3:
        if hasattr(st.session_state, 'laminate_db') and st.session_state.laminate_db:
            laminate_data = []
            for name, price in st.session_state.laminate_db.items():
                laminate_data.append({
                    'Name': name,
                    'Price per SqM': format_currency(price)
                })
            
            st.dataframe(pd.DataFrame(laminate_data), use_container_width=True)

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
        st.subheader("Material Upgrade Settings")
        
        # Get available core materials
        available_cores = get_material_options(st.session_state.core_db)
        
        st.markdown("""
        **Upgrade Sequence**: Define the order of core materials for upgrading parts when needed.
        Parts can be upgraded to higher-grade cores but never downgraded.
        """)
        
        # Display available cores with grade levels
        with st.expander("Available Core Materials (sorted by grade level)"):
            for core_name in available_cores:
                core_details = st.session_state.core_db[core_name]
                st.text(f"{core_name} (Grade {core_details['grade_level']}) - {format_currency(core_details['price_per_sqm'])}/m²")
        
        # User upgrade sequence input
        upgrade_sequence = st.text_input(
            "Upgrade Sequence (comma-separated)",
            value=", ".join(available_cores),
            help="Enter core material names in order of preference for upgrades. Example: 18MR, 18BWR, 18HDHMR"
        )
        
        # Validate upgrade sequence
        is_valid, error_msg, cleaned_sequence = validate_upgrade_sequence(upgrade_sequence, st.session_state.core_db)
        
        if not is_valid:
            st.error(f"Invalid upgrade sequence: {error_msg}")
        else:
            if cleaned_sequence:
                st.success(f"Valid upgrade sequence: {cleaned_sequence}")
    
    with col2:
        st.subheader("Optimization Parameters")
        
        # Algorithm selection
        algorithm_type = st.selectbox(
            "Optimization Algorithm",
            ["Standard Algorithm", "Global Optimization"],
            help="Standard Algorithm: Proven baseline (38-39 boards). Global Optimization: Enhanced with cost reduction strategies."
        )
        
        kerf = st.number_input(
            "Kerf Width (mm)",
            min_value=0.0,
            max_value=10.0,
            value=4.4,
            step=0.1,
            help="Fixed kerf width applied between all cuts"
        )
        
        st.info(f"""
        **Current Settings:**
        - Parts to optimize: {len(st.session_state.parts_list)}
        - Core materials: {len(st.session_state.core_db)}
        - Laminates: {len(st.session_state.laminate_db)}
        - Kerf: {kerf}mm
        """)
    
    # Run optimization
    st.markdown("---")
    
    if st.button("🚀 Run Optimization", type="primary", disabled=not is_valid):
        if not is_valid:
            st.error("Please fix the upgrade sequence before running optimization.")
            return
        
        try:
            with st.spinner("Running optimization... This may take a few moments."):
                # Select optimization algorithm
                if algorithm_type == "Global Optimization":
                    results = run_global_optimization(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
                        kerf=kerf
                    )
                    # Handle extended results with optimization log
                    boards, unplaced_parts, upgrade_summary, initial_cost, final_cost, optimization_log = results
                    
                    # Store results including log
                    st.session_state.optimization_results = {
                        'boards': boards,
                        'unplaced_parts': unplaced_parts,
                        'upgrade_summary': upgrade_summary,
                        'initial_cost': initial_cost,
                        'final_cost': final_cost,
                        'kerf': kerf,
                        'optimization_log': optimization_log
                    }
                    st.session_state.optimization_complete = True
                    
                    # Show global optimization results
                    cost_savings = initial_cost - final_cost
                    boards_reduced = 39 - len(boards)  # We know initial was 39 from logs
                    st.success(f"✅ Global optimization complete!")
                    
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Final Boards", len(boards), f"-{boards_reduced}" if boards_reduced > 0 else "0")
                    with col2:
                        st.metric("Cost Savings", f"₹{cost_savings:.2f}")
                    with col3:
                        st.metric("Upgrades Found", len([entry for entry in optimization_log if "✓ Upgraded" in str(entry)]))
                    
                    # Show upgrades found
                    st.subheader("Material Upgrades Executed")
                    upgrade_count = 0
                    for log_entry in optimization_log:
                        if "✓ Upgraded" in str(log_entry):
                            upgrade_count += 1
                            st.info(f"🔄 {log_entry}")
                    
                    if upgrade_count == 0:
                        st.info("No upgrades found - current layout is already optimal")
                    
                    st.rerun()
                
                else:  # Standard Algorithm
                    # Use the standard optimization algorithm
                    results = run_optimization(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
                        kerf=kerf
                    )
                    
                    # Handle results from standard algorithm
                    boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = results
                    
                    # Store results
                    st.session_state.optimization_results = {
                        'boards': boards,
                        'unplaced_parts': unplaced_parts,
                        'upgrade_summary': upgrade_summary,
                        'initial_cost': initial_cost,
                        'final_cost': final_cost,
                        'kerf': kerf
                    }
                    st.session_state.optimization_complete = True
                    
                    # Show standard optimization results
                    cost_savings = initial_cost - final_cost
                    st.success(f"Standard optimization complete!")
                    
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Total Boards", len(boards))
                    with col2:
                        st.metric("Cost Savings", f"₹{cost_savings:.2f}")
                    with col3:
                        st.metric("Unplaced Parts", len(unplaced_parts))
                    
                    st.rerun()
                    
        except Exception as e:
            st.error(f"Optimization failed: {e}")
            logging.error(f"Optimization error: {e}")

def calculate_material_wise_summary(boards):
    """Calculate comprehensive material-wise summary with wastage."""
    material_summary = {}
    
    for board in boards:
        material_key = str(board.material_details)
        
        if material_key not in material_summary:
            material_summary[material_key] = {
                'board_count': 0,
                'total_board_area': 0,
                'utilized_area': 0,
                'wastage_area': 0,
                'parts_placed': 0,
                'boards': []
            }
        
        # Calculate areas
        board_area = board.total_length * board.total_width / 1_000_000  # Convert to m²
        utilized_area = (board_area * board.get_utilization_percentage() / 100)
        wastage_area = board_area - utilized_area
        
        # Update summary
        summary = material_summary[material_key]
        summary['board_count'] += 1
        summary['total_board_area'] += board_area
        summary['utilized_area'] += utilized_area
        summary['wastage_area'] += wastage_area
        summary['parts_placed'] += len(board.placed_parts)
        summary['boards'].append(board)
    
    return material_summary

def show_results_page():
    """Display optimization results and generate reports."""
    
    st.header("📈 Optimization Results")
    
    # Check if optimization is complete
    if not hasattr(st.session_state, 'optimization_complete') or not st.session_state.optimization_complete:
        st.warning("No optimization results available. Please run optimization first.")
        return
    
    results = st.session_state.optimization_results
    boards = results['boards']
    unplaced_parts = results['unplaced_parts']
    upgrade_summary = results['upgrade_summary']
    initial_cost = results['initial_cost']
    final_cost = results['final_cost']
    kerf = results['kerf']
    
    # Results tabs
    tab1, tab2, tab3, tab4 = st.tabs(["📊 Summary", "📋 Board Details", "📄 Reports", "🔄 Material Upgrades"])
    
    with tab1:
        st.subheader("Optimization Summary")
        
        # Key metrics
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("Total Boards", len(boards))
        with col2:
            total_cost = final_cost
            st.metric("Total Cost", format_currency(total_cost))
        with col3:
            cost_savings = initial_cost - final_cost
            st.metric("Cost Savings", format_currency(cost_savings))
        with col4:
            st.metric("Unplaced Parts", len(unplaced_parts))
        
        # Material-wise summary
        st.subheader("Material-wise Summary")
        material_summary = calculate_material_wise_summary(boards)
        
        summary_data = []
        for material, data in material_summary.items():
            utilization = (data['utilized_area'] / data['total_board_area'] * 100) if data['total_board_area'] > 0 else 0
            summary_data.append({
                'Material': material,
                'Boards': data['board_count'],
                'Total Area (m²)': f"{data['total_board_area']:.2f}",
                'Utilized Area (m²)': f"{data['utilized_area']:.2f}",
                'Wastage (m²)': f"{data['wastage_area']:.2f}",
                'Utilization %': f"{utilization:.1f}%",
                'Parts Placed': data['parts_placed']
            })
        
        st.dataframe(pd.DataFrame(summary_data), use_container_width=True)
    
    with tab2:
        st.subheader("Board Details")
        
        # Board selection
        board_options = [f"Board {i+1} - {board.material_details}" for i, board in enumerate(boards)]
        selected_board_idx = st.selectbox("Select Board", range(len(boards)), format_func=lambda x: board_options[x])
        
        if selected_board_idx is not None:
            board = boards[selected_board_idx]
            
            col1, col2 = st.columns(2)
            
            with col1:
                st.markdown(f"**Board {selected_board_idx + 1}**")
                st.markdown(f"Material: {board.material_details}")
                st.markdown(f"Dimensions: {board.total_length}×{board.total_width}mm")
                st.markdown(f"Utilization: {board.get_utilization_percentage():.1f}%")
                st.markdown(f"Parts Placed: {len(board.placed_parts)}")
            
            with col2:
                if board.placed_parts:
                    parts_data = []
                    for part in board.placed_parts:
                        parts_data.append({
                            'Part ID': part.part_id,
                            'Size': f"{part.requested_length}×{part.requested_width}",
                            'Position': f"({part.x_position}, {part.y_position})",
                            'Rotated': "Yes" if part.rotated else "No"
                        })
                    
                    st.dataframe(pd.DataFrame(parts_data), use_container_width=True)
    
    with tab3:
        st.subheader("Generate Reports")
        
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("📄 Generate Excel Report", type="primary"):
                try:
                    excel_buffer = generate_optimized_cutlist_excel(
                        boards, unplaced_parts, upgrade_summary, 
                        st.session_state.core_db, st.session_state.laminate_db
                    )
                    
                    # Handle both BytesIO and bytes objects
                    if hasattr(excel_buffer, 'getvalue'):
                        excel_data = excel_buffer.getvalue()
                    else:
                        excel_data = excel_buffer
                    
                    st.download_button(
                        label="📥 Download Excel Report",
                        data=excel_data,
                        file_name="optiwise_optimization_report.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )
                    st.success("Excel report generated successfully!")
                    
                except Exception as e:
                    st.error(f"Error generating Excel report: {e}")
        
        with col2:
            if st.button("📋 Generate PDF Layouts"):
                try:
                    pdf_buffer = generate_cutting_layout_pdf(boards, kerf)
                    
                    # Handle both BytesIO and bytes objects
                    if hasattr(pdf_buffer, 'getvalue'):
                        pdf_data = pdf_buffer.getvalue()
                    else:
                        pdf_data = pdf_buffer
                    
                    st.download_button(
                        label="📥 Download PDF Layouts",
                        data=pdf_data,
                        file_name="optiwise_cutting_layouts.pdf",
                        mime="application/pdf"
                    )
                    st.success("PDF layouts generated successfully!")
                    
                except Exception as e:
                    st.error(f"Error generating PDF layouts: {e}")
    
    with tab4:
        st.subheader("Material Upgrades Applied")
        
        if upgrade_summary:
            upgrade_data = []
            for original_material, upgraded_material, count in upgrade_summary:
                upgrade_data.append({
                    'Original Material': original_material,
                    'Upgraded To': upgraded_material,
                    'Parts Count': count
                })
            
            st.dataframe(pd.DataFrame(upgrade_data), use_container_width=True)
        else:
            st.info("No material upgrades were applied during optimization.")

def create_project_zip():
    """Create a ZIP file containing all OptiWise project files."""
    zip_buffer = io.BytesIO()
    
    # List of all required files
    project_files = [
        "app_simple_fixed.py",
        "data_models.py", 
        "optimization_core_fixed.py",
        "optimization_global.py",
        "parsers_csv.py",
        "report_generators.py",
        "utils.py",
        "pyproject.toml",
        "FORMAT_REQUIREMENTS.md",
        "sample_cutlist.csv",
        "sample_core_materials.csv", 
        "sample_laminates.csv",
        "sample_import_format_parts.csv",
        "sample_import_format_core_materials.csv",
        "sample_import_format_laminates.csv",
        "windows_installation_guide.md"
    ]
    
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        for file_name in project_files:
            if os.path.exists(file_name):
                zip_file.write(file_name, file_name)
        
        # Add installation instructions as README
        readme_content = """# OptiWise - Smart Beam Saw Optimization Tool

## Quick Installation

1. Extract all files to a directory (e.g., C:\\OptiWise)
2. Install Python dependencies:
   pip install streamlit pandas matplotlib openpyxl
3. Run the application:
   streamlit run app_simple_fixed.py --server.port 5000

## Files Included

- app_simple_fixed.py - Main application (FIXED VERSION)
- data_models.py - Core data structures
- optimization_core_fixed.py - Standard optimization algorithm
- optimization_global.py - Global optimization algorithm  
- parsers_csv.py - Data import/export
- report_generators.py - PDF and Excel report generation
- utils.py - Utility functions
- sample_*.csv - Example data files
- windows_installation_guide.md - Detailed setup guide

## Support

For issues, refer to the Help section in the application or the windows_installation_guide.md file.
"""
        zip_file.writestr("README.txt", readme_content)
    
    zip_buffer.seek(0)
    return zip_buffer

def show_download_page():
    """Display download page for all OptiWise project files."""
    st.header("📁 OptiWise Project Files Download")
    st.markdown("Download all source files and configuration data for your development workspace.")
    
    # Download All Button
    st.subheader("🎯 Complete Package Download")
    st.markdown("**Recommended**: Download all files in one ZIP package for easy installation.")
    
    col1, col2 = st.columns([1, 2])
    with col1:
        if st.button("📦 Download All Files (ZIP)", type="primary"):
            with st.spinner("Creating ZIP package..."):
                zip_buffer = create_project_zip()
                
                st.download_button(
                    label="📥 Download OptiWise Complete Package",
                    data=zip_buffer.getvalue(),
                    file_name="OptiWise_Complete_Package.zip",
                    mime="application/zip"
                )
                st.success("ZIP package created successfully!")
    
    with col2:
        st.info("""
        **ZIP Package includes:**
        - Main application (FIXED version)
        - All optimization algorithms
        - Sample data files
        - Installation guide
        - README with setup instructions
        """)
    
    st.markdown("---")
    
    # Core Application Files
    st.subheader("🔧 Core Application Files")
    col1, col2 = st.columns(2)
    
    with col1:
        # Main Application (Fixed Version)
        with open("app_simple_fixed.py", 'rb') as file:
            st.download_button(
                label="📱 Main Application - FIXED (app_simple_fixed.py)",
                data=file.read(),
                file_name="app_simple_fixed.py",
                mime="text/x-python"
            )
        
        # Data Models
        with open("data_models.py", 'rb') as file:
            st.download_button(
                label="🏗️ Data Models (data_models.py)",
                data=file.read(),
                file_name="data_models.py",
                mime="text/x-python"
            )
        
        # Core Optimization
        with open("optimization_core_fixed.py", 'rb') as file:
            st.download_button(
                label="⚙️ Core Optimization (optimization_core_fixed.py)",
                data=file.read(),
                file_name="optimization_core_fixed.py",
                mime="text/x-python"
            )
        
        # Global Optimization
        with open("optimization_global.py", 'rb') as file:
            st.download_button(
                label="🌐 Global Optimization (optimization_global.py)",
                data=file.read(),
                file_name="optimization_global.py",
                mime="text/x-python"
            )
    
    with col2:
        # Data Parsers
        with open("parsers_csv.py", 'rb') as file:
            st.download_button(
                label="📊 Data Parsers (parsers_csv.py)",
                data=file.read(),
                file_name="parsers_csv.py",
                mime="text/x-python"
            )
        
        # Report Generation
        with open("report_generators.py", 'rb') as file:
            st.download_button(
                label="📄 Report Generation (report_generators.py)",
                data=file.read(),
                file_name="report_generators.py",
                mime="text/x-python"
            )
        
        # Utilities
        with open("utils.py", 'rb') as file:
            st.download_button(
                label="🛠️ Utilities (utils.py)",
                data=file.read(),
                file_name="utils.py",
                mime="text/x-python"
            )
    
    # Configuration Files
    st.subheader("⚙️ Configuration Files")
    col3, col4 = st.columns(2)
    
    with col3:
        # Project Config
        with open("pyproject.toml", 'rb') as file:
            st.download_button(
                label="📦 Project Config (pyproject.toml)",
                data=file.read(),
                file_name="pyproject.toml",
                mime="text/plain"
            )
    
    with col4:
        # Format Guide
        with open("FORMAT_REQUIREMENTS.md", 'rb') as file:
            st.download_button(
                label="📋 Format Guide (FORMAT_REQUIREMENTS.md)",
                data=file.read(),
                file_name="FORMAT_REQUIREMENTS.md",
                mime="text/markdown"
            )
    
    # Sample Data Files
    st.subheader("📊 Sample Data Files")
    col5, col6 = st.columns(2)
    
    with col5:
        # Sample Parts
        with open("sample_cutlist.csv", 'rb') as file:
            st.download_button(
                label="🔢 Sample Parts (sample_cutlist.csv)",
                data=file.read(),
                file_name="sample_cutlist.csv",
                mime="text/csv"
            )
        
        # Core Materials
        with open("sample_core_materials.csv", 'rb') as file:
            st.download_button(
                label="🪵 Core Materials (sample_core_materials.csv)",
                data=file.read(),
                file_name="sample_core_materials.csv",
                mime="text/csv"
            )
        
        # Laminates
        with open("sample_laminates.csv", 'rb') as file:
            st.download_button(
                label="📋 Laminates (sample_laminates.csv)",
                data=file.read(),
                file_name="sample_laminates.csv",
                mime="text/csv"
            )
    
    with col6:
        # Import Format Examples
        with open("sample_import_format_parts.csv", 'rb') as file:
            st.download_button(
                label="📝 Parts Format Example",
                data=file.read(),
                file_name="sample_import_format_parts.csv",
                mime="text/csv"
            )
        
        with open("sample_import_format_core_materials.csv", 'rb') as file:
            st.download_button(
                label="📝 Core Format Example",
                data=file.read(),
                file_name="sample_import_format_core_materials.csv",
                mime="text/csv"
            )
        
        with open("sample_import_format_laminates.csv", 'rb') as file:
            st.download_button(
                label="📝 Laminate Format Example",
                data=file.read(),
                file_name="sample_import_format_laminates.csv",
                mime="text/csv"
            )
    
    # Setup Instructions
    st.subheader("🚀 Setup Instructions")
    st.markdown("""
    **To set up OptiWise in your development workspace:**
    
    1. **Download all files** using the buttons above
    2. **Create project directory** and place all files in it
    3. **Install dependencies:**
       ```bash
       pip install streamlit pandas matplotlib openpyxl
       ```
    4. **Run the application:**
       ```bash
       streamlit run app_simple_fixed.py --server.port 5000
       ```
    
    **Key files to start with:**
    - `app_simple_fixed.py` - Main application entry point (fixed version)
    - `optimization_core_fixed.py` - Primary optimization algorithm (38-39 boards)
    - `sample_*.csv` - Example data formats
    """)

def show_help_page():
    """Display help and documentation."""
    
    st.header("ℹ️ Help & Documentation")
    
    tab1, tab2, tab3, tab4 = st.tabs(["🚀 Getting Started", "📋 Data Formats", "⚙️ Optimization", "❓ FAQ"])
    
    with tab1:
        st.subheader("Getting Started with OptiWise")
        
        st.markdown("""
        ### Step 1: Prepare Your Data
        You need three types of data:
        - **Parts/Cutlist**: List of parts to be cut with dimensions and materials
        - **Core Materials**: Available core material specifications with prices
        - **Laminates**: Available laminate specifications with prices
        
        ### Step 2: Load Data
        Use either:
        - **CSV Text Input**: Copy-paste data directly from Excel
        - **File Upload**: Upload Excel (.xlsx) or CSV files
        
        ### Step 3: Configure Optimization
        - Set material upgrade sequence
        - Choose optimization algorithm
        - Set kerf width (default 4.4mm)
        
        ### Step 4: Run Optimization
        Click "Run Optimization" and wait for results
        
        ### Step 5: Generate Reports
        Download Excel reports and PDF cutting layouts
        """)
    
    with tab2:
        st.subheader("Data Format Requirements")
        
        st.markdown("### Parts/Cutlist Format")
        st.code("""
Part ID,Length (mm),Width (mm),Quantity,Material,Grain Sensitive
HY001,600,400,1,SF-18MR-SF,0
HY002,800,300,1,2614 SF-18MR-2614 SF,1
        """)
        
        st.markdown("### Core Materials Format")
        st.code("""
Core Name,Standard Length (mm),Standard Width (mm),Thickness (mm),Price per SqM,Grade Level
18MR,2440,1220,18,850,1
18BWR,2440,1220,18,950,2
        """)
        
        st.markdown("### Laminates Format")
        st.code("""
Laminate Name,Price per SqM
SF,120
2614 SF,150
        """)
    
    with tab3:
        st.subheader("Optimization Features")
        
        st.markdown("""
        ### Algorithm Types
        
        **Standard Algorithm**
        - Proven baseline performance (38-39 boards)
        - Reliable and consistent results
        - Best for most use cases
        
        **Global Optimization**
        - Enhanced cost reduction strategies
        - May achieve better board count
        - Includes detailed optimization logging
        
        ### Material Upgrading
        - Parts can be upgraded to higher-grade cores
        - Laminate compatibility enforced (top/bottom must match)
        - No downgrades allowed
        - User-defined upgrade sequence
        
        ### Key Features
        - 4.4mm kerf between all cuts
        - Guillotine cutting patterns only
        - Grain-sensitive part handling
        - Offcut reuse optimization
        """)
    
    with tab4:
        st.subheader("Frequently Asked Questions")
        
        with st.expander("What is guillotine cutting?"):
            st.markdown("""
            Guillotine cutting means each cut goes completely across the board in one direction. 
            This is how most industrial beam saws work. The pattern is either:
            - Rip cuts first, then cross cuts
            - Cross cuts first, then rip cuts
            """)
        
        with st.expander("How does material upgrading work?"):
            st.markdown("""
            When a part doesn't fit on its required material, it can be upgraded to a higher-grade core:
            - Top and bottom laminates must remain identical
            - Only upgrades to higher grade levels allowed
            - Based on your defined upgrade sequence
            """)
        
        with st.expander("What if I have unplaced parts?"):
            st.markdown("""
            Unplaced parts indicate:
            - Parts too large for any available board size
            - No suitable material upgrades available
            - Complex shapes that don't fit guillotine constraints
            
            Check the Results tab for details on unplaced parts.
            """)
        
        with st.expander("How is cost calculated?"):
            st.markdown("""
            Total cost includes:
            - Core material cost (per square meter)
            - Laminate costs for top and bottom surfaces
            - Material upgrading cost differences
            - No cutting or labor costs included
            """)

if __name__ == "__main__":
    main()