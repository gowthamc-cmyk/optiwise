#!/usr/bin/env python3
"""
Analyze mathematical optimization efficiency for specific material groups.
This script examines why certain materials require multiple boards and whether
the mathematical optimization is working optimally.
"""

import logging
from typing import List, Dict, Tuple
from data_models import MaterialDetails, Part, Board
from optimization_mathematical_fixed import run_mathematical_optimization_fixed

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def analyze_material_group_efficiency(material_name: str, parts: List[Part], 
                                    core_db: Dict, laminate_db: Dict) -> Dict:
    """
    Analyze efficiency of mathematical optimization for a specific material group.
    """
    logger.info(f"Analyzing material group: {material_name}")
    logger.info(f"Number of parts: {len(parts)}")
    
    # Calculate total area needed
    total_part_area = sum(part.get_area_with_kerf(4.4) for part in parts)
    total_part_area_sqm = total_part_area / 1_000_000
    
    logger.info(f"Total part area: {total_part_area_sqm:.2f} sqm")
    
    # Get standard board dimensions
    if parts:
        first_part = parts[0]
        core_name = first_part.material_details.core_name
        core_info = core_db.get(core_name, {})
        
        board_length = core_info.get('standard_length', 2440)
        board_width = core_info.get('standard_width', 1220)
        board_area_sqm = (board_length * board_width) / 1_000_000
        
        logger.info(f"Standard board size: {board_length}x{board_width}mm ({board_area_sqm:.2f} sqm)")
        
        # Theoretical minimum boards needed (ignoring cutting constraints)
        theoretical_min_boards = max(1, int(total_part_area_sqm / board_area_sqm) + 
                                   (1 if total_part_area_sqm % board_area_sqm > 0 else 0))
        
        logger.info(f"Theoretical minimum boards (area only): {theoretical_min_boards}")
        
        # Run mathematical optimization
        boards, unplaced, summary = run_mathematical_optimization_fixed(
            parts, core_db, laminate_db, [], 4.4
        )
        
        actual_boards_used = len(boards)
        logger.info(f"Actual boards used by mathematical optimization: {actual_boards_used}")
        
        # Calculate efficiency metrics
        total_board_area_used = actual_boards_used * board_area_sqm
        area_efficiency = (total_part_area_sqm / total_board_area_used) * 100 if total_board_area_used > 0 else 0
        
        logger.info(f"Area efficiency: {area_efficiency:.1f}%")
        
        # Analyze individual board utilization
        for i, board in enumerate(boards):
            utilization = board.get_utilization_percentage()
            parts_count = len(board.parts_on_board)
            logger.info(f"Board {i+1}: {parts_count} parts, {utilization:.1f}% utilization")
            
            # List part dimensions for analysis
            for part in board.parts_on_board:
                actual_length = getattr(part, 'actual_length', part.requested_length)
                actual_width = getattr(part, 'actual_width', part.requested_width)
                logger.debug(f"  Part {part.id}: {actual_length}x{actual_width}mm")
        
        # Check if consolidation is possible
        total_utilized_area = sum(board.get_utilized_area() for board in boards) / 1_000_000
        logger.info(f"Total utilized area: {total_utilized_area:.2f} sqm")
        
        consolidation_potential = theoretical_min_boards < actual_boards_used
        
        analysis_result = {
            'material_name': material_name,
            'parts_count': len(parts),
            'theoretical_min_boards': theoretical_min_boards,
            'actual_boards_used': actual_boards_used,
            'area_efficiency': area_efficiency,
            'consolidation_potential': consolidation_potential,
            'total_part_area_sqm': total_part_area_sqm,
            'total_board_area_sqm': total_board_area_used,
            'boards_detail': [
                {
                    'board_id': board.board_id,
                    'parts_count': len(board.parts_on_board),
                    'utilization': board.get_utilization_percentage(),
                    'utilized_area_sqm': board.get_utilized_area() / 1_000_000
                }
                for board in boards
            ]
        }
        
        return analysis_result
    
    return {}

def check_part_consolidation_feasibility(parts: List[Part], board_length: float, 
                                       board_width: float, kerf: float = 4.4) -> Dict:
    """
    Check if parts could theoretically be consolidated onto fewer boards
    using simple bin packing analysis.
    """
    logger.info("Checking consolidation feasibility...")
    
    # Sort parts by area (largest first)
    sorted_parts = sorted(parts, key=lambda p: p.get_area_with_kerf(kerf), reverse=True)
    
    # Simple first-fit decreasing bin packing simulation
    bins = []  # Each bin is a list of (length, width, area) tuples
    
    for part in sorted_parts:
        part_length = part.requested_length + kerf
        part_width = part.requested_width + kerf
        part_area = part_length * part_width
        
        # Try to fit in existing bin
        placed = False
        for bin_contents in bins:
            bin_area_used = sum(item[2] for item in bin_contents)
            bin_area_available = (board_length * board_width) - bin_area_used
            
            if part_area <= bin_area_available:
                # Simple area check - doesn't consider shape constraints
                bin_contents.append((part_length, part_width, part_area))
                placed = True
                break
        
        if not placed:
            # Create new bin
            bins.append([(part_length, part_width, part_area)])
    
    theoretical_bins_needed = len(bins)
    
    logger.info(f"Simple bin packing analysis: {theoretical_bins_needed} bins needed")
    
    return {
        'theoretical_bins_simple': theoretical_bins_needed,
        'bins_detail': [
            {
                'bin_id': i + 1,
                'parts_count': len(bin_contents),
                'total_area': sum(item[2] for item in bin_contents),
                'utilization': (sum(item[2] for item in bin_contents) / (board_length * board_width)) * 100
            }
            for i, bin_contents in enumerate(bins)
        ]
    }

if __name__ == "__main__":
    print("Mathematical Optimization Analysis Tool")
    print("This tool analyzes the efficiency of board allocation for specific materials.")