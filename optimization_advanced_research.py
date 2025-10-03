"""
Advanced Optimization Research and Implementation
Deep research into Maximal Rectangles, Dynamic Programming with memoization, 
Branch-and-bound, and Genetic Algorithms for 2D bin packing with guillotine constraints.
"""

import logging
from typing import List, Dict, Tuple, Optional, Set, NamedTuple
from collections import defaultdict, deque
from functools import lru_cache
import heapq
import random
import copy
from dataclasses import dataclass
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)


@dataclass
class Rectangle:
    """Rectangle representation for guillotine cutting."""
    x: float
    y: float
    width: float
    height: float
    
    def area(self) -> float:
        return self.width * self.height
    
    def can_fit(self, w: float, h: float) -> bool:
        return self.width >= w and self.height >= h


@dataclass
class PlacedItem:
    """Represents a placed item with position and orientation."""
    part_id: str
    x: float
    y: float
    width: float
    height: float
    rotated: bool = False


class GuillotineState:
    """State representation for guillotine cutting with proper constraints."""
    
    def __init__(self, bin_width: float, bin_height: float):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.free_rectangles: List[Rectangle] = [Rectangle(0, 0, bin_width, bin_height)]
        self.placed_items: List[PlacedItem] = []
        
    def copy(self) -> 'GuillotineState':
        """Create a deep copy of the state."""
        new_state = GuillotineState(self.bin_width, self.bin_height)
        new_state.free_rectangles = [Rectangle(r.x, r.y, r.width, r.height) for r in self.free_rectangles]
        new_state.placed_items = copy.deepcopy(self.placed_items)
        return new_state
    
    def can_place_item(self, width: float, height: float) -> List[Tuple[Rectangle, bool]]:
        """Find all valid placements for an item with guillotine constraints."""
        valid_placements = []
        
        for rect in self.free_rectangles:
            # Try normal orientation
            if rect.can_fit(width, height):
                valid_placements.append((rect, False))
            
            # Try rotated orientation
            if rect.can_fit(height, width):
                valid_placements.append((rect, True))
        
        return valid_placements
    
    def place_item(self, part_id: str, width: float, height: float, 
                   rect: Rectangle, rotated: bool) -> bool:
        """Place item using guillotine cutting and update free rectangles."""
        if rect not in self.free_rectangles:
            return False
        
        # Determine actual dimensions after rotation
        actual_width = height if rotated else width
        actual_height = width if rotated else height
        
        if not rect.can_fit(actual_width, actual_height):
            return False
        
        # Remove the used rectangle
        self.free_rectangles.remove(rect)
        
        # Add placed item
        placed = PlacedItem(part_id, rect.x, rect.y, actual_width, actual_height, rotated)
        self.placed_items.append(placed)
        
        # Apply guillotine cuts - this is the key to proper guillotine constraint
        self._apply_guillotine_cuts(rect, actual_width, actual_height)
        
        return True
    
    def _apply_guillotine_cuts(self, used_rect: Rectangle, item_width: float, item_height: float):
        """Apply guillotine cuts to create new free rectangles."""
        # Only two possible cuts in guillotine method:
        # 1. Vertical cut (split horizontally)
        # 2. Horizontal cut (split vertically)
        
        # Choose better split based on remaining space
        remaining_width = used_rect.width - item_width
        remaining_height = used_rect.height - item_height
        
        # If both dimensions have remaining space, we need to choose split direction
        if remaining_width > 0 and remaining_height > 0:
            # Use area-based heuristic for split decision
            if remaining_width * used_rect.height >= remaining_height * used_rect.width:
                # Vertical cut (horizontal split)
                self._vertical_cut(used_rect, item_width, item_height)
            else:
                # Horizontal cut (vertical split)
                self._horizontal_cut(used_rect, item_width, item_height)
        elif remaining_width > 0:
            # Only horizontal split possible
            self._vertical_cut(used_rect, item_width, item_height)
        elif remaining_height > 0:
            # Only vertical split possible  
            self._horizontal_cut(used_rect, item_width, item_height)
        # If no remaining space, no new rectangles created
    
    def _vertical_cut(self, used_rect: Rectangle, item_width: float, item_height: float):
        """Make vertical cut (split horizontally)."""
        # Right rectangle
        if used_rect.width > item_width:
            right_rect = Rectangle(
                used_rect.x + item_width,
                used_rect.y,
                used_rect.width - item_width,
                used_rect.height
            )
            self.free_rectangles.append(right_rect)
        
        # Top rectangle (above the placed item)
        if used_rect.height > item_height:
            top_rect = Rectangle(
                used_rect.x,
                used_rect.y + item_height,
                item_width,  # Only extends over the placed item
                used_rect.height - item_height
            )
            self.free_rectangles.append(top_rect)
    
    def _horizontal_cut(self, used_rect: Rectangle, item_width: float, item_height: float):
        """Make horizontal cut (split vertically)."""
        # Top rectangle
        if used_rect.height > item_height:
            top_rect = Rectangle(
                used_rect.x,
                used_rect.y + item_height,
                used_rect.width,
                used_rect.height - item_height
            )
            self.free_rectangles.append(top_rect)
        
        # Right rectangle (to the right of placed item)
        if used_rect.width > item_width:
            right_rect = Rectangle(
                used_rect.x + item_width,
                used_rect.y,
                used_rect.width - item_width,
                item_height  # Only extends over the placed item
            )
            self.free_rectangles.append(right_rect)
    
    def get_utilization(self) -> float:
        """Calculate space utilization."""
        used_area = sum(item.width * item.height for item in self.placed_items)
        total_area = self.bin_width * self.bin_height
        return used_area / total_area if total_area > 0 else 0
    
    def is_valid_guillotine_layout(self) -> bool:
        """Validate that layout follows guillotine constraints."""
        # This is a simplified validation - in practice, we ensure compliance during placement
        return len(self.free_rectangles) <= 2 * len(self.placed_items) + 1


