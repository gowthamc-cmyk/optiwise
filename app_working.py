"""
OptiWise - Smart Beam Saw Optimization Tool (Working Version)
Streamlit web application for 2D guillotine cutting optimization with material upgrading.
"""

import streamlit as st
import io
import os
import tempfile
import zipfile
from typing import Dict, List, Tuple, Optional
import logging

# Try importing pandas without numpy first to avoid conflicts
try:
    import pandas as pd
except ImportError as e:
    st.error(f"Failed to import pandas: {e}")
    st.stop()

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

def safe_file_read(uploaded_file):
    """Safely read uploaded file content with proper encoding detection."""
    try:
        # Try to read as string first
        if hasattr(uploaded_file, 'read'):
            content = uploaded_file.read()
            if isinstance(content, bytes):
                # Try different encodings
                for encoding in ['utf-8', 'latin-1', 'cp1252']:
                    try:
                        return content.decode(encoding)
                    except UnicodeDecodeError:
                        continue
                # If all encodings fail, use utf-8 with error handling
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
            # Check if line contains tabs
            if '\t' in line:
                # Convert tabs to commas
                normalized_line = line.replace('\t', ',')
            else:
                normalized_line = line
            normalized_lines.append(normalized_line)
        
        return '\n'.join(normalized_lines)
    
    try:
        # Normalize CSV formats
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
        
        # Load data using existing functions
        parts_list = load_parts_data(parts_file_path)
        core_db = load_core_materials_config(core_file_path)
        laminate_db = load_laminates_config(laminate_file_path)
        
        # Validate data consistency
        is_valid, error_messages = validate_data_consistency(parts_list, core_db, laminate_db)
        
        # Clean up temporary files
        os.unlink(parts_file_path)
        os.unlink(core_file_path)
        os.unlink(laminate_file_path)
        
        if is_valid:
            return parts_list, core_db, laminate_db, True, []
        else:
            return [], {}, {}, False, error_messages
            
    except Exception as e:
        return [], {}, {}, False, [f"Error processing CSV data: {str(e)}"]

def main():
    """Main application function."""
    st.title("⚡ OptiWise - Smart Beam Saw Optimization")
    st.markdown("**Intelligent 2D Cutting Optimization with Material Upgrading**")
    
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
        
        - **Multi-Algorithm Optimization**: Choose from Fast, Balanced, Maximum Efficiency, or Mathematical approaches
        - **Material Upgrading**: Automatically upgrade to higher-grade materials when it reduces waste
        - **Guillotine Cutting**: Respects real-world beam saw constraints
        - **Grain Sensitivity**: Handles parts that cannot be rotated
        - **Professional Reports**: PDF cutting layouts and Excel optimization reports
        """)
    
    with col2:
        st.info("""
        **Quick Start:**
        
        1. Go to 📊 **Data Input**
        2. Upload your files or use samples
        3. Navigate to ⚙️ **Optimization**
        4. Run optimization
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
    tab1, tab2 = st.tabs(["📋 Text Input", "📎 File Upload"])
    
    with tab1:
        st.subheader("Paste Your Data")
        st.markdown("Copy and paste your data directly. Supports both comma and tab-separated formats.")
        
        # Get sample data for placeholders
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
                        # Store data in session state
                        st.session_state.parts_list = parts_list
                        st.session_state.core_db = core_db
                        st.session_state.laminate_db = laminate_db
                        st.session_state.data_loaded = True
                        
                        st.success(f"✅ Successfully loaded {len(parts_list)} parts, {len(core_db)} core materials, {len(laminate_db)} laminates")
                        st.rerun()
                    else:
                        st.error("❌ Data processing failed:")
                        for error in error_messages:
                            st.error(f"• {error}")
            else:
                st.error("Please provide all three data sets")
    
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
                    try:
                        # Read file contents
                        parts_content = safe_file_read(parts_file)
                        core_content = safe_file_read(core_file)
                        laminate_content = safe_file_read(laminate_file)
                        
                        if parts_content and core_content and laminate_content:
                            # Process the data
                            parts_list, core_db, laminate_db, success, error_messages = process_csv_data(
                                parts_content, core_content, laminate_content
                            )
                            
                            if success:
                                # Store data in session state
                                st.session_state.parts_list = parts_list
                                st.session_state.core_db = core_db
                                st.session_state.laminate_db = laminate_db
                                st.session_state.data_loaded = True
                                
                                st.success(f"✅ Successfully loaded {len(parts_list)} parts, {len(core_db)} core materials, {len(laminate_db)} laminates")
                                st.rerun()
                            else:
                                st.error("❌ Data processing failed:")
                                for error in error_messages:
                                    st.error(f"• {error}")
                        else:
                            st.error("Failed to read uploaded files")
                    except Exception as e:
                        st.error(f"Error processing files: {e}")
            else:
                st.error("Please upload all three required files")
    
    # Display data preview if loaded
    if hasattr(st.session_state, 'data_loaded') and st.session_state.data_loaded:
        show_data_preview()

