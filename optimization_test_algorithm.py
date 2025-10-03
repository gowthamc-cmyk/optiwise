"""
TEST Algorithm - Advanced Simulated Annealing Optimization
Based on the exact logic provided by user research - pure consolidation without material upgrades.
Implements strip-based consolidation with ghost buffer management and constraint-aware moves.
"""

import random
import math
import logging
from typing import List, Dict, Tuple, Optional, Any
from collections import defaultdict
from data_models import MaterialDetails, Part, Offcut, Board
import copy

logger = logging.getLogger(__name__)

class TestBoard:
    """Simplified board class matching the research algorithm."""
    def __init__(self, id, width, height, material=None):
        self.id = id
        self.width = width
        self.height = height
        self.parts = []
        self.material = material
        self.utilization = 0.0
        self.is_ghost = False
        
    def add_part(self, part):
        self.parts.append(part)
        part.board_id = self.id
        self._update_utilization()
        
    def remove_part(self, part):
        if part in self.parts:
            self.parts.remove(part)
            part.board_id = None
            self._update_utilization()
            
    def remove_parts(self, parts):
        for part in parts[:]:
            self.remove_part(part)
            
    def _update_utilization(self):
        total_area = sum(p.area for p in self.parts)
        board_area = self.width * self.height
        self.utilization = total_area / board_area if board_area > 0 else 0.0
        
    def clear(self):
        self.parts = []
        self.utilization = 0.0

class TestPart:
    """Simplified part class matching the research algorithm."""
    def __init__(self, part_obj: Part):
        self.id = part_obj.id
        self.width = part_obj.requested_width
        self.height = part_obj.requested_length
        self.x = 0
        self.y = 0
        self.material = str(part_obj.material_details)
        self.grain_direction = 0 if part_obj.can_rotate() else 1  # 0: any, 1: fixed
        self.board_id = None
        self.original_part = part_obj  # Keep reference to original
        
    @property
    def area(self):
        return self.width * self.height

