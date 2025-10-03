"""
Complete test of the CSV parsing pipeline
"""

import tempfile
import os
from parsers_csv_standalone import load_parts_data, load_core_materials_config, load_laminates_config, validate_data_consistency

# Test data
sample_parts = """Part ID,Length (mm),Width (mm),Quantity,Material,Grain Sensitive
HY2540189697T001,600,400,1,SF-18MR-SF,0
HY2540189697T002,800,300,1,2614 SF-18MR-2614 SF,0
HY2540189697T003,450,350,1,2614 SF-18MR-2614 SF,1"""

sample_core = """Core Name,Standard Length (mm),Standard Width (mm),Thickness (mm),Price per SqM,Grade Level
18MR,2440,1220,18,850,1
18BWR,2440,1220,18,950,2
18HDHMR,2440,1220,18,1050,3"""

sample_laminates = """Laminate Name,Price per SqM
SF,120
2614 SF,150"""

def test_complete_pipeline():
    """Test the complete CSV parsing pipeline"""
    
    # Create temporary files
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as parts_file:
        parts_file.write(sample_parts)
        parts_file_path = parts_file.name
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as core_file:
        core_file.write(sample_core)
        core_file_path = core_file.name
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as laminate_file:
        laminate_file.write(sample_laminates)
        laminate_file_path = laminate_file.name
    
    try:
        # Test parsing
        print("Testing parts loading...")
        parts_list = load_parts_data(parts_file_path)
        print(f"Loaded {len(parts_list)} parts")
        
        print("\nTesting core materials loading...")
        core_db = load_core_materials_config(core_file_path)
        print(f"Loaded {len(core_db)} core materials")
        
        print("\nTesting laminates loading...")
        laminate_db = load_laminates_config(laminate_file_path)
        print(f"Loaded {len(laminate_db)} laminates")
        
        print("\nTesting data validation...")
        is_valid, errors = validate_data_consistency(parts_list, core_db, laminate_db)
        print(f"Data valid: {is_valid}")
        if errors:
            for error in errors:
                print(f"  Error: {error}")
        
        # Display some sample data
        if parts_list:
            print(f"\nSample part: {parts_list[0].id} - {parts_list[0].material_details}")
        
        return len(parts_list) > 0 and len(core_db) > 0 and len(laminate_db) > 0
        
    finally:
        # Clean up
        os.unlink(parts_file_path)
        os.unlink(core_file_path)
        os.unlink(laminate_file_path)

if __name__ == "__main__":
    success = test_complete_pipeline()
    print(f"\nTest {'PASSED' if success else 'FAILED'}")