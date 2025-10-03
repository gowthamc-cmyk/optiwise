"""
Enhanced optimization with global offcut-first logic and board repacking.
Phase 1: Global offcut pool management
Phase 1.5: Board repacking to reduce waste
"""

import logging
from typing import List, Dict, Tuple, Optional, Any
from data_models import MaterialDetails, Part, Offcut, Board
import copy

logger = logging.getLogger(__name__)


class GlobalOffcutPool:
    """Manages global offcut pool across all materials."""
    
    def __init__(self):
        self.offcuts: List[Offcut] = []
        self.offcuts_by_material: Dict[str, List[Offcut]] = {}
    
    def add_offcut(self, offcut: Offcut):
        """Add an offcut to the global pool."""
        self.offcuts.append(offcut)
        
        # Index by material for faster lookup
        material_key = self._get_material_key(offcut.material_details)
        if material_key not in self.offcuts_by_material:
            self.offcuts_by_material[material_key] = []
        self.offcuts_by_material[material_key].append(offcut)
    
    def remove_offcut(self, offcut: Offcut):
        """Remove an offcut from the global pool."""
        if offcut in self.offcuts:
            self.offcuts.remove(offcut)
            
        material_key = self._get_material_key(offcut.material_details)
        if material_key in self.offcuts_by_material and offcut in self.offcuts_by_material[material_key]:
            self.offcuts_by_material[material_key].remove(offcut)
    
    def get_compatible_offcuts(self, part: Part, core_db: Dict) -> List[Offcut]:
        """Get offcuts compatible with the part (same laminate/thickness, upgradeable core)."""
        compatible_offcuts = []
        
        # Look for exact material match first
        exact_material_key = self._get_material_key(part.material_details)
        if exact_material_key in self.offcuts_by_material:
            for offcut in self.offcuts_by_material[exact_material_key]:
                if self._can_fit_part(offcut, part):
                    compatible_offcuts.append(offcut)
        
        # Look for upgrade candidates (same laminate/thickness, better core)
        for material_key, offcuts in self.offcuts_by_material.items():
            if material_key == exact_material_key:
                continue
                
            for offcut in offcuts:
                if self._can_upgrade_to_offcut(part, offcut, core_db):
                    if self._can_fit_part(offcut, part):
                        compatible_offcuts.append(offcut)
        
        return compatible_offcuts
    
    def _get_material_key(self, material_details: MaterialDetails) -> str:
        """Generate a unique key for material details."""
        return f"{material_details.top_laminate_name}_{material_details.thickness}_{material_details.bottom_laminate_name}_{material_details.core_name}"
    
    def _can_fit_part(self, offcut: Offcut, part: Part, kerf: float = 4.4) -> bool:
        """Check if part can physically fit in offcut."""
        part_length, part_width = part.get_dimensions_for_placement(False)
        
        # Check normal orientation
        if (part_length <= offcut.length and part_width <= offcut.width):
            return True
        
        # Check rotated orientation if part can rotate
        if part.can_rotate():
            if (part_width <= offcut.length and part_length <= offcut.width):
                return True
        
        return False
    
    def _can_upgrade_to_offcut(self, part: Part, offcut: Offcut, core_db: Dict) -> bool:
        """Check if part can be upgraded to use this offcut."""
        # Same laminate and thickness required
        if (part.material_details.top_laminate_name != offcut.material_details.top_laminate_name or
            part.material_details.bottom_laminate_name != offcut.material_details.bottom_laminate_name or
            part.material_details.thickness != offcut.material_details.thickness):
            return False
        
        # Core must be upgradeable (same or better grade)
        part_grade = core_db.get(part.material_details.core_name, {}).get('grade_level', 0)
        offcut_grade = core_db.get(offcut.material_details.core_name, {}).get('grade_level', 0)
        
        return offcut_grade >= part_grade


