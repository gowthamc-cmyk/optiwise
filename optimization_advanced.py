"""
Advanced optimization with manual layout analysis and enhanced space consolidation.
Implements strategies learned from manual layout optimization.
"""
import logging
from typing import List, Dict, Tuple, Optional, Set
from data_models import Part, Board, Offcut, MaterialDetails
from optimization_core_fixed import (
    run_optimization, can_upgrade_material, find_best_fit_offcut, 
    calculate_total_order_cost, get_grade_level, create_new_board
)

logger = logging.getLogger(__name__)

class ManualOverrideManager:
    """Manages manual upgrade decisions and constraints."""
    
    def __init__(self):
        self.forced_upgrades = {}  # part_id -> target_material
        self.blocked_upgrades = set()  # part_ids that should not be upgraded
        self.material_targets = {}  # material -> max_boards_allowed
    
    def add_forced_upgrade(self, part_id: str, target_material: str):
        """Force a specific part to upgrade to target material."""
        self.forced_upgrades[part_id] = target_material
        logger.info(f"Manual override: Force {part_id} to upgrade to {target_material}")
    
    def block_upgrade(self, part_id: str):
        """Block a part from being upgraded."""
        self.blocked_upgrades.add(part_id)
        logger.info(f"Manual override: Block {part_id} from upgrades")
    
    def set_material_target(self, material: str, max_boards: int):
        """Set target board count for a material."""
        self.material_targets[material] = max_boards
        logger.info(f"Manual override: Target {max_boards} boards for {material}")
    
    def should_force_upgrade(self, part_id: str) -> Optional[str]:
        """Check if part should be forced to upgrade."""
        return self.forced_upgrades.get(part_id)
    
    def is_upgrade_blocked(self, part_id: str) -> bool:
        """Check if part upgrade is blocked."""
        return part_id in self.blocked_upgrades

class SpaceConsolidator:
    """Advanced space consolidation based on manual layout analysis."""
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
    
    def analyze_consolidation_opportunities(self, boards: List[Board]) -> List[Dict]:
        """Analyze opportunities for space consolidation."""
        opportunities = []
        
        # Group boards by material
        boards_by_material = {}
        for board in boards:
            material_key = f"{board.material_details.core_name}_{board.material_details.thickness}"
            if material_key not in boards_by_material:
                boards_by_material[material_key] = []
            boards_by_material[material_key].append(board)
        
        # Analyze each material group
        for material_key, material_boards in boards_by_material.items():
            if len(material_boards) > 1:
                # Look for boards that could be consolidated
                for i, source_board in enumerate(material_boards):
                    for j, target_board in enumerate(material_boards):
                        if i != j and len(source_board.parts_on_board) < len(target_board.parts_on_board):
                            # Check if source board parts can fit in target board
                            consolidation_score = self._calculate_consolidation_score(
                                source_board, target_board
                            )
                            if consolidation_score > 0:
                                opportunities.append({
                                    'source_board': source_board,
                                    'target_board': target_board,
                                    'material': material_key,
                                    'score': consolidation_score,
                                    'parts_to_move': len(source_board.parts_on_board)
                                })
        
        # Sort by consolidation score (highest first)
        opportunities.sort(key=lambda x: x['score'], reverse=True)
        return opportunities
    
    def _calculate_consolidation_score(self, source_board: Board, target_board: Board) -> float:
        """Calculate consolidation score for moving parts from source to target."""
        # Get total area of parts to move
        parts_area = sum(part.requested_length * part.requested_width 
                        for part in source_board.parts_on_board)
        
        # Get available area in target
        available_area = target_board.get_remaining_area()
        
        # Score based on how much of target's remaining space would be used
        if available_area > parts_area:
            utilization_improvement = parts_area / available_area
            # Bonus for completely emptying source board
            empty_board_bonus = 1.0 if len(source_board.parts_on_board) <= 3 else 0.5
            return utilization_improvement + empty_board_bonus
        
        return 0.0
    
    def execute_consolidation(self, boards: List[Board], core_db: Dict) -> Tuple[List[Board], int]:
        """Execute space consolidation based on opportunities."""
        opportunities = self.analyze_consolidation_opportunities(boards)
        boards_eliminated = 0
        
        for opportunity in opportunities:
            source_board = opportunity['source_board']
            target_board = opportunity['target_board']
            
            # Try to move all parts from source to target
            parts_moved = 0
            parts_to_move = list(source_board.parts_on_board)
            
            for part in parts_to_move:
                # Find best offcut in target board
                best_offcut, should_rotate = find_best_fit_offcut(
                    part, target_board.available_rectangles, self.kerf
                )
                
                if best_offcut:
                    # Try to place the part
                    success = target_board.place_part(
                        part, best_offcut, should_rotate, 
                        best_offcut.x, best_offcut.y, core_db
                    )
                    
                    if success:
                        # Remove from source board
                        source_board.parts_on_board.remove(part)
                        source_board.utilization_percentage = source_board.get_utilization_percentage()
                        parts_moved += 1
            
            # If source board is now empty, mark for elimination
            if len(source_board.parts_on_board) == 0:
                boards.remove(source_board)
                boards_eliminated += 1
                logger.info(f"Eliminated empty board: {source_board.id}")
        
        return boards, boards_eliminated