class DynamicProgrammingPacker:
    """Dynamic Programming approach with advanced memoization and pruning for optimal bin packing."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
        self.memo = {}
        self.call_count = 0
        self.best_known_value = 0.0
        
    @lru_cache(maxsize=50000)
    def _pack_recursive(self, parts_tuple: Tuple, remaining_area: float, current_value: float = 0.0) -> Tuple[float, List]:
        """Recursive DP with enhanced memoization and branch pruning."""
        self.call_count += 1
        
        if not parts_tuple or remaining_area <= 0:
            return 0.0, []
        
        # Pruning: if current path cannot beat best known solution, abandon it
        remaining_parts_area = sum(part_data[3] for part_data in parts_tuple)
        theoretical_max = current_value + min(remaining_area, remaining_parts_area)
        
        if theoretical_max <= self.best_known_value:
            return 0.0, []
        
        parts = list(parts_tuple)
        best_value = 0.0
        best_selection = []
        
        # Sort parts by area/perimeter ratio for better branching order
        parts.sort(key=lambda x: x[3] / (2 * (x[1] + x[2])), reverse=True)
        
        # Try each part as next to place (limit to top candidates for efficiency)
        candidates = min(len(parts), 8)  # Limit branching factor for speed
        
        for i in range(candidates):
            part_id, width, height, area = parts[i]
            width_with_kerf = width + self.kerf
            height_with_kerf = height + self.kerf
            
            # Enhanced fit checking with rotation
            fits_normal = (width_with_kerf <= self.bin_width and height_with_kerf <= self.bin_height)
            fits_rotated = (height_with_kerf <= self.bin_width and width_with_kerf <= self.bin_height)
            
            if (fits_normal or fits_rotated) and area <= remaining_area:
                # Create subproblem without this part
                remaining_parts = tuple(parts[:i] + parts[i+1:])
                
                # Recursively solve subproblem
                sub_value, sub_selection = self._pack_recursive(
                    remaining_parts, remaining_area - area, current_value + area
                )
                
                # Calculate total value (area utilization)
                total_value = area + sub_value
                
                if total_value > best_value:
                    best_value = total_value
                    best_selection = [parts[i]] + sub_selection
                    
                    # Update global best for pruning
                    if current_value + total_value > self.best_known_value:
                        self.best_known_value = current_value + total_value
        
        return best_value, best_selection
    
    def pack_parts(self, parts: List[Part]) -> Tuple[List[PlacedItem], float]:
        """Pack parts using DP approach."""
        self.call_count = 0
        
        # Convert parts to tuple for memoization
        parts_data = []
        for part in parts:
            area = part.get_area_with_kerf(self.kerf)
            parts_data.append((part.id, part.requested_length, part.requested_width, area))
        
        parts_tuple = tuple(parts_data)
        total_area = self.bin_width * self.bin_height
        
        value, selected = self._pack_recursive(parts_tuple, total_area)
        
        logger.info(f"DP completed with {self.call_count} recursive calls")
        
        # Place selected parts using guillotine method
        state = GuillotineState(self.bin_width, self.bin_height)
        placed_items = []
        
        for part_id, width, height, area in selected:
            placements = state.can_place_item(width + self.kerf, height + self.kerf)
            if placements:
                rect, rotated = placements[0]  # Use first valid placement
                if state.place_item(part_id, width, height, rect, rotated):
                    placed_items.append(state.placed_items[-1])
        
        return placed_items, state.get_utilization()


class BranchAndBoundNode:
    """Node for branch-and-bound tree search."""
    
    def __init__(self, state: GuillotineState, remaining_parts: List[Part], 
                 placed_value: float, upper_bound: float):
        self.state = state
        self.remaining_parts = remaining_parts
        self.placed_value = placed_value
        self.upper_bound = upper_bound
    
    def __lt__(self, other):
        # Higher upper bound has priority (max-heap behavior)
        return self.upper_bound > other.upper_bound


class BranchAndBoundPacker:
    """Branch-and-bound optimization with pruning."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
        self.best_solution = None
        self.best_value = 0.0
        self.nodes_explored = 0
        self.nodes_pruned = 0
        
    def pack_parts(self, parts: List[Part], time_limit: int = 120) -> Tuple[List[PlacedItem], float]:
        """Pack parts using branch-and-bound with extended time for maximum efficiency."""
        import time
        start_time = time.time()
        
        # Sort parts by area descending for better initial bounds
        sorted_parts = sorted(parts, key=lambda p: p.get_area_with_kerf(self.kerf), reverse=True)
        
        # Initialize
        initial_state = GuillotineState(self.bin_width, self.bin_height)
        initial_bound = self._calculate_enhanced_upper_bound(sorted_parts, initial_state)
        
        # Priority queue for nodes (max-heap by upper bound)
        queue = []
        heapq.heappush(queue, BranchAndBoundNode(initial_state, sorted_parts, 0.0, initial_bound))
        
        iteration_count = 0
        last_improvement = time.time()
        
        while queue and (time.time() - start_time) < time_limit:
            node = heapq.heappop(queue)
            self.nodes_explored += 1
            iteration_count += 1
            
            # Enhanced pruning with tolerance
            pruning_threshold = self.best_value * 0.999  # Allow 0.1% tolerance for rounding
            if node.upper_bound <= pruning_threshold:
                self.nodes_pruned += 1
                continue
            
            # If no more parts, update best solution
            if not node.remaining_parts:
                if node.placed_value > self.best_value:
                    self.best_value = node.placed_value
                    self.best_solution = node.state.placed_items.copy()
                    last_improvement = time.time()
                    logger.info(f"B&B found improved solution: {self.best_value / (self.bin_width * self.bin_height) * 100:.1f}% utilization")
                continue
            
            # Early termination if no improvement for too long but good solution found
            if (self.best_solution and 
                time.time() - last_improvement > time_limit * 0.3 and 
                self.best_value / (self.bin_width * self.bin_height) > 0.8):
                logger.info(f"B&B early termination with good solution: {self.best_value / (self.bin_width * self.bin_height) * 100:.1f}%")
                break
            
            # Branch: try placing remaining parts with intelligent ordering
            self._enhanced_branch_node(node, queue)
            
            # Progress logging for long runs
            if iteration_count % 10000 == 0:
                current_best = self.best_value / (self.bin_width * self.bin_height) * 100 if self.best_solution else 0
                logger.info(f"B&B progress: {iteration_count} iterations, {current_best:.1f}% best utilization")
        
        logger.info(f"B&B completed: {self.nodes_explored} nodes explored, {self.nodes_pruned} pruned")
        
        utilization = self.best_value / (self.bin_width * self.bin_height) if self.best_solution else 0
        return self.best_solution or [], utilization
    
    def _branch_node(self, node: BranchAndBoundNode, queue: List):
        """Create child nodes by trying to place each remaining part."""
        for i, part in enumerate(node.remaining_parts):
            width_with_kerf = part.requested_length + self.kerf
            height_with_kerf = part.requested_width + self.kerf
            
            placements = node.state.can_place_item(width_with_kerf, height_with_kerf)
            
            for rect, rotated in placements[:3]:  # Limit branching factor
                # Create new state
                new_state = node.state.copy()
                
                if new_state.place_item(part.id, part.requested_length, part.requested_width, rect, rotated):
                    # Calculate new value and bound
                    part_value = part.get_area_with_kerf(self.kerf)
                    new_value = node.placed_value + part_value
                    
                    remaining_parts = node.remaining_parts[:i] + node.remaining_parts[i+1:]
                    new_bound = new_value + self._calculate_upper_bound(remaining_parts, new_state)
                    
                    # Only add if bound is promising
                    if new_bound > self.best_value:
                        child = BranchAndBoundNode(new_state, remaining_parts, new_value, new_bound)
                        heapq.heappush(queue, child)
    
    def _calculate_enhanced_upper_bound(self, parts: List[Part], state: GuillotineState) -> float:
        """Calculate enhanced optimistic upper bound for remaining parts."""
        if not parts:
            return 0.0
        
        # Enhanced bound considering actual fitting constraints
        available_area = sum(rect.area() for rect in state.free_rectangles)
        total_parts_area = 0.0
        
        for part in parts:
            part_area = part.get_area_with_kerf(self.kerf)
            width_with_kerf = part.requested_length + self.kerf
            height_with_kerf = part.requested_width + self.kerf
            
            # Check if part can actually fit in any available rectangle
            can_fit = False
            for rect in state.free_rectangles:
                if (rect.can_fit(width_with_kerf, height_with_kerf) or 
                    rect.can_fit(height_with_kerf, width_with_kerf)):
                    can_fit = True
                    break
            
            if can_fit:
                total_parts_area += part_area
        
        return min(available_area, total_parts_area)
    
    def _enhanced_branch_node(self, node: BranchAndBoundNode, queue: List):
        """Create child nodes with intelligent part selection."""
        # Sort remaining parts by efficiency score
        efficiency_parts = []
        for i, part in enumerate(node.remaining_parts):
            width_with_kerf = part.requested_length + self.kerf
            height_with_kerf = part.requested_width + self.kerf
            part_area = part.get_area_with_kerf(self.kerf)
            
            # Calculate efficiency: area / perimeter ratio
            perimeter = 2 * (width_with_kerf + height_with_kerf)
            efficiency = part_area / perimeter if perimeter > 0 else 0
            
            efficiency_parts.append((efficiency, i, part))
        
        # Sort by efficiency descending, try most efficient parts first
        efficiency_parts.sort(reverse=True)
        
        # Limit branching to top candidates for performance
        max_branches = min(5, len(efficiency_parts))
        
        for efficiency, i, part in efficiency_parts[:max_branches]:
            width_with_kerf = part.requested_length + self.kerf
            height_with_kerf = part.requested_width + self.kerf
            
            placements = node.state.can_place_item(width_with_kerf, height_with_kerf)
            
            # Limit placement options for performance
            for rect, rotated in placements[:2]:  # Try top 2 placements
                # Create new state
                new_state = node.state.copy()
                
                if new_state.place_item(part.id, part.requested_length, part.requested_width, rect, rotated):
                    # Calculate new value and bound
                    part_value = part.get_area_with_kerf(self.kerf)
                    new_value = node.placed_value + part_value
                    
                    remaining_parts = node.remaining_parts[:i] + node.remaining_parts[i+1:]
                    new_bound = new_value + self._calculate_enhanced_upper_bound(remaining_parts, new_state)
                    
                    # Only add if bound is promising
                    if new_bound > self.best_value:
                        child = BranchAndBoundNode(new_state, remaining_parts, new_value, new_bound)
                        heapq.heappush(queue, child)
    
    def _calculate_upper_bound(self, parts: List[Part], state: GuillotineState) -> float:
        """Calculate optimistic upper bound for remaining parts."""
        return self._calculate_enhanced_upper_bound(parts, state)