class EnhancedOptimizer:
    """Enhanced optimizer with global offcut-first logic."""
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
        self.global_offcut_pool = GlobalOffcutPool()
        self.optimization_log = []
        self.upgrade_stats = {
            'total_parts_upgraded': 0,
            'upgrades_by_material': {},
            'board_count_reductions': 0
        }
    
    def find_best_fit_offcut(self, part: Part, core_db: Dict, laminate_db: Dict) -> Tuple[Optional[Offcut], float, bool]:
        """
        Find the best-fit offcut for a part using enhanced scoring.
        Returns: (best_offcut, score, is_rotated)
        """
        compatible_offcuts = self.global_offcut_pool.get_compatible_offcuts(part, core_db)
        
        if not compatible_offcuts:
            return None, -float('inf'), False
        
        best_offcut = None
        best_score = -float('inf')
        best_rotated = False
        
        for offcut in compatible_offcuts:
            for rotated in [False, True]:
                if rotated and not part.can_rotate():
                    continue
                
                if not self.global_offcut_pool._can_fit_part(offcut, part):
                    continue
                
                score = self._calculate_offcut_score(part, offcut, rotated, core_db, laminate_db)
                
                if score > best_score:
                    best_score = score
                    best_offcut = offcut
                    best_rotated = rotated
        
        return best_offcut, best_score, best_rotated
    
    def _calculate_offcut_score(self, part: Part, offcut: Offcut, rotated: bool, core_db: Dict, laminate_db: Dict) -> float:
        """
        Calculate score for placing part in offcut.
        Score = -remaining_area_after_fit + upgrade_bonus - sliver_penalty
        """
        part_length, part_width = part.get_dimensions_for_placement(rotated)
        part_area = part_length * part_width
        
        # Calculate remaining area after fit
        remaining_area = offcut.get_area() - part_area
        
        # Base score (negative remaining area means better fit)
        score = -remaining_area
        
        # Upgrade bonus
        if part.material_details.core_name != offcut.material_details.core_name:
            part_grade = core_db.get(part.material_details.core_name, {}).get('grade_level', 0)
            offcut_grade = core_db.get(offcut.material_details.core_name, {}).get('grade_level', 0)
            upgrade_bonus = (offcut_grade - part_grade) * 10000  # Bonus for using better material
            score += upgrade_bonus
        
        # Sliver penalty (remaining space too small to be useful)
        min_useful_dimension = 200  # 200mm minimum useful size
        remaining_length = offcut.length - part_length
        remaining_width = offcut.width - part_width
        
        if remaining_area > 0:
            if remaining_length < min_useful_dimension or remaining_width < min_useful_dimension:
                sliver_penalty = remaining_area * 0.5  # Penalize hard-to-use slivers
                score -= sliver_penalty
        
        return score
    
    def create_enhanced_material_variants(self, base_material: MaterialDetails, 
                                        user_upgrade_sequence: List[str], 
                                        core_db: Dict) -> List[Dict]:
        """
        Create material variants with upgrade scoring and availability checking.
        """
        variants = []
        
        # Add base material
        variants.append({
            'material_details': base_material,
            'upgrade_score': 0,
            'has_available_offcuts': len(self.global_offcut_pool.offcuts_by_material.get(
                self.global_offcut_pool._get_material_key(base_material), [])) > 0
        })
        
        # Add upgrade variants
        base_grade = core_db.get(base_material.core_name, {}).get('grade_level', 0)
        
        for core_name in user_upgrade_sequence:
            if core_name == base_material.core_name:
                continue
            
            core_details = core_db.get(core_name, {})
            if core_details.get('thickness', 0) != base_material.thickness:
                continue
            
            upgrade_grade = core_details.get('grade_level', 0)
            if upgrade_grade <= base_grade:
                continue
            
            try:
                upgraded_material_string = f"{base_material.top_laminate_name}_{core_name}_{base_material.bottom_laminate_name}"
                upgraded_material = MaterialDetails(upgraded_material_string)
                
                # Check if offcuts exist for this material
                material_key = self.global_offcut_pool._get_material_key(upgraded_material)
                has_offcuts = len(self.global_offcut_pool.offcuts_by_material.get(material_key, [])) > 0
                
                upgrade_score = upgrade_grade - base_grade
                
                variants.append({
                    'material_details': upgraded_material,
                    'upgrade_score': upgrade_score,
                    'has_available_offcuts': has_offcuts
                })
                
            except ValueError:
                continue
        
        # Sort by upgrade score and offcut availability
        variants.sort(key=lambda x: (x['has_available_offcuts'], x['upgrade_score']), reverse=True)
        
        return variants


