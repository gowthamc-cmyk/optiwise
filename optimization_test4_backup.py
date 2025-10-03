"""
TEST 4 Algorithm: Enhanced Master Optimizer with Skyline and Shelf Packing
Based on the provided algorithm with OptiWise adaptations for guillotine constraints and material compatibility.
"""

import logging
from copy import deepcopy
from math import ceil
from collections import namedtuple
from typing import List, Dict, Tuple, Optional

from data_models import Part, Board, MaterialDetails

logger = logging.getLogger(__name__)

# Enhanced Data Structures for Test 4
PlacedPart = namedtuple('PlacedPart', ['part', 'x', 'y', 'rotated'])

class Test4Part:
    """Enhanced part representation for Test 4 algorithm."""
    def __init__(self, part_id: str, length: float, width: float, grain_sensitive: bool = True, original_part: Part = None):
        self.id = part_id
        self.length = length
        self.width = width
        self.area = length * width
        self.grain_sensitive = grain_sensitive
        self.original_part = original_part
        self.placed = False

    def rotated_dimensions(self):
        """Get dimensions when rotated."""
        return self.width, self.length
        
    def __repr__(self):
        return f"Test4Part({self.id}, {self.length}x{self.width})"

class Test4Board:
    """Enhanced board representation for Test 4 algorithm."""
    def __init__(self, id: str, length: float, width: float):
        self.id = id
        self.length = length
        self.width = width
        self.parts = []  # Stores PlacedPart objects
        self.material_id = None

    def utilization(self):
        """Calculate board utilization percentage."""
        used_area = sum(p.part.area for p in self.parts)
        return (used_area / (self.length * self.width)) * 100 if self.length * self.width > 0 else 0

    def get_free_area(self):
        """Get remaining free area on board."""
        used_area = sum(p.part.area for p in self.parts)
        return (self.length * self.width) - used_area

    def __repr__(self):
        return f"Test4Board({self.id}, {self.length}x{self.width}, {len(self.parts)} parts)"

def get_orientations(part: Test4Part):
    """Returns valid orientations considering grain sensitivity."""
    if part.grain_sensitive:
        return [(part.length, part.width, False)]
    return [
        (part.length, part.width, False),
        (part.width, part.length, True)
    ]