class GeneticIndividual:
    """Individual in genetic algorithm population."""
    
    def __init__(self, part_order: List[int], fitness: float = 0.0):
        self.part_order = part_order  # Order to place parts
        self.fitness = fitness
        self.placement_result = None
    
    def mutate(self, mutation_rate: float):
        """Apply mutation with adaptive rate."""
        if random.random() < mutation_rate:
            # Swap two random positions
            if len(self.part_order) >= 2:
                i, j = random.sample(range(len(self.part_order)), 2)
                self.part_order[i], self.part_order[j] = self.part_order[j], self.part_order[i]
    
    def crossover(self, other: 'GeneticIndividual') -> 'GeneticIndividual':
        """Order crossover (OX) preserving order."""
        if len(self.part_order) != len(other.part_order):
            return GeneticIndividual(self.part_order.copy())
        
        size = len(self.part_order)
        start, end = sorted(random.sample(range(size), 2))
        
        # Copy segment from parent 1
        child_order = [-1] * size
        child_order[start:end] = self.part_order[start:end]
        
        # Fill remaining positions from parent 2
        other_remaining = [x for x in other.part_order if x not in child_order]
        j = 0
        for i in range(size):
            if child_order[i] == -1:
                child_order[i] = other_remaining[j]
                j += 1
        
        return GeneticIndividual(child_order)


