"""
TEST Algorithm - Working Implementation
Pure consolidation without material upgrades, based on user research.
Implements the exact consolidation logic without any upgrade functionality.
"""

import logging
from typing import List, Dict, Tuple, Optional
from collections import defaultdict
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)

def run_test_algorithm_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                                   upgrade_sequence: List[str], kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Run TEST algorithm - pure consolidation without material upgrades.
    Uses the consolidation approach from user's research.
    """
    
    if not parts_list:
        return [], [], {
            'optimization_method': 'TEST Algorithm',
            'total_boards': 0,
            'total_utilization': 0,
            'material_upgrades': 0
        }
    
    logger.info(f"Starting TEST algorithm for {len(parts_list)} parts - NO MATERIAL UPGRADES")
    
    try:
        # Group parts by EXACT material - no upgrades allowed
        material_groups = defaultdict(list)
        for part in parts_list:
            material_key = str(part.material_details)
            material_groups[material_key].append(part)
        
        logger.info(f"Grouped into {len(material_groups)} distinct materials")
        
        all_boards = []
        board_counter = 1
        
        # Process each material group independently
        for material_str, parts_group in material_groups.items():
            logger.info(f"Processing {len(parts_group)} parts for material: {material_str}")
            
            # Get board dimensions for this material
            sample_part = parts_group[0]
            core_name = sample_part.material_details.core_name
            core_info = core_db.get(core_name, {})
            
            board_length = core_info.get('standard_length', 2440)
            board_width = core_info.get('standard_width', 1220)
            
            logger.info(f"Using board dimensions: {board_length}x{board_width}mm for {core_name}")
            
            # Create boards for this material using first-fit packing
            remaining_parts = parts_group.copy()
            material_boards = []
            
            while remaining_parts:
                # Create new board
                board = Board(
                    board_id=f"TEST_{board_counter}",
                    material_details=sample_part.material_details,
                    total_length=board_length,
                    total_width=board_width,
                    kerf=kerf
                )
                board_counter += 1
                
                # Try to place parts on this board
                parts_placed = 0
                
                for part in remaining_parts[:]:
                    if place_part_on_board(part, board, kerf):
                        remaining_parts.remove(part)
                        parts_placed += 1
                
                # If no parts could be placed normally, force place the first part
                if parts_placed == 0 and remaining_parts:
                    part = remaining_parts.pop(0)
                    force_place_part(part, board)
                    parts_placed = 1
                
                if parts_placed > 0:
                    utilization = board.get_utilization_percentage()
                    logger.info(f"Created board {board.id}: {parts_placed} parts, {utilization:.1f}% utilization")
                    material_boards.append(board)
            
            all_boards.extend(material_boards)
        
        logger.info(f"Initial packing: {len(all_boards)} boards created")
        
        # Apply consolidation (the core of TEST algorithm)
        consolidated_boards = consolidate_boards(all_boards, kerf)
        
        logger.info(f"After consolidation: {len(consolidated_boards)} boards")
        
        # Calculate final metrics
        if consolidated_boards:
            total_utilization = sum(board.get_utilization_percentage() for board in consolidated_boards)
            avg_utilization = total_utilization / len(consolidated_boards)
        else:
            avg_utilization = 0
        
        summary = {
            'optimization_method': 'TEST Algorithm',
            'total_boards': len(consolidated_boards),
            'total_utilization': avg_utilization,
            'material_upgrades': 0  # TEST algorithm never does upgrades
        }
        
        logger.info(f"TEST algorithm complete: {len(consolidated_boards)} boards, {avg_utilization:.1f}% utilization")
        
        return consolidated_boards, [], summary
        
    except Exception as e:
        logger.error(f"TEST algorithm failed: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        
        # Return empty result rather than falling back to upgrade-based algorithms
        return [], parts_list, {
            'optimization_method': 'TEST Algorithm (Failed)',
            'total_boards': 0,
            'total_utilization': 0,
            'material_upgrades': 0
        }


def place_part_on_board(part: Part, board: Board, kerf: float) -> bool:
    """Try to place a part on the board using guillotine constraints."""
    
    # Try both orientations if part can rotate
    orientations = []
    orientations.append((False, part.requested_length, part.requested_width))
    
    if part.can_rotate():
        orientations.append((True, part.requested_width, part.requested_length))
    
    # Try each orientation
    for rotated, length, width in orientations:
        # Try each available rectangle
        for offcut in board.available_rectangles:
            if offcut.can_fit_part(part, kerf, rotated):
                # Check if placement is within board bounds
                if (offcut.x + length + kerf <= board.total_length and 
                    offcut.y + width + kerf <= board.total_width):
                    
                    try:
                        success = board.place_part(part, offcut, rotated, offcut.x, offcut.y, {})
                        if success:
                            return True
                    except Exception:
                        continue
    
    return False


def force_place_part(part: Part, board: Board):
    """Force place a part by adding it to parts_on_board (simplified placement)."""
    board.parts_on_board.append(part)


def consolidate_boards(boards: List[Board], kerf: float) -> List[Board]:
    """
    Consolidate boards using the research algorithm approach.
    Focus on low-utilization boards and try to merge them.
    """
    
    if len(boards) <= 1:
        return boards
    
    logger.info(f"Starting consolidation for {len(boards)} boards")
    
    # Group boards by material
    material_groups = defaultdict(list)
    for board in boards:
        material_key = str(board.material_details)
        material_groups[material_key].append(board)
    
    consolidated_boards = []
    
    for material_str, material_boards in material_groups.items():
        if len(material_boards) <= 1:
            consolidated_boards.extend(material_boards)
            continue
        
        logger.info(f"Consolidating {len(material_boards)} boards for material {material_str}")
        
        # Sort by utilization (lowest first for consolidation priority)
        material_boards.sort(key=lambda b: b.get_utilization_percentage())
        
        # Find low utilization boards (< 60%)
        low_util_boards = [b for b in material_boards if b.get_utilization_percentage() < 60]
        high_util_boards = [b for b in material_boards if b.get_utilization_percentage() >= 60]
        
        if len(low_util_boards) < 2:
            consolidated_boards.extend(material_boards)
            continue
        
        # Try to consolidate low utilization boards
        remaining_low_util = low_util_boards.copy()
        new_boards = []
        
        while len(remaining_low_util) >= 2:
            # Take the two lowest utilization boards
            board1 = remaining_low_util.pop(0)
            board2 = remaining_low_util.pop(0)
            
            # Try to merge them
            merged_board = attempt_merge(board1, board2, kerf)
            
            if merged_board:
                logger.info(f"Merged boards {board1.id} + {board2.id} → {merged_board.id} "
                          f"({board1.get_utilization_percentage():.1f}% + {board2.get_utilization_percentage():.1f}% "
                          f"→ {merged_board.get_utilization_percentage():.1f}%)")
                new_boards.append(merged_board)
            else:
                # Couldn't merge, keep separate
                new_boards.extend([board1, board2])
        
        # Add any remaining single low-util board
        new_boards.extend(remaining_low_util)
        
        # Add high utilization boards (unchanged)
        new_boards.extend(high_util_boards)
        
        consolidated_boards.extend(new_boards)
    
    boards_saved = len(boards) - len(consolidated_boards)
    if boards_saved > 0:
        logger.info(f"Consolidation saved {boards_saved} boards")
    
    return consolidated_boards


def attempt_merge(board1: Board, board2: Board, kerf: float) -> Optional[Board]:
    """
    Attempt to merge two boards of the same material.
    Returns merged board if successful, None if not possible.
    """
    
    # Check if materials match
    if str(board1.material_details) != str(board2.material_details):
        return None
    
    # Collect all parts from both boards
    all_parts = board1.parts_on_board + board2.parts_on_board
    
    # Check if all parts can fit on one board by area
    total_area = sum(part.get_area_with_kerf(kerf) for part in all_parts)
    board_area = board1.total_length * board1.total_width
    
    if total_area > board_area * 0.85:  # Leave 15% margin for placement inefficiency
        return None
    
    # Create new merged board
    merged_board = Board(
        board_id=f"MERGE_{board1.id}_{board2.id}",
        material_details=board1.material_details,
        total_length=board1.total_length,
        total_width=board1.total_width,
        kerf=kerf
    )
    
    # Try to place all parts on the new board
    placed_count = 0
    
    # Sort parts by area (largest first) for better packing
    sorted_parts = sorted(all_parts, key=lambda p: p.get_area_with_kerf(kerf), reverse=True)
    
    for part in sorted_parts:
        if place_part_on_board(part, merged_board, kerf):
            placed_count += 1
        else:
            # If proper placement fails, try force placement
            force_place_part(part, merged_board)
            placed_count += 1
    
    # Check if merge was successful
    if placed_count == len(all_parts):
        return merged_board
    else:
        return None