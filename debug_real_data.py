"""
Debug script to examine actual optimization data structure and material upgrade detection.
"""

import logging
from app_complete import process_csv_data
from optimization_unified import run_optimization

def debug_real_upgrade_data():
    """Debug using actual CSV data to understand upgrade detection issues."""
    print("=== REAL DATA UPGRADE DEBUG ===")
    
    # Sample CSV data from your format
    parts_csv = """Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains
P001,1200,600,2,MATTE WHITE_MR MDF_MATTE WHITE,0
P002,800,400,1,GLOSS BLACK_18HDHMR_GLOSS BLACK,1
P003,600,300,1,5193 SD_18MR_5193 SD,0"""

    core_csv = """Name,Length (mm),Width (mm),Thickness (mm),Price per SqM,Grade
18MR,2440,1220,18,500,1
18HDHMR,2440,1220,18,650,2
MR MDF,2440,1220,18,450,1"""

    laminate_csv = """Name,Price per SqM
MATTE WHITE,100
GLOSS BLACK,120
5193 SD,110"""

    try:
        # Process CSV data
        parts_list, core_db, laminate_db = process_csv_data(parts_csv, core_csv, laminate_csv)
        
        print(f"Loaded {len(parts_list)} parts")
        
        # Check first part's material details
        if parts_list:
            part = parts_list[0]
            print(f"\nFirst part: {getattr(part, 'id', 'Unknown')}")
            if hasattr(part, 'material_details') and part.material_details:
                print(f"  Material string: {getattr(part.material_details, 'full_material_string', 'None')}")
                print(f"  Core name: {getattr(part.material_details, 'core_name', 'None')}")
                print(f"  Core material: {getattr(part.material_details, 'core_material', 'None')}")
                print(f"  Laminate name: {getattr(part.material_details, 'laminate_name', 'None')}")
            else:
                print("  No material_details found!")
        
        # Run optimization
        print("\nRunning optimization...")
        boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = run_optimization(
            parts_list, core_db, laminate_db, 
            algorithm='Enhanced', 
            kerf=4.4, 
            user_upgrade_sequence_str="18MR,18HDHMR"
        )
        
        print(f"Result: {len(boards)} boards, {len(unplaced_parts)} unplaced")
        
        # Debug first board
        if boards:
            board = boards[0]
            print(f"\nFirst board:")
            print(f"  Board material_type: {getattr(board, 'material_type', 'None')}")
            
            if hasattr(board, 'material_details') and board.material_details:
                print(f"  Board core: {getattr(board.material_details, 'core_name', 'None')}")
                print(f"  Board laminate: {getattr(board.material_details, 'laminate_name', 'None')}")
            else:
                print("  Board has no material_details!")
            
            if hasattr(board, 'parts_on_board') and board.parts_on_board:
                part = board.parts_on_board[0]
                print(f"\n  First part on board: {getattr(part, 'id', 'Unknown')}")
                
                if hasattr(part, 'material_details') and part.material_details:
                    original_material = getattr(part.material_details, 'full_material_string', 'Unknown')
                    print(f"    Part material: {original_material}")
                else:
                    print("    Part has no material_details!")
                
                # Test Excel logic
                board_material = getattr(board, 'material_type', 'Unknown')
                print(f"    Board material: {board_material}")
                
                # Apply upgrade detection
                if hasattr(part, 'material_details') and part.material_details:
                    original_material = getattr(part.material_details, 'full_material_string', 'Unknown')
                    
                    if original_material != 'Unknown' and board_material != 'Unknown':
                        if original_material != board_material:
                            print(f"    *** UPGRADE DETECTED: {original_material} -> {board_material}")
                        else:
                            print(f"    No upgrade: materials match")
                    else:
                        print(f"    Cannot detect upgrade: original='{original_material}', board='{board_material}'")
                else:
                    print(f"    Cannot detect upgrade: no part material_details")
    
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    debug_real_upgrade_data()