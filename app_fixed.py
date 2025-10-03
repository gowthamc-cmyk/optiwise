"""
OptiWise - Smart Beam Saw Optimization Tool (Fixed Version)
Streamlit web application for 2D guillotine cutting optimization with material upgrading.
"""

import streamlit as st
import io
import os
import tempfile
import zipfile
from typing import Dict, List, Tuple, Optional
import logging

# Try to import pandas/numpy with error handling
try:
    # Import pandas first, which should handle numpy properly
    import pandas as pd
    import matplotlib
    matplotlib.use('Agg')  # Use non-interactive backend
    import matplotlib.pyplot as plt
    FULL_FEATURES = True
except ImportError as e:
    st.error(f"Some advanced features unavailable due to import error: {e}")
    FULL_FEATURES = False

# Import our modules
from data_models import MaterialDetails, Part, Offcut, Board
from parsers_csv import load_parts_data, load_core_materials_config, load_laminates_config, validate_data_consistency
from optimization_core_fixed import run_optimization
from optimization_global import run_global_optimization
from optimization_unified import run_unified_optimization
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
HY2540189697T005,550,450,1,2614 SF-18HDHMR-2614 SF,1
HY2540189697T006,300,200,1,SF-18MR-SF,1
HY2540189697T007,900,350,1,2614 SF-18BWR-2614 SF,0
HY2540189697T008,650,300,1,SF-18HDHMR-SF,1
HY2540189697T009,500,400,1,2614 SF-18MR-2614 SF,0
HY2540189697T010,750,280,1,SF-18BWR-SF,1"""
    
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

def safe_file_read(uploaded_file):
    """Safely read uploaded file content with proper encoding detection."""
    try:
        if hasattr(uploaded_file, 'read'):
            content = uploaded_file.read()
            if isinstance(content, bytes):
                for encoding in ['utf-8', 'latin-1', 'cp1252']:
                    try:
                        return content.decode(encoding)
                    except UnicodeDecodeError:
                        continue
                return content.decode('utf-8', errors='replace')
            else:
                return content
        else:
            return str(uploaded_file)
    except Exception as e:
        st.error(f"Error reading file: {e}")
        return None

def process_csv_data(parts_text, core_text, laminate_text):
    """Process CSV data from text input, handling both comma and tab separated formats."""
    
    def normalize_csv_format(text):
        """Convert tab-separated or inconsistent CSV to proper comma-separated format."""
        if not text:
            return text
            
        lines = text.strip().split('\n')
        normalized_lines = []
        
        for line in lines:
            if '\t' in line:
                normalized_line = line.replace('\t', ',')
            else:
                normalized_line = line
            normalized_lines.append(normalized_line)
        
        return '\n'.join(normalized_lines)
    
    try:
        parts_text = normalize_csv_format(parts_text)
        core_text = normalize_csv_format(core_text)
        laminate_text = normalize_csv_format(laminate_text)
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as parts_file:
            parts_file.write(parts_text)
            parts_file_path = parts_file.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as core_file:
            core_file.write(core_text)
            core_file_path = core_file.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as laminate_file:
            laminate_file.write(laminate_text)
            laminate_file_path = laminate_file.name
        
        parts_list = load_parts_data(parts_file_path)
        core_db = load_core_materials_config(core_file_path)
        laminate_db = load_laminates_config(laminate_file_path)
        
        is_valid, error_messages = validate_data_consistency(parts_list, core_db, laminate_db)
        
        os.unlink(parts_file_path)
        os.unlink(core_file_path)
        os.unlink(laminate_file_path)
        
        if is_valid:
            return parts_list, core_db, laminate_db, True, []
        else:
            return [], {}, {}, False, error_messages
            
    except Exception as e:
        return [], {}, {}, False, [f"Error processing CSV data: {str(e)}"]

def process_uploaded_files(parts_file, core_file, laminate_file):
    """Process uploaded files with improved error handling."""
    try:
        parts_content = safe_file_read(parts_file)
        core_content = safe_file_read(core_file)
        laminate_content = safe_file_read(laminate_file)
        
        if parts_content and core_content and laminate_content:
            return process_csv_data(parts_content, core_content, laminate_content)
        else:
            return [], {}, {}, False, ["Failed to read uploaded files"]
    except Exception as e:
        return [], {}, {}, False, [f"Error processing files: {e}"]

def safe_get_part_attribute(part, attribute, default=None):
    """Safely get attribute from part object."""
    try:
        return getattr(part, attribute, default)
    except:
        return default

def main():
    """Main application function."""
    st.title("⚡ OptiWise - Smart Beam Saw Optimization")
    st.markdown("**Intelligent 2D Cutting Optimization with Material Upgrading**")
    
    if not FULL_FEATURES:
        st.warning("Running in limited mode due to dependency issues. Some features may be unavailable.")
    
    # Sidebar navigation
    st.sidebar.title("Navigation")
    page = st.sidebar.selectbox(
        "Choose a page:",
        ["🏠 Home", "📊 Data Input", "⚙️ Optimization", "📋 Results", "📁 Download Files", "❓ Help"]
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
    elif page == "📁 Download Files":
        show_download_page()
    elif page == "❓ Help":
        show_help_page()

def show_home_page():
    """Display the home page with tool overview."""
    st.header("Welcome to OptiWise")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.markdown("""
        ### 🎯 What is OptiWise?
        
        OptiWise is an advanced beam saw optimization tool designed for furniture manufacturers and woodworking professionals. 
        It uses intelligent algorithms to:
        
        - **Optimize Material Usage**: Minimize waste through smart cutting layouts
        - **Reduce Costs**: Intelligent material upgrading when cost-effective
        - **Save Time**: Automated optimization with multiple algorithm options
        - **Generate Reports**: Professional cutting layouts and material reports
        
        ### 🚀 Key Features
        
        - **Multi-Algorithm Optimization**: Choose from Fast, Balanced, Maximum Efficiency, Mathematical, or TEST approaches
        - **Material Upgrading**: Automatically upgrade to higher-grade materials when it reduces waste
        - **Guillotine Cutting**: Respects real-world beam saw constraints
        - **Grain Sensitivity**: Handles parts that cannot be rotated
        - **Professional Reports**: PDF cutting layouts and Excel optimization reports
        - **Advanced Algorithms**: Includes Enhanced Global Optimization and Mathematical Optimization
        """)
        
        # Feature status
        st.subheader("🔧 System Status")
        if FULL_FEATURES:
            st.success("✅ All advanced features available")
            st.info("All optimization algorithms, reporting, and visualization features are active.")
        else:
            st.warning("⚠️ Limited mode - some advanced features unavailable")
    
    with col2:
        st.info("""
        **Quick Start:**
        
        1. Go to 📊 **Data Input**
        2. Upload your files or use samples
        3. Navigate to ⚙️ **Optimization**
        4. Choose optimization strategy
        5. View results in 📋 **Results**
        """)
        
        # Display sample data download
        st.subheader("📥 Sample Data")
        sample_cutlist, sample_core, sample_laminates = create_sample_data()
        
        st.download_button(
            "Download Sample Cutlist",
            sample_cutlist,
            "sample_cutlist.csv",
            "text/csv"
        )
        
        st.download_button(
            "Download Sample Core Materials",
            sample_core,
            "sample_core_materials.csv",
            "text/csv"
        )
        
        st.download_button(
            "Download Sample Laminates",
            sample_laminates,
            "sample_laminates.csv",
            "text/csv"
        )

def show_data_input_page():
    """Display the data input page."""
    st.header("📊 Data Input")
    st.markdown("Upload your cutting data and material specifications")
    
    # Create tabs for different input methods
    tab1, tab2, tab3 = st.tabs(["📋 Text Input", "📎 File Upload", "📊 Excel Converter"])
    
    with tab1:
        st.subheader("Paste Your Data")
        st.markdown("Copy and paste your data directly. Supports both comma and tab-separated formats.")
        
        sample_cutlist, sample_core, sample_laminates = create_sample_data()
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.subheader("Cutlist Data")
            parts_text = st.text_area(
                "Parts List (CSV format)",
                value="",
                height=300,
                placeholder=sample_cutlist,
                help="Format: Part ID, Length (mm), Width (mm), Quantity, Material, Grain Sensitive"
            )
        
        with col2:
            st.subheader("Core Materials")
            core_text = st.text_area(
                "Core Materials (CSV format)",
                value="",
                height=300,
                placeholder=sample_core,
                help="Format: Core Name, Standard Length (mm), Standard Width (mm), Thickness (mm), Price per SqM, Grade Level"
            )
        
        with col3:
            st.subheader("Laminates")
            laminate_text = st.text_area(
                "Laminates (CSV format)",
                value="",
                height=300,
                placeholder=sample_laminates,
                help="Format: Laminate Name, Price per SqM"
            )
        
        # Load sample data button
        if st.button("📥 Load Sample Data", type="secondary"):
            st.session_state.sample_loaded = True
            st.rerun()
        
        # Check if sample data should be loaded
        if hasattr(st.session_state, 'sample_loaded') and st.session_state.sample_loaded:
            parts_text = sample_cutlist
            core_text = sample_core
            laminate_text = sample_laminates
            st.session_state.sample_loaded = False
        
        # Process data button
        if st.button("🔄 Process Data", type="primary"):
            if parts_text and core_text and laminate_text:
                with st.spinner("Processing data..."):
                    parts_list, core_db, laminate_db, success, error_messages = process_csv_data(
                        parts_text, core_text, laminate_text
                    )
                    
                    if success:
                        st.session_state.parts_list = parts_list
                        st.session_state.core_db = core_db
                        st.session_state.laminate_db = laminate_db
                        st.session_state.data_loaded = True
                        
                        # Quick Panel Summary
                        st.subheader("📋 Panel Summary")
                        
                        # Calculate total area needed
                        total_area_sqft = 0
                        grain_sensitive_count = 0
                        for part in parts_list:
                            part_area_sqft = (part.requested_length * part.requested_width / 1_000_000) * 10.764
                            total_area_sqft += part_area_sqft
                            if part.grains == 1:
                                grain_sensitive_count += 1
                        
                        # Quick metrics
                        col1, col2, col3, col4 = st.columns(4)
                        with col1:
                            st.metric("Total Parts", len(parts_list))
                        with col2:
                            st.metric("Total Area", f"{total_area_sqft:.1f} sqft")
                        with col3:
                            st.metric("Grain Sensitive", grain_sensitive_count)
                        with col4:
                            st.metric("Material Types", len(set(str(p.material_details) for p in parts_list)))
                        
                        # Material distribution summary
                        material_counts = {}
                        for part in parts_list:
                            material_key = str(part.material_details)
                            material_counts[material_key] = material_counts.get(material_key, 0) + 1
                        
                        with st.expander("📊 Material Distribution Details"):
                            for material, count in sorted(material_counts.items()):
                                material_area = sum((p.requested_length * p.requested_width / 1_000_000) * 10.764 
                                                  for p in parts_list if str(p.material_details) == material)
                                st.write(f"• **{material}**: {count} parts ({material_area:.1f} sqft)")
                        
                        st.success(f"Successfully loaded {len(parts_list)} parts, {len(core_db)} core materials, {len(laminate_db)} laminates")
                    else:
                        st.error("Failed to process uploaded files. Try using the sample Excel files from the download package or save your files as CSV format.")
            else:
                st.error("Please provide all three data sets.")
    
    with tab2:
        st.subheader("Upload CSV Files")
        st.markdown("Upload your CSV files directly")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            parts_file = st.file_uploader(
                "Cutlist CSV",
                type=['csv'],
                help="Upload your parts cutlist file"
            )
        
        with col2:
            core_file = st.file_uploader(
                "Core Materials CSV",
                type=['csv'],
                help="Upload your core materials file"
            )
        
        with col3:
            laminate_file = st.file_uploader(
                "Laminates CSV",
                type=['csv'],
                help="Upload your laminates file"
            )
        
        if st.button("📁 Process Uploaded Files", type="primary"):
            if parts_file and core_file and laminate_file:
                with st.spinner("Processing uploaded files..."):
                    parts_list, core_db, laminate_db, success, error_messages = process_uploaded_files(
                        parts_file, core_file, laminate_file
                    )
                    
                    if success:
                        st.session_state.parts_list = parts_list
                        st.session_state.core_db = core_db
                        st.session_state.laminate_db = laminate_db
                        st.session_state.data_loaded = True
                        
                        st.success(f"Successfully loaded {len(parts_list)} parts, {len(core_db)} core materials, {len(laminate_db)} laminates")
                        st.rerun()
                    else:
                        st.error("Data processing failed:")
                        for error in error_messages:
                            st.error(f"• {error}")
            else:
                st.error("Please upload all three required files.")
    
    with tab3:
        st.subheader("Excel File Converter")
        st.markdown("Upload your Excel files and convert them to the correct format for OptiWise.")
        
        if FULL_FEATURES:
            st.info("""
            **For your Excel files:**
            1. Upload each Excel file below
            2. The converter will read and format the data correctly
            3. Column headers will be automatically mapped
            4. Data will be loaded directly into OptiWise
            """)
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                cutlist_excel = st.file_uploader(
                    "Cutlist Excel",
                    type=['xlsx', 'xls'],
                    help="Upload your cutlist Excel file",
                    key="cutlist_excel"
                )
            
            with col2:
                core_excel = st.file_uploader(
                    "Core Materials Excel", 
                    type=['xlsx', 'xls'],
                    help="Upload your core materials Excel file",
                    key="core_excel"
                )
            
            with col3:
                laminate_excel = st.file_uploader(
                    "Laminate Excel",
                    type=['xlsx', 'xls'], 
                    help="Upload your laminates Excel file",
                    key="laminate_excel"
                )
            
            if st.button("Convert and Load Excel Files", type="primary"):
                if cutlist_excel and core_excel and laminate_excel:
                    with st.spinner("Converting Excel files to OptiWise format..."):
                        try:
                            # Read Excel files directly
                            cutlist_df = pd.read_excel(cutlist_excel, engine='openpyxl')
                            core_df = pd.read_excel(core_excel, engine='openpyxl')
                            laminate_df = pd.read_excel(laminate_excel, engine='openpyxl')
                            
                            # Convert to CSV format
                            parts_csv = cutlist_df.to_csv(index=False)
                            core_csv = core_df.to_csv(index=False)
                            laminate_csv = laminate_df.to_csv(index=False)
                            
                            # Process the converted data
                            parts_list, core_db, laminate_db, success, error_messages = process_csv_data(
                                parts_csv, core_csv, laminate_csv
                            )
                            
                            if success:
                                st.session_state.parts_list = parts_list
                                st.session_state.core_db = core_db
                                st.session_state.laminate_db = laminate_db
                                st.session_state.data_loaded = True
                                
                                st.success(f"Successfully converted and loaded {len(parts_list)} parts, {len(core_db)} core materials, {len(laminate_db)} laminates")
                                st.rerun()
                            else:
                                st.error("Excel conversion failed:")
                                for error in error_messages:
                                    st.error(f"• {error}")
                                    
                        except Exception as e:
                            st.error(f"Error converting Excel files: {e}")
                else:
                    st.error("Please upload all three Excel files.")
        else:
            st.warning("Excel conversion requires pandas library. Please use CSV format instead.")
    
    # Display data preview if loaded
    if hasattr(st.session_state, 'data_loaded') and st.session_state.data_loaded:
        show_data_preview()

def show_data_preview():
    """Display preview of loaded data with safe attribute access."""
    st.markdown("---")
    st.subheader("📋 Data Preview")
    
    parts_list = st.session_state.parts_list
    core_db = st.session_state.core_db
    laminate_db = st.session_state.laminate_db
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Parts Loaded", len(parts_list))
    with col2:
        st.metric("Core Materials", len(core_db))
    with col3:
        st.metric("Laminates", len(laminate_db))
    
    # Detailed preview in expandable sections
    with st.expander("Parts Preview"):
        if parts_list:
            preview_data = []
            for i, part in enumerate(parts_list[:10]):
                preview_data.append({
                    "Part ID": part.id,
                    "Length": f"{part.requested_length}mm",
                    "Width": f"{part.requested_width}mm",
                    "Material": str(part.material_details),
                    "Grain": "Yes" if part.grains == 1 else "No"
                })
            
            st.table(preview_data)
            if len(parts_list) > 10:
                st.info(f"Showing first 10 of {len(parts_list)} parts")

def show_optimization_page():
    """Display the optimization page with settings and execution."""
    st.header("⚙️ Optimization Settings")
    
    # Check if data is loaded
    if not hasattr(st.session_state, 'data_loaded') or not st.session_state.data_loaded:
        st.warning("Please load data first in the 'Data Input' section.")
        return
    
    # Order Information
    st.subheader("📋 Order Information")
    order_name = st.text_input(
        "Order Name",
        value="",
        placeholder="e.g., Kitchen Project 2025-001, Client ABC Order",
        help="Enter a name for this order. This will be used in downloaded reports and file names."
    )
    
    if order_name:
        st.session_state.order_name = order_name
    elif not hasattr(st.session_state, 'order_name'):
        st.session_state.order_name = ""
    
    st.markdown("---")
    
    # Optimization settings
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("Material Upgrade Settings")
        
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
        
        # Get selected algorithm type first
        algorithm_type = st.selectbox(
            "Optimization Strategy",
            [
                ("fast", "⚡ Fast - Quick greedy algorithm"),
                ("balanced", "⚖️ Balanced - Speed vs efficiency balance"),
                ("maximum_efficiency", "🎯 Maximum Efficiency - Best material utilization"),
                ("mathematical", "🔬 Mathematical - Exact algorithms for optimal solutions"),
                ("test_algorithm", "🧪 TEST Algorithm - Advanced Simulated Annealing"),
                ("no_upgrade", "📋 Standard - No Upgradation - Use exact material specifications")
            ],
            format_func=lambda x: x[1],
            index=1,  # Default to balanced
            help="Choose optimization approach based on your needs and time constraints"
        )
        
        # Show upgrade sequence only for algorithms that use it
        show_upgrade_sequence = algorithm_type[0] not in ["mathematical", "no_upgrade", "test_algorithm"]
        
        if show_upgrade_sequence:
            upgrade_sequence = st.text_input(
                "Upgrade Sequence (comma-separated)",
                value=", ".join(available_cores),
                help="Enter core material names in order of preference for upgrades"
            )
            
            is_valid, error_msg, cleaned_sequence = validate_upgrade_sequence(upgrade_sequence, st.session_state.core_db)
            
            if not is_valid:
                st.error(f"Invalid upgrade sequence: {error_msg}")
            else:
                if cleaned_sequence:
                    st.success(f"Valid upgrade sequence: {cleaned_sequence}")
        else:
            upgrade_sequence = ""
            is_valid = True
            cleaned_sequence = ""
            if algorithm_type[0] == "no_upgrade":
                st.info("📋 Standard mode uses exact material specifications without upgrades.")
            elif algorithm_type[0] == "test_algorithm":
                st.info("🧪 TEST Algorithm uses advanced optimization with simulated annealing - no material upgrades.")
            else:
                st.info("🔬 Mathematical optimization automatically determines optimal material combinations.")
    
    with col2:
        st.subheader("Optimization Parameters")
        
        multi_objective = st.checkbox(
            "Multi-Objective Optimization",
            value=False,
            help="Compare multiple strategies and automatically select the best overall solution"
        )
        
        kerf = st.number_input(
            "Kerf Width (mm)",
            min_value=0.0,
            max_value=10.0,
            value=4.4,
            step=0.1,
            help="Saw blade width for cutting calculations"
        )
        
        # Display current data summary
        st.subheader("Data Summary")
        parts_count = len(st.session_state.parts_list)
        total_area = sum(p.requested_length * p.requested_width for p in st.session_state.parts_list) / 1_000_000
        
        st.metric("Total Parts", parts_count)
        st.metric("Total Area", f"{total_area:.2f} m²")
        st.metric("Materials", len(set(str(p.material_details) for p in st.session_state.parts_list)))
    
    # Run optimization
    st.markdown("---")
    
    if st.button("🚀 Run Optimization", type="primary", disabled=not is_valid):
        if is_valid:
            try:
                with st.spinner("Running optimization..."):
                    strategy_key = algorithm_type[0]
                    
                    if algorithm_type[0] == "no_upgrade":
                        final_upgrade_sequence = ""
                    else:
                        final_upgrade_sequence = cleaned_sequence
                    
                    # Run optimization
                    boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = run_unified_optimization(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=final_upgrade_sequence,
                        kerf=kerf,
                        strategy=strategy_key,
                        multi_objective=multi_objective
                    )
                    
                    # Store results
                    st.session_state.optimization_results = {
                        'boards': boards,
                        'unplaced_parts': unplaced_parts,
                        'upgrade_summary': upgrade_summary,
                        'initial_cost': initial_cost,
                        'final_cost': final_cost,
                        'kerf': kerf,
                        'strategy_used': strategy_key,
                        'multi_objective': multi_objective
                    }
                    st.session_state.optimization_complete = True
                    
                    st.success(f"✅ Optimization complete using {algorithm_type[1]}!")
                    
                    # Quick Results Summary
                    st.subheader("🎯 Quick Results Summary")
                    
                    # Calculate efficiency metrics
                    total_board_area = sum(board.total_length * board.total_width for board in boards)
                    total_board_area_sqft = total_board_area / 1_000_000 * 10.764
                    total_waste_area = sum(board.get_remaining_area() for board in boards)
                    total_waste_area_sqft = total_waste_area / 1_000_000 * 10.764
                    waste_percentage = (total_waste_area / total_board_area * 100) if total_board_area > 0 else 0
                    avg_utilization = sum(board.get_utilization_percentage() for board in boards) / len(boards) if boards else 0
                    cost_savings = initial_cost - final_cost
                    
                    # Main metrics
                    col1, col2, col3, col4, col5 = st.columns(5)
                    with col1:
                        st.metric("Total Boards", len(boards))
                    with col2:
                        st.metric("Board Area", f"{total_board_area_sqft:.1f} sqft")
                    with col3:
                        st.metric("Waste Area", f"{total_waste_area_sqft:.1f} sqft")
                    with col4:
                        st.metric("Utilization", f"{avg_utilization:.1f}%")
                    with col5:
                        st.metric("Cost Savings", f"₹{cost_savings:.2f}")
                    
                    # Additional info
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        if unplaced_parts:
                            st.error(f"⚠️ {len(unplaced_parts)} parts could not be placed")
                        else:
                            st.success("✅ All parts successfully placed")
                    with col2:
                        if upgrade_summary:
                            st.info(f"🔄 {len(upgrade_summary)} material upgrades applied")
                        else:
                            st.info("No material upgrades needed")
                    with col3:
                        st.info(f"💰 Final cost: ₹{final_cost:.2f}")
                    
                    # Generate reports automatically if possible
                    if FULL_FEATURES:
                        with st.spinner("Generating reports..."):
                            try:
                                from report_generators import generate_cutting_layout_pdf, generate_optimized_cutlist_excel
                                
                                st.session_state.latest_pdf = generate_cutting_layout_pdf(boards, order_name="Latest_Optimization")
                                st.session_state.latest_excel = generate_optimized_cutlist_excel(
                                    boards, unplaced_parts, upgrade_summary, initial_cost, final_cost,
                                    st.session_state.core_db, st.session_state.laminate_db, order_name="Latest_Optimization"
                                )
                                st.success("📁 Reports generated successfully!")
                            except Exception as e:
                                st.warning(f"Reports generation failed: {e}")
                    
                    st.info("Go to 'Results' page to view detailed optimization results")
                    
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
        board_area = board.total_length * board.total_width / 1_000_000
        utilized_area = (board_area * board.get_utilization_percentage() / 100)
        wastage_area = board_area - utilized_area
        
        # Update summary
        summary = material_summary[material_key]
        summary['board_count'] += 1
        summary['total_board_area'] += board_area
        summary['utilized_area'] += utilized_area
        summary['wastage_area'] += wastage_area
        summary['parts_placed'] += len(board.parts_on_board)
        summary['boards'].append(board)
    
    return material_summary

def show_results_page():
    """Display optimization results and generate reports."""
    st.header("📋 Optimization Results")
    
    # Check if optimization is complete
    if not hasattr(st.session_state, 'optimization_complete') or not st.session_state.optimization_complete:
        st.warning("No optimization results available. Please run optimization first.")
        return
    
    results = st.session_state.optimization_results
    boards = results['boards']
    unplaced_parts = results['unplaced_parts']
    upgrade_summary = results['upgrade_summary']
    
    # Summary metrics
    st.subheader("📊 Summary")
    
    # Calculate comprehensive metrics
    total_board_area = sum(board.total_length * board.total_width for board in boards) / 1_000_000
    total_waste_area = sum(board.get_remaining_area() for board in boards) / 1_000_000
    avg_utilization = sum(board.get_utilization_percentage() for board in boards) / len(boards) if boards else 0
    total_parts = len(st.session_state.parts_list)
    placed_parts = total_parts - len(unplaced_parts)
    
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric("Total Boards", len(boards))
    with col2:
        st.metric("Parts Placed", f"{placed_parts}/{total_parts}")
    with col3:
        st.metric("Board Area", f"{total_board_area:.2f} m²")
    with col4:
        st.metric("Waste Area", f"{total_waste_area:.2f} m²")
    with col5:
        st.metric("Avg Utilization", f"{avg_utilization:.1f}%")
    
    # Material-wise summary
    st.subheader("📦 Material-wise Summary")
    
    material_summary = calculate_material_wise_summary(boards)
    
    for material, summary in material_summary.items():
        with st.expander(f"{material} - {summary['board_count']} boards"):
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Boards Used", summary['board_count'])
                st.metric("Parts Placed", summary['parts_placed'])
            with col2:
                st.metric("Total Area", f"{summary['total_board_area']:.2f} m²")
                st.metric("Utilized Area", f"{summary['utilized_area']:.2f} m²")
            with col3:
                st.metric("Waste Area", f"{summary['wastage_area']:.2f} m²")
                utilization = (summary['utilized_area'] / summary['total_board_area'] * 100) if summary['total_board_area'] > 0 else 0
                st.metric("Utilization", f"{utilization:.1f}%")
    
    # Board details
    st.subheader("📋 Board Details")
    
    for i, board in enumerate(boards):
        with st.expander(f"Board {i+1} - {board.material_details} ({board.get_utilization_percentage():.1f}% utilized)"):
            col1, col2 = st.columns(2)
            with col1:
                st.write(f"**Parts on board:** {len(board.parts_on_board)}")
                for part in board.parts_on_board:
                    actual_length = safe_get_part_attribute(part, 'actual_length', part.requested_length)
                    actual_width = safe_get_part_attribute(part, 'actual_width', part.requested_width)
                    rotated = safe_get_part_attribute(part, 'rotated', False)
                    rotation_info = " (rotated)" if rotated else ""
                    st.write(f"• {part.id}: {actual_length}×{actual_width}mm{rotation_info}")
            with col2:
                st.write(f"**Board size:** {board.total_length}×{board.total_width}mm")
                st.write(f"**Remaining area:** {board.get_remaining_area()/1_000_000:.2f} m²")
                st.write(f"**Material cost:** ₹{results['final_cost']/len(boards):.2f}")
    
    # Material upgrades
    if upgrade_summary:
        st.subheader("🔄 Material Upgrades")
        upgrade_data = []
        for upgrade in upgrade_summary:
            upgrade_data.append({
                "Part ID": upgrade.get('part_id', 'Unknown'),
                "Original Material": upgrade.get('original_material', 'Unknown'),
                "Upgraded To": upgrade.get('upgraded_material', 'Unknown'),
                "Cost Impact": f"₹{upgrade.get('cost_impact', 0):.2f}"
            })
        
        if upgrade_data:
            st.table(upgrade_data)
    
    # Unplaced parts
    if unplaced_parts:
        st.subheader("⚠️ Unplaced Parts")
        st.error(f"{len(unplaced_parts)} parts could not be placed:")
        unplaced_data = []
        for part in unplaced_parts:
            unplaced_data.append({
                "Part ID": part.id,
                "Dimensions": f"{part.requested_length}×{part.requested_width}mm",
                "Material": str(part.material_details),
                "Grain Sensitive": "Yes" if part.grains == 1 else "No"
            })
        
        st.table(unplaced_data)
        
        st.info("Consider using a higher-grade material or splitting large parts to resolve placement issues.")
    else:
        st.success("✅ All parts successfully placed!")
    
    # Cost analysis
    st.subheader("💰 Cost Analysis")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Initial Cost", f"₹{results['initial_cost']:.2f}")
    with col2:
        st.metric("Final Cost", f"₹{results['final_cost']:.2f}")
    with col3:
        cost_savings = results['initial_cost'] - results['final_cost']
        st.metric("Cost Savings", f"₹{cost_savings:.2f}", delta=f"{cost_savings:.2f}")
    
    # Download reports
    if FULL_FEATURES and hasattr(st.session_state, 'latest_pdf') and hasattr(st.session_state, 'latest_excel'):
        st.subheader("📥 Download Reports")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.session_state.latest_pdf:
                st.download_button(
                    "📄 Download PDF Layout",
                    st.session_state.latest_pdf,
                    "cutting_layout.pdf",
                    "application/pdf"
                )
        
        with col2:
            if st.session_state.latest_excel:
                st.download_button(
                    "📊 Download Excel Report",
                    st.session_state.latest_excel,
                    "optimization_report.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )

def create_project_zip():
    """Create a ZIP file containing all OptiWise project files."""
    zip_buffer = io.BytesIO()
    
    # List of files to include
    files_to_include = [
        'app_fixed.py',
        'data_models.py',
        'optimization_core_fixed.py',
        'optimization_global.py',
        'optimization_unified.py',
        'optimization_enhanced_global.py',
        'parsers_csv.py',
        'report_generators.py',
        'utils.py',
        'pyproject.toml'
    ]
    
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        for file_name in files_to_include:
            if os.path.exists(file_name):
                zip_file.write(file_name, file_name)
        
        # Add sample data
        sample_cutlist, sample_core, sample_laminates = create_sample_data()
        zip_file.writestr('sample_cutlist.csv', sample_cutlist)
        zip_file.writestr('sample_core_materials.csv', sample_core)
        zip_file.writestr('sample_laminates.csv', sample_laminates)
        
        # Add startup script
        startup_script = """#!/bin/bash