class SkylineBottomLeftPacker:
    """Enhanced Skyline Bottom-Left packing algorithm with rotation support."""
    
    def __init__(self, parts: List[Test4Part], board_dim: Tuple[float, float], saw_kerf: float = 4.4):
        self.parts = parts
        self.board_length, self.board_width = board_dim
        self.saw_kerf = saw_kerf

    def optimize(self):
        """Run skyline optimization."""
        boards = []
        sorted_parts = sorted(self.parts, key=lambda p: (-p.width, -p.length))
        unplaced = []
        remaining_parts = sorted_parts
        
        while remaining_parts:
            board = Test4Board(f"Skyline-{len(boards)+1}", self.board_length, self.board_width)
            remaining_parts = self._pack_board(board, remaining_parts)
            boards.append(board)
            if len(board.parts) == 0:
                unplaced = remaining_parts
                break
        return boards, unplaced

    def _pack_board(self, board: Test4Board, parts: List[Test4Part]):
        """Pack parts onto a single board using skyline algorithm."""
        # Initialize skyline with bottom edge
        skyline = [(0, self.board_length, 0)]
        unplaced = []
        sorted_parts = sorted(parts, key=lambda p: (-p.width, -p.length))
        
        for part in sorted_parts:
            orientations = get_orientations(part)
            placed = False
            
            for (plength, pwidth, rotated) in orientations:
                # Add kerf to dimensions
                kerf_length = plength + self.saw_kerf
                kerf_width = pwidth + self.saw_kerf
                
                best_y = float('inf')
                best_x = None
                best_segment_index = None
                
                # Find best position in skyline with kerf-aware collision checking
                for i, seg in enumerate(skyline):
                    seg_x1, seg_x2, seg_y = seg
                    if seg_x2 - seg_x1 < kerf_length:
                        continue
                    if seg_y + kerf_width > board.width:
                        continue
                    
                    # Find maximum height in the span with kerf buffer
                    max_y_in_span = seg_y
                    for seg2 in skyline:
                        s2_x1, s2_x2, s2_y = seg2
                        overlap_start = max(seg_x1, s2_x1)
                        overlap_end = min(seg_x1 + kerf_length, s2_x2)
                        if overlap_start < overlap_end:
                            max_y_in_span = max(max_y_in_span, s2_y)
                    
                    # Additional collision check with existing placed parts
                    collision_found = False
                    for placed_part in board.parts:
                        placed_x, placed_y = placed_part.x, placed_part.y
                        if placed_part.rotated:
                            placed_length, placed_width = placed_part.part.rotated_dimensions()
                        else:
                            placed_length, placed_width = placed_part.part.length, placed_part.part.width
                        
                        # Check collision with kerf spacing
                        if do_rects_overlap(seg_x1, max_y_in_span, plength, pwidth,
                                          placed_x, placed_y, placed_length, placed_width, self.saw_kerf):
                            collision_found = True
                            break
                    
                    if not collision_found and max_y_in_span < best_y:
                        best_y = max_y_in_span
                        best_x = seg_x1
                        best_segment_index = i
                
                if best_x is not None:
                    # Check final boundary constraints with kerf
                    if best_x + kerf_length <= board.length and best_y + kerf_width <= board.width:
                        # Place the part (store actual part position, not kerf-expanded)
                        board.parts.append(PlacedPart(part, best_x, best_y, rotated))
                        part.placed = True
                        placed = True
                        
                        # Update skyline
                        seg_x1, seg_x2, seg_y = skyline[best_segment_index]
                        new_segments = []
                        
                        # Left remainder
                        if seg_x1 < best_x:
                            new_segments.append((seg_x1, best_x, seg_y))
                        
                        # New segment for placed part (include kerf spacing in skyline height)
                        new_segments.append((best_x, best_x + kerf_length, best_y + kerf_width))
                        
                        # Right remainder
                        if best_x + kerf_length < seg_x2:
                            new_segments.append((best_x + kerf_length, seg_x2, seg_y))
                        
                        # Replace old segment with new ones
                        skyline.pop(best_segment_index)
                        skyline.extend(new_segments)
                        skyline.sort(key=lambda s: s[0])
                        
                        # Merge adjacent segments with same height
                        i = 0
                        while i < len(skyline) - 1:
                            seg1 = skyline[i]
                            seg2 = skyline[i+1]
                            if seg1[1] == seg2[0] and seg1[2] == seg2[2]:
                                skyline[i] = (seg1[0], seg2[1], seg1[2])
                                skyline.pop(i+1)
                            else:
                                i += 1
                        break
                    else:
                        # Skip this orientation if it exceeds boundaries
                        continue
            
            if not placed:
                unplaced.append(part)
                
        return unplaced

class DynamicShelfPacker:
    """Enhanced Dynamic Shelf packing algorithm with rotation support."""
    
    def __init__(self, parts: List[Test4Part], board_dim: Tuple[float, float], saw_kerf: float = 4.4):
        self.parts = parts
        self.board_length, self.board_width = board_dim
        self.saw_kerf = saw_kerf

    def optimize(self):
        """Run shelf optimization."""
        boards = []
        sorted_parts = sorted(self.parts, key=lambda p: -p.width)
        unplaced = []
        remaining_parts = sorted_parts
        
        while remaining_parts:
            board = Test4Board(f"Shelf-{len(boards)+1}", self.board_length, self.board_width)
            remaining_parts = self._pack_board(board, remaining_parts)
            boards.append(board)
            if len(board.parts) == 0:
                unplaced = remaining_parts
                break
        return boards, unplaced

    def _pack_board(self, board: Test4Board, parts: List[Test4Part]):
        """Pack parts onto a single board using shelf algorithm with kerf-aware collision detection."""
        sorted_parts = sorted(parts, key=lambda p: -p.width)
        current_y = 0
        current_shelf = []
        current_shelf_height = 0
        current_x = 0
        unplaced = []
        
        for part in sorted_parts:
            orientations = get_orientations(part)
            placed = False
            
            for (plength, pwidth, rotated) in orientations:
                if current_shelf:
                    # Try to fit on current shelf with kerf collision checking
                    if current_x + plength <= board.length:
                        # Check collision with existing parts using kerf-aware detection
                        collision_found = False
                        for placed_part in board.parts:
                            placed_x, placed_y = placed_part.x, placed_part.y
                            if placed_part.rotated:
                                placed_length, placed_width = placed_part.part.rotated_dimensions()
                            else:
                                placed_length, placed_width = placed_part.part.length, placed_part.part.width
                            
                            if do_rects_overlap(current_x, current_y, plength, pwidth,
                                              placed_x, placed_y, placed_length, placed_width, self.saw_kerf):
                                collision_found = True
                                break
                        
                        if not collision_found:
                            board.parts.append(PlacedPart(part, current_x, current_y, rotated))
                            current_shelf.append(part)
                            current_x += plength + self.saw_kerf
                            part.placed = True
                            placed = True
                            break
                    
                    # Try starting new shelf
                    new_y = current_y + current_shelf_height + self.saw_kerf
                    if new_y + pwidth <= board.width:
                        # Check collision for new shelf position
                        collision_found = False
                        for placed_part in board.parts:
                            placed_x, placed_y = placed_part.x, placed_part.y
                            if placed_part.rotated:
                                placed_length, placed_width = placed_part.part.rotated_dimensions()
                            else:
                                placed_length, placed_width = placed_part.part.length, placed_part.part.width
                            
                            if do_rects_overlap(0, new_y, plength, pwidth,
                                              placed_x, placed_y, placed_length, placed_width, self.saw_kerf):
                                collision_found = True
                                break
                        
                        if not collision_found:
                            current_shelf = [part]
                            current_shelf_height = pwidth
                            current_x = plength + self.saw_kerf
                            current_y = new_y
                            board.parts.append(PlacedPart(part, 0, current_y, rotated))
                            part.placed = True
                            placed = True
                            break
                else:
                    # First part on board - check basic constraints
                    if pwidth > board.width or plength > board.length:
                        continue
                    if current_y + pwidth <= board.width:
                        board.parts.append(PlacedPart(part, 0, current_y, rotated))
                        current_shelf = [part]
                        current_shelf_height = pwidth
                        current_x = plength + self.saw_kerf
                        part.placed = True
                        placed = True
                        break
            
            if not placed:
                unplaced.append(part)
                    
        return unplaced

