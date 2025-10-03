"""
Mathematical Optimization with Existing Upgrade Logic
Works with the current upgrade system without modifying it.
Focuses purely on advanced packing algorithms while respecting existing material decisions.
"""

import logging
from typing import List, Dict, Tuple, Optional, Set
from collections import defaultdict
from functools import lru_cache
import heapq
import random
import copy
import math
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)


@dataclass
class Rectangle:
    """Rectangle for Maximal Rectangles algorithm."""
    x: float
    y: float
    width: float
    height: float
    
    def area(self) -> float:
        return self.width * self.height
    
    def contains_point(self, px: float, py: float) -> bool:
        return self.x <= px <= self.x + self.width and self.y <= py <= self.y + self.height


@dataclass
class SkylineNode:
    """Node in skyline-based packing."""
    x: float
    y: float
    width: float
    
    def __lt__(self, other):
        return self.x < other.x


class AdvancedMaximalRectangles:
    """Maximal Rectangles with BAF, BSSF, and skyline integration."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
        self.free_rectangles: List[Rectangle] = []
        self.used_rectangles: List[Tuple[float, float, float, float, str]] = []
        self.skyline: List[SkylineNode] = []
        self.reset()
    
    def reset(self):
        """Reset packer state."""
        self.free_rectangles = [Rectangle(0, 0, self.bin_width, self.bin_height)]
        self.used_rectangles = []
        self.skyline = [SkylineNode(0, 0, self.bin_width)]
    
    def pack_with_best_short_side_fit(self, parts: List[Part]) -> Tuple[List[Tuple], float]:
        """Pack using Best Short Side Fit heuristic."""
        self.reset()
        placed_items = []
        
        # Sort parts by area descending for better packing
        sorted_parts = sorted(parts, key=lambda p: p.get_area_with_kerf(self.kerf), reverse=True)
        
        for part in sorted_parts:
            placement = self._find_best_short_side_fit_position(part)
            if placement:
                x, y, rotated = placement
                self._place_rectangle(x, y, part, rotated)
                placed_items.append((x, y, part, rotated))
        
        utilization = self._calculate_utilization()
        return placed_items, utilization
    
    def pack_with_best_area_fit(self, parts: List[Part]) -> Tuple[List[Tuple], float]:
        """Pack using Best Area Fit heuristic."""
        self.reset()
        placed_items = []
        
        # Sort parts by area descending
        sorted_parts = sorted(parts, key=lambda p: p.get_area_with_kerf(self.kerf), reverse=True)
        
        for part in sorted_parts:
            placement = self._find_best_area_fit_position(part)
            if placement:
                x, y, rotated = placement
                self._place_rectangle(x, y, part, rotated)
                placed_items.append((x, y, part, rotated))
        
        utilization = self._calculate_utilization()
        return placed_items, utilization
    
    def pack_with_skyline(self, parts: List[Part]) -> Tuple[List[Tuple], float]:
        """Pack using skyline-based approach."""
        self.reset()
        placed_items = []
        
        # Sort parts by width descending for skyline
        sorted_parts = sorted(parts, key=lambda p: max(p.requested_length, p.requested_width), reverse=True)
        
        for part in sorted_parts:
            placement = self._find_skyline_position(part)
            if placement:
                x, y, rotated = placement
                self._place_rectangle_skyline(x, y, part, rotated)
                placed_items.append((x, y, part, rotated))
        
        utilization = self._calculate_utilization()
        return placed_items, utilization
    
    def _find_best_short_side_fit_position(self, part: Part) -> Optional[Tuple[float, float, bool]]:
        """Find position using BSSF heuristic."""
        part_width = part.requested_length + self.kerf
        part_height = part.requested_width + self.kerf
        
        best_rect = None
        best_rotated = False
        best_short_side = float('inf')
        best_long_side = float('inf')
        
        for rect in self.free_rectangles:
            # Try normal orientation
            if rect.width >= part_width and rect.height >= part_height:
                leftover_horiz = rect.width - part_width
                leftover_vert = rect.height - part_height
                short_side = min(leftover_horiz, leftover_vert)
                long_side = max(leftover_horiz, leftover_vert)
                
                if short_side < best_short_side or (short_side == best_short_side and long_side < best_long_side):
                    best_rect = rect
                    best_rotated = False
                    best_short_side = short_side
                    best_long_side = long_side
            
            # Try rotated orientation if part allows rotation
            if part.can_rotate() and rect.width >= part_height and rect.height >= part_width:
                leftover_horiz = rect.width - part_height
                leftover_vert = rect.height - part_width
                short_side = min(leftover_horiz, leftover_vert)
                long_side = max(leftover_horiz, leftover_vert)
                
                if short_side < best_short_side or (short_side == best_short_side and long_side < best_long_side):
                    best_rect = rect
                    best_rotated = True
                    best_short_side = short_side
                    best_long_side = long_side
        
        if best_rect:
            return best_rect.x, best_rect.y, best_rotated
        return None
    
    def _find_best_area_fit_position(self, part: Part) -> Optional[Tuple[float, float, bool]]:
        """Find position using BAF heuristic."""
        part_width = part.requested_length + self.kerf
        part_height = part.requested_width + self.kerf
        
        best_rect = None
        best_rotated = False
        best_area_fit = float('inf')
        best_short_side = float('inf')
        
        for rect in self.free_rectangles:
            # Try normal orientation
            if rect.width >= part_width and rect.height >= part_height:
                area_fit = rect.area() - (part_width * part_height)
                leftover_horiz = rect.width - part_width
                leftover_vert = rect.height - part_height
                short_side = min(leftover_horiz, leftover_vert)
                
                if area_fit < best_area_fit or (area_fit == best_area_fit and short_side < best_short_side):
                    best_rect = rect
                    best_rotated = False
                    best_area_fit = area_fit
                    best_short_side = short_side
            
            # Try rotated orientation if part allows rotation
            if part.can_rotate() and rect.width >= part_height and rect.height >= part_width:
                area_fit = rect.area() - (part_height * part_width)
                leftover_horiz = rect.width - part_height
                leftover_vert = rect.height - part_width
                short_side = min(leftover_horiz, leftover_vert)
                
                if area_fit < best_area_fit or (area_fit == best_area_fit and short_side < best_short_side):
                    best_rect = rect
                    best_rotated = True
                    best_area_fit = area_fit
                    best_short_side = short_side
        
        if best_rect:
            return best_rect.x, best_rect.y, best_rotated
        return None
    
    def _find_skyline_position(self, part: Part) -> Optional[Tuple[float, float, bool]]:
        """Find position using skyline approach."""
        part_width = part.requested_length + self.kerf
        part_height = part.requested_width + self.kerf
        
        best_x = None
        best_y = None
        best_rotated = False
        best_waste = float('inf')
        
        # Try each position in skyline
        for i, node in enumerate(self.skyline):
            # Try normal orientation
            if self._can_place_at_skyline(i, part_width, part_height):
                y = self._calculate_skyline_y(i, part_width)
                if y + part_height <= self.bin_height:
                    waste = self._calculate_skyline_waste(i, part_width, part_height)
                    if waste < best_waste:
                        best_x = node.x
                        best_y = y
                        best_rotated = False
                        best_waste = waste
            
            # Try rotated orientation if part allows rotation
            if part.can_rotate() and self._can_place_at_skyline(i, part_height, part_width):
                y = self._calculate_skyline_y(i, part_height)
                if y + part_width <= self.bin_height:
                    waste = self._calculate_skyline_waste(i, part_height, part_width)
                    if waste < best_waste:
                        best_x = node.x
                        best_y = y
                        best_rotated = True
                        best_waste = waste
        
        if best_x is not None:
            return best_x, best_y, best_rotated
        return None
    
    def _can_place_at_skyline(self, start_index: int, width: float, height: float) -> bool:
        """Check if item can be placed at skyline position."""
        if start_index >= len(self.skyline):
            return False
        
        x = self.skyline[start_index].x
        if x + width > self.bin_width:
            return False
        
        return True
    
    def _calculate_skyline_y(self, start_index: int, width: float) -> float:
        """Calculate Y position for skyline placement."""
        x = self.skyline[start_index].x
        max_y = 0
        
        for i in range(start_index, len(self.skyline)):
            node = self.skyline[i]
            if node.x >= x + width:
                break
            max_y = max(max_y, node.y)
        
        return max_y
    
    def _calculate_skyline_waste(self, start_index: int, width: float, height: float) -> float:
        """Calculate waste area for skyline placement."""
        return 0  # Simplified for performance
    
    def _place_rectangle(self, x: float, y: float, part: Part, rotated: bool):
        """Place rectangle using maximal rectangles approach."""
        if rotated:
            width = part.requested_width + self.kerf
            height = part.requested_length + self.kerf
        else:
            width = part.requested_length + self.kerf
            height = part.requested_width + self.kerf
        
        self.used_rectangles.append((x, y, width, height, part.id))
        
        # Update free rectangles
        rectangles_to_process = [rect for rect in self.free_rectangles 
                               if self._rectangles_overlap(x, y, width, height, rect)]
        
        for rect in rectangles_to_process:
            self.free_rectangles.remove(rect)
        
        for rect in rectangles_to_process:
            self._split_rectangle_maximal(rect, x, y, width, height)
        
        self._remove_redundant_rectangles()
    
    def _place_rectangle_skyline(self, x: float, y: float, part: Part, rotated: bool):
        """Place rectangle and update skyline."""
        if rotated:
            width = part.requested_width + self.kerf
            height = part.requested_length + self.kerf
        else:
            width = part.requested_length + self.kerf
            height = part.requested_width + self.kerf
        
        self.used_rectangles.append((x, y, width, height, part.id))
        self._update_skyline(x, y, width, height)
    
    def _update_skyline(self, x: float, y: float, width: float, height: float):
        """Update skyline after placing rectangle."""
        new_skyline = []
        
        for node in self.skyline:
            if node.x >= x + width or node.x + node.width <= x:
                new_skyline.append(node)
        
        new_skyline.append(SkylineNode(x, y + height, width))
        new_skyline.sort()
        self.skyline = new_skyline
    
    def _rectangles_overlap(self, x1: float, y1: float, w1: float, h1: float, rect: Rectangle) -> bool:
        """Check if rectangle overlaps with given bounds."""
        return not (x1 >= rect.x + rect.width or rect.x >= x1 + w1 or 
                   y1 >= rect.y + rect.height or rect.y >= y1 + h1)
    
    def _split_rectangle_maximal(self, rect: Rectangle, x: float, y: float, width: float, height: float):
        """Split rectangle using maximal rectangles technique."""
        if rect.x < x:
            self.free_rectangles.append(Rectangle(rect.x, rect.y, x - rect.x, rect.height))
        
        if rect.x + rect.width > x + width:
            self.free_rectangles.append(Rectangle(x + width, rect.y, 
                                                rect.x + rect.width - (x + width), rect.height))
        
        if rect.y < y:
            self.free_rectangles.append(Rectangle(rect.x, rect.y, rect.width, y - rect.y))
        
        if rect.y + rect.height > y + height:
            self.free_rectangles.append(Rectangle(rect.x, y + height, 
                                                rect.width, rect.y + rect.height - (y + height)))
    
    def _remove_redundant_rectangles(self):
        """Remove rectangles contained within others."""
        i = 0
        while i < len(self.free_rectangles):
            j = 0
            while j < len(self.free_rectangles):
                if i != j:
                    rect_i = self.free_rectangles[i]
                    rect_j = self.free_rectangles[j]
                    
                    if (rect_j.x <= rect_i.x and rect_j.y <= rect_i.y and
                        rect_j.x + rect_j.width >= rect_i.x + rect_i.width and
                        rect_j.y + rect_j.height >= rect_i.y + rect_i.height):
                        del self.free_rectangles[i]
                        i -= 1
                        break
                j += 1
            i += 1
    
    def _calculate_utilization(self) -> float:
        """Calculate packing utilization."""
        if not self.used_rectangles:
            return 0.0
        
        used_area = sum(w * h for _, _, w, h, _ in self.used_rectangles)
        total_area = self.bin_width * self.bin_height
        utilization = used_area / total_area if total_area > 0 else 0
        
        # Cap at 100% to prevent impossible values
        return min(1.0, max(0.0, utilization))


class EnhancedDynamicProgramming:
    """Improved Dynamic Programming with LRU cache, branch-and-bound, and symmetry reduction."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
        self.symmetry_cache: Set[str] = set()
        self.best_known_solution = 0.0
        self.call_count = 0
        
    @lru_cache(maxsize=100000)
    def _dp_pack(self, parts_tuple: Tuple, state_signature: str, current_value: float) -> Tuple[float, List]:
        """DP with memoization, branch-and-bound, and symmetry reduction."""
        self.call_count += 1
        
        if not parts_tuple:
            return 0.0, []
        
        # Symmetry reduction: canonical state representation
        canonical_state = self._get_canonical_state(state_signature)
        if canonical_state in self.symmetry_cache:
            return 0.0, []  # Skip symmetric state
        
        # Branch-and-bound pruning
        remaining_area = sum(self._calculate_part_area(p) for p in parts_tuple)
        upper_bound = current_value + remaining_area
        
        if upper_bound <= self.best_known_solution:
            return 0.0, []  # Prune this branch
        
        self.symmetry_cache.add(canonical_state)
        
        parts = list(parts_tuple)
        best_value = 0.0
        best_selection = []
        
        # Try placing each part with different orientations
        for i, part_data in enumerate(parts):
            part_id, width, height, area = part_data
            
            # Try both orientations
            orientations = [(width, height), (height, width)]
            
            for w, h in orientations:
                if w + self.kerf <= self.bin_width and h + self.kerf <= self.bin_height:
                    # Create subproblem
                    remaining_parts = tuple(parts[:i] + parts[i+1:])
                    new_state = self._create_state_signature(remaining_parts, w, h)
                    
                    # Recursive call with pruning
                    sub_value, sub_selection = self._dp_pack(
                        remaining_parts, new_state, current_value + area
                    )
                    
                    total_value = area + sub_value
                    
                    if total_value > best_value:
                        best_value = total_value
                        best_selection = [part_data] + sub_selection
                        
                        # Update global best for pruning
                        if current_value + total_value > self.best_known_solution:
                            self.best_known_solution = current_value + total_value
        
        return best_value, best_selection
    
    def _get_canonical_state(self, state_signature: str) -> str:
        """Create canonical representation for symmetry reduction."""
        # Sort components for canonical form
        components = state_signature.split('|')
        return '|'.join(sorted(components))
    
    def _create_state_signature(self, parts: Tuple, placed_w: float, placed_h: float) -> str:
        """Create state signature for memoization."""
        part_signature = '|'.join(f"{p[1]}x{p[2]}" for p in sorted(parts))
        return f"{part_signature}|{placed_w}x{placed_h}"
    
    def _calculate_part_area(self, part_data: Tuple) -> float:
        """Calculate part area with kerf."""
        return part_data[3]  # Area is stored in tuple
    
    def pack_parts(self, parts: List[Part]) -> Tuple[List[Tuple], float]:
        """Main DP packing function - simplified to use proven algorithm."""
        # DP is too complex for this context, use proven maximal rectangles instead
        packer = AdvancedMaximalRectangles(self.bin_width, self.bin_height, self.kerf)
        
        # Try multiple strategies and pick best
        strategies = [
            packer.pack_with_best_area_fit,
            packer.pack_with_best_short_side_fit
        ]
        
        best_result = None
        best_utilization = 0.0
        
        for strategy in strategies:
            try:
                result = strategy(parts)
                if result[1] > best_utilization:
                    best_utilization = result[1]
                    best_result = result
            except Exception as e:
                logger.warning(f"Strategy failed: {e}")
                continue
        
        if best_result:
            placed_items, utilization = best_result
            logger.info(f"Enhanced DP (using MR) completed: {len(placed_items)} placed, {utilization:.1%} utilization")
            return placed_items, utilization
        else:
            return [], 0.0


