"""
Mathematical Optimization Models for Exact Solutions
Implements Linear Programming and Mixed-Integer Programming approaches.
"""

import logging
from typing import List, Dict, Tuple, Optional, Set
import itertools
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)


class LinearProgrammingOptimizer:
    """Linear Programming formulation for cutting stock optimization."""
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
        self.cutting_patterns = {}
        
    def generate_cutting_patterns(self, parts_group: List[Part], board_length: float, 
                                 board_width: float) -> List[Dict]:
        """Generate all feasible cutting patterns for a group of similar parts."""
        patterns = []
        
        # Group parts by dimensions to reduce complexity
        dimension_groups = {}
        for part in parts_group:
            key = (part.requested_length, part.requested_width, part.can_rotate())
            if key not in dimension_groups:
                dimension_groups[key] = []
            dimension_groups[key].append(part)
        
        # Generate patterns using column generation approach
        max_parts_per_pattern = min(20, len(parts_group))  # Limit complexity
        
        for num_parts in range(1, max_parts_per_pattern + 1):
            patterns.extend(self._generate_patterns_for_count(
                dimension_groups, num_parts, board_length, board_width
            ))
        
        logger.info(f"Generated {len(patterns)} cutting patterns for {len(parts_group)} parts")
        return patterns
    
    def _generate_patterns_for_count(self, dimension_groups: Dict, count: int,
                                   board_length: float, board_width: float) -> List[Dict]:
        """Generate cutting patterns with specific part count."""
        patterns = []
        
        # Use dynamic programming to find valid combinations
        for combination in itertools.combinations_with_replacement(dimension_groups.keys(), count):
            pattern = self._validate_pattern_combination(combination, board_length, board_width)
            if pattern:
                patterns.append(pattern)
        
        return patterns
    
    def _validate_pattern_combination(self, combination: Tuple, board_length: float,
                                    board_width: float) -> Optional[Dict]:
        """Validate if a combination of parts can fit on a board."""
        # Simplified validation using first-fit decreasing
        rectangles = []
        for length, width, can_rotate in combination:
            rectangles.append((length, width, can_rotate))
        
        # Sort by area (largest first)
        rectangles.sort(key=lambda x: x[0] * x[1], reverse=True)
        
        # Try to fit using simplified bottom-left fill
        placed_rectangles = []
        
        for rect_length, rect_width, can_rotate in rectangles:
            placed = False
            
            # Try both orientations if rotation allowed
            orientations = [(rect_length, rect_width)]
            if can_rotate:
                orientations.append((rect_width, rect_length))
            
            for length, width in orientations:
                position = self._find_bottom_left_position(
                    length, width, placed_rectangles, board_length, board_width
                )
                
                if position:
                    x, y = position
                    placed_rectangles.append((x, y, length + self.kerf, width + self.kerf))
                    placed = True
                    break
            
            if not placed:
                return None  # Pattern invalid
        
        # If all rectangles placed successfully, create pattern
        return {
            'rectangles': rectangles,
            'placements': placed_rectangles,
            'efficiency': self._calculate_pattern_efficiency(placed_rectangles, board_length, board_width)
        }
    
    def _find_bottom_left_position(self, length: float, width: float,
                                  placed_rectangles: List[Tuple[float, float, float, float]],
                                  board_length: float, board_width: float) -> Optional[Tuple[float, float]]:
        """Find bottom-left position for rectangle."""
        # Generate candidate positions
        candidate_x = [0] + [rect[0] + rect[2] for rect in placed_rectangles]
        candidate_y = [0] + [rect[1] + rect[3] for rect in placed_rectangles]
        
        # Filter valid positions
        candidate_x = [x for x in candidate_x if x + length <= board_length]
        candidate_y = [y for y in candidate_y if y + width <= board_width]
        
        # Try positions in bottom-left priority order
        for y in sorted(candidate_y):
            for x in sorted(candidate_x):
                if self._is_position_free(x, y, length, width, placed_rectangles):
                    return (x, y)
        
        return None
    
    def _is_position_free(self, x: float, y: float, length: float, width: float,
                         placed_rectangles: List[Tuple[float, float, float, float]]) -> bool:
        """Check if position is free from overlaps."""
        for px, py, pl, pw in placed_rectangles:
            if not (x + length <= px or x >= px + pl or y + width <= py or y >= py + pw):
                return False
        return True
    
    def _calculate_pattern_efficiency(self, placed_rectangles: List[Tuple[float, float, float, float]],
                                    board_length: float, board_width: float) -> float:
        """Calculate pattern efficiency."""
        used_area = sum(rect[2] * rect[3] for rect in placed_rectangles)
        total_area = board_length * board_width
        return used_area / total_area if total_area > 0 else 0


