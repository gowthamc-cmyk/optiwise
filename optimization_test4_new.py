import sys
from copy import deepcopy
from math import ceil
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.backends.backend_pdf import PdfPages
import pandas as pd

# --- 1. Core Data Structures ---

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
    """Represents a part that has been placed on a board, tracking its final state."""
    def __init__(self, part, x, y, rotated=False):
        self.part = part
        self.x = x
        self.y = y
        self.rotated = rotated
        self.length = part.width if rotated else part.length
        self.width = part.length if rotated else part.width
    def __repr__(self):
        return f"PlacedPart({self.part.id} at ({self.x},{self.y}), L={self.length}, W={self.width})"

class Board:
    """Represents a board and its layout of placed parts."""
    def __init__(self, id, length, width):
        self.id = id
        self.length = length
        self.width = width
        self.placed_parts = []  # Stores PlacedPart objects
    def utilization(self):
        used_area = sum(p.part.area for p in self.placed_parts)
        return (used_area / (self.length * self.width)) * 100 if self.length * self.width > 0 else 0
    def __repr__(self):
        return f"Board({self.id}, {self.length}x{self.width})"

def calculate_lower_bound(parts, board_dim):
    total_parts_area = sum(p.area for p in parts)
    board_area = board_dim[0] * board_dim[1]
    return ceil(total_parts_area / board_area)

# --- 2. Advanced Packer Implementations ---

class SkylineBottomLeftPacker:
    """Advanced packer using a skyline for tight, nested fits with collision detection."""
    def __init__(self, parts, board_dim, saw_kerf=3):
        self.parts = sorted(parts, key=lambda p: max(p.length, p.width), reverse=True)
        self.board_dim = board_dim
        self.saw_kerf = saw_kerf

    def optimize(self):
        boards, unplaced = [], list(self.parts)
        while unplaced:
            board = Board(f"Skyline-B{len(boards)+1}", *self.board_dim)
            boards.append(board)
            self._pack_board(board, unplaced)
            placed_ids = {p.part.id for p in board.placed_parts}
            unplaced = [p for p in unplaced if p.id not in placed_ids]
        return boards, unplaced

    def _pack_board(self, board, parts):
        skyline = [(0, 0, board.length)]
        for part in parts:
            best_fit = {'score': float('inf')}
            for sx, sy, sw in skyline:
                for rot in [False, True]:
                    pl, pw = (part.length, part.width) if not rot else (part.width, part.length)
                    if rot and part.grain_sensitive: continue
                    if pl <= sw:
                        max_y = 0
                        for ssx, ssy, ssw in skyline:
                            if not (sx + pl <= ssx or sx >= ssx + ssw):
                                max_y = max(max_y, ssy)
                        
                        if self._is_valid_placement(pl, pw, sx, max_y, board):
                            score = max_y + pw
                            if score < best_fit['score']:
                                best_fit = {'score': score, 'x': sx, 'y': max_y, 'rot': rot, 'pl': pl, 'pw': pw}
            
            if best_fit['score'] != float('inf'):
                px, py, pl, pw, rot = best_fit['x'], best_fit['y'], best_fit['pl'], best_fit['pw'], best_fit['rot']
                board.placed_parts.append(PlacedPart(part, px, py, rot))
                self._update_skyline(skyline, px, py, pl, pw)

    def _is_valid_placement(self, pl, pw, x, y, board):
        """Explicit collision detection check."""
        if x + pl > board.length or y + pw > board.width: return False
        for p in board.placed_parts:
            if not (x + pl <= p.x or x >= p.x + p.length + self.saw_kerf or y + pw <= p.y or y >= p.y + p.width + self.saw_kerf):
                return False
        return True

    def _update_skyline(self, skyline, x, y, l, w):
        new_segment = (x, y + w, l)
        new_skyline = []
        for sx, sy, sw in skyline:
            if sx + sw <= x or sx >= x + l: new_skyline.append((sx, sy, sw))
            else:
                if sx < x: new_skyline.append((sx, sy, x - sx))
                if sx + sw > x + l: new_skyline.append((x + l, sy, (sx + sw) - (x + l)))
        new_skyline.append(new_segment)
        skyline[:] = self._merge_skyline(sorted(new_skyline))

    def _merge_skyline(self, skyline):
        i = 0
        while i < len(skyline) - 1:
            if skyline[i][1] == skyline[i+1][1] and skyline[i][0] + skyline[i][2] == skyline[i+1][0]:
                skyline[i] = (skyline[i][0], skyline[i][1], skyline[i][2] + skyline[i+1][2])
                skyline.pop(i+1)
            else: i += 1
        return skyline

