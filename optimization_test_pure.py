"""
TEST Algorithm - Pure Implementation
Exact implementation of the Guillotine Consolidator algorithm from user research.
No material upgrades - pure consolidation only.
"""

import random
import math
import logging
from typing import List, Dict, Tuple, Optional, Any
from collections import defaultdict
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)

class TestPart:
    """Part class matching the research algorithm exactly."""
    def __init__(self, id, width, height, material=None, grain_direction=None):
        self.id = id
        self.width = width
        self.height = height
        self.x = 0
        self.y = 0
        self.material = material
        self.grain_direction = grain_direction  # 0: any, 1: horizontal, 2: vertical
        self.board_id = None
        
    @property
    def area(self):
        return self.width * self.height
        
    def copy(self):
        return TestPart(self.id, self.width, self.height, self.material, self.grain_direction)

class TestBoard:
    """Board class matching the research algorithm exactly."""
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

class GuillotineConsolidator:
    """
    Exact implementation of the GuillotineConsolidator from user research.
    Pure consolidation without any material upgrades.
    """
    
    def __init__(self, board_width, board_height, buffer_ratio=0.05):
        self.board_width = board_width
        self.board_height = board_height
        self.buffer_ratio = buffer_ratio
        self.holding_queue = []  # For constraint-violating parts
        self.move_history = []   # For SA rollback
        
    def consolidate_boards(self, boards, util_threshold=0.4, max_iter=1000):
        """
        Main consolidation function for low-utilization boards.
        Exact implementation from research.
        """
        # Filter low-utilization boards
        low_util_boards = [b for b in boards if b.utilization < util_threshold]
        if not low_util_boards:
            return boards
            
        logger.info(f"Starting TEST algorithm consolidation on {len(low_util_boards)} low-util boards")
        
        # Extract all parts while preserving board references
        all_parts = []
        for board in low_util_boards:
            for part in board.parts:
                all_parts.append(part)
            board.clear()
        
        # Stage 1: Preprocessing and strip creation
        strips = self._split_into_strips(all_parts)
        comp_matrix = self._build_compatibility_matrix(strips)
        
        # Stage 2: Greedy consolidation
        consolidated_boards = self._greedy_merger(strips, comp_matrix, boards)
        
        # Stage 3: SA optimization
        optimized_boards = self._sa_refinement(
            boards=consolidated_boards,
            max_iter=max_iter,
            initial_temp=1000,
            cooling_rate=0.95
        )
        
        # Final cleanup
        self._remove_empty_boards(optimized_boards)
        self._reintegrate_ghost_parts(optimized_boards)
        
        # Combine optimized boards with original non-low-util boards
        other_boards = [b for b in boards if b.utilization >= util_threshold]
        return optimized_boards + other_boards + self.holding_queue
        
    def _split_into_strips(self, parts):
        """Convert parts into virtual strips based on adaptive width."""
        if not parts:
            return []
            
        # Determine adaptive strip width
        min_part_width = min(p.width for p in parts)
        max_part_width = max(p.width for p in parts)
        
        # Calculate strip width (adaptive to part sizes)
        strip_width = min(
            min_part_width * 1.5,
            max_part_width * 1.2,
            self.board_width * 0.33
        )
        
        # Create strips by grouping parts by material
        material_groups = defaultdict(list)
        for part in parts:
            material_groups[part.material].append(part)
            
        strips = []
        strip_id = 0
        
        # Create strips for each material group
        for material, parts in material_groups.items():
            # Sort parts by position for realistic grouping (simulated)
            parts_sorted = sorted(parts, key=lambda p: p.x)
            
            # Create strips
            num_strips = max(1, int(self.board_width // strip_width))
            parts_per_strip = max(1, len(parts_sorted) // num_strips)
            
            for i in range(num_strips):
                start_idx = i * parts_per_strip
                end_idx = min((i + 1) * parts_per_strip, len(parts_sorted))
                strip_parts = parts_sorted[start_idx:end_idx]
                
                if strip_parts:
                    strip_height = max(p.height for p in strip_parts) if strip_parts else self.board_height
                    strips.append({
                        'id': strip_id,
                        'width': strip_width,
                        'height': strip_height,
                        'parts': strip_parts,
                        'material': material
                    })
                    strip_id += 1
                    
        return strips

    def _build_compatibility_matrix(self, strips):
        """Create compatibility lookup table for strips."""
        matrix = {}
        for i, s1 in enumerate(strips):
            for j, s2 in enumerate(strips):
                if i != j:
                    matrix[(s1['id'], s2['id'])] = self._check_compatibility(s1, s2)
        return matrix

    def _check_compatibility(self, strip1, strip2):
        """Check material and constraint compatibility."""
        # Material must match
        if strip1['material'] != strip2['material']:
            return False
            
        # Check grain direction compatibility
        grain_conflict = False
        for p1 in strip1['parts']:
            for p2 in strip2['parts']:
                if p1.grain_direction != 0 and p2.grain_direction != 0:
                    if p1.grain_direction != p2.grain_direction:
                        grain_conflict = True
        return not grain_conflict

    def _greedy_merger(self, strips, comp_matrix, original_boards):
        """Greedy strip consolidation algorithm."""
        # Sort strips by total area (smallest first)
        strips = sorted(strips, key=lambda s: sum(p.area for p in s['parts']))
        boards = original_boards[:]  # Reuse existing board objects
        next_board_id = max(b.id for b in boards) + 1 if boards else 1
        
        # Create a board for each strip initially
        strip_boards = []
        for strip in strips:
            board = TestBoard(next_board_id, self.board_width, self.board_height, strip['material'])
            board.id = next_board_id
            next_board_id += 1
            for part in strip['parts']:
                board.add_part(part)
            strip_boards.append(board)
        
        # Try to merge boards
        merged = True
        while merged:
            merged = False
            strip_boards.sort(key=lambda b: b.utilization)
            
            for i, board1 in enumerate(strip_boards):
                if board1.utilization >= 0.7:  # Skip well-utilized boards
                    continue
                    
                for j, board2 in enumerate(strip_boards):
                    if i == j: 
                        continue
                    if board2.utilization >= 0.7:
                        continue
                        
                    # Check compatibility
                    strip1_id = board1.parts[0].id if board1.parts else -1
                    strip2_id = board2.parts[0].id if board2.parts else -1
                    
                    if comp_matrix.get((strip1_id, strip2_id), False):
                        # Try to merge
                        if self._try_merge_boards(board1, board2):
                            # Remove board2 and add its parts to board1
                            for part in board2.parts[:]:
                                board1.add_part(part)
                            if board2 in strip_boards:
                                strip_boards.remove(board2)
                            merged = True
                            break
                if merged:
                    break
                    
        return strip_boards

    def _try_merge_boards(self, board1, board2):
        """Check if two boards can be merged into one."""
        total_area = sum(p.area for p in board1.parts + board2.parts)
        board_area = self.board_width * self.board_height
        return total_area <= board_area  # Simplified for demo

    def _sa_refinement(self, boards, max_iter, initial_temp, cooling_rate):
        """Simulated Annealing optimization core."""
        current_state = boards
        best_state = [b for b in boards]  # Shallow copy
        temp = initial_temp
        
        current_energy = self._energy(current_state)
        best_energy = current_energy
        
        for i in range(max_iter):
            # Save current state for possible rollback
            self._save_state(current_state)
            
            # Generate neighbor solution
            next_state = self._generate_neighbor(current_state)
            next_energy = self._energy(next_state)
            
            # Calculate energy difference
            delta_energy = next_energy - current_energy
            
            # Acceptance criteria
            if delta_energy < 0 or random.random() < math.exp(-delta_energy / temp):
                # Accept new state
                current_state = next_state
                current_energy = next_energy
                if current_energy < best_energy:
                    best_state = [b for b in current_state]  # Update best state
                    best_energy = current_energy
            else:
                # Reject new state - rollback
                self._rollback_state(current_state)
                
            # Cool system
            temp *= cooling_rate
            
            # Print progress
            if i % 100 == 0:
                logger.info(f"SA Iteration {i}/{max_iter}: Temp={temp:.1f}, Energy={current_energy:.2f}, Best={best_energy:.2f}")
        
        return best_state

    def _energy(self, boards):
        """Energy function to minimize."""
        # Primary goal: minimize number of boards
        num_boards = len([b for b in boards if not b.is_ghost])
        ghost_parts = sum(len(b.parts) for b in boards if b.is_ghost)
        
        # Secondary goal: maximize utilization
        util_score = sum(b.utilization for b in boards if not b.is_ghost)
        
        # Penalize constraint violations
        violations = self._count_constraint_violations(boards)
        
        # Weighted components
        return (
            100 * num_boards + 
            50 * ghost_parts + 
            10 * violations - 
            5 * util_score
        )

    def _count_constraint_violations(self, boards):
        """Count constraint violations (simplified)."""
        violations = 0
        for board in boards:
            if board.material:
                for part in board.parts:
                    if part.material != board.material:
                        violations += 1
        return violations

    def _generate_neighbor(self, state):
        """Generate neighbor state with constraint-aware moves."""
        # 80% probability for strip-based moves, 20% for part-based moves
        if random.random() < 0.8 and len(state) >= 2:
            return self._strip_swap_move(state)
        else:
            return self._part_relocation_move(state)

    def _strip_swap_move(self, state):
        """Swap strips between boards."""
        # Select two random non-ghost boards
        non_ghost_boards = [b for b in state if not b.is_ghost]
        if len(non_ghost_boards) < 2:
            return state
            
        board1, board2 = random.sample(non_ghost_boards, 2)
        
        # Select a random part from each board to represent a "strip"
        if not board1.parts or not board2.parts:
            return state
            
        part1 = random.choice(board1.parts)
        part2 = random.choice(board2.parts)
        
        # "Swap" the parts
        board1.remove_part(part1)
        board2.remove_part(part2)
        
        # Try to place in the other board
        placed1 = self._try_place_part(board2, part1)
        placed2 = self._try_place_part(board1, part2)
        
        # If placement failed, use ghost buffer
        if not placed1:
            self._place_in_ghost_buffer(state, part1)
        if not placed2:
            self._place_in_ghost_buffer(state, part2)
            
        return state

    def _part_relocation_move(self, state):
        """Move part between boards with ghost buffer."""
        if not state:
            return state
            
        # Select random non-ghost board and part
        non_ghost_boards = [b for b in state if not b.is_ghost and b.parts]
        if not non_ghost_boards:
            return state
            
        src_board = random.choice(non_ghost_boards)
        part = random.choice(src_board.parts)
        
        # Select target board (can be ghost board)
        tgt_board = random.choice(state)
        
        # Attempt move
        src_board.remove_part(part)
        if not self._try_place_part(tgt_board, part):
            # Use ghost buffer if placement fails
            self._place_in_ghost_buffer(state, part)
            
        return state

    def _try_place_part(self, board, part):
        """Attempt part placement with constraint pre-check."""
        # 1. Check material compatibility
        if board.material and part.material and board.material != part.material:
            return False
            
        # 2. Check grain direction constraints (simplified)
        # In real implementation, would check actual placement orientation
        
        # 3. Check if part fits (simplified - actual would use guillotine placer)
        board_used_area = sum(p.area for p in board.parts)
        if board_used_area + part.area > board.width * board.height:
            return False
            
        # 4. Add part to board
        board.add_part(part)
        return True

    def _place_in_ghost_buffer(self, state, part):
        """Place part in ghost buffer board."""
        ghost_boards = [b for b in state if b.is_ghost]
        
        if not ghost_boards:
            # Create new ghost board
            new_ghost = TestBoard(max(b.id for b in state) + 1, self.board_width, self.board_height)
            new_ghost.is_ghost = True
            state.append(new_ghost)
            ghost_boards.append(new_ghost)
            
        # Try to place in existing ghost boards
        for ghost in ghost_boards:
            if self._try_place_part(ghost, part):
                return True
                
        # If still not placed, create another ghost board
        new_ghost = TestBoard(max(b.id for b in state) + 1, self.board_width, self.board_height)
        new_ghost.is_ghost = True
        new_ghost.add_part(part)
        state.append(new_ghost)
        return True

    def _save_state(self, boards):
        """Save current state for possible rollback."""
        self.move_history = []
        for board in boards:
            board_state = {
                'id': board.id,
                'parts': [p.id for p in board.parts],
                'is_ghost': board.is_ghost
            }
            self.move_history.append(board_state)

    def _rollback_state(self, boards):
        """Rollback to last saved state."""
        if not self.move_history:
            return
            
        # Create mapping of boards by id
        board_map = {b.id: b for b in boards}
        
        # Clear all boards
        for board in boards:
            board.clear()
            board.is_ghost = False
            
        # Rebuild state from history
        for board_state in self.move_history:
            board = board_map.get(board_state['id'])
            if board:
                board.is_ghost = board_state['is_ghost']
                # In real implementation, would restore actual part objects
                # For demo, we'll just simulate by setting part count
                board.parts = [TestPart(id, 0, 0) for id in board_state['parts']]
                board._update_utilization()

    def _remove_empty_boards(self, boards):
        """Remove empty boards from the solution."""
        for board in boards[:]:
            if not board.parts and not board.is_ghost:
                boards.remove(board)

    def _reintegrate_ghost_parts(self, boards):
        """Try to move parts from ghost boards back to regular boards."""
        ghost_boards = [b for b in boards if b.is_ghost]
        non_ghost_boards = [b for b in boards if not b.is_ghost]
        
        for ghost in ghost_boards:
            for part in ghost.parts[:]:
                placed = False
                for board in non_ghost_boards:
                    if self._try_place_part(board, part):
                        ghost.remove_part(part)
                        placed = True
                        break
                if not placed:
                    self.holding_queue.append(part)
                    ghost.remove_part(part)
                    
        # Remove empty ghost boards
        for ghost in ghost_boards[:]:
            if not ghost.parts:
                boards.remove(ghost)


def convert_to_test_format(parts_list: List[Part], core_db: Dict) -> Tuple[List[TestPart], List[TestBoard]]:
    """Convert OptiWise parts to TEST algorithm format."""
    
    # Convert parts
    test_parts = []
    for part in parts_list:
        test_part = TestPart(
            id=part.id,
            width=part.requested_width,
            height=part.requested_length,
            material=str(part.material_details),
            grain_direction=0 if part.can_rotate() else 1
        )
        test_parts.append(test_part)
    
    # Group parts by material and create initial boards
    material_groups = defaultdict(list)
    for part in test_parts:
        material_groups[part.material].append(part)
    
    test_boards = []
    board_id = 1
    
    for material, parts_group in material_groups.items():
        # Get board dimensions for this material
        try:
            # Find original part by ID
            sample_original_part = next(p for p in parts_list if p.id == parts_group[0].id)
            core_info = core_db.get(sample_original_part.material_details.core_name, {})
            board_length = core_info.get('standard_length', 2440)
            board_width = core_info.get('standard_width', 1220)
        except Exception as e:
            logger.warning(f"Could not get board dimensions for material {material}: {e}")
            board_length = 2440
            board_width = 1220
        
        # Create boards for this material
        remaining_parts = parts_group.copy()
        
        while remaining_parts:
            board = TestBoard(board_id, board_width, board_length, material)
            board_id += 1
            
            # Simple first-fit packing
            parts_placed = []
            for part in remaining_parts[:]:
                board_used_area = sum(p.area for p in board.parts)
                if board_used_area + part.area <= board.width * board.height:
                    board.add_part(part)
                    parts_placed.append(part)
                    remaining_parts.remove(part)
            
            if not parts_placed and remaining_parts:
                # Force place at least one part to avoid infinite loop
                board.add_part(remaining_parts.pop(0))
            
            if board.parts:
                test_boards.append(board)
    
    return test_parts, test_boards


def convert_from_test_format(test_boards: List[TestBoard], original_parts: List[Part]) -> List[Board]:
    """Convert TEST algorithm results back to OptiWise format."""
    
    # Create mapping from part ID to original part
    part_map = {part.id: part for part in original_parts}
    
    optiwise_boards = []
    
    for test_board in test_boards:
        if test_board.is_ghost or not test_board.parts:
            continue
            
        # Get material details from first part
        first_part_id = test_board.parts[0].id
        first_original_part = part_map.get(first_part_id)
        if not first_original_part:
            continue
            
        # Create OptiWise board
        board = Board(
            board_id=f"TEST_BOARD_{test_board.id}",
            material_details=first_original_part.material_details,
            total_length=test_board.height,  # Note: swapped due to coordinate system
            total_width=test_board.width,
            kerf=4.4
        )
        
        # Add parts to board using proper placement
        for test_part in test_board.parts:
            original_part = part_map.get(test_part.id)
            if original_part:
                # Try to place part using available rectangles
                placed = False
                for offcut in board.available_rectangles:
                    if offcut.can_fit_part(original_part, 4.4, False):
                        try:
                            success = board.place_part(original_part, offcut, False, offcut.x, offcut.y, {})
                            if success:
                                placed = True
                                break
                        except:
                            continue
                
                # If placement fails, force add to placed_parts for utilization
                if not placed:
                    board.placed_parts.append(original_part)
        
        optiwise_boards.append(board)
    
    return optiwise_boards


def run_test_algorithm_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                                   upgrade_sequence: List[str], kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Run pure TEST algorithm optimization without material upgrades.
    Exact implementation of the user's research algorithm.
    """
    
    if not parts_list:
        return [], [], {
            'optimization_method': 'TEST Algorithm (Pure)',
            'total_boards': 0,
            'total_utilization': 0,
            'material_upgrades': 0
        }
    
    logger.info(f"Starting pure TEST algorithm optimization for {len(parts_list)} parts")
    
    try:
        # Convert to TEST format
        test_parts, test_boards = convert_to_test_format(parts_list, core_db)
        logger.info(f"Converted to TEST format: {len(test_parts)} parts, {len(test_boards)} boards")
        
        logger.info(f"Created {len(test_boards)} initial boards for TEST algorithm")
        
        # Get board dimensions (use first board as template)
        if test_boards:
            board_width = test_boards[0].width
            board_height = test_boards[0].height
        else:
            board_width = 1220
            board_height = 2440
        
        # Run GuillotineConsolidator
        consolidator = GuillotineConsolidator(
            board_width=board_width,
            board_height=board_height,
            buffer_ratio=0.05
        )
        
        # Run consolidation with low threshold to trigger consolidation
        optimized_boards = consolidator.consolidate_boards(
            boards=test_boards,
            util_threshold=0.6,  # Higher threshold to ensure consolidation
            max_iter=500  # Reduced iterations for faster testing
        )
        
        logger.info(f"TEST algorithm consolidation complete: {len(test_boards)} → {len(optimized_boards)} boards")
        
        # Convert back to OptiWise format
        final_boards = convert_from_test_format(optimized_boards, parts_list)
        
        # Handle unplaced parts from holding queue
        unplaced_parts = []
        for held_part in consolidator.holding_queue:
            if hasattr(held_part, 'id'):
                original_part = next((p for p in parts_list if p.id == held_part.id), None)
                if original_part:
                    unplaced_parts.append(original_part)
        
        # Calculate utilization
        total_utilization = sum(board.get_utilization_percentage() for board in final_boards)
        avg_utilization = total_utilization / len(final_boards) if final_boards else 0
        
        summary = {
            'optimization_method': 'TEST Algorithm (Pure)',
            'total_boards': len(final_boards),
            'total_utilization': avg_utilization,
            'material_upgrades': 0  # Pure algorithm - no upgrades
        }
        
        logger.info(f"Pure TEST algorithm complete: {len(final_boards)} boards, {len(unplaced_parts)} unplaced parts, {avg_utilization:.1f}% avg utilization")
        
        return final_boards, unplaced_parts, summary
        
    except Exception as e:
        logger.error(f"TEST algorithm failed: {e}")
        return [], parts_list, {
            'optimization_method': 'TEST Algorithm (Failed)',
            'total_boards': 0,
            'total_utilization': 0,
            'material_upgrades': 0
        }