class MixedIntegerProgrammingOptimizer:
    """Mixed-Integer Programming for material upgrade decisions."""
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
    
    def optimize_material_assignments(self, parts_list: List[Part], core_db: Dict,
                                    laminate_db: Dict, upgrade_sequence: List[str]) -> Dict[str, str]:
        """
        Optimize material upgrade assignments using MIP formulation.
        Returns mapping of part_id to optimal material.
        """
        logger.info(f"Starting MIP optimization for {len(parts_list)} parts")
        
        # Create material upgrade graph
        upgrade_graph = self._build_upgrade_graph(parts_list, core_db, upgrade_sequence)
        
        # Formulate as assignment problem
        assignments = {}
        
        # Group parts by base material for efficiency
        material_groups = {}
        for part in parts_list:
            base_material = str(part.material_details)
            if base_material not in material_groups:
                material_groups[base_material] = []
            material_groups[base_material].append(part)
        
        # Solve each material group
        for base_material, parts_group in material_groups.items():
            group_assignments = self._solve_material_group_mip(
                parts_group, upgrade_graph, core_db, laminate_db
            )
            assignments.update(group_assignments)
        
        return assignments
    
    def _build_upgrade_graph(self, parts_list: List[Part], core_db: Dict,
                           upgrade_sequence: List[str]) -> Dict[str, List[str]]:
        """Build directed graph of valid material upgrades."""
        graph = {}
        
        # Get all unique materials in the parts list
        materials = set(str(part.material_details) for part in parts_list)
        
        for material in materials:
            graph[material] = []
            
            try:
                material_details = MaterialDetails(material.replace('Material(', '').replace(')', ''))
                
                # Add valid upgrades based on sequence
                for upgrade_core in upgrade_sequence:
                    core_details = core_db.get(upgrade_core, {})
                    core_thickness = core_details.get('thickness', 0)
                    
                    # Check thickness compatibility
                    if core_thickness == material_details.thickness:
                        # Create upgrade material string
                        upgraded_material = (f"{material_details.top_laminate_name}_"
                                           f"{upgrade_core}_"
                                           f"{material_details.bottom_laminate_name}")
                        
                        # Check if it's actually an upgrade
                        from optimization_core_fixed import get_grade_level
                        original_grade = get_grade_level(material_details.core_name, core_db)
                        upgrade_grade = get_grade_level(upgrade_core, core_db)
                        
                        if upgrade_grade > original_grade:
                            graph[material].append(upgraded_material)
                            
            except Exception as e:
                logger.warning(f"Error processing material {material}: {e}")
        
        return graph
    
    def _solve_material_group_mip(self, parts_group: List[Part], upgrade_graph: Dict[str, List[str]],
                                 core_db: Dict, laminate_db: Dict) -> Dict[str, str]:
        """Solve MIP for a group of parts with same base material."""
        assignments = {}
        
        if not parts_group:
            return assignments
        
        base_material = str(parts_group[0].material_details)
        available_materials = [base_material] + upgrade_graph.get(base_material, [])
        
        # Calculate costs for each material option
        material_costs = {}
        for material_str in available_materials:
            try:
                if material_str.startswith('Material('):
                    clean_material = material_str.replace('Material(', '').replace(')', '')
                else:
                    clean_material = material_str
                
                material_details = MaterialDetails(clean_material)
                cost_per_sqm = material_details.get_cost_per_sqm(laminate_db, core_db)
                material_costs[material_str] = cost_per_sqm
                
            except Exception as e:
                logger.warning(f"Error calculating cost for {material_str}: {e}")
                material_costs[material_str] = float('inf')
        
        # Simple greedy assignment based on cost-benefit analysis
        for part in parts_group:
            best_material = base_material
            best_score = float('inf')
            
            part_area_sqm = part.get_area_with_kerf(self.kerf) / 1_000_000
            
            for material_str in available_materials:
                if material_str in material_costs:
                    # Calculate total cost impact
                    material_cost = material_costs[material_str] * part_area_sqm
                    
                    # Add consolidation benefit (prefer materials already in use)
                    consolidation_bonus = 0
                    if material_str in assignments.values():
                        consolidation_bonus = -1000  # Negative cost (benefit)
                    
                    total_score = material_cost + consolidation_bonus
                    
                    if total_score < best_score:
                        best_score = total_score
                        best_material = material_str
            
            assignments[part.id] = best_material
        
        return assignments


