"""
OptiWise - Smart Beam Saw Optimization Tool
Streamlit web application for 2D guillotine cutting optimization with material upgrading.
"""

import streamlit as st
import pandas as pd
import logging
import tempfile
import os
from typing import Optional

# Import our modules
from data_models import MaterialDetails, Part, Offcut, Board
from parsers import load_parts_data, load_core_materials_config, load_laminates_config, validate_data_consistency
from optimization_core_fixed import run_optimization
from report_generators import generate_cutting_layout_pdf, generate_optimized_cutlist_excel, generate_material_usage_report
from utils import (setup_logging, validate_file_upload, format_currency, format_area, 
                  format_percentage, display_optimization_metrics, display_board_summary,
                  display_error_summary, get_material_options, validate_upgrade_sequence)

# Set up logging
setup_logging("INFO")
logger = logging.getLogger(__name__)

# Configure Streamlit page
st.set_page_config(
    page_title="OptiWise - Beam Saw Optimizer",
    page_icon="🪚",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
if 'optimization_complete' not in st.session_state:
    st.session_state.optimization_complete = False
if 'optimization_results' not in st.session_state:
    st.session_state.optimization_results = None

def main():
    """Main application function."""
    
    # Header
    st.title("🪚 OptiWise - Smart Beam Saw Optimization Tool")
    st.markdown("---")
    
    # Sidebar for navigation
    st.sidebar.title("Navigation")
    page = st.sidebar.selectbox(
        "Select Page",
        ["🏠 Home", "📊 Data Input", "⚙️ Optimization", "📈 Results", "ℹ️ Help"]
    )
    
    if page == "🏠 Home":
        show_home_page()
    elif page == "📊 Data Input":
        show_data_input_page()
    elif page == "⚙️ Optimization":
        show_optimization_page()
    elif page == "📈 Results":
        show_results_page()
    elif page == "ℹ️ Help":
        show_help_page()


def show_home_page():
    """Display the home page with tool overview."""
    
    st.header("Welcome to OptiWise")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.markdown("""
        **OptiWise** is a comprehensive beam saw optimization tool that maximizes material utilization 
        while minimizing costs through intelligent cutting layouts and material upgrading.
        
        ### Key Features:
        - **Guillotine Cutting**: Strict guillotine cutting patterns (rip then cross or cross then rip)
        - **Material Upgrading**: Intelligent core material upgrading with user-defined sequences
        - **Offcut Reuse**: Global tracking and reuse of usable offcuts
        - **Cost Optimization**: Minimize total order cost while maximizing material utilization
        - **Detailed Reports**: Generate cutting layouts (PDF) and comprehensive reports (Excel)
        
        ### Core Principles:
        - Fixed 4.4mm kerf between all cuts
        - Strict laminate consistency (top and bottom must be identical)
        - No core material downgrades allowed
        - Grain direction support (sensitive vs. free parts)
        """)
        
        st.info("💡 **Tip**: Start by uploading your data files in the 'Data Input' section, then proceed to optimization!")
    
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
    """Display the data input page for file uploads."""
    
    st.header("📊 Data Input")
    st.markdown("Upload your CSV files to get started with optimization.")
    
    # File upload sections
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.subheader("Parts List (Cutlist)")
        st.markdown("**Required columns:**")
        st.text("- Part ID\n- Length (mm)\n- Width (mm)\n- Quantity\n- Material Type\n- Grains")
        
        parts_file = st.file_uploader(
            "Upload Parts Excel File",
            type=['xlsx', 'xls'],
            key="parts_file",
            help="Excel file containing parts to be cut"
        )
    
    with col2:
        st.subheader("Core Materials Config")
        st.markdown("**Required columns:**")
        st.text("- Name\n- Thickness (mm)\n- Price per SqM\n- Standard Length (mm)\n- Standard Width (mm)\n- Grade Level")
        
        core_file = st.file_uploader(
            "Upload Core Materials Excel File",
            type=['xlsx', 'xls'],
            key="core_file",
            help="Excel file with core material specifications"
        )
    
    with col3:
        st.subheader("Laminates Config")
        st.markdown("**Required columns:**")
        st.text("- Name\n- Price per SqM")
        
        laminate_file = st.file_uploader(
            "Upload Laminates Excel File",
            type=['xlsx', 'xls'],
            key="laminate_file",
            help="Excel file with laminate specifications"
        )
    
    # Alternative input method due to file upload issues
    st.markdown("---")
    st.subheader("Alternative Data Input Methods")
    st.warning("File upload is experiencing technical issues. Please use one of the alternatives below:")
    
    method = st.radio(
        "Choose input method:",
        ["Paste CSV Data", "Load from Local Files (Manual Path)", "Use Sample Data for Testing"],
        horizontal=True
    )
    
    if method == "Paste CSV Data":
        with st.expander("Paste CSV Data", expanded=True):
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.markdown("**Parts List CSV:**")
                parts_text = st.text_area(
                    "Paste parts CSV content",
                    height=200,
                    placeholder="Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains\nP001,600,400,1,3233 HG_18HDHMR_2614 SF,0",
                    key="parts_text"
                )
            
            with col2:
                st.markdown("**Core Materials CSV:**")
                core_text = st.text_area(
                    "Paste core materials CSV content",
                    height=200,
                    placeholder="Name,Thickness (mm),Price per SqM,Standard Length (mm),Standard Width (mm),Grade Level\n18HDHMR,18,67.80,2440,1220,3",
                    key="core_text"
                )
            
            with col3:
                st.markdown("**Laminates CSV:**")
                laminate_text = st.text_area(
                    "Paste laminates CSV content",
                    height=200,
                    placeholder="Name,Price per SqM\n2614 SF,12.50\n3233 HG,15.30",
                    key="laminate_text"
                )
        
        if st.button("Process Pasted CSV Data", type="secondary"):
            if not all([parts_text.strip(), core_text.strip(), laminate_text.strip()]):
                st.error("Please paste content in all three CSV areas.")
            else:
                try:
                    with st.spinner("Processing pasted CSV data..."):
                        # Save pasted content to temporary files
                        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp_parts:
                            tmp_parts.write(parts_text)
                            parts_path = tmp_parts.name
                        
                        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp_core:
                            tmp_core.write(core_text)
                            core_path = tmp_core.name
                        
                        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as tmp_laminate:
                            tmp_laminate.write(laminate_text)
                            laminate_path = tmp_laminate.name
                        
                        # Load data
                        parts_list = load_parts_data(parts_path)
                        core_db = load_core_materials_config(core_path)
                        laminate_db = load_laminates_config(laminate_path)
                        
                        # Validate data consistency
                        validation_results = validate_data_consistency(parts_list, core_db, laminate_db)
                        
                        # Store in session state
                        st.session_state.parts_list = parts_list
                        st.session_state.core_db = core_db
                        st.session_state.laminate_db = laminate_db
                        st.session_state.validation_results = validation_results
                        st.session_state.data_loaded = True
                        
                        # Clean up temporary files
                        os.unlink(parts_path)
                        os.unlink(core_path)
                        os.unlink(laminate_path)
                    
                    st.success("CSV data processed successfully!")
                    display_error_summary(validation_results)
                    
                except Exception as e:
                    st.error(f"Error processing CSV data: {str(e)}")
                    logger.error(f"CSV processing error: {e}")
    
    # Process uploaded files
    if st.button("Process Data Files", type="primary"):
        if not all([parts_file, core_file, laminate_file]):
            st.error("Please upload all three required Excel files.")
            return
        
        try:
            with st.spinner("Processing data files..."):
                # Save uploaded files temporarily
                with tempfile.NamedTemporaryFile(mode='wb', suffix='.xlsx', delete=False) as tmp_parts:
                    if parts_file is not None:
                        tmp_parts.write(parts_file.getbuffer())
                    parts_path = tmp_parts.name
                
                with tempfile.NamedTemporaryFile(mode='wb', suffix='.xlsx', delete=False) as tmp_core:
                    if core_file is not None:
                        tmp_core.write(core_file.getbuffer())
                    core_path = tmp_core.name
                
                with tempfile.NamedTemporaryFile(mode='wb', suffix='.xlsx', delete=False) as tmp_laminate:
                    if laminate_file is not None:
                        tmp_laminate.write(laminate_file.getbuffer())
                    laminate_path = tmp_laminate.name
                
                # Load data
                parts_list = load_parts_data(parts_path)
                core_db = load_core_materials_config(core_path)
                laminate_db = load_laminates_config(laminate_path)
                
                # Validate data consistency
                validation_results = validate_data_consistency(parts_list, core_db, laminate_db)
                
                # Store in session state
                st.session_state.parts_list = parts_list
                st.session_state.core_db = core_db
                st.session_state.laminate_db = laminate_db
                st.session_state.validation_results = validation_results
                st.session_state.data_loaded = True
                
                # Clean up temporary files
                os.unlink(parts_path)
                os.unlink(core_path)
                os.unlink(laminate_path)
            
            st.success("Data files processed successfully!")
            
            # Display validation results
            display_error_summary(validation_results)
            
            # Show data preview
            st.subheader("Data Preview")
            
            tab1, tab2, tab3 = st.tabs(["Parts Summary", "Core Materials", "Laminates"])
            
            with tab1:
                if parts_list:
                    st.write(f"**Total Parts Loaded:** {len(parts_list)}")
                    
                    # Sample parts preview
                    sample_parts = parts_list[:10]  # Show first 10 parts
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
                        if len(parts_list) > 10:
                            st.info(f"Showing first 10 parts. Total: {len(parts_list)} parts loaded.")
            
            with tab2:
                if core_db:
                    core_data = []
                    for name, details in core_db.items():
                        core_data.append({
                            'Name': name,
                            'Thickness (mm)': details['thickness'],
                            'Price per SqM': format_currency(details['price_per_sqm']),
                            'Standard Size (mm)': f"{details['standard_length']}×{details['standard_width']}",
                            'Grade Level': details['grade_level']
                        })
                    
                    st.dataframe(pd.DataFrame(core_data), use_container_width=True)
            
            with tab3:
                if laminate_db:
                    laminate_data = []
                    for name, price in laminate_db.items():
                        laminate_data.append({
                            'Name': name,
                            'Price per SqM': format_currency(price)
                        })
                    
                    st.dataframe(pd.DataFrame(laminate_data), use_container_width=True)
            
        except Exception as e:
            st.error(f"Error processing data files: {str(e)}")
            logger.error(f"Data processing error: {e}")


def show_optimization_page():
    """Display the optimization page with settings and execution."""
    
    st.header("⚙️ Optimization Settings")
    
    # Check if data is loaded
    if not hasattr(st.session_state, 'data_loaded') or not st.session_state.data_loaded:
        st.warning("Please upload and process data files first in the 'Data Input' section.")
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
                # Run optimization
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
    st.subheader("Results Overview")
    display_optimization_metrics(boards, unplaced_parts, initial_cost, final_cost)
    
    # Detailed tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📋 Board Summary", 
        "📦 Material Usage", 
        "⬆️ Upgrades", 
        "❌ Unplaced Parts", 
        "📄 Download Reports"
    ])
    
    with tab1:
        st.subheader("Board Utilization Summary")
        display_board_summary(boards)
        
        if boards:
            # Individual board details
            st.subheader("Individual Board Details")
            
            selected_board = st.selectbox(
                "Select Board for Details",
                options=[board.id for board in boards],
                key="selected_board"
            )
            
            if selected_board:
                board = next(b for b in boards if b.id == selected_board)
                
                col1, col2 = st.columns(2)
                
                with col1:
                    st.metric("Material", board.material_details.full_material_string)
                    st.metric("Dimensions", f"{board.total_length}×{board.total_width}mm")
                    st.metric("Parts Placed", len(board.parts_on_board))
                
                with col2:
                    st.metric("Utilization", format_percentage(board.get_utilization_percentage()))
                    st.metric("Remaining Area", format_area(board.get_remaining_area()))
                    st.metric("Available Offcuts", len(board.available_rectangles))
                
                # Parts on this board
                if board.parts_on_board:
                    st.subheader(f"Parts on {selected_board}")
                    parts_data = []
                    for part in board.parts_on_board:
                        parts_data.append({
                            'Part ID': part.id,
                            'Dimensions': f"{part.actual_length:.0f}×{part.actual_width:.0f}mm",
                            'Position': f"({part.x_pos:.0f}, {part.y_pos:.0f})",
                            'Rotated': '✓' if part.rotated else '✗',
                            'Upgraded': '✓' if part.is_upgraded else '✗'
                        })
                    
                    st.dataframe(pd.DataFrame(parts_data), use_container_width=True)
    
    with tab2:
        st.subheader("Material Usage Analysis")
        
        # Generate material usage report
        usage_df = generate_material_usage_report(
            boards, st.session_state.core_db, st.session_state.laminate_db
        )
        
        if not usage_df.empty:
            st.dataframe(usage_df, use_container_width=True)
            
            # Material cost breakdown chart
            st.subheader("Cost Breakdown by Material")
            st.bar_chart(usage_df.set_index('Material')['Total Cost'])
        else:
            st.info("No material usage data available.")
    
    with tab3:
        st.subheader("Material Upgrades")
        
        if upgrade_summary:
            st.write(f"**Total Upgrades:** {len(upgrade_summary)}")
            
            upgrade_df = pd.DataFrame(upgrade_summary)
            st.dataframe(upgrade_df, use_container_width=True)
            
            # Upgrade statistics
            st.subheader("Upgrade Statistics")
            
            # Count upgrades by material type
            upgrade_counts = {}
            for upgrade in upgrade_summary:
                original = upgrade['Original Material']
                upgraded = upgrade['Upgraded Material']
                upgrade_key = f"{original} → {upgraded}"
                upgrade_counts[upgrade_key] = upgrade_counts.get(upgrade_key, 0) + 1
            
            if upgrade_counts:
                st.bar_chart(pd.Series(upgrade_counts))
        else:
            st.info("No material upgrades were performed during optimization.")
    
    with tab4:
        st.subheader("Unplaced Parts")
        
        if unplaced_parts:
            st.warning(f"⚠️ {len(unplaced_parts)} parts could not be placed:")
            
            unplaced_data = []
            for part in unplaced_parts:
                unplaced_data.append({
                    'Part ID': part.id,
                    'Dimensions': f"{part.requested_length}×{part.requested_width}mm",
                    'Material': part.material_details.full_material_string,
                    'Grains': 'Sensitive' if part.grains == 1 else 'Free',
                    'Area': format_area(part.requested_length * part.requested_width)
                })
            
            st.dataframe(pd.DataFrame(unplaced_data), use_container_width=True)
            
            st.info("""
            **Possible reasons for unplaced parts:**
            - Part dimensions exceed standard board sizes
            - No compatible materials available in the upgrade sequence
            - Extreme aspect ratios that don't fit efficiently
            """)
        else:
            st.success("✅ All parts were successfully placed!")
    
    with tab5:
        st.subheader("Download Reports")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("### 📄 PDF Cutting Layouts")
            st.markdown("Visual cutting layouts for each board showing part placement and cutting guides.")
            
            if st.button("Generate PDF Layout", key="generate_pdf"):
                try:
                    with st.spinner("Generating PDF layouts..."):
                        pdf_bytes = generate_cutting_layout_pdf(boards)
                    
                    st.download_button(
                        label="📥 Download PDF Layouts",
                        data=pdf_bytes,
                        file_name="optiwise_cutting_layouts.pdf",
                        mime="application/pdf",
                        type="primary"
                    )
                    
                    st.success("PDF layouts generated successfully!")
                    
                except Exception as e:
                    st.error(f"Error generating PDF: {str(e)}")
        
        with col2:
            st.markdown("### 📊 Excel Report")
            st.markdown("Comprehensive optimization report with cutlists, cost analysis, and material usage.")
            
            if st.button("Generate Excel Report", key="generate_excel"):
                try:
                    with st.spinner("Generating Excel report..."):
                        excel_bytes = generate_optimized_cutlist_excel(
                            boards, unplaced_parts, upgrade_summary, initial_cost, final_cost
                        )
                    
                    st.download_button(
                        label="📥 Download Excel Report",
                        data=excel_bytes,
                        file_name="optiwise_optimization_report.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        type="primary"
                    )
                    
                    st.success("Excel report generated successfully!")
                    
                except Exception as e:
                    st.error(f"Error generating Excel report: {str(e)}")
        
        st.markdown("---")
        st.markdown("### 💾 Save Session")
        st.info("Download reports to save your optimization results. Session data is not persisted between browser sessions.")


