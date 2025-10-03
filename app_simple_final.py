"""
OptiWise - Smart Beam Saw Optimization Tool (Final Fixed Version)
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
from optimization_enhanced_global import run_enhanced_global_optimization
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

def safe_file_read(uploaded_file):
    """Safely read uploaded file content with proper encoding detection."""
    try:
        # Reset file pointer to beginning
        uploaded_file.seek(0)
        
        # Check file extension
        file_name = uploaded_file.name.lower()
        
        if file_name.endswith('.xlsx'):
            # Handle Excel files using pandas
            try:
                df = pd.read_excel(uploaded_file, engine='openpyxl')
                
                # Fix material format if this is a parts/cutlist file
                if 'Material' in df.columns:
                    # Convert underscores to hyphens in material column
                    df['Material'] = df['Material'].astype(str).str.replace('_', '-')
                
                # Convert DataFrame back to CSV format
                return df.to_csv(index=False)
            except Exception as excel_error:
                st.error(f"Excel processing failed: {excel_error}")
                return None
        
        # For CSV files or Excel fallback
        content = uploaded_file.read()
        
        # If it's already a string, return as is
        if isinstance(content, str):
            return content
        
        # Try different encodings for Windows compatibility
        encodings = ['utf-8-sig', 'utf-8', 'cp1252', 'latin-1', 'iso-8859-1']
        
        for encoding in encodings:
            try:
                decoded_content = content.decode(encoding)
                # Clean up any BOM characters
                if decoded_content.startswith('\ufeff'):
                    decoded_content = decoded_content[1:]
                return decoded_content
            except UnicodeDecodeError:
                continue
        
        # If all encodings fail, try with error handling
        return content.decode('utf-8', errors='replace')
        
    except Exception as e:
        st.error(f"Error reading file {uploaded_file.name}: {e}")
        return None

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
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as parts_file:
            parts_file.write(parts_text)
            parts_file_path = parts_file.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as core_file:
            core_file.write(core_text)
            core_file_path = core_file.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as laminate_file:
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
            for temp_path in [parts_file_path, core_file_path, laminate_file_path]:
                try:
                    os.unlink(temp_path)
                except:
                    pass
    
    except Exception as e:
        st.error(f"Error processing CSV data: {e}")
        return None, None, None, [str(e)]

def process_uploaded_files(parts_file, core_file, laminate_file):
    """Process uploaded files with improved error handling."""
    try:
        temp_files = []
        errors = []
        
        # Process each file safely with detailed error reporting
        st.info("Processing uploaded files...")
        
        # Read parts file
        st.info(f"Reading parts file: {parts_file.name}")
        parts_content = safe_file_read(parts_file)
        if parts_content is None:
            errors.append(f"Failed to read parts file: {parts_file.name}")
            return None, None, None, errors
        
        # Read core file
        st.info(f"Reading core materials file: {core_file.name}")
        core_content = safe_file_read(core_file)
        if core_content is None:
            errors.append(f"Failed to read core materials file: {core_file.name}")
            return None, None, None, errors
        
        # Read laminate file
        st.info(f"Reading laminates file: {laminate_file.name}")
        laminate_content = safe_file_read(laminate_file)
        if laminate_content is None:
            errors.append(f"Failed to read laminates file: {laminate_file.name}")
            return None, None, None, errors
        
        # Create temporary CSV files
        st.info("Creating temporary files for processing...")
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as tmp_parts:
            tmp_parts.write(parts_content)
            temp_files.append(tmp_parts.name)
            parts_path = tmp_parts.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as tmp_core:
            tmp_core.write(core_content)
            temp_files.append(tmp_core.name)
            core_path = tmp_core.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as tmp_laminate:
            tmp_laminate.write(laminate_content)
            temp_files.append(tmp_laminate.name)
            laminate_path = tmp_laminate.name
        
        try:
            # Load data using parsers with detailed error reporting
            st.info("Loading and parsing data...")
            
            try:
                parts_list = load_parts_data(parts_path)
                st.success(f"Loaded {len(parts_list)} parts successfully")
            except Exception as e:
                errors.append(f"Error loading parts data: {str(e)}")
                return None, None, None, errors
            
            try:
                core_db = load_core_materials_config(core_path)
                st.success(f"Loaded {len(core_db)} core materials successfully")
            except Exception as e:
                errors.append(f"Error loading core materials: {str(e)}")
                return None, None, None, errors
            
            try:
                laminate_db = load_laminates_config(laminate_path)
                st.success(f"Loaded {len(laminate_db)} laminates successfully")
            except Exception as e:
                errors.append(f"Error loading laminates: {str(e)}")
                return None, None, None, errors
            
            # Validate data
            st.info("Validating data consistency...")
            validation_errors = validate_data_consistency(parts_list, core_db, laminate_db)
            
            if validation_errors:
                st.warning(f"Found {len(validation_errors)} validation warnings")
            else:
                st.success("Data validation completed successfully")
            
            return parts_list, core_db, laminate_db, validation_errors
            
        finally:
            # Clean up temporary files
            for temp_file in temp_files:
                try:
                    os.unlink(temp_file)
                except:
                    pass
                    
    except Exception as e:
        st.error(f"Critical error in file processing: {str(e)}")
        return None, None, None, [f"Error processing uploaded files: {str(e)}"]

def safe_get_part_attribute(part, attribute, default=None):
    """Safely get attribute from part object."""
    try:
        return getattr(part, attribute, default)
    except:
        return default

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
    
    # Sidebar for navigation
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
    
    tab1, tab2, tab3, tab4 = st.tabs(["CSV Text Input", "File Upload", "Excel Converter", "Data Preview"])
    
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
        
        st.markdown("**Windows Excel File Tips:**")
        st.info("""
        - Use Excel sample files provided in the download package
        - Ensure column headers match exactly: "Part ID", "Length (mm)", "Width (mm)", "Quantity", "Material", "Grain Sensitive"
        - Save Excel files in .xlsx format (not .xls)
        - If Excel upload fails, save as CSV and try File Upload again
        """)
        
        if st.button("Load Files", type="primary"):
            if parts_file and core_file and laminate_file:
                with st.spinner("Processing uploaded files..."):
                    parts_list, core_db, laminate_db, validation_errors = process_uploaded_files(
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
                            
                        # Display comprehensive summary metrics
                        col1, col2, col3 = st.columns(3)
                        with col1:
                            st.metric("Parts Loaded", len(parts_list))
                        with col2:
                            st.metric("Core Materials", len(core_db))
                        with col3:
                            st.metric("Laminates", len(laminate_db))
                        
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
                        # Don't automatically rerun to keep summary visible
                    else:
                        st.error("Failed to process uploaded files. Try using the sample Excel files from the download package or save your files as CSV format.")
            else:
                st.error("Please upload all three required files.")
    
    with tab3:
        st.subheader("Excel File Converter")
        st.markdown("Upload your Excel files and convert them to the correct format for OptiWise.")
        
        st.info("""
        **For your NP files:**
        1. Upload each Excel file below
        2. The converter will read and format the data correctly
        3. Column headers will be automatically mapped
        4. Data will be loaded directly into OptiWise
        """)
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            cutlist_excel = st.file_uploader(
                "Cutlist NP.xlsx",
                type=['xlsx'],
                help="Upload your cutlist Excel file",
                key="cutlist_excel"
            )
        
        with col2:
            core_excel = st.file_uploader(
                "Core Materials NP.xlsx", 
                type=['xlsx'],
                help="Upload your core materials Excel file",
                key="core_excel"
            )
        
        with col3:
            laminate_excel = st.file_uploader(
                "Laminate NP.xlsx",
                type=['xlsx'], 
                help="Upload your laminates Excel file",
                key="laminate_excel"
            )
        
        if st.button("Convert and Load Excel Files", type="primary"):
            if cutlist_excel and core_excel and laminate_excel:
                with st.spinner("Converting Excel files to OptiWise format..."):
                    try:
                        # Read Excel files directly with pandas
                        cutlist_df = pd.read_excel(cutlist_excel, engine='openpyxl')
                        core_df = pd.read_excel(core_excel, engine='openpyxl')
                        laminate_df = pd.read_excel(laminate_excel, engine='openpyxl')
                        
                        # Apply automatic column mapping for common variations
                        cutlist_mapping = {
                            'Part ID': 'Part ID',
                            'PartID': 'Part ID',
                            'ID': 'Part ID',
                            'Length': 'Length (mm)',
                            'Length (mm)': 'Length (mm)',
                            'Width': 'Width (mm)', 
                            'Width (mm)': 'Width (mm)',
                            'Qty': 'Quantity',
                            'Quantity': 'Quantity',
                            'Material': 'Material',
                            'Material Type': 'Material',
                            'Grain': 'Grain Sensitive',
                            'Grains': 'Grain Sensitive',
                            'Grain Sensitive': 'Grain Sensitive'
                        }
                        
                        core_mapping = {
                            'Core Name': 'Core Name',
                            'Name': 'Core Name',
                            'Material': 'Core Name',
                            'Standard Length': 'Standard Length (mm)',
                            'Standard Length (mm)': 'Standard Length (mm)',
                            'Length': 'Standard Length (mm)',
                            'Standard Width': 'Standard Width (mm)',
                            'Standard Width (mm)': 'Standard Width (mm)',
                            'Width': 'Standard Width (mm)',
                            'Thickness': 'Thickness (mm)',
                            'Thickness (mm)': 'Thickness (mm)',
                            'Price': 'Price per SqM',
                            'Price per SqM': 'Price per SqM',
                            'Grade': 'Grade Level',
                            'Grade Level': 'Grade Level'
                        }
                        
                        laminate_mapping = {
                            'Laminate Name': 'Laminate Name',
                            'Name': 'Laminate Name',
                            'Laminate': 'Laminate Name',
                            'Price': 'Price per SqM',
                            'Price per SqM': 'Price per SqM'
                        }
                        
                        # Apply mappings
                        for old_col, new_col in cutlist_mapping.items():
                            if old_col in cutlist_df.columns:
                                cutlist_df = cutlist_df.rename(columns={old_col: new_col})
                        
                        for old_col, new_col in core_mapping.items():
                            if old_col in core_df.columns:
                                core_df = core_df.rename(columns={old_col: new_col})
                        
                        for old_col, new_col in laminate_mapping.items():
                            if old_col in laminate_df.columns:
                                laminate_df = laminate_df.rename(columns={old_col: new_col})
                        
                        # Convert to CSV format and process
                        cutlist_csv = cutlist_df.to_csv(index=False)
                        core_csv = core_df.to_csv(index=False)
                        laminate_csv = laminate_df.to_csv(index=False)
                        
                        # Process the converted data
                        parts_list, core_db, laminate_db, validation_errors = process_csv_data(
                            cutlist_csv, core_csv, laminate_csv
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
                                st.success("✅ Excel files converted and processed successfully!")
                                
                            # Display comprehensive summary
                            col1, col2, col3 = st.columns(3)
                            with col1:
                                st.metric("Parts Loaded", len(parts_list))
                            with col2:
                                st.metric("Core Materials", len(core_db))
                            with col3:
                                st.metric("Laminates", len(laminate_db))
                            
                            # Material summary
                            material_counts = {}
                            for part in parts_list:
                                material_key = str(part.material_details)
                                material_counts[material_key] = material_counts.get(material_key, 0) + 1
                            
                            with st.expander("Material Distribution"):
                                for material, count in sorted(material_counts.items()):
                                    st.write(f"• {material}: {count} parts")
                            
                            st.success(f"Successfully loaded {len(parts_list)} parts, {len(core_db)} core materials, {len(laminate_db)} laminates")
                            
                            # Show column mappings applied
                            with st.expander("Column Mappings Applied"):
                                st.markdown("**Cutlist columns found:**")
                                st.write(list(cutlist_df.columns))
                                st.markdown("**Core materials columns found:**")
                                st.write(list(core_df.columns))
                                st.markdown("**Laminates columns found:**")
                                st.write(list(laminate_df.columns))
                            
                            st.rerun()
                        else:
                            st.error("Failed to process converted Excel data. Check column headers match expected format.")
                            
                    except Exception as e:
                        st.error(f"Error converting Excel files: {e}")
                        st.markdown("**Troubleshooting tips:**")
                        st.markdown("- Ensure files are in .xlsx format")
                        st.markdown("- Check that column headers are in the first row")
                        st.markdown("- Verify data contains no merged cells")
            else:
                st.error("Please upload all three Excel files.")
    
    with tab4:
        show_data_preview()

def show_data_preview():
    """Display preview of loaded data with safe attribute access."""
    
    if not hasattr(st.session_state, 'data_loaded') or not st.session_state.data_loaded:
        st.info("No data loaded. Please load data using the input methods above.")
        return
    
    st.subheader("Loaded Data Preview")
    
    tab1, tab2, tab3 = st.tabs(["Parts", "Core Materials", "Laminates"])
    
    with tab1:
        if hasattr(st.session_state, 'parts_list') and st.session_state.parts_list:
            parts_data = []
            for i, part in enumerate(st.session_state.parts_list):
                try:
                    # Safe attribute access
                    part_id = safe_get_part_attribute(part, 'part_id', f'Part_{i+1}')
                    length = safe_get_part_attribute(part, 'requested_length', 0)
                    width = safe_get_part_attribute(part, 'requested_width', 0)
                    quantity = safe_get_part_attribute(part, 'quantity', 1)
                    material_details = safe_get_part_attribute(part, 'material_details', None)
                    grains = safe_get_part_attribute(part, 'grains', 0)
                    
                    # Convert material details to string safely
                    material_str = str(material_details) if material_details else 'Unknown'
                    
                    parts_data.append({
                        'Part ID': part_id,
                        'Length (mm)': length,
                        'Width (mm)': width,
                        'Quantity': quantity,
                        'Material': material_str,
                        'Grain Sensitive': "Yes" if grains == 1 else "No",
                        'Area (m²)': f"{(length * width) / 1_000_000:.3f}" if length and width else "0.000"
                    })
                except Exception as e:
                    st.warning(f"Error processing part {i+1}: {e}")
                    continue
            
            if parts_data:
                st.dataframe(pd.DataFrame(parts_data), use_container_width=True)
            else:
                st.error("No valid parts data found")
    
    with tab2:
        if hasattr(st.session_state, 'core_db') and st.session_state.core_db:
            core_data = []
            for name, details in st.session_state.core_db.items():
                try:
                    core_data.append({
                        'Core Name': name,
                        'Price per SqM': format_currency(details.get('price_per_sqm', 0)),
                        'Standard Size (mm)': f"{details.get('standard_length', 0)}×{details.get('standard_width', 0)}",
                        'Grade Level': details.get('grade_level', 0)
                    })
                except Exception as e:
                    st.warning(f"Error processing core material {name}: {e}")
                    continue
            
            if core_data:
                st.dataframe(pd.DataFrame(core_data), use_container_width=True)
    
    with tab3:
        if hasattr(st.session_state, 'laminate_db') and st.session_state.laminate_db:
            laminate_data = []
            for name, price in st.session_state.laminate_db.items():
                try:
                    laminate_data.append({
                        'Name': name,
                        'Price per SqM': format_currency(price if isinstance(price, (int, float)) else 0)
                    })
                except Exception as e:
                    st.warning(f"Error processing laminate {name}: {e}")
                    continue
            
            if laminate_data:
                st.dataframe(pd.DataFrame(laminate_data), use_container_width=True)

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
    
    # Store order name in session state
    if order_name:
        st.session_state.order_name = order_name
    elif not hasattr(st.session_state, 'order_name'):
        st.session_state.order_name = ""
    
    st.markdown("---")
    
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
        
        # Get selected algorithm type first to determine if upgrade sequence is needed
        algorithm_type = st.selectbox(
            "Optimization Strategy",
            [
                ("fast", "⚡ Fast - Quick greedy algorithm"),
                ("balanced", "⚖️ Balanced - Speed vs efficiency balance"),
                ("maximum_efficiency", "🎯 Maximum Efficiency - Best material utilization"),
                ("mathematical", "🔬 Mathematical - Exact algorithms for optimal solutions"),
                ("test_algorithm", "🧪 TEST Algorithm - Advanced Simulated Annealing (No Upgrades)"),
                ("no_upgrade", "📋 Standard - No Upgradation - Use exact material specifications")
            ],
            format_func=lambda x: x[1],
            index=1,  # Default to balanced
            help="Choose optimization approach: Fast for quick results, Balanced for good compromise, Maximum Efficiency for best material usage, Mathematical for optimal solutions, TEST Algorithm for advanced consolidation research, Standard for no material upgrades"
        )
        
        # Show upgrade sequence only for algorithms that use it
        show_upgrade_sequence = algorithm_type[0] not in ["mathematical", "no_upgrade", "test_algorithm"]
        
        if show_upgrade_sequence:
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
        else:
            # For algorithms that don't use upgrade sequences
            upgrade_sequence = ""
            is_valid = True
            cleaned_sequence = ""
            if algorithm_type[0] == "no_upgrade":
                st.info("📋 Standard mode uses exact material specifications without upgrades.")
            elif algorithm_type[0] == "test_algorithm":
                st.info("🧪 TEST Algorithm uses advanced Simulated Annealing with strip-based consolidation and ghost buffer management - no material upgrades.")
            else:
                st.info("🔬 Mathematical optimization automatically determines optimal material combinations.")
    
    with col2:
        st.subheader("Optimization Parameters")
        
        # Multi-objective optimization option
        multi_objective = st.checkbox(
            "Multi-Objective Optimization",
            value=False,
            help="Compare multiple strategies and automatically select the best overall solution considering board count, waste, cost, and complexity"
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
                # Get selected strategy
                strategy_key = algorithm_type[0]  # Extract strategy key from tuple
                
                # Import and run unified optimization
                from optimization_unified import run_unified_optimization
                
                # Prepare upgrade sequence based on algorithm type
                if algorithm_type[0] == "no_upgrade":
                    final_upgrade_sequence = ""
                else:
                    final_upgrade_sequence = cleaned_sequence
                
                # Run optimization with selected strategy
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
                
                # Display results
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
                
                # Generate reports automatically and update downloads
                with st.spinner("Generating reports and updating downloads..."):
                    # Generate latest reports
                    from report_generators import generate_cutting_layout_pdf, generate_optimized_cutlist_excel
                    
                    # Update session state with latest files for downloads
                    st.session_state.latest_pdf = generate_cutting_layout_pdf(boards, order_name="Latest_Optimization")
                    st.session_state.latest_excel = generate_optimized_cutlist_excel(
                        boards, unplaced_parts, upgrade_summary, initial_cost, final_cost,
                        st.session_state.core_db, st.session_state.laminate_db, order_name="Latest_Optimization"
                    )
                
                st.success("📁 Reports generated and download files updated!")
                
                # Don't automatically rerun to keep optimization summary visible
                    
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
        summary['parts_placed'] += len(board.parts_on_board)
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
        
        # Core Material Summary
        st.subheader("Core Material Summary")
        from report_generators import calculate_core_material_summary
        core_summary = calculate_core_material_summary(boards, st.session_state.core_db)
        
        if core_summary:
            core_display_data = []
            for item in core_summary:
                core_display_data.append({
                    'Core Material': item['core_material'],
                    'Board Count': item['board_count'],
                    'Standard Area (sqft)': f"{item['total_standard_area_sqft']:.2f}",
                    'Utilized Area (sqft)': f"{item['total_utilized_area_sqft']:.2f}",
                    'Wastage Area (sqft)': f"{item['wastage_area_sqft']:.2f}",
                    'Utilization %': f"{item['utilization_percentage']:.1f}%",
                    'Wastage %': f"{item['wastage_percentage']:.1f}%",
                    'Unit Price (₹/sqft)': f"₹{item['unit_price_per_sqft']:.2f}",
                    'Total Cost (₹)': f"₹{item['total_cost']:.2f}"
                })
            st.dataframe(pd.DataFrame(core_display_data), use_container_width=True)
        else:
            st.info("No core material data available.")
        
        # Laminate Type Summary
        st.subheader("Laminate Type Summary")
        from report_generators import calculate_laminate_type_summary
        laminate_summary = calculate_laminate_type_summary(boards, st.session_state.laminate_db)
        
        if laminate_summary:
            laminate_display_data = []
            for item in laminate_summary:
                laminate_display_data.append({
                    'Laminate Type': item['laminate_type'],
                    'Laminate Count': item['laminate_count'],
                    'Standard Area (sqft)': f"{item['total_standard_area_sqft']:.2f}",
                    'Utilized Area (sqft)': f"{item['total_utilized_area_sqft']:.2f}",
                    'Wastage Area (sqft)': f"{item['wastage_area_sqft']:.2f}",
                    'Utilization %': f"{item['utilization_percentage']:.1f}%",
                    'Wastage %': f"{item['wastage_percentage']:.1f}%",
                    'Unit Price (₹/sqft)': f"₹{item['unit_price_per_sqft']:.2f}",
                    'Total Cost (₹)': f"₹{item['total_cost']:.2f}"
                })
            st.dataframe(pd.DataFrame(laminate_display_data), use_container_width=True)
        else:
            st.info("No laminate data available.")
    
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
                st.markdown(f"Parts Placed: {len(board.parts_on_board)}")
            
            with col2:
                if board.parts_on_board:
                    parts_data = []
                    for part in board.parts_on_board:
                        parts_data.append({
                            'Part ID': safe_get_part_attribute(part, 'part_id', 'Unknown'),
                            'Size': f"{safe_get_part_attribute(part, 'requested_length', 0)}×{safe_get_part_attribute(part, 'requested_width', 0)}",
                            'Position': f"({safe_get_part_attribute(part, 'x_position', 0)}, {safe_get_part_attribute(part, 'y_position', 0)})",
                            'Rotated': "Yes" if safe_get_part_attribute(part, 'rotated', False) else "No"
                        })
                    
                    st.dataframe(pd.DataFrame(parts_data), use_container_width=True)
    
    with tab3:
        st.subheader("Generate Reports")
        
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("📄 Generate Excel Report", type="primary"):
                try:
                    # Get order name from session state
                    order_name = getattr(st.session_state, 'order_name', '')
                    
                    excel_buffer = generate_optimized_cutlist_excel(
                        boards, unplaced_parts, upgrade_summary, 
                        initial_cost, final_cost, 
                        st.session_state.core_db, st.session_state.laminate_db,
                        order_name=order_name
                    )
                    
                    # Create meaningful file name
                    if order_name:
                        file_name = f"{order_name}_OptiWise_Report.xlsx"
                    else:
                        file_name = "OptiWise_Optimization_Report.xlsx"
                    
                    # Safe handling of buffer data
                    if hasattr(excel_buffer, 'getvalue'):
                        excel_data = excel_buffer.getvalue()
                    else:
                        excel_data = excel_buffer
                    
                    st.download_button(
                        label="📥 Download Excel Report",
                        data=excel_data,
                        file_name=file_name,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )
                    st.success("Excel report generated successfully!")
                    
                except Exception as e:
                    st.error(f"Error generating Excel report: {e}")
        
        with col2:
            if st.button("📋 Generate PDF Layouts"):
                try:
                    # Get order name from session state
                    order_name = getattr(st.session_state, 'order_name', '')
                    
                    pdf_buffer = generate_cutting_layout_pdf(boards, order_name=order_name)
                    
                    # Create meaningful file name
                    if order_name:
                        pdf_file_name = f"{order_name}_Cutting_Layouts.pdf"
                    else:
                        pdf_file_name = "OptiWise_Cutting_Layouts.pdf"
                    
                    # Safe handling of buffer data
                    if hasattr(pdf_buffer, 'getvalue'):
                        pdf_data = pdf_buffer.getvalue()
                    else:
                        pdf_data = pdf_buffer
                    
                    st.download_button(
                        label="📥 Download PDF Layouts",
                        data=pdf_data,
                        file_name=pdf_file_name,
                        mime="application/pdf"
                    )
                    st.success("PDF layouts generated successfully!")
                    
                except Exception as e:
                    st.error(f"Error generating PDF layouts: {e}")
    
    with tab4:
        st.subheader("Material Upgrades Applied")
        
        if upgrade_summary:
            upgrade_data = []
            
            # Handle different upgrade_summary formats
            if isinstance(upgrade_summary, dict):
                # Enhanced optimization format
                upgrades_by_material = upgrade_summary.get('upgrades_by_material', {})
                for upgrade_path, count in upgrades_by_material.items():
                    if ' -> ' in upgrade_path:
                        original, upgraded = upgrade_path.split(' -> ', 1)
                        upgrade_data.append({
                            'Original Material': original,
                            'Upgraded To': upgraded,
                            'Parts Count': count
                        })
            else:
                # Standard optimization format (list of tuples)
                try:
                    for item in upgrade_summary:
                        if len(item) >= 3:
                            original_material, upgraded_material, count = item[:3]
                            upgrade_data.append({
                                'Original Material': original_material,
                                'Upgraded To': upgraded_material,
                                'Parts Count': count
                            })
                except (ValueError, TypeError):
                    st.warning("Upgrade summary format not recognized")
            
            if upgrade_data:
                st.dataframe(pd.DataFrame(upgrade_data), use_container_width=True)
            else:
                st.info("No material upgrades were applied during optimization")
        else:
            st.info("No material upgrades were applied during optimization.")

def create_project_zip():
    """Create a ZIP file containing all OptiWise project files."""
    zip_buffer = io.BytesIO()
    
    # List of all required files
    project_files = [
        "app_simple_final.py",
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
        "Sample_Parts.xlsx",
        "Sample_Core_Materials.xlsx",
        "Sample_Laminates.xlsx",
        "windows_installation_guide.md"
    ]
    
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        for file_name in project_files:
            if os.path.exists(file_name):
                zip_file.write(file_name, file_name)
        
        # Add installation instructions as README
        readme_content = """# OptiWise - Smart Beam Saw Optimization Tool