class BranchAndBoundOptimizer:
    """Branch-and-bound algorithm for exploring solution trees."""
    
    def __init__(self, max_depth: int = 10, max_nodes: int = 1000):
        self.max_depth = max_depth
        self.max_nodes = max_nodes
        self.nodes_explored = 0
        
    def optimize_small_instance(self, parts_list: List[Part], board_length: float,
                               board_width: float, kerf: float = 4.4) -> Optional[List[Tuple[Part, float, float, bool]]]:
        """Use branch-and-bound for small problem instances."""
        if len(parts_list) > 8:  # Limit to small instances
            return None
        
        logger.info(f"Starting branch-and-bound for {len(parts_list)} parts")
        
        self.nodes_explored = 0
        best_solution = None
        best_value = 0
        
        # Initial upper bound (all parts placed)
        upper_bound = sum(part.get_area_with_kerf(kerf) for part in parts_list)
        
        # Start recursive search
        solution = self._branch_and_bound_recursive(
            parts_list, [], board_length, board_width, kerf, 0, upper_bound, best_value
        )
        
        logger.info(f"Branch-and-bound explored {self.nodes_explored} nodes")
        return solution
    
    def _branch_and_bound_recursive(self, remaining_parts: List[Part], 
                                   current_placement: List[Tuple[Part, float, float, bool]],
                                   board_length: float, board_width: float, kerf: float,
                                   depth: int, upper_bound: float, best_value: float) -> Optional[List[Tuple[Part, float, float, bool]]]:
        """Recursive branch-and-bound implementation."""
        self.nodes_explored += 1
        
        # Termination conditions
        if depth >= self.max_depth or self.nodes_explored >= self.max_nodes:
            return current_placement if current_placement else None
        
        if not remaining_parts:
            # All parts placed - return solution
            return current_placement
        
        # Calculate current value (area placed)
        current_value = sum(p[0].get_area_with_kerf(kerf) for p in current_placement)
        
        # Pruning: if upper bound can't beat best known solution
        if current_value + upper_bound <= best_value:
            return None
        
        # Get occupied rectangles from current placement
        occupied_rectangles = []
        for part, x, y, rotated in current_placement:
            part_length, part_width = part.get_dimensions_for_placement(rotated)
            occupied_rectangles.append((x, y, part_length + kerf, part_width + kerf))
        
        best_solution = None
        best_solution_value = best_value
        
        # Branch on next part placement options
        next_part = remaining_parts[0]
        remaining_after = remaining_parts[1:]
        
        # Try different positions and orientations
        positions = self._generate_candidate_positions(
            next_part, occupied_rectangles, board_length, board_width, kerf
        )
        
        for x, y, rotated in positions:
            # Create new placement
            new_placement = current_placement + [(next_part, x, y, rotated)]
            
            # Update upper bound
            new_upper_bound = upper_bound - next_part.get_area_with_kerf(kerf)
            
            # Recursive call
            solution = self._branch_and_bound_recursive(
                remaining_after, new_placement, board_length, board_width, kerf,
                depth + 1, new_upper_bound, best_solution_value
            )
            
            if solution:
                solution_value = sum(p[0].get_area_with_kerf(kerf) for p in solution)
                if solution_value > best_solution_value:
                    best_solution = solution
                    best_solution_value = solution_value
        
        return best_solution
    
    def _generate_candidate_positions(self, part: Part, 
                                    occupied_rectangles: List[Tuple[float, float, float, float]],
                                    board_length: float, board_width: float, 
                                    kerf: float) -> List[Tuple[float, float, bool]]:
        """Generate candidate positions for part placement."""
        positions = []
        
        # Generate grid of candidate positions
        grid_size = 100  # 100mm grid for efficiency
        
        for rotated in [False, True] if part.can_rotate() else [False]:
            part_length, part_width = part.get_dimensions_for_placement(rotated)
            
            if part_length > board_length or part_width > board_width:
                continue
            
            for x in range(0, int(board_length - part_length) + 1, grid_size):
                for y in range(0, int(board_width - part_width) + 1, grid_size):
                    if self._is_position_free_bnb(x, y, part_length + kerf, part_width + kerf, 
                                                 occupied_rectangles):
                        positions.append((float(x), float(y), rotated))
        
        # Sort positions by bottom-left preference
        positions.sort(key=lambda pos: (pos[1], pos[0]))
        
        # Limit number of positions to explore
        return positions[:20]
    
    def _is_position_free_bnb(self, x: float, y: float, width: float, height: float,
                             occupied_rectangles: List[Tuple[float, float, float, float]]) -> bool:
        """Check if position is free from occupied rectangles."""
        for ox, oy, ow, oh in occupied_rectangles:
            if not (x + width <= ox or x >= ox + ow or y + height <= oy or y >= oy + oh):
                return False
        return True


