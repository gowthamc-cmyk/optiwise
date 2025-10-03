"""
Enhanced optimization algorithm for OptiWise with improved packing efficiency.
Based on analysis of professional cutting software layouts.
"""

import logging
from typing import List, Dict, Tuple, Optional
from data_models import MaterialDetails, Part, Offcut, Board
from optimization_core_fixed import (
    get_grade_level, can_upgrade_material, calculate_board_cost, 
    calculate_total_order_cost, create_material_variants, create_new_board
)

logger = logging.getLogger(__name__)


def calculate_part_aspect_ratio(part: Part) -> float:
    """Calculate aspect ratio (length/width) for shape-based sorting."""
    return part.requested_length / part.requested_width


def sort_parts_advanced(parts_list: List[Part], kerf: float) -> List[Part]:
    """
    Advanced part sorting strategy for better packing efficiency.
    Combines area, aspect ratio, and grouping similar shapes.
    """
    # Group parts by aspect ratio ranges
    square_parts = []  # aspect ratio 0.8 - 1.2
    wide_parts = []    # aspect ratio > 1.2
    tall_parts = []    # aspect ratio < 0.8
    
    for part in parts_list:
        aspect_ratio = calculate_part_aspect_ratio(part)
        if 0.8 <= aspect_ratio <= 1.2:
            square_parts.append(part)
        elif aspect_ratio > 1.2:
            wide_parts.append(part)
        else:
            tall_parts.append(part)
    
    # Sort each group by area (largest first)
    square_parts.sort(key=lambda p: p.get_area_with_kerf(kerf), reverse=True)
    wide_parts.sort(key=lambda p: p.get_area_with_kerf(kerf), reverse=True)
    tall_parts.sort(key=lambda p: p.get_area_with_kerf(kerf), reverse=True)
    
    # Interleave groups for better mixing
    sorted_parts = []
    max_len = max(len(square_parts), len(wide_parts), len(tall_parts))
    
    for i in range(max_len):
        if i < len(square_parts):
            sorted_parts.append(square_parts[i])
        if i < len(wide_parts):
            sorted_parts.append(wide_parts[i])
        if i < len(tall_parts):
            sorted_parts.append(tall_parts[i])
    
    return sorted_parts


def find_best_fit_enhanced(part: Part, available_offcuts: List[Offcut], kerf: float) -> Tuple[Optional[Offcut], bool, float]:
    """
    Simplified best-fit algorithm that focuses on minimizing waste area.
    """
    best_offcut = None
    best_rotation = False
    best_waste_area = float('inf')
    
    for offcut in available_offcuts:
        for rotated in [False, True]:
            if part.can_rotate() or not rotated:
                if offcut.can_fit_part(part, kerf, rotated):
                    part_length, part_width = part.get_dimensions_for_placement(rotated)
                    
                    # Calculate waste area - simpler and more direct
                    offcut_area = offcut.get_area()
                    part_area = part_length * part_width
                    waste_area = offcut_area - part_area
                    
                    # Choose the option with least waste
                    if waste_area < best_waste_area:
                        best_waste_area = waste_area
                        best_offcut = offcut
                        best_rotation = rotated
    
    efficiency = 1.0 - (best_waste_area / best_offcut.get_area()) if best_offcut else 0
    return best_offcut, best_rotation, efficiency


def consolidate_offcuts(offcuts: List[Offcut]) -> List[Offcut]:
    """
    Consolidate adjacent offcuts to create larger usable rectangles.
    This is a simplified version - real implementation would be more complex.
    """
    # For now, just remove very small offcuts that aren't useful
    useful_offcuts = []
    min_useful_dimension = 150  # mm
    
    for offcut in offcuts:
        if offcut.length >= min_useful_dimension and offcut.width >= min_useful_dimension:
            useful_offcuts.append(offcut)
    
    return useful_offcuts


def run_enhanced_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                            user_upgrade_sequence_str: str, kerf: float = 4.4) -> Tuple[
                                List[Board], List[Part], List[Dict], float, float]:
    """
    Enhanced optimization algorithm with improved packing efficiency.
    """
    logger.info(f"Starting enhanced optimization for {len(parts_list)} parts")
    
    # Parse user upgrade sequence
    user_upgrade_sequence = [name.strip() for name in user_upgrade_sequence_str.split(',') if name.strip()]
    logger.info(f"User upgrade sequence: {user_upgrade_sequence}")
    
    # Initialize tracking variables
    final_boards = []
    unplaced_parts = []
    upgrade_summary = []
    global_offcuts = []
    board_counter = 0
    
    # Use simpler, proven sorting strategy - largest area first
    sorted_parts = sorted(parts_list, key=lambda p: p.get_area_with_kerf(kerf), reverse=True)
    logger.info(f"Parts sorted by area (largest first)")
    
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
    
    # Process each part with enhanced algorithm
    for part in sorted_parts:
        placed = False
        
        # Create material variants
        material_variants = create_material_variants(
            part.material_details, user_upgrade_sequence, core_db
        )
        
        # Skip offcut consolidation as it was removing useful spaces
        # if len(global_offcuts) > 20:
        #     global_offcuts = consolidate_offcuts(global_offcuts)
        
        # Try existing offcuts with enhanced fitting
        for material_variant in material_variants:
            compatible_offcuts = [
                offcut for offcut in global_offcuts
                if can_upgrade_material(part.material_details, offcut.material_details, core_db)
            ]
            
            if compatible_offcuts:
                best_offcut, should_rotate, efficiency = find_best_fit_enhanced(part, compatible_offcuts, kerf)
                
                if best_offcut:  # Remove efficiency threshold that was too restrictive
                    # Find source board
                    source_board = None
                    for board in final_boards:
                        if best_offcut in board.available_rectangles:
                            source_board = board
                            break
                    
                    if source_board:
                        part_length, part_width = part.get_dimensions_for_placement(should_rotate)
                        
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
    
    logger.info(f"Enhanced optimization complete: {len(final_boards)} boards, "
               f"{len(unplaced_parts)} unplaced parts, cost reduced from {initial_cost:.2f} to {final_cost:.2f}")
    
    return final_boards, unplaced_parts, upgrade_summary, initial_cost, final_cost