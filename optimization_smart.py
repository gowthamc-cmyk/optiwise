"""
Smart optimization with part relocation capabilities.
Addresses specific placement optimization opportunities.
"""
import logging
from typing import List, Dict, Tuple, Optional
from data_models import Part, Board, Offcut, MaterialDetails
from optimization_core_fixed import (
    get_grade_level, can_upgrade_material, calculate_board_cost, 
    calculate_total_order_cost, create_material_variants, create_new_board
)

logger = logging.getLogger(__name__)

class PlacedPart:
    """Tracks a part that has been placed on a board with its position and orientation."""
    def __init__(self, part: Part, board_id: str, x: float, y: float, 
                 length: float, width: float, rotated: bool):
        self.part = part
        self.board_id = board_id
        self.x = x
        self.y = y
        self.length = length
        self.width = width
        self.rotated = rotated
        self.area = length * width

class SmartBoard(Board):
    """Extended Board class that tracks individual part placements."""
    def __init__(self, board_id: str, material_details: MaterialDetails, 
                 total_length: float, total_width: float, kerf: float):
        super().__init__(board_id, material_details, total_length, total_width, kerf)
        self.placed_parts: List[PlacedPart] = []
    
    def place_part_smart(self, part: Part, offcut_to_use: Offcut, rotated: bool, 
                        x_pos: float, y_pos: float, core_db: Dict) -> bool:
        """Place a part and track its position for potential relocation."""
        if self.place_part(part, offcut_to_use, rotated, x_pos, y_pos, core_db):
            part_length, part_width = part.get_dimensions_for_placement(rotated)
            placed_part = PlacedPart(
                part=part, board_id=self.id, x=x_pos, y=y_pos,
                length=part_length, width=part_width, rotated=rotated
            )
            self.placed_parts.append(placed_part)
            return True
        return False
    
    def remove_part(self, placed_part: PlacedPart) -> bool:
        """Remove a part from the board and recalculate available space."""
        if placed_part in self.placed_parts:
            self.placed_parts.remove(placed_part)
            # Rebuild available rectangles from scratch
            self._rebuild_available_rectangles()
            return True
        return False
    
    def _rebuild_available_rectangles(self):
        """Rebuild available rectangles based on current part placements."""
        # Start with full board
        self.available_rectangles = [Offcut(
            offcut_id=f"{self.id}_rebuilt",
            x=0.0, y=0.0,
            length=self.total_length, width=self.total_width,
            material_details=self.material_details,
            source_board_id=self.id
        )]
        
        # Apply each placed part to recreate cutting pattern
        for placed_part in self.placed_parts:
            self._apply_cut(placed_part.x, placed_part.y, 
                           placed_part.length, placed_part.width)
    
    def _apply_cut(self, x: float, y: float, length: float, width: float):
        """Apply a rectangular cut to available rectangles."""
        new_rectangles = []
        
        for rect in self.available_rectangles:
            # Check if this cut intersects with this rectangle
            if (x < rect.x + rect.length and x + length > rect.x and
                y < rect.y + rect.width and y + width > rect.y):
                
                # This rectangle is affected by the cut
                # Create new rectangles around the cut area
                
                # Left rectangle
                if x > rect.x:
                    new_rectangles.append(Offcut(
                        f"{rect.id}_left",
                        x=rect.x, y=rect.y,
                        length=x - rect.x, width=rect.width,
                        material_details=rect.material_details,
                        source_board_id=rect.source_board_id
                    ))
                
                # Right rectangle
                if x + length < rect.x + rect.length:
                    new_rectangles.append(Offcut(
                        f"{rect.id}_right",
                        x + length, rect.y,
                        rect.x + rect.length - (x + length), rect.width,
                        rect.material_details,
                        rect.source_board_id
                    ))
                
                # Bottom rectangle
                if y > rect.y:
                    new_rectangles.append(Offcut(
                        f"{rect.id}_bottom",
                        rect.x, rect.y,
                        rect.length, y - rect.y,
                        rect.material_details,
                        rect.source_board_id
                    ))
                
                # Top rectangle
                if y + width < rect.y + rect.width:
                    new_rectangles.append(Offcut(
                        f"{rect.id}_top",
                        rect.x, y + width,
                        rect.length, rect.y + rect.width - (y + width),
                        rect.material_details,
                        rect.source_board_id
                    ))
            else:
                # Rectangle not affected by cut
                new_rectangles.append(rect)
        
        self.available_rectangles = new_rectangles