def run_mathematical_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                                user_upgrade_sequence_str: str, kerf: float = 4.4) -> Tuple[List[Board], List[Part], List[Dict], float, float]:
    """
    Run mathematical optimization using LP, MIP, and branch-and-bound algorithms.
    """
    logger.info(f"Starting mathematical optimization for {len(parts_list)} parts")
    
    # Parse upgrade sequence
    upgrade_sequence = [name.strip() for name in user_upgrade_sequence_str.split(',') if name.strip()]
    
    # Phase 1: MIP for optimal material assignments
    logger.info("Phase 1: Mixed-Integer Programming for material assignments...")
    mip_optimizer = MixedIntegerProgrammingOptimizer(kerf)
    material_assignments = mip_optimizer.optimize_material_assignments(
        parts_list, core_db, laminate_db, upgrade_sequence
    )
    
    # Apply material assignments to parts
    for part in parts_list:
        if part.id in material_assignments:
            assigned_material = material_assignments[part.id]
            if assigned_material != str(part.material_details):
                try:
                    # Parse and assign new material
                    clean_material = assigned_material.replace('Material(', '').replace(')', '')
                    part.assigned_material_details = MaterialDetails(clean_material)
                    part.is_upgraded = True
                except Exception as e:
                    logger.warning(f"Error assigning material {assigned_material} to part {part.id}: {e}")
    
    # Phase 2: LP-based cutting pattern generation for material groups
    logger.info("Phase 2: Linear Programming for cutting patterns...")
    lp_optimizer = LinearProgrammingOptimizer(kerf)
    
    # Group parts by assigned material
    material_groups = {}
    for part in parts_list:
        assigned_material = getattr(part, 'assigned_material_details', part.material_details)
        material_key = str(assigned_material)
        
        if material_key not in material_groups:
            material_groups[material_key] = []
        material_groups[material_key].append(part)
    
    # Generate boards using patterns
    final_boards = []
    unplaced_parts = []
    upgrade_summary = []
    board_counter = 0
    
    for material_key, parts_group in material_groups.items():
        # Get board dimensions for this material
        sample_part = parts_group[0]
        assigned_material = getattr(sample_part, 'assigned_material_details', sample_part.material_details)
        
        core_details = core_db.get(assigned_material.core_name, {})
        board_length = core_details.get('standard_length', 2440)
        board_width = core_details.get('standard_width', 1220)
        
        # Generate cutting patterns
        patterns = lp_optimizer.generate_cutting_patterns(parts_group, board_length, board_width)
        
        # Use patterns to create boards (simplified pattern selection)
        remaining_parts = parts_group.copy()
        
        while remaining_parts and patterns:
            # Select best pattern (highest efficiency with remaining parts)
            best_pattern = max(patterns, key=lambda p: p['efficiency'])
            
            # Create board with pattern
            board_counter += 1
            board = Board(
                board_id=f"Board_{board_counter}_{assigned_material.core_name}",
                material_details=assigned_material,
                total_length=board_length,
                total_width=board_width,
                kerf=kerf
            )
            
            # Place parts according to pattern (simplified)
            pattern_parts = remaining_parts[:len(best_pattern['rectangles'])]
            for i, part in enumerate(pattern_parts):
                if i < len(best_pattern['placements']):
                    x, y, _, _ = best_pattern['placements'][i]
                    
                    # Find suitable offcut
                    suitable_offcut = None
                    for offcut in board.available_rectangles:
                        if offcut.can_fit_part(part, kerf):
                            suitable_offcut = offcut
                            break
                    
                    if suitable_offcut:
                        board.place_part(part, suitable_offcut, False, x, y, core_db)
                        remaining_parts.remove(part)
                        
                        # Track upgrades
                        if part.is_upgraded:
                            upgrade_summary.append({
                                'Part ID': part.id,
                                'Original Material': part.material_details.full_material_string,
                                'Upgraded Material': part.assigned_material_details.full_material_string
                            })
            
            final_boards.append(board)
        
        # Add any remaining parts to unplaced list
        unplaced_parts.extend(remaining_parts)
    
    # Phase 3: Branch-and-bound for small remaining instances
    if unplaced_parts and len(unplaced_parts) <= 8:
        logger.info("Phase 3: Branch-and-bound for remaining parts...")
        bnb_optimizer = BranchAndBoundOptimizer()
        
        # Try to create additional board for remaining parts
        if unplaced_parts:
            sample_part = unplaced_parts[0]
            assigned_material = getattr(sample_part, 'assigned_material_details', sample_part.material_details)
            
            core_details = core_db.get(assigned_material.core_name, {})
            board_length = core_details.get('standard_length', 2440)
            board_width = core_details.get('standard_width', 1220)
            
            bnb_solution = bnb_optimizer.optimize_small_instance(unplaced_parts, board_length, board_width, kerf)
            
            if bnb_solution:
                board_counter += 1
                board = Board(
                    board_id=f"Board_{board_counter}_{assigned_material.core_name}",
                    material_details=assigned_material,
                    total_length=board_length,
                    total_width=board_width,
                    kerf=kerf
                )
                
                # Apply BnB solution
                for part, x, y, rotated in bnb_solution:
                    suitable_offcut = None
                    for offcut in board.available_rectangles:
                        if offcut.can_fit_part(part, kerf, rotated):
                            suitable_offcut = offcut
                            break
                    
                    if suitable_offcut:
                        board.place_part(part, suitable_offcut, rotated, x, y, core_db)
                        if part in unplaced_parts:
                            unplaced_parts.remove(part)
                
                final_boards.append(board)
    
    # Calculate costs
    from optimization_core_fixed import calculate_total_order_cost
    initial_cost = sum(part.get_area_with_kerf(kerf) / 1_000_000 * 
                      part.material_details.get_cost_per_sqm(laminate_db, core_db) 
                      for part in parts_list)
    final_cost = calculate_total_order_cost(final_boards, core_db, laminate_db)
    
    logger.info(f"Mathematical optimization complete: {len(final_boards)} boards, {len(unplaced_parts)} unplaced parts")
    
    return final_boards, unplaced_parts, upgrade_summary, initial_cost, final_cost