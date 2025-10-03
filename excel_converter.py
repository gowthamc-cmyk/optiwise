"""
Excel to CSV Converter for OptiWise
Converts Excel files to properly formatted CSV files for OptiWise optimization
"""

import pandas as pd
import sys
import os

def convert_excel_to_csv(excel_file_path, output_csv_path, sheet_name=None):
    """Convert Excel file to CSV with proper formatting."""
    try:
        # Read Excel file
        if sheet_name:
            df = pd.read_excel(excel_file_path, sheet_name=sheet_name, engine='openpyxl')
        else:
            df = pd.read_excel(excel_file_path, engine='openpyxl')
        
        # Save as CSV with UTF-8 encoding
        df.to_csv(output_csv_path, index=False, encoding='utf-8')
        print(f"Successfully converted {excel_file_path} to {output_csv_path}")
        return True
    except Exception as e:
        print(f"Error converting {excel_file_path}: {e}")
        return False

def process_optiwise_files():
    """Process all three OptiWise Excel files."""
    files_to_convert = [
        ('Cutlist NP.xlsx', 'cutlist_converted.csv'),
        ('Core Materials NP.xlsx', 'core_materials_converted.csv'),
        ('Laminate NP.xlsx', 'laminates_converted.csv')
    ]
    
    for excel_file, csv_file in files_to_convert:
        if os.path.exists(excel_file):
            convert_excel_to_csv(excel_file, csv_file)
        else:
            print(f"File not found: {excel_file}")

if __name__ == "__main__":
    process_optiwise_files()