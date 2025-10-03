"""
Comprehensive debug script to analyze and fix all Excel report issues.
"""

import logging
from app_complete import process_csv_data

def debug_all_reports():
    """Debug all report generation issues comprehensively."""
    print("=== COMPREHENSIVE REPORTS DEBUG ===")
    
    # Sample data matching real format
    parts_csv = """Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains
P001,600,400,1,4878 SUD_18MDF_4878 SUD,0
P002,800,500,1,5193 SD_18HDHMR_5193 SD,1
P003,1000,600,1,3504 SUD_18MR_3504 SUD,0"""

    core_csv = """Name,Length (mm),Width (mm),Thickness (mm),Price per SqM,Grade
18MDF,2440,1220,18,450,1
18MR,2440,1220,18,500,2
18HDHMR,2440,1220,18,650,3"""

    laminate_csv = """Name,Price per SqM
4878 SUD,120
5193 SD,110
3504 SUD,100"""
    
    # Process data
    parts_list, core_db, laminate_db, success, error_messages = process_csv_data(parts_csv, core_csv, laminate_csv)
    
    print(f"\n=== DATA LOADED ===")
    print(f"Parts: {len(parts_list)}")
    print(f"Core DB: {core_db}")
    print(f"Laminate DB: {laminate_db}")
    
    # Examine part materials
    print(f"\n=== PART MATERIALS ===")
    for part in parts_list:
        print(f"Part {part.id}:")
        print(f"  Full material: {part.material_details.full_material_string}")
        print(f"  Core name: {getattr(part.material_details, 'core_name', 'None')}")
        print(f"  Top laminate: {getattr(part.material_details, 'top_laminate_name', 'None')}")
        print(f"  Bottom laminate: {getattr(part.material_details, 'bottom_laminate_name', 'None')}")
    
    # Test core material matching
    print(f"\n=== CORE MATERIAL MATCHING TEST ===")
    test_cores = ['18MDF', '18HDHMR', '18MR']
    for test_core in test_cores:
        found_price = None
        for core_name, core_info in core_db.items():
            if core_name == test_core or test_core in core_name:
                if isinstance(core_info, dict):
                    found_price = core_info.get('price_per_sqm', 0)
                else:
                    found_price = core_info
                break
        print(f"Core '{test_core}' -> Price: {found_price}")
    
    # Test laminate matching
    print(f"\n=== LAMINATE MATCHING TEST ===")
    test_laminates = ['4878 SUD', '5193 SD', '3504 SUD']
    for test_laminate in test_laminates:
        found_price = None
        for lam_name, lam_price in laminate_db.items():
            if lam_name == test_laminate or test_laminate in lam_name:
                found_price = lam_price
                break
        print(f"Laminate '{test_laminate}' -> Price: {found_price}")

if __name__ == "__main__":
    debug_all_reports()