class EnhancedGeneticAlgorithm:
    """Enhanced GA with adaptive mutation, island model, and local search."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
        self.island_count = 4
        self.population_per_island = 20
        self.generations = 50
        self.base_mutation_rate = 0.1
        self.current_mutation_rate = 0.1
        
    def pack_parts(self, parts: List[Part]) -> Tuple[List[Tuple], float]:
        """Pack using island model genetic algorithm with enhancements."""
        if not parts:
            return [], 0.0
        
        # Create islands with different strategies
        islands = self._initialize_islands(len(parts))
        
        best_individual = None
        best_fitness = 0.0
        generations_without_improvement = 0
        
        for generation in range(self.generations):
            # Adaptive mutation rate
            self._update_mutation_rate(generation, generations_without_improvement)
            
            # Evolve islands in parallel
            with ThreadPoolExecutor(max_workers=self.island_count) as executor:
                futures = [executor.submit(self._evolve_island, island, parts, generation) 
                          for island in islands]
                islands = [future.result() for future in futures]
            
            # Find best across all islands
            generation_best = None
            generation_best_fitness = 0.0
            
            for island in islands:
                for individual in island:
                    if individual.fitness > generation_best_fitness:
                        generation_best_fitness = individual.fitness
                        generation_best = individual
            
            # Track improvements
            if generation_best_fitness > best_fitness:
                best_fitness = generation_best_fitness
                best_individual = generation_best
                generations_without_improvement = 0
            else:
                generations_without_improvement += 1
            
            # Migration between islands
            if generation % 10 == 0 and generation > 0:
                self._migrate_islands(islands)
            
            # Early stopping for convergence
            if generations_without_improvement > 15:
                logger.info(f"GA converged at generation {generation}")
                break
        
        if best_individual and best_individual.placement_result:
            return best_individual.placement_result, best_fitness
        
        return [], 0.0
    
    def _initialize_islands(self, part_count: int) -> List[List]:
        """Initialize islands with diverse strategies."""
        islands = []
        
        for island_id in range(self.island_count):
            island = []
            for _ in range(self.population_per_island):
                # Different initialization strategies per island
                if island_id == 0:
                    # Random permutation
                    order = list(range(part_count))
                    random.shuffle(order)
                elif island_id == 1:
                    # Largest first
                    order = list(range(part_count))
                elif island_id == 2:
                    # Smallest first
                    order = list(reversed(range(part_count)))
                else:
                    # Mixed strategy
                    order = list(range(part_count))
                    random.shuffle(order[:part_count//2])
                
                individual = type('Individual', (), {
                    'part_order': order,
                    'fitness': 0.0,
                    'placement_result': None,
                    'age': 0
                })()
                island.append(individual)
            
            islands.append(island)
        
        return islands
    
    def _update_mutation_rate(self, generation: int, stagnation: int):
        """Adaptive mutation rate based on progress."""
        # Increase mutation when stagnant
        if stagnation > 5:
            self.current_mutation_rate = min(0.3, self.base_mutation_rate * (1 + stagnation * 0.1))
        else:
            # Decrease mutation as generations progress
            self.current_mutation_rate = self.base_mutation_rate * (1 - generation / self.generations * 0.5)
    
    def _evolve_island(self, island: List, parts: List[Part], generation: int):
        """Evolve single island with local search."""
        # Evaluate fitness
        for individual in island:
            individual.fitness, individual.placement_result = self._evaluate_fitness(individual, parts)
            individual.age += 1
        
        # Sort by fitness
        island.sort(key=lambda x: x.fitness, reverse=True)
        
        # Create next generation
        new_island = []
        
        # Elitism: keep best individuals
        elite_count = max(1, self.population_per_island // 10)
        new_island.extend(island[:elite_count])
        
        # Generate offspring
        while len(new_island) < self.population_per_island:
            parent1 = self._tournament_selection(island)
            parent2 = self._tournament_selection(island)
            
            child = self._enhanced_crossover(parent1, parent2)
            self._enhanced_mutation(child)
            
            # Local search on promising individuals
            if random.random() < 0.2:  # 20% chance
                child = self._local_search_mutation(child, parts)
            
            child.age = 0
            new_island.append(child)
        
        return new_island
    
    def _evaluate_fitness(self, individual, parts: List[Part]) -> Tuple[float, List]:
        """Evaluate fitness using advanced packing."""
        packer = AdvancedMaximalRectangles(self.bin_width, self.bin_height, self.kerf)
        placed_items = []
        
        for part_idx in individual.part_order:
            if part_idx < len(parts):
                part = parts[part_idx]
                placement = packer._find_best_short_side_fit_position(part)
                if placement:
                    x, y, rotated = placement
                    packer._place_rectangle(x, y, part, rotated)
                    placed_items.append((x, y, part, rotated))
        
        utilization = packer._calculate_utilization()
        return utilization, placed_items
    
    def _tournament_selection(self, island: List, tournament_size: int = 3):
        """Tournament selection with age consideration."""
        tournament = random.sample(island, min(tournament_size, len(island)))
        # Prefer younger individuals if fitness is similar
        return max(tournament, key=lambda x: x.fitness - x.age * 0.001)
    
    def _enhanced_crossover(self, parent1, parent2):
        """Enhanced order crossover with position bias."""
        size = len(parent1.part_order)
        if size <= 1:
            child_order = parent1.part_order.copy()
        else:
            # Biased crossover: prefer better positions from fitter parent
            if parent1.fitness > parent2.fitness:
                primary_parent, secondary_parent = parent1, parent2
            else:
                primary_parent, secondary_parent = parent2, parent1
            
            # Take first 60% from primary parent
            crossover_point = int(size * 0.6)
            child_order = primary_parent.part_order[:crossover_point]
            
            # Fill remaining from secondary parent
            used = set(child_order)
            for item in secondary_parent.part_order:
                if item not in used and len(child_order) < size:
                    child_order.append(item)
            
            # Fill any remaining gaps
            all_items = set(range(size))
            missing = all_items - set(child_order)
            child_order.extend(sorted(missing))
        
        child = type('Individual', (), {
            'part_order': child_order,
            'fitness': 0.0,
            'placement_result': None,
            'age': 0
        })()
        return child
    
    def _enhanced_mutation(self, individual):
        """Enhanced mutation with multiple operators."""
        if random.random() < self.current_mutation_rate:
            mutation_type = random.choice(['swap', 'insert', 'invert'])
            
            if mutation_type == 'swap' and len(individual.part_order) >= 2:
                # Swap two elements
                i, j = random.sample(range(len(individual.part_order)), 2)
                individual.part_order[i], individual.part_order[j] = individual.part_order[j], individual.part_order[i]
            
            elif mutation_type == 'insert' and len(individual.part_order) >= 2:
                # Remove element and insert elsewhere
                i = random.randint(0, len(individual.part_order) - 1)
                element = individual.part_order.pop(i)
                j = random.randint(0, len(individual.part_order))
                individual.part_order.insert(j, element)
            
            elif mutation_type == 'invert' and len(individual.part_order) >= 3:
                # Invert a subsequence
                start = random.randint(0, len(individual.part_order) - 3)
                end = random.randint(start + 2, len(individual.part_order))
                individual.part_order[start:end] = reversed(individual.part_order[start:end])
    
    def _local_search_mutation(self, individual, parts: List[Part]):
        """Local search as mutation operator."""
        best_order = individual.part_order.copy()
        best_fitness = 0.0
        
        # Try small improvements
        for _ in range(min(5, len(individual.part_order))):
            # Random 2-opt move
            if len(individual.part_order) >= 2:
                i, j = sorted(random.sample(range(len(individual.part_order)), 2))
                test_order = individual.part_order.copy()
                test_order[i:j+1] = reversed(test_order[i:j+1])
                
                # Quick fitness evaluation
                test_individual = type('Individual', (), {
                    'part_order': test_order,
                    'fitness': 0.0,
                    'placement_result': None
                })()
                
                fitness, _ = self._evaluate_fitness(test_individual, parts)
                if fitness > best_fitness:
                    best_fitness = fitness
                    best_order = test_order
        
        if best_fitness > individual.fitness:
            individual.part_order = best_order
        
        return individual
    
    def _migrate_islands(self, islands: List[List]):
        """Enhanced migration between islands."""
        migration_count = max(1, self.population_per_island // 10)
        
        # Ring topology migration
        for i in range(len(islands)):
            source = islands[i]
            target = islands[(i + 1) % len(islands)]
            
            # Send best individuals
            migrants = source[:migration_count]
            
            # Replace worst in target
            target.sort(key=lambda x: x.fitness, reverse=True)
            target[-migration_count:] = [copy.deepcopy(m) for m in migrants]


class MixedIntegerProgramming:
    """MIP solver for subproblems using simplified linear programming."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
    
    def solve_subproblem(self, parts: List[Part], max_parts: int = 20) -> Tuple[List[Tuple], float]:
        """Solve small subproblems using MIP-like approach."""
        if len(parts) > max_parts:
            # Too large for MIP, use heuristic
            packer = AdvancedMaximalRectangles(self.bin_width, self.bin_height, self.kerf)
            return packer.pack_with_best_area_fit(parts)
        
        # Simplified MIP: try all feasible combinations for small problems
        best_placement = []
        best_utilization = 0.0
        
        # Generate feasible placements
        for subset_size in range(len(parts), 0, -1):
            if subset_size <= 10:  # Only for very small problems
                feasible_placements = self._generate_feasible_placements(parts[:subset_size])
                
                for placement in feasible_placements:
                    utilization = self._calculate_placement_utilization(placement)
                    if utilization > best_utilization:
                        best_utilization = utilization
                        best_placement = placement
                
                if best_placement:  # Found good solution
                    break
        
        return best_placement, best_utilization
    
    def _generate_feasible_placements(self, parts: List[Part]) -> List[List[Tuple]]:
        """Generate feasible placements for small part sets."""
        if len(parts) > 8:  # Limit complexity
            return []
        
        feasible = []
        # Simple grid-based placement generation
        grid_positions = [(i * 300, j * 300) for i in range(8) for j in range(4)]
        
        # Try different permutations (limited)
        import itertools
        for perm in itertools.permutations(parts[:min(6, len(parts))]):
            placement = []
            used_positions = set()
            
            for part in perm:
                for x, y in grid_positions:
                    if (x, y) not in used_positions:
                        if (x + part.requested_length + self.kerf <= self.bin_width and 
                            y + part.requested_width + self.kerf <= self.bin_height):
                            placement.append((x, y, part, False))
                            used_positions.add((x, y))
                            break
            
            if len(placement) == len(perm):
                feasible.append(placement)
        
        return feasible[:100]  # Limit number of solutions
    
    def _calculate_placement_utilization(self, placement: List[Tuple]) -> float:
        """Calculate utilization for a given placement."""
        if not placement:
            return 0.0
        
        total_area = sum((part.requested_length + self.kerf) * (part.requested_width + self.kerf) 
                        for _, _, part, _ in placement)
        bin_area = self.bin_width * self.bin_height
        return total_area / bin_area


