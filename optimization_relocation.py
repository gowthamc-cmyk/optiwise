"""
Simplified relocation-based optimization that focuses on the specific placement improvements identified.
"""
import logging
from typing import List, Dict, Tuple, Optional
from data_models import Part, Board, Offcut, MaterialDetails
from optimization_core_fixed import (
    run_optimization, can_upgrade_material, find_best_fit_offcut
)

logger = logging.getLogger(__name__)

def analyze_placement_opportunities(boards: List[Board], kerf: float, core_db: Dict) -> List[Dict]:
    """Analyze current placement and find specific improvement opportunities."""
    opportunities = []
    
    # Look for parts on underutilized boards that could fit better elsewhere
    for source_board in boards:
        if source_board.get_utilization_percentage() < 70:  # Focus on low utilization boards
            for target_board in boards:
                if target_board != source_board and target_board.available_rectangles:
                    largest_offcut = max(target_board.available_rectangles, key=lambda o: o.get_area())
                    
                    # Look for parts on source board that could fit in target board's largest space
                    for part in source_board.parts_on_board:
                        if can_upgrade_material(part.material_details, largest_offcut.material_details, core_db):
                            # Check both orientations
                            for rotated in [False, True] if part.can_rotate() else [False]:
                                if largest_offcut.can_fit_part(part, kerf, rotated):
                                    opportunity = {
                                        'part_id': part.id,
                                        'from_board': source_board.id,
                                        'to_board': target_board.id,
                                        'from_utilization': source_board.get_utilization_percentage(),
                                        'to_utilization': target_board.get_utilization_percentage(),
                                        'benefit_score': source_board.get_utilization_percentage() - target_board.get_utilization_percentage()
                                    }
                                    opportunities.append(opportunity)
                                    break
    
    # Sort by benefit score (higher is better - moving from low util to high util)
    opportunities.sort(key=lambda x: x['benefit_score'], reverse=True)
    return opportunities

def run_relocation_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                               user_upgrade_sequence_str: str, kerf: float = 4.4) -> Tuple[
                                   List[Board], List[Part], List[Dict], float, float]:
    """
    Optimization with post-processing relocation analysis.
    """
    logger.info(f"Starting relocation optimization for {len(parts_list)} parts")
    
    # Phase 1: Run standard optimization
    logger.info("Phase 1: Standard optimization")
    boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = run_optimization(
        parts_list, core_db, laminate_db, user_upgrade_sequence_str, kerf
    )
    
    initial_board_count = len(boards)
    logger.info(f"Phase 1 complete: {initial_board_count} boards")
    
    # Phase 2: Analyze placement opportunities
    logger.info("Phase 2: Analyzing placement opportunities")
    opportunities = analyze_placement_opportunities(boards, kerf, core_db)
    
    logger.info(f"Found {len(opportunities)} potential relocation opportunities:")
    for i, opp in enumerate(opportunities[:10]):  # Log top 10
        logger.info(f"  {i+1}. Part {opp['part_id']}: {opp['from_board']} ({opp['from_utilization']:.1f}%) → {opp['to_board']} ({opp['to_utilization']:.1f}%)")
    
    # Phase 3: Report findings (analysis only for now)
    if opportunities:
        logger.info(f"Relocation optimization identified {len(opportunities)} improvement opportunities")
        logger.info("These represent potential moves that could improve board utilization")
        
        # Detailed analysis for specific parts mentioned by user
        target_parts = ['HY2540189697T143', 'HY2540189697T021', 'HY2540189697T192']
        logger.info(f"Detailed analysis for specific parts:")
        
        for target_part in target_parts:
            # Find where this part is currently placed
            current_board = None
            current_part = None
            for board in boards:
                for part in board.parts_on_board:
                    if target_part in part.id:
                        current_board = board
                        current_part = part
                        break
                if current_part:
                    break
            
            if current_part and current_board:
                logger.info(f"Part {target_part} is currently on {current_board.id} (utilization: {current_board.get_utilization_percentage():.1f}%)")
                
                # Check ALL boards for potential fits
                possible_moves = []
                for target_board in boards:
                    if target_board != current_board and target_board.available_rectangles:
                        largest_offcut = max(target_board.available_rectangles, key=lambda o: o.get_area())
                        if can_upgrade_material(current_part.material_details, largest_offcut.material_details, core_db):
                            for rotated in [False, True] if current_part.can_rotate() else [False]:
                                if largest_offcut.can_fit_part(current_part, kerf, rotated):
                                    possible_moves.append({
                                        'board': target_board.id,
                                        'utilization': target_board.get_utilization_percentage(),
                                        'available_area': largest_offcut.get_area()
                                    })
                                    break
                
                if possible_moves:
                    # Sort by utilization (prefer boards with more available space)
                    possible_moves.sort(key=lambda x: x['utilization'])
                    logger.info(f"  → Part {target_part} could move to:")
                    for move in possible_moves[:5]:  # Show top 5 options
                        logger.info(f"    - {move['board']} (utilization: {move['utilization']:.1f}%, available: {move['available_area']:.0f}mm²)")
                else:
                    logger.info(f"  → Part {target_part} has no relocation opportunities")
            else:
                logger.info(f"Part {target_part} not found in current placement")
    
    logger.info(f"Relocation optimization analysis complete: {len(boards)} boards, "
               f"{len(unplaced_parts)} unplaced parts, "
               f"cost: {final_cost:.2f}")
    
    return boards, unplaced_parts, upgrade_summary, initial_cost, final_cost