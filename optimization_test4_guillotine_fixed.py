import sys
from copy import deepcopy
from math import ceil
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import random
import math

class Part:
    """Represents a single part to be cut."""
    def __init__(self, id, length, width, grain_sensitive=True):
        self.id = id
        self.length = length
        self.width = width
        self.area = length * width
        self.grain_sensitive = grain_sensitive
    def __repr__(self):
        return f"Part({self.id}, {self.length}x{self.width})"

class PlacedPart:
    """Represents a part that has been placed on a board."""
    def __init__(self, part, x, y, rotated=False):
        self.part = part
        self.x = x
        self.y = y
        self.rotated = rotated
        self.length = part.width if rotated else part.length
        self.width = part.length if rotated else part.width
    def __repr__(self):
        return f"PlacedPart({self.part.id} at ({self.x},{self.y}), L={self.length}, W={self.width})"

class GuillotineRectangle:
    """Represents a free rectangle in guillotine cutting."""
    def __init__(self, x, y, width, height):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.area = width * height
    
    def can_fit(self, part_width, part_height, kerf):
        """Check if part can fit with exact kerf spacing."""
        return (part_width + kerf <= self.width and 
                part_height + kerf <= self.height)
    
    def __repr__(self):
        return f"Rect({self.x},{self.y},{self.width}x{self.height})"

class GuillotineBoard:
    """Board with strict guillotine cutting constraints."""
    def __init__(self, id, length, width, kerf):
        self.id = id
        self.length = length
        self.width = width
        self.kerf = kerf
        self.placed_parts = []
        # Start with one large rectangle covering the entire board
        self.free_rectangles = [GuillotineRectangle(0, 0, length, width)]
    
    def place_part_guillotine(self, part, allow_rotation=True):
        """Place part using strict guillotine constraints with exact kerf spacing."""
        best_rect = None
        best_fit = None
        
        # Get part dimensions - handle both data_models.Part and simplified Part objects
        part_length = getattr(part, 'requested_length', getattr(part, 'length', 0))
        part_width = getattr(part, 'requested_width', getattr(part, 'width', 0))
        part_area = part_length * part_width
        is_grain_sensitive = getattr(part, 'grain_sensitive', True)
        
        for rect in self.free_rectangles:
            # Try normal orientation
            if rect.can_fit(part_length, part_width, self.kerf):
                waste_area = rect.area - part_area
                if best_rect is None or waste_area < best_fit:
                    best_rect = rect
                    best_fit = waste_area
                    best_rotation = False
            
            # Try rotated orientation (if allowed and part is not grain sensitive)
            if (allow_rotation and not is_grain_sensitive and 
                rect.can_fit(part_width, part_length, self.kerf)):
                waste_area = rect.area - part_area
                if best_rect is None or waste_area < best_fit:
                    best_rect = rect
                    best_fit = waste_area
                    best_rotation = True
        
        if best_rect is None:
            return False
        
        # Place the part
        placed_part = PlacedPart(part, best_rect.x, best_rect.y, best_rotation)
        self.placed_parts.append(placed_part)
        
        # Split the rectangle using guillotine cuts
        self._split_rectangle(best_rect, placed_part, part_length, part_width)
        
        return True
    
    def _split_rectangle(self, rect, placed_part, part_length, part_width):
        """Split rectangle using guillotine cuts with exact kerf spacing."""
        self.free_rectangles.remove(rect)
        
        # Use actual part dimensions for splitting (based on rotation)
        if placed_part.rotated:
            actual_length = part_width
            actual_width = part_length
        else:
            actual_length = part_length
            actual_width = part_width
        
        # Calculate dimensions including kerf
        part_width_with_kerf = actual_length + self.kerf
        part_height_with_kerf = actual_width + self.kerf
        
        # Create right rectangle (if there's space)
        if rect.x + part_width_with_kerf < rect.x + rect.width:
            right_rect = GuillotineRectangle(
                rect.x + part_width_with_kerf,
                rect.y,
                rect.width - part_width_with_kerf,
                rect.height
            )
            if right_rect.width > 0 and right_rect.height > 0:
                self.free_rectangles.append(right_rect)
        
        # Create bottom rectangle (if there's space)
        if rect.y + part_height_with_kerf < rect.y + rect.height:
            bottom_rect = GuillotineRectangle(
                rect.x,
                rect.y + part_height_with_kerf,
                part_width_with_kerf,
                rect.height - part_height_with_kerf
            )
            if bottom_rect.width > 0 and bottom_rect.height > 0:
                self.free_rectangles.append(bottom_rect)
    
    def get_utilization_percentage(self):
        """Calculate board utilization."""
        used_area = 0
        for p in self.placed_parts:
            # Handle both data_models.Part and simplified Part objects
            part_length = getattr(p.part, 'requested_length', getattr(p.part, 'length', 0))
            part_width = getattr(p.part, 'requested_width', getattr(p.part, 'width', 0))
            used_area += part_length * part_width
        
        total_area = self.length * self.width
        return (used_area / total_area) * 100 if total_area > 0 else 0
    
    def validate_no_overlaps(self):
        """Validate that no parts overlap with exact kerf spacing."""
        for i, part1 in enumerate(self.placed_parts):
            for j, part2 in enumerate(self.placed_parts[i+1:], i+1):
                # Check if parts maintain minimum kerf spacing
                if not (part1.x + part1.length + self.kerf <= part2.x or
                        part2.x + part2.length + self.kerf <= part1.x or
                        part1.y + part1.width + self.kerf <= part2.y or
                        part2.y + part2.width + self.kerf <= part1.y):
                    return False, f"Parts {part1.part.id} and {part2.part.id} overlap or violate kerf spacing"
        return True, "No overlaps detected"