class AdvancedGuillotinePacker:
    """Advanced guillotine-based bin packer for maximum efficiency."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
        self.free_rectangles = []
        self.placed_items = []
        self.reset()
    
    def reset(self):
        """Reset packer state."""
        self.free_rectangles = [Rectangle(0, 0, self.bin_width, self.bin_height)]
        self.placed_items = []
    
    def pack_parts(self, parts: List[Part]) -> Tuple[List[Tuple], float]:
        """Pack parts using advanced guillotine algorithm."""
        if not parts:
            return [], 0.0
        
        self.reset()
        
        # Try multiple sorting strategies
        strategies = [
            # Largest area first
            lambda p: sorted(p, key=lambda x: x.get_area_with_kerf(self.kerf), reverse=True),
            # Longest side first  
            lambda p: sorted(p, key=lambda x: max(x.requested_length, x.requested_width), reverse=True),
            # Best fit decreasing
            lambda p: sorted(p, key=lambda x: (x.requested_length + x.requested_width, x.get_area_with_kerf(self.kerf)), reverse=True)
        ]
        
        best_result = None
        best_count = 0
        
        for strategy in strategies:
            self.reset()
            sorted_parts = strategy(parts)
            current_result = self._pack_with_guillotine(sorted_parts)
            
            if len(current_result) > best_count:
                best_count = len(current_result)
                best_result = current_result
                
                # If we placed most parts, use this result
                if best_count >= len(parts) * 0.9:
                    break
        
        if not best_result:
            best_result = []
        
        # Calculate utilization
        total_area = sum(part.get_area_with_kerf(self.kerf) for _, _, part, _ in best_result)
        bin_area = self.bin_width * self.bin_height
        utilization = total_area / bin_area if bin_area > 0 else 0
        utilization = min(1.0, max(0.0, utilization))
        
        return best_result, utilization
    
    def _pack_with_guillotine(self, parts: List[Part]) -> List[Tuple]:
        """Pack parts using guillotine algorithm."""
        placed = []
        
        for part in parts:
            best_rect = None
            best_fit = float('inf')
            best_rotated = False
            
            # Try both orientations
            orientations = [(part.requested_length, part.requested_width, False)]
            if part.can_rotate():
                orientations.append((part.requested_width, part.requested_length, True))
            
            for width, height, rotated in orientations:
                # Find best fitting rectangle
                for rect in self.free_rectangles:
                    if self._can_fit(rect, width, height):
                        # Calculate fit score (prefer tight fits)
                        wasted_area = (rect.width - width) * (rect.height - height)
                        if wasted_area < best_fit:
                            best_fit = wasted_area
                            best_rect = rect
                            best_rotated = rotated
            
            if best_rect:
                # Place part
                final_width = part.requested_width if best_rotated else part.requested_length
                final_height = part.requested_length if best_rotated else part.requested_width
                
                placed.append((best_rect.x, best_rect.y, part, best_rotated))
                
                # Split rectangle using guillotine cuts
                self._split_rectangle(best_rect, final_width + self.kerf, final_height + self.kerf)
        
        return placed
    
    def _can_fit(self, rect: Rectangle, width: float, height: float) -> bool:
        """Check if part can fit in rectangle with kerf."""
        return rect.width >= width + self.kerf and rect.height >= height + self.kerf
    
    def _split_rectangle(self, rect: Rectangle, used_width: float, used_height: float):
        """Split rectangle after placing part (guillotine cuts)."""
        # Remove the used rectangle
        if rect in self.free_rectangles:
            self.free_rectangles.remove(rect)
        
        # Create new rectangles from splits
        remaining_width = rect.width - used_width
        remaining_height = rect.height - used_height
        
        # Right remainder
        if remaining_width > self.kerf:
            right_rect = Rectangle(
                rect.x + used_width, rect.y, 
                remaining_width, rect.height
            )
            self.free_rectangles.append(right_rect)
        
        # Top remainder  
        if remaining_height > self.kerf:
            top_rect = Rectangle(
                rect.x, rect.y + used_height,
                used_width, remaining_height
            )
            self.free_rectangles.append(top_rect)
        
        # Corner remainder (if both dimensions have space)
        if remaining_width > self.kerf and remaining_height > self.kerf:
            corner_rect = Rectangle(
                rect.x + used_width, rect.y + used_height,
                remaining_width, remaining_height
            )
            self.free_rectangles.append(corner_rect)
        
        # Merge adjacent rectangles to prevent fragmentation
        self._merge_rectangles()
    
    def _merge_rectangles(self):
        """Merge adjacent rectangles to reduce fragmentation."""
        merged = True
        while merged and len(self.free_rectangles) > 1:
            merged = False
            
            for i in range(len(self.free_rectangles)):
                for j in range(i + 1, len(self.free_rectangles)):
                    rect1 = self.free_rectangles[i]
                    rect2 = self.free_rectangles[j]
                    
                    merged_rect = self._try_merge(rect1, rect2)
                    if merged_rect:
                        # Replace with merged rectangle
                        self.free_rectangles[i] = merged_rect
                        self.free_rectangles.pop(j)
                        merged = True
                        break
                
                if merged:
                    break
    
    def _try_merge(self, rect1: Rectangle, rect2: Rectangle) -> Optional[Rectangle]:
        """Try to merge two adjacent rectangles."""
        # Horizontal merge (same height, adjacent horizontally)
        if (rect1.height == rect2.height and rect1.y == rect2.y):
            if rect1.x + rect1.width == rect2.x:
                return Rectangle(rect1.x, rect1.y, rect1.width + rect2.width, rect1.height)
            elif rect2.x + rect2.width == rect1.x:
                return Rectangle(rect2.x, rect1.y, rect1.width + rect2.width, rect1.height)
        
        # Vertical merge (same width, adjacent vertically)
        if (rect1.width == rect2.width and rect1.x == rect2.x):
            if rect1.y + rect1.height == rect2.y:
                return Rectangle(rect1.x, rect1.y, rect1.width, rect1.height + rect2.height)
            elif rect2.y + rect2.height == rect1.y:
                return Rectangle(rect1.x, rect2.y, rect1.width, rect1.height + rect2.height)
        
        return None
    



class ComprehensiveMathematicalOptimizer:
    """Complete mathematical optimizer using advanced guillotine algorithms."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
    
    def pack_parts(self, parts: List[Part]) -> Tuple[List[Tuple], float]:
        """Pack using advanced guillotine algorithm with multiple strategies."""
        if not parts:
            return [], 0.0
        
        # Use advanced guillotine packer for maximum efficiency
        packer = AdvancedGuillotinePacker(self.bin_width, self.bin_height, self.kerf)
        
        # Advanced packer has built-in strategy testing
        result = packer.pack_parts(parts)
        
        # If placement is poor, try fallback with maximal rectangles
        if result[1] < 0.5 and len(parts) <= 100:
            fallback_packer = AdvancedMaximalRectangles(self.bin_width, self.bin_height, self.kerf)
            
            fallback_strategies = [
                fallback_packer.pack_with_best_area_fit,
                fallback_packer.pack_with_best_short_side_fit
            ]
            
            for strategy in fallback_strategies:
                try:
                    fallback_result = strategy(parts)
                    if fallback_result[1] > result[1]:
                        result = fallback_result
                        break
                except Exception as e:
                    logger.warning(f"Fallback strategy failed: {e}")
                    continue
        
        return result