def show_data_preview():
    """Display preview of loaded data with safe attribute access."""
    st.markdown("---")
    st.subheader("📋 Data Preview")
    
    # Quick summary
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
            # Create a simple table view
            preview_data = []
            for i, part in enumerate(parts_list[:10]):  # Show first 10 parts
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
    
    # Optimization settings
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("Algorithm Selection")
        
        algorithm_type = st.selectbox(
            "Optimization Strategy",
            [
                ("fast", "⚡ Fast - Quick greedy algorithm"),
                ("balanced", "⚖️ Balanced - Speed vs efficiency balance"),
                ("maximum_efficiency", "🎯 Maximum Efficiency - Best material utilization"),
                ("mathematical", "🔬 Mathematical - Exact algorithms for optimal solutions")
            ],
            format_func=lambda x: x[1],
            index=1,  # Default to balanced
            help="Choose optimization approach based on your needs"
        )
        
        # Material upgrade settings
        available_cores = get_material_options(st.session_state.core_db)
        upgrade_sequence = st.text_input(
            "Upgrade Sequence (comma-separated)",
            value=", ".join(available_cores),
            help="Enter core material names in order of preference for upgrades"
        )
        
        # Validate upgrade sequence
        is_valid, error_msg, cleaned_sequence = validate_upgrade_sequence(upgrade_sequence, st.session_state.core_db)
        
        if not is_valid:
            st.error(f"Invalid upgrade sequence: {error_msg}")
        else:
            st.success(f"Valid upgrade sequence: {cleaned_sequence}")
    
    with col2:
        st.subheader("Parameters")
        
        kerf = st.number_input(
            "Kerf Width (mm)",
            min_value=0.0,
            max_value=10.0,
            value=4.4,
            step=0.1,
            help="Saw blade width for cutting calculations"
        )
        
        multi_objective = st.checkbox(
            "Multi-Objective Optimization",
            value=False,
            help="Compare multiple strategies automatically"
        )
    
    # Run optimization
    st.markdown("---")
    
    if st.button("🚀 Run Optimization", type="primary", disabled=not is_valid):
        if is_valid:
            try:
                with st.spinner("Running optimization..."):
                    strategy_key = algorithm_type[0]
                    
                    # Run optimization
                    boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = run_unified_optimization(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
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
                    
                    st.success(f"✅ Optimization complete!")
                    
                    # Quick summary
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Boards Used", len(boards))
                    with col2:
                        st.metric("Parts Placed", len(st.session_state.parts_list) - len(unplaced_parts))
                    with col3:
                        st.metric("Final Cost", f"₹{final_cost:.2f}")
                    
                    st.info("Go to the 'Results' page to view detailed optimization results")
                    
            except Exception as e:
                st.error(f"Optimization failed: {e}")
                logging.error(f"Optimization error: {e}")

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
    
    # Summary metrics
    st.subheader("📊 Summary")
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Boards", len(boards))
    with col2:
        st.metric("Parts Placed", len(st.session_state.parts_list) - len(unplaced_parts))
    with col3:
        total_waste = sum(board.get_remaining_area() for board in boards) / 1_000_000
        st.metric("Waste Area", f"{total_waste:.2f} m²")
    with col4:
        avg_utilization = sum(board.get_utilization_percentage() for board in boards) / len(boards) if boards else 0
        st.metric("Avg Utilization", f"{avg_utilization:.1f}%")
    
    # Board details
    st.subheader("📦 Board Details")
    
    for i, board in enumerate(boards):
        with st.expander(f"Board {i+1} - {board.material_details} ({board.get_utilization_percentage():.1f}% utilized)"):
            col1, col2 = st.columns(2)
            with col1:
                st.write(f"**Parts on board:** {len(board.parts_on_board)}")
                for part in board.parts_on_board:
                    st.write(f"• {part.id}: {part.requested_length}×{part.requested_width}mm")
            with col2:
                st.write(f"**Board size:** {board.total_length}×{board.total_width}mm")
                st.write(f"**Remaining area:** {board.get_remaining_area()/1_000_000:.2f} m²")
    
    # Unplaced parts
    if unplaced_parts:
        st.subheader("⚠️ Unplaced Parts")
        st.error(f"{len(unplaced_parts)} parts could not be placed:")
        for part in unplaced_parts:
            st.write(f"• {part.id}: {part.requested_length}×{part.requested_width}mm - {part.material_details}")

def show_download_page():
    """Display download page for all OptiWise project files."""
    st.header("📁 Download OptiWise Files")
    st.markdown("Download all the files you need to run OptiWise on your own system")
    
    # Create project zip with all files
    if st.button("📦 Create Complete Project Package"):
        with st.spinner("Creating project package..."):
            zip_buffer = create_project_zip()
            
            st.download_button(
                label="📦 Download Complete OptiWise Package",
                data=zip_buffer,
                file_name="OptiWise_Complete_Package.zip",
                mime="application/zip"
            )
            
            st.success("✅ Project package created successfully!")

def create_project_zip():
    """Create a ZIP file containing all OptiWise project files."""
    zip_buffer = io.BytesIO()
    
    # List of files to include
    files_to_include = [
        'app_working.py',
        'data_models.py',
        'optimization_core_fixed.py',
        'optimization_global.py',
        'optimization_unified.py',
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
    
    zip_buffer.seek(0)
    return zip_buffer.read()

def show_help_page():
    """Display help and documentation."""
    st.header("❓ Help & Documentation")
    
    st.markdown("""
    ## 🚀 Getting Started
    
    ### 1. Data Preparation
    - Prepare three CSV files: Parts List, Core Materials, and Laminates
    - Use the sample data as a template for the correct format
    
    ### 2. Data Input
    - Go to the "Data Input" page
    - Either paste your data directly or upload CSV files
    - Verify the data preview looks correct
    
    ### 3. Optimization
    - Choose your optimization strategy
    - Set material upgrade sequence
    - Adjust parameters like kerf width
    - Run the optimization
    
    ### 4. Results
    - Review the optimization results
    - Check board utilization and waste
    - Download reports if needed
    
    ## 📋 File Formats
    
    ### Parts List CSV
    ```
    Part ID,Length (mm),Width (mm),Quantity,Material,Grain Sensitive
    PART001,600,400,1,SF-18MR-SF,0
    ```
    
    ### Core Materials CSV
    ```
    Core Name,Standard Length (mm),Standard Width (mm),Thickness (mm),Price per SqM,Grade Level
    18MR,2440,1220,18,850,1
    ```
    
    ### Laminates CSV
    ```
    Laminate Name,Price per SqM
    SF,120
    ```
    
    ## 🔧 Troubleshooting
    
    - **Data not loading**: Check CSV format and ensure all required columns are present
    - **Optimization fails**: Verify material names match between files
    - **Poor results**: Try different optimization strategies or adjust upgrade sequence
    """)

if __name__ == "__main__":
    setup_logging()
    main()