class BoardRepacker:
    """Handles board repacking to reduce waste."""
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
        self.repack_stats = {
            'boards_before_repack': 0,
            'boards_after_repack': 0,
            'repacked_boards': [],
            'boards_eliminated': [],
            'waste_before': 0.0,
            'waste_after': 0.0
        }
    
    def repack_boards_to_reduce_waste(self, all_boards: List[Board], 
                                     global_offcut_pool: GlobalOffcutPool,
                                     core_db: Dict) -> List[Board]:
        """
        Repack boards to reduce waste by moving parts from low-density boards.
        """
        self.repack_stats['boards_before_repack'] = len(all_boards)
        self.repack_stats['waste_before'] = self._calculate_total_waste_percentage(all_boards)
        
        # Score each board by density
        board_scores = []
        for board in all_boards:
            density = board.get_utilization_percentage()
            board_scores.append((board, density))
        
        # Sort by density (lowest first)
        board_scores.sort(key=lambda x: x[1])
        
        # Find boards with density < 40% for repacking
        low_density_boards = [board for board, density in board_scores if density < 40.0]
        
        if not low_density_boards:
            self.repack_stats['boards_after_repack'] = len(all_boards)
            self.repack_stats['waste_after'] = self.repack_stats['waste_before']
            return all_boards
        
        # Track changes
        boards_to_remove = []
        repack_queue = []
        
        # Pull parts from low-density boards
        for board in low_density_boards:
            self.repack_stats['repacked_boards'].append(board.id)
            
            # Remove all parts from this board
            parts_to_repack = board.parts_on_board.copy()
            for part in parts_to_repack:
                board.unplace_part(part)
                repack_queue.append(part)
            
            # Add board's offcuts back to global pool
            for offcut in board.available_rectangles:
                global_offcut_pool.add_offcut(offcut)
            
            boards_to_remove.append(board)
        
        # Remove low-density boards
        for board in boards_to_remove:
            all_boards.remove(board)
            self.repack_stats['boards_eliminated'].append(board.id)
        
        # Sort parts by area (largest first) for best-fit bin packing
        repack_queue.sort(key=lambda p: p.requested_length * p.requested_width, reverse=True)
        
        # Attempt to reassign parts
        optimizer = EnhancedOptimizer(self.kerf)
        optimizer.global_offcut_pool = global_offcut_pool
        
        unparts_on_board = []
        
        for part in repack_queue:
            placed = False
            
            # Try to place in existing offcuts first
            best_offcut, score, rotated = optimizer.find_best_fit_offcut(part, core_db, {})
            
            if best_offcut and score > -float('inf'):
                # Find the board containing this offcut
                source_board = None
                for board in all_boards:
                    if best_offcut in board.available_rectangles:
                        source_board = board
                        break
                
                if source_board:
                    success = source_board.place_part(part, best_offcut, rotated, 
                                                    best_offcut.x, best_offcut.y, core_db)
                    if success:
                        global_offcut_pool.remove_offcut(best_offcut)
                        placed = True
            
            # If not placed in offcut, try existing boards with space
            if not placed:
                for board in all_boards:
                    if self._can_place_part_on_board(part, board, core_db):
                        # Try to place on this board
                        for offcut in board.available_rectangles:
                            if board.place_part(part, offcut, False, offcut.x, offcut.y, core_db):
                                placed = True
                                break
                            elif part.can_rotate() and board.place_part(part, offcut, True, offcut.x, offcut.y, core_db):
                                placed = True
                                break
                        if placed:
                            break
            
            if not placed:
                unparts_on_board.append(part)
        
        # Create new boards for unplaced parts (last resort)
        for part in unparts_on_board:
            new_board = self._create_new_board_for_part(part, core_db)
            if new_board:
                all_boards.append(new_board)
        
        self.repack_stats['boards_after_repack'] = len(all_boards)
        self.repack_stats['waste_after'] = self._calculate_total_waste_percentage(all_boards)
        
        return all_boards
    
    def _can_place_part_on_board(self, part: Part, board: Board, core_db: Dict) -> bool:
        """Check if part can be placed on board considering material compatibility."""
        # Check material compatibility
        if (part.material_details.top_laminate_name != board.material_details.top_laminate_name or
            part.material_details.bottom_laminate_name != board.material_details.bottom_laminate_name or
            part.material_details.thickness != board.material_details.thickness):
            return False
        
        # Check core upgrade possibility
        part_grade = core_db.get(part.material_details.core_name, {}).get('grade_level', 0)
        board_grade = core_db.get(board.material_details.core_name, {}).get('grade_level', 0)
        
        return board_grade >= part_grade
    
    def _create_new_board_for_part(self, part: Part, core_db: Dict) -> Optional[Board]:
        """Create a new board for an unplaced part."""
        try:
            core_details = core_db.get(part.material_details.core_name, {})
            if not core_details:
                return None
            
            id = f"REPACK_BOARD_{len(self.repack_stats.get('boards_eliminated', []))}"
            new_board = Board(
                board_id=id,
                material_details=part.material_details,
                total_length=core_details.get('standard_length', 2440),
                total_width=core_details.get('standard_width', 1220),
                kerf=self.kerf
            )
            
            # Try to place the part
            if new_board.available_rectangles:
                first_offcut = new_board.available_rectangles[0]
                success = new_board.place_part(part, first_offcut, False, 0, 0, core_db)
                if not success and part.can_rotate():
                    success = new_board.place_part(part, first_offcut, True, 0, 0, core_db)
                
                if success:
                    return new_board
            
            return None
            
        except Exception as e:
            logger.error(f"Error creating new board for part {part.id}: {e}")
            return None
    
    def _calculate_total_waste_percentage(self, boards: List[Board]) -> float:
        """Calculate total waste percentage across all boards."""
        if not boards:
            return 0.0
        
        total_area = sum(board.total_length * board.total_width for board in boards)
        used_area = sum(board.total_length * board.total_width * (board.get_utilization_percentage() / 100) for board in boards)
        
        if total_area == 0:
            return 0.0
        
        waste_percentage = ((total_area - used_area) / total_area) * 100
        return round(waste_percentage, 1)


