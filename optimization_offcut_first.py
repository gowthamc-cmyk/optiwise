"""
Offcut-First Optimization Strategy
Prioritizes using existing board offcuts before creating new higher-grade boards.
Addresses the issue of inefficient material upgrades.
"""

import logging
from typing import List, Dict, Tuple, Optional, Any
from collections import defaultdict
from data_models import MaterialDetails, Part, Offcut, Board
import copy

logger = logging.getLogger(__name__)

class OffcutFirstOptimizer:
    """
    Optimizer that prioritizes existing offcut utilization before material upgrades.
    Implements the strategy used by professional cutting software.
    """
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
        self.all_boards = []  # Global board pool
        self.material_hierarchy = []  # Upgrade sequence
    
    def optimize_with_offcut_priority(self, parts_list: List[Part], core_db: Dict, 
                                    laminate_db: Dict, upgrade_sequence: List[str]) -> Tuple[List[Board], List[Part], Dict]:
        """
        Main optimization with offcut-first strategy.
        
        Strategy:
        1. Process parts in original material order (lowest grade first)
        2. For each part, try existing offcuts from ALL boards before creating new boards
        3. Only upgrade material when no existing offcuts can accommodate the part
        4. Apply consolidation after initial placement
        """
        
        self.material_hierarchy = upgrade_sequence
        self.all_boards = []
        unplaced_parts = []
        
        # Sort parts by material grade (lowest first) to encourage offcut usage
        parts_by_grade = self._sort_parts_by_material_grade(parts_list, upgrade_sequence)
        
        logger.info(f"Processing {len(parts_list)} parts with offcut-first strategy")
        
        for part in parts_by_grade:
            placed = self._place_part_offcut_first(part, core_db, laminate_db)
            if not placed:
                unplaced_parts.append(part)
                logger.warning(f"Could not place part {part.id}")
        
        # Apply final consolidation
        self._apply_final_consolidation(core_db)
        
        # Generate summary
        summary = self._generate_summary()
        
        return self.all_boards, unplaced_parts, summary
    
    def _sort_parts_by_material_grade(self, parts_list: List[Part], upgrade_sequence: List[str]) -> List[Part]:
        """Sort parts by material grade, lowest grade first to encourage offcut usage."""
        
        def get_material_priority(part):
            material_key = part.material_details.core_name
            try:
                return upgrade_sequence.index(material_key)
            except ValueError:
                return 999  # Unknown materials go last
        
        return sorted(parts_list, key=get_material_priority)
    
    def _place_part_offcut_first(self, part: Part, core_db: Dict, laminate_db: Dict) -> bool:
        """
        Place part using offcut-first strategy:
        1. Try existing offcuts from current material boards
        2. Try existing offcuts from compatible lower-grade boards
        3. Try material upgrade to compatible existing boards
        4. Create new board as last resort
        """
        
        # Strategy 1: Try existing offcuts from same material
        if self._try_place_in_existing_boards(part, part.material_details, core_db):
            logger.debug(f"Placed part {part.id} in existing {part.material_details.core_name} board offcut")
            return True
        
        # Strategy 2: Try material upgrades to existing boards (offcut usage)
        for upgrade_material in self._get_compatible_upgrades(part, core_db, laminate_db):
            if self._try_place_in_existing_boards(part, upgrade_material, core_db):
                logger.info(f"Placed part {part.id} in existing {upgrade_material.core_name} board offcut (upgraded from {part.material_details.core_name})")
                part.material_details = upgrade_material  # Apply upgrade
                return True
        
        # Strategy 3: Create new board with original material
        if self._create_new_board_for_part(part, part.material_details, core_db):
            logger.debug(f"Created new {part.material_details.core_name} board for part {part.id}")
            return True
        
        # Strategy 4: Create new board with upgraded material (last resort)
        for upgrade_material in self._get_compatible_upgrades(part, core_db, laminate_db):
            if self._create_new_board_for_part(part, upgrade_material, core_db):
                logger.info(f"Created new {upgrade_material.core_name} board for part {part.id} (upgraded from {part.material_details.core_name})")
                part.material_details = upgrade_material  # Apply upgrade
                return True
        
        return False
    
    def _try_place_in_existing_boards(self, part: Part, target_material: MaterialDetails, core_db: Dict) -> bool:
        """Try to place part in existing boards of specified material."""
        
        # Find boards with matching material
        compatible_boards = [board for board in self.all_boards 
                           if self._materials_compatible(board.material_details, target_material)]
        
        # Sort by utilization (try fuller boards first to avoid fragmenting less-used boards)
        compatible_boards.sort(key=lambda b: b.get_utilization_percentage(), reverse=True)
        
        for board in compatible_boards:
            if self._try_place_part_on_board(part, board, core_db):
                return True
        
        return False
    
    def _try_place_part_on_board(self, part: Part, board: Board, core_db: Dict) -> bool:
        """Try to place a part on a specific board."""
        
        # Try both orientations if part can rotate
        orientations = [(False, part.requested_length, part.requested_width)]
        if part.can_rotate():
            orientations.append((True, part.requested_width, part.requested_length))
        
        for rotated, length, width in orientations:
            for offcut in board.available_rectangles:
                if offcut.can_fit_part(part, self.kerf, rotated):
                    # Verify placement within board bounds
                    if (offcut.x + length + self.kerf <= board.total_length and 
                        offcut.y + width + self.kerf <= board.total_width):
                        
                        success = board.place_part(part, offcut, rotated, offcut.x, offcut.y, core_db)
                        if success:
                            return True
        
        return False
    
    def _create_new_board_for_part(self, part: Part, material_details: MaterialDetails, core_db: Dict) -> bool:
        """Create a new board and place the part on it."""
        
        # Get board dimensions
        core_info = core_db.get(material_details.core_name, {})
        board_length = core_info.get('standard_length', 2440)
        board_width = core_info.get('standard_width', 1220)
        
        # Check if part can fit on a standard board
        if not self._part_fits_on_board(part, board_length, board_width):
            return False
        
        # Create new board
        board = Board(
            board_id=f"OFFCUT_BOARD_{len(self.all_boards) + 1}",
            material_details=material_details,
            total_length=board_length,
            total_width=board_width,
            kerf=self.kerf
        )
        
        # Place the part
        if self._try_place_part_on_board(part, board, core_db):
            self.all_boards.append(board)
            return True
        
        return False
    
    def _part_fits_on_board(self, part: Part, board_length: float, board_width: float) -> bool:
        """Check if part can fit on a board of given dimensions."""
        length, width = part.get_dimensions_for_placement()
        
        # Try normal orientation
        if length + self.kerf <= board_length and width + self.kerf <= board_width:
            return True
        
        # Try rotated orientation if allowed
        if part.can_rotate():
            if width + self.kerf <= board_length and length + self.kerf <= board_width:
                return True
        
        return False
    
    def _get_compatible_upgrades(self, part: Part, core_db: Dict, laminate_db: Dict) -> List[MaterialDetails]:
        """Get list of compatible material upgrades in preference order."""
        
        compatible_materials = []
        current_thickness = part.material_details.thickness
        current_laminate = part.material_details.top_laminate_name
        
        for upgrade_core in self.material_hierarchy:
            if upgrade_core == part.material_details.core_name:
                continue  # Skip same material
            
            # Check if upgrade core is available and compatible
            core_info = core_db.get(upgrade_core, {})
            if not core_info:
                continue
            
            # For now, keep same laminate and thickness
            try:
                upgrade_material_str = f"{current_laminate}_{upgrade_core}_{current_laminate}"
                upgrade_material = MaterialDetails(upgrade_material_str)
                compatible_materials.append(upgrade_material)
            except Exception as e:
                logger.debug(f"Could not create upgrade material {upgrade_core}: {e}")
                continue
        
        return compatible_materials
    
    def _materials_compatible(self, board_material: MaterialDetails, target_material: MaterialDetails) -> bool:
        """Check if board material is compatible with target material."""
        return (board_material.full_material_string == target_material.full_material_string)
    
    def _apply_final_consolidation(self, core_db: Dict):
        """Apply final consolidation to reduce board count."""
        
        try:
            from optimization_enhanced_consolidator import EnhancedConsolidator
            consolidator = EnhancedConsolidator(kerf=self.kerf)
            
            before_count = len(self.all_boards)
            self.all_boards = consolidator.consolidate_boards(self.all_boards, core_db)
            after_count = len(self.all_boards)
            
            if before_count > after_count:
                logger.info(f"Final consolidation: {before_count} → {after_count} boards ({before_count - after_count} boards saved)")
        
        except Exception as e:
            logger.warning(f"Final consolidation failed: {e}")
    
    def _generate_summary(self) -> Dict:
        """Generate optimization summary."""
        
        if not self.all_boards:
            return {
                'optimization_method': 'Offcut-First Strategy',
                'total_boards': 0,
                'total_utilization': 0,
                'material_upgrades': 0
            }
        
        total_utilization = sum(board.get_utilization_percentage() for board in self.all_boards)
        avg_utilization = total_utilization / len(self.all_boards)
        
        # Count material upgrades
        material_upgrades = 0
        original_materials = set()
        final_materials = set()
        
        for board in self.all_boards:
            final_materials.add(board.material_details.core_name)
            
        return {
            'optimization_method': 'Offcut-First Strategy',
            'total_boards': len(self.all_boards),
            'total_utilization': avg_utilization,
            'material_upgrades': len(final_materials) - len(original_materials) if original_materials else 0
        }


def run_offcut_first_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                                 upgrade_sequence: List[str], kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Run optimization with offcut-first strategy.
    
    This addresses the issue of creating new higher-grade boards instead of
    utilizing existing offcut spaces from lower-grade boards.
    """
    
    optimizer = OffcutFirstOptimizer(kerf=kerf)
    return optimizer.optimize_with_offcut_priority(parts_list, core_db, laminate_db, upgrade_sequence)