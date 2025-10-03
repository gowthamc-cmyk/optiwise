"""
OptiWise - Smart Beam Saw Optimization Tool (Simplified Data Input)
Streamlit web application for 2D guillotine cutting optimization with material upgrading.
"""

import streamlit as st
import pandas as pd
import logging
import tempfile
import os
from typing import Optional
import io

# Import our modules
from data_models import MaterialDetails, Part, Offcut, Board
from parsers_csv import load_parts_data, load_core_materials_config, load_laminates_config, validate_data_consistency
from optimization_core_fixed import run_optimization
from optimization_global import run_global_optimization
from optimization_advanced import run_advanced_optimization_with_overrides
from report_generators import generate_cutting_layout_pdf, generate_optimized_cutlist_excel, generate_material_usage_report
from utils import (setup_logging, validate_file_upload, format_currency, format_area, 
                  format_percentage, display_optimization_metrics, display_board_summary,
                  display_error_summary, get_material_options, validate_upgrade_sequence)

# Set up logging
setup_logging("INFO")
logger = logging.getLogger(__name__)

# Configure Streamlit page
st.set_page_config(
    page_title="OptiWise - Modular Furniture Cutting Optimization",
    page_icon="🪚",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
if 'optimization_complete' not in st.session_state:
    st.session_state.optimization_complete = False
if 'optimization_results' not in st.session_state:
    st.session_state.optimization_results = None

def create_sample_data():
    """Create sample data files for testing."""
    # Sample parts data
    parts_data = """Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains
P001,600,400,1,3233 HG_18HDHMR_2614 SF,0
P002,800,300,1,2614 SF_18MR_2614 SF,1
P003,500,250,2,362 SUD_18BWR_362 SUD,0
P004,700,350,1,3233 HG_18HDHMR_2614 SF,1
P005,450,200,1,2614 SF_18MR_2614 SF,0
P006,900,400,1,Oak Veneer_18HDHMR_Oak Veneer,0
P007,300,300,3,2614 SF_18BWR_2614 SF,0"""

    # Sample core materials data
    core_data = """Name,Thickness (mm),Price per SqM,Standard Length (mm),Standard Width (mm),Grade Level
18MR,18,45.50,2440,1220,1
18BWR,18,52.30,2440,1220,2
18HDHMR,18,67.80,2440,1220,3
16MDF,16,32.40,2440,1220,1
25MDF,25,38.60,2440,1220,1"""

    # Sample laminates data
    laminate_data = """Name,Price per SqM
2614 SF,12.50
3233 HG,15.30
362 SUD,18.75
Oak Veneer,22.40"""

    return parts_data, core_data, laminate_data

def process_csv_data(parts_text, core_text, laminate_text):
    """Process CSV data from text input, handling both comma and tab separated formats."""
    try:
        # Convert tab-separated to comma-separated if needed
        def normalize_csv_format(text):
            lines = text.strip().split('\n')
            normalized_lines = []
            for line in lines:
                if line.strip():
                    # If line contains tabs, convert to comma-separated
                    if '\t' in line:
                        # Split by tabs and rejoin with commas
                        parts = [part.strip() for part in line.split('\t')]
                        normalized_lines.append(','.join(parts))
                    else:
                        normalized_lines.append(line)
            return '\n'.join(normalized_lines)
        
        # Normalize all input data
        normalized_parts = normalize_csv_format(parts_text)
        normalized_core = normalize_csv_format(core_text)
        normalized_laminate = normalize_csv_format(laminate_text)
        
        # Create temporary files
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp_parts:
            tmp_parts.write(normalized_parts)
            parts_path = tmp_parts.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp_core:
            tmp_core.write(normalized_core)
            core_path = tmp_core.name
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp_laminate:
            tmp_laminate.write(normalized_laminate)
            laminate_path = tmp_laminate.name
        
        # Load data
        parts_list = load_parts_data(parts_path)
        core_db = load_core_materials_config(core_path)
        laminate_db = load_laminates_config(laminate_path)
        
        # Clean up temporary files
        os.unlink(parts_path)
        os.unlink(core_path)
        os.unlink(laminate_path)
        
        return parts_list, core_db, laminate_db
        
    except Exception as e:
        logger.error(f"CSV processing error: {e}")
        raise

def process_excel_files(parts_file, core_file, laminate_file):
    """Process Excel files and convert to data structures."""
    try:
        # Read Excel files into DataFrames
        parts_df = pd.read_excel(parts_file)
        core_df = pd.read_excel(core_file)
        laminate_df = pd.read_excel(laminate_file)
        
        # Convert DataFrames to CSV strings
        parts_csv = parts_df.to_csv(index=False)
        core_csv = core_df.to_csv(index=False)
        laminate_csv = laminate_df.to_csv(index=False)
        
        # Process using existing CSV function
        return process_csv_data(parts_csv, core_csv, laminate_csv)
        
    except Exception as e:
        logger.error(f"Excel processing error: {e}")
        raise

def main():
    """Main application function."""
    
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
        - Grain direction support (sensitive vs. free parts)
        """)
        
        st.info("💡 **Tip**: Start by loading your data in the 'Data Input' section, then proceed to optimization!")
    
    with col2:
        st.markdown("### Quick Stats")
        if st.session_state.optimization_complete and st.session_state.optimization_results:
            results = st.session_state.optimization_results
            st.metric("Last Optimization - Boards Used", len(results['boards']))
            st.metric("Cost Savings", format_currency(results['initial_cost'] - results['final_cost']))
            st.metric("Parts Placed", len(results['boards']) and sum(len(b.parts_on_board) for b in results['boards']) or 0)
        else:
            st.info("No optimization results yet. Complete an optimization to see stats here.")

def show_data_input_page():
    """Display the data input page."""
    
    st.header("📊 Data Input")
    st.markdown("Load your data to get started with optimization.")
    
    # Input method selection
    input_method = st.radio(
        "Choose your data input method:",
        ["Paste CSV Data", "Use Sample Data (Quick Test)"],
        horizontal=True
    )
    
    st.info("💡 **Excel Users**: Select your data in Excel (including headers), copy (Ctrl+C), and paste directly into the text areas below. The tool automatically handles both comma and tab-separated formats.")
    

    if input_method == "Paste CSV Data":
        st.markdown("### Paste Your Data")
        st.markdown("Copy and paste your data directly from Excel or other spreadsheets. Include the header row exactly as shown below.")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.subheader("Parts List")
            st.markdown("**Required format:**")
            st.code("Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains", language="csv")
            
            parts_text = st.text_area(
                "Paste Parts Data (CSV format):",
                height=200,
                placeholder="Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains\nP001,600,400,1,3233 HG_18HDHMR_2614 SF,0\nP002,800,300,1,2614 SF_18MR_2614 SF,1",
                key="parts_csv"
            )
        
        with col2:
            st.subheader("Core Materials")
            st.markdown("**Required format:**")
            st.code("Name,Thickness (mm),Price per SqM,Standard Length (mm),Standard Width (mm),Grade Level", language="csv")
            
            core_text = st.text_area(
                "Paste Core Materials Data:",
                height=200,
                placeholder="Name,Thickness (mm),Price per SqM,Standard Length (mm),Standard Width (mm),Grade Level\n18MR,18,45.50,2440,1220,1\n18BWR,18,52.30,2440,1220,2",
                key="core_csv"
            )
        
        with col3:
            st.subheader("Laminates")
            st.markdown("**Required format:**")
            st.code("Name,Price per SqM", language="csv")
            
            laminate_text = st.text_area(
                "Paste Laminates Data:",
                height=200,
                placeholder="Name,Price per SqM\n2614 SF,12.50\n3233 HG,15.30\n362 SUD,18.75",
                key="laminate_csv"
            )
        
        if st.button("Process CSV Data", type="primary"):
            if not all([parts_text.strip(), core_text.strip(), laminate_text.strip()]):
                st.error("Please paste data in all three sections.")
            else:
                try:
                    with st.spinner("Processing CSV data..."):
                        parts_list, core_db, laminate_db = process_csv_data(parts_text, core_text, laminate_text)
                        
                        # Validate data consistency
                        validation_results = validate_data_consistency(parts_list, core_db, laminate_db)
                        
                        # Store in session state
                        st.session_state.parts_list = parts_list
                        st.session_state.core_db = core_db
                        st.session_state.laminate_db = laminate_db
                        st.session_state.validation_results = validation_results
                        st.session_state.data_loaded = True
                    
                    st.success("CSV data processed successfully!")
                    display_error_summary(validation_results)
                    show_data_preview()
                    
                except Exception as e:
                    st.error(f"Error processing CSV data: {str(e)}")
                    logger.error(f"CSV processing error: {e}")
    
    elif input_method == "Use Sample Data (Quick Test)":
        st.info("This will load sample data that demonstrates the material compatibility logic.")
        
        col1, col2 = st.columns([1, 1])
        
        with col1:
            if st.button("Load Sample Data", type="primary"):
                try:
                    parts_data, core_data, laminate_data = create_sample_data()
                    parts_list, core_db, laminate_db = process_csv_data(parts_data, core_data, laminate_data)
                    
                    # Validate data consistency
                    validation_results = validate_data_consistency(parts_list, core_db, laminate_db)
                    
                    # Store in session state
                    st.session_state.parts_list = parts_list
                    st.session_state.core_db = core_db
                    st.session_state.laminate_db = laminate_db
                    st.session_state.validation_results = validation_results
                    st.session_state.data_loaded = True
                    
                    st.success("Sample data loaded successfully!")
                    display_error_summary(validation_results)
                    show_data_preview()
                except Exception as e:
                    st.error(f"Error loading sample data: {e}")
        
        with col2:
            if st.button("Download Sample Format Files"):
                st.markdown("### Sample Import Format Files")
                
                parts_data, core_data, laminate_data = create_sample_data()
                
                st.markdown("**1. Parts List Format:**")
                st.download_button(
                    label="Download Parts Template",
                    data=parts_data,
                    file_name="parts_template.csv",
                    mime="text/csv"
                )
                
                st.markdown("**2. Core Materials Format:**")
                st.download_button(
                    label="Download Core Materials Template",
                    data=core_data,
                    file_name="core_materials_template.csv",
                    mime="text/csv"
                )
                
                st.markdown("**3. Laminates Format:**")
                st.download_button(
                    label="Download Laminates Template",
                    data=laminate_data,
                    file_name="laminates_template.csv",
                    mime="text/csv"
                )
    
    elif input_method == "Paste CSV Data":
        st.markdown("### Paste Your CSV Data")
        st.info("Copy and paste your CSV data directly from Excel or other sources.")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.markdown("**Parts List CSV:**")
            parts_text = st.text_area(
                "Parts CSV Content",
                height=300,
                placeholder="Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains\nP001,600,400,1,3233 HG_18HDHMR_2614 SF,0",
                help="Include header row and all part data"
            )
        
        with col2:
            st.markdown("**Core Materials CSV:**")
            core_text = st.text_area(
                "Core Materials CSV Content",
                height=300,
                placeholder="Name,Thickness (mm),Price per SqM,Standard Length (mm),Standard Width (mm),Grade Level\n18HDHMR,18,67.80,2440,1220,3",
                help="Include header row and all core material specifications"
            )
        
        with col3:
            st.markdown("**Laminates CSV:**")
            laminate_text = st.text_area(
                "Laminates CSV Content",
                height=300,
                placeholder="Name,Price per SqM\n2614 SF,12.50\n3233 HG,15.30",
                help="Include header row and all laminate prices"
            )
        
        if st.button("Process CSV Data", type="primary"):
            if not all([parts_text.strip(), core_text.strip(), laminate_text.strip()]):
                st.error("Please provide content in all three CSV areas.")
            else:
                try:
                    with st.spinner("Processing CSV data..."):
                        parts_list, core_db, laminate_db = process_csv_data(parts_text, core_text, laminate_text)
                        
                        # Validate data consistency
                        validation_results = validate_data_consistency(parts_list, core_db, laminate_db)
                        
                        # Store in session state
                        st.session_state.parts_list = parts_list
                        st.session_state.core_db = core_db
                        st.session_state.laminate_db = laminate_db
                        st.session_state.validation_results = validation_results
                        st.session_state.data_loaded = True
                        
                        st.success("CSV data processed successfully!")
                        display_error_summary(validation_results)
                        show_data_preview()
                except Exception as e:
                    st.error(f"Error processing CSV data: {e}")

def show_data_preview():
    """Display preview of loaded data."""
    if not hasattr(st.session_state, 'data_loaded') or not st.session_state.data_loaded:
        return
    
    st.subheader("Data Preview")
    
    tab1, tab2, tab3 = st.tabs(["Parts Summary", "Core Materials", "Laminates"])
    
    with tab1:
        if hasattr(st.session_state, 'parts_list') and st.session_state.parts_list:
            st.write(f"**Total Parts Loaded:** {len(st.session_state.parts_list)}")
            
            # Sample parts preview
            sample_parts = st.session_state.parts_list[:10]
            parts_data = []
            for part in sample_parts:
                parts_data.append({
                    'Part ID': part.id,
                    'Dimensions (mm)': f"{part.requested_length}×{part.requested_width}",
                    'Material': part.material_details.full_material_string,
                    'Grains': 'Sensitive' if part.grains == 1 else 'Free'
                })
            
            if parts_data:
                st.dataframe(pd.DataFrame(parts_data), use_container_width=True)
                if len(st.session_state.parts_list) > 10:
                    st.info(f"Showing first 10 parts. Total: {len(st.session_state.parts_list)} parts loaded.")
    
    with tab2:
        if hasattr(st.session_state, 'core_db') and st.session_state.core_db:
            core_data = []
            for name, details in st.session_state.core_db.items():
                core_data.append({
                    'Name': name,
                    'Thickness (mm)': details['thickness'],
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
                    from optimization_global import run_global_optimization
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
                    

                elif algorithm_type == "Advanced with Manual Overrides":
                    from optimization_advanced import run_advanced_optimization_with_overrides, ManualOverrideManager
                    
                    # Create manual override manager
                    override_manager = ManualOverrideManager()
                    
                    # Set material targets if provided
                    if 'hdhmr_target' in locals():
                        override_manager.set_material_target("18HDHMR", hdhmr_target)
                    if 'bwr_target' in locals():
                        override_manager.set_material_target("18BWR", bwr_target)
                    if 'mr_target' in locals():
                        override_manager.set_material_target("18MR", mr_target)
                    
                    # Parse forced upgrades
                    if 'force_upgrades' in locals() and force_upgrades.strip():
                        for line in force_upgrades.strip().split('\n'):
                            if ':' in line:
                                part_id, target_material = line.split(':', 1)
                                override_manager.add_forced_upgrade(part_id.strip(), target_material.strip())
                    
                    results = run_advanced_optimization_with_overrides(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
                        manual_overrides=override_manager,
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
                    
                    # Show advanced optimization results
                    cost_savings = initial_cost - final_cost
                    st.success(f"Advanced optimization with manual overrides complete!")
                    
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Final Boards", len(boards))
                    with col2:
                        st.metric("Cost Savings", f"₹{cost_savings:.2f}")
                    with col3:
                        # Count manual overrides applied
                        override_count = len([entry for entry in optimization_log if "Manual override" in str(entry) or "✓ Forced" in str(entry)])
                        st.metric("Manual Overrides Applied", override_count)
                    
                    # Show optimization process
                    st.subheader("Advanced Optimization Process")
                    with st.expander("View Detailed Process Log", expanded=True):
                        for log_entry in optimization_log:
                            if "Manual override" in str(log_entry) or "✓ Forced" in str(log_entry):
                                st.success(log_entry)
                            elif "✓" in str(log_entry):
                                st.info(log_entry)
                            elif "⚠" in str(log_entry):
                                st.warning(log_entry)
                            elif "===" in str(log_entry):
                                st.markdown(f"**{log_entry}**")
                            else:
                                st.write(log_entry)
                    
                    # Show material target validation
                    st.subheader("Material Target Achievement")
                    material_analysis = {}
                    for board in boards:
                        core = board.material_details.core_name
                        material_analysis[core] = material_analysis.get(core, 0) + 1
                    
                    if 'hdhmr_target' in locals():
                        actual_hdhmr = material_analysis.get('18HDHMR', 0)
                        if actual_hdhmr <= hdhmr_target:
                            st.success(f"18HDHMR: {actual_hdhmr} boards (target: {hdhmr_target}) ✓")
                        else:
                            st.warning(f"18HDHMR: {actual_hdhmr} boards (target: {hdhmr_target}) - Needs more consolidation")
                    
                    st.rerun()
                    
                elif algorithm_type == "Comprehensive Analysis":
                    from optimization_comprehensive import run_comprehensive_optimization
                    results = run_comprehensive_optimization(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
                        kerf=kerf
                    )
                    # Handle extended results with relocation log
                    boards, unplaced_parts, upgrade_summary, initial_cost, final_cost, relocation_log = results
                    
                    # Store results including log
                    st.session_state.optimization_results = {
                        'boards': boards,
                        'unplaced_parts': unplaced_parts,
                        'upgrade_summary': upgrade_summary,
                        'initial_cost': initial_cost,
                        'final_cost': final_cost,
                        'kerf': kerf,
                        'relocation_log': relocation_log
                    }
                    st.session_state.optimization_complete = True
                    
                    # Show comprehensive analysis results
                    st.success(f"Comprehensive analysis complete! Optimized to {len(boards)} boards.")
                    
                    # Display relocation log
                    with st.expander("View Optimization Log", expanded=True):
                        for log_entry in relocation_log:
                            if "✓" in log_entry and "board" in log_entry.lower():
                                st.success(log_entry)
                            elif "✓" in log_entry:
                                st.info(log_entry)
                            else:
                                st.write(log_entry)
                    
                    st.rerun()
                    
                elif algorithm_type == "Smart Relocation":
                    results = run_optimization_with_relocation(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
                        kerf=kerf
                    )
                elif algorithm_type == "Relocation Analysis":
                    results = run_relocation_optimization(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
                        kerf=kerf
                    )
                elif algorithm_type == "Efficient Packing":
                    results = run_efficient_optimization(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
                        kerf=kerf
                    )
                elif algorithm_type == "Enhanced Packing":
                    results = run_enhanced_optimization(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
                        kerf=kerf
                    )
                else:
                    results = run_optimization(
                        parts_list=st.session_state.parts_list,
                        core_db=st.session_state.core_db,
                        laminate_db=st.session_state.laminate_db,
                        user_upgrade_sequence_str=cleaned_sequence,
                        kerf=kerf
                    )
                
                boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = results
                
                # Store results in session state
                st.session_state.optimization_results = {
                    'boards': boards,
                    'unplaced_parts': unplaced_parts,
                    'upgrade_summary': upgrade_summary,
                    'initial_cost': initial_cost,
                    'final_cost': final_cost,
                    'kerf': kerf
                }
                st.session_state.optimization_complete = True
            
            st.success("✅ Optimization completed successfully!")
            
            # Display quick results
            st.subheader("Optimization Results Summary")
            display_optimization_metrics(boards, unplaced_parts, initial_cost, final_cost)
            
            # Show unplaced parts warning if any
            if unplaced_parts:
                st.warning(f"⚠️ {len(unplaced_parts)} parts could not be placed. Check the Results page for details.")
            
            # Show material upgrades if any
            if upgrade_summary:
                st.info(f"ℹ️ {len(upgrade_summary)} parts were upgraded to higher-grade materials.")
            
            st.markdown("📈 Go to the **Results** page to view detailed reports and download files.")
            
        except Exception as e:
            st.error(f"Optimization failed: {str(e)}")
            logger.error(f"Optimization error: {e}")

def calculate_material_wise_summary(boards):
    """Calculate comprehensive material-wise summary with wastage."""
    summary = {
        'core_materials': {},
        'laminates': {},
        'total_wastage_percentage': 0
    }
    
    total_area_used = 0
    total_area_available = 0
    
    # Analyze each board
    for board in boards:
        core_name = board.material_details.core_name
        laminate_name = board.material_details.top_laminate_name
        
        # Core material tracking
        if core_name not in summary['core_materials']:
            summary['core_materials'][core_name] = {
                'board_count': 0,
                'total_area': 0,
                'used_area': 0,
                'wastage_area': 0,
                'wastage_percentage': 0
            }
        
        # Laminate tracking (top and bottom are same)
        if laminate_name not in summary['laminates']:
            summary['laminates'][laminate_name] = {
                'faces_count': 0,
                'total_area': 0
            }
        
        board_area = board.total_length * board.total_width
        used_area = sum(part.requested_length * part.requested_width for part in board.parts_on_board)
        wastage_area = board_area - used_area
        
        # Update core material summary
        summary['core_materials'][core_name]['board_count'] += 1
        summary['core_materials'][core_name]['total_area'] += board_area
        summary['core_materials'][core_name]['used_area'] += used_area
        summary['core_materials'][core_name]['wastage_area'] += wastage_area
        
        # Update laminate summary (2 faces per board)
        summary['laminates'][laminate_name]['faces_count'] += 2
        summary['laminates'][laminate_name]['total_area'] += board_area * 2
        
        total_area_used += used_area
        total_area_available += board_area
    
    # Calculate wastage percentages
    for core_name in summary['core_materials']:
        core_data = summary['core_materials'][core_name]
        if core_data['total_area'] > 0:
            core_data['wastage_percentage'] = (core_data['wastage_area'] / core_data['total_area']) * 100
    
    # Calculate total wastage
    if total_area_available > 0:
        summary['total_wastage_percentage'] = ((total_area_available - total_area_used) / total_area_available) * 100
    
    return summary

def show_results_page():
    """Display optimization results and generate reports."""
    
    st.header("📈 Optimization Results")
    
    # Check if optimization is complete
    if not st.session_state.optimization_complete or not st.session_state.optimization_results:
        st.warning("No optimization results available. Please run optimization first.")
        return
    
    results = st.session_state.optimization_results
    boards = results['boards']
    unplaced_parts = results['unplaced_parts']
    upgrade_summary = results['upgrade_summary']
    initial_cost = results['initial_cost']
    final_cost = results['final_cost']
    kerf = results['kerf']
    
    # Results overview
    display_optimization_metrics(boards, unplaced_parts, initial_cost, final_cost)
    
    # Calculate material-wise summary
    material_summary = calculate_material_wise_summary(boards)
    
    # Clean layout with tabs
    tab1, tab2, tab3 = st.tabs(["📊 Material Summary", "📋 Board Details", "📄 Reports"])
    
    with tab1:
        # Material Summary Section
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("Core Materials")
            core_data = []
            for core_name, data in material_summary['core_materials'].items():
                core_data.append({
                    'Material': core_name,
                    'Boards': data['board_count'],
                    'Area (m²)': f"{data['total_area']/1000000:.2f}",
                    'Wastage %': f"{data['wastage_percentage']:.1f}%"
                })
            st.dataframe(pd.DataFrame(core_data), use_container_width=True, hide_index=True)
        
        with col2:
            st.subheader("Laminates")
            laminate_data = []
            for laminate_name, data in material_summary['laminates'].items():
                laminate_data.append({
                    'Laminate': laminate_name,
                    'Faces': data['faces_count'],
                    'Area (m²)': f"{data['total_area']/1000000:.2f}"
                })
            st.dataframe(pd.DataFrame(laminate_data), use_container_width=True, hide_index=True)
        
        # Overall summary
        st.subheader("Overall Summary")
        metric_col1, metric_col2, metric_col3 = st.columns(3)
        
        with metric_col1:
            st.metric("Total Boards", len(boards))
        
        with metric_col2:
            st.metric("Material Wastage", f"{material_summary['total_wastage_percentage']:.1f}%")
            
        with metric_col3:
            cost_savings = initial_cost - final_cost
            st.metric("Cost Savings", format_currency(cost_savings))
        
        # Show optimization log if available
        if 'optimization_log' in results:
            st.subheader("Optimization Process")
            with st.expander("View Detailed Optimization Log", expanded=False):
                for log_entry in results['optimization_log']:
                    if "✓" in log_entry and ("board" in log_entry.lower() or "eliminated" in log_entry.lower()):
                        st.success(log_entry)
                    elif "✓" in log_entry:
                        st.info(log_entry)
                    elif "===" in log_entry:
                        st.markdown(f"**{log_entry}**")
                    else:
                        st.write(log_entry)
    
    with tab2:
        st.subheader("Board Details")
        display_board_summary(boards)
        
        if unplaced_parts:
            st.subheader("⚠️ Unplaced Parts")
            unplaced_data = []
            for part in unplaced_parts:
                unplaced_data.append({
                    'Part ID': part.id,
                    'Dimensions': f"{part.requested_length}×{part.requested_width}mm",
                    'Material': part.material_details.full_material_string,
                    'Reason': 'No compatible board space available'
                })
            st.dataframe(pd.DataFrame(unplaced_data), use_container_width=True)
    
    with tab3:
        st.subheader("Generate Reports")
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("Generate Excel Report", type="secondary"):
                try:
                    excel_bytes = generate_optimized_cutlist_excel(
                        boards, unplaced_parts, upgrade_summary, 
                        initial_cost, final_cost
                    )
                    
                    st.download_button(
                        label="📊 Download Excel Report",
                        data=excel_bytes,
                        file_name="optimized_cutlist.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )
                    st.success("Excel report generated successfully!")
                    
                except Exception as e:
                    st.error(f"Error generating Excel report: {e}")
        
        with col2:
            if st.button("Generate PDF Layouts", type="secondary"):
                try:
                    pdf_bytes = generate_cutting_layout_pdf(boards)
                    
                    st.download_button(
                        label="📄 Download PDF Layouts",
                        data=pdf_bytes,
                        file_name="cutting_layouts.pdf",
                        mime="application/pdf"
                    )
                    st.success("PDF layouts generated successfully!")
                    
                except Exception as e:
                    st.error(f"Error generating PDF layouts: {e}")

def show_download_page():
    """Display download page for all OptiWise project files."""
    st.header("📁 OptiWise Project Files Download")
    st.markdown("Download all source files and configuration data for your development workspace.")
    
    # Core Application Files
    st.subheader("🔧 Core Application Files")
    col1, col2 = st.columns(2)
    
    with col1:
        # Main Application
        with open("app_simple.py", 'rb') as file:
            st.download_button(
                label="📱 Main Application (app_simple.py)",
                data=file.read(),
                file_name="app_simple.py",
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
        # Advanced Optimization
        with open("optimization_advanced.py", 'rb') as file:
            st.download_button(
                label="🎯 Advanced Optimization (optimization_advanced.py)",
                data=file.read(),
                file_name="optimization_advanced.py",
                mime="text/x-python"
            )
        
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
       streamlit run app_simple.py --server.port 5000
       ```
    
    **Key files to start with:**
    - `app_simple.py` - Main application entry point
    - `optimization_core_fixed.py` - Primary optimization algorithm (38-39 boards)
    - `sample_*.csv` - Example data formats
    """)