def do_rects_overlap(x1: float, y1: float, w1: float, h1: float, 
                     x2: float, y2: float, w2: float, h2: float, kerf: float) -> bool:
    """Check if two rectangles overlap with kerf spacing buffer."""
    return not (
        x1 + w1 + kerf <= x2 or x1 >= x2 + w2 + kerf or
        y1 + h1 + kerf <= y2 or y1 >= y2 + h2 + kerf
    )

def try_edge_fit(part: Test4Part, boards: List[Test4Board], saw_kerf: float = 4.4):
    """Enhanced tight edge fit with kerf-aware collision detection."""
    orientations = get_orientations(part)
    
    for (plength, pwidth, rotated) in orientations:
        for board in boards:
            # Try edge placement at board boundaries
            x_cursor = 0
            y_cursor = board.width - pwidth
            if y_cursor < 0:
                continue

            while x_cursor + plength <= board.length:
                occupied = False
                
                # Check collision with existing parts using kerf-aware detection
                for placed in board.parts:
                    # Get placed part dimensions
                    if placed.rotated:
                        placed_length, placed_width = placed.part.rotated_dimensions()
                    else:
                        placed_length, placed_width = placed.part.length, placed.part.width
                    
                    # Use kerf-aware collision detection
                    if do_rects_overlap(x_cursor, y_cursor, plength, pwidth,
                                      placed.x, placed.y, placed_length, placed_width, saw_kerf):
                        occupied = True
                        break
                
                if not occupied:
                    board.parts.append(PlacedPart(part, x_cursor, y_cursor, rotated))
                    part.placed = True
                    return True
                    
                x_cursor += 10  # step size
    return False

