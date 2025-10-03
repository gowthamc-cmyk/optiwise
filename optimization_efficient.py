"""
Efficient optimization algorithm based on analysis of professional cutting layouts.
Focuses on achieving 90%+ utilization like the reference layouts.
"""

import logging
from typing import List, Dict, Tuple, Optional
from data_models import MaterialDetails, Part, Offcut, Board
from optimization_core_fixed import (
    get_grade_level, can_upgrade_material, calculate_board_cost, 
    calculate_total_order_cost, create_material_variants, create_new_board
)

logger = logging.getLogger(__name__)


def find_best_fit_aggressive(part: Part, available_offcuts: List[Offcut], kerf: float) -> Tuple[Optional[Offcut], bool]:
    """
    Aggressive best-fit that prioritizes ANY fit over efficiency to maximize utilization.
    Based on the reference layouts showing very tight packing.
    """
    # Sort offcuts by area - try smallest viable offcut first (tighter packing)
    viable_offcuts = []
    
    for offcut in available_offcuts:
        for rotated in [False, True]:
            if part.can_rotate() or not rotated:
                if offcut.can_fit_part(part, kerf, rotated):
                    viable_offcuts.append((offcut, rotated, offcut.get_area()))
    
    if not viable_offcuts:
        return None, False
    
    # Sort by area - smallest first for tighter packing
    viable_offcuts.sort(key=lambda x: x[2])
    
    return viable_offcuts[0][0], viable_offcuts[0][1]


def sort_parts_by_material_and_size(parts_list: List[Part], kerf: float) -> List[Part]:
    """
    Sort parts by material groups first, then by size within each group.
    This matches the pattern in reference layouts where similar materials are grouped.
    """
    # Group parts by material
    material_groups = {}
    for part in parts_list:
        material_key = (part.material_details.top_laminate_name, 
                       part.material_details.core_name,
                       part.material_details.thickness)
        if material_key not in material_groups:
            material_groups[material_key] = []
        material_groups[material_key].append(part)
    
    # Sort each group by area (largest first within material)
    sorted_parts = []
    for material_key in sorted(material_groups.keys()):
        group = material_groups[material_key]
        group.sort(key=lambda p: p.get_area_with_kerf(kerf), reverse=True)
        sorted_parts.extend(group)
    
    return sorted_parts


def run_efficient_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                             user_upgrade_sequence_str: str, kerf: float = 4.4) -> Tuple[
                                 List[Board], List[Part], List[Dict], float, float]:
    """
    Efficient optimization algorithm targeting 90%+ utilization like reference layouts.
    """
    logger.info(f"Starting efficient optimization for {len(parts_list)} parts")
    
    # Parse user upgrade sequence
    user_upgrade_sequence = [name.strip() for name in user_upgrade_sequence_str.split(',') if name.strip()]
    logger.info(f"User upgrade sequence: {user_upgrade_sequence}")
    
    # Initialize tracking variables
    final_boards = []
    unplaced_parts = []
    upgrade_summary = []
    global_offcuts = []
    board_counter = 0
    
    # Sort parts by material groups then size (like reference layouts)
    sorted_parts = sort_parts_by_material_and_size(parts_list, kerf)
    logger.info(f"Parts sorted by material groups and size")
    
    # Calculate initial cost
    initial_cost = 0.0
    unique_materials = {}
    for part in parts_list:
        material_key = (part.material_details.top_laminate_name, 
                       part.material_details.core_name,
                       part.material_details.bottom_laminate_name,
                       part.material_details.thickness)
        unique_materials[material_key] = part.material_details
    
    for material_details in unique_materials.values():
        initial_cost += calculate_board_cost(material_details, core_db, laminate_db)
    
    # Process each part with aggressive fitting
    for part in sorted_parts:
        placed = False
        
        # Create material variants
        material_variants = create_material_variants(
            part.material_details, user_upgrade_sequence, core_db
        )
        
        # Try existing offcuts with aggressive fitting
        for material_variant in material_variants:
            compatible_offcuts = [
                offcut for offcut in global_offcuts
                if can_upgrade_material(part.material_details, offcut.material_details, core_db)
            ]
            
            if compatible_offcuts:
                best_offcut, should_rotate = find_best_fit_aggressive(part, compatible_offcuts, kerf)
                
                if best_offcut:
                    # Find source board
                    source_board = None
                    for board in final_boards:
                        if best_offcut in board.available_rectangles:
                            source_board = board
                            break
                    
                    if source_board:
                        if source_board.place_part(part, best_offcut, should_rotate, 
                                                 best_offcut.x, best_offcut.y, core_db):
                            global_offcuts.remove(best_offcut)
                            global_offcuts.extend(source_board.available_rectangles)
                            placed = True
                            
                            # Track material upgrade
                            if material_variant != part.material_details:
                                upgrade_summary.append({
                                    'part_id': part.id,
                                    'original_material': part.material_details.full_material_string,
                                    'upgraded_material': material_variant.full_material_string,
                                    'board_id': source_board.id
                                })
                            break
            
            if placed:
                break
        
        # Create new board if not placed
        if not placed:
            for material_variant in material_variants:
                try:
                    board_counter += 1
                    new_board = create_new_board(material_variant, core_db, board_counter, kerf)
                    
                    # Try both orientations
                    for should_rotate in [False, True]:
                        if part.can_rotate() or not should_rotate:
                            largest_offcut = new_board.get_largest_offcut()
                            if largest_offcut and largest_offcut.can_fit_part(part, kerf, should_rotate):
                                if new_board.place_part(part, largest_offcut, should_rotate, 
                                                       largest_offcut.x, largest_offcut.y, core_db):
                                    final_boards.append(new_board)
                                    global_offcuts.extend(new_board.available_rectangles)
                                    placed = True
                                    
                                    # Track material upgrade
                                    if material_variant != part.material_details:
                                        upgrade_summary.append({
                                            'part_id': part.id,
                                            'original_material': part.material_details.full_material_string,
                                            'upgraded_material': material_variant.full_material_string,
                                            'board_id': new_board.id
                                        })
                                    break
                        
                        if placed:
                            break
                    
                    if placed:
                        break
                        
                except Exception as e:
                    logger.error(f"Error creating board for material {material_variant}: {e}")
                    continue
        
        if not placed:
            unplaced_parts.append(part)
            logger.warning(f"Could not place part {part.id}")
    
    # Calculate final cost
    final_cost = calculate_total_order_cost(final_boards, core_db, laminate_db)
    
    # Calculate average utilization
    total_utilization = sum(board.get_utilization_percentage() for board in final_boards) / len(final_boards) if final_boards else 0
    
    logger.info(f"Efficient optimization complete: {len(final_boards)} boards, "
               f"{len(unplaced_parts)} unplaced parts, avg utilization: {total_utilization:.1f}%, "
               f"cost reduced from {initial_cost:.2f} to {final_cost:.2f}")
    
    return final_boards, unplaced_parts, upgrade_summary, initial_cost, final_cost