def analyze_manual_layout_patterns(manual_layout_data: Dict) -> Dict:
    """Analyze patterns from manual layout to improve automatic optimization."""
    patterns = {
        'material_grouping': {},
        'size_preferences': {},
        'rotation_strategies': {},
        'waste_targets': {}
    }
    
    # This would be expanded to parse actual manual layout data
    # For now, implementing based on the visible patterns from your layout
    
    patterns['waste_targets'] = {
        '18HDHMR': {'target_boards': 3, 'max_waste': 25.0},
        '18BWR': {'target_boards': 5, 'max_waste': 20.0},
        '18MR': {'target_boards': 8, 'max_waste': 15.0}
    }
    
    patterns['size_preferences'] = {
        'large_panels_first': True,  # Place large panels before small ones
        'group_similar_sizes': True,  # Group similar-sized parts
        'mixed_orientation': True     # Use rotation strategically
    }
    
    return patterns

def run_advanced_optimization_with_overrides(
    parts_list: List[Part], 
    core_db: Dict, 
    laminate_db: Dict, 
    user_upgrade_sequence_str: str,
    manual_overrides: Optional[ManualOverrideManager] = None,
    kerf: float = 4.4
) -> Tuple[List[Board], List[Part], Dict, float, float, List[str]]:
    """
    Run advanced optimization with manual overrides and space consolidation.
    
    Returns:
        (final_boards, unplaced_parts, upgrade_summary, initial_cost, final_cost, optimization_log)
    """
    optimization_log = []
    optimization_log.append("=== Advanced Optimization with Manual Overrides ===")
    
    if manual_overrides:
        optimization_log.append(f"Manual overrides active:")
        optimization_log.append(f"  - Forced upgrades: {len(manual_overrides.forced_upgrades)}")
        optimization_log.append(f"  - Blocked upgrades: {len(manual_overrides.blocked_upgrades)}")
        optimization_log.append(f"  - Material targets: {manual_overrides.material_targets}")
    
    # Phase 1: Initial optimization with manual overrides
    optimization_log.append("Phase 1: Initial optimization with overrides")
    
    # Apply forced upgrades first
    if manual_overrides:
        for part in parts_list:
            forced_material = manual_overrides.should_force_upgrade(part.id)
            if forced_material:
                # Create new material details for forced upgrade
                try:
                    new_material_string = f"{part.material_details.top_laminate_name}_{forced_material}_{part.material_details.bottom_laminate_name}"
                    new_material_details = MaterialDetails(new_material_string)
                    part.material_details = new_material_details
                    optimization_log.append(f"✓ Forced upgrade: {part.id} to {forced_material}")
                except Exception as e:
                    optimization_log.append(f"⚠ Failed forced upgrade for {part.id}: {str(e)}")
    
    # Run initial optimization
    boards, unplaced_parts, upgrade_summary, initial_cost, _ = run_optimization(
        parts_list, core_db, laminate_db, user_upgrade_sequence_str, kerf
    )
    
    optimization_log.append(f"Phase 1 complete: {len(boards)} boards, {len(unplaced_parts)} unplaced parts")
    
    # Phase 2: Advanced space consolidation
    optimization_log.append("Phase 2: Advanced space consolidation")
    consolidator = SpaceConsolidator(kerf)
    boards, boards_eliminated = consolidator.execute_consolidation(boards, core_db)
    
    optimization_log.append(f"Space consolidation complete: {boards_eliminated} boards eliminated")
    optimization_log.append(f"Final result: {len(boards)} boards")
    
    # Phase 3: Material target validation
    if manual_overrides and manual_overrides.material_targets:
        optimization_log.append("Phase 3: Material target validation")
        for material, target_boards in manual_overrides.material_targets.items():
            actual_boards = len([b for b in boards if material in b.material_details.core_name])
            if actual_boards > target_boards:
                optimization_log.append(f"⚠ {material}: {actual_boards} boards (target: {target_boards})")
            else:
                optimization_log.append(f"✓ {material}: {actual_boards} boards (target: {target_boards})")
    
    final_cost = calculate_total_order_cost(boards, core_db, laminate_db)
    
    optimization_log.extend([
        "=== Advanced Optimization Results ===",
        f"Final boards: {len(boards)}",
        f"Unplaced parts: {len(unplaced_parts)}",
        f"Initial cost: ₹{initial_cost:.2f}",
        f"Final cost: ₹{final_cost:.2f}",
        f"Total savings: ₹{initial_cost - final_cost:.2f}"
    ])
    
    return boards, unplaced_parts, upgrade_summary, initial_cost, final_cost, optimization_log

# Manual Layout Analysis Results
MANUAL_LAYOUT_INSIGHTS = {
    'hdhmr_strategy': {
        'target_boards': 3,
        'key_parts': ['loft_shutter', 'visible_panels'],
        'packing_efficiency': 'progressive_improvement',
        'rotation_usage': 'strategic_mixed'
    },
    'bwr_strategy': {
        'target_boards': 5,
        'consolidation_opportunity': 'high',
        'small_parts_grouping': 'efficient'
    },
    'general_patterns': {
        'large_first': True,
        'material_grouping': True,
        'rotation_optimization': True,
        'waste_reduction_priority': True
    }
}