class AgentBasedConsolidator:
    """Enhanced Agent-Based Consolidation with guillotine constraints."""
    
    def __init__(self, layout: List[Test4Board], board_dim: Tuple[float, float], saw_kerf: float = 4.4):
        self.layout = sorted(layout, key=lambda b: b.utilization())
        self.board_dim = board_dim
        self.saw_kerf = saw_kerf

    def consolidate(self, max_iterations: int = 10):
        """Consolidate boards by moving parts between them."""
        for iteration in range(max_iterations):
            if len(self.layout) <= 1:
                break

            source_board = self.layout[0]
            agent_parts = [placed.part for placed in source_board.parts]
            if not agent_parts:
                self.layout.pop(0)
                continue

            # Try batch repacking: move entire board
            moved_all = False
            for target_board in reversed(self.layout[1:]):
                if self._try_repack(target_board, agent_parts):
                    moved_all = True
                    break

            if moved_all:
                self.layout.pop(0)
            else:
                # Try individual agent movement
                moved_parts = []
                for agent in agent_parts:
                    for target_board in reversed(self.layout[1:]):
                        if self._try_repack(target_board, [agent]):
                            moved_parts.append(agent)
                            break

                # Remove empty boards
                if len(moved_parts) == len(agent_parts):
                    self.layout.pop(0)
                else:
                    break

            # Re-sort by utilization
            self.layout.sort(key=lambda b: b.utilization())
            
        return self.layout

    def _try_repack(self, target_board: Test4Board, agent_parts: List[Test4Part]):
        """Try to repack parts onto target board with kerf-aware collision detection."""
        current_parts = [placed.part for placed in target_board.parts]
        total_agent_area = sum(p.area for p in agent_parts)
        free_area = target_board.get_free_area()
        
        # Quick area check with kerf buffer
        total_kerf_area = sum((p.length + self.saw_kerf) * (p.width + self.saw_kerf) for p in agent_parts)
        if total_kerf_area > free_area:
            return False

        # Try repacking with skyline algorithm using kerf-aware placement
        repacker = SkylineBottomLeftPacker(current_parts + agent_parts, 
                                          (target_board.length, target_board.width), 
                                          self.saw_kerf)
        temp_board = Test4Board("repack_test", target_board.length, target_board.width)
        remaining = repacker._pack_board(temp_board, current_parts + agent_parts)
        
        # Validate no overlaps in final placement using kerf-aware detection
        if len(temp_board.parts) == len(current_parts) + len(agent_parts):
            # Double-check for overlaps with kerf spacing
            parts_list = []
            for placed in temp_board.parts:
                if placed.rotated:
                    length, width = placed.part.rotated_dimensions()
                else:
                    length, width = placed.part.length, placed.part.width
                parts_list.append((placed.x, placed.y, length, width))
            
            # Check all pairs for overlaps
            for i, (x1, y1, w1, h1) in enumerate(parts_list):
                for j, (x2, y2, w2, h2) in enumerate(parts_list[i+1:], i+1):
                    if do_rects_overlap(x1, y1, w1, h1, x2, y2, w2, h2, self.saw_kerf):
                        return False  # Overlap detected
            
            target_board.parts = temp_board.parts
            return True
        return False

def calculate_lower_bound(parts: List[Test4Part], board_dim: Tuple[float, float]):
    """Calculate theoretical lower bound for number of boards needed."""
    total_area = sum(p.area for p in parts)
    board_area = board_dim[0] * board_dim[1]
    return ceil(total_area / board_area)

def compute_waste(boards: List[Test4Board]):
    """Compute waste percentage across all boards."""
    if not boards:
        return 0.0
    
    total_area = sum(b.length * b.width for b in boards)
    used_area = sum(sum(p.part.area for p in b.parts) for b in boards)
    return ((total_area - used_area) / total_area) * 100 if total_area > 0 else 0.0

class MasterOptimizer:
    """Enhanced Master Optimizer with tie-breaking and consolidation."""
    
    def __init__(self, parts: List[Test4Part], board_dim: Tuple[float, float], saw_kerf: float = 4.4):
        self.parts = parts
        self.board_dim = board_dim
        self.saw_kerf = saw_kerf
        self.lower_bound = calculate_lower_bound(parts, board_dim)

    def run(self):
        """Run the complete Test 4 optimization process."""
        logger.info("--- PHASE 1: Initial Layout Competition ---")
        
        # Skyline packing
        skyline_packer = SkylineBottomLeftPacker(deepcopy(self.parts), self.board_dim, self.saw_kerf)
        skyline_layout, skyline_unplaced = skyline_packer.optimize()
        skyline_waste = compute_waste(skyline_layout)
        logger.info(f"Skyline: {len(skyline_layout)} boards, {len(skyline_unplaced)} unplaced, Waste: {skyline_waste:.2f}%")

        # Shelf packing
        shelf_packer = DynamicShelfPacker(deepcopy(self.parts), self.board_dim, self.saw_kerf)
        shelf_layout, shelf_unplaced = shelf_packer.optimize()
        shelf_waste = compute_waste(shelf_layout)
        logger.info(f"Shelf: {len(shelf_layout)} boards, {len(shelf_unplaced)} unplaced, Waste: {shelf_waste:.2f}%")

        # Tie-breaking logic
        if len(skyline_layout) < len(shelf_layout):
            winner = skyline_layout
            winner_name = "Skyline"
            tight_parts = skyline_unplaced
        elif len(skyline_layout) > len(shelf_layout):
            winner = shelf_layout
            winner_name = "Shelf"
            tight_parts = shelf_unplaced
        else:
            # Equal board count - choose by waste
            if skyline_waste <= shelf_waste:
                winner = skyline_layout
                winner_name = "Skyline"
                tight_parts = skyline_unplaced
            else:
                winner = shelf_layout
                winner_name = "Shelf"
                tight_parts = shelf_unplaced

        logger.info(f"Winner: {winner_name} with {len(winner)} boards")

        # Phase 2: Tight Edge Fit for unplaced parts
        logger.info("--- PHASE 2: Tight Edge Fit ---")
        edge_placed = 0
        for part in tight_parts:
            if try_edge_fit(part, winner, self.saw_kerf):
                edge_placed += 1
        
        logger.info(f"Edge fit placed {edge_placed} additional parts")

        # Phase 3: Agent-Based Consolidation
        logger.info("--- PHASE 3: Agent-Based Consolidation ---")
        consolidator = AgentBasedConsolidator(winner, self.board_dim, self.saw_kerf)
        final_layout = consolidator.consolidate()
        
        final_waste = compute_waste(final_layout)
        logger.info(f"Final: {len(final_layout)} boards, Waste: {final_waste:.2f}%")
        
        return final_layout