# OptiWise Startup Script
echo "Starting OptiWise..."
streamlit run app_fixed.py --server.port 5000
"""
        zip_file.writestr('start_optiwise.sh', startup_script)
    
    zip_buffer.seek(0)
    return zip_buffer.read()

def show_download_page():
    """Display download page for all OptiWise project files."""
    st.header("📁 Download OptiWise Files")
    st.markdown("Download all the files you need to run OptiWise on your own system")
    
    # System requirements
    st.subheader("📋 System Requirements")
    st.markdown("""
    **Python Requirements:**
    - Python 3.11 or higher
    - pip package manager
    
    **Required Libraries:**
    - streamlit
    - pandas
    - matplotlib
    - openpyxl
    
    **Installation Command:**
    ```bash
    pip install streamlit pandas matplotlib openpyxl
    ```
    """)
    
    # Create and download project package
    if st.button("📦 Create Complete Project Package"):
        with st.spinner("Creating project package..."):
            try:
                zip_data = create_project_zip()
                
                st.download_button(
                    label="📦 Download Complete OptiWise Package",
                    data=zip_data,
                    file_name="OptiWise_Complete_Package.zip",
                    mime="application/zip"
                )
                
                st.success("✅ Project package created successfully!")
                
                # Instructions
                st.subheader("📖 Installation Instructions")
                st.markdown("""
                **After downloading:**
                1. Extract the ZIP file to your desired location
                2. Open terminal/command prompt in the extracted folder
                3. Install required libraries: `pip install streamlit pandas matplotlib openpyxl`
                4. Run OptiWise: `streamlit run app_fixed.py --server.port 5000`
                5. Open your browser to `http://localhost:5000`
                """)
                
            except Exception as e:
                st.error(f"Failed to create package: {e}")
    
    # Individual file downloads
    st.subheader("📄 Individual Files")
    
    sample_cutlist, sample_core, sample_laminates = create_sample_data()
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.download_button(
            "Sample Cutlist CSV",
            sample_cutlist,
            "sample_cutlist.csv",
            "text/csv"
        )
    
    with col2:
        st.download_button(
            "Sample Core Materials CSV",
            sample_core,
            "sample_core_materials.csv",
            "text/csv"
        )
    
    with col3:
        st.download_button(
            "Sample Laminates CSV",
            sample_laminates,
            "sample_laminates.csv",
            "text/csv"
        )

def show_help_page():
    """Display help and documentation."""
    st.header("❓ Help & Documentation")
    
    st.markdown("""
    ## 🚀 Getting Started
    
    ### 1. Data Preparation
    Prepare three CSV files with your cutting data:
    - **Parts List**: Details of all parts to be cut
    - **Core Materials**: Available board materials and specifications
    - **Laminates**: Laminate pricing information
    
    ### 2. Data Input Methods
    - **Text Input**: Copy and paste data directly
    - **File Upload**: Upload CSV files
    - **Excel Converter**: Convert Excel files to OptiWise format
    
    ### 3. Optimization Strategies
    - **Fast**: Quick greedy algorithm for immediate results
    - **Balanced**: Good compromise between speed and efficiency
    - **Maximum Efficiency**: Best material utilization
    - **Mathematical**: Exact algorithms for optimal solutions
    - **TEST Algorithm**: Advanced simulated annealing
    - **Standard**: No material upgrades, exact specifications
    
    ### 4. Material Upgrading
    OptiWise can automatically upgrade parts to higher-grade materials when it:
    - Reduces total waste
    - Improves board utilization
    - Maintains cost effectiveness
    
    ## 📋 File Formats
    
    ### Parts List CSV Format
    ```
    Part ID,Length (mm),Width (mm),Quantity,Material,Grain Sensitive
    PART001,600,400,1,SF-18MR-SF,0
    PART002,800,300,1,2614 SF-18MR-2614 SF,1
    ```
    
    **Columns:**
    - **Part ID**: Unique identifier for each part
    - **Length/Width**: Dimensions in millimeters
    - **Quantity**: Number of pieces needed
    - **Material**: Material specification (Laminate-Core-Laminate format)
    - **Grain Sensitive**: 1 if part cannot be rotated, 0 if rotation allowed
    
    ### Core Materials CSV Format
    ```
    Core Name,Standard Length (mm),Standard Width (mm),Thickness (mm),Price per SqM,Grade Level
    18MR,2440,1220,18,850,1
    18BWR,2440,1220,18,950,2
    ```
    
    **Columns:**
    - **Core Name**: Material identifier
    - **Standard Length/Width**: Board dimensions
    - **Thickness**: Material thickness
    - **Price per SqM**: Cost per square meter
    - **Grade Level**: Quality level (1=basic, higher=premium)
    
    ### Laminates CSV Format
    ```
    Laminate Name,Price per SqM
    SF,120
    2614 SF,150
    ```
    
    ## 🔧 Optimization Tips
    
    ### For Best Results:
    1. **Clean Data**: Ensure all material names match between files
    2. **Proper Sequencing**: Set upgrade sequence from lowest to highest grade
    3. **Realistic Kerf**: Use actual saw blade width (typically 4.4mm)
    4. **Grain Sensitivity**: Mark parts that cannot be rotated
    
    ### Algorithm Selection:
    - **Small Jobs (< 50 parts)**: Use Fast or Balanced
    - **Medium Jobs (50-200 parts)**: Use Balanced or Maximum Efficiency
    - **Large Jobs (> 200 parts)**: Use Mathematical or TEST Algorithm
    - **Exact Specifications**: Use Standard (no upgrades)
    
    ## 🐛 Troubleshooting
    
    ### Common Issues:
    
    **Data Loading Fails:**
    - Check CSV format and column headers
    - Ensure material names are consistent across all files
    - Verify numeric values are properly formatted
    
    **Optimization Errors:**
    - Confirm all materials in parts list exist in materials database
    - Check that board dimensions can accommodate largest parts
    - Verify upgrade sequence contains valid material names
    
    **Poor Results:**
    - Try different optimization strategies
    - Adjust material upgrade sequence
    - Consider allowing part rotation (set Grain Sensitive = 0)
    - Check if parts are too large for available boards
    
    **Reports Not Generating:**
    - Ensure optimization completed successfully
    - Check that all required libraries are installed
    - Try running optimization again
    
    ### Performance Tips:
    - Use Multi-Objective Optimization for automatic strategy comparison
    - Set appropriate kerf width for your saw
    - Order upgrade sequence by increasing cost/grade
    - Consider material availability when setting upgrade options
    
    ## 📞 Support
    
    For technical support or feature requests, refer to the project documentation
    or contact your system administrator.
    """)

if __name__ == "__main__":
    setup_logging()
    main()