def run_enhanced_global_optimization(parts_list: List[Part], 
                                   core_db: Dict, 
                                   laminate_db: Dict, 
                                   user_upgrade_sequence_str: str,
                                   kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict, float, float, List[str]]:
    """
    Run enhanced optimization with global offcut-first logic and board repacking.
    """
    
    logger.info("Starting enhanced global optimization with offcut-first logic")
    
    # Parse upgrade sequence
    user_upgrade_sequence = [seq.strip() for seq in user_upgrade_sequence_str.split(',') if seq.strip()]
    
    # Initialize optimizer and repacker
    optimizer = EnhancedOptimizer(kerf)
    repacker = BoardRepacker(kerf)
    
    # Track costs
    initial_cost = 0.0
    final_cost = 0.0
    
    # Sort parts by area (largest first)
    sorted_parts = sorted(parts_list, key=lambda p: p.requested_length * p.requested_width, reverse=True)
    
    all_boards = []
    unparts_on_board = []
    
    optimizer.optimization_log.append("=== PHASE 1: Global Offcut-First Optimization ===")
    
    # Process each part
    for part in sorted_parts:
        placed = False
        
        # Try to place in existing offcuts first
        best_offcut, score, rotated = optimizer.find_best_fit_offcut(part, core_db, laminate_db)
        
        if best_offcut and score > -float('inf'):
            # Find the board containing this offcut
            source_board = None
            for board in all_boards:
                if best_offcut in board.available_rectangles:
                    source_board = board
                    break
            
            if source_board:
                success = source_board.place_part(part, best_offcut, rotated, 
                                                best_offcut.x, best_offcut.y, core_db)
                if success:
                    optimizer.global_offcut_pool.remove_offcut(best_offcut)
                    placed = True
                    
                    # Track upgrades
                    if part.material_details.core_name != source_board.material_details.core_name:
                        optimizer.upgrade_stats['total_parts_upgraded'] += 1
                        upgrade_key = f"{part.material_details.core_name} -> {source_board.material_details.core_name}"
                        optimizer.upgrade_stats['upgrades_by_material'][upgrade_key] = optimizer.upgrade_stats['upgrades_by_material'].get(upgrade_key, 0) + 1
                    
                    optimizer.optimization_log.append(f"Placed part {part.id} in existing offcut on board {source_board.id}")
        
        # If not placed in offcut, try creating new boards with material variants
        if not placed:
            variants = optimizer.create_enhanced_material_variants(part.material_details, user_upgrade_sequence, core_db)
            
            for variant in variants:
                material_details = variant['material_details']
                
                # Get core details for new board
                core_details = core_db.get(material_details.core_name, {})
                if not core_details:
                    continue
                
                # Create new board
                id = f"BOARD_{len(all_boards) + 1:03d}"
                new_board = Board(
                    board_id=id,
                    material_details=material_details,
                    total_length=core_details.get('standard_length', 2440),
                    total_width=core_details.get('standard_width', 1220),
                    kerf=kerf
                )
                
                # Try to place part on new board
                if new_board.available_rectangles:
                    first_offcut = new_board.available_rectangles[0]
                    success = new_board.place_part(part, first_offcut, False, 0, 0, core_db)
                    
                    if not success and part.can_rotate():
                        success = new_board.place_part(part, first_offcut, True, 0, 0, core_db)
                    
                    if success:
                        all_boards.append(new_board)
                        placed = True
                        
                        # Add remaining space to global offcut pool
                        for offcut in new_board.available_rectangles:
                            optimizer.global_offcut_pool.add_offcut(offcut)
                        
                        # Track upgrades
                        if part.material_details.core_name != material_details.core_name:
                            optimizer.upgrade_stats['total_parts_upgraded'] += 1
                            upgrade_key = f"{part.material_details.core_name} -> {material_details.core_name}"
                            optimizer.upgrade_stats['upgrades_by_material'][upgrade_key] = optimizer.upgrade_stats['upgrades_by_material'].get(upgrade_key, 0) + 1
                        
                        optimizer.optimization_log.append(f"Created new board {id} for part {part.id}")
                        break
        
        if not placed:
            unparts_on_board.append(part)
            optimizer.optimization_log.append(f"Could not place part {part.id}")
    
    # Phase 1.5: Board Repacking
    optimizer.optimization_log.append("=== PHASE 1.5: Board Repacking ===")
    all_boards = repacker.repack_boards_to_reduce_waste(all_boards, optimizer.global_offcut_pool, core_db)
    
    # Calculate costs
    if all_boards:
        from optimization_core_fixed import calculate_total_order_cost
        final_cost = calculate_total_order_cost(all_boards, core_db, laminate_db)
    
    # Generate comprehensive report
    optimization_summary = {
        'algorithm': 'Enhanced Global Offcut-First with Board Repacking',
        'total_parts': len(parts_list),
        'parts_on_board': len(parts_list) - len(unparts_on_board),
        'unparts_on_board': len(unparts_on_board),
        'total_boards': len(all_boards),
        'boards_before_repack': repacker.repack_stats['boards_before_repack'],
        'boards_after_repack': repacker.repack_stats['boards_after_repack'],
        'total_parts_upgraded': optimizer.upgrade_stats['total_parts_upgraded'],
        'waste_before': f"{repacker.repack_stats['waste_before']}%",
        'waste_after': f"{repacker.repack_stats['waste_after']}%",
        'repacked_boards': repacker.repack_stats['repacked_boards'],
        'boards_eliminated': repacker.repack_stats['boards_eliminated'],
        'upgrades_by_material': optimizer.upgrade_stats['upgrades_by_material'],
        'global_offcuts_used': len(optimizer.global_offcut_pool.offcuts),
        'final_cost': final_cost
    }
    
    return all_boards, unparts_on_board, optimization_summary, initial_cost, final_cost, optimizer.optimization_log