class DynamicShelfPacker:
    """Uses lookahead to determine the most efficient shelf height."""
    def __init__(self, parts, board_dim, saw_kerf=3):
        self.parts = parts
        self.board_dim = board_dim
        self.saw_kerf = saw_kerf

    def optimize(self):
        boards, unplaced = [], list(self.parts)
        while unplaced:
            board = Board(f"Shelf-B{len(boards)+1}", *self.board_dim)
            boards.append(board)
            self._pack_board(board, unplaced)
            placed_ids = {p.part.id for p in board.placed_parts}
            unplaced = [p for p in unplaced if p.id not in placed_ids]
        return boards, unplaced

    def _pack_board(self, board, parts):
        y_cursor = 0
        while True:
            remaining_height = board.width - y_cursor
            candidates = [p for p in parts if p.width <= remaining_height or (not p.grain_sensitive and p.length <= remaining_height)]
            if not candidates: break
            best_shelf = self._find_best_shelf(candidates, board.length, remaining_height)
            if not best_shelf['parts']: break
            x_cursor = 0
            for part, rot in best_shelf['parts']:
                board.placed_parts.append(PlacedPart(part, x_cursor, y_cursor, rot))
                x_cursor += (part.width if rot else part.length) + self.saw_kerf
            y_cursor += best_shelf['height'] + self.saw_kerf
            placed_ids = {p.id for p, _ in best_shelf['parts']}
            parts[:] = [p for p in parts if p.id not in placed_ids]

    def _find_best_shelf(self, parts, board_length, max_height):
        best_shelf = {'utilization': -1}
        heights = sorted(list(set([p.width for p in parts if p.width <= max_height] + [p.length for p in parts if not p.grain_sensitive and p.length <= max_height])), reverse=True)
        for height in heights[:5]:
            x_cursor, shelf_area, parts_in_shelf = 0, 0, []
            for part in sorted(parts, key=lambda p:p.length, reverse=True):
                rot = False
                pl, pw = part.length, part.width
                if pw > height:
                    if not part.grain_sensitive and pl <= height: pl, pw, rot = pw, pl, True
                    else: continue
                if x_cursor + pl <= board_length:
                    parts_in_shelf.append((part, rot))
                    shelf_area += part.area
                    x_cursor += pl + self.saw_kerf
            util = shelf_area / (board_length * height) if height > 0 else 0
            if util > best_shelf['utilization']:
                best_shelf = {'utilization': util, 'height': height, 'parts': parts_in_shelf}
        return best_shelf

# --- 3. Phase 1.5 & 2: Consolidation & Cleanup ---

class EdgeFitOptimizer:
    """NEW: Phase 1.5 - Tries to fit small parts into long, narrow edge strips."""
    def __init__(self, layout, unplaced_parts, saw_kerf=3):
        self.layout = layout
        self.unplaced_parts = sorted(unplaced_parts, key=lambda p: p.area, reverse=True)
        self.saw_kerf = saw_kerf

    def run_edge_fit(self):
        if not self.unplaced_parts: return
        for board in self.layout:
            # Simplified: find max X and Y to identify edge strips
            if not board.placed_parts: continue
            max_x = max(p.x + p.length for p in board.placed_parts)
            max_y = max(p.y + p.width for p in board.placed_parts)

            # Try to fit into the right-edge strip
            strip_x, strip_y, strip_l, strip_w = max_x + self.saw_kerf, 0, board.length - max_x - self.saw_kerf, board.width
            if strip_l > 0:
                self._pack_strip(board, self.unplaced_parts, (strip_x, strip_y, strip_l, strip_w))

    def _pack_strip(self, board, parts, strip_dims):
        sx, sy, sl, sw = strip_dims
        y_cursor = sy
        for part in list(parts):
            for rot in [False, True]:
                pl, pw = (part.length, part.width) if not rot else (part.width, part.length)
                if rot and part.grain_sensitive: continue
                if pl <= sl and pw <= (sw - (y_cursor - sy)):
                    board.placed_parts.append(PlacedPart(part, sx, y_cursor, rot))
                    y_cursor += pw + self.saw_kerf
                    parts.remove(part)
                    break

