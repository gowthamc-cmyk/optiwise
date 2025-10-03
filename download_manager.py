"""
OptiWise Project Files Download Manager
Provides download functionality for all project files
"""

import streamlit as st
import os
import base64
from pathlib import Path

def create_download_button(file_path, button_label):
    """Create a download button for a file."""
    try:
        with open(file_path, 'rb') as file:
            file_content = file.read()
        
        b64_content = base64.b64encode(file_content).decode()
        file_name = os.path.basename(file_path)
        
        # Determine MIME type
        if file_path.endswith('.py'):
            mime_type = 'text/x-python'
        elif file_path.endswith('.csv'):
            mime_type = 'text/csv'
        elif file_path.endswith('.md'):
            mime_type = 'text/markdown'
        elif file_path.endswith('.toml'):
            mime_type = 'text/plain'
        else:
            mime_type = 'application/octet-stream'
        
        st.download_button(
            label=button_label,
            data=file_content,
            file_name=file_name,
            mime=mime_type
        )
        return True
    except Exception as e:
        st.error(f"Error creating download for {file_path}: {e}")
        return False

def show_download_page():
    """Display download page for all OptiWise project files."""
    st.title("📁 OptiWise Project Files Download")
    st.markdown("Download all source files and configuration data for your development workspace.")
    
    # Core Application Files
    st.subheader("🔧 Core Application Files")
    col1, col2 = st.columns(2)
    
    with col1:
        create_download_button("app_simple.py", "📱 Main Application")
        create_download_button("data_models.py", "🏗️ Data Models")
        create_download_button("optimization_core_fixed.py", "⚙️ Core Optimization")
        create_download_button("optimization_global.py", "🌐 Global Optimization")
    
    with col2:
        create_download_button("optimization_advanced.py", "🎯 Advanced Optimization")
        create_download_button("parsers_csv.py", "📊 Data Parsers")
        create_download_button("report_generators.py", "📄 Report Generation")
        create_download_button("utils.py", "🛠️ Utilities")
    
    # Configuration Files
    st.subheader("⚙️ Configuration Files")
    col3, col4 = st.columns(2)
    
    with col3:
        create_download_button("pyproject.toml", "📦 Project Config")
    with col4:
        create_download_button("FORMAT_REQUIREMENTS.md", "📋 Format Guide")
    
    # Sample Data Files
    st.subheader("📊 Sample Data Files")
    col5, col6 = st.columns(2)
    
    with col5:
        create_download_button("sample_cutlist.csv", "🔢 Sample Parts")
        create_download_button("sample_core_materials.csv", "🪵 Core Materials")
        create_download_button("sample_laminates.csv", "📋 Laminates")
    
    with col6:
        create_download_button("sample_import_format_parts.csv", "📝 Parts Format")
        create_download_button("sample_import_format_core_materials.csv", "📝 Core Format")
        create_download_button("sample_import_format_laminates.csv", "📝 Laminate Format")
    
    # Additional Algorithm Files
    with st.expander("🧪 Additional Algorithm Variants", expanded=False):
        st.markdown("These are experimental or alternative optimization algorithms:")
        
        algo_files = [
            "optimization_comprehensive.py",
            "optimization_enhanced.py", 
            "optimization_efficient.py",
            "optimization_smart.py",
            "optimization_relocation.py",
            "optimization_with_relocation.py"
        ]
        
        cols = st.columns(3)
        for i, file in enumerate(algo_files):
            with cols[i % 3]:
                if os.path.exists(file):
                    create_download_button(file, f"🔬 {file.replace('optimization_', '').replace('.py', '').title()}")
    
    # Installation Instructions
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

if __name__ == "__main__":
    show_download_page()