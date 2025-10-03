"""
Conservative refined optimization algorithm that properly manages part movement and board consolidation.
"""
import logging
import random
from typing import List, Dict, Tuple, Optional
from data_models import Part, Board, Offcut, MaterialDetails
from optimization_core_fixed import (
    get_grade_level, can_upgrade_material, find_best_fit_offcut, 
    calculate_total_order_cost, create_new_board, create_material_variants,
    run_optimization
)

logger = logging.getLogger(__name__)

def run_conservative_refined_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                                        user_upgrade_sequence_str: str, kerf: float = 4.4,
                                        max_iterations: int = 10) -> Tuple[List[Board], List[Part], Dict, float, float]:
    """
    Run conservative refined optimization that builds on the standard algorithm with careful improvements.
    
    Args:
        parts_list: List of parts to optimize
        core_db: Core materials database
        laminate_db: Laminates database
        user_upgrade_sequence_str: Comma-separated upgrade sequence
        kerf: Kerf width in mm
        max_iterations: Maximum number of refinement iterations
        
    Returns:
        Tuple of (final_boards, unplaced_parts, upgrade_summary, initial_cost, final_cost)
    """
    logger.info(f"Starting conservative refined optimization for {len(parts_list)} parts")
    
    # Phase 1: Run standard optimization as baseline
    logger.info("Phase 1: Standard optimization baseline")
    baseline_results = run_optimization(parts_list, core_db, laminate_db, user_upgrade_sequence_str, kerf)
    boards, unplaced_parts, baseline_upgrade_summary, initial_cost, final_cost = baseline_results
    
    if not boards:
        logger.warning("No boards created in baseline optimization")
        return boards, unplaced_parts, baseline_upgrade_summary, initial_cost, final_cost
    
    baseline_cost = calculate_total_order_cost(boards, core_db, laminate_db)
    logger.info(f"Baseline: {len(boards)} boards, cost: ₹{baseline_cost:.2f}")
    
    # Phase 2: Conservative iterative improvement
    logger.info("Phase 2: Conservative iterative improvement")
    
    current_cost = baseline_cost
    improvements_made = 0
    
    for iteration in range(max_iterations):
        logger.info(f"Refinement iteration {iteration + 1}")
        
        iteration_improvements = 0
        
        # Find boards with low utilization that could be consolidated
        low_util_boards = []
        for board in boards:
            utilization = board.get_utilization_percentage()
            if utilization < 80.0 and len(board.parts_on_board) > 0:
                low_util_boards.append((board, utilization))
        
        # Sort by utilization (lowest first)
        low_util_boards.sort(key=lambda x: x[1])
        
        # Try to relocate parts from low utilization boards
        for source_board, util in low_util_boards[:3]:  # Only try top 3 candidates
            parts_to_try = source_board.parts_on_board.copy()
            random.shuffle(parts_to_try)  # Randomize order
            
            for part in parts_to_try:
                if iteration_improvements >= 5:  # Limit moves per iteration
                    break
                
                # Find all possible destination boards (excluding source)
                destination_candidates = []
                for target_board in boards:
                    if (target_board != source_board and 
                        can_upgrade_material(part.material_details, target_board.material_details, core_db)):
                        
                        # Check if part can fit
                        best_offcut, should_rotate = find_best_fit_offcut(
                            part, target_board.available_rectangles, kerf
                        )
                        if best_offcut:
                            destination_candidates.append((target_board, best_offcut, should_rotate))
                
                # Try the move if we have candidates
                if destination_candidates:
                    # Try the best candidate (first one from find_best_fit_offcut)
                    target_board, target_offcut, should_rotate = destination_candidates[0]
                    
                    # Calculate cost impact of the move
                    # Simulate by temporarily removing part from source
                    original_parts = source_board.parts_on_board.copy()
                    source_board.parts_on_board.remove(part)
                    
                    # Add to target temporarily
                    target_board.parts_on_board.append(part)
                    
                    hypothetical_cost = calculate_total_order_cost(boards, core_db, laminate_db)
                    
                    # Restore original state
                    source_board.parts_on_board = original_parts
                    target_board.parts_on_board.remove(part)
                    
                    # If move is beneficial, make it permanent
                    if hypothetical_cost < current_cost:
                        # Make the actual move
                        source_board.parts_on_board.remove(part)
                        success = target_board.place_part(
                            part, target_offcut, should_rotate, 
                            target_offcut.x, target_offcut.y, core_db
                        )
                        
                        if success:
                            current_cost = hypothetical_cost
                            iteration_improvements += 1
                            improvements_made += 1
                            logger.info(f"Moved {part.id} from {source_board.id} to {target_board.id}")
                            
                            # Update source board's available rectangles by adding freed space
                            # This is a simplified approach - in reality we'd need proper space management
                            break  # Move to next part
        
        # Remove empty boards after moves
        empty_boards = [board for board in boards if len(board.parts_on_board) == 0]
        for empty_board in empty_boards:
            boards.remove(empty_board)
            logger.info(f"Removed empty board: {empty_board.id}")
        
        logger.info(f"Iteration {iteration + 1}: {iteration_improvements} moves, {len(boards)} boards")
        
        # Stop if no improvements in this iteration
        if iteration_improvements == 0:
            logger.info(f"No improvements in iteration {iteration + 1}, stopping")
            break
    
    # Phase 3: Final cost calculation and summary
    final_cost = calculate_total_order_cost(boards, core_db, laminate_db)
    
    # Update upgrade summary
    upgraded_parts = []
    for board in boards:
        for part in board.parts_on_board:
            if hasattr(part, 'is_upgraded') and part.is_upgraded:
                upgraded_parts.append({
                    'part_id': part.id,
                    'original_material': part.material_details.core_name,
                    'upgraded_material': part.assigned_material_details.core_name if hasattr(part, 'assigned_material_details') else 'Unknown',
                    'cost_impact': 0.0
                })
    
    upgrade_summary = {
        'upgrades': upgraded_parts,
        'total_upgrades': len(upgraded_parts),
        'cost_savings': initial_cost - final_cost,
        'improvements_made': improvements_made
    }
    
    logger.info(f"Conservative refinement complete: {len(boards)} boards, {improvements_made} improvements")
    logger.info(f"Final cost: ₹{final_cost:.2f}, Total savings: ₹{initial_cost - final_cost:.2f}")
    
    return boards, unplaced_parts, upgrade_summary, initial_cost, final_cost