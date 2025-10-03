"""
Comprehensive optimization with systematic relocation and board elimination.
Addresses the flaws identified in the previous algorithm.
"""
import logging
from typing import List, Dict, Tuple, Optional, Set
from data_models import Part, Board, Offcut, MaterialDetails
from optimization_core_fixed import (
    run_optimization, can_upgrade_material, find_best_fit_offcut, 
    calculate_total_order_cost, get_grade_level
)

logger = logging.getLogger(__name__)

def analyze_all_upgrade_opportunities(boards: List[Board], core_db: Dict) -> List[Dict]:
    """
    Systematically analyze ALL upgrade opportunities across boards.
    
    Returns:
        List of upgrade opportunities with detailed analysis
    """
    opportunities = []
    
    # Group boards by core material for cross-material analysis
    boards_by_core = {}
    for board in boards:
        core_name = board.material_details.core_name
        if core_name not in boards_by_core:
            boards_by_core[core_name] = []
        boards_by_core[core_name].append(board)
    
    # Find all lower-grade materials that could be upgraded
    core_grades = {}
    for core_name in core_db:
        core_grades[core_name] = get_grade_level(core_name, core_db)
    
    # For each part on lower-grade boards, check if it can move to higher-grade boards
    for source_core in boards_by_core:
        source_grade = core_grades[source_core]
        
        for target_core in boards_by_core:
            target_grade = core_grades[target_core]
            
            # Only consider upgrades (higher grade)
            if target_grade <= source_grade:
                continue
                
            logger.info(f"Analyzing upgrade from {source_core} (grade {source_grade}) to {target_core} (grade {target_grade})")
            
            # Check each part on source boards
            for source_board in boards_by_core[source_core]:
                for part in source_board.parts_on_board:
                    # Check if this part can fit on any target board
                    for target_board in boards_by_core[target_core]:
                        # Must have same laminate and thickness for compatibility
                        if (part.material_details.top_laminate_name == target_board.material_details.top_laminate_name and
                            part.material_details.thickness == target_board.material_details.thickness):
                            
                            # Check if there's space
                            best_offcut, should_rotate = find_best_fit_offcut(part, target_board.offcuts, target_board.kerf)
                            
                            if best_offcut:
                                opportunities.append({
                                    'part_id': part.id,
                                    'part': part,
                                    'source_board': source_board,
                                    'target_board': target_board,
                                    'source_core': source_core,
                                    'target_core': target_core,
                                    'grade_improvement': target_grade - source_grade,
                                    'offcut': best_offcut,
                                    'rotate': should_rotate,
                                    'area': part.requested_length * part.requested_width
                                })
                                logger.info(f"Found opportunity: {part.id} from {source_board.id} to {target_board.id}")
    
    return opportunities

def calculate_board_elimination_potential(boards: List[Board], opportunities: List[Dict]) -> Dict:
    """
    Calculate which boards could be eliminated through relocations.
    
    Returns:
        Dictionary with elimination analysis
    """
    board_utilization = {}
    
    # Calculate current utilization and parts that could be moved
    for board in boards:
        total_area = board.total_length * board.total_width
        used_area = sum(part.requested_length * part.requested_width for part in board.parts_on_board)
        remaining_area = total_area - used_area
        
        # Find parts that could be relocated from this board
        relocatable_area = 0
        relocatable_parts = []
        
        for opp in opportunities:
            if opp['source_board'] == board:
                relocatable_area += opp['area']
                relocatable_parts.append(opp['part_id'])
        
        board_utilization[board.id] = {
            'board': board,
            'total_area': total_area,
            'used_area': used_area,
            'remaining_area': remaining_area,
            'relocatable_area': relocatable_area,
            'relocatable_parts': relocatable_parts,
            'could_eliminate': relocatable_area >= (used_area * 0.8)  # If 80%+ can be moved
        }
        
        logger.info(f"Board {board.id}: Used={used_area/1000000:.2f}m², Relocatable={relocatable_area/1000000:.2f}m², Could eliminate={board_utilization[board.id]['could_eliminate']}")
    
    return board_utilization

def prioritize_relocations(opportunities: List[Dict], board_utilization: Dict) -> List[Dict]:
    """
    Prioritize relocations to maximize board elimination.
    
    Returns:
        Sorted list of relocations by priority
    """
    # Score each opportunity
    for opp in opportunities:
        score = 0
        
        # Higher grade improvement = better
        score += opp['grade_improvement'] * 100
        
        # Moving from boards that could be eliminated = much better
        source_board_id = opp['source_board'].id
        if board_utilization[source_board_id]['could_eliminate']:
            score += 1000
        
        # Larger parts = better space utilization
        score += opp['area'] / 1000
        
        opp['priority_score'] = score
    
    # Sort by priority score (highest first)
    return sorted(opportunities, key=lambda x: x['priority_score'], reverse=True)

