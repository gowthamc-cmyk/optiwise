"""
Debug script to identify why parts loading returns 0.
"""

import csv
import io
from data_models import MaterialDetails, Part

def debug_csv_content(csv_content):
    """Debug CSV content to understand structure."""
    print("=== CSV CONTENT DEBUG ===")
    
    # Split into lines and show first few
    lines = csv_content.strip().split('\n')
    print(f"Total lines: {len(lines)}")
    
    for i, line in enumerate(lines[:5]):
        print(f"Line {i}: {repr(line)}")
    
    # Parse as CSV
    reader = csv.DictReader(io.StringIO(csv_content))
    print(f"\nDetected columns: {reader.fieldnames}")
    
    valid_parts = 0
    for index, row in enumerate(reader):
        print(f"\nRow {index}: {dict(row)}")
        
        # Check validation conditions
        if not row or not any(row.values()):
            print("  -> SKIP: Empty row")
            continue
            
        part_id_value = row.get('Part ID', '').strip()
        material_value = row.get('Material', row.get('Material Type', '')).strip()
        
        if (part_id_value.lower() in ['part id', 'part_id', 'partid'] or 
            not part_id_value or 
            material_value.lower() in ['material', 'material type']):
            print(f"  -> SKIP: Header-like row (part_id='{part_id_value}', material='{material_value}')")
            continue
            
        # Try to parse material
        try:
            material_details = MaterialDetails(material_value)
            print(f"  -> VALID: Material parsed successfully")
            valid_parts += 1
        except Exception as e:
            print(f"  -> SKIP: Material parse error: {e}")
            
        if index >= 10:  # Limit debug output
            break
    
    print(f"\nValid parts found: {valid_parts}")
    return valid_parts

# Test with sample data format
sample_csv = """Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains
P001,1200,600,2,MATTE WHITE_MR MDF_MATTE WHITE,0
P002,800,400,1,GLOSS BLACK_PARTICLE BOARD_GLOSS BLACK,1
"""

print("Testing sample format:")
debug_csv_content(sample_csv)