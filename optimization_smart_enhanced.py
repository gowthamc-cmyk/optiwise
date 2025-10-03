"""
Smart enhanced optimization that applies specific improvements to the core algorithm.
"""
import logging
import random
from typing import List, Dict, Tuple
from data_models import Part, Board, Offcut, MaterialDetails
from optimization_core_fixed import (
    get_grade_level, can_upgrade_material, find_best_fit_offcut, 
    calculate_total_order_cost, create_new_board, create_material_variants
)

logger = logging.getLogger(__name__)

def sort_parts_smart(parts_list: List[Part], strategy: str) -> List[Part]:
    """Apply different sorting strategies to parts list."""
    parts = parts_list.copy()
    
    if strategy == "area_desc":
        # Largest area first
        parts.sort(key=lambda p: p.requested_length * p.requested_width, reverse=True)
    elif strategy == "material_grouped":
        # Group by material, largest within group
        material_groups = {}
        for part in parts:
            material = part.material_details.core_name
            if material not in material_groups:
                material_groups[material] = []
            material_groups[material].append(part)
        
        sorted_parts = []
        for material in sorted(material_groups.keys()):
            group = material_groups[material]
            group.sort(key=lambda p: p.requested_length * p.requested_width, reverse=True)
            sorted_parts.extend(group)
        parts = sorted_parts
    elif strategy == "square_first":
        # More square shapes first, then by area
        def square_priority(part):
            length, width = part.requested_length, part.requested_width
            aspect_ratio = max(length, width) / min(length, width)
            area = length * width
            return (aspect_ratio, -area)
        parts.sort(key=square_priority)
    elif strategy == "random_large":
        # Randomize order but keep larger parts toward front
        large_parts = [p for p in parts if p.requested_length * p.requested_width > 500000]
        small_parts = [p for p in parts if p.requested_length * p.requested_width <= 500000]
        random.shuffle(large_parts)
        random.shuffle(small_parts)
        large_parts.sort(key=lambda p: p.requested_length * p.requested_width, reverse=True)
        parts = large_parts + small_parts
    
    return parts

def run_single_optimization_pass(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                               user_upgrade_sequence_str: str, kerf: float) -> Tuple[List[Board], List[Part], float]:
    """Run a single optimization pass with enhanced logic."""
    logger.debug(f"Running optimization pass for {len(parts_list)} parts")
    
    # Parse upgrade sequence
    upgrade_sequence = [core.strip() for core in user_upgrade_sequence_str.split(',') if core.strip()]
    
    # Initialize
    boards = []
    unplaced_parts = []
    board_counter = 1
    
    # Phase 1: Initial placement with smart material selection
    for part in parts_list:
        placed = False
        
        # Create material variants for upgrade options
        material_variants = create_material_variants(part.material_details, upgrade_sequence, core_db)
        
        # Enhanced placement logic: try existing boards first with better fit scoring
        best_placement = None
        best_score = float('inf')
        
        for variant in material_variants:
            for board in boards:
                if board.material_details.core_name == variant.core_name:
                    best_offcut, should_rotate = find_best_fit_offcut(part, board.available_rectangles, kerf)
                    
                    if best_offcut:
                        # Calculate placement score (lower is better)
                        wasted_area = (best_offcut.length * best_offcut.width) - (part.requested_length * part.requested_width)
                        utilization = board.get_utilization_percentage()
                        upgrade_penalty = get_grade_level(variant.core_name, core_db) - get_grade_level(part.material_details.core_name, core_db)
                        
                        score = wasted_area + (100 - utilization) * 1000 + upgrade_penalty * 5000
                        
                        if score < best_score:
                            best_score = score
                            best_placement = (board, best_offcut, should_rotate, variant)
        
        # If we found a good placement, use it
        if best_placement:
            board, offcut, should_rotate, variant = best_placement
            part.material_details = variant  # Apply material upgrade
            success = board.place_part(part, offcut, should_rotate, offcut.x, offcut.y, core_db)
            if success:
                placed = True
        
        # If not placed, create new board with best material option
        if not placed:
            for variant in material_variants:
                try:
                    new_board = create_new_board(variant, core_db, board_counter, kerf)
                    best_offcut, should_rotate = find_best_fit_offcut(part, new_board.available_rectangles, kerf)
                    
                    if best_offcut:
                        part.material_details = variant  # Apply material upgrade
                        success = new_board.place_part(part, best_offcut, should_rotate,
                                                     best_offcut.x, best_offcut.y, core_db)
                        if success:
                            boards.append(new_board)
                            board_counter += 1
                            placed = True
                            break
                except Exception as e:
                    continue
        
        if not placed:
            unplaced_parts.append(part)
    
    # Phase 2: Enhanced post-processing
    improvements_made = True
    iteration = 0
    max_post_iterations = 3
    
    while improvements_made and iteration < max_post_iterations:
        improvements_made = False
        iteration += 1
        
        # Try to relocate parts to improve utilization
        for source_board in boards.copy():
            if source_board.get_utilization_percentage() < 70:  # Low utilization board
                parts_to_try = source_board.parts_on_board.copy()
                
                for part in parts_to_try:
                    # Try to place on other boards
                    for target_board in boards:
                        if target_board != source_board and target_board.material_details.core_name == part.material_details.core_name:
                            best_offcut, should_rotate = find_best_fit_offcut(part, target_board.available_rectangles, kerf)
                            
                            if best_offcut:
                                # Remove from source
                                source_board.parts_on_board.remove(part)
                                # Add to target
                                success = target_board.place_part(part, best_offcut, should_rotate,
                                                               best_offcut.x, best_offcut.y, core_db)
                                if success:
                                    improvements_made = True
                                    break
                                else:
                                    # Restore if failed
                                    source_board.parts_on_board.append(part)
        
        # Remove empty boards
        boards = [board for board in boards if len(board.parts_on_board) > 0]
    
    final_cost = calculate_total_order_cost(boards, core_db, laminate_db)
    return boards, unplaced_parts, final_cost