def find_relocation_opportunities(boards: List[SmartBoard], kerf: float, core_db: Dict) -> List[Tuple[PlacedPart, SmartBoard, Offcut]]:
    """Find parts that could be relocated to better positions."""
    opportunities = []
    
    for source_board in boards:
        if source_board.get_utilization_percentage() < 70:  # Focus on underutilized boards
            for placed_part in source_board.placed_parts:
                # Try to find better locations for this part
                for target_board in boards:
                    if target_board != source_board:
                        for offcut in target_board.available_rectangles:
                            if can_upgrade_material(placed_part.part.material_details, 
                                                  offcut.material_details, core_db):
                                # Check both orientations
                                for rotated in [False, True] if placed_part.part.can_rotate() else [False]:
                                    if offcut.can_fit_part(placed_part.part, kerf, rotated):
                                        # This is a potential relocation opportunity
                                        opportunities.append((placed_part, target_board, offcut))
    
    return opportunities

def run_smart_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                          user_upgrade_sequence_str: str, kerf: float = 4.4) -> Tuple[
                              List[Board], List[Part], List[Dict], float, float]:
    """
    Smart optimization with part relocation capabilities.
    """
    logger.info(f"Starting smart optimization for {len(parts_list)} parts")
    
    # Parse user upgrade sequence
    user_upgrade_sequence = [name.strip() for name in user_upgrade_sequence_str.split(',') if name.strip()]
    logger.info(f"User upgrade sequence: {user_upgrade_sequence}")
    
    # Sort parts by material groups, then by area
    def get_material_sort_key(part):
        return (str(part.material_details), -part.get_area_with_kerf(kerf))
    
    parts_list_sorted = sorted(parts_list, key=get_material_sort_key)
    
    # Initialize tracking variables
    final_boards: List[SmartBoard] = []
    unplaced_parts = []
    upgrade_summary = []
    global_offcuts = []
    board_counter = 0
    
    # Calculate initial cost
    initial_cost = 0.0
    unique_materials = {}
    for part in parts_list:
        material_key = (part.material_details.top_laminate_name, 
                       part.material_details.core_name,
                       part.material_details.bottom_laminate_name,
                       part.material_details.thickness)
        unique_materials[material_key] = part.material_details
    
    for material_details in unique_materials.values():
        initial_cost += calculate_board_cost(material_details, core_db, laminate_db)
    
    # Phase 1: Initial placement using standard algorithm
    logger.info("Phase 1: Initial placement")
    for part in parts_list_sorted:
        placed = False
        
        # Create material variants
        material_variants = create_material_variants(
            part.material_details, user_upgrade_sequence, core_db
        )
        
        # Try to place on existing boards first
        for material_variant in material_variants:
            compatible_offcuts = [
                offcut for offcut in global_offcuts
                if can_upgrade_material(part.material_details, offcut.material_details, core_db)
            ]
            
            if compatible_offcuts:
                # Find best fit using improved logic
                best_offcut = None
                best_rotation = False
                best_score = float('inf')
                
                for offcut in compatible_offcuts:
                    orientations = [False]
                    if part.can_rotate():
                        orientations.append(True)
                    
                    for rotated in orientations:
                        if offcut.can_fit_part(part, kerf, rotated):
                            part_length, part_width = part.get_dimensions_for_placement(rotated)
                            part_area_with_kerf = (part_length + kerf) * (part_width + kerf)
                            waste = offcut.get_area() - part_area_with_kerf
                            
                            # Smart scoring
                            offcut_area = offcut.get_area()
                            utilization = part_area_with_kerf / offcut_area
                            score = waste + (1.0 - utilization) * 500
                            
                            if score < best_score:
                                best_score = score
                                best_offcut = offcut
                                best_rotation = rotated
                
                if best_offcut:
                    # Find the board this offcut belongs to
                    source_board = None
                    for board in final_boards:
                        if best_offcut in board.available_rectangles:
                            source_board = board
                            break
                    
                    if source_board and source_board.place_part_smart(
                        part, best_offcut, best_rotation, 
                        best_offcut.x, best_offcut.y, core_db
                    ):
                        global_offcuts.remove(best_offcut)
                        global_offcuts.extend(source_board.available_rectangles)
                        placed = True
                        break
        
        # If not placed, create new board
        if not placed:
            for material_variant in material_variants:
                board_counter += 1
                new_board = SmartBoard(
                    f"Board_{board_counter}_{material_variant.core_name}",
                    material_variant,
                    core_db.get(material_variant.core_name, {}).get('standard_length', 2440),
                    core_db.get(material_variant.core_name, {}).get('standard_width', 1220),
                    kerf
                )
                
                initial_offcut = new_board.available_rectangles[0]
                if new_board.place_part_smart(part, initial_offcut, False, 0.0, 0.0, core_db):
                    final_boards.append(new_board)
                    global_offcuts.extend(new_board.available_rectangles)
                    placed = True
                    break
        
        if not placed:
            unplaced_parts.append(part)
    
    initial_board_count = len(final_boards)
    logger.info(f"Phase 1 complete: {initial_board_count} boards")
    
    # Phase 2: Relocation optimization
    logger.info("Phase 2: Relocation optimization")
    max_relocations = 10
    relocations_made = 0
    
    for iteration in range(3):  # Try up to 3 relocation passes
        opportunities = find_relocation_opportunities(final_boards, kerf, core_db)
        
        if not opportunities:
            break
        
        # Sort opportunities by potential benefit (prefer moving from low utilization to high utilization boards)
        def opportunity_score(opp):
            placed_part, target_board, offcut = opp
            source_board = next(b for b in final_boards if placed_part in b.placed_parts)
            source_util = source_board.get_utilization_percentage()
            target_util = target_board.get_utilization_percentage()
            return source_util - target_util  # Lower is better (move from low util to high util)
        
        opportunities.sort(key=opportunity_score)
        
        for placed_part, target_board, target_offcut in opportunities[:5]:  # Try top 5 opportunities
            if relocations_made >= max_relocations:
                break
            
            # Find source board
            source_board = next(b for b in final_boards if placed_part in b.placed_parts)
            
            # Try the relocation
            if source_board.remove_part(placed_part):
                # Try to place on target board
                for rotated in [False, True] if placed_part.part.can_rotate() else [False]:
                    if target_offcut.can_fit_part(placed_part.part, kerf, rotated):
                        if target_board.place_part_smart(
                            placed_part.part, target_offcut, rotated,
                            target_offcut.x, target_offcut.y, core_db
                        ):
                            relocations_made += 1
                            logger.info(f"Relocated part {placed_part.part.id} from {source_board.id} to {target_board.id}")
                            
                            # Update global offcuts
                            global_offcuts = []
                            for board in final_boards:
                                global_offcuts.extend(board.available_rectangles)
                            break
                else:
                    # Relocation failed, put part back
                    # This is simplified - in reality we'd need to restore the exact previous state
                    source_board.placed_parts.append(placed_part)
                    source_board._rebuild_available_rectangles()
    
    logger.info(f"Phase 2 complete: {relocations_made} relocations made")
    
    # Convert SmartBoards back to regular Boards for compatibility
    regular_boards = []
    for smart_board in final_boards:
        regular_board = Board(smart_board.id, smart_board.material_details, 
                            smart_board.total_length, smart_board.total_width, smart_board.kerf)
        regular_board.parts_on_board = smart_board.parts_on_board
        regular_board.available_rectangles = smart_board.available_rectangles
        regular_boards.append(regular_board)
    
    # Calculate final cost
    final_cost = calculate_total_order_cost(regular_boards, core_db, laminate_db)
    
    logger.info(f"Smart optimization complete: {len(regular_boards)} boards, "
               f"{len(unplaced_parts)} unplaced parts, "
               f"cost reduced from {initial_cost:.2f} to {final_cost:.2f}")
    
    return regular_boards, unplaced_parts, upgrade_summary, initial_cost, final_cost