def execute_systematic_relocations(boards: List[Board], core_db: Dict, kerf: float) -> Tuple[List[Board], int, List[str]]:
    """
    Execute systematic relocations to maximize board elimination.
    
    Returns:
        (updated_boards, boards_eliminated, relocation_log)
    """
    relocation_log = []
    boards_eliminated = 0
    
    # Step 1: Analyze all upgrade opportunities
    logger.info("Step 1: Analyzing all upgrade opportunities")
    opportunities = analyze_all_upgrade_opportunities(boards, core_db)
    logger.info(f"Found {len(opportunities)} upgrade opportunities")
    
    # Step 2: Calculate board elimination potential
    logger.info("Step 2: Calculating board elimination potential")
    board_utilization = calculate_board_elimination_potential(boards, opportunities)
    
    # Step 3: Prioritize relocations
    logger.info("Step 3: Prioritizing relocations")
    prioritized_moves = prioritize_relocations(opportunities, board_utilization)
    
    # Step 4: Execute relocations
    logger.info("Step 4: Executing relocations")
    executed_moves = 0
    
    for move in prioritized_moves[:10]:  # Limit to top 10 moves to avoid infinite loops
        part = move['part']
        source_board = move['source_board']
        target_board = move['target_board']
        
        # Try to execute the move
        try:
            # Remove part from source (simplified - just remove from parts list)
            if part in source_board.parts_on_board:
                source_board.parts_on_board.remove(part)
                
                # Try to place on target
                success = target_board.place_part(
                    part, move['offcut'], move['rotate'], 
                    move['offcut'].x, move['offcut'].y, core_db
                )
                
                if success:
                    executed_moves += 1
                    log_entry = f"✓ Moved {part.id} from {source_board.id} to {target_board.id} (upgrade: {move['source_core']} → {move['target_core']})"
                    relocation_log.append(log_entry)
                    logger.info(log_entry)
                    
                    # Mark as upgraded
                    part.is_upgraded = True
                else:
                    # Restore part if move failed
                    source_board.parts_on_board.append(part)
                    logger.warning(f"Failed to move {part.id}, restored to source board")
                    
        except Exception as e:
            logger.error(f"Error moving {part.id}: {e}")
            # Restore part if there was an error
            if part not in source_board.parts_on_board:
                source_board.parts_on_board.append(part)
    
    # Step 5: Remove empty boards
    logger.info("Step 5: Removing empty boards")
    remaining_boards = []
    
    for board in boards:
        if len(board.parts_on_board) == 0:
            boards_eliminated += 1
            log_entry = f"✓ Eliminated empty board: {board.id}"
            relocation_log.append(log_entry)
            logger.info(log_entry)
        else:
            remaining_boards.append(board)
    
    logger.info(f"Relocation summary: {executed_moves} moves, {boards_eliminated} boards eliminated")
    
    return remaining_boards, boards_eliminated, relocation_log

def run_comprehensive_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                                 user_upgrade_sequence_str: str, kerf: float = 4.4) -> Tuple[
    List[Board], List[Part], Dict, float, float, List[str]]:
    """
    Run comprehensive optimization with systematic relocation.
    
    Returns:
        (final_boards, unplaced_parts, upgrade_summary, initial_cost, final_cost, relocation_log)
    """
    logger.info("Starting comprehensive optimization with systematic relocation")
    
    # Phase 1: Standard optimization
    logger.info("Phase 1: Standard optimization")
    boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = run_optimization(
        parts_list, core_db, laminate_db, user_upgrade_sequence_str, kerf
    )
    
    initial_board_count = len(boards)
    logger.info(f"Phase 1 complete: {initial_board_count} boards")
    
    # Phase 2: Systematic relocation
    logger.info("Phase 2: Systematic relocation and board elimination")
    boards, boards_eliminated, relocation_log = execute_systematic_relocations(boards, core_db, kerf)
    
    final_board_count = len(boards)
    logger.info(f"Phase 2 complete: {final_board_count} boards (eliminated {boards_eliminated})")
    
    # Update final cost after board elimination
    final_cost = calculate_total_order_cost(boards, core_db, laminate_db)
    
    relocation_log.insert(0, f"Comprehensive optimization complete:")
    relocation_log.insert(1, f"Initial boards: {initial_board_count}")
    relocation_log.insert(2, f"Final boards: {final_board_count}")
    relocation_log.insert(3, f"Boards eliminated: {boards_eliminated}")
    
    return boards, unplaced_parts, upgrade_summary, initial_cost, final_cost, relocation_log