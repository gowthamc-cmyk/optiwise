"""
Guillotine Cutting Optimization for Beam Saw
Implements proper guillotine cutting constraints with efficient multi-part layouts.
"""

import logging
from typing import List, Dict, Tuple, Optional
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)


class GuillotineRect:
    """Represents a free rectangle in guillotine cutting."""
    
    def __init__(self, x: float, y: float, width: float, height: float):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
    
    def area(self) -> float:
        return self.width * self.height
    
    def can_fit(self, width: float, height: float) -> bool:
        return self.width >= width and self.height >= height


class GuillotinePacker:
    """Guillotine cutting algorithm for 2D bin packing."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
        self.free_rectangles: List[GuillotineRect] = []
        self.used_rectangles: List[Tuple[float, float, float, float, str]] = []
        self.reset()
    
    def reset(self):
        """Reset the packer for a new bin."""
        self.free_rectangles = [GuillotineRect(0, 0, self.bin_width, self.bin_height)]
        self.used_rectangles = []
    
    def insert(self, width: float, height: float, part_id: str) -> Optional[Tuple[float, float, bool]]:
        """
        Insert a rectangle using guillotine cutting.
        Returns (x, y, rotated) if successful, None if failed.
        """
        # Add kerf to dimensions
        width_with_kerf = width + self.kerf
        height_with_kerf = height + self.kerf
        
        # Try both orientations
        orientations = [(width_with_kerf, height_with_kerf, False), (height_with_kerf, width_with_kerf, True)]
        
        for w, h, rotated in orientations:
            best_rect_idx = self._find_best_rect(w, h)
            
            if best_rect_idx is not None:
                rect = self.free_rectangles[best_rect_idx]
                
                # Place the rectangle
                self.used_rectangles.append((rect.x, rect.y, w, h, part_id))
                
                # Split the rectangle using guillotine cuts
                self._split_free_rect_by_heuristic(best_rect_idx, w, h)
                
                return rect.x, rect.y, rotated
        
        return None
    
    def _find_best_rect(self, width: float, height: float) -> Optional[int]:
        """Find the best rectangle using Best Short Side Fit heuristic."""
        best_idx = None
        best_short_side = float('inf')
        best_area_fit = float('inf')
        
        for i, rect in enumerate(self.free_rectangles):
            if rect.can_fit(width, height):
                leftover_horiz = rect.width - width
                leftover_vert = rect.height - height
                short_side = min(leftover_horiz, leftover_vert)
                area_fit = rect.area() - (width * height)
                
                if (short_side < best_short_side or 
                    (short_side == best_short_side and area_fit < best_area_fit)):
                    best_idx = i
                    best_short_side = short_side
                    best_area_fit = area_fit
        
        return best_idx
    
    def _split_free_rect_by_heuristic(self, free_rect_idx: int, width: float, height: float):
        """Split free rectangle using Shorter Leftover Horizontal Split heuristic."""
        rect = self.free_rectangles[free_rect_idx]
        
        # Remove the original rectangle
        del self.free_rectangles[free_rect_idx]
        
        # Calculate remaining space
        width_remaining = rect.width - width
        height_remaining = rect.height - height
        
        if width_remaining > 0 and height_remaining > 0:
            # Both horizontal and vertical splits possible
            # Use "Shorter Leftover Horizontal Split" heuristic
            if width_remaining <= height_remaining:
                # Horizontal split
                self.free_rectangles.append(GuillotineRect(rect.x + width, rect.y, width_remaining, rect.height))
                self.free_rectangles.append(GuillotineRect(rect.x, rect.y + height, width, height_remaining))
            else:
                # Vertical split
                self.free_rectangles.append(GuillotineRect(rect.x, rect.y + height, rect.width, height_remaining))
                self.free_rectangles.append(GuillotineRect(rect.x + width, rect.y, width_remaining, height))
        elif width_remaining > 0:
            # Only horizontal remainder
            self.free_rectangles.append(GuillotineRect(rect.x + width, rect.y, width_remaining, rect.height))
        elif height_remaining > 0:
            # Only vertical remainder
            self.free_rectangles.append(GuillotineRect(rect.x, rect.y + height, rect.width, height_remaining))
        
        # Merge touching rectangles to create larger free spaces
        self._merge_free_rectangles()
    
    def _merge_free_rectangles(self):
        """Merge adjacent free rectangles to maximize available space."""
        merged = True
        while merged:
            merged = False
            
            for i in range(len(self.free_rectangles)):
                for j in range(i + 1, len(self.free_rectangles)):
                    if i >= len(self.free_rectangles) or j >= len(self.free_rectangles):
                        continue
                    
                    rect1 = self.free_rectangles[i]
                    rect2 = self.free_rectangles[j]
                    
                    # Check for horizontal merge
                    if (rect1.y == rect2.y and rect1.height == rect2.height):
                        if rect1.x + rect1.width == rect2.x:
                            # rect1 is to the left of rect2
                            new_rect = GuillotineRect(rect1.x, rect1.y, 
                                                    rect1.width + rect2.width, rect1.height)
                            self.free_rectangles[i] = new_rect
                            del self.free_rectangles[j]
                            merged = True
                            break
                        elif rect2.x + rect2.width == rect1.x:
                            # rect2 is to the left of rect1
                            new_rect = GuillotineRect(rect2.x, rect1.y, 
                                                    rect1.width + rect2.width, rect1.height)
                            self.free_rectangles[i] = new_rect
                            del self.free_rectangles[j]
                            merged = True
                            break
                    
                    # Check for vertical merge
                    elif (rect1.x == rect2.x and rect1.width == rect2.width):
                        if rect1.y + rect1.height == rect2.y:
                            # rect1 is below rect2
                            new_rect = GuillotineRect(rect1.x, rect1.y, 
                                                    rect1.width, rect1.height + rect2.height)
                            self.free_rectangles[i] = new_rect
                            del self.free_rectangles[j]
                            merged = True
                            break
                        elif rect2.y + rect2.height == rect1.y:
                            # rect2 is below rect1
                            new_rect = GuillotineRect(rect1.x, rect2.y, 
                                                    rect1.width, rect1.height + rect2.height)
                            self.free_rectangles[i] = new_rect
                            del self.free_rectangles[j]
                            merged = True
                            break
                
                if merged:
                    break
    
    def get_occupancy(self) -> float:
        """Calculate the occupancy ratio (0-1)."""
        used_area = sum(w * h for _, _, w, h, _ in self.used_rectangles)
        total_area = self.bin_width * self.bin_height
        return used_area / total_area if total_area > 0 else 0


class GuillotineOptimizer:
    """Main optimizer using guillotine cutting for beam saw optimization."""
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
    
    def optimize_cutting_layout(self, parts_list: List[Part], core_db: Dict, 
                               laminate_db: Dict, upgrade_sequence: List[str]) -> Tuple[List[Board], List[Part], Dict]:
        """
        Optimize cutting layout using guillotine cutting constraints.
        """
        logger.info(f"Starting guillotine optimization for {len(parts_list)} parts")
        
        # Group parts by material
        material_groups = self._group_parts_by_material(parts_list)
        
        all_boards = []
        unplaced_parts = []
        
        for material_str, parts_group in material_groups.items():
            # Get board dimensions
            first_part = parts_group[0]
            core_name = first_part.material_details.core_name
            core_info = core_db.get(core_name, {})
            
            board_length = core_info.get('standard_length', 2440)
            board_width = core_info.get('standard_width', 1220)
            
            # Pack parts for this material
            boards, unplaced = self._pack_parts_guillotine(
                parts_group, first_part.material_details, board_length, board_width
            )
            
            all_boards.extend(boards)
            unplaced_parts.extend(unplaced)
        
        # Generate summary
        summary = {
            'total_parts': len(parts_list),
            'total_boards': len(all_boards),
            'optimization_method': 'Guillotine Cutting',
            'material_upgrades': 0,
            'total_utilization': sum(board.get_utilization_percentage() for board in all_boards) / len(all_boards) if all_boards else 0
        }
        
        logger.info(f"Guillotine optimization complete: {len(all_boards)} boards, {len(unplaced_parts)} unplaced parts")
        return all_boards, unplaced_parts, summary
    
    def _pack_parts_guillotine(self, parts: List[Part], material_details: MaterialDetails,
                              board_length: float, board_width: float) -> Tuple[List[Board], List[Part]]:
        """Pack parts using guillotine cutting algorithm."""
        boards = []
        unplaced_parts = []
        
        # Sort parts by area (largest first) for better packing
        sorted_parts = sorted(parts, key=lambda p: p.get_area_with_kerf(self.kerf), reverse=True)
        
        # Try to pack parts into boards
        remaining_parts = sorted_parts.copy()
        
        while remaining_parts:
            packer = GuillotinePacker(board_length, board_width, self.kerf)
            board_parts = []
            
            # Try to pack as many parts as possible into current board
            parts_to_remove = []
            
            for part in remaining_parts:
                # Try both orientations
                orientations = [part.get_dimensions_for_placement()]
                if part.can_rotate():
                    orientations.append(part.get_dimensions_for_placement(rotated=True))
                
                placed = False
                for length, width in orientations:
                    result = packer.insert(length, width, part.id)
                    
                    if result:
                        x, y, rotated = result
                        
                        # Create board part with placement info
                        board_part = Part(
                            part_id=part.id,
                            requested_length=part.requested_length,
                            requested_width=part.requested_width,
                            quantity=part.quantity,
                            material_details=part.material_details,
                            grains=part.grains,
                            original_part_index=part.original_part_index
                        )
                        
                        # Set placement information
                        board_part.x_pos = x
                        board_part.y_pos = y
                        board_part.actual_length = length if not rotated else width
                        board_part.actual_width = width if not rotated else length
                        board_part.rotated = rotated
                        
                        board_parts.append(board_part)
                        parts_to_remove.append(part)
                        placed = True
                        break
                
                if not placed:
                    continue
            
            # Remove placed parts from remaining
            for part in parts_to_remove:
                remaining_parts.remove(part)
            
            if board_parts:
                # Create board
                board = Board(
                    board_id=f"GUILLOTINE_BOARD_{len(boards) + 1}",
                    material_details=material_details,
                    total_length=board_length,
                    total_width=board_width,
                    kerf=self.kerf
                )
                
                # Add parts to board
                for part in board_parts:
                    board.parts_on_board.append(part)
                
                boards.append(board)
                
                # Calculate utilization for logging
                total_part_area = sum(p.actual_length * p.actual_width for p in board_parts)
                board_area = board_length * board_width
                utilization = (total_part_area / board_area * 100) if board_area > 0 else 0
                
                logger.info(f"Created board {len(boards)} with {len(board_parts)} parts, {utilization:.1f}% utilization")
            else:
                # No parts could be placed, add remaining to unplaced
                unplaced_parts.extend(remaining_parts)
                break
        
        return boards, unplaced_parts
    
    def _group_parts_by_material(self, parts_list: List[Part]) -> Dict[str, List[Part]]:
        """Group parts by their material specification."""
        groups = {}
        
        for part in parts_list:
            material_key = str(part.material_details)
            if material_key not in groups:
                groups[material_key] = []
            groups[material_key].append(part)
        
        return groups


def run_guillotine_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                               upgrade_sequence: List[str], kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Main entry point for guillotine cutting optimization.
    """
    optimizer = GuillotineOptimizer(kerf=kerf)
    return optimizer.optimize_cutting_layout(parts_list, core_db, laminate_db, upgrade_sequence)