class AgentBasedConsolidator:
    """Phase 2: Consolidates the layout using bulk agent repacking."""
    def __init__(self, layout, board_dim, saw_kerf=3):
        self.layout = sorted(layout, key=lambda b: b.utilization())
        self.board_dim = board_dim
        self.saw_kerf = saw_kerf

    def consolidate(self, max_iterations=5):
        for _ in range(max_iterations):
            if len(self.layout) <= 1: break
            source_board = self.layout[0]
            agent_parts = [p.part for p in source_board.placed_parts]
            if not agent_parts:
                self.layout.pop(0)
                continue
            consolidated = False
            for target_board in reversed(self.layout[1:]):
                if self._try_bulk_repack(target_board, agent_parts):
                    consolidated = True
                    break
            if consolidated:
                self.layout.pop(0)
                self.layout.sort(key=lambda b: b.utilization())
            else: break
        return self.layout

    def _try_bulk_repack(self, target, agents):
        current_parts = [p.part for p in target.placed_parts]
        free_area = (target.length * target.width) * (1 - target.utilization() / 100)
        if sum(p.area for p in agents) > free_area: return False
        
        repacker = SkylineBottomLeftPacker(current_parts + agents, self.board_dim, self.saw_kerf)
        temp_layout, _ = repacker.optimize()
        if len(temp_layout) == 1:
            target.placed_parts = temp_layout[0].placed_parts
            return True
        return False

# --- 4. Final Reporting ---

class ReportGenerator:
    """Generates visual PDF and data CSV reports."""
    def __init__(self, layout, board_dim, saw_kerf=3):
        self.layout = layout
        self.board_dim = board_dim
        self.saw_kerf = saw_kerf

    def generate_pdf(self, filename="cutting_layout_final.pdf"):
        with PdfPages(filename) as pdf:
            for board in self.layout:
                fig, ax = plt.subplots(figsize=(12, 8))
                ax.set_title(f"Board {board.id} (Utilization: {board.utilization():.2f}%)")
                ax.set_xlim(0, self.board_dim[0])
                ax.set_ylim(0, self.board_dim[1])
                ax.set_xticks(range(0, self.board_dim[0] + 1, 200))
                ax.set_yticks(range(0, self.board_dim[1] + 1, 200))
                ax.grid(True, linestyle='--', alpha=0.6)
                
                for p in board.placed_parts:
                    ax.add_patch(Rectangle((p.x, p.y), p.length, p.width, facecolor='skyblue', edgecolor='black', lw=1))
                    ax.text(p.x + p.length / 2, p.y + p.width / 2, f"{p.part.id}\n{p.length}x{p.width}", 
                            ha='center', va='center', fontsize=8)
                
                cut_map = self._generate_cut_map(board)
                cut_text = "Guillotine Cut Sequence:\n" + "\n".join(cut_map)
                fig.text(0.92, 0.5, cut_text, va='center', ha='left', fontsize=9, bbox=dict(boxstyle="round,pad=0.5", fc="wheat", alpha=0.5))
                plt.tight_layout(rect=[0, 0, 0.9, 1])
                pdf.savefig(fig)
                plt.close()
        print(f"\nVisual report saved to {filename}")

    def _generate_cut_map(self, board):
        cuts = set()
        for p in board.placed_parts:
            cuts.add(f"H@{p.y}")
            cuts.add(f"H@{p.y + p.width}")
            cuts.add(f"V@{p.x}")
            cuts.add(f"V@{p.x + p.length}")
        return sorted(list(cuts))

# --- 5. Master Optimizer ---

