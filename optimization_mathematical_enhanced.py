"""
Enhanced Mathematical Optimization with Material Upgrades and Advanced Algorithms
Implements Maximal Rectangles, Best Fit heuristics, and material consolidation logic.
"""

import logging
from typing import List, Dict, Tuple, Optional, Set
from collections import defaultdict
import heapq
from functools import lru_cache
from data_models import MaterialDetails, Part, Offcut, Board

logger = logging.getLogger(__name__)


class MaximalRectangle:
    """Represents a maximal rectangle in the free space."""
    
    def __init__(self, x: float, y: float, width: float, height: float):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
    
    def area(self) -> float:
        return self.width * self.height
    
    def can_fit(self, width: float, height: float) -> bool:
        return self.width >= width and self.height >= height
    
    def short_side_fit(self, width: float, height: float) -> float:
        """Calculate short side fit score (lower is better)."""
        if not self.can_fit(width, height):
            return float('inf')
        leftover_horiz = self.width - width
        leftover_vert = self.height - height
        return min(leftover_horiz, leftover_vert)
    
    def area_fit(self, width: float, height: float) -> float:
        """Calculate area fit score (lower is better)."""
        if not self.can_fit(width, height):
            return float('inf')
        return self.area() - (width * height)


class MaterialUpgrader:
    """Handles material upgrade decisions with cost optimization."""
    
    def __init__(self, core_db: Dict, laminate_db: Dict, upgrade_sequence: List[str]):
        self.core_db = core_db
        self.laminate_db = laminate_db
        self.upgrade_sequence = upgrade_sequence
        self.upgrade_cache = {}
    
    def find_optimal_upgrades(self, parts: List[Part]) -> Dict[str, str]:
        """Find optimal material upgrades to minimize board count and cost."""
        # Group parts by base material
        material_groups = defaultdict(list)
        for part in parts:
            base_material = str(part.material_details)
            material_groups[base_material].append(part)
        
        upgrade_decisions = {}
        
        for base_material, part_group in material_groups.items():
            # Calculate upgrade options
            upgrade_options = self._get_upgrade_options(base_material)
            
            # Find best upgrade using cost-benefit analysis
            best_upgrade = self._analyze_upgrade_benefits(part_group, upgrade_options)
            
            for part in part_group:
                upgrade_decisions[part.id] = best_upgrade
        
        return upgrade_decisions
    
    def _get_upgrade_options(self, base_material: str) -> List[str]:
        """Get valid upgrade options for a base material."""
        options = [base_material]  # Include original
        
        try:
            # Parse base material
            if 'Material(' in base_material:
                clean_material = base_material.replace('Material(', '').replace(')', '')
            else:
                clean_material = base_material
            
            parts = clean_material.split('_')
            if len(parts) >= 3:
                top_laminate = parts[0]
                base_core = parts[1]
                bottom_laminate = parts[2]
                
                # Get base material properties
                base_info = self.core_db.get(base_core, {})
                base_thickness = base_info.get('thickness', 0)
                base_grade = base_info.get('grade_level', 0)
                
                # Add valid upgrades
                for upgrade_core in self.upgrade_sequence:
                    upgrade_info = self.core_db.get(upgrade_core, {})
                    upgrade_thickness = upgrade_info.get('thickness', 0)
                    upgrade_grade = upgrade_info.get('grade_level', 0)
                    
                    if (upgrade_thickness == base_thickness and 
                        upgrade_grade > base_grade):
                        upgraded = f"{top_laminate}_{upgrade_core}_{bottom_laminate}"
                        options.append(upgraded)
        
        except Exception as e:
            logger.warning(f"Error getting upgrades for {base_material}: {e}")
        
        return options
    
    def _analyze_upgrade_benefits(self, parts: List[Part], options: List[str]) -> str:
        """Analyze upgrade benefits considering consolidation and cost."""
        if not options:
            return str(parts[0].material_details) if parts else ""
        
        # Calculate metrics for each option
        option_scores = {}
        
        for option in options:
            try:
                # Calculate material cost
                if 'Material(' in option:
                    clean_option = option.replace('Material(', '').replace(')', '')
                else:
                    clean_option = option
                
                material_details = MaterialDetails(clean_option)
                cost_per_sqm = material_details.get_cost_per_sqm(self.laminate_db, self.core_db)
                
                # Calculate total area for this material group
                total_area = sum(part.get_area_with_kerf(4.4) for part in parts) / 1_000_000
                material_cost = cost_per_sqm * total_area
                
                # Enhanced consolidation benefit calculation
                consolidation_bonus = 0
                board_penalty = 0
                
                if material_details.core_name in self.upgrade_sequence:
                    grade_position = self.upgrade_sequence.index(material_details.core_name)
                    
                    # More aggressive consolidation bonus
                    # Higher grades get exponentially better consolidation scores
                    consolidation_bonus = -100 * (grade_position ** 1.5)
                    
                    # Additional bonus for parts that pack well together
                    if len(parts) >= 3:  # Multiple parts benefit more from upgrades
                        consolidation_bonus *= 1.5
                    
                    # Board count estimation penalty for low-grade materials
                    if grade_position < 2:  # Low grade materials
                        # Estimate more boards needed due to poor packing
                        estimated_boards = max(1, len(parts) // 2)
                        board_penalty = estimated_boards * 200  # Cost penalty for extra boards
                
                # Calculate composite score (lower is better)
                score = material_cost + consolidation_bonus + board_penalty
                option_scores[option] = score
                
            except Exception as e:
                logger.warning(f"Error scoring option {option}: {e}")
                option_scores[option] = float('inf')
        
        # Return best option with preference for higher-grade consolidation
        best_option = min(option_scores.items(), key=lambda x: x[1])[0]
        
        # Log upgrade decision for transparency
        original = str(parts[0].material_details) if parts else "unknown"
        if best_option != original:
            logger.info(f"Upgrading {len(parts)} parts from {original} to {best_option}")
        
        return best_option


class MaximalRectanglesPacker:
    """Advanced 2D bin packing using Maximal Rectangles algorithm."""
    
    def __init__(self, bin_width: float, bin_height: float, kerf: float = 4.4):
        self.bin_width = bin_width
        self.bin_height = bin_height
        self.kerf = kerf
        self.free_rectangles: List[MaximalRectangle] = []
        self.used_rectangles: List[Tuple[float, float, float, float, str]] = []
        self.reset()
    
    def reset(self):
        """Reset packer for new bin."""
        self.free_rectangles = [MaximalRectangle(0, 0, self.bin_width, self.bin_height)]
        self.used_rectangles = []
    
    def insert_best_short_side_fit(self, width: float, height: float, part_id: str) -> Optional[Tuple[float, float, bool]]:
        """Insert using Best Short Side Fit heuristic."""
        width_with_kerf = width + self.kerf
        height_with_kerf = height + self.kerf
        
        # Try both orientations
        orientations = [
            (width_with_kerf, height_with_kerf, False),
            (height_with_kerf, width_with_kerf, True)
        ]
        
        best_rect = None
        best_orientation = None
        best_short_side = float('inf')
        best_area_fit = float('inf')
        
        for w, h, rotated in orientations:
            for rect in self.free_rectangles:
                short_side = rect.short_side_fit(w, h)
                area_fit = rect.area_fit(w, h)
                
                if (short_side < best_short_side or 
                    (short_side == best_short_side and area_fit < best_area_fit)):
                    best_rect = rect
                    best_orientation = (w, h, rotated)
                    best_short_side = short_side
                    best_area_fit = area_fit
        
        if best_rect and best_orientation:
            w, h, rotated = best_orientation
            x, y = best_rect.x, best_rect.y
            
            # Place rectangle
            self.used_rectangles.append((x, y, w, h, part_id))
            
            # Update free rectangles
            self._place_rectangle(x, y, w, h)
            
            return x, y, rotated
        
        return None
    
    def insert_best_area_fit(self, width: float, height: float, part_id: str) -> Optional[Tuple[float, float, bool]]:
        """Insert using Best Area Fit heuristic."""
        width_with_kerf = width + self.kerf
        height_with_kerf = height + self.kerf
        
        orientations = [
            (width_with_kerf, height_with_kerf, False),
            (height_with_kerf, width_with_kerf, True)
        ]
        
        best_rect = None
        best_orientation = None
        best_area_fit = float('inf')
        
        for w, h, rotated in orientations:
            for rect in self.free_rectangles:
                area_fit = rect.area_fit(w, h)
                
                if area_fit < best_area_fit:
                    best_rect = rect
                    best_orientation = (w, h, rotated)
                    best_area_fit = area_fit
        
        if best_rect and best_orientation:
            w, h, rotated = best_orientation
            x, y = best_rect.x, best_rect.y
            
            self.used_rectangles.append((x, y, w, h, part_id))
            self._place_rectangle(x, y, w, h)
            
            return x, y, rotated
        
        return None
    
    def _place_rectangle(self, x: float, y: float, width: float, height: float):
        """Update free rectangles after placing a rectangle."""
        rectangles_to_process = []
        
        # Split intersecting rectangles
        for rect in self.free_rectangles:
            if self._rectangles_intersect(x, y, width, height, 
                                        rect.x, rect.y, rect.width, rect.height):
                rectangles_to_process.append(rect)
        
        # Remove intersecting rectangles
        for rect in rectangles_to_process:
            self.free_rectangles.remove(rect)
        
        # Generate new maximal rectangles
        for rect in rectangles_to_process:
            self._split_rectangle(rect, x, y, width, height)
        
        # Remove redundant rectangles
        self._prune_rectangles()
    
    def _rectangles_intersect(self, x1: float, y1: float, w1: float, h1: float,
                             x2: float, y2: float, w2: float, h2: float) -> bool:
        """Check if two rectangles intersect."""
        return not (x1 >= x2 + w2 or x2 >= x1 + w1 or y1 >= y2 + h2 or y2 >= y1 + h1)
    
    def _split_rectangle(self, rect: MaximalRectangle, x: float, y: float, width: float, height: float):
        """Split rectangle into maximal free rectangles."""
        # Left
        if rect.x < x:
            self.free_rectangles.append(MaximalRectangle(
                rect.x, rect.y, x - rect.x, rect.height
            ))
        
        # Right
        if rect.x + rect.width > x + width:
            self.free_rectangles.append(MaximalRectangle(
                x + width, rect.y, rect.x + rect.width - (x + width), rect.height
            ))
        
        # Bottom
        if rect.y < y:
            self.free_rectangles.append(MaximalRectangle(
                rect.x, rect.y, rect.width, y - rect.y
            ))
        
        # Top
        if rect.y + rect.height > y + height:
            self.free_rectangles.append(MaximalRectangle(
                rect.x, y + height, rect.width, rect.y + rect.height - (y + height)
            ))
    
    def _prune_rectangles(self):
        """Remove rectangles that are contained within others."""
        i = 0
        while i < len(self.free_rectangles):
            j = 0
            while j < len(self.free_rectangles):
                if i != j:
                    rect_i = self.free_rectangles[i]
                    rect_j = self.free_rectangles[j]
                    
                    # Check if rect_i is contained in rect_j
                    if (rect_j.x <= rect_i.x and rect_j.y <= rect_i.y and
                        rect_j.x + rect_j.width >= rect_i.x + rect_i.width and
                        rect_j.y + rect_j.height >= rect_i.y + rect_i.height):
                        del self.free_rectangles[i]
                        i -= 1
                        break
                j += 1
            i += 1
    
    def get_occupancy(self) -> float:
        """Calculate occupancy ratio."""
        used_area = sum(w * h for _, _, w, h, _ in self.used_rectangles)
        total_area = self.bin_width * self.bin_height
        return used_area / total_area if total_area > 0 else 0


class EnhancedMathematicalOptimizer:
    """Enhanced mathematical optimizer with material upgrades and advanced packing."""
    
    def __init__(self, kerf: float = 4.4):
        self.kerf = kerf
        self.material_upgrader = None
        
    def optimize(self, parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                upgrade_sequence: List[str]) -> Tuple[List[Board], List[Part], Dict]:
        """Main optimization with material upgrades and advanced packing."""
        logger.info(f"Starting enhanced mathematical optimization for {len(parts_list)} parts")
        
        # Initialize material upgrader
        self.material_upgrader = MaterialUpgrader(core_db, laminate_db, upgrade_sequence)
        
        # Phase 1: Determine optimal material upgrades
        upgrade_decisions = self.material_upgrader.find_optimal_upgrades(parts_list)
        
        # Phase 2: Apply upgrades and create upgraded parts
        upgraded_parts = self._apply_upgrades(parts_list, upgrade_decisions, core_db, laminate_db)
        
        # Phase 3: Group by material and optimize packing
        material_groups = self._group_by_material(upgraded_parts)
        
        all_boards = []
        unplaced_parts = []
        upgrade_count = 0
        
        for material_str, parts_group in material_groups.items():
            # Count upgrades
            for part in parts_group:
                if upgrade_decisions.get(part.id, str(part.material_details)) != str(part.material_details):
                    upgrade_count += 1
            
            # Get board dimensions
            first_part = parts_group[0]
            core_name = first_part.material_details.core_name
            core_info = core_db.get(core_name, {})
            
            board_length = core_info.get('standard_length', 2440)
            board_width = core_info.get('standard_width', 1220)
            
            # Pack using enhanced algorithms
            boards, unplaced = self._pack_material_group(
                parts_group, first_part.material_details, board_length, board_width
            )
            
            all_boards.extend(boards)
            unplaced_parts.extend(unplaced)
        
        # Generate summary
        total_utilization = sum(board.get_utilization_percentage() for board in all_boards)
        avg_utilization = total_utilization / len(all_boards) if all_boards else 0
        
        summary = {
            'total_parts': len(parts_list),
            'total_boards': len(all_boards),
            'optimization_method': 'Enhanced Mathematical with Upgrades',
            'material_upgrades': upgrade_count,
            'total_utilization': avg_utilization
        }
        
        logger.info(f"Enhanced optimization complete: {len(all_boards)} boards, {upgrade_count} upgrades, {avg_utilization:.1f}% avg utilization")
        return all_boards, unplaced_parts, summary
    
    def _apply_upgrades(self, parts: List[Part], upgrades: Dict[str, str], 
                       core_db: Dict, laminate_db: Dict) -> List[Part]:
        """Apply material upgrades to parts."""
        upgraded_parts = []
        
        for part in parts:
            target_material = upgrades.get(part.id, str(part.material_details))
            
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
    
    def _group_by_material(self, parts: List[Part]) -> Dict[str, List[Part]]:
        """Group parts by material."""
        groups = defaultdict(list)
        for part in parts:
            groups[str(part.material_details)].append(part)
        return dict(groups)
    
    def _pack_material_group(self, parts: List[Part], material_details: MaterialDetails,
                            board_length: float, board_width: float) -> Tuple[List[Board], List[Part]]:
        """Pack parts using multiple packing algorithms and choose best result."""
        
        # Try multiple packing strategies
        strategies = [
            self._pack_with_best_short_side_fit,
            self._pack_with_best_area_fit,
            self._pack_with_hybrid_approach
        ]
        
        best_result = None
        best_score = float('inf')
        
        for strategy in strategies:
            try:
                boards, unplaced = strategy(parts, material_details, board_length, board_width)
                
                # Calculate score (minimize board count, maximize utilization)
                if boards:
                    avg_utilization = sum(board.get_utilization_percentage() for board in boards) / len(boards)
                    score = len(boards) * 100 - avg_utilization  # Lower is better
                else:
                    score = float('inf')
                
                if score < best_score:
                    best_score = score
                    best_result = (boards, unplaced)
                    
            except Exception as e:
                logger.warning(f"Strategy failed: {e}")
                continue
        
        return best_result if best_result else ([], parts)
    
    def _pack_with_best_short_side_fit(self, parts: List[Part], material_details: MaterialDetails,
                                      board_length: float, board_width: float) -> Tuple[List[Board], List[Part]]:
        """Pack using Best Short Side Fit algorithm."""
        return self._pack_with_algorithm(parts, material_details, board_length, board_width, 'bssf')
    
    def _pack_with_best_area_fit(self, parts: List[Part], material_details: MaterialDetails,
                                board_length: float, board_width: float) -> Tuple[List[Board], List[Part]]:
        """Pack using Best Area Fit algorithm."""
        return self._pack_with_algorithm(parts, material_details, board_length, board_width, 'baf')
    
    def _pack_with_hybrid_approach(self, parts: List[Part], material_details: MaterialDetails,
                                  board_length: float, board_width: float) -> Tuple[List[Board], List[Part]]:
        """Pack using hybrid approach - large parts with BAF, small parts with BSSF."""
        # Sort parts by area
        sorted_parts = sorted(parts, key=lambda p: p.get_area_with_kerf(self.kerf), reverse=True)
        
        # Split into large and small parts
        total_area = sum(p.get_area_with_kerf(self.kerf) for p in sorted_parts)
        avg_area = total_area / len(sorted_parts)
        
        large_parts = [p for p in sorted_parts if p.get_area_with_kerf(self.kerf) > avg_area]
        small_parts = [p for p in sorted_parts if p.get_area_with_kerf(self.kerf) <= avg_area]
        
        boards = []
        unplaced = []
        
        # Pack large parts first with BAF
        if large_parts:
            large_boards, large_unplaced = self._pack_with_algorithm(
                large_parts, material_details, board_length, board_width, 'baf'
            )
            boards.extend(large_boards)
            unplaced.extend(large_unplaced)
        
        # Pack small parts with BSSF
        if small_parts:
            small_boards, small_unplaced = self._pack_with_algorithm(
                small_parts, material_details, board_length, board_width, 'bssf'
            )
            boards.extend(small_boards)
            unplaced.extend(small_unplaced)
        
        return boards, unplaced
    
    def _pack_with_algorithm(self, parts: List[Part], material_details: MaterialDetails,
                           board_length: float, board_width: float, algorithm: str) -> Tuple[List[Board], List[Part]]:
        """Pack parts using specified algorithm."""
        boards = []
        unplaced_parts = []
        
        # Sort parts by area (largest first)
        sorted_parts = sorted(parts, key=lambda p: p.get_area_with_kerf(self.kerf), reverse=True)
        remaining_parts = sorted_parts.copy()
        
        while remaining_parts:
            packer = MaximalRectanglesPacker(board_length, board_width, self.kerf)
            board_parts = []
            parts_to_remove = []
            
            for part in remaining_parts:
                # Choose insertion method based on algorithm
                if algorithm == 'bssf':
                    result = packer.insert_best_short_side_fit(
                        part.requested_length, part.requested_width, part.id
                    )
                elif algorithm == 'baf':
                    result = packer.insert_best_area_fit(
                        part.requested_length, part.requested_width, part.id
                    )
                else:
                    result = None
                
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
                    if rotated:
                        board_part.actual_length = part.requested_width
                        board_part.actual_width = part.requested_length
                    else:
                        board_part.actual_length = part.requested_length
                        board_part.actual_width = part.requested_width
                    board_part.rotated = rotated
                    
                    board_parts.append(board_part)
                    parts_to_remove.append(part)
            
            # Remove placed parts
            for part in parts_to_remove:
                remaining_parts.remove(part)
            
            if board_parts:
                # Create board
                board = Board(
                    board_id=f"ENHANCED_BOARD_{len(boards) + 1}",
                    material_details=material_details,
                    total_length=board_length,
                    total_width=board_width,
                    kerf=self.kerf
                )
                
                # Add parts to board
                for part in board_parts:
                    board.parts_on_board.append(part)
                
                boards.append(board)
                
                utilization = board.get_utilization_percentage()
                logger.info(f"Created board {len(boards)} with {len(board_parts)} parts, {utilization:.1f}% utilization ({algorithm.upper()})")
            else:
                # No more parts can be placed
                unplaced_parts.extend(remaining_parts)
                break
        
        return boards, unplaced_parts


def run_enhanced_mathematical_optimization(parts_list: List[Part], core_db: Dict, laminate_db: Dict,
                                         upgrade_sequence: List[str], kerf: float = 4.4) -> Tuple[List[Board], List[Part], Dict]:
    """
    Main entry point for enhanced mathematical optimization.
    """
    optimizer = EnhancedMathematicalOptimizer(kerf=kerf)
    return optimizer.optimize(parts_list, core_db, laminate_db, upgrade_sequence)