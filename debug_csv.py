#!/usr/bin/env python3
"""
Debug CSV parsing issues
"""

import tempfile
import csv
from io import StringIO
from parsers_csv_standalone import load_parts_data

# Create test data matching user's format
test_parts_csv = """Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains
HY2550195442T319,2398,90,1,22212 mr+_18HDHMR_2614 SF,0
HY2550195442T320,2398,98,1,2614 SF_18MR_2614 SF,0
HY2550195442T333,2400,450,1,17WPC,0"""

print("Testing CSV parsing with user's data format...")

# Write to temp file and test
with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
    f.write(test_parts_csv)
    temp_path = f.name

try:
    parts = load_parts_data(temp_path)
    print(f"Successfully loaded {len(parts)} parts:")
    for part in parts:
        print(f"  {part.id}: {part.requested_length}x{part.requested_width} - {part.material_details}")
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()

# Clean up
import os
os.unlink(temp_path)