def run_test4_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict, float, float]:
    """
    Run TEST 4 optimization algorithm adapted for OptiWise.
    No material upgrades - maintains original materials.
    """
    logger.info(f"Starting TEST 4 Master Optimizer with {len(parts_list)} parts")
    
    # Group parts by material (no upgrades in Test 4)
    material_groups = {}
    for part in parts_list:
        # Use the string representation of material_details as the key
        material_key = str(part.material_details)
        if material_key not in material_groups:
            material_groups[material_key] = []
        material_groups[material_key].append(part)
    
    optimized_boards = []
    all_unplaced = []
    upgrade_summary = {}  # Empty for Test 4
    
    # Process each material group
    for material_name, parts_group in material_groups.items():
        logger.info(f"Processing {len(parts_group)} parts of material: {material_name}")
        
        # Get board dimensions for this material
        core_material = None
        for core_name, core_data in core_db.items():
            if core_name in material_name:
                core_material = core_data
                break
        
        if not core_material:
            logger.warning(f"No core material found for {material_name}, using default dimensions")
            board_length, board_width = 2440, 1220
        else:
            board_length = core_material.get('Standard Length (mm)', 2440)
            board_width = core_material.get('Standard Width (mm)', 1220)
        
        # Convert to Test4Part objects
        test4_parts = []
        for part in parts_group:
            grain_sensitive = part.grains == 1  # 1 = grain sensitive, 0 = can rotate
            test4_part = Test4Part(
                part_id=part.id,
                length=part.requested_length,
                width=part.requested_width,
                grain_sensitive=grain_sensitive,
                original_part=part
            )
            test4_parts.append(test4_part)
        
        # Run Master Optimizer
        optimizer = MasterOptimizer(test4_parts, (board_length, board_width), kerf)
        optimized_test4_boards = optimizer.run()
        
        # Convert back to OptiWise Board objects
        for test4_board in optimized_test4_boards:
            if not test4_board.parts:
                continue
                
            # Create OptiWise board
            board_id = f"{material_name}_Test4_Board_{len(optimized_boards) + 1}"
            optiwise_board = Board(
                board_id=board_id,
                material_details=parts_group[0].material_details,
                total_length=board_length,
                total_width=board_width,
                kerf=kerf
            )
            
            # Add parts to board
            for placed_part in test4_board.parts:
                original_part = placed_part.part.original_part
                
                # Set position and rotation (set both attributes for compatibility)
                original_part.x_pos = placed_part.x
                original_part.y_pos = placed_part.y
                original_part.is_rotated = placed_part.rotated
                original_part.rotated = placed_part.rotated  # Also set the standard attribute
                
                # Set actual dimensions (store part dimensions without kerf)
                if placed_part.rotated:
                    original_part.actual_length = original_part.requested_width
                    original_part.actual_width = original_part.requested_length
                else:
                    original_part.actual_length = original_part.requested_length
                    original_part.actual_width = original_part.requested_width
                
                optiwise_board.parts_on_board.append(original_part)
            
            optimized_boards.append(optiwise_board)
        
        # Check for unplaced parts
        placed_part_ids = set()
        for board in optimized_test4_boards:
            for placed_part in board.parts:
                placed_part_ids.add(placed_part.part.id)
        
        for part in parts_group:
            if part.id not in placed_part_ids:
                all_unplaced.append(part)
    
    # Calculate costs (no upgrades, so initial = final)
    initial_cost = sum(len(material_groups[mat]) for mat in material_groups)
    final_cost = initial_cost
    
    logger.info(f"TEST 4 completed: {len(optimized_boards)} boards, {len(all_unplaced)} unplaced parts")
    
    return optimized_boards, all_unplaced, upgrade_summary, initial_cost, final_cost