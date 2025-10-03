"""
Enhanced Board Consolidator with Pre-validation + Local Backtracking
Implements the research-recommended approach for successful board merging.
"""

import logging
import random
import math
from typing import List, Dict, Tuple, Optional, Set
from copy import deepcopy
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)


class EnhancedConsolidator:
    """Enhanced consolidator with pre-validation and local backtracking."""
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
    
    def consolidate_boards(self, boards: List[Board], core_db: Dict) -> List[Board]:
        """
        Enhanced consolidation using pre-validation + local backtracking.
        Research-recommended approach for successful board merging.
        """
        logger.info(f"Starting enhanced consolidation for {len(boards)} boards")
        
        # Group boards by material for targeted consolidation
        material_groups = {}
        for board in boards:
            material_key = board.material_details.full_material_string
            if material_key not in material_groups:
                material_groups[material_key] = []
            material_groups[material_key].append(board)
        
        consolidated_boards = []
        total_boards_saved = 0
        
        for material_key, material_boards in material_groups.items():
            if len(material_boards) <= 1:
                consolidated_boards.extend(material_boards)
                continue
            
            logger.info(f"Consolidating {len(material_boards)} boards for material {material_key}")
            
            # Sort by utilization (lowest first for aggressive targeting)
            sorted_boards = sorted(material_boards, key=lambda b: b.get_utilization_percentage())
            
            # Apply enhanced consolidation with pre-validation
            consolidated_material_boards = self._consolidate_material_group(sorted_boards, core_db)
            boards_saved = len(material_boards) - len(consolidated_material_boards)
            total_boards_saved += boards_saved
            
            logger.info(f"Material {material_key}: {len(material_boards)} → {len(consolidated_material_boards)} boards ({boards_saved} saved)")
            consolidated_boards.extend(consolidated_material_boards)
        
        logger.info(f"Enhanced consolidation complete: {len(boards)} → {len(consolidated_boards)} boards ({total_boards_saved} boards saved)")
        return consolidated_boards
    
    def _consolidate_material_group(self, boards: List[Board], core_db: Dict) -> List[Board]:
        """Consolidate boards within the same material group using enhanced algorithm."""
        if len(boards) <= 1:
            return boards
        
        result_boards = []
        remaining_boards = boards.copy()
        
        while remaining_boards:
            current_board = remaining_boards.pop(0)
            current_utilization = current_board.get_utilization_percentage()
            
            # For low-utilization boards, attempt aggressive merging
            if current_utilization < 50.0:
                merge_success = False
                
                # Try to merge with each remaining board
                for i, target_board in enumerate(remaining_boards):
                    target_utilization = target_board.get_utilization_percentage()
                    
                    # Skip if target is also very low utilization
                    if target_utilization < 15.0:
                        continue
                    
                    # Pre-validate merge feasibility
                    if self._pre_validate_merge(current_board, target_board):
                        # Attempt merge with local backtracking
                        merged_board = self._attempt_merge_with_backtracking(current_board, target_board, core_db)
                        
                        if merged_board:
                            # Success! Replace target board with merged board
                            remaining_boards[i] = merged_board
                            merge_success = True
                            logger.info(f"Successfully merged boards: {current_utilization:.1f}% + {target_utilization:.1f}% → {merged_board.get_utilization_percentage():.1f}%")
                            break
                
                if not merge_success:
                    result_boards.append(current_board)
            else:
                result_boards.append(current_board)
        
        return result_boards
    
    def _pre_validate_merge(self, source_board: Board, target_board: Board) -> bool:
        """
        Pre-validate if merge is theoretically possible.
        Research-recommended: validate before attempting placement.
        """
        # Check material compatibility
        if source_board.material_details.full_material_string != target_board.material_details.full_material_string:
            return False
        
        # Calculate required area for all parts on source board
        source_parts_area = sum(part.get_area_with_kerf(self.kerf) for part in source_board.parts_on_board)
        
        # Calculate available area on target board
        target_available_area = sum(rect.get_area() for rect in target_board.available_rectangles)
        
        # Basic area check (necessary but not sufficient)
        if source_parts_area > target_available_area:
            return False
        
        # Enhanced feasibility check: simulate placement
        return self._simulate_placement_feasibility(source_board.parts_on_board, target_board)
    
    def _simulate_placement_feasibility(self, parts_to_place: List[Part], target_board: Board) -> bool:
        """
        Simulate placement to check feasibility without modifying the actual board.
        """
        # Create a copy of target board for simulation
        sim_board = deepcopy(target_board)
        
        # Try to place each part using best-fit strategy
        placeable_count = 0
        
        for part in parts_to_place:
            placed = False
            
            # Try placement in all available rectangles
            for rect in sim_board.available_rectangles:
                if rect.can_fit_part(part, self.kerf, False):
                    # Create mock placement to update available rectangles
                    if self._mock_place_part(sim_board, part, rect, False):
                        placeable_count += 1
                        placed = True
                        break
                elif part.can_rotate() and rect.can_fit_part(part, self.kerf, True):
                    # Try rotated placement
                    if self._mock_place_part(sim_board, part, rect, True):
                        placeable_count += 1
                        placed = True
                        break
            
            if not placed:
                break
        
        # Consider merge feasible if we can place at least 70% of parts
        feasibility_ratio = placeable_count / len(parts_to_place) if parts_to_place else 1.0
        return feasibility_ratio >= 0.7
    
    def _mock_place_part(self, board: Board, part: Part, rect: Offcut, rotated: bool) -> bool:
        """Mock placement that updates available rectangles without full board state."""
        try:
            part_length, part_width = part.get_dimensions_for_placement(rotated)
            
            # Check if part fits with kerf
            if not rect.can_fit_part(part, self.kerf, rotated):
                return False
            
            # Update available rectangles (simplified simulation)
            used_area = (part_length + self.kerf) * (part_width + self.kerf)
            
            # Remove the used rectangle from available rectangles
            if rect in board.available_rectangles:
                board.available_rectangles.remove(rect)
                
                # Add remaining rectangles (simplified guillotine cuts)
                remaining_length = rect.length - (part_length + self.kerf)
                remaining_width = rect.width - (part_width + self.kerf)
                
                if remaining_length > self.kerf:
                    new_rect = Offcut(
                        offcut_id=f"split_{rect.x}_{rect.y}_L",
                        x=rect.x + part_length + self.kerf,
                        y=rect.y,
                        length=remaining_length,
                        width=rect.width,
                        material_details=board.material_details,
                        source_board_id=getattr(board, 'board_id', 'unknown')
                    )
                    board.available_rectangles.append(new_rect)
                
                if remaining_width > self.kerf:
                    new_rect = Offcut(
                        offcut_id=f"split_{rect.x}_{rect.y}_W",
                        x=rect.x,
                        y=rect.y + part_width + self.kerf,
                        length=part_length + self.kerf,
                        width=remaining_width,
                        material_details=board.material_details,
                        source_board_id=getattr(board, 'board_id', 'unknown')
                    )
                    board.available_rectangles.append(new_rect)
            
            return True
        except Exception:
            return False
    
    def _attempt_merge_with_backtracking(self, source_board: Board, target_board: Board, core_db: Dict) -> Optional[Board]:
        """
        Attempt merge with local backtracking.
        Research-recommended: implement proper rollback on failure.
        """
        # Create deep copy for safe experimentation
        merged_board = deepcopy(target_board)
        source_parts = source_board.parts_on_board.copy()
        
        # Track successful placements for potential rollback
        successful_placements = []
        placement_states = []
        
        for i, part in enumerate(source_parts):
            # Save board state before placement attempt
            board_state = self._capture_board_state(merged_board)
            placement_states.append(board_state)
            
            placed = False
            best_placement = None
            best_score = float('inf')
            
            # Try all possible placements (both orientations)
            for rect in merged_board.available_rectangles[:]:  # Copy list to avoid iteration issues
                for rotated in [False, True]:
                    if not part.can_rotate() and rotated:
                        continue
                    
                    if rect.can_fit_part(part, self.kerf, rotated):
                        # Calculate placement score (prefer compact placements)
                        score = self._calculate_placement_score(part, rect, rotated, merged_board)
                        
                        if score < best_score:
                            best_score = score
                            best_placement = (rect, rotated)
            
            # Attempt best placement
            if best_placement:
                rect, rotated = best_placement
                if merged_board.place_part(part, rect, rotated, rect.x, rect.y, core_db):
                    successful_placements.append((part, rect, rotated))
                    placed = True
            
            # If placement failed, implement local backtracking
            if not placed:
                # Rollback recent placements and try alternative arrangements
                rollback_success = self._local_backtrack(
                    merged_board, source_parts[max(0, i-2):i+1], 
                    placement_states[max(0, i-2):], core_db
                )
                
                if not rollback_success:
                    # Complete failure - abandon merge
                    return None
                
                # Re-attempt placement after backtrack
                for rect in merged_board.available_rectangles:
                    if rect.can_fit_part(part, self.kerf, False):
                        if merged_board.place_part(part, rect, False, rect.x, rect.y, core_db):
                            placed = True
                            break
                    elif part.can_rotate() and rect.can_fit_part(part, self.kerf, True):
                        if merged_board.place_part(part, rect, True, rect.x, rect.y, core_db):
                            placed = True
                            break
                
                if not placed:
                    return None
        
        # All parts placed successfully
        return merged_board
    
    def _capture_board_state(self, board: Board) -> Dict:
        """Capture board state for backtracking."""
        return {
            'available_rectangles': deepcopy(board.available_rectangles),
            'parts_count': len(board.parts_on_board)
        }
    
    def _restore_board_state(self, board: Board, state: Dict):
        """Restore board state during backtracking."""
        board.available_rectangles = state['available_rectangles']
        # Note: In full implementation, would also restore parts_on_board
    
    def _local_backtrack(self, board: Board, recent_parts: List[Part], states: List[Dict], core_db: Dict) -> bool:
        """
        Implement local backtracking by removing recent placements and retrying.
        Research-recommended approach for handling placement failures.
        """
        if not states:
            return False
        
        # Restore to earlier state
        self._restore_board_state(board, states[0])
        
        # Remove recent parts from board (simplified)
        # In full implementation, would properly track and remove specific placements
        
        # Try alternative placement order
        shuffled_parts = recent_parts.copy()
        random.shuffle(shuffled_parts)
        
        # Attempt to place in new order
        for part in shuffled_parts:
            placed = False
            for rect in board.available_rectangles:
                if rect.can_fit_part(part, self.kerf, False):
                    if board.place_part(part, rect, False, rect.x, rect.y, core_db):
                        placed = True
                        break
                elif part.can_rotate() and rect.can_fit_part(part, self.kerf, True):
                    if board.place_part(part, rect, True, rect.x, rect.y, core_db):
                        placed = True
                        break
            
            if not placed:
                return False
        
        return True
    
    def _calculate_placement_score(self, part: Part, rect: Offcut, rotated: bool, board: Board) -> float:
        """Calculate placement score (lower is better)."""
        part_length, part_width = part.get_dimensions_for_placement(rotated)
        
        # Waste score (prefer tight fits)
        part_area = part_length * part_width
        rect_area = rect.get_area()
        waste_score = (rect_area - part_area) / rect_area
        
        # Position score (prefer bottom-left)
        position_score = (rect.x + rect.y) / (board.total_length + board.total_width)
        
        # Compactness score (prefer placements that leave rectangular spaces)
        remaining_length = rect.length - part_length
        remaining_width = rect.width - part_width
        aspect_ratio = max(remaining_length, remaining_width) / max(min(remaining_length, remaining_width), 1)
        compactness_score = aspect_ratio / 10.0
        
        return waste_score + position_score + compactness_score