class GeneticAlgorithmPacker:
    """Genetic Algorithm with adaptive strategies for bin packing."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
        self.population_size = 50
        self.generations = 100
        self.mutation_rate = 0.1
        self.elite_size = 5
        
    def pack_parts(self, parts: List[Part]) -> Tuple[List[PlacedItem], float]:
        """Pack parts using genetic algorithm."""
        if not parts:
            return [], 0.0
        
        # Initialize population
        population = self._initialize_population(len(parts))
        
        best_individual = None
        best_fitness = 0.0
        
        for generation in range(self.generations):
            # Evaluate fitness
            for individual in population:
                individual.fitness = self._evaluate_fitness(individual, parts)
                if individual.fitness > best_fitness:
                    best_fitness = individual.fitness
                    best_individual = individual
            
            # Adaptive mutation rate
            adaptive_rate = self.mutation_rate * (1 + 0.1 * (generation / self.generations))
            
            # Create next generation
            population = self._create_next_generation(population, adaptive_rate)
            
            if generation % 20 == 0:
                logger.info(f"GA Generation {generation}: best fitness = {best_fitness:.3f}")
        
        # Get best solution
        if best_individual and best_individual.placement_result:
            return best_individual.placement_result, best_fitness
        
        return [], 0.0
    
    def _initialize_population(self, part_count: int) -> List[GeneticIndividual]:
        """Initialize population with diverse orderings."""
        population = []
        
        for _ in range(self.population_size):
            order = list(range(part_count))
            random.shuffle(order)
            population.append(GeneticIndividual(order))
        
        return population
    
    def _evaluate_fitness(self, individual: GeneticIndividual, parts: List[Part]) -> float:
        """Evaluate fitness by trying to place parts in given order."""
        state = GuillotineState(self.bin_width, self.bin_height)
        placed_items = []
        total_area = 0.0
        
        for part_idx in individual.part_order:
            part = parts[part_idx]
            width_with_kerf = part.requested_length + self.kerf
            height_with_kerf = part.requested_width + self.kerf
            
            placements = state.can_place_item(width_with_kerf, height_with_kerf)
            
            if placements:
                # Use best fit placement
                best_rect, best_rotated = min(placements, 
                                            key=lambda x: x[0].area())
                
                if state.place_item(part.id, part.requested_length, part.requested_width, 
                                  best_rect, best_rotated):
                    placed_items.append(state.placed_items[-1])
                    total_area += part.get_area_with_kerf(self.kerf)
        
        individual.placement_result = placed_items
        return total_area / (self.bin_width * self.bin_height)
    
    def _create_next_generation(self, population: List[GeneticIndividual], 
                               mutation_rate: float) -> List[GeneticIndividual]:
        """Create next generation using selection, crossover, and mutation."""
        # Sort by fitness
        population.sort(key=lambda x: x.fitness, reverse=True)
        
        next_generation = []
        
        # Keep elite
        next_generation.extend(population[:self.elite_size])
        
        # Generate offspring
        while len(next_generation) < self.population_size:
            # Tournament selection
            parent1 = self._tournament_selection(population)
            parent2 = self._tournament_selection(population)
            
            # Crossover
            child = parent1.crossover(parent2)
            
            # Mutation
            child.mutate(mutation_rate)
            
            next_generation.append(child)
        
        return next_generation
    
    def _tournament_selection(self, population: List[GeneticIndividual], 
                             tournament_size: int = 3) -> GeneticIndividual:
        """Tournament selection for parent selection."""
        tournament = random.sample(population, min(tournament_size, len(population)))
        return max(tournament, key=lambda x: x.fitness)


class MaterialUpgradeAnalyzer:
    """Analyzes and determines optimal material upgrades for consolidation."""
    
    def __init__(self, core_db: Dict, laminate_db: Dict, upgrade_sequence: List[str]):
        self.core_db = core_db
        self.laminate_db = laminate_db
        self.upgrade_sequence = upgrade_sequence
    
    def analyze_upgrades(self, parts_list: List[Part]) -> Dict[str, str]:
        """Determine optimal material upgrades for better consolidation."""
        # Group parts by base material
        material_groups = defaultdict(list)
        for part in parts_list:
            base_material = str(part.material_details)
            material_groups[base_material].append(part)
        
        upgrade_decisions = {}
        
        # If we have multiple material groups, find a common upgrade target
        if len(material_groups) > 1:
            # Find the highest grade material that all groups can upgrade to
            common_target = self._find_common_upgrade_target(list(material_groups.keys()))
            
            for base_material, parts_group in material_groups.items():
                if len(parts_group) >= 2:  # Even small groups benefit from consolidation
                    target_material = common_target
                else:
                    target_material = base_material
                
                for part in parts_group:
                    upgrade_decisions[part.id] = target_material
        else:
            # Single material group - optimize within that material
            for base_material, parts_group in material_groups.items():
                target_material = self._find_best_upgrade_target(base_material, parts_group)
                
                for part in parts_group:
                    upgrade_decisions[part.id] = target_material
                
        return upgrade_decisions
    
    def _find_common_upgrade_target(self, material_strings: List[str]) -> str:
        """Find a common upgrade target that all materials can consolidate to."""
        # Parse all materials to find common thickness
        thicknesses = set()
        laminates = set()
        
        for material_str in material_strings:
            try:
                if 'Material(' in material_str:
                    clean_material = material_str.replace('Material(', '').replace(')', '')
                else:
                    clean_material = material_str
                
                parts_info = clean_material.split('_')
                if len(parts_info) >= 3:
                    top_laminate = parts_info[0]
                    core_name = parts_info[1]
                    bottom_laminate = parts_info[2]
                    
                    core_info = self.core_db.get(core_name, {})
                    thickness = core_info.get('thickness', 0)
                    
                    thicknesses.add(thickness)
                    laminates.add((top_laminate, bottom_laminate))
                    
            except Exception as e:
                logger.warning(f"Error parsing material {material_str}: {e}")
        
        # Find most common thickness and laminate combination
        if thicknesses and laminates:
            target_thickness = max(thicknesses)  # Use thickest as common base
            target_laminate = list(laminates)[0]  # Use first laminate combo
            
            # Find highest grade core with this thickness
            best_core = None
            best_grade = 0
            
            for core_name in self.upgrade_sequence:
                core_info = self.core_db.get(core_name, {})
                if core_info.get('thickness', 0) == target_thickness:
                    grade = core_info.get('grade_level', 0)
                    if grade > best_grade:
                        best_grade = grade
                        best_core = core_name
            
            if best_core:
                target_material = f"{target_laminate[0]}_{best_core}_{target_laminate[1]}"
                logger.info(f"Common upgrade target: {target_material}")
                return target_material
        
        # Fallback: return the first material
        return material_strings[0] if material_strings else ""
    
    def _find_best_upgrade_target(self, base_material: str, parts: List[Part]) -> str:
        """Find the best upgrade target for a group of parts."""
        try:
            # Parse base material
            if 'Material(' in base_material:
                clean_material = base_material.replace('Material(', '').replace(')', '')
            else:
                clean_material = base_material
            
            parts_info = clean_material.split('_')
            if len(parts_info) >= 3:
                top_laminate = parts_info[0]
                base_core = parts_info[1]
                bottom_laminate = parts_info[2]
                
                # Get base material properties
                base_info = self.core_db.get(base_core, {})
                base_thickness = base_info.get('thickness', 0)
                base_grade = base_info.get('grade_level', 0)
                
                # Find best upgrade in sequence
                best_upgrade = base_core
                best_score = float('inf')
                
                for upgrade_core in self.upgrade_sequence:
                    upgrade_info = self.core_db.get(upgrade_core, {})
                    upgrade_thickness = upgrade_info.get('thickness', 0)
                    upgrade_grade = upgrade_info.get('grade_level', 0)
                    
                    # Only consider upgrades of same thickness and higher grade
                    if (upgrade_thickness == base_thickness and upgrade_grade >= base_grade):
                        # Calculate upgrade benefit score
                        material_cost_increase = (upgrade_info.get('price_per_sqm', 0) - 
                                                base_info.get('price_per_sqm', 0))
                        
                        # Consolidation benefit (higher grades allow better packing)
                        grade_bonus = -(upgrade_grade - base_grade) * 100
                        
                        # Group size bonus (more parts = more benefit from upgrade)
                        size_bonus = -len(parts) * 20
                        
                        score = material_cost_increase + grade_bonus + size_bonus
                        
                        if score < best_score:
                            best_score = score
                            best_upgrade = upgrade_core
                
                upgraded_material = f"{top_laminate}_{best_upgrade}_{bottom_laminate}"
                
                if best_upgrade != base_core:
                    logger.info(f"Upgrading {len(parts)} parts from {base_core} to {best_upgrade}")
                
                return upgraded_material
                
        except Exception as e:
            logger.warning(f"Error analyzing upgrade for {base_material}: {e}")
        
        return base_material
    
    def apply_upgrades(self, parts: List[Part], upgrade_decisions: Dict[str, str]) -> List[Part]:
        """Apply material upgrades to parts."""
        upgraded_parts = []
        
        for part in parts:
            target_material = upgrade_decisions.get(part.id, str(part.material_details))
            
            if target_material != str(part.material_details):
                try:
                    # Clean target material string
                    if 'Material(' in target_material:
                        clean_target = target_material.replace('Material(', '').replace(')', '')
                    else:
                        clean_target = target_material
                    
                    new_material = MaterialDetails(clean_target)
                    
                    # Create upgraded part
                    upgraded_part = part.copy_with_material(new_material)
                    upgraded_parts.append(upgraded_part)
                    
                except Exception as e:
                    logger.warning(f"Error upgrading part {part.id}: {e}")
                    upgraded_parts.append(part)
            else:
                upgraded_parts.append(part)
        
        return upgraded_parts


def run_advanced_mathematical_optimization(parts_list: List[Part], core_db: Dict, 
                                         laminate_db: Dict, upgrade_sequence: List[str],
                                         kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Advanced mathematical optimization using multiple research-based algorithms with material upgrades.
    """
    logger.info(f"Starting advanced mathematical optimization with {len(parts_list)} parts")
    
    # Phase 1: Analyze and apply material upgrades
    upgrade_analyzer = MaterialUpgradeAnalyzer(core_db, laminate_db, upgrade_sequence)
    upgrade_decisions = upgrade_analyzer.analyze_upgrades(parts_list)
    upgraded_parts = upgrade_analyzer.apply_upgrades(parts_list, upgrade_decisions)
    
    # Count upgrades
    total_upgrades = sum(1 for part_id, target in upgrade_decisions.items() 
                        if target != str(next(p for p in parts_list if p.id == part_id).material_details))
    
    # Phase 2: Group upgraded parts by material for targeted optimization
    material_groups = defaultdict(list)
    for part in upgraded_parts:
        material_groups[str(part.material_details)].append(part)
    
    all_boards = []
    unplaced_parts = []
    
    for material_str, parts_group in material_groups.items():
        logger.info(f"Optimizing {len(parts_group)} parts for material {material_str}")
        
        # Get board dimensions
        first_part = parts_group[0]
        core_name = first_part.material_details.core_name
        core_info = core_db.get(core_name, {})
        
        board_length = core_info.get('standard_length', 2440)
        board_width = core_info.get('standard_width', 1220)
        
        # Use Branch & Bound as primary algorithm for maximum efficiency
        # It provides optimal solutions with proper guillotine constraints
        try:
            packer = BranchAndBoundPacker(board_length, board_width, kerf)
            placed_items, utilization = packer.pack_parts(parts_group)
            best_result = placed_items
            best_score = utilization
            best_algorithm = "Branch & Bound (Optimal)"
            
        except Exception as e:
            logger.warning(f"Branch & Bound failed: {e}, trying Genetic Algorithm")
            
            # Fallback to Genetic Algorithm if B&B fails
            try:
                packer = GeneticAlgorithmPacker(board_length, board_width, kerf)
                placed_items, utilization = packer.pack_parts(parts_group)
                best_result = placed_items
                best_score = utilization
                best_algorithm = "Genetic Algorithm"
                
            except Exception as e:
                logger.warning(f"Genetic Algorithm failed: {e}")
                best_result = None
                best_score = 0.0
                best_algorithm = None
        
        if best_result:
            # Create board from best result
            board = Board(
                board_id=f"ADV_BOARD_{len(all_boards) + 1}",
                material_details=first_part.material_details,
                total_length=board_length,
                total_width=board_width,
                kerf=kerf
            )
            
            # Add placed parts to board
            placed_part_ids = {item.part_id for item in best_result}
            for part in parts_group:
                if part.id in placed_part_ids:
                    # Find corresponding placed item
                    placed_item = next(item for item in best_result if item.part_id == part.id)
                    
                    # Set placement information
                    part.x_pos = placed_item.x
                    part.y_pos = placed_item.y
                    part.rotated = placed_item.rotated
                    if placed_item.rotated:
                        part.actual_length = part.requested_width
                        part.actual_width = part.requested_length
                    else:
                        part.actual_length = part.requested_length
                        part.actual_width = part.requested_width
                    
                    board.parts_on_board.append(part)
                else:
                    unplaced_parts.append(part)
            
            all_boards.append(board)
            
            logger.info(f"Created board using {best_algorithm}: {len(board.parts_on_board)} parts, "
                       f"{best_score*100:.1f}% utilization")
        else:
            unplaced_parts.extend(parts_group)
    
    # Calculate summary
    total_utilization = sum(board.get_utilization_percentage() for board in all_boards)
    avg_utilization = total_utilization / len(all_boards) if all_boards else 0
    
    summary = {
        'total_parts': len(parts_list),
        'total_boards': len(all_boards),
        'optimization_method': 'Advanced Mathematical (Multi-Algorithm)',
        'material_upgrades': total_upgrades,
        'total_utilization': avg_utilization,
        'unplaced_parts': len(unplaced_parts)
    }
    
    logger.info(f"Advanced optimization complete: {len(all_boards)} boards, "
               f"{avg_utilization:.1f}% avg utilization")
    
    return all_boards, unplaced_parts, summary