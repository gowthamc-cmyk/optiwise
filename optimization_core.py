"""
Core optimization logic for OptiWise beam saw optimization tool.
Implements material compatibility, cost calculations, and main optimization algorithm.
"""

import logging
from typing import List, Dict, Tuple, Optional, Any
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)


def get_grade_level(core_name: str, core_db: Dict) -> int:
    """
    Get the grade level for a core material.
    
    Args:
        core_name: Name of the core material
        core_db: Core materials database
        
    Returns:
        Grade level (higher = better quality/more expensive)
        
    Raises:
        KeyError: If core material not found in database
    """
    if core_name not in core_db:
        logger.warning(f"Core material '{core_name}' not found in database")
        return 0  # Default low grade for missing materials
    
    return core_db[core_name].get('grade_level', 0)


def can_upgrade_material(requested_material_details: MaterialDetails, 
                        offcut_material_details: MaterialDetails, 
                        core_db: Dict) -> bool:
    """
    Check if a part can be placed on a board/offcut with material compatibility rules.
    
    Args:
        requested_material_details: Part's original material requirements
        offcut_material_details: Board/offcut's material specifications
        core_db: Core materials database
        
    Returns:
        True if compatible (allowing for upgrade), False otherwise
        
    CRITICAL RULES:
    - Laminate must match exactly
    - Thickness must match exactly  
    - Core grade can be equal or higher (no downgrades)
    """
    try:
        # CRITICAL: Top and bottom laminates must match exactly for compatibility
        if (requested_material_details.top_laminate_name != offcut_material_details.top_laminate_name or
            requested_material_details.bottom_laminate_name != offcut_material_details.bottom_laminate_name):
            return False
        
        # CRITICAL: Thickness must match exactly for core upgrades
        if requested_material_details.thickness != offcut_material_details.thickness:
            return False
        
        # CRITICAL: No core material downgrade allowed
        requested_grade = get_grade_level(requested_material_details.core_name, core_db)
        offcut_grade = get_grade_level(offcut_material_details.core_name, core_db)
        
        if offcut_grade < requested_grade:
            return False  # Downgrade not allowed
        
        return True
        
    except Exception as e:
        logger.error(f"Error checking material compatibility: {e}")
        return False


def calculate_board_cost(board_material_details: MaterialDetails, 
                        core_db: Dict, laminate_db: Dict) -> float:
    """
    Calculate the cost of a full standard board for given material.
    
    Args:
        board_material_details: Material specifications for the board
        core_db: Core materials database
        laminate_db: Laminates database
        
    Returns:
        Total cost for one full standard board
    """
    try:
        # Get core material details
        core_details = core_db.get(board_material_details.core_name, {})
        standard_length = core_details.get('standard_length', 0)
        standard_width = core_details.get('standard_width', 0)
        
        if standard_length == 0 or standard_width == 0:
            logger.error(f"Invalid board dimensions for {board_material_details.core_name}")
            return 0.0
        
        # Calculate board area in square meters
        board_area_sqm = (standard_length * standard_width) / 1_000_000
        
        # Get cost per square meter
        cost_per_sqm = board_material_details.get_cost_per_sqm(laminate_db, core_db)
        
        total_cost = board_area_sqm * cost_per_sqm
        
        logger.debug(f"Board cost for {board_material_details}: {total_cost:.2f}")
        return total_cost
        
    except Exception as e:
        logger.error(f"Error calculating board cost: {e}")
        return 0.0


def calculate_total_order_cost(list_of_boards: List[Board], 
                              core_db: Dict, laminate_db: Dict) -> float:
    """
    Calculate total cost for all boards in the order.
    
    Args:
        list_of_boards: List of Board objects
        core_db: Core materials database
        laminate_db: Laminates database
        
    Returns:
        Total cost for all boards
    """
    try:
        # Group boards by material type to avoid double counting
        material_counts = {}
        
        for board in list_of_boards:
            material_key = (board.material_details.laminate_name, 
                           board.material_details.core_name,
                           board.material_details.thickness)
            
            material_counts[material_key] = material_counts.get(material_key, 0) + 1
        
        total_cost = 0.0
        
        for material_key, count in material_counts.items():
            laminate_name, core_name, thickness = material_key
            
            # Create MaterialDetails for cost calculation
            material_string = f"{laminate_name}_{core_name}_{laminate_name}"
            try:
                material_details = MaterialDetails(material_string)
                board_cost = calculate_board_cost(material_details, core_db, laminate_db)
                total_cost += board_cost * count
                
            except ValueError as e:
                logger.error(f"Error creating MaterialDetails for cost calculation: {e}")
                continue
        
        logger.info(f"Total order cost: {total_cost:.2f}")
        return total_cost
        
    except Exception as e:
        logger.error(f"Error calculating total order cost: {e}")
        return 0.0