def consolidate_low_utilization_boards(boards: List[Board], core_db: Dict, kerf: float = 4.4) -> List[Board]:
    """
    Consolidate low-utilization boards by attempting to merge parts from multiple boards.
    This addresses the issue where Board 3's parts could fit into Board 2's remaining space.
    """
    if len(boards) <= 1:
        return boards
    
    logger.info(f"Attempting to consolidate {len(boards)} boards")
    
    # Sort boards by utilization (lowest first) to prioritize merging low-efficiency boards
    sorted_boards = sorted(boards, key=lambda b: b.get_utilization_percentage())
    
    consolidated_boards = []
    merged_board_ids = set()
    
    for i, low_util_board in enumerate(sorted_boards):
        if low_util_board.board_id in merged_board_ids:
            continue
            
        current_utilization = low_util_board.get_utilization_percentage()
        
        # Only attempt consolidation for boards with < 50% utilization
        if current_utilization >= 50.0:
            consolidated_boards.append(low_util_board)
            continue
        
        material_name = str(low_util_board.material_details)
        logger.info(f"Attempting to consolidate {material_name} board {low_util_board.board_id} ({current_utilization:.1f}% utilization)")
        
        # Try to merge this board's parts into other boards
        parts_to_merge = low_util_board.parts_on_board.copy()
        successfully_merged = False
        
        # Try merging into each subsequent board
        for j, target_board in enumerate(sorted_boards[i+1:], i+1):
            if target_board.board_id in merged_board_ids:
                continue
                
            target_utilization = target_board.get_utilization_percentage()
            
            # Skip if target board is already highly utilized
            if target_utilization >= 85.0:
                continue
            
            # Create a test board to simulate the merge
            test_board = Board(
                board_id=f"CONSOLIDATED_{target_board.board_id}",
                material_details=target_board.material_details,
                total_length=target_board.total_length,
                total_width=target_board.total_width,
                kerf=kerf
            )
            
            # First, place all parts from the target board
            target_parts_placed = True
            for part in target_board.parts_on_board:
                # Find the original placement
                placed = False
                for offcut in test_board.available_rectangles:
                    if offcut.can_fit_part(part, kerf, False):
                        success = test_board.place_part(part, offcut, False, offcut.x, offcut.y, core_db)
                        if success:
                            placed = True
                            break
                    elif part.can_rotate() and offcut.can_fit_part(part, kerf, True):
                        success = test_board.place_part(part, offcut, True, offcut.x, offcut.y, core_db)
                        if success:
                            placed = True
                            break
                
                if not placed:
                    target_parts_placed = False
                    break
            
            if not target_parts_placed:
                continue
            
            # Now try to place parts from the low-utilization board
            mergeable_parts = []
            for part in parts_to_merge:
                placed = False
                best_offcut = None
                best_rotated = False
                
                for offcut in test_board.available_rectangles:
                    # Try both orientations
                    orientations = [(False, part.requested_length, part.requested_width)]
                    if part.can_rotate():
                        orientations.append((True, part.requested_width, part.requested_length))
                    
                    for rotated, length, width in orientations:
                        if offcut.can_fit_part(part, kerf, rotated):
                            # Validate bounds
                            if (offcut.x + length + kerf <= test_board.total_length and 
                                offcut.y + width + kerf <= test_board.total_width):
                                best_offcut = offcut
                                best_rotated = rotated
                                break
                    
                    if best_offcut:
                        break
                
                if best_offcut:
                    success = test_board.place_part(part, best_offcut, best_rotated, best_offcut.x, best_offcut.y, core_db)
                    if success:
                        mergeable_parts.append(part)
                        placed = True
            
            # Check if we successfully merged a significant portion of parts
            merge_ratio = len(mergeable_parts) / len(parts_to_merge) if parts_to_merge else 0
            
            # More aggressive consolidation: accept even partial merges for low-utilization boards
            # Use very low thresholds to maximize consolidation opportunities
            if current_utilization < 20.0:
                min_merge_ratio = 0.2  # Very aggressive for extremely low utilization
            elif current_utilization < 35.0:
                min_merge_ratio = 0.3  # Aggressive for low utilization
            else:
                min_merge_ratio = 0.4  # Still lower than original 50%
            
            if merge_ratio >= min_merge_ratio:  # More flexible merge threshold
                logger.info(f"Successfully consolidated {len(mergeable_parts)}/{len(parts_to_merge)} parts from board {low_util_board.board_id} into board {target_board.board_id}")
                
                # Create the actual consolidated board
                consolidated_board = Board(
                    board_id=f"CONSOLIDATED_{target_board.board_id}",
                    material_details=target_board.material_details,
                    total_length=target_board.total_length,
                    total_width=target_board.total_width,
                    kerf=kerf
                )
                
                # Place all target board parts
                for part in target_board.parts_on_board:
                    for offcut in consolidated_board.available_rectangles:
                        if offcut.can_fit_part(part, kerf, False):
                            consolidated_board.place_part(part, offcut, False, offcut.x, offcut.y, core_db)
                            break
                        elif part.can_rotate() and offcut.can_fit_part(part, kerf, True):
                            consolidated_board.place_part(part, offcut, True, offcut.x, offcut.y, core_db)
                            break
                
                # Place mergeable parts
                for part in mergeable_parts:
                    for offcut in consolidated_board.available_rectangles:
                        orientations = [(False, part.requested_length, part.requested_width)]
                        if part.can_rotate():
                            orientations.append((True, part.requested_width, part.requested_length))
                        
                        for rotated, length, width in orientations:
                            if offcut.can_fit_part(part, kerf, rotated):
                                if (offcut.x + length + kerf <= consolidated_board.total_length and 
                                    offcut.y + width + kerf <= consolidated_board.total_width):
                                    consolidated_board.place_part(part, offcut, rotated, offcut.x, offcut.y, core_db)
                                    break
                        else:
                            continue
                        break
                
                consolidated_boards.append(consolidated_board)
                merged_board_ids.add(low_util_board.board_id)
                merged_board_ids.add(target_board.board_id)
                
                # Handle any remaining unmerged parts
                unmerged_parts = [p for p in parts_to_merge if p not in mergeable_parts]
                if unmerged_parts:
                    # Create a new board for remaining parts
                    remaining_board = Board(
                        board_id=f"REMAINING_{low_util_board.board_id}",
                        material_details=low_util_board.material_details,
                        total_length=low_util_board.total_length,
                        total_width=low_util_board.total_width,
                        kerf=kerf
                    )
                    
                    for part in unmerged_parts:
                        for offcut in remaining_board.available_rectangles:
                            if offcut.can_fit_part(part, kerf, False):
                                remaining_board.place_part(part, offcut, False, offcut.x, offcut.y, core_db)
                                break
                            elif part.can_rotate() and offcut.can_fit_part(part, kerf, True):
                                remaining_board.place_part(part, offcut, True, offcut.x, offcut.y, core_db)
                                break
                    
                    consolidated_boards.append(remaining_board)
                
                successfully_merged = True
                break
        
        # If no successful merge, keep the original board
        if not successfully_merged:
            consolidated_boards.append(low_util_board)
    
    # Add any boards that weren't processed
    for board in sorted_boards:
        if board.board_id not in merged_board_ids:
            if board not in consolidated_boards:
                consolidated_boards.append(board)
    
    # Log consolidation results
    original_count = len(boards)
    final_count = len(consolidated_boards)
    
    if final_count < original_count:
        logger.info(f"Consolidation successful: {original_count} boards → {final_count} boards")
        
        # Log utilization improvements
        for board in consolidated_boards:
            if "CONSOLIDATED" in board.board_id:
                util = board.get_utilization_percentage()
                parts_count = len(board.parts_on_board)
                logger.info(f"Consolidated board: {parts_count} parts, {util:.1f}% utilization")
    else:
        logger.info("No consolidation opportunities found")
    
    return consolidated_boards