def show_help_page():
    """Display help and documentation."""
    
    st.header("ℹ️ Help & Documentation")
    
    tab1, tab2, tab3, tab4 = st.tabs(["📖 User Guide", "📋 File Formats", "⚙️ Core Principles", "❓ FAQ"])
    
    with tab1:
        st.markdown("""
        ## Getting Started with OptiWise
        
        ### 1. Data Preparation
        - Prepare your parts cutlist as a CSV file
        - Create core materials configuration file
        - Create laminates configuration file
        
        ### 2. Upload Data
        - Go to the **Data Input** page
        - Upload all three required CSV files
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
        - Ensure material specifications are consistent across all files
        - Use realistic upgrade sequences (higher grade materials only)
        - Review unplaced parts and consider material compatibility
        """)
    
    with tab2:
        st.markdown("""
        ## Required File Formats
        
        ### Parts List CSV
        ```
        Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains
        P001,600,400,2,2614 SF_18MR_2614 SF,0
        P002,800,300,1,2614 SF_18BWR_2614 SF,1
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
        362 SUD,15.30
        ```
        
        ## Material Specifications
        
        ### Material String Format
        Materials must follow the format: `Laminate_Core_Laminate`
        
        **Important Rules:**
        - Top and bottom laminates must be identical
        - Core thickness must match the core material specification
        - Grade levels determine upgrade compatibility
        
        ### Examples
        - `2614 SF_18MR_2614 SF` (18mm MR core with 2614 SF laminate)
        - `362 SUD_18BWR_362 SUD` (18mm BWR core with 362 SUD laminate)
        """)
    
    with tab3:
        st.markdown("""
        ## Optimization Algorithm
        
        ### Guillotine Cutting
        OptiWise implements strict guillotine cutting patterns, ensuring all cuts are either:
        - Rip cuts (parallel to grain direction)
        - Cross cuts (perpendicular to grain direction)
        
        ### Material Upgrading Rules
        1. **Laminate Consistency**: Top and bottom laminates must match exactly
        2. **Thickness Matching**: Part and board thickness must be identical
        3. **Core Grade Upgrading**: Parts can only be placed on equal or higher grade cores
        4. **No Downgrades**: Core material quality can never be reduced
        
        ### Cost Optimization
        The algorithm minimizes total board cost while maximizing material utilization through:
        - Best-fit decreasing part placement strategy
        - Global offcut reuse across all boards
        - Intelligent material upgrading based on user preferences
        
        ### Kerf Handling
        - Fixed 4.4mm kerf applied between all parts and board edges
        - Automatic kerf calculation in area utilization
        - Guillotine-compliant offcut generation
        """)

if __name__ == "__main__":
    main()