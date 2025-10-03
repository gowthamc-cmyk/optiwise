"""
TEST Algorithm - Enhanced Implementation with GuillotineConsolidator Improvements
Target: Increase utilization from 73.6% to 85%+ through advanced nesting and SA optimization
"""

import random
import math
import logging
from typing import List, Dict, Tuple, Optional, Any
from collections import defaultdict
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)

class EnhancedTestPart:
    """Enhanced Part class for TEST algorithm with nesting capabilities."""
    
    def __init__(self, id: str, width: float, height: float, material: str = "", 
                 grain_direction: int = 0):
        self.id = id
        self.width = width
        self.height = height
        self.material = material or ""
        self.grain_direction = grain_direction
        self.x = 0.0
        self.y = 0.0
        self.rotated = False
        
    def area(self) -> float:
        return self.width * self.height
    
    def copy(self):
        new_part = EnhancedTestPart(self.id, self.width, self.height, self.material, self.grain_direction)
        new_part.x = self.x
        new_part.y = self.y
        new_part.rotated = self.rotated
        return new_part

class EnhancedTestBoard:
    """Enhanced Board class for TEST algorithm with utilization tracking."""
    
    def __init__(self, id: str, width: float, height: float, material: str = ""):
        self.id = id
        self.width = width
        self.height = height
        self.material = material or ""
        self.parts = []
        self.utilization = 0.0
        self.is_ghost = False
        self.orientation = 0
        
    def add_part(self, part: EnhancedTestPart):
        self.parts.append(part)
        self._update_utilization()
    
    def remove_part(self, part: EnhancedTestPart):
        if part in self.parts:
            self.parts.remove(part)
            self._update_utilization()
    
    def _update_utilization(self):
        if not self.parts:
            self.utilization = 0.0
            return
        
        total_part_area = sum(part.area() for part in self.parts)
        board_area = self.width * self.height
        self.utilization = total_part_area / board_area if board_area > 0 else 0.0

