"""
Enhanced report generation for OptiWise beam saw optimization tool.
Generates PDF cutting layouts matching the exact format from yesterday's reports.
"""

import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.backends.backend_pdf import PdfPages
from typing import List, Dict, Any
import logging
import io
import base64
from data_models import Board, Part

logger = logging.getLogger(__name__)

def create_detailed_cutting_layout_pdf(boards: List[Board], order_name: str = "ORDER") -> bytes:
    """
    Create a detailed PDF cutting layout report matching the exact format.
    
    Args:
        boards: List of Board objects with placed parts
        order_name: Order name for the report header
        
    Returns:
        PDF content as bytes
    """
    buffer = io.BytesIO()
    
    with PdfPages(buffer) as pdf:
        for board_idx, board in enumerate(boards, 1):
            # Create figure for this board
            fig, ax = plt.subplots(1, 1, figsize=(11, 8.5))  # Standard letter size
            
            # Set up the plot
            ax.set_xlim(0, 2500)
            ax.set_ylim(0, 1300)
            ax.set_aspect('equal')
            
            # Board outline
            board_rect = patches.Rectangle((0, 0), board.total_length, board.total_width, 
                                         linewidth=2, edgecolor='black', facecolor='white')
            ax.add_patch(board_rect)
            
            # Title and header information
            material_str = str(board.material_details)
            utilization = board.get_utilization_percentage()
            
            # Main title
            title = f"Order: {order_name}\nCutting Layout - Board_{board_idx}_{board.material_details.core_name}"
            ax.text(1250, 1400, title, ha='center', va='bottom', fontsize=12, fontweight='bold')
            
            # Material and board info
            material_line = f"Material: {material_str}"
            board_size_line = f"Board Size: {board.total_length}mm x {board.total_width}mm"
            utilization_line = f"Utilization: {utilization:.1f}%"
            symbols_line = "Symbols: ⚬ = Upgraded Material, ↻ = Rotated Part"
            
            ax.text(1250, 1350, material_line, ha='center', va='top', fontsize=10)
            ax.text(1250, 1320, board_size_line, ha='center', va='top', fontsize=10)
            ax.text(1250, 1290, utilization_line, ha='center', va='top', fontsize=10)
            ax.text(1250, 1260, symbols_line, ha='center', va='top', fontsize=9)
            
            # Draw parts on the board
            part_list_text = []
            for part in board.parts_on_board:
                # Get part placement coordinates
                part_x = getattr(part, 'x_pos', 0) or 0
                part_y = getattr(part, 'y_pos', 0) or 0
                part_length = getattr(part, 'actual_length', part.requested_length)
                part_width = getattr(part, 'actual_width', part.requested_width)
                
                # Draw part rectangle
                part_rect = patches.Rectangle((part_x, part_y), part_length, part_width,
                                            linewidth=1, edgecolor='blue', facecolor='lightblue', alpha=0.7)
                ax.add_patch(part_rect)
                
                # Add part label
                center_x = part_x + part_length / 2
                center_y = part_y + part_width / 2
                
                # Part ID and dimensions
                part_label = f"{part.id}\n{part_length}×{part_width}"
                ax.text(center_x, center_y, part_label, ha='center', va='center', 
                       fontsize=8, fontweight='bold')
                
                # Add to part list for right side
                rotation_symbol = "↻" if getattr(part, 'rotated', False) else ""
                upgrade_symbol = "⚬" if getattr(part, 'upgraded', False) else ""
                symbols = f"{upgrade_symbol}{rotation_symbol}".strip()
                part_info = f"{part.id} ({part_length}x{part_width}){' ' + symbols if symbols else ''}"
                part_list_text.append(part_info)
            
            # Add part list on the right side
            if part_list_text:
                list_text = "\n".join(part_list_text)
                ax.text(2600, 1000, list_text, ha='left', va='top', fontsize=8, 
                       family='monospace', bbox=dict(boxstyle="round,pad=0.3", facecolor="lightyellow"))
            
            # Axis labels
            ax.set_xlabel('Length (mm)', fontsize=10)
            ax.set_ylabel('Width (mm)', fontsize=10)
            
            # Set axis ticks
            ax.set_xticks([0, 500, 1000, 1500, 2000, 2500])
            ax.set_yticks([0, 200, 400, 600, 800, 1000, 1200])
            
            # Grid
            ax.grid(True, alpha=0.3)
            
            # Remove top and right spines
            ax.spines['top'].set_visible(False)
            ax.spines['right'].set_visible(False)
            
            plt.tight_layout()
            pdf.savefig(fig, bbox_inches='tight')
            plt.close(fig)
    
    buffer.seek(0)
    return buffer.getvalue()