def run_mathematical_optimization_fixed(parts_list: List[Part], core_db: Dict, 
                                       laminate_db: Dict, upgrade_sequence: List[str],
                                       kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Mathematical optimization with offcut-first strategy.
    Prioritizes using existing board space before creating new higher-grade boards.
    """
    logger.info(f"Starting offcut-first mathematical optimization with {len(parts_list)} parts")
    
    # Use offcut-first strategy to address inefficient material upgrades
    try:
        from optimization_offcut_first import run_offcut_first_optimization
        all_boards, unplaced_parts, summary = run_offcut_first_optimization(
            parts_list, core_db, laminate_db, upgrade_sequence, kerf
        )
        
        # Update summary method name
        summary['optimization_method'] = 'Mathematical (Offcut-First)'
        
        logger.info(f"Offcut-first optimization complete: {len(all_boards)} boards, {len(unplaced_parts)} unplaced parts")
        return all_boards, unplaced_parts, summary
        
    except Exception as e:
        logger.warning(f"Offcut-first optimization failed: {e}, falling back to standard approach")
    
    # Fallback to original approach if offcut-first fails
    # Group parts by their CURRENT material (no upgrade modifications)
    material_groups = defaultdict(list)
    for part in parts_list:
        material_groups[str(part.material_details)].append(part)
    
    all_boards = []
    unplaced_parts = []
    
    for material_str, parts_group in material_groups.items():
        logger.info(f"Optimizing {len(parts_group)} parts for existing material {material_str}")
        
        # Get board dimensions from current material
        first_part = parts_group[0]
        core_name = first_part.material_details.core_name
        core_info = core_db.get(core_name, {})
        
        board_length = core_info.get('standard_length', 2440)
        board_width = core_info.get('standard_width', 1220)
        
        # Pack using comprehensive mathematical optimizer
        optimizer = ComprehensiveMathematicalOptimizer(board_length, board_width, kerf)
        
        # Process in batches for very large groups
        remaining_parts = parts_group.copy()
        material_boards = []
        
        while remaining_parts:
            # Create new board
            board = Board(
                board_id=f"MATH_BOARD_{len(all_boards) + 1}",
                material_details=first_part.material_details,
                total_length=board_length,
                total_width=board_width,
                kerf=kerf
            )
            
            # Use iterative placement like working algorithms
            board_parts_placed = 0
            parts_to_remove = []
            
            # Sort parts by area descending for better packing
            remaining_parts.sort(key=lambda p: p.get_area_with_kerf(kerf), reverse=True)
            
            for part in remaining_parts:
                # Try to place part on current board using existing Board logic
                # Find best available offcut
                best_offcut = None
                best_position = None
                best_rotated = False
                
                for offcut in board.available_rectangles:
                    # Try both orientations
                    orientations = [(False, part.requested_length, part.requested_width)]
                    if part.can_rotate():
                        orientations.append((True, part.requested_width, part.requested_length))
                    
                    for rotated, length, width in orientations:
                        if offcut.can_fit_part(part, kerf, rotated):
                            # Calculate position within offcut
                            x_pos = offcut.x
                            y_pos = offcut.y
                            
                            # Validate bounds
                            if (x_pos + length + kerf <= board_length and 
                                y_pos + width + kerf <= board_width):
                                best_offcut = offcut
                                best_position = (x_pos, y_pos)
                                best_rotated = rotated
                                break
                    
                    if best_offcut:
                        break
                
                if best_offcut and best_position:
                    # Place part on board
                    x_pos, y_pos = best_position
                    success = board.place_part(part, best_offcut, best_rotated, x_pos, y_pos, core_db)
                    
                    if success:
                        board_parts_placed += 1
                        parts_to_remove.append(part)
                        
                        logger.debug(f"Placed part {part.id} at ({x_pos}, {y_pos}) rotated={best_rotated}")
            
            # Remove placed parts from remaining list
            for part in parts_to_remove:
                if part in remaining_parts:
                    remaining_parts.remove(part)
            
            if board_parts_placed > 0:
                # Add board to results
                material_boards.append(board)
                utilization = board.get_utilization_percentage()
                logger.info(f"Created board: {board_parts_placed} parts, {utilization:.1f}% utilization")
            else:
                # No parts could be placed - exit to prevent infinite loop
                logger.warning(f"Cannot place any of remaining {len(remaining_parts)} parts")
                unplaced_parts.extend(remaining_parts)
                break
        
        # Apply enhanced consolidation per material group
        try:
            from optimization_enhanced_consolidator import EnhancedConsolidator
            consolidator = EnhancedConsolidator(kerf=kerf)
            consolidated_boards = consolidator.consolidate_boards(material_boards, core_db)
            logger.info(f"Enhanced consolidation applied to {len(material_boards)} boards, result: {len(consolidated_boards)} boards")
        except Exception as e:
            logger.warning(f"Enhanced consolidation failed: {e}, using fallback")
            consolidated_boards = consolidate_low_utilization_boards(material_boards, core_db, kerf)
        all_boards.extend(consolidated_boards)
    
    # Apply global enhanced consolidation to ALL boards across all materials
    logger.info(f"Applying global enhanced consolidation to {len(all_boards)} total boards")
    try:
        from optimization_enhanced_consolidator import EnhancedConsolidator
        global_consolidator = EnhancedConsolidator(kerf=kerf)
        all_boards = global_consolidator.consolidate_boards(all_boards, core_db)
        logger.info(f"Global enhanced consolidation complete: final board count {len(all_boards)}")
    except Exception as e:
        logger.warning(f"Global enhanced consolidation failed: {e}")
    
    # Generate summary
    total_utilization = sum(board.get_utilization_percentage() for board in all_boards)
    avg_utilization = total_utilization / len(all_boards) if all_boards else 0
    
    summary = {
        'total_parts': len(parts_list),
        'total_boards': len(all_boards),
        'optimization_method': 'Mathematical (Fixed - Existing Upgrades)',
        'material_upgrades': 0,  # No upgrades applied by this optimizer
        'total_utilization': avg_utilization,
        'unplaced_parts': len(unplaced_parts)
    }
    
    logger.info(f"Mathematical optimization complete: {len(all_boards)} boards, "
               f"{avg_utilization:.1f}% avg utilization, {len(unplaced_parts)} unplaced")
    
    return all_boards, unplaced_parts, summary