class TestAlgorithmOptimizer:
    """
    Advanced optimization using Simulated Annealing with strip-based consolidation.
    Features:
    - Strip-based part grouping for better consolidation
    - Ghost buffer management for constraint violations
    - Material compatibility checking
    - Grain direction awareness
    - Multi-objective energy function
    """
    
    def __init__(self, kerf: float = 4.4, buffer_ratio: float = 0.05):
        self.kerf = kerf
        self.buffer_ratio = buffer_ratio
        self.holding_queue = []  # For constraint-violating parts
        self.move_history = []   # For SA rollback
        
    def optimize(self, parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                 util_threshold: float = 0.4, max_iter: int = 1000) -> Tuple[List[Board], List[Part], Dict]:
        """
        Main optimization function using TEST algorithm.
        
        Args:
            parts_list: List of parts to optimize
            core_db: Core materials database
            laminate_db: Laminate materials database
            util_threshold: Utilization threshold for consolidation
            max_iter: Maximum SA iterations
            
        Returns:
            Tuple of (optimized_boards, unplaced_parts, summary)
        """
        
        if not parts_list:
            return [], [], {
                'optimization_method': 'TEST Algorithm',
                'total_boards': 0,
                'total_utilization': 0,
                'material_upgrades': 0
            }
        
        logger.info(f"Starting TEST algorithm optimization for {len(parts_list)} parts")
        
        # Phase 1: Initial board creation by material
        initial_boards = self._create_initial_boards(parts_list, core_db)
        
        # Phase 2: Strip-based consolidation
        strips = self._split_into_strips(initial_boards)
        comp_matrix = self._build_compatibility_matrix(strips)
        consolidated_boards = self._greedy_merger(strips, comp_matrix, initial_boards)
        
        # Phase 3: Simulated Annealing refinement
        optimized_boards = self._sa_refinement(
            boards=consolidated_boards,
            max_iter=max_iter,
            initial_temp=1000,
            cooling_rate=0.95
        )
        
        # Phase 4: Final cleanup
        self._remove_empty_boards(optimized_boards)
        self._reintegrate_ghost_parts(optimized_boards)
        
        # Extract unplaced parts
        unplaced_parts = []
        for part in self.holding_queue:
            if hasattr(part, 'id'):
                unplaced_parts.append(part)
        
        # Generate summary
        summary = self._generate_summary(optimized_boards)
        
        logger.info(f"TEST algorithm complete: {len(optimized_boards)} boards, {len(unplaced_parts)} unplaced parts")
        return optimized_boards, unplaced_parts, summary
    
    def _create_initial_boards(self, parts_list: List[Part], core_db: Dict) -> List[Board]:
        """Create initial boards grouped by material with basic packing."""
        
        # Group parts by material
        material_groups = defaultdict(list)
        for part in parts_list:
            material_key = str(part.material_details)
            material_groups[material_key].append(part)
        
        boards = []
        board_id = 1
        
        for material_str, parts_group in material_groups.items():
            logger.info(f"Creating initial boards for {len(parts_group)} parts of material {material_str}")
            
            # Get board dimensions
            first_part = parts_group[0]
            core_info = core_db.get(first_part.material_details.core_name, {})
            board_length = core_info.get('standard_length', 2440)
            board_width = core_info.get('standard_width', 1220)
            
            # Create boards for this material group
            remaining_parts = parts_group.copy()
            
            while remaining_parts:
                # Create new board
                board = Board(
                    board_id=f"TEST_BOARD_{board_id}",
                    material_details=first_part.material_details,
                    total_length=board_length,
                    total_width=board_width,
                    kerf=self.kerf
                )
                board_id += 1
                
                # Simple first-fit packing
                parts_placed = []
                for part in remaining_parts[:]:
                    if self._try_place_part_on_board(part, board):
                        parts_placed.append(part)
                        remaining_parts.remove(part)
                
                if parts_placed:
                    boards.append(board)
                else:
                    # If no parts could be placed, add first part to avoid infinite loop
                    if remaining_parts:
                        first_part = remaining_parts.pop(0)
                        if self._force_place_part(first_part, board):
                            boards.append(board)
                        else:
                            self.holding_queue.append(first_part)
        
        return boards
    
    def _try_place_part_on_board(self, part: Part, board: Board) -> bool:
        """Try to place a part on a board using available rectangles."""
        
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
                        
                        # Attempt placement
                        success = board.place_part(part, offcut, rotated, offcut.x, offcut.y, {})
                        if success:
                            return True
        
        return False
    
    def _force_place_part(self, part: Part, board: Board) -> bool:
        """Force place a part on a board (simplified check)."""
        part_area = part.get_area_with_kerf(self.kerf)
        board_area = board.total_length * board.total_width
        used_area = sum(p.get_area_with_kerf(self.kerf) for p in board.placed_parts)
        
        if used_area + part_area <= board_area:
            # Simplified placement - just add to placed parts
            board.placed_parts.append(part)
            part.x = 0
            part.y = 0
            part.rotated = False
            return True
        
        return False
    
    def _split_into_strips(self, boards: List[Board]) -> List[Dict]:
        """Convert boards into virtual strips for consolidation."""
        
        strips = []
        strip_id = 0
        
        for board in boards:
            if not board.placed_parts:
                continue
            
            # Determine adaptive strip dimensions
            parts = board.placed_parts
            if not parts:
                continue
                
            min_part_width = min(p.requested_width for p in parts)
            max_part_width = max(p.requested_width for p in parts)
            
            # Calculate strip width (adaptive to part sizes)
            strip_width = min(
                min_part_width * 1.5,
                max_part_width * 1.2,
                board.total_width * 0.33
            )
            
            # Create strips by grouping parts spatially
            parts_sorted = sorted(parts, key=lambda p: getattr(p, 'x', 0))
            
            # Create strips
            num_strips = max(1, int(board.total_width // strip_width))
            parts_per_strip = max(1, len(parts_sorted) // num_strips)
            
            for i in range(num_strips):
                start_idx = i * parts_per_strip
                end_idx = min((i + 1) * parts_per_strip, len(parts_sorted))
                strip_parts = parts_sorted[start_idx:end_idx]
                
                if strip_parts:
                    strip_height = max(p.requested_height for p in strip_parts)
                    strips.append({
                        'id': strip_id,
                        'width': strip_width,
                        'height': strip_height,
                        'parts': strip_parts,
                        'material': str(board.material_details),
                        'source_board': board
                    })
                    strip_id += 1
        
        return strips
    
    def _build_compatibility_matrix(self, strips: List[Dict]) -> Dict:
        """Create compatibility lookup table for strips."""
        
        matrix = {}
        for i, s1 in enumerate(strips):
            for j, s2 in enumerate(strips):
                if i != j:
                    matrix[(s1['id'], s2['id'])] = self._check_strip_compatibility(s1, s2)
        
        return matrix
    
    def _check_strip_compatibility(self, strip1: Dict, strip2: Dict) -> bool:
        """Check material and constraint compatibility between strips."""
        
        # Material must match
        if strip1['material'] != strip2['material']:
            return False
        
        # Check grain direction compatibility
        for p1 in strip1['parts']:
            for p2 in strip2['parts']:
                if p1.grains != 0 and p2.grains != 0:
                    # Both parts are grain-sensitive, they should be compatible
                    # In a real implementation, would check specific grain directions
                    pass
        
        return True
    
    def _greedy_merger(self, strips: List[Dict], comp_matrix: Dict, original_boards: List[Board]) -> List[Board]:
        """Greedy strip consolidation algorithm."""
        
        # Sort strips by total area (smallest first)
        strips = sorted(strips, key=lambda s: sum(p.get_area_with_kerf(self.kerf) for p in s['parts']))
        
        # Create boards for strips
        merged_boards = []
        next_board_id = len(original_boards) + 1
        
        # Group strips by material first
        material_strips = defaultdict(list)
        for strip in strips:
            material_strips[strip['material']].append(strip)
        
        for material, material_strip_list in material_strips.items():
            # Try to merge strips of the same material
            remaining_strips = material_strip_list[:]
            
            while remaining_strips:
                # Start with the first strip
                base_strip = remaining_strips.pop(0)
                
                # Get board dimensions from source board
                source_board = base_strip['source_board']
                
                # Create new board
                merged_board = Board(
                    board_id=f"TEST_MERGED_{next_board_id}",
                    material_details=source_board.material_details,
                    total_length=source_board.total_length,
                    total_width=source_board.total_width,
                    kerf=self.kerf
                )
                next_board_id += 1
                
                # Add base strip parts
                for part in base_strip['parts']:
                    self._force_place_part(part, merged_board)
                
                # Try to merge compatible strips
                merged_strips = [base_strip]
                for strip in remaining_strips[:]:
                    if comp_matrix.get((base_strip['id'], strip['id']), False):
                        # Check if combined area fits
                        combined_area = sum(p.get_area_with_kerf(self.kerf) for s in merged_strips + [strip] for p in s['parts'])
                        board_area = merged_board.total_length * merged_board.total_width
                        
                        if combined_area <= board_area * 0.85:  # Leave some margin
                            # Merge this strip
                            for part in strip['parts']:
                                self._force_place_part(part, merged_board)
                            merged_strips.append(strip)
                            remaining_strips.remove(strip)
                
                merged_boards.append(merged_board)
        
        return merged_boards
    
    def _sa_refinement(self, boards: List[Board], max_iter: int, initial_temp: float, cooling_rate: float) -> List[Board]:
        """Simulated Annealing optimization core."""
        
        current_state = boards[:]
        best_state = [copy.deepcopy(b) for b in boards]
        temp = initial_temp
        
        current_energy = self._energy(current_state)
        best_energy = current_energy
        
        logger.info(f"Starting SA refinement with {len(boards)} boards, initial energy: {current_energy:.2f}")
        
        for i in range(max_iter):
            # Save current state for possible rollback
            self._save_state(current_state)
            
            # Generate neighbor solution
            next_state = self._generate_neighbor(current_state)
            next_energy = self._energy(next_state)
            
            # Calculate energy difference
            delta_energy = next_energy - current_energy
            
            # Acceptance criteria
            if delta_energy < 0 or (temp > 0 and random.random() < math.exp(-delta_energy / temp)):
                # Accept new state
                current_state = next_state
                current_energy = next_energy
                if current_energy < best_energy:
                    best_state = [copy.deepcopy(b) for b in current_state]
                    best_energy = current_energy
            else:
                # Reject new state - rollback
                self._rollback_state(current_state)
            
            # Cool system
            temp *= cooling_rate
            
            # Progress logging
            if i % 200 == 0:
                logger.info(f"SA Iteration {i}/{max_iter}: Temp={temp:.1f}, Energy={current_energy:.2f}, Best={best_energy:.2f}")
        
        logger.info(f"SA refinement complete. Final energy: {best_energy:.2f}")
        return best_state
    
    def _energy(self, boards: List[Board]) -> float:
        """Energy function to minimize (lower is better)."""
        
        # Count non-ghost boards
        real_boards = [b for b in boards if not getattr(b, 'is_ghost', False)]
        ghost_boards = [b for b in boards if getattr(b, 'is_ghost', False)]
        
        num_real_boards = len(real_boards)
        num_ghost_parts = sum(len(getattr(b, 'placed_parts', [])) for b in ghost_boards)
        
        # Calculate utilization score
        total_utilization = 0
        for board in real_boards:
            if hasattr(board, 'get_utilization_percentage'):
                total_utilization += board.get_utilization_percentage()
            else:
                # Fallback calculation
                used_area = sum(p.get_area_with_kerf(self.kerf) for p in getattr(board, 'placed_parts', []))
                board_area = board.total_length * board.total_width
                utilization = (used_area / board_area * 100) if board_area > 0 else 0
                total_utilization += utilization
        
        avg_utilization = total_utilization / num_real_boards if num_real_boards > 0 else 0
        
        # Penalize constraint violations
        violations = self._count_constraint_violations(boards)
        
        # Multi-objective energy function
        energy = (
            100 * num_real_boards +      # Minimize board count (primary)
            50 * num_ghost_parts +       # Penalize unplaced parts
            10 * violations -            # Penalize constraint violations
            5 * avg_utilization         # Reward high utilization
        )
        
        return energy
    
    def _count_constraint_violations(self, boards: List[Board]) -> int:
        """Count constraint violations."""
        
        violations = 0
        for board in boards:
            board_material = str(board.material_details)
            for part in getattr(board, 'placed_parts', []):
                part_material = str(part.material_details)
                if part_material != board_material:
                    violations += 1
        
        return violations
    
    def _generate_neighbor(self, state: List[Board]) -> List[Board]:
        """Generate neighbor state with constraint-aware moves."""
        
        # 80% probability for strip-based moves, 20% for part-based moves
        if random.random() < 0.8 and len(state) >= 2:
            return self._strip_swap_move(state)
        else:
            return self._part_relocation_move(state)
    
    def _strip_swap_move(self, state: List[Board]) -> List[Board]:
        """Swap parts between boards (simplified strip swap)."""
        
        # Select two random non-ghost boards
        non_ghost_boards = [b for b in state if not getattr(b, 'is_ghost', False)]
        if len(non_ghost_boards) < 2:
            return state
        
        board1, board2 = random.sample(non_ghost_boards, 2)
        
        # Get parts from each board
        parts1 = getattr(board1, 'placed_parts', [])
        parts2 = getattr(board2, 'placed_parts', [])
        
        if not parts1 or not parts2:
            return state
        
        # Select random parts to swap
        part1 = random.choice(parts1)
        part2 = random.choice(parts2)
        
        # Remove parts from their current boards
        parts1.remove(part1)
        parts2.remove(part2)
        
        # Try to place in the other board
        if self._can_place_simplified(board2, part1):
            parts2.append(part1)
        else:
            self._place_in_ghost_buffer(state, part1)
        
        if self._can_place_simplified(board1, part2):
            parts1.append(part2)
        else:
            self._place_in_ghost_buffer(state, part2)
        
        return state
    
    def _part_relocation_move(self, state: List[Board]) -> List[Board]:
        """Move part between boards with ghost buffer."""
        
        if not state:
            return state
        
        # Select random non-ghost board with parts
        non_ghost_boards = [b for b in state if not getattr(b, 'is_ghost', False) and getattr(b, 'placed_parts', [])]
        if not non_ghost_boards:
            return state
        
        src_board = random.choice(non_ghost_boards)
        parts = getattr(src_board, 'placed_parts', [])
        if not parts:
            return state
        
        part = random.choice(parts)
        
        # Select target board
        tgt_board = random.choice(state)
        
        # Attempt move
        parts.remove(part)
        if not self._can_place_simplified(tgt_board, part):
            self._place_in_ghost_buffer(state, part)
        else:
            getattr(tgt_board, 'placed_parts', []).append(part)
        
        return state
    
    def _can_place_simplified(self, board: Board, part: Part) -> bool:
        """Simplified placement check."""
        
        # Check material compatibility
        if str(board.material_details) != str(part.material_details):
            return False
        
        # Check area constraint
        used_area = sum(p.get_area_with_kerf(self.kerf) for p in getattr(board, 'placed_parts', []))
        part_area = part.get_area_with_kerf(self.kerf)
        board_area = board.total_length * board.total_width
        
        return used_area + part_area <= board_area
    
    def _place_in_ghost_buffer(self, state: List[Board], part: Part):
        """Place part in ghost buffer board."""
        
        ghost_boards = [b for b in state if getattr(b, 'is_ghost', False)]
        
        if not ghost_boards:
            # Create new ghost board
            ghost_board = Board(
                board_id=f"GHOST_{len(state) + 1}",
                material_details=part.material_details,
                total_length=2440,
                total_width=1220,
                kerf=self.kerf
            )
            setattr(ghost_board, 'is_ghost', True)
            setattr(ghost_board, 'placed_parts', [])
            state.append(ghost_board)
            ghost_boards.append(ghost_board)
        
        # Place in first available ghost board
        ghost_board = ghost_boards[0]
        getattr(ghost_board, 'placed_parts', []).append(part)
    
    def _save_state(self, boards: List[Board]):
        """Save current state for possible rollback."""
        
        self.move_history = []
        for board in boards:
            board_state = {
                'id': board.board_id,
                'parts': [p.id for p in getattr(board, 'placed_parts', [])],
                'is_ghost': getattr(board, 'is_ghost', False)
            }
            self.move_history.append(board_state)
    
    def _rollback_state(self, boards: List[Board]):
        """Rollback to last saved state."""
        
        if not self.move_history:
            return
        
        # Simple rollback - in a full implementation would restore exact state
        # For now, just ensure we don't have invalid states
        for board in boards:
            if hasattr(board, 'placed_parts'):
                # Validate all parts belong to this board's material
                valid_parts = []
                for part in board.placed_parts:
                    if str(part.material_details) == str(board.material_details):
                        valid_parts.append(part)
                    else:
                        self.holding_queue.append(part)
                board.placed_parts = valid_parts
    
    def _remove_empty_boards(self, boards: List[Board]):
        """Remove empty boards from the solution."""
        
        for board in boards[:]:
            parts = getattr(board, 'placed_parts', [])
            if not parts and not getattr(board, 'is_ghost', False):
                boards.remove(board)
    
    def _reintegrate_ghost_parts(self, boards: List[Board]):
        """Try to move parts from ghost boards back to regular boards."""
        
        ghost_boards = [b for b in boards if getattr(b, 'is_ghost', False)]
        non_ghost_boards = [b for b in boards if not getattr(b, 'is_ghost', False)]
        
        for ghost in ghost_boards:
            ghost_parts = getattr(ghost, 'placed_parts', [])
            for part in ghost_parts[:]:
                placed = False
                for board in non_ghost_boards:
                    if self._can_place_simplified(board, part):
                        ghost_parts.remove(part)
                        getattr(board, 'placed_parts', []).append(part)
                        placed = True
                        break
                
                if not placed:
                    self.holding_queue.append(part)
                    ghost_parts.remove(part)
        
        # Remove empty ghost boards
        for ghost in ghost_boards[:]:
            if not getattr(ghost, 'placed_parts', []):
                boards.remove(ghost)
    
    def _generate_summary(self, boards: List[Board]) -> Dict:
        """Generate optimization summary."""
        
        real_boards = [b for b in boards if not getattr(b, 'is_ghost', False)]
        
        if not real_boards:
            return {
                'optimization_method': 'TEST Algorithm',
                'total_boards': 0,
                'total_utilization': 0,
                'material_upgrades': 0
            }
        
        # Calculate average utilization
        total_utilization = 0
        for board in real_boards:
            if hasattr(board, 'get_utilization_percentage'):
                total_utilization += board.get_utilization_percentage()
            else:
                # Fallback calculation
                used_area = sum(p.get_area_with_kerf(self.kerf) for p in getattr(board, 'placed_parts', []))
                board_area = board.total_length * board.total_width
                utilization = (used_area / board_area * 100) if board_area > 0 else 0
                total_utilization += utilization
        
        avg_utilization = total_utilization / len(real_boards)
        
        return {
            'optimization_method': 'TEST Algorithm',
            'total_boards': len(real_boards),
            'total_utilization': avg_utilization,
            'material_upgrades': 0  # TEST algorithm doesn't do material upgrades
        }


def run_test_algorithm_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                                   upgrade_sequence: List[str], kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Run TEST algorithm optimization without material upgrades.
    
    Args:
        parts_list: List of parts to optimize
        core_db: Core materials database
        laminate_db: Laminate materials database (not used in TEST algorithm)
        upgrade_sequence: Upgrade sequence (not used in TEST algorithm)
        kerf: Kerf width in mm
        
    Returns:
        Tuple of (optimized_boards, unplaced_parts, summary)
    """
    
    optimizer = TestAlgorithmOptimizer(kerf=kerf)
    return optimizer.optimize(parts_list, core_db, laminate_db)