def create_optimization_summary_excel(boards: List[Board], core_db: Dict = None, 
                                     laminate_db: Dict = None, order_name: str = "ORDER") -> bytes:
    """
    Create Excel optimization summary report.
    
    Args:
        boards: List of Board objects
        core_db: Core materials database
        laminate_db: Laminates database
        order_name: Order name for the report
        
    Returns:
        Excel content as bytes
    """
    try:
        import pandas as pd
        from openpyxl import Workbook
        from openpyxl.utils.dataframe import dataframe_to_rows
        
        wb = Workbook()
        ws = wb.active
        ws.title = "Optimization Summary"
        
        # Header
        ws['A1'] = f"OptiWise Optimization Report - {order_name}"
        ws['A1'].font = ws['A1'].font.copy(bold=True, size=14)
        
        # Summary statistics
        total_boards = len(boards)
        total_parts = sum(len(board.parts_on_board) for board in boards)
        avg_utilization = sum(board.get_utilization_percentage() for board in boards) / total_boards if total_boards > 0 else 0
        
        ws['A3'] = "Summary Statistics"
        ws['A3'].font = ws['A3'].font.copy(bold=True)
        ws['A4'] = f"Total Boards: {total_boards}"
        ws['A5'] = f"Total Parts: {total_parts}"
        ws['A6'] = f"Average Utilization: {avg_utilization:.1f}%"
        
        # Board details starting from row 8
        row = 8
        ws[f'A{row}'] = "Board Details"
        ws[f'A{row}'].font = ws[f'A{row}'].font.copy(bold=True)
        row += 1
        
        # Headers
        headers = ['Board ID', 'Material', 'Size (mm)', 'Parts Count', 'Utilization %', 'Cost (₹)']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.font = cell.font.copy(bold=True)
        row += 1
        
        # Board data
        for board in boards:
            board_cost = calculate_board_cost(board, core_db, laminate_db)
            ws.cell(row=row, column=1, value=board.id)
            ws.cell(row=row, column=2, value=str(board.material_details))
            ws.cell(row=row, column=3, value=f"{board.total_length}x{board.total_width}")
            ws.cell(row=row, column=4, value=len(board.parts_on_board))
            ws.cell(row=row, column=5, value=f"{board.get_utilization_percentage():.1f}")
            ws.cell(row=row, column=6, value=f"₹{board_cost:.2f}")
            row += 1
        
        # Save to bytes
        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return buffer.getvalue()
        
    except ImportError:
        # Fallback to CSV if pandas/openpyxl not available
        return create_csv_summary(boards, core_db, laminate_db, order_name)

def calculate_board_cost(board: Board, core_db: Dict = None, laminate_db: Dict = None) -> float:
    """Calculate the cost of a single board including materials."""
    board_area_sqm = (board.total_length * board.total_width) / 1_000_000
    
    # Base cost from core material
    core_cost = 0.0
    if core_db and board.material_details.core_name in core_db:
        core_info = core_db[board.material_details.core_name]
        if isinstance(core_info, dict) and 'price_per_sqm' in core_info:
            core_cost = core_info['price_per_sqm'] * board_area_sqm
    
    # Add laminate costs
    laminate_cost = 0.0
    if laminate_db:
        # Top laminate
        if board.material_details.top_laminate_name in laminate_db:
            laminate_cost += laminate_db[board.material_details.top_laminate_name] * board_area_sqm
        
        # Bottom laminate (if different)
        if (board.material_details.bottom_laminate_name != board.material_details.top_laminate_name and
            board.material_details.bottom_laminate_name in laminate_db):
            laminate_cost += laminate_db[board.material_details.bottom_laminate_name] * board_area_sqm
    
    return core_cost + laminate_cost

def create_csv_summary(boards: List[Board], core_db: Dict = None, 
                      laminate_db: Dict = None, order_name: str = "ORDER") -> bytes:
    """Create CSV summary as fallback."""
    buffer = io.StringIO()
    
    buffer.write(f"OptiWise Optimization Report - {order_name}\n\n")
    buffer.write("Board ID,Material,Size (mm),Parts Count,Utilization %,Cost (₹)\n")
    
    for board in boards:
        board_cost = calculate_board_cost(board, core_db, laminate_db)
        buffer.write(f"{board.id},{board.material_details},{board.total_length}x{board.total_width},"
                    f"{len(board.parts_on_board)},{board.get_utilization_percentage():.1f},₹{board_cost:.2f}\n")
    
    return buffer.getvalue().encode('utf-8')