def create_material_variants(base_material_details: MaterialDetails, 
                           user_upgrade_sequence: List[str], 
                           core_db: Dict) -> List[MaterialDetails]:
    """
    Create material variants following user-defined upgrade sequence.
    
    Args:
        base_material_details: Original material requirements
        user_upgrade_sequence: List of core names in upgrade order
        core_db: Core materials database
        
    Returns:
        List of MaterialDetails in upgrade order (including original)
    """
    variants = [base_material_details]  # Start with original material
    
    try:
        original_grade = get_grade_level(base_material_details.core_name, core_db)
        
        for core_name in user_upgrade_sequence:
            if core_name == base_material_details.core_name:
                continue  # Skip if same as original
            
            upgrade_grade = get_grade_level(core_name, core_db)
            if upgrade_grade <= original_grade:
                continue  # Skip downgrades or equal grades
            
            # Create upgraded material string maintaining top and bottom laminates
            upgraded_material_string = (f"{base_material_details.top_laminate_name}_"
                                      f"{core_name}_"
                                      f"{base_material_details.bottom_laminate_name}")
            
            try:
                # Check if core has same thickness before creating variant
                core_details = core_db.get(core_name, {})
                core_thickness = core_details.get('thickness', 0)
                
                if core_thickness != base_material_details.thickness:
                    logger.debug(f"Skipping upgrade {core_name}: thickness mismatch "
                               f"({core_thickness}mm vs {base_material_details.thickness}mm)")
                    continue
                
                upgraded_material = MaterialDetails(upgraded_material_string)
                variants.append(upgraded_material)
                
            except ValueError as e:
                logger.warning(f"Could not create upgrade variant for {core_name}: {e}")
                continue
        
        logger.debug(f"Created {len(variants)} material variants for {base_material_details.core_name}")
        return variants
        
    except Exception as e:
        logger.error(f"Error creating material variants: {e}")
        return [base_material_details]


def find_best_fit_offcut(part: Part, available_offcuts: List[Offcut], 
                        kerf: float) -> Tuple[Optional[Offcut], bool]:
    """
    Find the best fitting offcut for a part using best-fit-decreasing strategy.
    
    Args:
        part: Part to place
        available_offcuts: List of available offcuts
        kerf: Kerf width in mm
        
    Returns:
        Tuple of (best_offcut, should_rotate) or (None, False) if no fit
    """
    best_offcut = None
    best_rotation = False
    best_waste = float('inf')
    
    for offcut in available_offcuts:
        # Try both orientations if part can rotate
        orientations = [False]
        if part.can_rotate():
            orientations.append(True)
        
        for rotated in orientations:
            if offcut.can_fit_part(part, kerf, rotated):
                # Calculate waste (remaining area after part placement)
                part_length, part_width = part.get_dimensions_for_placement(rotated)
                part_area_with_kerf = (part_length + kerf) * (part_width + kerf)
                waste = offcut.get_area() - part_area_with_kerf
                
                # Prefer smaller waste (better utilization)
                if waste < best_waste:
                    best_waste = waste
                    best_offcut = offcut
                    best_rotation = rotated
    
    return best_offcut, best_rotation


def create_new_board(material_details: MaterialDetails, core_db: Dict, 
                    board_counter: int, kerf: float = 4.4) -> Board:
    """
    Create a new board with standard dimensions from core database.
    Board dimensions are usable size (kerf not included at edges).
    
    Args:
        material_details: Material specifications for the board
        core_db: Core materials database
        board_counter: Counter for unique board IDs
        kerf: Kerf width for cuts between parts
        
    Returns:
        New Board object
    """
    core_details = core_db.get(material_details.core_name, {})
    length = core_details.get('standard_length', 2440)  # Default standard size
    width = core_details.get('standard_width', 1220)
    
    board_id = f"Board_{board_counter}_{material_details.core_name}"
    
    return Board(
        board_id=board_id,
        material_details=material_details,
        total_length=length,
        total_width=width,
        kerf=kerf
    )