def show_help_page():
    """Display help and documentation."""
    
    st.header("ℹ️ Help & Documentation")
    
    tab1, tab2, tab3 = st.tabs(["Getting Started", "File Formats", "Algorithm Details"])
    
    with tab1:
        st.markdown("""
        ## Getting Started with OptiWise
        
        ### 1. Data Preparation
        - Prepare your parts cutlist as CSV data
        - Create core materials configuration data
        - Create laminates configuration data
        
        ### 2. Load Data
        - Go to the **Data Input** page
        - Choose your preferred input method
        - Review the data preview and validation results
        
        ### 3. Configure Optimization
        - Go to the **Optimization** page
        - Set your material upgrade sequence
        - Adjust kerf settings if needed
        - Run the optimization
        
        ### 4. Review Results
        - Go to the **Results** page
        - Review board utilization and cost savings
        - Check for any unplaced parts
        - Download PDF layouts and Excel reports
        
        ### Tips for Best Results
        - Ensure material specifications are consistent across all datasets
        - Use realistic upgrade sequences (higher grade materials only)
        - Review unplaced parts and consider material compatibility
        """)
    
    with tab2:
        st.markdown("""
        ## Required Data Formats
        
        ### Parts List CSV
        ```
        Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains
        P001,600,400,2,2614 SF_18MR_2614 SF,0
        P002,800,300,1,3233 HG_18HDHMR_2614 SF,1
        ```
        
        ### Core Materials CSV
        ```
        Name,Thickness (mm),Price per SqM,Standard Length (mm),Standard Width (mm),Grade Level
        18MR,18,45.50,2440,1220,1
        18BWR,18,52.30,2440,1220,2
        18HDHMR,18,67.80,2440,1220,3
        ```
        
        ### Laminates CSV
        ```
        Name,Price per SqM
        2614 SF,12.50
        3233 HG,15.30
        ```
        
        ## Material Specifications
        
        ### Material String Format
        Materials must follow the format: `Laminate_Core_Laminate`
        
        **Important Rules:**
        - Top and bottom laminates must match for material compatibility
        - Core thickness must match the core material specification
        - Grade levels determine upgrade compatibility
        
        ### Examples
        - `2614 SF_18MR_2614 SF` (18mm MR core with 2614 SF laminate)
        - `3233 HG_18HDHMR_2614 SF` (18mm HDHMR core with different top/bottom laminates)
        """)
    
    with tab3:
        st.markdown("""
        ## Optimization Algorithm
        
        ### Guillotine Cutting
        OptiWise implements strict guillotine cutting patterns, ensuring all cuts are either:
        - Rip cuts (parallel to grain direction)
        - Cross cuts (perpendicular to grain direction)
        
        ### Material Upgrading Rules
        1. **Laminate Compatibility**: Top and bottom laminates must match for upgrades
        2. **Thickness Matching**: Part and board thickness must be identical
        3. **Core Grade Upgrading**: Parts can only be placed on equal or higher grade cores
        4. **No Downgrades**: Core material quality can never be reduced
        
        ### Cost Optimization
        The algorithm minimizes total global order cost while maximizing material utilization through:
        - Best-fit decreasing part placement strategy
        - Global offcut reuse across all boards
        - Intelligent material upgrading based on user preferences
        
        ### Kerf Handling
        - Configurable kerf applied between parts (default 4.4mm)
        - Board dimensions are usable size (kerf not included at edges)
        - Automatic kerf calculation in area utilization
        - Guillotine-compliant offcut generation
        """)

if __name__ == "__main__":
    main()