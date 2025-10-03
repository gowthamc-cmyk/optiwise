"""
Refined core optimization logic with aggressive iterative refinement process.
Implements dynamic termination, randomized part re-evaluation, and intelligent offcut consolidation.
"""
import logging
import random
from typing import List, Dict, Tuple, Optional, Set
from data_models import Part, Board, Offcut, MaterialDetails
from optimization_core_fixed import (
    get_grade_level, can_upgrade_material, find_best_fit_offcut, 
    calculate_total_order_cost, create_new_board, create_material_variants
)

logger = logging.getLogger(__name__)

def clean_and_consolidate_offcuts(offcuts: List[Offcut], min_usable_area: float = 10000) -> List[Offcut]:
    """
    Clean up and consolidate the global offcut pool.
    
    Args:
        offcuts: List of offcuts to clean
        min_usable_area: Minimum area for an offcut to be considered usable (in mm²)
        
    Returns:
        Cleaned and consolidated list of offcuts
    """
    # Remove tiny unusable offcuts
    usable_offcuts = [offcut for offcut in offcuts if offcut.get_area() >= min_usable_area]
    
    # Sort by area (largest first) for better placement opportunities
    usable_offcuts.sort(key=lambda x: x.get_area(), reverse=True)
    
    return usable_offcuts

def collect_all_offcuts(boards: List[Board]) -> List[Offcut]:
    """
    Collect all available offcuts from all boards.
    
    Args:
        boards: List of boards to collect offcuts from
        
    Returns:
        List of all available offcuts
    """
    all_offcuts = []
    for board in boards:
        all_offcuts.extend(board.available_rectangles)
    return all_offcuts

def get_upgrade_priority(core_name: str, core_db: Dict) -> int:
    """
    Get upgrade priority for a core material (lower is better).
    
    Args:
        core_name: Name of the core material
        core_db: Core materials database
        
    Returns:
        Priority value (lower = higher priority)
    """
    try:
        return get_grade_level(core_name, core_db)
    except KeyError:
        return 999  # Unknown materials get lowest priority

def sort_candidate_offcuts(offcuts: List[Offcut], part: Part, core_db: Dict) -> List[Offcut]:
    """
    Sort candidate offcuts using refined criteria for optimal placement.
    
    Args:
        offcuts: List of candidate offcuts
        part: Part to be placed
        core_db: Core materials database
        
    Returns:
        Sorted list of offcuts (best candidates first)
    """
    def sort_key(offcut):
        # Primary: upgrade priority (ascending - prefer same grade, then minimal upgrade)
        upgrade_priority = get_upgrade_priority(offcut.material_details.core_name, core_db)
        
        # Secondary: area (ascending - prefer best fit)
        area = offcut.length * offcut.width
        
        # Tertiary: aspect ratio preference (prefer more square shapes)
        aspect_ratio = max(offcut.length, offcut.width) / min(offcut.length, offcut.width)
        
        return (upgrade_priority, area, aspect_ratio)
    
    return sorted(offcuts, key=sort_key)

def simulate_part_placement(part: Part, offcut: Offcut, boards: List[Board], 
                          core_db: Dict, laminate_db: Dict, kerf: float) -> Tuple[bool, float, List[Board]]:
    """
    Simulate placing a part on an offcut and calculate the hypothetical total cost.
    
    Args:
        part: Part to simulate placing
        offcut: Target offcut for placement
        boards: Current list of boards
        core_db: Core materials database
        laminate_db: Laminates database
        kerf: Kerf width
        
    Returns:
        Tuple of (success, hypothetical_cost, updated_boards)
    """
    # Create a deep copy simulation environment
    sim_boards = []
    target_board = None
    
    # Find the target board and copy all boards
    for board in boards:
        if board.id == offcut.source_board_id:
            target_board = board
            break
    
    if not target_board:
        return False, float('inf'), boards
    
    # Check if part can fit in the offcut
    can_fit_normal = offcut.can_fit_part(part, kerf, rotated=False)
    can_fit_rotated = part.can_rotate() and offcut.can_fit_part(part, kerf, rotated=True)
    
    if not (can_fit_normal or can_fit_rotated):
        return False, float('inf'), boards
    
    # Check material compatibility
    if not can_upgrade_material(part.material_details, offcut.material_details, core_db):
        return False, float('inf'), boards
    
    # Determine rotation
    use_rotation = can_fit_rotated and not can_fit_normal
    
    # Simulate the placement
    success = target_board.place_part(part, offcut, use_rotation, offcut.x, offcut.y, core_db)
    
    if success:
        # Calculate hypothetical cost
        hypothetical_cost = calculate_total_order_cost(boards, core_db, laminate_db)
        return True, hypothetical_cost, boards
    
    return False, float('inf'), boards

