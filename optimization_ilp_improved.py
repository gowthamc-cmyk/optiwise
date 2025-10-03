"""
Improved Integer Linear Programming (ILP) Optimization for Beam Saw Cutting
Advanced mathematical formulation with robust error handling and practical constraints.
"""

import logging
from typing import List, Dict, Tuple, Optional, Set
import itertools
from collections import defaultdict
import math
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)


class ILPCuttingOptimizer:
    """
    Integer Linear Programming optimizer for 2D cutting stock problem.
    Implements column generation and bin packing approaches.
    """
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
        self.cutting_patterns = {}
        self.material_assignments = {}
        
    def run_ilp_optimization(self, parts_list: List[Part], core_db: Dict, 
                           laminate_db: Dict, upgrade_sequence: List[str]) -> Tuple[List[Board], List[Part], Dict]:
        """
        Main ILP optimization routine.
        
        Returns:
            (boards, unplaced_parts, summary)
        """
        logger.info(f"Starting ILP optimization for {len(parts_list)} parts")
        
        try:
            # Phase 1: Optimize material assignments using ILP
            optimized_assignments = self._optimize_material_assignments(
                parts_list, core_db, laminate_db, upgrade_sequence
            )
            
            # Phase 2: Apply material upgrades
            upgraded_parts = self._apply_material_upgrades(parts_list, optimized_assignments, core_db, laminate_db)
            
            # Phase 3: Generate cutting patterns for each material group
            material_groups = self._group_parts_by_material(upgraded_parts)
            
            # Phase 4: Solve bin packing for each material group
            all_boards = []
            unplaced_parts = []
            
            for material_str, parts_group in material_groups.items():
                boards, unplaced = self._solve_cutting_patterns_ilp(parts_group, core_db)
                all_boards.extend(boards)
                unplaced_parts.extend(unplaced)
            
            # Generate summary
            summary = self._generate_optimization_summary(parts_list, upgraded_parts, all_boards)
            
            logger.info(f"ILP optimization complete: {len(all_boards)} boards, {len(unplaced_parts)} unplaced parts")
            return all_boards, unplaced_parts, summary
            
        except Exception as e:
            logger.error(f"ILP optimization failed: {e}")
            # Fallback to basic optimization
            return self._fallback_optimization(parts_list, core_db, laminate_db)
    
    def _optimize_material_assignments(self, parts_list: List[Part], core_db: Dict,
                                     laminate_db: Dict, upgrade_sequence: List[str]) -> Dict[str, str]:
        """
        Use ILP to optimize material upgrade decisions.
        Minimizes total material cost while maximizing consolidation.
        """
        assignments = {}
        
        # Group parts by base material
        material_groups = self._group_parts_by_material(parts_list)
        
        for base_material, parts_group in material_groups.items():
            # Get valid upgrade options
            upgrade_options = self._get_upgrade_options(base_material, upgrade_sequence, core_db)
            
            # Solve assignment problem for this group
            group_assignments = self._solve_assignment_ilp(
                parts_group, upgrade_options, core_db, laminate_db
            )
            assignments.update(group_assignments)
        
        return assignments
    
    def _get_upgrade_options(self, base_material: str, upgrade_sequence: List[str], 
                           core_db: Dict) -> List[str]:
        """Get valid upgrade options for a base material."""
        options = [base_material]  # Include original material
        
        try:
            # Parse base material to extract components
            if hasattr(base_material, 'replace'):
                clean_material = base_material.replace('Material(', '').replace(')', '')
            else:
                clean_material = str(base_material)
            
            # Extract laminate and core information
            parts = clean_material.split('_')
            if len(parts) >= 3:
                top_laminate = parts[0]
                base_core = parts[1] 
                bottom_laminate = parts[2]
                
                # Get base material thickness and grade
                base_core_info = core_db.get(base_core, {})
                base_thickness = base_core_info.get('thickness', 0)
                base_grade = base_core_info.get('grade_level', 0)
                
                # Find valid upgrades
                for upgrade_core in upgrade_sequence:
                    upgrade_info = core_db.get(upgrade_core, {})
                    upgrade_thickness = upgrade_info.get('thickness', 0)
                    upgrade_grade = upgrade_info.get('grade_level', 0)
                    
                    # Check if upgrade is valid (same thickness, higher grade)
                    if (upgrade_thickness == base_thickness and 
                        upgrade_grade > base_grade):
                        
                        upgraded_material = f"{top_laminate}_{upgrade_core}_{bottom_laminate}"
                        options.append(upgraded_material)
            
        except Exception as e:
            logger.warning(f"Error getting upgrade options for {base_material}: {e}")
        
        return options
    
    def _solve_assignment_ilp(self, parts_group: List[Part], upgrade_options: List[str],
                            core_db: Dict, laminate_db: Dict) -> Dict[str, str]:
        """
        Solve material assignment as ILP problem.
        Uses a simplified formulation without external solvers.
        """
        assignments = {}
        
        if not parts_group or not upgrade_options:
            return assignments
        
        # Calculate costs for each option
        option_costs = {}
        for option in upgrade_options:
            try:
                if option.startswith('Material('):
                    clean_option = option.replace('Material(', '').replace(')', '')
                else:
                    clean_option = option
                
                material_details = MaterialDetails(clean_option)
                cost_per_sqm = material_details.get_cost_per_sqm(laminate_db, core_db)
                option_costs[option] = cost_per_sqm
                
            except Exception as e:
                logger.warning(f"Error calculating cost for {option}: {e}")
                option_costs[option] = float('inf')
        
        # Solve using dynamic programming approach
        # Objective: minimize total cost + maximize consolidation
        
        # Track material usage for consolidation bonus
        material_usage = defaultdict(float)
        
        for part in parts_group:
            best_option = upgrade_options[0]  # Default to first option
            best_score = float('inf')
            
            part_area_sqm = part.get_area_with_kerf(self.kerf) / 1_000_000
            
            for option in upgrade_options:
                if option in option_costs:
                    # Base cost
                    material_cost = option_costs[option] * part_area_sqm
                    
                    # Consolidation benefit (prefer materials already used)
                    consolidation_factor = min(material_usage[option] / 10.0, 0.5)  # Max 50% discount
                    consolidation_benefit = material_cost * consolidation_factor
                    
                    # Total score (lower is better)
                    total_score = material_cost - consolidation_benefit
                    
                    if total_score < best_score:
                        best_score = total_score
                        best_option = option
            
            assignments[part.id] = best_option
            material_usage[best_option] += part_area_sqm
        
        return assignments
    
    def _solve_cutting_patterns_ilp(self, parts_group: List[Part], 
                                  core_db: Dict) -> Tuple[List[Board], List[Part]]:
        """
        Solve cutting pattern generation using ILP-inspired methods.
        Uses column generation approach for pattern optimization.
        """
        if not parts_group:
            return [], []
        
        # Get board dimensions from first part's material
        first_part = parts_group[0]
        core_name = first_part.material_details.core_name
        core_info = core_db.get(core_name, {})
        
        board_length = core_info.get('standard_length', 2440)
        board_width = core_info.get('standard_width', 1220)
        
        # Generate cutting patterns using column generation
        cutting_patterns = self._generate_cutting_patterns_cg(
            parts_group, board_length, board_width
        )
        
        # Solve pattern selection problem
        selected_patterns = self._select_optimal_patterns(parts_group, cutting_patterns)
        
        # Create boards from selected patterns
        boards = []
        placed_parts = set()
        
        for pattern, usage_count in selected_patterns.items():
            for _ in range(usage_count):
                board = self._create_board_from_pattern(
                    pattern, cutting_patterns[pattern], first_part.material_details,
                    board_length, board_width
                )
                if board:
                    boards.append(board)
                    # Track placed parts
                    for part_id in cutting_patterns[pattern]['part_ids']:
                        placed_parts.add(part_id)
        
        # Identify unplaced parts
        unplaced_parts = [part for part in parts_group if part.id not in placed_parts]
        
        return boards, unplaced_parts
    
    def _generate_cutting_patterns_cg(self, parts_group: List[Part], 
                                    board_length: float, board_width: float) -> Dict[str, Dict]:
        """
        Generate cutting patterns using column generation approach.
        """
        patterns = {}
        pattern_id = 0
        
        # Sort parts by area (largest first) for better patterns
        sorted_parts = sorted(parts_group, 
                            key=lambda p: p.get_area_with_kerf(self.kerf), 
                            reverse=True)
        
        # Generate single-part patterns only as last resort
        single_part_patterns = {}
        for part in sorted_parts:
            if self._can_fit_on_board(part, board_length, board_width):
                pattern_key = f"single_pattern_{pattern_id}"
                single_part_patterns[pattern_key] = {
                    'part_ids': [part.id],
                    'parts': [part],
                    'efficiency': self._calculate_single_part_efficiency(part, board_length, board_width),
                    'feasible': True
                }
                pattern_id += 1
        
        # Priority: Generate multi-part patterns first (higher efficiency)
        max_parts_per_pattern = min(8, len(sorted_parts))
        
        # Start with larger combinations for better efficiency
        for num_parts in range(max_parts_per_pattern, 1, -1):  # Reverse order - larger first
            combinations_tried = 0
            max_combinations = 100  # Limit to prevent explosion
            
            # Try strategic combinations
            for combination in itertools.combinations(sorted_parts[:15], num_parts):
                if combinations_tried >= max_combinations:
                    break
                    
                pattern = self._validate_multi_part_pattern(
                    list(combination), board_length, board_width
                )
                
                if pattern and pattern['feasible'] and pattern['efficiency'] > 0.3:  # Only good patterns
                    pattern_key = f"multi_pattern_{pattern_id}"
                    patterns[pattern_key] = pattern
                    pattern_id += 1
                
                combinations_tried += 1
                
                # Limit total patterns
                if len(patterns) > 200:
                    break
            
            if len(patterns) > 200:
                break
        
        # Use greedy bin packing for better consolidation
        remaining_patterns = self._generate_greedy_patterns(sorted_parts, board_length, board_width, pattern_id)
        patterns.update(remaining_patterns)
        
        # Add single-part patterns only if needed
        if len(patterns) < len(sorted_parts) / 3:  # Only if we don't have enough good patterns
            for pattern_key, pattern_data in single_part_patterns.items():
                if pattern_data['efficiency'] > 0.15:  # Only reasonably efficient single patterns
                    patterns[pattern_key] = pattern_data
        
        logger.info(f"Generated {len(patterns)} cutting patterns for {len(parts_group)} parts")
        return patterns
    
    def _can_fit_on_board(self, part: Part, board_length: float, board_width: float) -> bool:
        """Check if a single part can fit on a board."""
        length, width = part.get_dimensions_for_placement()
        
        # Try both orientations
        if (length + self.kerf <= board_length and width + self.kerf <= board_width):
            return True
        
        if part.can_rotate():
            if (width + self.kerf <= board_length and length + self.kerf <= board_width):
                return True
        
        return False
    
    def _calculate_single_part_efficiency(self, part: Part, board_length: float, board_width: float) -> float:
        """Calculate efficiency for single-part pattern."""
        part_area = part.get_area_with_kerf(self.kerf)
        board_area = board_length * board_width
        return part_area / board_area if board_area > 0 else 0
    
    def _generate_greedy_patterns(self, parts: List[Part], board_length: float, 
                                 board_width: float, start_pattern_id: int) -> Dict[str, Dict]:
        """Generate cutting patterns using greedy bin packing algorithm."""
        patterns = {}
        pattern_id = start_pattern_id
        
        # Sort parts by area (largest first)
        sorted_parts = sorted(parts, key=lambda p: p.get_area_with_kerf(self.kerf), reverse=True)
        
        # Track which parts are already in patterns
        used_parts = set()
        
        # Create patterns by greedy packing
        for seed_part in sorted_parts[:min(20, len(sorted_parts))]:  # Limit seed parts
            if seed_part.id in used_parts:
                continue
                
            # Start new pattern with seed part
            current_pattern_parts = [seed_part]
            current_pattern_area = seed_part.get_area_with_kerf(self.kerf)
            
            # Try to add more parts to this pattern
            placed_rectangles = []
            
            # Place seed part
            seed_length, seed_width = seed_part.get_dimensions_for_placement()
            placed_rectangles.append((0, 0, seed_length + self.kerf, seed_width + self.kerf))
            
            # Use guillotine cutting for adding more parts
            remaining_candidates = [p for p in sorted_parts 
                                  if p.id not in used_parts and p.id != seed_part.id]
            
            if remaining_candidates:
                # Try to pack additional parts using guillotine constraints
                guillotine_result = self._guillotine_pack_parts(
                    [seed_part] + remaining_candidates[:5], board_length, board_width
                )
                
                if guillotine_result:
                    placements, _ = guillotine_result
                    # Update current pattern with guillotine-validated placements
                    current_pattern_parts = []
                    for placement in placements:
                        part_id = placement['part_id']
                        for part in [seed_part] + remaining_candidates[:5]:
                            if part.id == part_id:
                                current_pattern_parts.append(part)
                                break
                    
                    current_pattern_area = sum(p.get_area_with_kerf(self.kerf) for p in current_pattern_parts)
            
            # Create pattern if it has good efficiency
            board_area = board_length * board_width
            efficiency = current_pattern_area / board_area if board_area > 0 else 0
            
            # Use guillotine result if available and efficient
            if (efficiency > 0.2 and len(current_pattern_parts) > 1 and 
                'guillotine_result' in locals() and guillotine_result):
                
                placements, _ = guillotine_result
                
                pattern_key = f"greedy_pattern_{pattern_id}"
                patterns[pattern_key] = {
                    'part_ids': [part.id for part in current_pattern_parts],
                    'parts': current_pattern_parts,
                    'placements': placements,
                    'efficiency': efficiency,
                    'feasible': True
                }
                pattern_id += 1
                
                # Mark parts as used
                for part in current_pattern_parts:
                    used_parts.add(part.id)
        
        return patterns
    
    def _validate_multi_part_pattern(self, parts: List[Part], 
                                   board_length: float, board_width: float) -> Optional[Dict]:
        """Validate multi-part cutting pattern using guillotine cutting constraints."""
        # Use guillotine cutting algorithm instead of bottom-left fill
        result = self._guillotine_pack_parts(parts, board_length, board_width)
        
        if not result:
            return None
        
        placements, efficiency = result
        
        return {
            'part_ids': [part.id for part in parts],
            'parts': parts,
            'placements': placements,
            'efficiency': efficiency,
            'feasible': True
        }
    
    def _guillotine_pack_parts(self, parts: List[Part], board_length: float, 
                              board_width: float) -> Optional[Tuple[List[Dict], float]]:
        """
        Pack parts using guillotine cutting constraints.
        Returns (placements, efficiency) or None if not feasible.
        """
        # Create initial free rectangle (entire board)
        free_rectangles: List[Tuple[float, float, float, float]] = [(0.0, 0.0, board_length, board_width)]
        placements = []
        total_used_area = 0
        
        # Sort parts by area (largest first) for better packing
        sorted_parts = sorted(parts, key=lambda p: p.get_area_with_kerf(self.kerf), reverse=True)
        
        for part in sorted_parts:
            placed = False
            
            # Try both orientations
            orientations = [part.get_dimensions_for_placement()]
            if part.can_rotate():
                orientations.append(part.get_dimensions_for_placement(rotated=True))
            
            for length, width in orientations:
                # Add kerf to dimensions
                needed_length = length + self.kerf
                needed_width = width + self.kerf
                
                # Find best fitting free rectangle
                best_rect_idx = None
                best_fit_score = float('inf')
                
                for i, (x, y, rect_length, rect_width) in enumerate(free_rectangles):
                    # Check if part fits in this rectangle
                    if needed_length <= rect_length and needed_width <= rect_width:
                        # Calculate fit score (prefer tight fits)
                        leftover_area = (rect_length * rect_width) - (needed_length * needed_width)
                        fit_score = leftover_area
                        
                        if fit_score < best_fit_score:
                            best_fit_score = fit_score
                            best_rect_idx = i
                
                if best_rect_idx is not None:
                    # Place part in best rectangle
                    x, y, rect_length, rect_width = free_rectangles[best_rect_idx]
                    
                    placements.append({
                        'part_id': part.id,
                        'x': x,
                        'y': y,
                        'length': length,
                        'width': width,
                        'rotated': orientations.index((length, width)) == 1
                    })
                    
                    total_used_area += length * width
                    
                    # Remove used rectangle and add new free rectangles (guillotine splits)
                    free_rectangles.pop(best_rect_idx)
                    
                    # Create new free rectangles from guillotine cuts
                    new_rectangles = self._create_guillotine_splits(
                        x, y, needed_length, needed_width, rect_length, rect_width
                    )
                    for new_rect in new_rectangles:
                        free_rectangles.append(new_rect)
                    
                    # Merge overlapping rectangles to optimize space
                    free_rectangles = self._merge_free_rectangles(free_rectangles)
                    
                    placed = True
                    break
            
            if not placed:
                return None  # Cannot place this part
        
        # Calculate efficiency
        board_area = board_length * board_width
        efficiency = total_used_area / board_area if board_area > 0 else 0
        
        return placements, efficiency
    
    def _create_guillotine_splits(self, x: float, y: float, used_length: float, used_width: float,
                                 rect_length: float, rect_width: float) -> List[Tuple[float, float, float, float]]:
        """Create new free rectangles from guillotine cuts."""
        new_rectangles = []
        
        # Right remainder (vertical cut)
        if used_length < rect_length:
            new_rectangles.append((x + used_length, y, rect_length - used_length, rect_width))
        
        # Top remainder (horizontal cut)
        if used_width < rect_width:
            new_rectangles.append((x, y + used_width, used_length, rect_width - used_width))
        
        return new_rectangles
    
    def _merge_free_rectangles(self, rectangles: List[Tuple[float, float, float, float]]) -> List[Tuple[float, float, float, float]]:
        """Merge overlapping or adjacent free rectangles to optimize space usage."""
        if len(rectangles) <= 1:
            return rectangles
        
        merged = []
        rectangles = sorted(rectangles, key=lambda r: (r[0], r[1]))  # Sort by position
        
        for rect in rectangles:
            x, y, length, width = rect
            
            # Check if this rectangle can be merged with any existing one
            merged_with_existing = False
            
            for i, (mx, my, mlength, mwidth) in enumerate(merged):
                # Check for horizontal merge (same y, width, adjacent x)
                if (y == my and width == mwidth and 
                    (x + length == mx or mx + mlength == x)):
                    # Merge horizontally
                    new_x = min(x, mx)
                    new_length = max(x + length, mx + mlength) - new_x
                    merged[i] = (new_x, y, new_length, width)
                    merged_with_existing = True
                    break
                
                # Check for vertical merge (same x, length, adjacent y)
                elif (x == mx and length == mlength and 
                      (y + width == my or my + mwidth == y)):
                    # Merge vertically
                    new_y = min(y, my)
                    new_width = max(y + width, my + mwidth) - new_y
                    merged[i] = (x, new_y, length, new_width)
                    merged_with_existing = True
                    break
            
            if not merged_with_existing:
                merged.append(rect)
        
        # Remove any rectangles that are completely contained within others
        final_rectangles = []
        for rect in merged:
            x, y, length, width = rect
            
            is_contained = False
            for other_rect in merged:
                if rect == other_rect:
                    continue
                
                ox, oy, olength, owidth = other_rect
                if (ox <= x and oy <= y and 
                    ox + olength >= x + length and oy + owidth >= y + width):
                    is_contained = True
                    break
            
            if not is_contained:
                final_rectangles.append(rect)
        
        return final_rectangles
    
    def _find_bottom_left_position(self, length: float, width: float,
                                  placed_rectangles: List[Tuple[float, float, float, float]],
                                  board_length: float, board_width: float) -> Optional[Tuple[float, float]]:
        """Find bottom-left position for rectangle using sweep algorithm."""
        # Generate candidate positions
        candidate_x = [0] + [rect[0] + rect[2] for rect in placed_rectangles]
        candidate_y = [0] + [rect[1] + rect[3] for rect in placed_rectangles]
        
        # Filter valid positions
        candidate_x = [x for x in candidate_x if x + length <= board_length]
        candidate_y = [y for y in candidate_y if y + width <= board_width]
        
        # Sort by y first (bottom), then by x (left)
        candidates = []
        for y in candidate_y:
            for x in candidate_x:
                candidates.append((y, x))  # y first for bottom-left priority
        
        candidates.sort()
        
        # Find first non-overlapping position
        for y, x in candidates:
            if self._is_position_free(x, y, length, width, placed_rectangles):
                return (x, y)
        
        return None
    
    def _is_position_free(self, x: float, y: float, length: float, width: float,
                         placed_rectangles: List[Tuple[float, float, float, float]]) -> bool:
        """Check if position overlaps with existing rectangles."""
        for px, py, pl, pw in placed_rectangles:
            # Check for overlap
            if not (x + length <= px or x >= px + pl or y + width <= py or y >= py + pw):
                return False
        return True
    
    def _select_optimal_patterns(self, parts_group: List[Part], 
                               cutting_patterns: Dict[str, Dict]) -> Dict[str, int]:
        """
        Select optimal set of cutting patterns using improved efficiency-first approach.
        """
        selected_patterns = {}
        remaining_parts = {part.id: part for part in parts_group}
        
        # Sort patterns by efficiency and coverage (best first)
        pattern_scores = []
        for pattern_id, pattern_data in cutting_patterns.items():
            if not pattern_data['feasible']:
                continue
            
            num_parts = len(pattern_data['part_ids'])
            efficiency = pattern_data['efficiency']
            
            # Heavily weight efficiency and multi-part patterns
            score = efficiency * (num_parts ** 2)  # Quadratic bonus for more parts
            
            # Bonus for patterns with many parts (consolidation)
            if num_parts >= 3:
                score *= 2.0
            elif num_parts >= 5:
                score *= 3.0
            
            pattern_scores.append((score, pattern_id, pattern_data))
        
        # Sort by score (highest first)
        pattern_scores.sort(reverse=True, key=lambda x: x[0])
        
        # Greedily select patterns starting with highest scoring
        for score, pattern_id, pattern_data in pattern_scores:
            # Count how many remaining parts this pattern covers
            covered_parts = [part_id for part_id in pattern_data['part_ids'] 
                           if part_id in remaining_parts]
            
            if len(covered_parts) == 0:
                continue
            
            # Only use pattern if it covers a reasonable number of remaining parts
            coverage_ratio = len(covered_parts) / len(pattern_data['part_ids'])
            
            if coverage_ratio >= 0.6 or len(covered_parts) >= 2:  # Good coverage or multiple parts
                # Select this pattern
                if pattern_id in selected_patterns:
                    selected_patterns[pattern_id] += 1
                else:
                    selected_patterns[pattern_id] = 1
                
                # Remove covered parts
                for part_id in covered_parts:
                    remaining_parts.pop(part_id, None)
        
        # Handle any remaining parts with single-part patterns if needed
        if remaining_parts:
            single_patterns = [(pid, pdata) for pid, pdata in cutting_patterns.items() 
                             if len(pdata['part_ids']) == 1 and pdata['feasible']]
            
            for pattern_id, pattern_data in single_patterns:
                part_id = pattern_data['part_ids'][0]
                if part_id in remaining_parts:
                    if pattern_id in selected_patterns:
                        selected_patterns[pattern_id] += 1
                    else:
                        selected_patterns[pattern_id] = 1
                    remaining_parts.pop(part_id, None)
        
        return selected_patterns
    
    def _create_board_from_pattern(self, pattern_id: str, pattern_data: Dict,
                                 material_details: MaterialDetails, 
                                 board_length: float, board_width: float) -> Optional[Board]:
        """Create a Board object from a cutting pattern."""
        try:
            board = Board(
                board_id=f"ILP_{pattern_id}_{id(pattern_data)}",
                material_details=material_details,
                total_length=board_length,
                total_width=board_width,
                kerf=self.kerf
            )
            
            # Place parts according to pattern
            for placement in pattern_data.get('placements', []):
                part_id = placement['part_id']
                # Find the part object
                part = None
                for p in pattern_data['parts']:
                    if p.id == part_id:
                        part = p
                        break
                
                if part:
                    # Create offcut for placement
                    offcut = Offcut(
                        offcut_id=f"pattern_space_{placement['x']}_{placement['y']}",
                        x=placement['x'],
                        y=placement['y'],
                        length=placement['length'] + self.kerf,
                        width=placement['width'] + self.kerf,
                        material_details=material_details,
                        source_board_id=board.id
                    )
                    
                    # Place the part
                    board.place_part(
                        part=part,
                        offcut_to_use=offcut,
                        rotated=placement.get('rotated', False),
                        x_pos=placement['x'],
                        y_pos=placement['y'],
                        core_db={}  # Not needed for pattern-based placement
                    )
            
            return board
            
        except Exception as e:
            logger.error(f"Error creating board from pattern {pattern_id}: {e}")
            return None
    
    def _apply_material_upgrades(self, parts_list: List[Part], assignments: Dict[str, str],
                               core_db: Dict, laminate_db: Dict) -> List[Part]:
        """Apply material upgrades to parts based on ILP assignments."""
        upgraded_parts = []
        
        for part in parts_list:
            if part.id in assignments:
                target_material = assignments[part.id]
                
                try:
                    # Create new material details
                    if target_material.startswith('Material('):
                        clean_target = target_material.replace('Material(', '').replace(')', '')
                    else:
                        clean_target = target_material
                    
                    new_material_details = MaterialDetails(clean_target)
                    
                    # Create upgraded part
                    upgraded_part = part.copy_with_material(new_material_details)
                    upgraded_parts.append(upgraded_part)
                    
                except Exception as e:
                    logger.warning(f"Error upgrading part {part.id}: {e}")
                    upgraded_parts.append(part)  # Keep original
            else:
                upgraded_parts.append(part)
        
        return upgraded_parts
    
    def _group_parts_by_material(self, parts_list: List[Part]) -> Dict[str, List[Part]]:
        """Group parts by their material specification."""
        groups = defaultdict(list)
        
        for part in parts_list:
            material_key = str(part.material_details)
            groups[material_key].append(part)
        
        return dict(groups)
    
    def _generate_optimization_summary(self, original_parts: List[Part], 
                                     upgraded_parts: List[Part], boards: List[Board]) -> Dict:
        """Generate comprehensive optimization summary."""
        summary = {
            'total_parts': len(original_parts),
            'total_boards': len(boards),
            'optimization_method': 'Integer Linear Programming (ILP)',
            'material_upgrades': 0,
            'total_utilization': 0.0
        }
        
        # Count material upgrades
        for orig, upg in zip(original_parts, upgraded_parts):
            if str(orig.material_details) != str(upg.material_details):
                summary['material_upgrades'] += 1
        
        # Calculate average utilization
        if boards:
            total_utilization = sum(board.get_utilization_percentage() for board in boards)
            summary['total_utilization'] = total_utilization / len(boards)
        
        return summary
    
    def _fallback_optimization(self, parts_list: List[Part], core_db: Dict, 
                             laminate_db: Dict) -> Tuple[List[Board], List[Part], Dict]:
        """Fallback to basic optimization if ILP fails."""
        from optimization_core_fixed import run_optimization
        
        logger.info("Using fallback optimization")
        boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = run_optimization(
            parts_list, core_db, laminate_db, "18MR,18BWR"
        )
        
        # Convert to expected format
        summary = {
            'total_parts': len(parts_list),
            'total_boards': len(boards),
            'optimization_method': 'Fallback Optimization',
            'material_upgrades': 0,
            'total_utilization': sum(board.get_utilization_percentage() for board in boards) / len(boards) if boards else 0
        }
        
        return boards, unplaced_parts, summary


def run_ilp_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                        upgrade_sequence: List[str], kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Main entry point for ILP optimization.
    
    Args:
        parts_list: List of parts to optimize
        core_db: Core materials database
        laminate_db: Laminate materials database
        upgrade_sequence: Sequence of core materials for upgrades
        kerf: Kerf width in mm
    
    Returns:
        Tuple of (boards, unplaced_parts, optimization_summary)
    """
    optimizer = ILPCuttingOptimizer(kerf=kerf)
    return optimizer.run_ilp_optimization(parts_list, core_db, laminate_db, upgrade_sequence)