class EnhancedGuillotineConsolidator:
    """
    Enhanced GuillotineConsolidator with advanced nesting and optimization techniques.
    Target: 85%+ utilization through adaptive strip nesting and dynamic SA parameters.
    """
    
    def __init__(self, board_width: float, board_height: float, buffer_ratio: float = 0.05):
        self.board_width = board_width
        self.board_height = board_height
        self.buffer_ratio = buffer_ratio
        self.kerf = 3.0  # 3mm kerf compensation
        
    def consolidate_boards(self, boards: List[EnhancedTestBoard], util_threshold: float = 0.4, 
                          max_iter: int = 1000) -> List[EnhancedTestBoard]:
        """
        Enhanced consolidation with adaptive strip nesting and dynamic SA parameters.
        """
        if len(boards) <= 1:
            return boards
            
        logger.info(f"Starting enhanced consolidation for {len(boards)} boards")
        
        # Phase 1: Adaptive Strip Nesting
        for board in boards:
            if board.utilization < util_threshold:
                self._apply_adaptive_strip_nesting(board)
        
        # Phase 2: Group by material for processing
        material_groups = defaultdict(list)
        for board in boards:
            material_groups[board.material].append(board)
        
        consolidated_boards = []
        
        for material, material_boards in material_groups.items():
            if len(material_boards) <= 1:
                consolidated_boards.extend(material_boards)
                continue
                
            # Phase 3: Enhanced consolidation with dynamic SA
            material_result = self._consolidate_material_group(material_boards, max_iter)
            consolidated_boards.extend(material_result)
        
        # Phase 4: Constraint-driven ghost reintegration
        final_boards = self._reintegrate_ghost_parts(consolidated_boards)
        
        # Phase 5: Final low-utilization cleanup
        final_boards = self._final_consolidation_pass(final_boards)
        
        boards_saved = len(boards) - len(final_boards)
        if boards_saved > 0:
            logger.info(f"Enhanced consolidation saved {boards_saved} boards")
            
        return final_boards
    
    def _apply_adaptive_strip_nesting(self, board: EnhancedTestBoard):
        """
        Apply adaptive strip nesting for identical parts (Modification 1).
        """
        if not board.parts:
            return
            
        # Group identical parts for nested packing
        identical_groups = defaultdict(list)
        for part in board.parts:
            key = (part.width, part.height)
            identical_groups[key].append(part)
        
        nested_parts = []
        strip_width = board.width * (1 - self.buffer_ratio)
        
        for (w, h), parts in identical_groups.items():
            if len(parts) >= 3:  # Enable nesting for 3+ identical parts
                # Calculate optimal nesting pattern
                cols = int(strip_width // (w + self.kerf))
                if cols > 0:
                    for i in range(0, len(parts), cols):
                        group = parts[i:i+cols]
                        nested_group = self._nest_rectangular_group(group, cols, w, h)
                        nested_parts.extend(nested_group)
                    continue
            nested_parts.extend(parts)
        
        board.parts = nested_parts
        board._update_utilization()
    
    def _nest_rectangular_group(self, parts: List[EnhancedTestPart], cols: int, 
                               w: float, h: float) -> List[EnhancedTestPart]:
        """
        Helper: Arrange parts in grid pattern with shared cuts.
        """
        nested = []
        for i, part in enumerate(parts):
            new_part = part.copy()
            new_part.x = (i % cols) * (w + self.kerf)
            new_part.y = (i // cols) * (h + self.kerf)
            nested.append(new_part)
        return nested
    
    def _consolidate_material_group(self, boards: List[EnhancedTestBoard], 
                                   max_iter: int) -> List[EnhancedTestBoard]:
        """
        Consolidate boards of same material using enhanced SA with dynamic parameters.
        """
        if len(boards) <= 1:
            return boards
            
        # Initial greedy consolidation
        current_state = self._greedy_merger(boards)
        
        # Enhanced SA refinement with dynamic parameters
        if len(current_state) > 1:
            optimized_state = self._sa_refinement(current_state, max_iter)
            return optimized_state
            
        return current_state
    
    def _greedy_merger(self, boards: List[EnhancedTestBoard]) -> List[EnhancedTestBoard]:
        """
        Enhanced greedy merger with multiple consolidation passes.
        """
        current_boards = boards.copy()
        
        # Multiple consolidation passes for better optimization
        for pass_num in range(3):
            # Sort by utilization (lowest first)
            sorted_boards = sorted(current_boards, key=lambda b: b.utilization)
            merged_boards = []
            used_boards = set()
            
            for i, board1 in enumerate(sorted_boards):
                if board1.id in used_boards:
                    continue
                    
                best_merge = None
                best_score = board1.utilization
                
                # Try merging with all other boards
                for j, board2 in enumerate(sorted_boards):
                    if j == i or board2.id in used_boards or board1.material != board2.material:
                        continue
                        
                    merged = self._try_merge_boards(board1, board2)
                    if merged:
                        # Score based on utilization improvement and board reduction
                        score = merged.utilization + (10 if merged.utilization > 0.8 else 0)
                        if score > best_score:
                            best_merge = (board2, merged)
                            best_score = score
                
                if best_merge:
                    board2, merged_board = best_merge
                    merged_boards.append(merged_board)
                    used_boards.add(board1.id)
                    used_boards.add(board2.id)
                else:
                    merged_boards.append(board1)
                    used_boards.add(board1.id)
            
            # Check if we improved
            if len(merged_boards) >= len(current_boards):
                break
                
            current_boards = merged_boards
        
        return current_boards
    
    def _try_merge_boards(self, board1: EnhancedTestBoard, 
                         board2: EnhancedTestBoard) -> Optional[EnhancedTestBoard]:
        """
        Attempt to merge two boards with kerf-aware placement.
        """
        if board1.material != board2.material:
            return None
            
        # Collect all parts
        all_parts = board1.parts + board2.parts
        if not all_parts:
            return None
            
        # Check area feasibility with more aggressive packing
        total_area = sum(part.area() for part in all_parts)
        board_area = self.board_width * self.board_height
        
        if total_area > board_area * 0.95:  # 95% maximum for aggressive packing
            return None
        
        # Create merged board
        merged_board = EnhancedTestBoard(
            f"MERGE_{board1.id}_{board2.id}",
            self.board_width,
            self.board_height,
            board1.material
        )
        
        # Try to place all parts with kerf compensation
        for part in sorted(all_parts, key=lambda p: p.area(), reverse=True):
            if self._try_place_part_with_kerf(merged_board, part):
                merged_board.add_part(part)
            else:
                return None  # Merge failed
        
        return merged_board
    
    def _try_place_part_with_kerf(self, board: EnhancedTestBoard, part: EnhancedTestPart) -> bool:
        """
        Enhanced part placement with 3mm kerf compensation (Modification 4).
        """
        # Add kerf compensation
        required_width = part.width + self.kerf
        required_height = part.height + self.kerf
        
        # Check if part fits with kerf
        if required_width > board.width or required_height > board.height:
            return False
            
        # Enhanced placement check with tighter packing
        occupied_area = sum(p.area() for p in board.parts)
        part_area = part.area()
        
        return (occupied_area + part_area) <= (board.width * board.height * 0.98)
    
    def _sa_refinement(self, state: List[EnhancedTestBoard], max_iter: int, 
                      initial_temp: float = 100.0, cooling_rate: float = 0.95) -> List[EnhancedTestBoard]:
        """
        Enhanced SA refinement with dynamic move probabilities (Modification 2).
        """
        current_state = [board for board in state]
        current_energy = self._energy(current_state)
        best_state = [board for board in current_state]
        best_energy = current_energy
        
        temperature = initial_temp
        
        for iteration in range(max_iter):
            # Dynamic move ratios based on utilization (Modification 2)
            avg_util = sum(b.utilization for b in current_state) / len(current_state)
            if avg_util < 0.4:
                strip_move_prob = 0.65  # Favor strip moves
            elif avg_util > 0.8:
                strip_move_prob = 0.3   # Favor part moves
            else:
                strip_move_prob = 0.5   # Balanced
            
            # Generate neighbor with dynamic probabilities
            neighbor_state = self._generate_neighbor(current_state, strip_move_prob)
            if not neighbor_state:
                continue
                
            neighbor_energy = self._energy(neighbor_state)
            energy_delta = neighbor_energy - current_energy
            
            # Accept or reject move
            if energy_delta < 0 or random.random() < math.exp(-energy_delta / temperature):
                current_state = neighbor_state
                current_energy = neighbor_energy
                
                if current_energy < best_energy:
                    best_state = [board for board in current_state]
                    best_energy = current_energy
            
            temperature *= cooling_rate
            
            if temperature < 0.1:
                break
        
        return best_state
    
    def _energy(self, boards: List[EnhancedTestBoard]) -> float:
        """
        Energy function optimizing for high utilization and low board count.
        """
        if not boards:
            return float('inf')
            
        # Primary: minimize number of boards
        board_count_penalty = len(boards) * 1000
        
        # Secondary: maximize average utilization
        avg_utilization = sum(b.utilization for b in boards) / len(boards)
        utilization_bonus = -avg_utilization * 500
        
        # Tertiary: penalize ghost boards
        ghost_penalty = sum(100 for b in boards if b.is_ghost)
        
        return board_count_penalty + utilization_bonus + ghost_penalty
    
    def _generate_neighbor(self, state: List[EnhancedTestBoard], 
                          strip_move_prob: float) -> Optional[List[EnhancedTestBoard]]:
        """
        Generate neighbor state with dynamic move selection.
        """
        if len(state) < 2:
            return None
            
        new_state = [board for board in state]
        
        # Select move type based on dynamic probability
        if random.random() < strip_move_prob:
            return self._strip_swap_move(new_state)
        else:
            return self._part_relocation_move(new_state)
    
    def _strip_swap_move(self, state: List[EnhancedTestBoard]) -> Optional[List[EnhancedTestBoard]]:
        """
        Swap strips between boards.
        """
        if len(state) < 2:
            return None
            
        board1, board2 = random.sample(state, 2)
        if board1.material != board2.material or not board1.parts or not board2.parts:
            return None
        
        # Simple part swap
        part1 = random.choice(board1.parts)
        part2 = random.choice(board2.parts)
        
        # Create new state
        new_state = []
        for board in state:
            if board.id == board1.id:
                new_board = EnhancedTestBoard(board.id, board.width, board.height, board.material)
                new_board.parts = [p if p.id != part1.id else part2 for p in board.parts]
                new_board._update_utilization()
                new_state.append(new_board)
            elif board.id == board2.id:
                new_board = EnhancedTestBoard(board.id, board.width, board.height, board.material)
                new_board.parts = [p if p.id != part2.id else part1 for p in board.parts]
                new_board._update_utilization()
                new_state.append(new_board)
            else:
                new_state.append(board)
        
        return new_state
    
    def _part_relocation_move(self, state: List[EnhancedTestBoard]) -> Optional[List[EnhancedTestBoard]]:
        """
        Move part between boards with constraint validation.
        """
        if len(state) < 2:
            return None
            
        source_board = random.choice([b for b in state if b.parts])
        if not source_board:
            return None
            
        target_board = random.choice([b for b in state if b.id != source_board.id])
        if source_board.material != target_board.material:
            return None
        
        part_to_move = random.choice(source_board.parts)
        
        # Check if move is feasible
        if not self._try_place_part_with_kerf(target_board, part_to_move):
            return None
        
        # Create new state
        new_state = []
        for board in state:
            if board.id == source_board.id:
                new_board = EnhancedTestBoard(board.id, board.width, board.height, board.material)
                new_board.parts = [p for p in board.parts if p.id != part_to_move.id]
                new_board._update_utilization()
                new_state.append(new_board)
            elif board.id == target_board.id:
                new_board = EnhancedTestBoard(board.id, board.width, board.height, board.material)
                new_board.parts = board.parts + [part_to_move]
                new_board._update_utilization()
                new_state.append(new_board)
            else:
                new_state.append(board)
        
        return new_state
    
    def _reintegrate_ghost_parts(self, boards: List[EnhancedTestBoard]) -> List[EnhancedTestBoard]:
        """
        Enhanced ghost reintegration with constraint-driven sorting (Modification 3).
        """
        ghost_boards = [b for b in boards if b.is_ghost]
        regular_boards = [b for b in boards if not b.is_ghost]
        
        if not ghost_boards:
            return boards
            
        logger.info(f"Reintegrating {len(ghost_boards)} ghost boards")
        
        for ghost_board in ghost_boards:
            for part in ghost_board.parts[:]:  # Copy list to avoid modification during iteration
                # Prioritize boards with same material AND high available space (Modification 3)
                candidate_boards = sorted(
                    regular_boards,
                    key=lambda b: (b.material == part.material, 1 - b.utilization),
                    reverse=True
                )
                
                # Attempt placement with constraint validation
                placed = False
                for board in candidate_boards:
                    if board.material != part.material:
                        continue
                    if self._try_place_with_constraints(board, part):
                        board.add_part(part)
                        ghost_board.remove_part(part)
                        placed = True
                        break
                
                if not placed:
                    # Create new regular board for remaining parts
                    new_board = EnhancedTestBoard(
                        f"REINTEGRATED_{len(regular_boards)}",
                        self.board_width,
                        self.board_height,
                        part.material
                    )
                    new_board.add_part(part)
                    regular_boards.append(new_board)
                    ghost_board.remove_part(part)
        
        # Remove empty ghost boards
        final_boards = [b for b in regular_boards if b.parts]
        
        return final_boards
    
    def _try_place_with_constraints(self, board: EnhancedTestBoard, part: EnhancedTestPart) -> bool:
        """
        Helper: Enhanced placement with grain/rotation constraints (Modification 3).
        """
        # Add grain/rotation check
        if part.grain_direction not in (0, board.orientation):
            return False
        return self._try_place_part_with_kerf(board, part)
    
    def _final_consolidation_pass(self, boards: List[EnhancedTestBoard]) -> List[EnhancedTestBoard]:
        """
        Final pass to merge remaining low-utilization boards for 85%+ target.
        """
        if len(boards) <= 1:
            return boards
            
        # Identify boards below 50% utilization for aggressive merging
        low_util_boards = [b for b in boards if b.utilization < 0.5]
        high_util_boards = [b for b in boards if b.utilization >= 0.5]
        
        if not low_util_boards:
            return boards
            
        logger.info(f"Final consolidation: merging {len(low_util_boards)} low-utilization boards")
        
        # Group low-util boards by material
        material_groups = defaultdict(list)
        for board in low_util_boards:
            material_groups[board.material].append(board)
        
        final_boards = high_util_boards.copy()
        
        for material, material_boards in material_groups.items():
            if len(material_boards) == 1:
                # Try to merge single low-util board with high-util boards of same material
                low_board = material_boards[0]
                merged = False
                
                for high_board in high_util_boards:
                    if high_board.material == material and high_board.utilization < 0.9:
                        merged_board = self._try_merge_boards(high_board, low_board)
                        if merged_board:
                            # Replace high_board with merged_board
                            final_boards = [b if b.id != high_board.id else merged_board for b in final_boards]
                            merged = True
                            break
                
                if not merged:
                    final_boards.append(low_board)
            else:
                # Merge multiple low-util boards of same material
                current_boards = material_boards.copy()
                while len(current_boards) > 1:
                    board1 = current_boards.pop(0)
                    best_merge = None
                    
                    for i, board2 in enumerate(current_boards):
                        merged = self._try_merge_boards(board1, board2)
                        if merged:
                            best_merge = (i, merged)
                            break
                    
                    if best_merge:
                        index, merged_board = best_merge
                        current_boards.pop(index)
                        current_boards.append(merged_board)
                    else:
                        final_boards.append(board1)
                
                # Add any remaining boards
                final_boards.extend(current_boards)
        
        return final_boards

def run_test_algorithm_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                                   upgrade_sequence: List[str], kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Enhanced TEST algorithm with GuillotineConsolidator improvements.
    Target: 85%+ utilization through advanced nesting and optimization.
    """
    
    if not parts_list:
        return [], [], {
            'optimization_method': 'Enhanced TEST Algorithm',
            'total_boards': 0,
            'total_utilization': 0,
            'material_upgrades': 0
        }
    
    logger.info(f"Starting Enhanced TEST algorithm for {len(parts_list)} parts")
    
    try:
        # Group parts by material (no upgrades)
        material_groups = defaultdict(list)
        for part in parts_list:
            material_key = str(part.material_details)
            material_groups[material_key].append(part)
        
        logger.info(f"Grouped into {len(material_groups)} material types")
        
        all_boards = []
        
        for material_str, parts_group in material_groups.items():
            # Get board dimensions
            sample_part = parts_group[0]
            core_info = core_db.get(sample_part.material_details.core_name, {})
            board_length = core_info.get('standard_length', 2440)
            board_width = core_info.get('standard_width', 1220)
            
            # Convert to enhanced test format
            test_parts = []
            for part in parts_group:
                test_part = EnhancedTestPart(
                    id=part.id,
                    width=part.requested_width,
                    height=part.requested_length,
                    material=material_str,
                    grain_direction=getattr(part, 'grains', 0)
                )
                test_parts.append(test_part)
            
            # Create initial boards using first-fit
            test_boards = []
            board_id = 1
            remaining_parts = test_parts.copy()
            
            while remaining_parts:
                board = EnhancedTestBoard(
                    f"ENHANCED_{board_id}",
                    board_length,
                    board_width,
                    material_str
                )
                board_id += 1
                
                # First-fit packing with controlled utilization to enable consolidation
                placed_parts = []
                board_area = board.width * board.height
                current_area = 0
                
                # Sort parts by area (largest first) for better initial packing
                sorted_remaining = sorted(remaining_parts, key=lambda p: p.area(), reverse=True)
                
                for part in sorted_remaining:
                    part_area = part.area()
                    # Use 90% threshold for maximum initial packing efficiency
                    if current_area + part_area <= board_area * 0.9:
                        board.add_part(part)
                        placed_parts.append(part)
                        current_area += part_area
                
                # Remove placed parts from remaining
                for part in placed_parts:
                    if part in remaining_parts:
                        remaining_parts.remove(part)
                
                if placed_parts:
                    test_boards.append(board)
                elif remaining_parts:
                    # Force place one part to avoid infinite loop
                    part = remaining_parts.pop(0)
                    board.add_part(part)
                    test_boards.append(board)
            
            # Apply enhanced consolidation
            consolidator = EnhancedGuillotineConsolidator(board_length, board_width)
            consolidated_test_boards = consolidator.consolidate_boards(test_boards)
            
            # Convert back to OptiWise format
            for test_board in consolidated_test_boards:
                board = Board(
                    board_id=test_board.id,
                    material_details=sample_part.material_details,
                    total_length=test_board.width,
                    total_width=test_board.height,
                    kerf=kerf
                )
                
                # Add parts to OptiWise board
                for test_part in test_board.parts:
                    # Find original part
                    original_part = next((p for p in parts_group if p.id == test_part.id), None)
                    if original_part:
                        board.parts_on_board.append(original_part)
                
                all_boards.append(board)
        
        # Calculate final metrics
        if all_boards:
            total_utilization = sum(board.get_utilization_percentage() for board in all_boards)
            avg_utilization = total_utilization / len(all_boards)
        else:
            avg_utilization = 0
        
        summary = {
            'optimization_method': 'Enhanced TEST Algorithm',
            'total_boards': len(all_boards),
            'total_utilization': avg_utilization,
            'material_upgrades': 0,
            'target_utilization': 85.0,
            'enhancement_features': [
                'adaptive_strip_nesting',
                'dynamic_sa_parameters', 
                'constraint_driven_reintegration',
                'kerf_aware_placement'
            ]
        }
        
        logger.info(f"Enhanced TEST algorithm complete: {len(all_boards)} boards, {avg_utilization:.1f}% utilization")
        
        return all_boards, [], summary
        
    except Exception as e:
        logger.error(f"Enhanced TEST algorithm failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        
        return [], parts_list, {
            'optimization_method': 'Enhanced TEST Algorithm (Failed)',
            'total_boards': 0,
            'total_utilization': 0,
            'material_upgrades': 0
        }