def run_smart_enhanced_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                                  user_upgrade_sequence_str: str, kerf: float = 4.4,
                                  max_attempts: int = 5) -> Tuple[List[Board], List[Part], Dict, float, float]:
    """
    Run smart enhanced optimization with multiple strategic approaches.
    """
    logger.info(f"Starting smart enhanced optimization with {max_attempts} attempts")
    
    strategies = ["area_desc", "material_grouped", "square_first", "random_large"]
    if max_attempts > 4:
        strategies.extend(["area_desc"] * (max_attempts - 4))  # Repeat best strategy
    
    best_boards = None
    best_unplaced = []
    best_cost = float('inf')
    initial_cost = 0
    
    for attempt in range(max_attempts):
        strategy = strategies[attempt % len(strategies)]
        logger.info(f"Attempt {attempt + 1}: Using {strategy} strategy")
        
        # Sort parts according to strategy
        sorted_parts = sort_parts_smart(parts_list, strategy)
        
        try:
            boards, unplaced, cost = run_single_optimization_pass(
                sorted_parts, core_db, laminate_db, user_upgrade_sequence_str, kerf
            )
            
            if attempt == 0:
                initial_cost = cost
            
            logger.info(f"Attempt {attempt + 1}: {len(boards)} boards, ₹{cost:.2f}")
            
            # Check if this is the best result
            if len(boards) < len(best_boards or []) or (len(boards) == len(best_boards or []) and cost < best_cost):
                best_boards = boards
                best_unplaced = unplaced
                best_cost = cost
                logger.info(f"New best result: {len(boards)} boards, ₹{cost:.2f}")
        
        except Exception as e:
            logger.warning(f"Attempt {attempt + 1} failed: {e}")
            continue
    
    if not best_boards:
        logger.error("All optimization attempts failed")
        return [], parts_list, {}, 0, 0
    
    # Generate upgrade summary
    upgraded_parts = []
    for board in best_boards:
        for part in board.parts_on_board:
            if hasattr(part, 'is_upgraded') and part.is_upgraded:
                upgraded_parts.append({
                    'part_id': part.id,
                    'original_material': part.material_details.core_name,
                    'upgraded_material': getattr(part, 'assigned_material_details', part.material_details).core_name,
                    'cost_impact': 0.0
                })
    
    upgrade_summary = {
        'upgrades': upgraded_parts,
        'total_upgrades': len(upgraded_parts),
        'cost_savings': initial_cost - best_cost,
        'attempts_completed': max_attempts,
        'final_board_count': len(best_boards)
    }
    
    logger.info(f"Smart enhanced optimization complete: {len(best_boards)} boards, {len(upgraded_parts)} upgrades")
    logger.info(f"Final cost: ₹{best_cost:.2f}, Total savings: ₹{initial_cost - best_cost:.2f}")
    
    return best_boards, best_unplaced, upgrade_summary, initial_cost, best_cost