class GuillotineOptimizer:
    """Optimizer using strict guillotine cutting with material segregation."""
    
    def __init__(self, parts, board_dim, kerf, material_groups):
        self.parts = parts
        self.board_dim = board_dim
        self.kerf = kerf
        self.material_groups = material_groups
        
    def optimize(self):
        """Run optimization with guillotine constraints and material segregation."""
        boards = []
        unplaced_parts = []
        
        # Process each material group separately
        for material_type, material_parts in self.material_groups.items():
            print(f"Processing material: {material_type}")
            
            # Sort parts by area (largest first) for better packing
            sorted_parts = sorted(material_parts, key=lambda p: p.requested_length * p.requested_width, reverse=True)
            
            # Try to place all parts of this material
            remaining_parts = sorted_parts[:]
            
            while remaining_parts:
                # Create new board for this material
                board = GuillotineBoard(
                    f"Board_{len(boards)+1}_{material_type}", 
                    self.board_dim[0], 
                    self.board_dim[1], 
                    self.kerf
                )
                
                # Try to place as many parts as possible on this board
                placed_any = True
                while placed_any and remaining_parts:
                    placed_any = False
                    
                    # Try each remaining part
                    for part in remaining_parts[:]:
                        if board.place_part_guillotine(part, allow_rotation=True):
                            remaining_parts.remove(part)
                            placed_any = True
                            break
                
                # Add board if any parts were placed
                if board.placed_parts:
                    # Validate board before adding
                    is_valid, message = board.validate_no_overlaps()
                    if is_valid:
                        boards.append(board)
                        print(f"  Board {board.id}: {len(board.placed_parts)} parts, {board.get_utilization_percentage():.1f}% util")
                    else:
                        print(f"  Board {board.id} INVALID: {message}")
                        # Add parts back to unplaced if board is invalid
                        unplaced_parts.extend([pp.part for pp in board.placed_parts])
                else:
                    # No parts could be placed, add remaining to unplaced
                    unplaced_parts.extend(remaining_parts)
                    break
        
        return boards, unplaced_parts

def run_test4_optimization_guillotine(parts, core_db, laminate_db, kerf):
    """Run TEST 4 optimization with strict guillotine constraints."""
    
    print(f"\n=== OptiWise Guillotine Optimizer ===")
    print(f"Parts: {len(parts)}, Kerf: {kerf}mm")
    
    # Group parts by material (prevent mixing materials on boards)
    material_groups = {}
    for part in parts:
        # Extract material from part (simplified for this test)
        material_key = getattr(part, 'material_details', 'DEFAULT')
        if hasattr(material_key, 'full_material_string'):
            material_key = material_key.full_material_string
        else:
            material_key = str(material_key)
        
        if material_key not in material_groups:
            material_groups[material_key] = []
        material_groups[material_key].append(part)
    
    print(f"Material groups: {list(material_groups.keys())}")
    
    # Get board dimensions from core_db
    board_length = 2440  # Default
    board_width = 1220   # Default
    
    if core_db:
        # Try to extract board dimensions from core database
        for core_name, core_data in core_db.items():
            if 'Standard Length (mm)' in core_data:
                board_length = core_data['Standard Length (mm)']
            if 'Standard Width (mm)' in core_data:
                board_width = core_data['Standard Width (mm)']
            break  # Use first available dimensions
    
    board_dim = (board_length, board_width)
    print(f"Board dimensions: {board_dim}")
    
    # Run optimization
    optimizer = GuillotineOptimizer(parts, board_dim, kerf, material_groups)
    boards, unplaced_parts = optimizer.optimize()
    
    print(f"\nOptimization Results:")
    print(f"  Total boards: {len(boards)}")
    print(f"  Unplaced parts: {len(unplaced_parts)}")
    
    if boards:
        avg_util = sum(b.get_utilization_percentage() for b in boards) / len(boards)
        print(f"  Average utilization: {avg_util:.1f}%")
    
    return boards, unplaced_parts, [], 0, 0

if __name__ == "__main__":
    # Test the guillotine optimizer
    from data_models import Part, MaterialDetails
    
    material = MaterialDetails('TEST_18HDHMR_TEST')
    test_parts = [
        Part('G1', 800, 600, 1, material, 1, 0),
        Part('G2', 600, 400, 1, material, 1, 1),
        Part('G3', 400, 300, 1, material, 1, 2),
    ]
    
    core_db = {'18HDHMR': {'Standard Length (mm)': 2440, 'Standard Width (mm)': 1220}}
    laminate_db = {'TEST': {'Category': 'Standard'}}
    
    boards, unplaced, _, _, _ = run_test4_optimization_guillotine(test_parts, core_db, laminate_db, 4.4)
    
    print(f"\nTest completed: {len(boards)} boards, {len(unplaced)} unplaced")