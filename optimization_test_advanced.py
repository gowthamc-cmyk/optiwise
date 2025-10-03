"""
OptiWise TEST Algorithm - Advanced Shelf Packing with Lookahead
Enhanced optimization with staged shelf packing, lookahead placement, and part rotation.
No material upgrade functionality - pure cutting optimization.
"""

import logging
from copy import deepcopy
from typing import List, Dict, Tuple, Optional
from data_models import Part, Board, MaterialDetails

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AdvancedOffcut:
    """Enhanced offcut representation for the TEST algorithm."""
    
    def __init__(self, length: float, width: float, x: float = 0, y: float = 0):
        self.length = length
        self.width = width
        self.area = length * width
        self.x = x
        self.y = y
    
    def __repr__(self):
        return f"AdvancedOffcut({self.length}x{self.width}, area={self.area:.1f})"

class AdvancedWastageMinimizer:
    """
    TEST Algorithm: Advanced optimization incorporating:
    1. Staged "Shelf" Packing Heuristic
    2. Lookahead Placement to evaluate offcut quality
    3. Part Rotation for non-grain-sensitive parts
    4. Integration with OptiWise data structures
    """
    
    def __init__(self, parts_list: List[Part], core_db: Dict, laminate_db: Dict, kerf: float = 4.4):
        self.original_parts = parts_list
        self.core_db = core_db
        self.laminate_db = laminate_db
        self.kerf = kerf
        self.used_boards = []
        self.unplaced_parts = []
        
        # Convert OptiWise parts to TEST algorithm format
        self.parts_to_cut = self._convert_parts_to_test_format(parts_list)
        
        # Group parts by material for board creation
        self.material_groups = self._group_parts_by_material()
        
        logger.info(f"TEST Algorithm initialized with {len(self.parts_to_cut)} parts")
    
    def _convert_parts_to_test_format(self, parts_list: List[Part]) -> List[Dict]:
        """Convert OptiWise Part objects to TEST algorithm format."""
        test_parts = []
        
        for part in parts_list:
            # Use part.grains to determine if grain sensitive (0 = can rotate, 1 = grain sensitive)
            grain_sensitive = part.grains == 1
            
            test_part = {
                'id': part.id,
                'length': part.requested_length,
                'width': part.requested_width,
                'area': part.requested_length * part.requested_width,
                'grain_sensitive': grain_sensitive,
                'original_part': part  # Keep reference to original part
            }
            test_parts.append(test_part)
        
        # Sort by area (largest first) for better packing
        return sorted(test_parts, key=lambda p: p['area'], reverse=True)
    
    def _group_parts_by_material(self) -> Dict[str, List[Dict]]:
        """Group parts by material type for board selection."""
        groups = {}
        
        for part in self.parts_to_cut:
            original_part = part['original_part']
            
            # Get material key from material_details
            if hasattr(original_part, 'material_details') and original_part.material_details:
                material_key = str(original_part.material_details)
            else:
                # Fallback to a default material type
                material_key = "Default_18HDHMR_Default"
            
            if material_key not in groups:
                groups[material_key] = []
            groups[material_key].append(part)
        
        return groups
    
    def _get_board_dimensions(self, material_type: str) -> Tuple[float, float]:
        """Get standard board dimensions for a material type."""
        try:
            # Extract core material info from material_type
            parts = material_type.split('_')
            if len(parts) >= 2:
                core_name = parts[1]  # e.g., "18HDHMR" from "Oak_18HDHMR_Oak"
                
                if core_name in self.core_db:
                    core_info = self.core_db[core_name]
                    length = float(core_info.get('Standard Length (mm)', 2750))
                    width = float(core_info.get('Standard Width (mm)', 1830))
                    return length, width
        except Exception as e:
            logger.warning(f"Could not determine board size for {material_type}: {e}")
        
        # Default board size
        return 2750.0, 1830.0
    
    def _perform_guillotine_cut(self, part: Dict, parent_offcut: AdvancedOffcut) -> List[AdvancedOffcut]:
        """Perform guillotine cuts and return new offcuts."""
        new_offcuts = []
        
        part_length = part['length']
        part_width = part['width']
        
        # Right offcut (if any)
        if parent_offcut.length > part_length + self.kerf:
            right_offcut = AdvancedOffcut(
                length=parent_offcut.length - part_length - self.kerf,
                width=part_width,
                x=parent_offcut.x + part_length + self.kerf,
                y=parent_offcut.y
            )
            new_offcuts.append(right_offcut)
        
        # Top offcut (if any)
        if parent_offcut.width > part_width + self.kerf:
            top_offcut = AdvancedOffcut(
                length=parent_offcut.length,
                width=parent_offcut.width - part_width - self.kerf,
                x=parent_offcut.x,
                y=parent_offcut.y + part_width + self.kerf
            )
            new_offcuts.append(top_offcut)
        
        return new_offcuts
    
    def _offcut_fitness_score(self, offcuts: List[AdvancedOffcut]) -> float:
        """Lookahead heuristic - scores the quality of potential offcuts."""
        if not offcuts:
            return 0
        
        # Prioritize largest remaining offcut area with bonus for squareness
        max_area = 0
        best_score = 0
        
        for offcut in offcuts:
            area_score = offcut.area
            # Squareness bonus (closer to square is better)
            aspect_ratio = max(offcut.length, offcut.width) / min(offcut.length, offcut.width)
            squareness_bonus = 1.0 / aspect_ratio if aspect_ratio > 0 else 0
            
            total_score = area_score * (1 + squareness_bonus * 0.1)
            if total_score > best_score:
                best_score = total_score
                max_area = offcut.area
        
        return best_score
    
    def _find_best_placement_lookahead(self, part: Dict, offcut_list: List[AdvancedOffcut]) -> Optional[Dict]:
        """Enhanced placement finder with lookahead and rotation support."""
        best_fit = {'score': -1, 'offcut_idx': -1, 'offcut': None, 'rotated': False}
        
        # Consider both orientations for non-grain-sensitive parts
        orientations = [(part['length'], part['width'], False)]
        if not part['grain_sensitive'] and part['length'] != part['width']:
            orientations.append((part['width'], part['length'], True))
        
        for length, width, rotated in orientations:
            for i, offcut in enumerate(offcut_list):
                # Check if part fits with kerf allowance
                if length + self.kerf <= offcut.length and width + self.kerf <= offcut.width:
                    # Perform trial cut for lookahead
                    temp_part = {'length': length, 'width': width}
                    potential_new_offcuts = self._perform_guillotine_cut(temp_part, offcut)
                    score = self._offcut_fitness_score(potential_new_offcuts)
                    
                    if score > best_fit['score']:
                        best_fit.update({
                            'score': score,
                            'offcut_idx': i,
                            'offcut': offcut,
                            'rotated': rotated
                        })
        
        return best_fit if best_fit['offcut'] else None
    
    def _pack_shelf(self, shelf_offcut: AdvancedOffcut, parts_for_shelf: List[Dict]) -> Tuple[List[Tuple], List[Dict]]:
        """Pack parts into a single horizontal shelf."""
        placed_on_shelf = []
        placed_parts_list = []
        temp_offcuts = [deepcopy(shelf_offcut)]
        
        # Limit the number of parts to try for performance
        parts_to_try = parts_for_shelf[:20]  # Limit to prevent excessive computation
        
        for part in parts_to_try:
            placement_info = self._find_best_placement_lookahead(part, temp_offcuts)
            if placement_info:
                offcut_idx = placement_info['offcut_idx']
                parent_offcut = placement_info['offcut']
                rotated = placement_info['rotated']
                
                # Apply rotation if needed
                if rotated:
                    part_length, part_width = part['width'], part['length']
                else:
                    part_length, part_width = part['length'], part['width']
                
                # Verify placement is within board bounds
                if (parent_offcut.x + part_length + self.kerf <= parent_offcut.x + parent_offcut.length and
                    parent_offcut.y + part_width + self.kerf <= parent_offcut.y + parent_offcut.width):
                    
                    # Create placed part info
                    placed_part_info = {
                        'part': part,
                        'x': parent_offcut.x,
                        'y': parent_offcut.y,
                        'length': part_length,
                        'width': part_width,
                        'rotated': rotated
                    }
                    
                    placed_on_shelf.append((part, f"shelf at ({parent_offcut.x:.1f}, {parent_offcut.y:.1f})"))
                    placed_parts_list.append(placed_part_info)
                    
                    # Remove used offcut and add new ones
                    temp_offcuts.pop(offcut_idx)
                    temp_part = {'length': part_length, 'width': part_width}
                    new_offcuts = self._perform_guillotine_cut(temp_part, parent_offcut)
                    temp_offcuts.extend(new_offcuts)
        
        return placed_on_shelf, placed_parts_list
    
    def _optimize_single_material_group(self, material_type: str, parts_group: List[Dict]) -> None:
        """Optimize cutting for a single material group."""
        logger.info(f"Optimizing {len(parts_group)} parts for material {material_type}")
        
        board_length, board_width = self._get_board_dimensions(material_type)
        board_idx = 0
        remaining_parts = list(parts_group)
        
        while remaining_parts:
            board_idx += 1
            
            # Create OptiWise Board object
            board_id = f"{material_type}_Board_{board_idx}"
            
            # Create material details for the board
            try:
                # Extract material components
                parts = material_type.split('_')
                if len(parts) >= 3:
                    top_laminate = parts[0]
                    core_material = parts[1]
                    bottom_laminate = parts[2]
                else:
                    top_laminate = bottom_laminate = "Unknown"
                    core_material = parts[1] if len(parts) >= 2 else "Unknown"
                
                material_details = MaterialDetails(
                    f"{top_laminate}_{core_material}_{bottom_laminate}"
                )
            except Exception as e:
                logger.warning(f"Could not create material details for {material_type}: {e}")
                material_details = MaterialDetails("Unknown_Unknown_Unknown")
            
            current_board = Board(
                board_id=board_id,
                material_details=material_details,
                total_length=board_length,
                total_width=board_width,
                kerf=self.kerf
            )
            
            self.used_boards.append(current_board)
            
            # Initialize board offcuts for shelf packing
            board_offcuts = [AdvancedOffcut(board_length, board_width, 0, 0)]
            
            while board_offcuts and remaining_parts:
                # Take largest available offcut for new shelf
                board_offcuts.sort(key=lambda o: o.area, reverse=True)
                shelf_parent_offcut = board_offcuts.pop(0)
                
                # Find best part to define shelf height
                best_shelf_part = None
                shelf_height = 0
                
                for part in remaining_parts:
                    if part['width'] <= shelf_parent_offcut.width:
                        best_shelf_part = part
                        shelf_height = part['width']
                        break
                
                if not best_shelf_part:
                    continue  # No parts fit in this offcut
                
                # Collect parts for this shelf
                parts_for_shelf = []
                temp_remaining = []
                
                for part in remaining_parts:
                    can_fit_normal = part['width'] <= shelf_height
                    can_fit_rotated = (not part['grain_sensitive'] and 
                                     part['length'] <= shelf_height)
                    
                    if can_fit_normal or can_fit_rotated:
                        parts_for_shelf.append(part)
                    else:
                        temp_remaining.append(part)
                
                if not parts_for_shelf:
                    parts_for_shelf = [best_shelf_part]
                    temp_remaining = [p for p in remaining_parts if p['id'] != best_shelf_part['id']]
                
                # Create shelf and pack parts
                shelf_strip = AdvancedOffcut(shelf_parent_offcut.length, shelf_height, 
                                           shelf_parent_offcut.x, shelf_parent_offcut.y)
                
                placed_parts_tuples, placed_parts_objects = self._pack_shelf(shelf_strip, parts_for_shelf)
                
                # Add placed parts to board
                for part_info in placed_parts_objects:
                    original_part = part_info['part']['original_part']
                    
                    # Set position and rotation information on the part
                    original_part.x_pos = part_info['x']
                    original_part.y_pos = part_info['y']
                    original_part.rotated = part_info['rotated']
                    
                    # Set actual dimensions (may be rotated)
                    original_part.actual_length = part_info['length']
                    original_part.actual_width = part_info['width']
                    
                    # Add part to board
                    current_board.parts_on_board.append(original_part)
                
                # Update remaining parts
                placed_ids = {p['part']['id'] for p in placed_parts_objects}
                remaining_parts = [p for p in remaining_parts if p['id'] not in placed_ids]
                
                # Add remaining vertical offcut back to board offcuts
                if shelf_parent_offcut.width > shelf_height + self.kerf:
                    remaining_offcut = AdvancedOffcut(
                        length=shelf_parent_offcut.length,
                        width=shelf_parent_offcut.width - shelf_height - self.kerf,
                        x=shelf_parent_offcut.x,
                        y=shelf_parent_offcut.y + shelf_height + self.kerf
                    )
                    board_offcuts.append(remaining_offcut)
        
        # Add any unplaced parts to the unplaced list
        for part in remaining_parts:
            self.unplaced_parts.append(part['original_part'])
    
    def optimize(self) -> Tuple[List[Board], List[Part], Dict, float, float]:
        """
        Main optimization method using TEST algorithm.
        Returns: (boards, unplaced_parts, upgrade_summary, initial_cost, final_cost)
        """
        logger.info("Starting TEST Algorithm optimization")
        
        # Process each material group separately
        for material_type, parts_group in self.material_groups.items():
            self._optimize_single_material_group(material_type, parts_group)
        
        # Calculate costs (simplified - no material upgrade)
        initial_cost = final_cost = sum(
            board.total_length * board.total_width * 0.001  # Simple cost calculation
            for board in self.used_boards
        )
        
        # Empty upgrade summary (TEST algorithm doesn't do upgrades)
        upgrade_summary = {}
        
        logger.info(f"TEST Algorithm completed: {len(self.used_boards)} boards, "
                   f"{len(self.unplaced_parts)} unplaced parts")
        
        return self.used_boards, self.unplaced_parts, upgrade_summary, initial_cost, final_cost


def run_test_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                         kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict, float, float]:
    """
    Entry point for TEST algorithm optimization.
    
    Args:
        parts_list: List of parts to optimize
        core_db: Core materials database
        laminate_db: Laminates database  
        kerf: Saw kerf width
    
    Returns:
        Tuple of (boards, unplaced_parts, upgrade_summary, initial_cost, final_cost)
    """
    optimizer = AdvancedWastageMinimizer(parts_list, core_db, laminate_db, kerf)
    return optimizer.optimize()


if __name__ == "__main__":
    print("TEST Algorithm module loaded successfully")