def run_refined_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                           user_upgrade_sequence_str: str, kerf: float = 4.4,
                           max_iterations: int = 15) -> Tuple[List[Board], List[Part], Dict, float, float]:
    """
    Run refined optimization with aggressive iterative refinement process.
    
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
    logger.info(f"Starting refined optimization for {len(parts_list)} parts")
    logger.info(f"Max iterations: {max_iterations}")
    
    # Phase A: Initial placement
    logger.info("Phase A: Initial placement")
    
    # Parse upgrade sequence
    upgrade_sequence = [core.strip() for core in user_upgrade_sequence_str.split(',') if core.strip()]
    
    # Sort parts by area (largest first) - best-fit-decreasing
    sorted_parts = sorted(parts_list, key=lambda p: p.requested_length * p.requested_width, reverse=True)
    
    # Initial placement
    boards = []
    unplaced_parts = []
    board_counter = 1
    
    for part in sorted_parts:
        placed = False
        
        # Create material variants for upgrade options
        material_variants = create_material_variants(part.material_details, upgrade_sequence, core_db)
        
        # Try placing on existing boards first
        for variant in material_variants:
            if placed:
                break
                
            for board in boards:
                if board.material_details.core_name == variant.core_name:
                    best_offcut, should_rotate = find_best_fit_offcut(part, board.available_rectangles, kerf)
                    
                    if best_offcut:
                        success = board.place_part(part, best_offcut, should_rotate, 
                                                 best_offcut.x, best_offcut.y, core_db)
                        if success:
                            placed = True
                            break
        
        # If not placed, create new board
        if not placed:
            for variant in material_variants:
                try:
                    new_board = create_new_board(variant, core_db, board_counter, kerf)
                    best_offcut, should_rotate = find_best_fit_offcut(part, new_board.available_rectangles, kerf)
                    
                    if best_offcut:
                        success = new_board.place_part(part, best_offcut, should_rotate,
                                                     best_offcut.x, best_offcut.y, core_db)
                        if success:
                            boards.append(new_board)
                            board_counter += 1
                            placed = True
                            break
                except Exception as e:
                    logger.warning(f"Could not create board for variant {variant.core_name}: {e}")
                    continue
        
        if not placed:
            unplaced_parts.append(part)
    
    initial_cost = calculate_total_order_cost(boards, core_db, laminate_db)
    logger.info(f"Phase A complete: {len(boards)} boards, {len(unplaced_parts)} unplaced parts")
    logger.info(f"Initial cost: ₹{initial_cost:.2f}")
    
    # Phase B: Aggressive iterative refinement
    logger.info("Phase B: Aggressive iterative refinement")
    
    current_total_cost = initial_cost
    iteration = 0
    
    while iteration < max_iterations:
        iteration += 1
        logger.info(f"Starting refinement iteration {iteration}")
        
        improvement_found_in_pass = False
        
        # Create list of all currently placed parts for re-evaluation
        parts_to_re_evaluate = []
        for board in boards:
            parts_to_re_evaluate.extend(board.parts_on_board.copy())
        
        # Randomly shuffle to break deterministic patterns
        random.shuffle(parts_to_re_evaluate)
        
        # Prioritize parts on low-utilization boards
        def utilization_priority(part):
            # Find the board this part is on
            for board in boards:
                if part in board.parts_on_board:
                    return board.get_utilization_percentage()
            return 100.0  # Default high utilization if board not found
        
        # Sort by utilization (lowest first) for better consolidation opportunities
        parts_to_re_evaluate.sort(key=utilization_priority)
        
        parts_moved_this_iteration = 0
        
        for part_to_move in parts_to_re_evaluate:
            # Find current board
            current_board = None
            for board in boards:
                if part_to_move in board.parts_on_board:
                    current_board = board
                    break
            
            if not current_board:
                continue
            
            # Temporarily unplace the part
            if not current_board.unplace_part(part_to_move):
                continue
            
            # Collect all candidate offcuts from all boards
            all_offcuts = collect_all_offcuts(boards)
            all_offcuts = clean_and_consolidate_offcuts(all_offcuts)
            
            # Filter offcuts that can fit the part and are material compatible
            compatible_offcuts = []
            for offcut in all_offcuts:
                if can_upgrade_material(part_to_move.material_details, offcut.material_details, core_db):
                    if (offcut.can_fit_part(part_to_move, kerf, rotated=False) or 
                        (part_to_move.can_rotate() and offcut.can_fit_part(part_to_move, kerf, rotated=True))):
                        compatible_offcuts.append(offcut)
            
            # Sort candidate offcuts using refined criteria
            sorted_candidates = sort_candidate_offcuts(compatible_offcuts, part_to_move, core_db)
            
            best_candidate = None
            best_cost = current_total_cost
            best_rotation = False
            
            # Evaluate each candidate
            for candidate_offcut in sorted_candidates[:10]:  # Limit evaluation to top 10 candidates
                # Find the board for this offcut
                target_board = None
                for board in boards:
                    if board.id == candidate_offcut.source_board_id:
                        target_board = board
                        break
                
                if not target_board:
                    continue
                
                # Check if part fits
                can_fit_normal = candidate_offcut.can_fit_part(part_to_move, kerf, rotated=False)
                can_fit_rotated = (part_to_move.can_rotate() and 
                                 candidate_offcut.can_fit_part(part_to_move, kerf, rotated=True))
                
                if not (can_fit_normal or can_fit_rotated):
                    continue
                
                # Determine rotation
                use_rotation = can_fit_rotated and not can_fit_normal
                
                # Simulate placement and calculate cost
                success = target_board.place_part(part_to_move, candidate_offcut, use_rotation,
                                                candidate_offcut.x, candidate_offcut.y, core_db)
                
                if success:
                    hypothetical_cost = calculate_total_order_cost(boards, core_db, laminate_db)
                    
                    if hypothetical_cost < best_cost:
                        best_candidate = candidate_offcut
                        best_cost = hypothetical_cost
                        best_rotation = use_rotation
                    
                    # Unplace the part to try other candidates
                    target_board.unplace_part(part_to_move)
            
            # Make the best move or restore original position
            if best_candidate and best_cost < current_total_cost:
                # Place part on best candidate
                target_board = None
                for board in boards:
                    if board.id == best_candidate.source_board_id:
                        target_board = board
                        break
                
                if target_board and target_board != current_board:  # Only move to different boards
                    success = target_board.place_part(part_to_move, best_candidate, best_rotation,
                                                    best_candidate.x, best_candidate.y, core_db)
                    if success:
                        current_total_cost = best_cost
                        improvement_found_in_pass = True
                        parts_moved_this_iteration += 1
                        logger.info(f"Moved {part_to_move.id} from {current_board.id} to {target_board.id}, cost: ₹{current_total_cost:.2f}")
                        break  # Move to next part after successful move
                    else:
                        # Restore to original position - find a suitable offcut
                        restore_offcut = None
                        for offcut in current_board.available_rectangles:
                            if offcut.can_fit_part(part_to_move, kerf, rotated=False):
                                restore_offcut = offcut
                                break
                        
                        if restore_offcut:
                            current_board.place_part(part_to_move, restore_offcut, False, 
                                                   restore_offcut.x, restore_offcut.y, core_db)
                        else:
                            # Create a new offcut for restoration if needed
                            temp_offcut = Offcut(
                                offcut_id=f"temp_restore_{current_board.id}",
                                x=0, y=0,
                                length=part_to_move.requested_length + kerf,
                                width=part_to_move.requested_width + kerf,
                                material_details=current_board.material_details,
                                source_board_id=current_board.id
                            )
                            current_board.available_rectangles.append(temp_offcut)
                            current_board.place_part(part_to_move, temp_offcut, False, 0, 0, core_db)
                else:
                    # Restore to original position - find a suitable offcut
                    restore_offcut = None
                    for offcut in current_board.available_rectangles:
                        if offcut.can_fit_part(part_to_move, kerf, rotated=False):
                            restore_offcut = offcut
                            break
                    
                    if restore_offcut:
                        current_board.place_part(part_to_move, restore_offcut, False, 
                                               restore_offcut.x, restore_offcut.y, core_db)
                    else:
                        # Create a new offcut for restoration if needed
                        temp_offcut = Offcut(
                            offcut_id=f"temp_restore_{current_board.id}",
                            x=0, y=0,
                            length=part_to_move.requested_length + kerf,
                            width=part_to_move.requested_width + kerf,
                            material_details=current_board.material_details,
                            source_board_id=current_board.id
                        )
                        current_board.available_rectangles.append(temp_offcut)
                        current_board.place_part(part_to_move, temp_offcut, False, 0, 0, core_db)
            else:
                # Restore to original position - find a suitable offcut
                restore_offcut = None
                for offcut in current_board.available_rectangles:
                    if offcut.can_fit_part(part_to_move, kerf, rotated=False):
                        restore_offcut = offcut
                        break
                
                if restore_offcut:
                    current_board.place_part(part_to_move, restore_offcut, False,
                                           restore_offcut.x, restore_offcut.y, core_db)
                else:
                    # Create a new offcut for restoration if needed
                    temp_offcut = Offcut(
                        offcut_id=f"temp_restore_{current_board.id}",
                        x=0, y=0,
                        length=part_to_move.requested_length + kerf,
                        width=part_to_move.requested_width + kerf,
                        material_details=current_board.material_details,
                        source_board_id=current_board.id
                    )
                    current_board.available_rectangles.append(temp_offcut)
                    current_board.place_part(part_to_move, temp_offcut, False, 0, 0, core_db)
        
        # Remove empty boards
        empty_boards = [board for board in boards if len(board.parts_on_board) == 0]
        for empty_board in empty_boards:
            boards.remove(empty_board)
            logger.info(f"Removed empty board: {empty_board.id}")
        
        logger.info(f"Iteration {iteration} complete: {parts_moved_this_iteration} parts moved, "
                   f"cost: ₹{current_total_cost:.2f}, {len(boards)} boards")
        
        # Check for convergence
        if not improvement_found_in_pass:
            logger.info(f"Convergence reached after {iteration} iterations")
            break
    
    # Phase C: Final cleanup
    logger.info("Phase C: Final cleanup")
    
    # Remove any remaining empty boards
    boards = [board for board in boards if len(board.parts_on_board) > 0]
    
    # Calculate final metrics
    final_cost = calculate_total_order_cost(boards, core_db, laminate_db)
    
    # Generate upgrade summary
    upgrade_summary = {}
    upgraded_parts = []
    for board in boards:
        for part in board.parts_on_board:
            if hasattr(part, 'is_upgraded') and part.is_upgraded:
                upgraded_parts.append({
                    'part_id': part.id,
                    'original_material': part.material_details.core_name,
                    'upgraded_material': part.assigned_material_details.core_name if hasattr(part, 'assigned_material_details') else 'Unknown',
                    'cost_impact': 0.0  # Would need more detailed calculation
                })
    
    upgrade_summary['upgrades'] = upgraded_parts
    upgrade_summary['total_upgrades'] = len(upgraded_parts)
    upgrade_summary['cost_savings'] = initial_cost - final_cost
    
    logger.info(f"Refined optimization complete: {len(boards)} boards, {len(unplaced_parts)} unplaced parts")
    logger.info(f"Final cost: ₹{final_cost:.2f}, Total savings: ₹{initial_cost - final_cost:.2f}")
    
    return boards, unplaced_parts, upgrade_summary, initial_cost, final_cost