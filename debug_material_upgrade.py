"""
Debug script to understand material upgrade detection issues.
"""

import logging
from parsers_csv_standalone import load_parts_data, load_core_materials_config, load_laminates_config
from optimization_unified import run_optimization

def debug_material_upgrades():
    """Debug material upgrade detection logic."""
    print("=== MATERIAL UPGRADE DEBUG ===")
    
    # Load sample data
    try:
        parts, _ = load_parts_data('Sample_Parts.xlsx')
        core_db, _ = load_core_materials_config('Sample_Core_Materials.xlsx')
        laminate_db, _ = load_laminates_config('Sample_Laminates.xlsx')
        
        print(f"Loaded {len(parts)} parts, {len(core_db)} core materials, {len(laminate_db)} laminates")
        
        # Run optimization
        boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = run_optimization(
            parts, core_db, laminate_db, 
            algorithm='Enhanced', 
            kerf=4.4, 
            user_upgrade_sequence_str="18MR,18HDHMR"
        )
        
        print(f"Optimization result: {len(boards)} boards, {len(unplaced_parts)} unplaced")
        
        # Debug first few parts
        upgrade_count = 0
        for i, board in enumerate(boards[:3]):  # Check first 3 boards
            print(f"\n--- BOARD {i+1} ---")
            print(f"Board material: {getattr(board, 'material_type', 'Unknown')}")
            
            if hasattr(board, 'material_details') and board.material_details:
                print(f"Board core: {getattr(board.material_details, 'core_name', 'Unknown')}")
                print(f"Board laminate: {getattr(board.material_details, 'laminate_name', 'Unknown')}")
            
            if hasattr(board, 'parts_on_board') and board.parts_on_board:
                for j, part in enumerate(board.parts_on_board[:2]):  # Check first 2 parts per board
                    print(f"  Part {j+1}: {getattr(part, 'id', 'Unknown')}")
                    
                    if hasattr(part, 'material_details') and part.material_details:
                        original_material = getattr(part.material_details, 'full_material_string', 'Unknown')
                        original_core = getattr(part.material_details, 'core_name', 'Unknown')
                        print(f"    Original material: {original_material}")
                        print(f"    Original core: {original_core}")
                    
                    # Check board vs part material
                    board_material = getattr(board, 'material_type', 'Unknown')
                    print(f"    Board material: {board_material}")
                    
                    # Simple upgrade detection
                    if hasattr(part, 'material_details') and part.material_details:
                        part_material = getattr(part.material_details, 'full_material_string', 'Unknown')
                        if part_material != board_material and part_material != 'Unknown':
                            print(f"    *** UPGRADE DETECTED: {part_material} -> {board_material}")
                            upgrade_count += 1
                        else:
                            print(f"    No upgrade detected")
        
        print(f"\nTotal upgrades detected: {upgrade_count}")
        
    except Exception as e:
        print(f"Error during debug: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    debug_material_upgrades()