def run_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict, 
                    user_upgrade_sequence_str: str, kerf: float = 4.4) -> Tuple[
                        List[Board], List[Part], List[Dict], float, float]:
    """
    Main optimization algorithm implementing guillotine cutting with material upgrades.
    
    Args:
        parts_list: List of parts to optimize
        core_db: Core materials database
        laminate_db: Laminates database
        user_upgrade_sequence_str: Comma-separated upgrade sequence
        kerf: Kerf width in mm (default 4.4)
        
    Returns:
        Tuple of (final_boards, unplaced_parts, upgrade_summary, initial_cost, final_cost)
    """
    logger.info(f"Starting optimization for {len(parts_list)} parts")
    
    # Parse user upgrade sequence
    user_upgrade_sequence = [name.strip() for name in user_upgrade_sequence_str.split(',') if name.strip()]
    logger.info(f"User upgrade sequence: {user_upgrade_sequence}")
    
    # Initialize tracking variables
    final_boards = []
    unplaced_parts = []
    upgrade_summary = []
    global_offcuts = []  # Global pool of reusable offcuts
    board_counter = 0
    
    # Sort parts by area (largest first) for better packing
    sorted_parts = sorted(parts_list, key=lambda p: p.get_area_with_kerf(kerf), reverse=True)
    
    # Calculate initial cost (if each part required its own board)
    initial_cost = 0.0
    unique_materials = {}
    for part in parts_list:
        material_key = (part.material_details.laminate_name, 
                       part.material_details.core_name,
                       part.material_details.thickness)
        unique_materials[material_key] = part.material_details
    
    for material_details in unique_materials.values():
        initial_cost += calculate_board_cost(material_details, core_db, laminate_db)
    
    # Process each part
    for part in sorted_parts:
        placed = False
        
        # Create material variants (original + upgrades)
        material_variants = create_material_variants(
            part.material_details, user_upgrade_sequence, core_db
        )
        
        # Try to place on existing offcuts first (global reuse)
        for material_variant in material_variants:
            compatible_offcuts = [
                offcut for offcut in global_offcuts
                if can_upgrade_material(part.material_details, offcut.material_details, core_db)
            ]
            
            if compatible_offcuts:
                best_offcut, should_rotate = find_best_fit_offcut(part, compatible_offcuts, kerf)
                
                if best_offcut:
                    # Find the board this offcut belongs to
                    source_board = None
                    for board in final_boards:
                        if best_offcut in board.available_rectangles:
                            source_board = board
                            break
                    
                    if source_board and source_board.place_part(
                        part, best_offcut, should_rotate, 
                        best_offcut.x, best_offcut.y, core_db
                    ):
                        global_offcuts.remove(best_offcut)
                        
                        # Track upgrade if material changed
                        if part.is_upgraded and part.assigned_material_details:
                            upgrade_summary.append({
                                'Part ID': part.id,
                                'Original Material': part.material_details.full_material_string,
                                'Upgraded Material': part.assigned_material_details.full_material_string
                            })
                        
                        placed = True
                        break
        
        # If not placed on existing offcuts, try existing boards
        if not placed:
            for material_variant in material_variants:
                for board in final_boards:
                    if can_upgrade_material(part.material_details, board.material_details, core_db):
                        # Find best offcut on this board
                        best_offcut, should_rotate = find_best_fit_offcut(
                            part, board.available_rectangles, kerf
                        )
                        
                        if best_offcut and board.place_part(
                            part, best_offcut, should_rotate,
                            best_offcut.x, best_offcut.y, core_db
                        ):
                            # Add new offcuts to global pool
                            global_offcuts.extend(board.available_rectangles)
                            
                            # Track upgrade if material changed
                            if part.is_upgraded:
                                upgrade_summary.append({
                                    'Part ID': part.id,
                                    'Original Material': part.material_details.full_material_string,
                                    'Upgraded Material': part.assigned_material_details.full_material_string
                                })
                            
                            placed = True
                            break
                
                if placed:
                    break
        
        # If still not placed, create new board
        if not placed:
            for material_variant in material_variants:
                board_counter += 1
                new_board = create_new_board(material_variant, core_db, board_counter, kerf)
                
                # Try to place part on new board
                if new_board.available_rectangles:
                    first_offcut = new_board.available_rectangles[0]
                    
                    # Check if part fits
                    can_fit_normal = first_offcut.can_fit_part(part, kerf, False)
                    can_fit_rotated = part.can_rotate() and first_offcut.can_fit_part(part, kerf, True)
                    
                    if can_fit_normal or can_fit_rotated:
                        should_rotate = not can_fit_normal and can_fit_rotated
                        
                        if new_board.place_part(part, first_offcut, should_rotate, 0, 0, core_db):
                            final_boards.append(new_board)
                            global_offcuts.extend(new_board.available_rectangles)
                            
                            # Track upgrade if material changed
                            if part.is_upgraded:
                                upgrade_summary.append({
                                    'Part ID': part.id,
                                    'Original Material': part.material_details.full_material_string,
                                    'Upgraded Material': part.assigned_material_details.full_material_string
                                })
                            
                            placed = True
                            break
        
        # If still not placed, add to unplaced list
        if not placed:
            unplaced_parts.append(part)
            logger.warning(f"Could not place part {part.id}")
    
    # Calculate final cost
    final_cost = calculate_total_order_cost(final_boards, core_db, laminate_db)
    
    # Log optimization results
    logger.info(f"Optimization complete:")
    logger.info(f"  - Placed parts: {len(parts_list) - len(unplaced_parts)}")
    logger.info(f"  - Unplaced parts: {len(unplaced_parts)}")
    logger.info(f"  - Total boards used: {len(final_boards)}")
    logger.info(f"  - Material upgrades: {len(upgrade_summary)}")
    logger.info(f"  - Initial cost estimate: {initial_cost:.2f}")
    logger.info(f"  - Final order cost: {final_cost:.2f}")
    
    return final_boards, unplaced_parts, upgrade_summary, initial_cost, final_cost