class MasterOptimizer:
    """Orchestrates the entire cutting optimization pipeline."""
    
    def __init__(self, parts, board_dim, saw_kerf=4.4):
        self.parts = parts
        self.board_dim = board_dim
        self.saw_kerf = saw_kerf
        self.lower_bound = calculate_lower_bound(parts, board_dim)
    
    def optimize(self):
        """Run the complete optimization pipeline."""
        print(f"\n=== OptiWise Master Optimizer ===")
        print(f"Parts: {len(self.parts)}, Board: {self.board_dim}, Kerf: {self.saw_kerf}mm")
        print(f"Theoretical lower bound: {self.lower_bound} boards\n")
        
        # Phase 1: Competitive Packing
        skyline_packer = SkylineBottomLeftPacker(deepcopy(self.parts), self.board_dim, self.saw_kerf)
        shelf_packer = DynamicShelfPacker(deepcopy(self.parts), self.board_dim, self.saw_kerf)
        
        skyline_layout, skyline_unplaced = skyline_packer.optimize()
        shelf_layout, shelf_unplaced = shelf_packer.optimize()
        
        # Select best primary layout
        if len(skyline_layout) <= len(shelf_layout):
            best_layout, unplaced = skyline_layout, skyline_unplaced
            print(f"Phase 1: Skyline packer selected ({len(best_layout)} boards)")
        else:
            best_layout, unplaced = shelf_layout, shelf_unplaced
            print(f"Phase 1: Shelf packer selected ({len(best_layout)} boards)")
        
        # Phase 1.5: Edge-Fit Optimization
        edge_optimizer = EdgeFitOptimizer(best_layout, unplaced, self.saw_kerf)
        edge_optimizer.run_edge_fit()
        unplaced = edge_optimizer.unplaced_parts
        print(f"Phase 1.5: Edge-fit placed {len(self.parts) - len(unplaced) - sum(len(b.placed_parts) for b in best_layout)} additional parts")
        
        # Phase 2: Board Consolidation
        consolidator = AgentBasedConsolidator(best_layout, self.board_dim, self.saw_kerf)
        final_layout = consolidator.consolidate()
        print(f"Phase 2: Consolidated to {len(final_layout)} boards")
        
        return final_layout, unplaced

# --- 6. Integration Interface ---

def run_test4_optimization(parts, core_db, laminate_db, kerf=4.4):
    """
    Interface function compatible with OptiWise system.
    Converts OptiWise parts to new algorithm format and back.
    """
    # Convert OptiWise parts to new algorithm format
    new_parts = []
    for part in parts:
        new_part = Part(
            id=part.id,
            length=part.requested_length,
            width=part.requested_width,
            grain_sensitive=True  # Assume grain sensitive by default
        )
        new_parts.append(new_part)
    
    # Get board dimensions from core database
    # Find the core material type
    core_type = None
    if hasattr(parts[0], 'material_details') and parts[0].material_details:
        material_string = parts[0].material_details.full_material_string
        for core in core_db.keys():
            if core in material_string:
                core_type = core
                break
    
    if not core_type:
        core_type = list(core_db.keys())[0]  # Default to first available
    
    board_length = core_db[core_type]['Standard Length (mm)']
    board_width = core_db[core_type]['Standard Width (mm)']
    board_dim = (board_length, board_width)
    
    # Run optimization
    optimizer = MasterOptimizer(new_parts, board_dim, kerf)
    optimized_boards, unplaced_parts = optimizer.optimize()
    
    # Convert back to OptiWise format
    optiwise_boards = []
    for i, board in enumerate(optimized_boards):
        # Create OptiWise compatible board
        from data_models import Board as OptiWiseBoard, MaterialDetails
        
        # Get material details from first part
        if parts:
            material_details = parts[0].material_details
        else:
            material_details = MaterialDetails(f"{core_type}_Default")
        
        optiwise_board = OptiWiseBoard(
            material_details=material_details,
            total_length=board.length,
            total_width=board.width
        )
        
        # Convert placed parts
        for placed_part in board.placed_parts:
            # Find original OptiWise part
            original_part = next((p for p in parts if p.id == placed_part.part.id), None)
            if original_part:
                # Set position attributes
                original_part.x_pos = placed_part.x
                original_part.y_pos = placed_part.y
                original_part.actual_length = placed_part.length
                original_part.actual_width = placed_part.width
                original_part.rotated = placed_part.rotated
                original_part.placed = True
                
                optiwise_board.parts_on_board.append(original_part)
        
        optiwise_boards.append(optiwise_board)
    
    # Convert unplaced parts
    unplaced_optiwise = []
    for unplaced in unplaced_parts:
        original_part = next((p for p in parts if p.id == unplaced.id), None)
        if original_part:
            unplaced_optiwise.append(original_part)
    
    # Calculate costs (simplified)
    initial_cost = len(parts) * 100  # Dummy calculation
    final_cost = len(optiwise_boards) * 500  # Dummy calculation
    upgrade_summary = {}  # No upgrades in this algorithm
    
    return optiwise_boards, unplaced_optiwise, upgrade_summary, initial_cost, final_cost