## Quick Installation (FINAL VERSION)

1. Extract all files to a directory (e.g., C:\\OptiWise)
2. Install Python dependencies:
   pip install streamlit pandas matplotlib openpyxl
3. Run the application:
   streamlit run app_simple_final.py --server.port 5000

## Files Included

- app_simple_final.py - Main application (FINAL FIXED VERSION)
- data_models.py - Core data structures
- optimization_core_fixed.py - Standard optimization algorithm
- optimization_global.py - Global optimization algorithm  
- parsers_csv.py - Data import/export
- report_generators.py - PDF and Excel report generation
- utils.py - Utility functions
- sample_*.csv - Example data files
- windows_installation_guide.md - Detailed setup guide

## What's Fixed in Final Version

- Improved file upload error handling
- Better encoding detection for CSV/Excel files
- Safe attribute access for all data objects
- Fixed Excel processing errors
- Enhanced error messages and validation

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
    st.subheader("🎯 Complete Package Download (FINAL VERSION)")
    st.markdown("**Latest Fixed Version**: Download all files with Excel processing errors resolved.")
    
    col1, col2 = st.columns([1, 2])
    with col1:
        if st.button("📦 Download All Files (ZIP)", type="primary"):
            with st.spinner("Creating ZIP package..."):
                zip_buffer = create_project_zip()
                
                st.download_button(
                    label="📥 Download OptiWise Complete Package (FINAL)",
                    data=zip_buffer.getvalue(),
                    file_name="OptiWise_Final_Package.zip",
                    mime="application/zip"
                )
                st.success("ZIP package created successfully!")
    
    with col2:
        st.info("""
        **ZIP Package includes:**
        - Main application (FINAL FIXED version)
        - All optimization algorithms
        - Sample data files
        - Installation guide
        - README with setup instructions
        
        **What's Fixed:**
        - Excel file processing errors resolved
        - Better encoding detection
        - Safe attribute access throughout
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